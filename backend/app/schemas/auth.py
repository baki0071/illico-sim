"""Schémas stricts des requêtes et réponses d'authentification."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, StrictStr


class LoginRequest(BaseModel):
    username: StrictStr = Field(min_length=1, max_length=64)
    password: StrictStr = Field(min_length=1, max_length=256)


class PinVerificationRequest(BaseModel):
    pin: StrictStr = Field(pattern=r"^[0-9]{6}$")


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class CurrentUserResponse(BaseModel):
    id: int
    username: str
    role: Literal["client", "agent_pdv", "admin"]


class PinVerificationResponse(BaseModel):
    verified: Literal[True] = True
