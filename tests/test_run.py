import run as launcher


def test_prepare_environment_files_creates_private_configuration(monkeypatch, tmp_path):
    (tmp_path / "agent").mkdir()
    (tmp_path / ".env.example").write_text(
        "DATABASE_URL=sqlite:///northwind.db\nWEB_SESSION_SECRET=replace-this\n",
        encoding="utf-8",
    )
    (tmp_path / "agent" / ".env.example").write_text(
        "AI_LOCAL_MODEL=qwen2.5:3b\n", encoding="utf-8"
    )
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    monkeypatch.setenv("WEB_SESSION_SECRET", "replace-this")

    launcher.prepare_environment_files()

    web_values = launcher.read_env_file(tmp_path / ".env")
    assert len(web_values["WEB_SESSION_SECRET"]) >= 32
    assert web_values["DATABASE_URL"] == "sqlite:///northwind.db"
    assert (tmp_path / "agent" / ".env").read_text(encoding="utf-8") == (
        "AI_LOCAL_MODEL=qwen2.5:3b\n"
    )


def test_prepare_environment_files_preserves_existing_settings(monkeypatch, tmp_path):
    (tmp_path / "agent").mkdir()
    (tmp_path / ".env.example").write_text("WEB_SESSION_SECRET=replace-this\n", encoding="utf-8")
    (tmp_path / "agent" / ".env.example").write_text("AI_LOCAL_MODEL=sample\n", encoding="utf-8")
    (tmp_path / ".env").write_text(
        "DATABASE_URL=custom\nWEB_SESSION_SECRET=an-existing-secret-long-enough-12345\n",
        encoding="utf-8",
    )
    (tmp_path / "agent" / ".env").write_text(
        "AI_LOCAL_MODEL=custom-model\n", encoding="utf-8"
    )
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    monkeypatch.setenv("WEB_SESSION_SECRET", "an-existing-secret-long-enough-12345")

    launcher.prepare_environment_files()

    web_values = launcher.read_env_file(tmp_path / ".env")
    assert web_values["DATABASE_URL"] == "custom"
    assert web_values["WEB_SESSION_SECRET"] == "an-existing-secret-long-enough-12345"
    assert launcher.read_env_file(tmp_path / "agent" / ".env")["AI_LOCAL_MODEL"] == "custom-model"
