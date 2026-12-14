"""Alembic environment. The connection is passed in by docuflow.db.session.run_migrations;
for `alembic revision --autogenerate` during development, the URL comes from settings."""

from alembic import context

from docuflow.db.models import Base

config = context.config
target_metadata = Base.metadata


def run() -> None:
    connection = config.attributes.get("connection")
    if connection is None:
        from docuflow.config import get_settings
        from docuflow.db.session import make_engine

        with make_engine(get_settings().db_url).begin() as connection:
            _migrate(connection)
    else:
        _migrate(connection)


def _migrate(connection) -> None:  # type: ignore[no-untyped-def]
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


run()
