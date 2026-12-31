import hmac
import re

from pydantic import HttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PHONE = r"[1-9][0-9]{6,14}"


class WhatsAppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="WHATSAPP_", extra="ignore", hide_input_in_errors=True
    )
    enabled: bool = False
    access_token: SecretStr = SecretStr("")
    app_secret: SecretStr = SecretStr("")
    verify_token: SecretStr = SecretStr("")
    phone_number_id: str = ""
    business_account_id: str = ""
    business_number: str = ""
    api_version: str = ""
    portal_url: str = ""
    voice_enabled: bool = True
    voice_max_bytes: int = 5 * 1024 * 1024
    voice_max_seconds: int = 120
    image_max_bytes: int = 2 * 1024 * 1024
    vision_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    notifications_enabled: bool = False
    templates_approved: bool = False
    template_prefix: str = "samadhan"
    reminder_cooldown_seconds: int = 21600
    reminder_max_count: int = 3
    sla_warning_hours: int = 24

    @model_validator(mode="after")
    def configured(self):
        if not self.enabled:
            return self
        if not (
            all(
                s.get_secret_value().strip()
                for s in (self.access_token, self.app_secret, self.verify_token)
            )
            and re.fullmatch(r"[0-9]+", self.phone_number_id)
            and re.fullmatch(r"[0-9]+", self.business_account_id)
            and re.fullmatch(PHONE, self.business_number)
            and re.fullmatch(r"v[0-9]+\.[0-9]+", self.api_version)
        ):
            raise ValueError("Missing or invalid WhatsApp Cloud API configuration")
        url = HttpUrl(self.portal_url)
        if (
            url.scheme != "https"
            or url.username
            or url.password
            or url.query
            or url.fragment
            or url.path != "/"
            or len(self.portal_url) > 300
        ):
            raise ValueError("WHATSAPP_PORTAL_URL must be an HTTPS origin")
        self.portal_url = self.portal_url.rstrip("/")
        return self

    def digest(self, value: str) -> str:
        return hmac.new(
            self.app_secret.get_secret_value().encode(), value.encode(), "sha256"
        ).hexdigest()
