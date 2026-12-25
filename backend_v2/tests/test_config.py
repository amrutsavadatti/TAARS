from app.config import Settings


def test_reads_env_file_and_ignores_unknown_keys(tmp_path, monkeypatch):
    monkeypatch.delenv("APP_NAME", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=Test App\nNOT_A_SETTING=made-up\n")

    settings = Settings(_env_file=env_file)

    assert settings.app_name == "Test App"


def test_the_llm_key_can_be_named_for_the_provider(tmp_path, monkeypatch):
    for name in ("LLM_API_KEY", "NVIDIA_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("NVIDIA_API_KEY=made-up\n")

    key = Settings(_env_file=env_file).llm_api_key

    assert key.get_secret_value() == "made-up"
    assert "made-up" not in repr(key)


def test_the_openai_key_is_used_only_for_embeddings(tmp_path, monkeypatch):
    for name in ("LLM_API_KEY", "NVIDIA_API_KEY", "EMBEDDING_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("OPENAI_API_KEY=made-up\n")

    settings = Settings(_env_file=env_file)

    assert settings.embedding_api_key.get_secret_value() == "made-up"
    assert settings.llm_api_key is None
