"""Auth request/response schemas."""

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import ORMModel


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserPublic(ORMModel):
    id: str
    email: str
    preferred_language: str = "en"


class UpdateLanguageRequest(BaseModel):
    """Step 14: set the user's preferred language (backend-validated)."""

    language: str

    @field_validator("language")
    @classmethod
    def _valid_language(cls, v: str) -> str:
        from app.services.translation_service import validate_language

        return validate_language(v)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublic
