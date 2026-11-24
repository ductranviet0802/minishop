from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection

from app.database import create_engine_and_session_factory
from app.models import Base

config = context.config
if (
    config.attributes.get("connection") is None
    and config.config_file_name is not None
    and config.get_section("loggers") is not None
):
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def run_offline_migrations() -> None:
    configured_url = config.get_main_option("sqlalchemy.url")
    if configured_url is None:
        from app.config import database_url

        configured_url = database_url()
    context.configure(
        url=configured_url, target_metadata=Base.metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()


def migrate_connection(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_name=include_migration_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def include_migration_object(name: str | None, type_: str, _parents: dict) -> bool:
    # The provisioning role owns the installer marker outside Alembic.
    return type_ != "table" or name != "minishop_environment"


def run_online_migrations() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        migrate_connection(connection)
        return

    engine, _ = create_engine_and_session_factory(
        config.get_main_option("sqlalchemy.url")
    )
    try:
        with engine.connect() as new_connection:
            migrate_connection(new_connection)
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_offline_migrations()
else:
    run_online_migrations()
