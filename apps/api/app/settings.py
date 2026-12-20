from __future__ import annotations

from ipaddress import ip_address
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # No implicit dotenv, database credentials, admin token or paid provider.
    model_config = SettingsConfigDict(extra="ignore", hide_input_in_errors=True)

    app_env: Literal["dev", "test", "production"] = "dev"
    app_name: str = "Gospel Lens"
    api_v1_prefix: str = "/api/v1"
    database_url: str = Field(default="", repr=False)
    openrouter_api_key: str = Field(default="", repr=False)
    openrouter_base_url: Literal["https://openrouter.ai/api/v1"] = "https://openrouter.ai/api/v1"
    openrouter_site_url: str | None = None
    openrouter_app_title: str | None = None
    openrouter_chat_model: str = "openai/gpt-5.6-terra"
    openrouter_daily_model: str = "openai/gpt-5.6-sol"
    openrouter_embed_model: str = "openai/text-embedding-3-large"
    openrouter_embed_dimensions: int = Field(default=1536, ge=1, le=3072)
    embedding_version: str = "v1"
    prompt_version: str = "v4"

    ask_canonical_candidates: int = Field(default=12, ge=2, le=12)
    ask_thomas_candidates: int = Field(default=8, ge=1, le=8)
    ask_max_input_chars: int = Field(default=4000, ge=1, le=4000)
    daily_timezone_default: str = "UTC"
    digest_time_utc: str = Field(default="06:00", alias="DAILY_GENERATION_TIME_UTC",
                                 pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    maintenance: bool = False
    provider_enabled: bool = False
    daily_enabled: bool = False
    provider_daily_calls: int = Field(default=0, ge=0, le=2000)
    provider_daily_cents: int = Field(default=0, ge=0, le=100000)
    client_hash_key: str = Field(default="", repr=False)
    trusted_hosts: str = "127.0.0.1,localhost,testserver"
    trusted_proxies: str = ""
    cors_origins: str = ""

    @field_validator("openrouter_chat_model", "openrouter_daily_model")
    @classmethod
    def writing_model(cls, value: str, info: ValidationInfo) -> str:
        return value.strip() or cls.model_fields[info.field_name].default

    @property
    def hosts(self):
        return [v.strip().lower() for v in self.trusted_hosts.split(",") if v.strip()]

    @property
    def origins(self):
        return [v.strip() for v in self.cors_origins.split(",") if v.strip()]

    @property
    def proxies(self):
        return {ip_address(v.strip()) for v in self.trusted_proxies.split(",") if v.strip()}

    @model_validator(mode="after")
    def safe_config(self):
        if not self.hosts or any("*" in h or "/" in h for h in self.hosts):
            raise ValueError("Use exact host names")
        for value in self.origins:
            origin = urlsplit(value)
            if (not origin.hostname or origin.hostname not in self.hosts or origin.username is not None
                    or origin.scheme not in ("http", "https") or value != f"{origin.scheme}://{origin.netloc}"
                    or (self.app_env == "production" and origin.scheme != "https")):
                raise ValueError("Use exact trusted origins")
        if self.trusted_proxies and not self.proxies:
            raise ValueError("Invalid trusted proxies")
        if self.provider_enabled:
            if self.app_env == "production" and self.openrouter_embed_model.lower().startswith("fixture/"):
                raise ValueError("No test embeddings in production")
            if (len(self.openrouter_api_key) < 20 or self.openrouter_api_key.lower().startswith(("replace", "change"))
                    or not self.provider_daily_calls or not self.provider_daily_cents):
                raise ValueError("Provider work requires credentials and positive hard limits")
        return self


settings = Settings()
