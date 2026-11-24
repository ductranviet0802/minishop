import os

import pytest
from sqlalchemy import create_engine, text

from app.config import database_url
from app.seed import load_manifest


@pytest.fixture(scope="session")
def engine():
    if os.getenv("MINISHOP_TEST_MODE") != "1":
        pytest.skip("Run against the provisioned integration DB in an isolated Compose project")
    expected_project = os.getenv("MINISHOP_COMPOSE_PROJECT")
    assert expected_project, "A test project name is required"
    assert os.getenv("MINISHOP_DB_NAME") == "minishop_integration"
    assert os.getenv("MINISHOP_DB_USER") == "minishop_test"

    db = create_engine(database_url(), pool_pre_ping=True)
    try:
        with db.connect() as connection:
            assert 170000 <= int(connection.scalar(text("SHOW server_version_num"))) < 180000
            assert connection.execute(text("SELECT current_database(), current_user")).one() == (
                "minishop_integration", "minishop_test",
            )
            assert connection.execute(text(
                "SELECT project, mode FROM public.minishop_environment WHERE singleton"
            )).one() == (expected_project, "integration")
        yield db
    finally:
        db.dispose()


@pytest.fixture(scope="session")
def manifest():
    return load_manifest()
