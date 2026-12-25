from collections import Counter
from datetime import timedelta

import yaml
from streamlit.testing.v1 import AppTest

from app import registry
from common import approvals, clock
from common.config import ROOT, Settings
from common.schemas import Finding
from modules.m04_corrective_actions import eval as ev


def test_eval_set_shape():
    rows = ev.load_eval_set()["actions"]
    labels = Counter(r["label"] for r in rows)
    assert len({r["id"] for r in rows}) == len(rows) == len({r["text"] for r in rows})
    assert all(labels[k] >= 4 for k in
               ("elimination", "substitution", "engineering", "administrative", "ppe"))
    assert labels[None] >= 1  # "not enough information" cases


def test_score_counts_matches():
    rows = [{"id": "1", "text": "a", "label": "ppe"}, {"id": "2", "text": "b", "label": None},
            {"id": "3", "text": "c", "label": "engineering"}]
    r = ev.score(rows, {"1": "ppe", "2": None, "3": "ppe"})
    assert (r.correct, r.total) == (2, 3) and r.misses == [("3", "c", "engineering", "ppe")]


def test_demo_eval_report_warns_it_is_not_model_accuracy():
    report = ev.format_report(ev.run_eval(Settings(mode="demo")), "demo", verified=False)
    assert "NOT model accuracy" in report and "Accuracy: 19/22" in report
    assert "not yet verified" in report


def test_tab_renders_and_classifies_in_demo(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    assert "Corrective actions · פעולות מתקנות" in [t for t, _ in registry.discover()]

    def app():
        from modules.m04_corrective_actions import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    assert not at.exception
    at.button(key="m04_run").click().run(timeout=30)
    assert not at.exception and not at.error
    assert len(at.dataframe) == 2
    keys = {m.key for m in at.multiselect}
    assert at.multiselect(key="m04_overdue_filter_owner").label == "Owner · אחראי"
    assert at.multiselect(key="m04_overdue_filter_escalate to").label == "Escalate to · מועבר אל"
    assert {"m04_overdue_filter_level", "m04_class_filter_class"} <= keys
    classes = at.multiselect(key="m04_class_filter_class").options
    assert "PPE · ציוד מגן אישי" in classes and "ppe" not in classes
    at.multiselect(key="m04_class_filter_class").set_value(["PPE · ציוד מגן אישי"]).run(timeout=30)
    assert not at.exception
    assert set(at.dataframe[1].value["class"]) == {"PPE · ציוד מגן אישי"}
    assert "Plant management · הנהלת המפעל" in set(at.dataframe[0].value["escalate to"])


def test_scheduled_action_runs_escalation():
    wf = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "m04_escalation.yml").read_text(encoding="utf-8"))
    triggers = wf.get("on", wf.get(True))
    assert "schedule" in triggers and "workflow_dispatch" in triggers
    steps = " ".join(str(s) for s in wf["jobs"]["escalation"]["steps"])
    assert "modules.m04_corrective_actions.escalation" in steps and "--today 2026-11-30" in steps
    assert "upload-artifact" in steps and "secrets." not in str(wf)


def test_m04_relabel_keeps_unknown_codes_and_the_input():
    import pandas as pd

    from modules.m04_corrective_actions import ui
    raw = pd.DataFrame({"status": ["open", "weird"], "class": ["ppe", "not classified"]})
    shown = ui.relabel(raw, ui.VALUE_LABELS)
    assert list(shown["status"]) == ["Open · פתוחה", "weird"]
    assert list(shown["class"]) == ["PPE · ציוד מגן אישי", "Not classified · לא סווג"]
    assert list(raw["status"]) == ["open", "weird"]


def test_old_classification_is_hidden_after_the_action_list_changes(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")

    def app():
        import streamlit as st

        from modules.m04_corrective_actions import ui
        from modules.m04_corrective_actions.actions import load_actions
        if st.session_state.get("extra"):
            extra = load_actions()[0].model_copy(update={"action_id": "I-new"})
            ui.load_actions = lambda: [*load_actions(), extra]
        else:
            ui.load_actions = load_actions
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.button(key="m04_run").click().run(timeout=30)
    assert len(at.dataframe) == 2
    at.session_state["extra"] = True
    at.run(timeout=30)
    assert not at.exception and len(at.dataframe) == 1
    assert any("changed" in i.value for i in at.info)


def test_waiting_items_show_in_the_overdue_table(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    approvals.submit_finding(Finding(finding_id="img01-aaaa-01", image_ref="img01.jpg",
                                     hazard="exposed cable", risk_level="high",
                                     suggested_action="replace it"), "E003")

    def app():
        from modules.m04_corrective_actions import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.date_input(key="m04_today").set_value(clock.today() + timedelta(days=4)).run(timeout=30)
    assert not at.exception
    table = at.dataframe[0].value
    [row] = table[table["id"] == "F-img01-aaaa-01"].to_dict("records")
    assert row["kind"].startswith("Waiting approval")
    assert row["owner"] == approvals.person_name("E001")
    assert set(table["kind"].str.split(" ·").str[0]) == {"Overdue action", "Waiting approval"}
