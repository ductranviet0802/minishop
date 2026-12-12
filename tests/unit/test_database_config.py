import pytest

from app.config import database_url


@pytest.mark.parametrize("scheme", ["postgresql", "postgres", "postgresql+psycopg"])
def test_hosted_database_url_uses_psycopg_and_preserves_connection_options(monkeypatch, scheme):
    monkeypatch.setenv("MINISHOP_DB_PASSWORD_FILE", "unused-secret-file")
    monkeypatch.setenv(
        "MINISHOP_DATABASE_URL",
        f"{scheme}://lab%40user:fake%2Fpassword%40@db.example.com:5433/minishop"
        "?sslmode=require&channel_binding=require",
    )

    url = database_url()

    assert url.drivername == "postgresql+psycopg"
    assert url.username == "lab@user"
    assert url.password == "fake/password@"
    assert url.host == "db.example.com"
    assert url.port == 5433
    assert url.database == "minishop"
    assert url.query == {"sslmode": "require", "channel_binding": "require"}


@pytest.mark.parametrize(
    "value",
    [
        "",
        "invalid-fake-secret",
        "mysql://lab:invalid-fake-secret@db.example.com/minishop",
        "postgresql://lab:invalid-fake-secret@db.example.com:not-a-port/minishop",
        "postgresql:///minishop",
        "postgresql://lab:invalid-fake-secret@db.example.com",
    ],
)
def test_invalid_hosted_database_url_does_not_expose_credentials(monkeypatch, value):
    monkeypatch.setenv("MINISHOP_DATABASE_URL", value)

    with pytest.raises(ValueError, match="MINISHOP_DATABASE_URL") as error:
        database_url()

    assert "invalid-fake-secret" not in str(error.value)


@pytest.mark.parametrize("port", [None, "5433"])
def test_compose_database_connection_reads_its_secret_file(monkeypatch, tmp_path, port):
    password_file = tmp_path / "db-password"
    password_file.write_bytes(b"fake/password@\r\n")
    monkeypatch.delenv("MINISHOP_DATABASE_URL", raising=False)
    monkeypatch.setenv("MINISHOP_DB_PASSWORD_FILE", str(password_file))
    monkeypatch.setenv("MINISHOP_DB_USER", "lab")
    monkeypatch.setenv("MINISHOP_DB_HOST", "db")
    monkeypatch.setenv("MINISHOP_DB_NAME", "minishop")
    if port is None:
        monkeypatch.delenv("MINISHOP_DB_PORT", raising=False)
    else:
        monkeypatch.setenv("MINISHOP_DB_PORT", port)

    url = database_url()

    assert url.drivername == "postgresql+psycopg"
    assert url.username == "lab"
    assert url.password == "fake/password@"
    assert url.host == "db"
    assert url.port == int(port or "5432")
    assert url.database == "minishop"
