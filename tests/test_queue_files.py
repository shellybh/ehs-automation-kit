"""The queue files under trouble: a line cut in the middle, and two processes writing at once."""
import os
import subprocess
import sys
import time

import pytest
from test_approvals import DUE, OWNER_A, incident

from common import approvals, clock
from common.config import ROOT
from modules.m04_corrective_actions.actions import load_actions
from modules.m05_toolbox_talk.source import month_events

A, B = "I-M03-t0000001", "I-M03-t0000002"


def cut(name: str, keep: int) -> None:
    """Keep only the first `keep` bytes of the last line, as a crash during the write would."""
    path = approvals.queue_dir() / name
    lines = path.read_bytes().rstrip(b"\r\n").split(b"\n")
    path.write_bytes(b"\n".join([*lines[:-1], lines[-1][:keep]]))


def submit(iid: str) -> None:
    approvals.submit_incident(incident(iid.removeprefix("I-")))


def waiting_ids() -> list[str]:
    return [i.item_id for i in approvals.waiting().get("", [])]


def test_the_next_line_is_not_glued_to_a_cut_line():
    submit(A)
    cut(approvals.ITEMS, 40)
    submit(B)
    assert waiting_ids() == [B]


def test_a_line_cut_inside_a_hebrew_letter_does_not_stop_the_file():
    submit(A)
    submit(B)
    path = approvals.queue_dir() / approvals.ITEMS
    cut(approvals.ITEMS, path.read_bytes().split(b"\n")[1].index("ניצוץ".encode()) + 1)
    assert waiting_ids() == [A]


def test_a_broken_line_is_reported_by_file_and_number_without_its_content():
    submit(A)
    submit(B)
    cut(approvals.ITEMS, 40)
    assert approvals.broken_lines() == ["approval_items.jsonl line 2"]


def test_a_broken_officer_decision_returns_the_item_to_the_officer():
    submit(A)
    assert approvals.approve(A, "officer", "לתקן", OWNER_A, DUE)
    cut(approvals.DECISIONS, 40)
    assert waiting_ids() == [A] and A not in {a.action_id for a in load_actions()}
    assert approvals.approve(A, "officer", "לתקן", OWNER_A, DUE)
    assert A in {a.action_id for a in load_actions()}


def test_the_talk_and_the_sif_export_go_on_without_the_broken_line():
    submit(A)
    assert approvals.approve(A, "officer", "לתקן", OWNER_A, DUE)
    submit(B)
    cut(approvals.ITEMS, 40)
    assert [i.incident_id for i in approvals.approved_incidents()] == ["M03-t0000001"]
    assert "M03-t0000001" in {e.event_id for e in month_events(f"{clock.today():%Y-%m}")}


CHILD = """
import sys, time
from datetime import date
from pathlib import Path
from common import approvals
folder, me, item, due = Path(sys.argv[1]), sys.argv[2], sys.argv[3], date.fromisoformat(sys.argv[4])
approvals.queue_dir = lambda: folder / "queue"
write = approvals.append_row
approvals.append_row = lambda *a: (time.sleep(0.3), write(*a))  # a wide window between check and write
(folder / f"ready{me}").touch()
while not (folder / "go").exists():
    time.sleep(0.01)
print(approvals.approve(item, "officer", me, approvals.OFFICER, due))
"""


def test_only_one_process_can_decide_an_item(tmp_path):
    submit(A)
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")} | {"EHS_MODE": "demo"}
    procs = [subprocess.Popen([sys.executable, "-c", CHILD, str(tmp_path), str(n), A, str(DUE)],
                              cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
             for n in range(3)]
    try:
        deadline = time.monotonic() + 60
        while len(list(tmp_path.glob("ready*"))) < 3 and time.monotonic() < deadline:
            time.sleep(0.05)
        (tmp_path / "go").touch()
        results = [p.communicate(timeout=60) for p in procs]
    finally:
        for p in procs:
            p.kill()
    assert sorted(out.strip() for out, _ in results) == ["False", "False", "True"], results
    assert len(approvals.read_rows(approvals.DECISIONS, approvals.Decision)) == 1


def test_a_queue_that_stays_locked_is_a_clear_error(monkeypatch):
    from common import file_lock
    submit(A)
    monkeypatch.setattr(file_lock, "WAIT_SECONDS", 0.2)
    with file_lock.locked(approvals.queue_dir() / approvals.LOCK_FILE):
        with pytest.raises(ValueError, match="busy"):
            submit(B)
    submit(B)
    assert waiting_ids() == [A, B]
