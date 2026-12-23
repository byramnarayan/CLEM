"""Database connection. CLEM keeps its tables in their own schema, called "clem"."""
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, MetaData, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

SCHEMA = "clem"


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().sqlalchemy_url,
        pool_size=8,
        max_overflow=8,
        pool_pre_ping=True,
        pool_recycle=240,  # Neon closes idle connections
        # Neon's pooler does not keep prepared statements between transactions.
        connect_args={"prepare_threshold": None, "connect_timeout": 15},
    )


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    """One transaction: everything is saved, or nothing is."""
    with _session_factory()() as session, session.begin():
        yield session


@contextmanager
def read_only_scope() -> Iterator[Session]:
    """The database itself refuses writes here. The AI agent only ever gets this."""
    with _session_factory()() as session, session.begin():
        session.execute(text("SET TRANSACTION READ ONLY"))
        yield session


@lru_cache
def _reader_engine() -> Engine:
    return get_engine().execution_options(isolation_level="AUTOCOMMIT")


_readers = ThreadPoolExecutor(max_workers=8, thread_name_prefix="db-read")


def read_together(*queries: Callable[[Session], object]) -> list:
    """Run independent reads at the same time. This matters when the database is far away."""

    def run(query: Callable[[Session], object]) -> object:
        # Autocommit saves two trips to the database for each query.
        with Session(_reader_engine(), expire_on_commit=False) as session:
            return query(session)

    return list(_readers.map(run, queries))
