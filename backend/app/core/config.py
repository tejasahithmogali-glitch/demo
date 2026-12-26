"""Application settings, loaded from environment (prefix CANTEEN_) or backend/.env."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="CANTEEN_", extra="ignore")

    app_name: str = "Canteen Demand Forecasting API"
    version: str = "0.1.0"

    database_url: str = "sqlite:///./canteen.db"

    jwt_secret: str = "dev-only-secret-change-me-at-least-32-chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    auto_create_tables: bool = True
    scheduler_enabled: bool = True
    scheduler_timezone: str = "Asia/Kolkata"
    forecast_hour: int = 22
    forecast_minute: int = 0
    retrain_day_of_week: str = "sun"
    retrain_hour: int = 23

    csv_max_bytes: int = 5 * 1024 * 1024
    csv_max_rows: int = 5000

    # Forecasting rules
    min_history_days: int = 14

    prep_cap_multiplier: float = 1.2

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
