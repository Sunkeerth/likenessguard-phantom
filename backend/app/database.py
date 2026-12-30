"""
Database engine and session management (SQLAlchemy 2.0).

PostgreSQL in production, SQLite for local dev/tests.
"""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

_sqlite = settings.database_url.startswith("sqlite")
_connect_args = {"check_same_thread": False} if _sqlite else {}
_pool_kwargs: dict = {} if _sqlite else {
    "pool_size": 10,
    "max_overflow": 20,
    "pool_recycle": 1800,  # recycle connections every 30 min to avoid stale TCP
    "pool_timeout": 30,
}

engine = create_engine(settings.database_url, connect_args=_connect_args,
                       pool_pre_ping=True, **_pool_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base class for all ORM models."""


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: yield a DB session and always close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables if they don't exist.

    Fine for dev/MVP. In production, manage schema changes with Alembic
    migrations instead of create_all().
    """
    from . import models  # noqa: F401  (registers models on Base.metadata)

    Base.metadata.create_all(bind=engine)
