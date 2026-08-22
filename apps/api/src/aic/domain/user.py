"""User + RBAC role. See aic.auth.rbac for the role -> permission matrix."""

from __future__ import annotations

from uuid import UUID, uuid4

from pydantic import BaseModel, EmailStr, Field

from aic.core.enums import Role


class User(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    email: EmailStr
    display_name: str
    role: Role
    hashed_password: str
    is_active: bool = True
