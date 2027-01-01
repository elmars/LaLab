"""Settings, read from the environment only."""

from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_SECRET_LENGTH = 16


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LALAB_", env_file=".env", extra="ignore")

    database_url: SecretStr
    # Added to every request by the reverse proxy. Without this shared secret, any
    # container on the same network could claim to be any user.
    proxy_secret: SecretStr
    user_header: str = "X-authentik-username"
    pack_path: Path = Path("packs/sv")
    web_path: Path | None = None  # folder with the built page
    timezone: str = "Europe/Berlin"
    day_start_hour: int = 4
    groups_header: str = "X-authentik-groups"
    # Members can hear and write everything, but nothing they say ever leaves the server.
    no_recording_group: str = "lalab-ohne-aufnahme"
    # Speech stays off without both of them. Everything else works all the same.
    speech_key: SecretStr | None = None
    speech_region: str | None = None
    # A little less than the free five hours a month.
    speech_monthly_seconds: int = 16_200

    @property
    def speech_enabled(self) -> bool:
        return bool(self.speech_key and self.speech_region)

    @field_validator("speech_key", "speech_region", mode="before")
    @classmethod
    def _empty_means_unset(cls, value: object) -> object:
        return value or None

    @field_validator("speech_region")
    @classmethod
    def _plain_region(cls, value: str | None) -> str | None:
        # It becomes part of an address that receives the key.
        if value and not (value.isascii() and value.isalnum()):
            raise ValueError("letters and digits only, for example germanywestcentral")
        return value

    @field_validator("proxy_secret")
    @classmethod
    def _long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < MIN_SECRET_LENGTH:
            raise ValueError(f"needs at least {MIN_SECRET_LENGTH} characters")
        return value

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        ZoneInfo(value)
        return value
