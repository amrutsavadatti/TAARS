from app.config import Settings


def test_reads_env_file_and_ignores_unknown_keys(tmp_path, monkeypatch):
    monkeypatch.delenv("APP_NAME", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=Test App\nNOT_A_SETTING=made-up\n")

    settings = Settings(_env_file=env_file)

    assert settings.app_name == "Test App"
