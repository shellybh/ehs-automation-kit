"""Settings from environment / .env. Keys are read here and never printed."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
# Placeholder on purpose: the real model names are chosen in wave 1 (SPEC §8).
PLACEHOLDER_GEMINI = "PLACEHOLDER-set-EHS_GEMINI_MODEL"
PLACEHOLDER_CLAUDE = "PLACEHOLDER-set-EHS_CLAUDE_MODEL"


@dataclass(frozen=True)
class Settings:
    mode: str = "demo"  # demo | live
    provider: str = "gemini"  # gemini | claude
    gemini_model: str = PLACEHOLDER_GEMINI
    claude_model: str = PLACEHOLDER_CLAUDE
    gemini_key: str | None = field(default=None, repr=False)
    anthropic_key: str | None = field(default=None, repr=False)
    data_dir: Path = ROOT / "data"
    fixtures_dir: Path = ROOT / "fixtures"
    log_path: Path = ROOT / "logs" / "llm_calls.jsonl"


def get_settings(load_env: bool = True) -> Settings:
    if load_env:
        load_dotenv(ROOT / ".env")
    env = os.environ.get
    return Settings(
        mode=env("EHS_MODE") or "demo",
        provider=env("EHS_LLM_PROVIDER") or "gemini",
        gemini_model=env("EHS_GEMINI_MODEL") or PLACEHOLDER_GEMINI,
        claude_model=env("EHS_CLAUDE_MODEL") or PLACEHOLDER_CLAUDE,
        gemini_key=env("GEMINI_API_KEY") or None,
        anthropic_key=env("ANTHROPIC_API_KEY") or None,
    )
