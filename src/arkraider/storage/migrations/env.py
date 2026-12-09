"""Alembic environment.

The application passes its engine in `config.attributes["engine"]` (see
`arkraider.storage.db.migrate`). From the command line (`uv run alembic ...`,
configured in `alembic.ini`) the URL comes from `sqlalchemy.url` or, if that is
empty, from the settings' data directory.
"""

from alembic import context
from sqlalchemy import Engine

from arkraider.storage.db import make_engine, sqlite_url
from arkraider.storage.schema import Base

config = context.config


def _engine() -> Engine:
    engine: Engine | None = config.attributes.get("engine")
    if engine is not None:
        return engine
    url = config.get_main_option("sqlalchemy.url")
    if not url:
        from arkraider.config import Settings

        settings = Settings()
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        url = sqlite_url(settings.data_dir / "arkraider.db")
    return make_engine(url)


def run_migrations() -> None:
    with _engine().connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            render_as_batch=True,  # SQLite cannot ALTER most things in place
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        connection.commit()


run_migrations()
