"""Account routes and shared bearer-token authentication."""
from datetime import datetime, timedelta, timezone
import os
from typing import Annotated

import bcrypt
from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from psycopg2.extras import RealDictCursor

from db.connection import transaction

router = APIRouter(prefix="/api/auth", tags=["authentication"])
bearer = HTTPBearer(auto_error=False)
ALGORITHM = "HS256"
ISSUER = "nc-plus-one"


def secret():
    value = os.getenv("JWT_SECRET", "")
    if len(value.encode()) < 32:
        raise RuntimeError("Set JWT_SECRET to at least 32 bytes")
    return value


def unauthorized(detail="Invalid or missing bearer token"):
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def text_field(data, key, limit=None):
    value = data.get(key) if isinstance(data, dict) else None
    if not isinstance(value, str) or not value.strip() or (limit and len(value) > limit):
        raise HTTPException(400, f"A valid {key} is required")
    return value


def account_credentials(data):
    email = text_field(data, "email", 255).strip().lower()
    password = text_field(data, "password").encode("utf-8")
    if len(password) > 72:
        raise HTTPException(400, "Password must not exceed 72 UTF-8 bytes")
    return email, password


def issue_token(user_id):
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + timedelta(hours=1), "iss": ISSUER},
        secret(), algorithm=ALGORITHM,
    )


def authenticated_user(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if credentials is None:
        raise unauthorized()
    try:
        claims = jwt.decode(
            credentials.credentials, secret(), algorithms=[ALGORITHM], issuer=ISSUER,
            options={"require": ["sub", "iat", "exp", "iss"]},
        )
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise unauthorized() from None
    if not 0 < user_id <= 2_147_483_647:
        raise unauthorized()
    with transaction() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM users WHERE id = %s", (user_id,))
        if cursor.fetchone() is None:
            raise unauthorized()
    return user_id


@router.post("/login")
def login(data: Annotated[object, Body()] = None):
    email, password = account_credentials(data)
    with transaction() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT id, password FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
    if user is None or not bcrypt.checkpw(password, user[1].encode("utf-8")):
        raise unauthorized("Invalid credentials")
    return {"token": issue_token(user[0])}


@router.post("/register", status_code=201)
def register(data: Annotated[object, Body()] = None):
    name = text_field(data, "name", 255).strip()
    email, password = account_credentials(data)
    password_hash = bcrypt.hashpw(password, bcrypt.gensalt()).decode("utf-8")
    with transaction() as connection, connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            INSERT INTO users (name, email, password) VALUES (%s, %s, %s)
            ON CONFLICT (email) DO NOTHING
            RETURNING id, name, email, created_at
            """,
            (name, email, password_hash),
        )
        user = cursor.fetchone()
        if user is None:
            raise HTTPException(409, "Email already registered")
    return {"user": user}
