"""`sgds` command line: serve, schema, accounts and tokens."""

import argparse
import asyncio
import getpass
import sys

from .config import Settings, get_settings
from .database import create_engine, create_schema, create_session_factory
from .models import User
from .services.security import hash_password, issue_token
from .services.server_settings import get_or_create
from .services.storage import BlobStore


def _settings() -> Settings:
    return get_settings()


async def _init_db(settings: Settings) -> None:
    engine = create_engine(settings.database_url)
    await create_schema(engine)
    await engine.dispose()


async def _create_admin(settings: Settings, username: str, password: str, display_name: str, lab_name: str | None) -> str:
    from sqlalchemy import select

    engine = create_engine(settings.database_url)
    await create_schema(engine)
    factory = create_session_factory(engine)
    async with factory() as db:
        existing = await db.scalar(select(User).where(User.username == username.lower()))
        if existing is not None:
            await engine.dispose()
            raise SystemExit(f"user {username!r} already exists")
        user = User(
            username=username.lower(),
            display_name=display_name or username,
            password_hash=hash_password(password),
            role="admin",
        )
        db.add(user)
        await db.flush()
        profile = await get_or_create(db)
        if lab_name:
            profile.lab_name = lab_name
        profile.updated_by = user.id
        await db.commit()
        user_id = user.id
    await engine.dispose()
    return user_id


async def _create_token(settings: Settings, username: str, name: str, scopes: list[str], days: int | None) -> str:
    from datetime import timedelta

    from sqlalchemy import select

    from .models import ApiToken
    from .models.base import utcnow

    engine = create_engine(settings.database_url)
    await create_schema(engine)
    factory = create_session_factory(engine)
    async with factory() as db:
        user = await db.scalar(select(User).where(User.username == username.lower()))
        if user is None:
            await engine.dispose()
            raise SystemExit(f"user {username!r} not found")
        issued = issue_token()
        token = ApiToken(
            user_id=user.id,
            name=name,
            prefix=issued.prefix,
            secret_hash=issued.secret_hash,
            scopes=scopes or ["documents:read", "documents:write"],
            expires_at=(utcnow() + timedelta(days=days)) if days else None,
        )
        db.add(token)
        await db.commit()
        raw = issued.token
    await engine.dispose()
    return raw


async def _reset_password(settings: Settings, username: str, password: str) -> None:
    from sqlalchemy import select

    engine = create_engine(settings.database_url)
    await create_schema(engine)
    factory = create_session_factory(engine)
    async with factory() as db:
        user = await db.scalar(select(User).where(User.username == username.lower()))
        if user is None:
            await engine.dispose()
            raise SystemExit(f"user {username!r} not found")
        user.password_hash = hash_password(password)
        await db.commit()
    await engine.dispose()


def app() -> None:
    parser = argparse.ArgumentParser(prog="sgds", description="SPICE GUI Document Server")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="run the HTTP server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    serve.add_argument("--frontend-dir", default=None)

    sub.add_parser("init-db", help="create the database schema")

    admin = sub.add_parser("create-admin", help="create an administrator account")
    admin.add_argument("--email", "--username", dest="email", required=True, help="sign-in email")
    admin.add_argument("--password", default=None)
    admin.add_argument("--display-name", default="")
    admin.add_argument("--lab-name", default=None)

    token = sub.add_parser("create-token", help="issue an API token for a user")
    token.add_argument("--email", "--username", dest="email", required=True, help="sign-in email")
    token.add_argument("--name", default="SPICE GUI")
    token.add_argument("--scope", action="append", default=[])
    token.add_argument("--days", type=int, default=None)

    reset = sub.add_parser("reset-password", help="set a user's password")
    reset.add_argument("--email", "--username", dest="email", required=True, help="sign-in email")
    reset.add_argument("--password", default=None)

    sub.add_parser("storage-path", help="print the configured storage directory")

    args = parser.parse_args()
    settings = _settings()

    if args.command == "serve":
        import uvicorn

        if args.frontend_dir:
            settings.frontend_dir = args.frontend_dir
        uvicorn.run(
            "spice_gui_document_server.main:app",
            host=args.host,
            port=args.port,
            reload=args.reload,
        )
    elif args.command == "init-db":
        asyncio.run(_init_db(settings))
        print("schema ready")
    elif args.command == "create-admin":
        password = args.password or getpass.getpass("Password: ")
        user_id = asyncio.run(_create_admin(settings, args.email, password, args.display_name, args.lab_name))
        print(f"administrator created: {user_id}")
    elif args.command == "create-token":
        raw = asyncio.run(_create_token(settings, args.email, args.name, args.scope, args.days))
        print(raw)
    elif args.command == "reset-password":
        password = args.password or getpass.getpass("New password: ")
        asyncio.run(_reset_password(settings, args.email, password))
        print("password updated")
    elif args.command == "storage-path":
        print(BlobStore(settings.storage_dir).root)
    else:
        parser.print_help()
        sys.exit(2)


if __name__ == "__main__":
    app()
