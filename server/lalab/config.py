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
    speech_enabled: bool = False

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
