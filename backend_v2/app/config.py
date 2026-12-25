"""Settings for backend v2, read from the environment and backend_v2/.env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolved from this file, so the v1 .env at the repo root is never picked up.
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    # "ignore" lets .env hold keys that no setting reads yet.
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    app_name: str = "TAARS v2"
