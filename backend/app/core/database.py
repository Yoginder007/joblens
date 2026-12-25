"""
Database engine, session factory, and declarative Base.

The engine is created lazily (on first session), not at import time — so models
and tooling can be imported without a live DB or driver present.

Two backends share the same models via dialect-aware column types
(see ``app.core.types``):
  - PostgreSQL (production): schema owned by Alembic migrations.
  - SQLite (local dev): schema created on startup via ``init_db()``.
"""
from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

_engine: Engine | None = None
_session_factory: sessionmaker | None = None


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        settings = get_settings()
        if settings.is_sqlite:
            _engine = create_engine(
                settings.database_url,
                echo=False,
                connect_args={"check_same_thread": False},
            )

            @event.listens_for(_engine, "connect")
            def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA foreign_keys=ON")
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA synchronous=NORMAL")  # safe with WAL, and much faster
                cur.close()
        else:
            _engine = create_engine(
                settings.database_url,
                echo=False,
                pool_size=settings.DB_POOL_SIZE,
                max_overflow=settings.DB_MAX_OVERFLOW,
                pool_pre_ping=True,
                pool_recycle=300,  # Neon drops idle connections after five minutes
                connect_args={"connect_timeout": 10},
            )

            # Per transaction, not as a connection option: Neon's pooled address
            # refuses those.
            @event.listens_for(_engine, "begin")
            def _limit_query_time(conn):
                conn.exec_driver_sql(f"SET LOCAL statement_timeout = '{settings.DB_STATEMENT_TIMEOUT_S}s'")
    return _engine


def _factory() -> sessionmaker:
    global _session_factory
    if _session_factory is None:
        # The tables refer to each other by name, so a query needs to know all of them,
        # whichever part of the app has been loaded.
        from app.db import base  # noqa: F401

        _session_factory = sessionmaker(
            bind=get_engine(), autocommit=False, autoflush=False
        )
    return _session_factory


def SessionLocal() -> Session:
    """Create a new session (used by Celery tasks outside the request cycle)."""
    return _factory()()


def init_db() -> None:
    """Create the tables of a local SQLite file. Postgres gets them from Alembic."""
    from app.db import base  # noqa: F401  (registers all models on metadata)

    engine = get_engine()
    Base.metadata.create_all(engine)
    # create_all never changes a table that exists, so an old file would only
    # fail later, with a confusing error.
    existing = inspect(engine)
    for table in Base.metadata.sorted_tables:
        if {column["name"] for column in existing.get_columns(table.name)} != set(table.columns.keys()):
            raise RuntimeError(
                f"{engine.url.database} was made by an older version of JobLens. "
                "Delete that file, then fill a new one: python ../scripts/seed_local.py"
            )


def get_db() -> Iterator[Session]:
    """FastAPI dependency: yields a session, rolls back on error, always closes."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
