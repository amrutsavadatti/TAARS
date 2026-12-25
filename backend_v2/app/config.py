"""Settings for backend v2, read from the environment and backend_v2/.env."""

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolved from this file, so the v1 .env at the repo root is never picked up.
BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    # "ignore" lets .env hold keys that no setting reads yet.
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    app_name: str = "TAARS v2"

    # The defaults match docker-compose.yml. The names differ from v1's
    # DATABASE_URL so that a v1 value in the shell is never picked up.
    app_database_url: str = "postgresql+psycopg://taars_app:taars_app@localhost:5433/taars_v2"
    # Superuser connection, for migrations. It bypasses row-level security.
    admin_database_url: str = (
        "postgresql+psycopg://taars_admin:taars_admin@localhost:5433/taars_v2"
    )

    # Where original uploads are kept on local disk.
    upload_dir: Path = BACKEND_DIR / "data" / "uploads"
    max_upload_bytes: int = 10 * 1024 * 1024

    # "embedded": the API runs the job loop, so run exactly one API process.
    # "external": the API only creates jobs. Separate workers aren't built yet.
    ingestion_mode: Literal["embedded", "external"] = "embedded"
    ingestion_poll_seconds: float = 1.0
    # The wait before a retry, multiplied by the number of attempts so far.
    ingestion_retry_seconds: float = 30.0
