"""Settings for backend v2, read from the environment and backend_v2/.env."""

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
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
    valkey_url: str = "redis://localhost:6380/0"
    # Questions per day from one IP address, and in one session, for each owner.
    chat_daily_limit: int = 30

    # Sends each chat to LangSmith: questions, passages found and answers.
    trace_chat: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_endpoint: str = "https://api.smith.langchain.com"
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

    # Any OpenAI-compatible provider. To use another, change these three.
    llm_base_url: str = "https://integrate.api.nvidia.com/v1"
    llm_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    llm_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("llm_api_key", "nvidia_api_key")
    )
    # The development model reasons by default, which is slow and not needed to
    # label a document. Set to empty for a model that doesn't take this field.
    llm_reasoning_effort: str | None = "none"

    # Changing the model means a migration if the size differs, and re-indexing everything.
    embedding_base_url: str = "https://api.openai.com/v1"
    embedding_model: str = "text-embedding-3-small"
    embedding_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("embedding_api_key", "openai_api_key")
    )
