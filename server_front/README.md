# SGDS web interface

The browser interface for SPICE GUI Document Server. SvelteKit 5 with Tailwind CSS and shadcn-svelte, served by FastAPI from the same origin as `/api`.

The web client manages metadata and collaboration. It never uploads, previews or downloads file bytes; SPICE GUI does that with an API token.

## Routes

| Route | What it covers |
|---|---|
| `/` | Library cards, document and task totals, recent activity |
| `/libraries` | Create libraries and open their files, threads, boards, inventory and members |
| `/libraries/{id}/files` | Folder tree, metadata, rename, move, delete, version history, live edit leases |
| `/libraries/{id}/threads` | Categories, threads, replies, read markers, attachments, moderation |
| `/libraries/{id}/boards` | Columns, WIP limits, drag-and-drop tasks, checklists, comments |
| `/libraries/{id}/inventory` | Shared strains, plasmids, primers, reagents and samples |
| `/admin` | Server identity, registration mode, invites, accounts, audit log, sessions, storage GC |
| `/account` | Profile (name and login email), password, API tokens |

## Development

Terminal one, from the repository root:

```bash
uv run sgds serve
```

Terminal two:

```bash
pnpm install
pnpm dev
```

Vite proxies `/api` to `http://127.0.0.1:8000`, which keeps the session cookie same-origin. If you move the API, update `vite.config.ts` and `SGDS_CORS_ORIGINS` together.

## Checks and build

```bash
pnpm check
pnpm build
```

`pnpm build` writes a static site to `server_front/build` with `index.html` as the fallback document. FastAPI serves real files from that directory and falls back to `index.html` for client-side routes, leaving `/api/*` alone.

## Auth

Mutating browser requests send the `sgds_session` cookie plus `X-SGDS-CSRF`. `src/lib/api/client.ts` attaches both. API tokens are created on the Account page, shown once, and stored by SPICE GUI; the browser keeps only the CSRF token and session.

The first visit redirects to `/setup` when the database has no accounts, otherwise to `/login`. Registration follows the server's mode: invite, open or closed.
