from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_WEAK_JWT_SECRETS = {
    "",
    "dev-secret-change-me",
    "changeme",
    "change-me",
    "secret",
}


class Settings(BaseSettings):
    app_name: str = "Home Care API"
    app_env: str = "development"
    database_url: str = (
        "postgresql+psycopg://homecare:homecare_dev_password@localhost:5432/homecare_db"
    )
    jwt_secret_key: str = "dev-secret-change-me"
    # Reduced from 7 days (10080) to 24h until Flutter supports refresh tokens.
    jwt_expire_minutes: int = 1440
    seed_demo_data: bool = False

    # Comma-separated explicit web origins (mobile apps do not use CORS).
    # Example: https://home-care-api-31ja.onrender.com,https://admin.homecare.pk
    cors_allowed_origins: str = ""
    # Fixed public origin used when hardening avatar URLs in profile.py.
    public_base_url: str = ""
    # Defaults to /admin so existing bookmarks keep working; set an unguessable
    # path (e.g. /ops-9k2m) on Render if desired.
    admin_panel_path: str = "/admin"

    # Optional S3-compatible Object Storage (Neon Object Storage / AWS S3 / R2)
    s3_endpoint_url: str = ""
    s3_region: str = "ap-southeast-1"
    s3_bucket_name: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    @property
    def parsed_cors_origins(self) -> list[str]:
        origins = [
            o.strip().rstrip("/")
            for o in self.cors_allowed_origins.split(",")
            if o.strip()
        ]
        if origins:
            return origins
        if self.is_production:
            return []
        return ["http://localhost:8000", "http://127.0.0.1:8000"]

    @property
    def s3_enabled(self) -> bool:
        return all(
            [
                self.s3_endpoint_url.strip(),
                self.s3_bucket_name.strip(),
                self.s3_access_key_id.strip(),
                self.s3_secret_access_key.strip(),
            ]
        )

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        url = value.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @field_validator("admin_panel_path", mode="before")
    @classmethod
    def normalize_admin_path(cls, value: str) -> str:
        if not isinstance(value, str):
            return "/admin"
        path = value.strip().rstrip("/")
        if not path:
            return "/admin"
        return path if path.startswith("/") else f"/{path}"

    @field_validator("public_base_url", mode="before")
    @classmethod
    def normalize_public_base_url(cls, value: str) -> str:
        if not isinstance(value, str):
            return ""
        return value.strip().rstrip("/")

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if not self.is_production:
            return self

        secret = self.jwt_secret_key.strip()
        if secret in _WEAK_JWT_SECRETS or len(secret) < 32:
            raise ValueError(
                "JWT_SECRET_KEY must be a random string of at least 32 characters in production."
            )

        if self.seed_demo_data:
            raise ValueError("SEED_DEMO_DATA must be false in production.")

        if "homecare_dev_password" in self.database_url:
            raise ValueError("DATABASE_URL cannot use development credentials in production.")

        if "*" in self.parsed_cors_origins:
            raise ValueError(
                "Wildcard '*' is not allowed in CORS_ALLOWED_ORIGINS in production."
            )

        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()