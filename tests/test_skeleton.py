from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_env_example_has_names_only():
    lines = [ln for ln in (ROOT / ".env.example").read_text().splitlines()
             if ln and not ln.startswith("#")]
    values = dict(ln.split("=", 1) for ln in lines)
    assert set(values) == {"GEMINI_API_KEY", "ANTHROPIC_API_KEY", "EHS_MODE",
                           "EHS_LLM_PROVIDER", "EHS_GEMINI_MODEL", "EHS_CLAUDE_MODEL"}
    assert values["EHS_MODE"] == "demo"
    assert values["GEMINI_API_KEY"] == "" and values["ANTHROPIC_API_KEY"] == ""


def test_env_is_gitignored():
    assert ".env" in (ROOT / ".gitignore").read_text().splitlines()
