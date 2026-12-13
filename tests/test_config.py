from common.config import get_settings


def test_defaults_are_demo(monkeypatch):
    for k in ("EHS_MODE", "EHS_LLM_PROVIDER", "EHS_GEMINI_MODEL", "EHS_CLAUDE_MODEL"):
        monkeypatch.delenv(k, raising=False)
    s = get_settings(load_env=False)
    assert s.mode == "demo" and s.provider == "gemini"
    assert s.gemini_model.startswith("PLACEHOLDER")


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "live")
    monkeypatch.setenv("EHS_LLM_PROVIDER", "claude")
    monkeypatch.setenv("EHS_CLAUDE_MODEL", "m")
    s = get_settings(load_env=False)
    assert (s.mode, s.provider, s.claude_model) == ("live", "claude", "m")


def test_repr_hides_keys(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret-value")
    assert "super-secret-value" not in repr(get_settings(load_env=False))
