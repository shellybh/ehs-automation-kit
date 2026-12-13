"""The demo has no login: it stays on this machine and sends no usage data."""
import tomllib

from common.config import ROOT


def test_streamlit_is_local_and_sends_no_usage_stats():
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert config["server"]["address"] == "localhost"
    assert config["browser"]["gatherUsageStats"] is False
