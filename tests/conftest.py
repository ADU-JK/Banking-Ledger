import pytest
from fastapi.testclient import TestClient

from app import database
from app.main import app


@pytest.fixture
def conn(tmp_path, monkeypatch):
    """A fresh database connection for logic-level tests."""
    monkeypatch.setenv("BANK_DB", str(tmp_path / "test.db"))
    database.init_db()
    connection = database.connect()
    yield connection
    connection.close()


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A fresh API client with an empty database."""
    monkeypatch.setenv("BANK_DB", str(tmp_path / "api.db"))
    with TestClient(app) as c:
        yield c
