"""Tenant-scoped team user and role management (PRD §3, §10, §14.2).

- ``GET /api/users`` is open to ``owner`` and ``admin`` (``viewer`` receives 403).
- All write endpoints require ``Owner``; ``owner`` accounts cannot be created,
  demoted, or deleted through these endpoints.
- Every query filters by ``user.tenant_id`` so foreign IDs behave as 404.
- Deletion clears nullable ``alerts.acked_by`` references while preserving
  alert history, and rejects (409) users linked to non-nullable photo/audit
  records (``shipment_photo_links.created_by``, ``fish_quality_checks.uploaded_by``).
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

import bcrypt
import psycopg2
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from .auth import EMAIL_PATTERN, Authenticated, Owner
from .db import transaction

router = APIRouter(prefix="/users")

Role = Literal["owner", "admin", "viewer"]
MemberRole = Literal["admin", "viewer"]


class UserRow(BaseModel):
    id: UUID
    email: str
    role: Role
    created_at: datetime


class CreateUserForm(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=254)
    role: MemberRole
    password: str = Field(min_length=8, max_length=72)


class UpdateRoleForm(BaseModel):
    role: MemberRole


class ResetPasswordForm(BaseModel):
    password: str = Field(min_length=8, max_length=72)


def _hash_password(password: str) -> str:
    raw = password.encode()
    if len(raw) > 72:
        raise HTTPException(422, "Password must be at most 72 bytes")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode()


@router.get("", responses={403: {"description": "Viewer cannot access team list"}})
def list_users(user: Authenticated) -> list[UserRow]:
    if user.role == "viewer":
        raise HTTPException(403, "Only owners and admins can view team members")
    with transaction() as cur:
        cur.execute(
            """
            SELECT id, email, role, created_at
            FROM users
            WHERE tenant_id = %s
            ORDER BY created_at, id
            """,
            (str(user.tenant_id),),
        )
        return cur.fetchall()


@router.post("", status_code=201, responses={409: {"description": "Email already registered"}})
def create_user(form: CreateUserForm, user: Owner) -> UserRow:
    hashed = _hash_password(form.password)
    try:
        with transaction() as cur:
            cur.execute("SELECT 1 FROM users WHERE email = %s", (form.email,))
            if cur.fetchone():
                raise HTTPException(409, "Email already registered")
            cur.execute(
                """
                INSERT INTO users (tenant_id, email, password_hash, role)
                VALUES (%s, %s, %s, %s)
                RETURNING id, email, role, created_at
                """,
                (str(user.tenant_id), form.email, hashed, form.role),
            )
            return cur.fetchone()
    except psycopg2.IntegrityError as exc:
        if getattr(exc.diag, "constraint_name", "") == "users_email_key":
            raise HTTPException(409, "Email already registered") from None
        raise


@router.patch(
    "/{user_id}",
    responses={
        404: {"description": "User not found"},
        409: {"description": "Owner role cannot be changed"},
    },
)
def update_user_role(user_id: UUID, form: UpdateRoleForm, user: Owner) -> UserRow:
    tenant = str(user.tenant_id)
    with transaction() as cur:
        cur.execute(
            "SELECT id, role FROM users WHERE id = %s AND tenant_id = %s",
            (str(user_id), tenant),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(404, "User not found")
        if row["id"] == user.id or row["role"] == "owner":
            raise HTTPException(409, "Owner role cannot be changed")
        cur.execute(
            """
            UPDATE users SET role = %s
            WHERE id = %s AND tenant_id = %s
            RETURNING id, email, role, created_at
            """,
            (form.role, str(user_id), tenant),
        )
        return cur.fetchone()


@router.post(
    "/{user_id}/password",
    status_code=204,
    responses={
        404: {"description": "User not found"},
        409: {"description": "Owner password cannot be reset here"},
    },
)
def reset_user_password(user_id: UUID, form: ResetPasswordForm, user: Owner) -> Response:
    if user_id == user.id:
        raise HTTPException(422, "Cannot reset your own password here")
    hashed = _hash_password(form.password)
    tenant = str(user.tenant_id)
    with transaction() as cur:
        cur.execute(
            "SELECT id, role FROM users WHERE id = %s AND tenant_id = %s",
            (str(user_id), tenant),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(404, "User not found")
        if row["role"] == "owner":
            raise HTTPException(409, "Owner password cannot be reset here")
        cur.execute(
            "UPDATE users SET password_hash = %s WHERE id = %s AND tenant_id = %s",
            (hashed, str(user_id), tenant),
        )
    return Response(status_code=204)


@router.delete(
    "/{user_id}",
    status_code=204,
    responses={
        404: {"description": "User not found"},
        409: {"description": "Owner or user with audit history cannot be deleted"},
    },
)
def delete_user(user_id: UUID, user: Owner) -> Response:
    tenant = str(user.tenant_id)
    try:
        with transaction() as cur:
            cur.execute(
                "SELECT id, role FROM users WHERE id = %s AND tenant_id = %s",
                (str(user_id), tenant),
            )
            row = cur.fetchone()
            if row is None:
                raise HTTPException(404, "User not found")
            if row["id"] == user.id or row["role"] == "owner":
                raise HTTPException(409, "Owner account cannot be deleted")
            cur.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM shipment_photo_links WHERE tenant_id = %s AND created_by = %s
                ) OR EXISTS (
                    SELECT 1 FROM fish_quality_checks WHERE tenant_id = %s AND uploaded_by = %s
                ) AS has_audit
                """,
                (tenant, str(user_id), tenant, str(user_id)),
            )
            if cur.fetchone()["has_audit"]:
                raise HTTPException(409, "User has photo audit history and cannot be deleted")
            # alerts.acked_by is nullable; clear the reference while preserving alert history.
            cur.execute(
                "UPDATE alerts SET acked_by = NULL WHERE tenant_id = %s AND acked_by = %s",
                (tenant, str(user_id)),
            )
            cur.execute(
                "DELETE FROM users WHERE id = %s AND tenant_id = %s",
                (str(user_id), tenant),
            )
    except psycopg2.IntegrityError:
        raise HTTPException(409, "User has related audit history and cannot be deleted") from None
    return Response(status_code=204)
