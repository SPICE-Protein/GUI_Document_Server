# HTTP API

SGDS exposes a JSON API under `/api`. The running server also serves interactive OpenAPI documentation at `/api/docs` and the schema at `/api/openapi.json`.

## Authentication

Two kinds of credentials reach the API:

| Credential | Used by | Header |
|---|---|---|
| Browser session | The SGDS web interface | `sgds_session` HttpOnly cookie plus `X-SGDS-CSRF` on mutations |
| API token | SPICE GUI and scripts | `Authorization: Bearer sgds_<public id>_<secret>` |

API tokens are not subject to CSRF checks. They are created under **Account** in the browser or with `sgds create-token`. The raw secret is shown once; the database stores only a SHA-256 hash. Tokens carry a scope list (`documents:read`, `documents:write`, `threads:read`, `threads:write`, `boards:read`, `boards:write`, `libraries:read`) or `*`.

### Session flow

`POST /api/auth/login` with `{"username": "<email>", "password": "..."}` sets the session cookie and returns the user, a CSRF token and the session expiry. Every mutation made with that cookie must repeat the token in `X-SGDS-CSRF`. `GET /api/auth/me` returns the current user, auth kind and CSRF token.

`POST /api/auth/setup` creates the first administrator and optionally sets the lab name. It succeeds once; later attempts return `409`.

Registration follows the server's `registration_mode`:

| Mode | Behaviour |
|---|---|
| `invite` | Default. `POST /api/auth/register` requires a live invitation code. |
| `open` | Anyone who can reach the server may register. |
| `closed` | No self-registration. Administrators create accounts. |

Invitations are created with `POST /api/admin/invites` and take a note, expiry, use limit, role and optionally a library to join. Codes look like `SGDS-XXXXXX-XXXXXX`, are stored uppercase and matched case-insensitively. Redemption increments the use count atomically, so a code with `max_uses: 1` cannot be spent twice.

## Server identity

`GET /api/server` is public and returns `setup_required`, `lab_name`, `server_name`, `description`, `accent_color`, the registration mode and the version.

Administrators update identity at `PATCH /api/admin/settings`:

```json
{
  "lab_name": "Zhang Lab",
  "server_name": "Zhang Lab Files",
  "description": "Protocols, figures and raw data",
  "accent_color": "#0f766e",
  "registration_mode": "invite"
}
```

`GET /api/auth/me` returns the signed-in account, including `orcid` (`null` when unset). `PATCH /api/auth/me` accepts `display_name`, `email` and `orcid`; an empty `orcid` clears the link, and an iD already used by another account returns `409`. The iD is checksum-checked, self-declared (no OAuth), and SPICE GUI copies it into its local identity on connect.

## Libraries and members

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/libraries` | Libraries the caller can see |
| `POST` | `/api/libraries` | Create a library (`name`, `description`) |
| `GET` | `/api/libraries/{id}` | Library detail with member, document, folder, thread, post, board, task and byte counts |
| `PATCH` | `/api/libraries/{id}` | Rename or change the description (owner) |
| `DELETE` | `/api/libraries/{id}` | Delete the library (owner) |
| `GET` | `/api/libraries/{id}/members` | Members and roles |
| `POST` | `/api/libraries/{id}/members` | Add a member (`user_id`, `role`) |
| `PATCH` | `/api/libraries/{id}/members/{user_id}` | Change a role |
| `DELETE` | `/api/libraries/{id}/members/{user_id}` | Remove a member |
| `GET` | `/api/libraries/{id}/stats` | Storage totals by document kind |

Roles are `viewer`, `editor` and `owner`. Reading needs viewer, content changes need editor, membership and library settings need owner.

## Folders

Folders form a tree inside a library.

| Method | Path |
|---|---|
| `GET` | `/api/libraries/{id}/folders` |
| `POST` | `/api/libraries/{id}/folders` (`name`, optional `parent_id`) |
| `GET` | `/api/folders/{id}` |
| `PATCH` | `/api/folders/{id}` |
| `DELETE` | `/api/folders/{id}` |
| `GET` | `/api/libraries/{id}/tree` |

Deleting a non-empty folder returns `409` unless `?recursive=true` is passed. The subtree is soft-deleted and its edit leases are released.

## Documents

Metadata is available to browser sessions. Bytes are not.

| Method | Path | Auth |
|---|---|---|
| `GET` | `/api/libraries/{id}/documents` | Session or token |
| `POST` | `/api/libraries/{id}/documents` | Token only |
| `GET` | `/api/documents/{id}` | Session or token |
| `PATCH` | `/api/documents/{id}` | Session or token (rename, move, note) |
| `DELETE` | `/api/documents/{id}` | Session or token (soft delete) |

Upload with `multipart/form-data` at `POST /api/libraries/{id}/documents`:

- `file`: the bytes
- `folder_id`: optional destination folder
- `name`: optional override for the filename
- `note`: optional free text

The server hashes while streaming, deduplicates by SHA-256 and stores blobs under `storage/blobs/<aa>/<bb>/<sha256>`.

### Content

`GET /api/documents/{id}/content` returns the current bytes. It accepts an API token only. `If-None-Match` with the current version returns `304`.

Writes use `PUT /api/documents/{id}/content` with:

- `X-SGDS-Lock: <lock_id>:<secret>`
- `If-Match: "<version>"`
- the replacement bytes as the body, with a `Content-Type`

### Versions

Every successful write appends an immutable `DocumentVersion`.

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/documents/{id}/versions` | Metadata, session or token |
| `GET` | `/api/documents/{id}/versions/{n}/content` | Bytes, token only |
| `POST` | `/api/documents/{id}/versions/{n}/restore` | Copies an old revision forward as a new version; needs the lock header and `If-Match` |

## Edit leases

SGDS uses WebDAV-style leases rather than silent last-write-wins.

1. `POST /api/documents/{id}/lock` returns `{lock, secret, lock_header}`. `lock_header` is `lock_id:secret`.
2. Send `X-SGDS-Lock: <lock_header>` on every write.
3. Heartbeat with `POST /api/documents/{id}/lock/heartbeat` before the TTL expires.
4. Release with `DELETE /api/documents/{id}/lock`.

`GET /api/locks` lists live leases. An administrator can force-release one through `DELETE /api/admin/locks/{lock_id}`.

Status codes for content writes are intentional:

| Status | Meaning |
|---|---|
| `410` | The lease already expired |
| `412` | `If-Match` does not match the current version |
| `423` | The lease belongs to another client or expired |
| `428` | `If-Match` or `X-SGDS-Lock` is missing |
| `409` | Another user holds a live lease |

## Threads

Threads live in a library and are readable by library viewers.

| Method | Path |
|---|---|
| `GET`, `POST` | `/api/libraries/{id}/thread-categories` |
| `PATCH`, `DELETE` | `/api/thread-categories/{id}` |
| `GET`, `POST` | `/api/libraries/{id}/threads` |
| `GET`, `PATCH`, `DELETE` | `/api/threads/{id}` |
| `POST` | `/api/threads/{id}/posts` |
| `PATCH`, `DELETE` | `/api/posts/{id}` |
| `POST` | `/api/threads/{id}/read` |

Posts are Markdown and may reference document UUIDs as attachments. The API returns attachment metadata only, never bytes. Pinning, locking and solving require a library editor.

## Boards and tasks

Boards are lab project boards. A board owns its columns: `id`, `name`, `color`, `wip_limit`, `dod` and `done`.

| Method | Path |
|---|---|
| `GET`, `POST` | `/api/libraries/{id}/boards` |
| `GET`, `PATCH`, `DELETE` | `/api/boards/{id}` |
| `GET`, `POST` | `/api/boards/{id}/tasks` |
| `GET`, `PATCH`, `DELETE` | `/api/tasks/{id}` |
| `POST` | `/api/tasks/{id}/move` |
| `GET`, `POST` | `/api/tasks/{id}/comments` |
| `PATCH`, `DELETE` | `/api/comments/{id}` |
| `GET` | `/api/tasks/{id}/events` |

Cards carry a `rev`. Every update and move echoes the current revision; a stale revision returns `409` with the fresh card so the client can merge. Moving into a `done` column stamps `completed_at`; leaving it clears the stamp. A WIP limit rejects a move with `409` unless the body sets `force: true`.

## Inventory

Inventory items belong to a library. Viewers read; editors create, update, import and delete. Deletes are soft. `location` is an object with optional `freezer`, `rack`, `box` and `position` keys.

| Method | Path |
|---|---|
| `GET`, `POST` | `/api/libraries/{id}/inventory` |
| `POST` | `/api/libraries/{id}/inventory/import` |
| `GET`, `PATCH`, `DELETE` | `/api/inventory/{id}` |

`GET` accepts `kind`, `status` and `q` filters and returns `items`, `total` and `total_quantity`. Create and import accept an optional client `id` (letters, digits, `_` and `-`, up to 40 characters) so desktop records keep their lineage; a create with an id already in use returns `409`, while import upserts by id.

## Change feed

`GET /api/events?since=<id>&library_id=<id>` reads the persisted feed. `GET /api/events/stream` keeps an SSE connection open with `event: change` frames. The stream accepts the session cookie or `?token=` for EventSource clients that cannot set headers. Events cover documents, folders, locks, threads, posts, boards, tasks, membership and server settings.

## Account administration

| Method | Path | Purpose |
|---|---|---|
| `GET`, `POST` | `/api/users` | List or create accounts (admin) |
| `GET`, `PATCH`, `DELETE` | `/api/users/{id}` | Inspect, update, disable or delete |
| `POST` | `/api/users/{id}/password` | Reset a password |
| `GET` | `/api/tokens` | Current user's tokens |
| `POST` | `/api/tokens` | Create a token |
| `POST` | `/api/tokens/{id}/rotate` | Replace the secret |
| `DELETE` | `/api/tokens/{id}` | Revoke |
| `GET` | `/api/admin/audit` | Audit log |
| `GET` | `/api/admin/sessions` | Browser sessions |
| `DELETE` | `/api/admin/sessions/{id}` | Sign out a session |
| `POST` | `/api/admin/storage/gc` | Remove unreferenced blobs |

`PATCH /api/auth/me` changes the signed-in user's display name and login email. `POST /api/auth/password` changes the password and signs out the other sessions.

## Errors

Errors are JSON: `{"detail": "..."}` or a structured object for conflicts. Common statuses:

| Status | Meaning |
|---|---|
| `400` | Invalid request or unknown scope |
| `401` | Missing or expired credentials |
| `403` | Authenticated but not allowed, or bad CSRF token |
| `404` | Resource not found |
| `409` | Name, email, revision, WIP or folder conflict |
| `410` | Expired lease |
| `412` | Stale `If-Match` |
| `423` | Lease held by another client |
| `428` | Required precondition header missing |
