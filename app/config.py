import os
from pathlib import Path

from sqlalchemy import URL
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


def _hosted_database_url(value: str) -> URL:
    error = "MINISHOP_DATABASE_URL must be a PostgreSQL URL with a host and database name"
    try:
        url = make_url(value.strip())
    except (ArgumentError, ValueError):
        raise ValueError(error) from None
    supported_drivers = {"postgresql", "postgres", "postgresql+psycopg"}
    if url.drivername not in supported_drivers or not (url.host and url.database):
        raise ValueError(error)
    return url.set(drivername="postgresql+psycopg")


def database_url() -> URL:
    hosted_url = os.getenv("MINISHOP_DATABASE_URL")
    if hosted_url is not None:
        return _hosted_database_url(hosted_url)

    password_path = Path(os.environ["MINISHOP_DB_PASSWORD_FILE"])
    password = password_path.read_text(encoding="utf-8").rstrip("\r\n")
    if not password:
        raise ValueError("The database password file is empty")

    return URL.create(
        "postgresql+psycopg",
        username=os.environ["MINISHOP_DB_USER"],
        password=password,
        host=os.environ["MINISHOP_DB_HOST"],
        port=int(os.environ.get("MINISHOP_DB_PORT", "5432")),
        database=os.environ["MINISHOP_DB_NAME"],
    )
