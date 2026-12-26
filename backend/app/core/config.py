"""Application configuration (Step 3).

Values come from environment / .env via pydantic-settings. The production
database is PostgreSQL (asyncpg URL). SQLite (aiosqlite) is supported only as
a local-development fallback because no PostgreSQL server or Docker is
available in the Step 3 sandbox — see docs/security-review.md.
"""

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_JWT_SECRET = "dev-only-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "PolicyLens AI API"
    app_version: str = "0.3.0"

    database_url: str = (
        "postgresql+asyncpg://policylens:policylens@localhost:5432/policylens_dev"
    )
    # "development" (default) or "production". Production refuses the
    # well-known development JWT secret and any secret shorter than
    # 32 chars at startup, and main.py disables the OpenAPI docs UI.
    environment: str = "development"
    jwt_secret: str = _DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    max_upload_mb: int = 10
    storage_root: str = "./storage/private"

    # --- Step 4 PDF processing limits/settings ---
    max_pages: int = 300
    processing_timeout_seconds: int = 300
    ocr_enabled: bool = True
    ocr_language: str = "eng"
    ocr_dpi: int = 200
    # Pages with fewer native-text chars than this are treated as scanned.
    ocr_min_text_chars: int = 20

    # --- Step 6 optional LLM provider (empty = deterministic template explainer) ---
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""

    # --- Step 12 email delivery (Resend; empty key = not configured) ---
    email_provider: str = "resend"
    resend_api_key: str = ""
    email_from: str = "PolicyLens AI <onboarding@resend.dev>"
    resend_webhook_secret: str = ""
    email_max_attachment_mb: int = 10
    email_confirmation_ttl_minutes: int = 10
    email_send_timeout_seconds: int = 20

    # --- Step 13 WhatsApp delivery (Meta Cloud API; empty token = not configured) ---
    whatsapp_provider: str = "meta"
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_business_account_id: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_webhook_verify_token: str = ""
    whatsapp_api_version: str = "v21.0"
    whatsapp_template_name: str = "policylens_policy_report"
    whatsapp_template_language: str = "en_US"
    whatsapp_use_template: bool = False
    whatsapp_max_media_mb: int = 100
    whatsapp_confirmation_ttl_minutes: int = 10
    whatsapp_send_timeout_seconds: int = 60

    cors_origins: str = "http://localhost:3000"
    auth_rate_limit: int = 30  # requests per 60s per IP on /auth/* (dev default)

    @model_validator(mode="after")
    def _production_secret_guardrail(self) -> "Settings":
        if self.environment.strip().lower() == "production":
            if self.jwt_secret == _DEV_JWT_SECRET or len(self.jwt_secret) < 32:
                raise ValueError(
                    "JWT_SECRET must be set to a strong value (>= 32 chars) "
                    "when ENVIRONMENT=production; the development default "
                    "must never be used in production."
                )
        return self

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() == "production"

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
