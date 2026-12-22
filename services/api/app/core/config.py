from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings; secrets must be injected, never committed."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="SAMADHAN_", extra="ignore")

    environment: str = "development"
    app_name: str = "Samadhan AI API"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./samadhan.db"
    category_master_path: Path = Field(default=Path("data/official/grievance_category_master.csv"))
    department_directory_path: Path = Field(default=Path("data/official/department_directory.csv"))
    mock_history_path: Path = Field(default=Path("data/official/mock_grievance_history.csv"))


settings = Settings()
