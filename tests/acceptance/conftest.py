import os

import httpx
import pytest

from tests.support import API_PREFIX, fixture_row, load_fixture


@pytest.fixture(scope="session")
def origin():
    base_url = os.getenv("ACCEPTANCE_BASE_URL")
    if not base_url:
        pytest.skip("Run the HTTP suite on an isolated Compose test project")
    return base_url.rstrip("/").removesuffix(API_PREFIX)


@pytest.fixture(scope="session")
def root_client(origin):
    project = os.getenv("MINISHOP_COMPOSE_PROJECT")
    assert project, "Set MINISHOP_COMPOSE_PROJECT to the isolated test project"
    with httpx.Client(base_url=origin, timeout=10, trust_env=False) as client:
        marker = client.get("/health/test-environment")
        assert marker.status_code == 200, "The target server lacks the acceptance marker"
        assert marker.json() == {"project": project, "mode": "acceptance"}
        yield client


@pytest.fixture(scope="session")
def api(root_client, origin):
    with httpx.Client(base_url=origin + API_PREFIX, timeout=10, trust_env=False) as client:
        yield client


@pytest.fixture(scope="session")
def manifest():
    return load_fixture()


@pytest.fixture(scope="session")
def seeded(manifest):
    def locate(group, key):
        return fixture_row(manifest, group, key)

    return locate
