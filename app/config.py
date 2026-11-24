import os
from pathlib import Path

from sqlalchemy import URL


def database_url() -> URL:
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
