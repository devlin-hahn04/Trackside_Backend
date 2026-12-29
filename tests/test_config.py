import pytest
from sqlalchemy.engine import URL

from trackside.config import database_url


def test_required_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="required"):
        database_url()


@pytest.mark.parametrize("driver", ["sqlite", "postgresql+psycopg2"])
def test_reject_other_drivers(monkeypatch, driver):
    monkeypatch.setenv("DATABASE_URL", driver + "://user:pass@host/database")
    with pytest.raises(ValueError, match="PostgreSQL"):
        database_url()


def test_credentials_are_not_ini_interpolated(monkeypatch):
    password = "a%25:@/secret"
    original = URL.create("postgresql", username="user", password=password, host="host", database="db")
    monkeypatch.setenv("DATABASE_URL", original.render_as_string(hide_password=False))
    assert database_url().password == password
    assert database_url().drivername == "postgresql+psycopg"
