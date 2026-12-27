"""Settings for backend v2, read from the environment and backend_v2/.env."""

from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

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

    # Locks sign-in for a while after wrong passwords. Only switch it off on your
    # own machine.
    login_throttle: bool = True
    # Lets anyone who can reach the app create an account. Their documents and
    # visitors use your model key, so switch it off before others can reach it.
    signup_enabled: bool = True
    # Sends each chat to LangSmith: questions, passages found and answers.
    trace_chat: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_endpoint: str = "https://api.smith.langchain.com"
    langsmith_agent_id: str | None = None
    langsmith_agent_environment: str = "local"
    # Superuser connection, for migrations. It bypasses row-level security.
    admin_database_url: str = (
        "postgresql+psycopg://taars_admin:taars_admin@localhost:5433/taars_v2"
    )

    # Where original uploads are kept on local disk.
    upload_dir: Path = BACKEND_DIR / "data" / "uploads"
    max_upload_bytes: int = 10 * 1024 * 1024

    # "embedded": the API processes uploads when asked, so run exactly one API process.
    # "external": the API only creates jobs. Separate workers aren't built yet.
    ingestion_mode: Literal["embedded", "external"] = "embedded"
    # The wait before a retry, multiplied by the number of attempts so far.
    ingestion_retry_seconds: float = 30.0

    # Any OpenAI-compatible provider. To use another, change these two, and give
    # LLM_API_KEY unless it is one of the providers below.
    # The default is free, so that signed-up users don't spend the server's money.
    llm_base_url: str = "https://integrate.api.nvidia.com/v1"
    llm_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    llm_api_key: SecretStr | None = None
    # Encrypts the API keys owners save for their own model. A long random value.
    # Without it they can't save one. Changing it means they enter their keys again.
    secrets_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    nvidia_api_key: SecretStr | None = None
    # Reasoning is slow and not needed here, and OpenAI's models allow tools only
    # without it. Set to empty for a model that doesn't take this field.
    llm_reasoning_effort: str | None = "none"

    # Changing the model means a migration if the size differs, and re-indexing everything.
    embedding_base_url: str = "https://api.openai.com/v1"
    embedding_model: str = "text-embedding-3-small"
    embedding_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("embedding_api_key", "openai_api_key")
    )

    def llm_key(self) -> str:
        """LLM_API_KEY, or the key belonging to the provider's own address.

        A key is never sent to a different provider. Empty if there is none.
        """
        host = urlsplit(self.llm_base_url).hostname
        own = {
            "api.openai.com": self.openai_api_key,
            "integrate.api.nvidia.com": self.nvidia_api_key,
        }.get(host)
        key = self.llm_api_key or own
        return key.get_secret_value() if key else ""
