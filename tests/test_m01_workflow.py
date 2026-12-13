import yaml

from common.config import ROOT


def test_m01_weekly_action_runs_report_and_uploads_it():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "m01_weekly.yml").read_text(encoding="utf-8"))
    triggers = wf.get("on", wf.get(True))  # YAML 1.1 reads the bare key `on` as True
    assert "schedule" in triggers and "workflow_dispatch" in triggers
    steps = " ".join(str(s) for s in wf["jobs"]["report"]["steps"])
    assert "modules.m01_compliance_dates.report" in steps
    assert "--today 2026-11-30" in steps  # demo data is frozen at this date
    assert "upload-artifact" in steps
    assert "secrets." not in str(wf)  # no secrets needed
