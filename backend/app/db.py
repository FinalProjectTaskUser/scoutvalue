"""SQLAlchemy 2 engine / session factory and the FastAPI DB dependency."""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from . import config


class Base(DeclarativeBase):
    """Declarative base shared by all ORM models."""


def make_engine(url: str | None = None) -> Engine:
    """Create an engine; `pool_pre_ping` survives Postgres restarts during the demo."""
    return create_engine(url or config.DATABASE_URL, pool_pre_ping=True)


# Engine creation is lazy with respect to connections: nothing touches the DB until
# the first query, so importing this module never fails even if Postgres is down.
engine: Engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed afterwards."""
    with SessionLocal() as session:
        yield session
