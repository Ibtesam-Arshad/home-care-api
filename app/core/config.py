from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Home Care API"
    app_env: str = "development"
    database_url: str = (
        "postgresql+psycopg://homecare:homecare_dev_password@localhost:5432/homecare_db"
    )
    jwt_secret_key: str = "dev-secret-change-me"
    jwt_expire_minutes: int = 10080  # 7 days

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()