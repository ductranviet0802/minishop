from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def create_engine_and_session_factory(
    url: URL | str | None = None,
) -> tuple[Engine, sessionmaker[Session]]:
    if url is None:
        from app.config import database_url

        url = database_url()
    engine = create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"options": "-c timezone=UTC", "connect_timeout": 3},
        hide_parameters=True,
    )
    return engine, sessionmaker(engine, expire_on_commit=False)


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session
