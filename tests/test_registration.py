import bcrypt
import pytest

from db.connection import transaction

NEW = {"name": "Mira Example", "email": "mira@example.com", "password": "example-password"}


def test_register_stores_hash_and_returns_safe_user(client):
    response = client.post("/api/auth/register", json=NEW)
    assert response.status_code == 201
    user = response.json()["user"]
    assert set(user) == {"id", "name", "email", "created_at"}
    assert user["email"] == NEW["email"]
    with transaction() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT password FROM users WHERE id = %s", (user["id"],))
        hash_value = cursor.fetchone()[0]
    assert hash_value != NEW["password"]
    assert bcrypt.checkpw(NEW["password"].encode(), hash_value.encode())
    login = client.post("/api/auth/login", json=NEW)
    assert login.status_code == 200
    assert login.json()["token"]


def test_register_duplicate_case_insensitive(client):
    assert client.post("/api/auth/register", json=NEW).status_code == 201
    actual = client.post("/api/auth/register", json={**NEW, "email": NEW["email"].upper()})
    assert actual.status_code == 409


@pytest.mark.parametrize("missing", ["name", "email", "password"])
def test_register_required_fields(client, missing):
    data = {key: value for key, value in NEW.items() if key != missing}
    assert client.post("/api/auth/register", json=data).status_code == 400


def test_account_route_handles_invalid_types(client):
    assert client.post("/api/auth/register", json={**NEW, "password": 123}).status_code == 400
    assert client.post("/api/auth/login", json=[]).status_code == 400
