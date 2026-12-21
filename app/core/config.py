from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Home Care API"
    app_env: str = "development"
    database_url: str = (
        "postgresql+psycopg://homecare:homecare_dev_password@localhost:5432/homecare_db"
    )
    jwt_secret_key: str = "dev-secret-change-me"
    jwt_expire_minutes: int = 10080  # 7 days
    seed_demo_data: bool = False

    # Optional S3-compatible Object Storage (Neon Object Storage / AWS S3 / R2)
    s3_endpoint_url: str = ""
    s3_region: str = "ap-southeast-1"
    s3_bucket_name: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""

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

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()