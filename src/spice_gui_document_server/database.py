"""Async SQLite engine, session factory and schema creation."""

from collections.abc import AsyncIterator

from sqlalchemy import event, inspect, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def create_engine(database_url: str) -> AsyncEngine:
    engine = create_async_engine(database_url, future=True)

    if database_url.startswith("sqlite"):

        @event.listens_for(engine.sync_engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _record) -> None:  # type: ignore[no-untyped-def]
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()

    return engine


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


def _upgrade_schema(connection) -> None:  # type: ignore[no-untyped-def]
    """Apply additive changes that `create_all` cannot make to existing tables.

    The project has no migration framework; this covers the one column added
    after the first release. Fresh databases already have it from create_all().
    """
    if connection.dialect.name != "sqlite":
        return
    columns = {column["name"] for column in inspect(connection).get_columns("users")}
    if "orcid" not in columns:
        connection.execute(text("ALTER TABLE users ADD COLUMN orcid VARCHAR(19)"))
    connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_orcid ON users (orcid)"))


async def create_schema(engine: AsyncEngine) -> None:
    # Importing the model package registers every table on Base.metadata.
    from . import models  # noqa: F401

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.run_sync(_upgrade_schema)


async def session_scope(factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with factory() as session:
        yield session
