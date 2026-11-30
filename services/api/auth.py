"""Demo login and authenticated tenant context."""

import os
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from .db import transaction

router = APIRouter(prefix="/auth")
bearer = HTTPBearer(auto_error=False)
# The dashboard authenticates with an HttpOnly cookie so the token is never
# readable from JavaScript; API clients and tests can still send a bearer token.
COOKIE = "krio_session"
cookie = APIKeyCookie(name=COOKIE, auto_error=False)
SESSION_TTL = timedelta(hours=12)
DUMMY_HASH = bcrypt.hashpw(b"unused", bcrypt.gensalt())


class Login(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=72)


class User(BaseModel):
    id: UUID
    tenant_id: UUID
    email: str
    role: Literal["owner", "admin", "viewer"]


class Session(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: User


def password_matches(password: str, stored: str) -> bool:
    raw = password.encode()
    if len(raw) > 72:
        return False
    try:
        return bcrypt.checkpw(raw, stored.encode())
    except ValueError:
        return False


def secret() -> str:
    return os.environ["JWT_SECRET_KEY"]


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session_cookie: Annotated[str | None, Depends(cookie)],
) -> User:
    unauthorized = HTTPException(401, "Invalid or expired session", {"WWW-Authenticate": "Bearer"})
    token = credentials.credentials if credentials else session_cookie
    if not token:
        raise unauthorized
    try:
        claims = jwt.decode(
            token, secret(), algorithms=["HS256"],
            options={"require": ["sub", "exp", "iat"]},
        )
        user_id = str(UUID(claims["sub"]))
    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized from None
    with transaction() as cur:
        cur.execute("SELECT id, tenant_id, email, role FROM users WHERE id = %s", (user_id,))
        row = cur.fetchone()
    if row is None:
        raise unauthorized
    return User.model_validate(row)


Authenticated = Annotated[User, Depends(current_user)]


def writer(user: Authenticated) -> User:
    if user.role == "viewer":
        raise HTTPException(403, "This role has read-only access")
    return user


Writer = Annotated[User, Depends(writer)]


@router.post("/login")
def login(form: Login, request: Request, response: Response) -> Session:
    with transaction() as cur:
        cur.execute(
            "SELECT id, tenant_id, email, role, password_hash FROM users WHERE email = %s",
            (form.email.strip(),),
        )
        row = cur.fetchone()
    stored = row["password_hash"] if row else DUMMY_HASH.decode()
    if not password_matches(form.password, stored) or row is None:
        raise HTTPException(401, "Invalid email or password", {"WWW-Authenticate": "Bearer"})
    user = User.model_validate(row)
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user.id), "iat": now, "exp": now + SESSION_TTL},
        secret(), algorithm="HS256",
    )
    # SameSite=Strict keeps the cookie off cross-site requests, which guards the
    # state-changing POST endpoints against CSRF. Secure follows the scheme that
    # Caddy forwards, so local HTTP development still works.
    response.set_cookie(
        COOKIE, token, max_age=int(SESSION_TTL.total_seconds()), path="/api",
        httponly=True, secure=request.url.scheme == "https", samesite="strict",
    )
    return Session(access_token=token, user=user)


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="strict")


@router.get("/me")
def me(user: Authenticated) -> User:
    return user
