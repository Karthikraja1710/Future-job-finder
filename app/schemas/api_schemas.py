"""Pydantic v2 request and response schemas for the REST API."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: Any = None


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class RecommendationRequest(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=50)
    interests: list[str] = Field(default_factory=list, max_length=30)
    education_level: str | None = Field(default=None, max_length=100)
    experience_level: str | None = Field(default="entry", max_length=40)
    preferred_location: str | None = Field(default="India", max_length=120)
    preferred_industry: str | None = Field(default=None, max_length=120)
    career_goals: str | None = Field(default=None, max_length=500)
    weights: dict[str, float] | None = None
    top_k: int = Field(default=6, ge=1, le=20)


class ChatSessionCreateRequest(BaseModel):
    title: str | None = Field(default="New Employment Inquiry", max_length=200)


class ChatMessageRequest(BaseModel):
    session_id: int
    content: str = Field(min_length=1, max_length=1000)


class TrainModelsRequest(BaseModel):
    monthly_horizon: int = Field(default=36, ge=6, le=72)
    annual_horizon: int = Field(default=5, ge=1, le=10)


class IngestionRunRequest(BaseModel):
    source_code: str = Field(default="world_bank_v2", max_length=64)
    countries: list[str] | None = None
    start_year: int = Field(default=2000, ge=1990)
    end_year: int = Field(default_factory=lambda: datetime.now(UTC).year, ge=1995)

    @field_validator("end_year", mode="after")
    @classmethod
    def validate_end_year(cls, v: int) -> int:
        current_year = datetime.now(UTC).year
        if v > current_year + 1:
            raise ValueError(f"end_year ({v}) cannot exceed next calendar year ({current_year + 1}).")
        return v
