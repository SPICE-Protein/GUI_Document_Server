# Deployment

SGDS is one Python process plus two data paths: a SQLite database and a blob directory. It does not need Redis, Postgres or object storage. This guide covers a Linux host behind HTTPS.

## Install

Install Python 3.13, [uv](https://docs.astral.sh/uv/) and, if you build the browser interface on the server, Node.js 22 with pnpm.

```bash
sudo useradd --system --home /opt/sgds --shell /usr/sbin/nologin sgds
sudo mkdir -p /opt/sgds
sudo chown sgds:sgds /opt/sgds
sudo -u sgds git clone <repository> /opt/sgds
cd /opt/sgds
sudo -u sgds uv sync
sudo -u sgds uv run sgds init-db
sudo -u sgds uv run sgds create-admin --email admin@lab.org --lab-name "Zhang Lab"
```

`create-admin` prompts for a password when `--password` is omitted. It prints the new user ID.

Build the browser interface:

```bash
cd /opt/sgds/server_front
sudo -u sgds pnpm install
sudo -u sgds pnpm check
sudo -u sgds pnpm build
```

The output stays in `server_front/build`, which is the default `SGDS_FRONTEND_DIR`.

### Docker

The repository builds a multi-stage image that compiles the browser interface and runs the server as uid 10001. The entrypoint creates the schema on every boot, so first start needs no manual command.

```bash
docker build -t sgds .
docker run -d --name sgds -p 8000:8000 -v sgds-data:/data sgds
```

Prebuilt images live at `ghcr.io/spice-protein/gui_document_server`. `main` publishes `edge`; a `v*` tag publishes `latest` and the version tags. The `/data` volume holds the database and the blob directory; mount it as `/data` and back that volume up as a unit. Pass the other settings with `-e SGDS_SECURE_COOKIES=true` and the rest of the table below.

## Configuration

Copy `.env.example` to `.env` and edit it. Environment variables use the `SGDS_` prefix.

| Variable | Default | Meaning |
|---|---|---|
| `SGDS_DATABASE_URL` | `sqlite+aiosqlite:///./sgds.db` | SQLite database file |
| `SGDS_STORAGE_DIR` | `./storage` | Content-addressed blob directory |
| `SGDS_FRONTEND_DIR` | `./server_front/build` | Browser build |
| `SGDS_SECURE_COOKIES` | `false` | Set `true` behind HTTPS |
| `SGDS_SESSION_DAYS` | `7` | Browser session lifetime |
| `SGDS_DEFAULT_LOCK_TTL` | `180` | Default edit lease in seconds |
| `SGDS_MAX_LOCK_TTL` | `86400` | Maximum lease a client may request |
| `SGDS_MAX_UPLOAD_MB` | `2048` | Upload limit per file |
| `SGDS_EVENT_POLL_SECONDS` | `2` | Change-feed polling interval |
| `SGDS_CORS_ORIGINS` | localhost dev origins | Comma-separated origins for tooling |

Run one process. SQLite handles the concurrency of a lab server, but multiple Uvicorn workers would duplicate background work and complicate the change feed.

## systemd

```ini
[Unit]
Description=SPICE GUI Document Server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=sgds
Group=sgds
WorkingDirectory=/opt/sgds
EnvironmentFile=/opt/sgds/.env
ExecStart=/opt/sgds/.venv/bin/sgds serve --host 127.0.0.1 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now sgds
sudo systemctl status sgds
journalctl -u sgds -f
```

Bind to `127.0.0.1` when a reverse proxy is in front. Bind to a Tailscale or LAN address only when clients connect directly.

## HTTPS

Terminate TLS at a reverse proxy and set `SGDS_SECURE_COOKIES=true` in `.env`. The browser interface uses a SameSite=Lax session cookie, so keep the API and the UI on one origin.

Caddy:

```caddyfile
files.lab.example.org {
    reverse_proxy 127.0.0.1:8000
}
```

Nginx:

```nginx
server {
    listen 443 ssl;
    server_name files.lab.example.org;
    client_max_body_size 2048m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
    }
}
```

`proxy_buffering off` matters for the SSE change feed. Raise `client_max_body_size` to match `SGDS_MAX_UPLOAD_MB`.

`SGDS_CORS_ORIGINS` exists for the Vite dev server and other tooling. It is not a substitute for same-origin cookie auth in production.

## Data layout

```
/opt/sgds/sgds.db          SQLite database (WAL)
/opt/sgds/sgds.db-wal      write-ahead log
/opt/sgds/storage/blobs/   content-addressed file bytes
/opt/sgds/storage/tmp/     upload staging
```

Keep `.env`, `sgds.db*` and `storage/` together. The database stores the blob hashes; blobs without the database cannot be reassembled and the database without blobs cannot serve files.

## Backups

The safest backup stops writes briefly:

```bash
sudo systemctl stop sgds
sudo tar -C /opt/sgds -czf /backup/sgds-$(date +%F).tar.gz sgds.db sgds.db-wal sgds.db-shm storage .env
sudo systemctl start sgds
```

For an online copy, use SQLite's backup command and copy the blob directory afterwards:

```bash
sudo -u sgds sqlite3 /opt/sgds/sgds.db ".backup '/backup/sgds.db'"
sudo rsync -a /opt/sgds/storage/ /backup/storage/
```

Run `POST /api/admin/storage/gc` from the admin UI or with an admin token after deleting many files. It removes blobs that no document or version references.

## Upgrades

```bash
sudo systemctl stop sgds
sudo tar -C /opt/sgds -czf /backup/sgds-before-upgrade.tar.gz sgds.db storage .env
sudo -u sgds git -C /opt/sgds pull
cd /opt/sgds
sudo -u sgds uv sync
cd server_front
sudo -u sgds pnpm install
sudo -u sgds pnpm build
sudo systemctl start sgds
```

The schema is created by `sgds init-db`. Back up before upgrading; this project does not ship migrations yet.

## Security checklist

- Serve over HTTPS and set `SGDS_SECURE_COOKIES=true`.
- Keep self-registration `invite` or `closed` unless the network is trusted.
- Use one API token per client and rotate it when a laptop is lost.
- Run as a dedicated user with write access only to the data directory.
- Back up the database and blobs together, and test a restore.
- Do not expose the server on the public internet without a proxy and firewall. It has no rate limiting.
