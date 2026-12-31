import base64
import binascii
from pathlib import Path

from pydantic import Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings; secrets must be injected, never committed."""

    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="SAMADHAN_", extra="ignore", hide_input_in_errors=True
    )

    def __init__(self, **values):
        try:
            super().__init__(**values)
        except ValidationError as exc:
            # ValidationError.errors()/json() otherwise include the original input,
            # including other fields such as a signing secret or database credentials.
            errors = [
                {
                    "type": "value_error",
                    "loc": item["loc"],
                    "input": "[REDACTED]",
                    "ctx": {"error": ValueError("Invalid application configuration")},
                }
                for item in exc.errors(
                    include_input=False, include_context=False, include_url=False
                )
            ]
            raise ValidationError.from_exception_data("Settings", errors, hide_input=True) from None

    environment: str = "development"
    app_name: str = "Samadhan AI API"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./samadhan.db"
    cors_origins: str = ""
    scheduler_enabled: bool = False
    scheduler_interval_seconds: int = Field(default=60, ge=5, le=3600)
    auth_enabled: bool = False
    jwt_secret: SecretStr | None = None
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = Field(default=15, ge=1, le=60)
    jwt_issuer: str = "samadhan-ai"
    jwt_audience: str = "samadhan-ai-api"
    category_master_path: Path = Field(default=Path("data/official/grievance_category_master.csv"))
    department_directory_path: Path = Field(default=Path("data/official/department_directory.csv"))
    mock_history_path: Path = Field(default=Path("data/official/mock_grievance_history.csv"))
    demo_mode: str = ""
    rag_demo_release: str = ""

    @model_validator(mode="after")
    def validate_auth_settings(self):
        if self.jwt_algorithm != "HS256":
            raise ValueError("Only HS256 is supported")
        if self.auth_enabled:
            raw = self.jwt_secret.get_secret_value() if self.jwt_secret else ""
            try:
                decoded = base64.b64decode(raw, altchars=b"-_", validate=True)
            except (ValueError, binascii.Error):
                raise ValueError("Authentication requires a valid base64 signing secret") from None
            if (
                len(decoded) < 32
                or len(set(decoded)) < 8
                or any(
                    marker in decoded.lower()
                    for marker in (
                        b"replace",
                        b"changeme",
                        b"placeholder",
                        b"password",
                        b"your-secret",
                        b"example-secret",
                    )
                )
                or not self.jwt_issuer.strip()
                or not self.jwt_audience.strip()
            ):
                raise ValueError(
                    "Authentication requires a strong signing secret, issuer and audience"
                )
        return self


settings = Settings()
