import pytest

from app.config import Settings


def test_reads_env_file_and_ignores_unknown_keys(tmp_path, monkeypatch):
    monkeypatch.delenv("APP_NAME", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=Test App\nNOT_A_SETTING=made-up\n")

    settings = Settings(_env_file=env_file)

    assert settings.app_name == "Test App"


KEY_NAMES = (
    "LLM_API_KEY", "LLM_BASE_URL", "NVIDIA_API_KEY", "EMBEDDING_API_KEY", "OPENAI_API_KEY",
)


@pytest.fixture
def settings_from(tmp_path, monkeypatch):
    """Settings from a made-up .env, whatever this machine has set."""
    for name in KEY_NAMES:
        monkeypatch.delenv(name, raising=False)

    def build(text: str) -> Settings:
        env_file = tmp_path / ".env"
        env_file.write_text(text)
        return Settings(_env_file=env_file)

    return build


BOTH = "OPENAI_API_KEY=made-up-openai\nNVIDIA_API_KEY=made-up-nvidia\n"
NVIDIA = "LLM_BASE_URL=https://integrate.api.nvidia.com/v1\n"


@pytest.mark.parametrize(
    "env, key",
    [
        (BOTH, "made-up-openai"),
        (BOTH + NVIDIA, "made-up-nvidia"),
        (BOTH + "LLM_BASE_URL=https://other.example.com/v1\n", ""),
        (BOTH + "LLM_BASE_URL=https://api.openai.com.example.com/v1\n", ""),
        (BOTH + "LLM_BASE_URL=https://other.example.com/v1\nLLM_API_KEY=made-up\n", "made-up"),
        ("OPENAI_API_KEY=made-up-openai\n" + NVIDIA, ""),
    ],
)
def test_a_key_only_goes_to_its_own_provider(settings_from, env, key):
    assert settings_from(env).llm_key() == key


def test_keys_are_not_shown(settings_from):
    settings = settings_from(BOTH)

    assert "made-up" not in repr(settings)
    assert settings.embedding_api_key.get_secret_value() == "made-up-openai"
