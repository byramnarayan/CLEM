"""Alembic uses the same database address and tables as the app."""
from alembic import context
from sqlalchemy import text

import app.models  # noqa: F401  (this registers the tables)
from app.core.database import SCHEMA, Base, get_engine


def _ours(name, kind, parents) -> bool:
    return name == SCHEMA if kind == "schema" else True


with get_engine().connect() as connection:
    connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"'))
    connection.commit()
    context.configure(
        connection=connection, target_metadata=Base.metadata, include_schemas=True,
        include_name=_ours, version_table_schema=SCHEMA,
    )
    with context.begin_transaction():
        context.run_migrations()
