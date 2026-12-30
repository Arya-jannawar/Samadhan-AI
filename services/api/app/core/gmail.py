"""Gmail API and OAuth 2.0 configuration."""

import re

from pydantic import HttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class GmailSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="GMAIL_", extra="ignore", hide_input_in_errors=True
    )
    enabled: bool = False
    client_id: str = ""
    client_secret: SecretStr = SecretStr("")
    redirect_uri: str = ""
    mailbox: str = ""
    intake_label: str = "SAMADHAN_INTAKE"
    poll_interval_seconds: int = 60
    attachment_max_bytes: int = 2 * 1024 * 1024
    portal_url: str = ""

    @model_validator(mode="after")
    def configured(self):
        if not self.enabled:
            return self
        if not (
            self.client_id.strip()
            and self.client_secret.get_secret_value().strip()
            and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", self.mailbox.strip())
        ):
            raise ValueError("Missing or invalid Gmail integration configuration")
        redir = HttpUrl(self.redirect_uri)
        if redir.scheme not in ("https", "http") or (
            redir.scheme == "http" and redir.host not in ("localhost", "127.0.0.1")
        ):
            raise ValueError("GMAIL_REDIRECT_URI must be HTTPS or localhost")
        if self.portal_url:
            HttpUrl(self.portal_url)
            self.portal_url = self.portal_url.rstrip("/")
        return self
