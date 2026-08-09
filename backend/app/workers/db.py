from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.db import sync_database_url

sync_engine = create_engine(
    sync_database_url(),
    pool_pre_ping=True,
    poolclass=NullPool,
)
SyncSession = sessionmaker(sync_engine, expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    session = SyncSession()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
