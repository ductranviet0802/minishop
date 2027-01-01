"""Provision or reset a Mini Shop database from the Compose maintenance container."""

import argparse
import logging
import os
import re
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import Connection, sql
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.config import database_url
from app.database import create_engine_and_session_factory
from app.seed import reset, seed

LOG = logging.getLogger(__name__)
OWNER = "minishop_owner"
PROVISIONER = "minishop_provision"
RUNTIME = "minishop_runtime"
INTEGRATION = "minishop_test"
PRODUCT_TABLES = ("products", "customers", "carts", "cart_items", "orders", "order_items")


def flag(name: str) -> bool:
    value = os.getenv(name, "0")
    if value not in {"0", "1"}:
        raise RuntimeError(f"{name} must be 0 or 1")
    return value == "1"


def password(role: str) -> str:
    return Path(f"/run/secrets/{role}_password").read_text(encoding="utf-8").rstrip("\r\n")


def connect(database: str, user: str, role: str) -> Connection:
    return psycopg.connect(
        host=os.environ["MINISHOP_DB_HOST"],
        port=os.environ["MINISHOP_DB_PORT"],
        dbname=database,
        user=user,
        password=password(role),
        connect_timeout=5,
        autocommit=True,
    )


def ensure_role(connection: Connection, name: str, role: str) -> None:
    existing = connection.execute(
        "SELECT rolcanlogin, rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls "
        "FROM pg_roles WHERE rolname = %s",
        (name,),
    ).fetchone()
    if existing is None:
        verifier = connection.pgconn.encrypt_password(
            password(role).encode(), name.encode(), b"scram-sha-256"
        ).decode()
        connection.execute(
            sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(name), sql.Literal(verifier)
            )
        )
    elif existing != (True, False, False, False, False, False):
        raise RuntimeError(f"Unexpected privileges on database role {name}")


def ensure_database(connection: Connection, database: str, owner: str) -> None:
    existing = connection.execute(
        "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s", (database,)
    ).fetchone()
    if existing is None:
        connection.execute(
            sql.SQL("CREATE DATABASE {} OWNER {}").format(
                sql.Identifier(database), sql.Identifier(owner)
            )
        )
    elif existing != (owner,):
        raise RuntimeError(f"Unexpected owner of database {database}")


def ensure_identity(connection: Connection, database: str, project: str, mode: str) -> None:
    with connection.transaction():
        connection.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database)))
        connection.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS public.minishop_environment ("
            "singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton), "
            "project text NOT NULL, mode text NOT NULL "
            "CHECK (mode IN ('lab', 'standard', 'acceptance', 'integration')))"
        )
        connection.execute(
            "INSERT INTO public.minishop_environment (project, mode) VALUES (%s, %s) "
            "ON CONFLICT (singleton) DO NOTHING",
            (project, mode),
        )
        require_identity(connection, database, project, mode)


def require_identity(connection: Connection, database: str, project: str, mode: str) -> None:
    actual = connection.execute(
        "SELECT current_database(), project, mode FROM public.minishop_environment WHERE singleton"
    ).fetchone()
    if actual != (database, project, mode):
        raise RuntimeError("Database name, project or mode differs from the requested environment")


def grant_runtime_connection(connection: Connection, database: str) -> None:
    connection.execute(
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
            sql.Identifier(database), sql.Identifier(RUNTIME)
        )
    )
    connection.execute("GRANT USAGE ON SCHEMA public TO minishop_runtime")
    connection.execute("GRANT SELECT ON public.minishop_environment TO minishop_runtime")
    connection.execute("GRANT SELECT ON public.minishop_environment TO minishop_owner")
    connection.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE minishop_owner IN SCHEMA public "
        "GRANT SELECT ON TABLES TO minishop_runtime"
    )


def grant_runtime_tables(connection: Connection) -> None:
    tables = [sql.Identifier("public", name) for name in PRODUCT_TABLES]
    connection.execute(
        sql.SQL("GRANT SELECT ON {} TO {}").format(sql.SQL(", ").join(tables), sql.Identifier(RUNTIME))
    )
    connection.execute(
        "GRANT INSERT ON public.customers, public.carts, public.cart_items, public.orders, public.order_items "
        "TO minishop_runtime"
    )
    connection.execute("GRANT UPDATE ON public.carts, public.cart_items, public.orders TO minishop_runtime")
    connection.execute("GRANT DELETE ON public.cart_items TO minishop_runtime")
    connection.execute(
        "REVOKE ALL ON public.alembic_version, public.fixture_seed_history FROM minishop_runtime"
    )


def migrate(engine: Engine) -> None:
    with engine.begin() as connection:
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def provision_integration(maintenance: Connection, project: str) -> None:
    ensure_role(maintenance, INTEGRATION, "test")
    ensure_database(maintenance, "minishop_integration", INTEGRATION)
    with connect("minishop_integration", PROVISIONER, "provision") as connection:
        ensure_identity(connection, "minishop_integration", project, "integration")
        connection.execute("GRANT SELECT ON public.minishop_environment TO minishop_test")
    with connect("minishop_integration", INTEGRATION, "test") as connection:
        require_identity(connection, "minishop_integration", project, "integration")
    url = database_url().set(database="minishop_integration", username=INTEGRATION, password=password("test"))
    engine, _ = create_engine_and_session_factory(url)
    try:
        migrate(engine)
        seed(engine)
    finally:
        engine.dispose()


def provision(database: str, project: str, lab: bool, testing: bool) -> None:
    mode = "acceptance" if testing else "lab" if lab else "standard"
    with connect("postgres", PROVISIONER, "provision") as maintenance:
        maintenance.execute("SELECT pg_advisory_lock(hashtext('minishop/bootstrap'))")
        ensure_identity(maintenance, "postgres", project, mode)
        maintenance.execute("REVOKE CONNECT ON DATABASE template1 FROM PUBLIC")
        ensure_role(maintenance, OWNER, "owner")
        ensure_role(maintenance, RUNTIME, "runtime")
        ensure_database(maintenance, database, OWNER)
        with connect(database, PROVISIONER, "provision") as connection:
            ensure_identity(connection, database, project, mode)
            grant_runtime_connection(connection, database)
            engine, _ = create_engine_and_session_factory()
            try:
                migrate(engine)
                if lab:
                    LOG.info("Fixture lab-v1 %s", "applied" if seed(engine) else "already applied")
                grant_runtime_tables(connection)
            finally:
                engine.dispose()
        with connect(database, RUNTIME, "runtime") as connection:
            require_identity(connection, database, project, mode)
        if testing:
            provision_integration(maintenance, project)
        version = maintenance.execute("SHOW server_version").fetchone()[0]
        LOG.info("PostgreSQL %s ready for project=%s database=%s mode=%s", version, project, database, mode)


def maintenance_action(action: str, database: str, project: str, actor: str) -> None:
    with connect(database, OWNER, "owner") as connection:
        require_identity(connection, database, project, "lab")
    if action == "reset":
        LOG.info("Reset requested by actor=%r project=%s database=%s", actor, project, database)
        engine, _ = create_engine_and_session_factory()
        try:
            reset(engine)
        finally:
            engine.dispose()
        LOG.info("Reset completed by actor=%r project=%s database=%s", actor, project, database)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("provision", "check-reset", "reset"))
    parser.add_argument("--project")
    parser.add_argument("--actor")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    LOG.setLevel(logging.INFO)
    try:
        testing = flag("MINISHOP_TEST_MODE")
        lab = flag("MINISHOP_LAB_MODE")
        database = os.environ["MINISHOP_DB_NAME"]
        project = os.environ["MINISHOP_COMPOSE_PROJECT"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project):
            raise RuntimeError("Invalid Compose project identity")
        if database != ("minishop_test" if testing else "minishop"):
            raise RuntimeError("Unexpected database name for this environment")
        if args.action == "provision":
            provision(database, project, lab, testing)
        else:
            if testing or not lab or args.project != project or not args.actor:
                raise RuntimeError("Reset requires lab mode, the exact project and an operator identity")
            maintenance_action(args.action, database, project, args.actor)
    except (ValueError, RuntimeError) as exc:
        LOG.error("Maintenance failed: %s", exc)
        return 1
    except psycopg.Error as exc:
        LOG.error("PostgreSQL administration failed (SQLSTATE %s)", exc.sqlstate or "unavailable")
        return 1
    except (OSError, KeyError, SQLAlchemyError) as exc:
        LOG.error("Database setup failed (%s)", type(exc).__name__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
