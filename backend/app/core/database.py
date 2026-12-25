"""Database connection. CLEM keeps its tables in their own schema, called "clem"."""
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

from sqlalchemy import Connection, Engine, MetaData, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

SCHEMA = "clem"
CHANGE_LOCK = 7_345_001  # any fixed number. Every backend that shares the database uses the same one
LOCK_WAIT = "20s"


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


def take_change_lock(connection: Session | Connection) -> None:
    """
    One change at a time, in all backends. Take it before the first read of a change.

    The lock belongs to the transaction, not to the connection, so it also works with a pooled address.
    The database lets it go when the transaction ends, also after an error.
    """
    connection.execute(text(f"SET LOCAL lock_timeout = '{LOCK_WAIT}'"))
    connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": CHANGE_LOCK})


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


_steps: ContextVar[Session | None] = ContextVar("steps", default=None)


@contextmanager
def reading_own_steps(session: Session) -> Iterator[None]:
    """For a change with several steps: a later step must see what an earlier one did before it is saved."""
    before = _steps.set(session)
    try:
        yield
    finally:
        _steps.reset(before)


def read_together(*queries: Callable[[Session], object]) -> list:
    """Run independent reads at the same time. This matters when the database is far away."""
    own = _steps.get()
    if own is not None:  # other connections cannot see steps that are not saved yet
        own.flush()
        return [query(own) for query in queries]

    def run(query: Callable[[Session], object]) -> object:
        # Autocommit saves two trips to the database for each query.
        with Session(_reader_engine(), expire_on_commit=False) as session:
            return query(session)

    return list(_readers.map(run, queries))
