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


def _upgrade_inventory_scope(connection) -> None:  # type: ignore[no-untyped-def]
    """Drop `inventory_items.library_id`: the inventory is server-wide.

    SQLite cannot drop a column that carries a foreign key, so the table is
    rebuilt from the current model metadata with the same rows. Fresh databases
    already have the final shape and return here.
    """
    from sqlalchemy import MetaData
    from sqlalchemy.schema import CreateIndex

    from .models import InventoryItem

    inspector = inspect(connection)
    if "inventory_items" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("inventory_items")}
    if "library_id" not in columns:
        return

    table = InventoryItem.__table__
    # The shadow metadata needs the tables the foreign keys point at; only the
    # inventory table itself is created.
    shadow_metadata = MetaData()
    Base.metadata.tables["users"].to_metadata(shadow_metadata)
    shadow = table.to_metadata(shadow_metadata, name="inventory_items_global")
    # Index names are database-wide; the old table still owns them.
    for index in list(shadow.indexes):
        shadow.indexes.discard(index)
    shadow.create(connection)
    names = ", ".join(f'"{column.name}"' for column in shadow.columns)
    connection.execute(text(f"INSERT INTO inventory_items_global ({names}) SELECT {names} FROM inventory_items"))
    connection.execute(text("DROP TABLE inventory_items"))
    connection.execute(text("ALTER TABLE inventory_items_global RENAME TO inventory_items"))
    for index in table.indexes:
        connection.execute(CreateIndex(index))


def _upgrade_schema(connection) -> None:  # type: ignore[no-untyped-def]
    """Apply changes that `create_all` cannot make to existing tables.

    The project has no migration framework; each step checks the current shape
    first, so running this on every start is safe.
    """
    if connection.dialect.name != "sqlite":
        return
    columns = {column["name"] for column in inspect(connection).get_columns("users")}
    if "orcid" not in columns:
        connection.execute(text("ALTER TABLE users ADD COLUMN orcid VARCHAR(19)"))
    connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_orcid ON users (orcid)"))
    _upgrade_inventory_scope(connection)


async def create_schema(engine: AsyncEngine) -> None:
    # Importing the model package registers every table on Base.metadata.
    from . import models  # noqa: F401

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.run_sync(_upgrade_schema)


async def session_scope(factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with factory() as session:
        yield session
