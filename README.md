<p align="center">
  <img src="docs/assets/logo.png" width="96" alt="SPICE GUI icon" />
</p>

<h1 align="center">SPICE GUI Document Server</h1>

<p align="center"><strong>A small, self-hosted document server for one lab.</strong></p>

<p align="center">
  <a href="https://github.com/SPICE-Protein/GUI_Document_Server/releases/latest"><img src="https://img.shields.io/github/v/release/SPICE-Protein/GUI_Document_Server?style=flat-square" alt="Latest release" /></a>
  <a href="https://github.com/SPICE-Protein/GUI_Document_Server/actions/workflows/docker.yml"><img src="https://github.com/SPICE-Protein/GUI_Document_Server/actions/workflows/docker.yml/badge.svg" alt="Docker build" /></a>
  <img src="https://img.shields.io/badge/python-3.13-blue?style=flat-square" alt="Python 3.13" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue?style=flat-square" alt="License" /></a>
</p>

SGDS is the optional shared server for SPICE GUI. It keeps libraries, file metadata, versions, edit leases, discussion threads and experiment boards on a machine your lab controls. SPICE GUI moves the file contents with an API token; the browser interface manages everything around those files: folders, version history, who is editing what, threads, boards, accounts and the audit log.

Everything runs in one Python process with SQLite and a content-addressed blob directory. There is no Redis, no Postgres, no object storage and no external service to operate.

![Overview](docs/assets/overview.png)

## What it does

| Area | Behaviour |
|---|---|
| Libraries and folders | Per-library membership (viewer, editor, owner), folder trees and soft deletion. |
| File storage | SHA-256 addressed blobs under one directory, deduplicated across uploads. |
| Versions | Every write appends an immutable version. Old revisions download and restore. |
| Edit leases | WebDAV-style leases with TTL and heartbeat. Writes require `If-Match` and the lock header, so two clients cannot silently overwrite each other. |
| Threads | Categories, Markdown posts, document attachments, read markers, pin/lock/solve moderation. |
| Boards | Columns with WIP limits, task revisions, priorities, checklists, comments and a per-task activity log. |
| Inventory | One lab-wide registry of strains, plasmids, primers, reagents and samples with kind, location, quantity, status, QC, tags and lineage. |
| Change feed | Persisted event log plus an SSE stream for live UI updates. |
| Accounts | First-run setup, invitation or open registration, personal API tokens with scopes, an optional ORCID iD that SPICE GUI picks up, audit events. |

The browser interface deliberately cannot read or write file bytes. Content endpoints accept only API tokens; a browser session can rename a file or inspect its versions but cannot download it. That split is enforced in the API, not hidden in the UI.

![Files](docs/assets/files.png)

## Requirements

- Python 3.13
- [uv](https://docs.astral.sh/uv/)
- Node.js 22 and pnpm, only if you build the browser interface
- Docker, if you prefer the container image

## Quick start

```bash
uv sync
uv run sgds init-db
uv run sgds create-admin --email admin@lab.org --display-name "Lab admin" --lab-name "Zhang Lab"

cd server_front
pnpm install
pnpm build
cd ..

uv run sgds serve --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`, sign in with the email and password you just created, and create an API token under **Account**. The token is shown once.

To create a token from the command line instead:

```bash
uv run sgds create-token --email admin@lab.org --name "SPICE GUI" --scope documents:read --scope documents:write
```

In SPICE GUI, open **Settings → Document server**, enter the server URL and paste the token.

Without a front-end build the API and `/api/docs` still work; the root path just has no interface.

### Docker

The image builds the browser interface, installs the locked Python dependencies, creates the schema on first boot and runs as uid 10001.

```bash
docker build -t sgds .
docker run -d --name sgds -p 8000:8000 -v sgds-data:/data sgds
```

Open `http://localhost:8000` and create the first administrator on the setup page. The `/data` volume holds `sgds.db` and `storage/blobs`; back up the whole volume, not just the database. Run one container per database.

Images are published to GHCR from `main` as `edge`, and from `v*` tags as versioned images plus `latest`:

```bash
docker run -d --name sgds -p 8000:8000 -v sgds-data:/data \
  ghcr.io/spice-protein/gui_document_server:latest
```

Set `SGDS_SECURE_COOKIES=true` when a reverse proxy terminates HTTPS. See [docs/deployment.md](docs/deployment.md) for the proxy, backup and upgrade steps.

## Configuration

Settings come from environment variables with the `SGDS_` prefix, or from a `.env` file.

| Variable | Default | Meaning |
|---|---|---|
| `SGDS_DATABASE_URL` | `sqlite+aiosqlite:///./sgds.db` | SQLite database file |
| `SGDS_STORAGE_DIR` | `./storage` | Blob directory |
| `SGDS_FRONTEND_DIR` | `./server_front/build` | Browser build served at `/` |
| `SGDS_SECURE_COOKIES` | `false` | Set to `true` when served over HTTPS |
| `SGDS_SESSION_DAYS` | `7` | Browser session lifetime |
| `SGDS_DEFAULT_LOCK_TTL` | `180` | Default edit lease in seconds |
| `SGDS_MAX_UPLOAD_MB` | `2048` | Upload limit per file |
| `SGDS_EVENT_POLL_SECONDS` | `2` | Change-feed polling interval |

See [docs/deployment.md](docs/deployment.md) for the full list, systemd, HTTPS and backups.

## Boards and threads

![Board](docs/assets/board.png)

Threads keep the reasoning next to the files it belongs to. Boards organise lab work: a card carries a revision, a move into a `done` column stamps `completed_at`, and WIP limits reject a move unless the client explicitly forces it.

The Inventory page holds the strains, plasmids, primers, reagents and samples behind that work, shared by every account instead of scoped to a library. SPICE GUI reads and writes the same records, so a primer added at the bench shows up in the browser and vice versa.

![Thread](docs/assets/thread.png)

## Documentation

| Document | Contents |
|---|---|
| [docs/api.md](docs/api.md) | HTTP API: authentication, libraries, documents, versions, leases, threads, boards, inventory, events |
| [docs/deployment.md](docs/deployment.md) | Production setup, reverse proxy, data layout, backups, upgrades |
| [server_front/README.md](server_front/README.md) | Browser interface routes and development |
| `/api/docs` | Interactive OpenAPI reference from a running server |

## Development

```bash
uv sync
uv run ruff format src tests
uv run ruff check src tests
uv run pytest

cd server_front
pnpm install
pnpm check
pnpm build
```

The test suite creates a temporary SQLite database and blob directory per test and covers setup, invitations, permissions, streaming upload, leases, version conflicts, folders, threads, boards, admin settings, audit and storage garbage collection.

## Security model

- File content is token-only. Browser sessions are for metadata and collaboration.
- Passwords use Argon2id. API tokens and session tokens are stored as hashes; a new token is printed once.
- Browser mutations require the `X-SGDS-CSRF` header in addition to the HttpOnly session cookie.
- Put SGDS behind HTTPS and set `SGDS_SECURE_COOKIES=true` before exposing it beyond a trusted network.
- Back up the database and the blob directory together. A database without its blobs is not a backup.

SGDS is at version 0.1. The HTTP API is usable but may change between releases.

## License

Apache-2.0. See [LICENSE](LICENSE).
