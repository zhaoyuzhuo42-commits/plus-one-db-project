"""Seed only an explicitly selected, separate test database."""
import os
from unittest.mock import patch

import bcrypt

import pytest
from psycopg2.extensions import parse_dsn
from fastapi.testclient import TestClient

from db.seed import seed
from main import app


@pytest.fixture(scope="session")
def test_database_url():
    url = os.environ.get("NC_TEST_DATABASE_URL")
    if not url or not parse_dsn(url).get("dbname", "").endswith("_test"):
        pytest.exit("Set NC_TEST_DATABASE_URL to a disposable PostgreSQL database ending in _test.")
    return url


@pytest.fixture
def client(test_database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    monkeypatch.setenv("JWT_SECRET", "nc-plus-one-disposable-test-secret-only")
    quick_salt = bcrypt.gensalt(rounds=4)
    with patch("db.seed.bcrypt.gensalt", return_value=quick_salt):
        seed()
    with TestClient(app) as instance:
        yield instance
