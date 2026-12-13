# Shared approval queue Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Photo findings and incident reports pass one queue: direct manager, then safety officer; only officer-approved items reach corrective actions, the toolbox talk and the SIF export.

**Architecture:** `common/approvals.py` owns storage (append-only JSON lines) and rules; `app/approval_ui.py` is the one approval screen, drawn inside the Corrective actions tab. m02 and m03 only submit items; m04, m05 and the SIF export only read approved results.

**Tech Stack:** Python 3.12, Pydantic, Streamlit (`AppTest`), pytest. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-13-shared-approval-queue-design.md`

## Global Constraints

- Run everything with `.venv\Scripts\python.exe` (tests: `.venv\Scripts\python.exe -m pytest -q`). Baseline: all tests pass.
- Demo data only; demo mode needs no API key.
- One commit per task, on `main`, no push. Show the diff and wait for a yes before each commit. Commit messages end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Officer name string: `ממונה בטיחות`. Approver selector label: `Approver (demo, no login)`.
- Nothing reaches the action queue, m05 or the SIF export without the officer's approval. A reporter's name or id never reaches a prompt or the SIF export.
- Model and user text is untrusted: render through `rtl.md_escape`.
- New UI headings are bilingual (`bi` / `ui_kit`), as in the existing tabs.
- m01 is not touched.

## Review Focus

1. A critical item left with the manager: it shows in the escalation report after one day (Task 5).
2. A stale screen approves a stage the item has already left: nothing happens (Task 2).
3. The manager's due date has passed when the officer opens the item: the date is empty and approval is blocked, no crash (Task 3).
4. The officer's fields show what the manager saved, not leftover widget state (Task 3).
5. An uploaded photo with an odd or Hebrew file name: the image is saved inside `data/queue/images/` (Task 2).
6. A saved image is missing when the card is drawn: the card still renders with the text (Task 4).

---

### Task 1: Move the action-queue helpers to `common/`

**Files:**
- Create: `common/action_queue.py`
- Modify: `modules/m02_photo_hazards/action_queue.py` (keeps only `enqueue_approved`, importing the rest), `modules/m04_corrective_actions/actions.py`, `modules/m03_incident_intake/approval.py`, `modules/m02_photo_hazards/ui.py`

**Interfaces:**
- Produces: `common.action_queue.default_queue_path() -> Path`, `default_due_date(risk_level: str, today: date | None = None) -> date`, `append_actions(actions: list[CorrectiveAction], path: Path) -> int`, `load_queue(path: Path) -> list[CorrectiveAction]`. Bodies move unchanged; `load_queue` comes from `actions.py`, which re-imports it.

- [ ] **Step 1:** Move the four functions and `DAYS_BY_RISK`; fix imports. `actions.py` calls `action_queue.default_queue_path()` through the module, so Task 2's test isolation reaches it.
- [ ] **Step 2:** Run the full suite. Expected: all pass, with no test edited.
- [ ] **Step 3:** Commit `refactor(common): move the action queue helpers to common`.

### Task 2: The shared approval queue (logic only)

**Files:**
- Create: `common/approvals.py`, `tests/conftest.py`, `tests/test_approvals.py`

**Interfaces:**
- Consumes: Task 1 (call as `action_queue.default_queue_path()` through the module, so tests can patch it).
- Produces:

```python
OFFICER = "ממונה בטיחות"
Stage = Literal["manager", "officer"]

class Item(BaseModel):          # exactly one of incident / finding (validator)
    item_id: str                # "I-<incident_id>" | "F-<finding_id>", also the action_id
    reporter_id: str | None
    submitted_on: date
    incident: Incident | None = None
    finding: Finding | None = None
    image_name: str | None = None

class Decision(BaseModel):
    item_id: str
    stage: Stage
    approve: bool
    action_text: str = ""
    owner: str = ""
    due_date: date | None = None
    reason: str = ""            # required when approve is False
    decided_on: date

def queue_dir() -> Path                       # settings data_dir / "queue"
def employees() -> dict[str, Employee]
def manager_of(employee_id: str | None) -> str | None
def person_name(employee_id: str | None) -> str          # None -> OFFICER
def submit_incident(incident: Incident, reporter_id: str | None = None) -> str
def submit_finding(finding: Finding, reporter_id: str | None, image: bytes | None = None) -> str
    # both return "queued" | "already_pending" | "already_approved" | "already_rejected"
def status(item_id: str) -> str | None        # "manager" | "officer" | "approved" | "rejected"
def waiting() -> dict[str, list[Item]]        # approver id -> items; "" is the officer
def last_decision(item_id: str) -> Decision | None
def prefill(item: Item, today: date | None = None) -> tuple[str, str, date | None]
def owner_options() -> list[str]              # every employee name, then OFFICER
def approve(item_id: str, stage: Stage, action_text: str, owner: str, due_date: date | None) -> bool
def reject(item_id: str, stage: Stage, reason: str) -> bool
def rejection_reason(item_id: str) -> str | None
def level(item: Item) -> str                  # severity or risk_level
def days_waiting(item: Item, today: date | None = None) -> int   # from submitted_on
def approved() -> list[tuple[Item, Decision]] # officer-approved, with the officer's decision
def approved_incidents() -> list[Incident]
def image_path(item: Item) -> Path | None     # None if there is no saved file
```

Files: `queue_dir()/approval_items.jsonl`, `approval_decisions.jsonl`, `images/<sha256[:16]>.jpg`. One `threading.Lock` around each check-and-append. A broken line is an error, never skipped. `submit_finding` gets already downscaled bytes. `approve` and `reject` return False unless `status(item_id) == stage`; `approve` raises `ValueError` for a blank action, an owner not in `owner_options()`, a missing date or a past date; `reject` raises `ValueError` for a blank reason (stripped before saving); on the officer stage it appends the `CorrectiveAction` (source `item` kind, `source_ref` = incident or finding id) before the decision.

`prefill`: at the officer stage with a manager decision, its three fields. Otherwise action = finding's `suggested_action` or `""`; owner = the manager's name, or `OFFICER`; due = `default_due_date(risk_level)` for a finding, `None` for an incident. A date before `today` becomes `None`.

- [ ] **Step 1:** Write `tests/conftest.py`, an autouse fixture that isolates every test from `data/queue/`:

```python
@pytest.fixture(autouse=True)
def isolated_queue(tmp_path, monkeypatch):
    queue = tmp_path / "queue"
    monkeypatch.setattr(approvals, "queue_dir", lambda: queue)
    monkeypatch.setattr(action_queue, "default_queue_path", lambda: queue / "actions.jsonl")
    return queue
```

- [ ] **Step 2:** Write the failing tests. `WORKER, MANAGER = "E003", "E001"`; `DUE = date.today() + timedelta(days=7)`; `"דנה"` / `"נועם"` below stand for two names taken from `owner_options()`.

```python
@pytest.mark.parametrize("submit", [submit_an_incident, submit_a_finding])
def test_two_stages_end_with_one_action(submit):
    item_id = submit(WORKER)
    assert approvals.status(item_id) == "manager"
    assert approvals.approve(item_id, "manager", "א", "דנה", DUE) is True
    assert actions() == [] and approvals.approved() == []
    assert approvals.approve(item_id, "officer", "ב", "נועם", DUE) is True
    [a] = actions()
    assert (a.action_id, a.text, a.owner, a.due_date) == (item_id, "ב", "נועם", DUE)
    assert approvals.status(item_id) == "approved"

def test_stale_stage_does_nothing():
    item_id = submit_an_incident(WORKER)
    approvals.approve(item_id, "manager", "א", "דנה", DUE)
    assert approvals.approve(item_id, "manager", "א", "דנה", DUE) is False
    assert approvals.reject(item_id, "manager", "כפול") is False
    assert approvals.status(item_id) == "officer" and actions() == []

@pytest.mark.parametrize("stage", ["manager", "officer"])
def test_reject_is_final_and_keeps_its_reason(stage):
    ...  # advance to `stage`, reject with "  לא מפגע  "; status "rejected", no action,
         # approved() == [], rejection_reason == "לא מפגע",
         # resubmitting returns "already_rejected"

def test_reject_needs_a_reason():
    ...  # reject(item, "manager", "  ") raises ValueError; status stays "manager"

def test_owner_must_come_from_the_list():
    assert approvals.owner_options()[-1] == approvals.OFFICER
    ...  # approve with owner "מישהו אחר" raises ValueError; no decision written

def test_days_waiting_counts_from_submission():
    ...  # item submitted_on = today - 4 days: days_waiting == 4, also at the officer stage

@pytest.mark.parametrize("reporter", [None, "E001"])
def test_no_manager_goes_to_the_officer(reporter):
    item_id = submit_an_incident(reporter)
    assert approvals.status(item_id) == "officer"
    assert list(approvals.waiting()) == [""]

@pytest.mark.parametrize("action, owner, due", [
    (" ", "דנה", DUE), ("א", " ", DUE), ("א", "דנה", None),
    ("א", "דנה", date.today() - timedelta(days=1))])
def test_all_three_fields_are_required(action, owner, due):
    ...  # pytest.raises(ValueError); status unchanged, no action

def test_resubmit_reports_the_state():
    ...  # "queued", then "already_pending", after both approvals "already_approved"

def test_prefill_follows_the_table():
    ...  # the six cells of spec §4, OFFICER for a no-manager item, the manager's three
         # values at the officer stage, and None for a manager date before `today`

def test_image_is_saved_by_content_hash():
    f = finding(image_ref="..\\..\\תמונה<1>.jpg")
    approvals.submit_finding(f, WORKER, b"jpeg-bytes")
    [item] = approvals.waiting()[MANAGER]
    path = approvals.image_path(item)
    assert path.parent == approvals.queue_dir() / "images" and path.read_bytes() == b"jpeg-bytes"
```

- [ ] **Step 3:** Run `pytest tests/test_approvals.py -q`. Expected: FAIL, module missing.
- [ ] **Step 4:** Implement `common/approvals.py`.
- [ ] **Step 5:** Run the full suite. Expected: all pass.
- [ ] **Step 6:** Commit `feat(approvals): one two-stage queue for findings and incidents`.

### Task 3: Incidents use the shared queue, with the new approval screen

**Files:**
- Create: `app/approval_ui.py`, `tests/test_approval_ui.py`
- Modify: `modules/m03_incident_intake/server.py`, `modules/m03_incident_intake/ui.py`, `modules/m04_corrective_actions/ui.py`, `modules/m05_toolbox_talk/source.py`
- Delete: `modules/m03_incident_intake/store.py`, `modules/m03_incident_intake/approval.py`, `tests/test_m03_manager_approval.py`
- Test: `tests/test_m03_server_workflow_ui.py`, `tests/test_m05_talk.py`, `tests/test_m05_ui_workflow.py`, `tests/test_rtl.py`

**Interfaces:**
- Produces: `app.approval_ui.render() -> None`; `modules.m03_incident_intake.ui.render_sif_export() -> None` (replaces its `render_approval`); `approved_sif_json()` reads `approvals.approved_incidents()`.
- Widget keys: selector `approval_approver` (values: manager ids, `""` for the officer); per item `ap_action_`, `ap_owner_` (selectbox over `owner_options()`), `ap_due_`, `ap_reason_`, `ap_ok_`, `ap_no_` followed by `{stage}_{item_id}`; the manager's proposal is a container with key `ap_proposed_officer_{item_id}`.

Screen: one section "Waiting for approval: N / ממתינים לאישור: N"; a card per item of the chosen approver with source, severity, reporter, days waiting, description, location, missing fields, 5 Why, three editable fields, a rejection reason field, Approve, Reject. At the officer stage with a manager decision, a read-only line "Manager proposed / המנהל הציע" shows its action, owner and due date (escaped). Reject with an empty reason shows a warning. The m03 tab's "already rejected" message includes `rejection_reason`. After a manager approval a message "Moved to the safety officer" survives the rerun (keep it in `session_state`). `ValueError` from `approve` shows as `st.warning`. `m05 source` takes approved incidents from `approvals.approved_incidents()`. The server calls `approvals.submit_incident`; `already_pending` and `queued` both map to `pending_approval`; its pending message reads "Report received. It awaits the approval of the reporter's manager and of the safety officer."

- [ ] **Step 1:** Write the failing UI tests (`screen()` runs `approval_ui.render()` in `AppTest`, `item` is an incident reported by E003):

```python
def test_manager_then_officer_in_the_screen():
    at = screen()
    assert at.selectbox(key="approval_approver").value == MANAGER
    at.button(key=f"ap_ok_manager_{item}").click().run()        # no action text yet
    assert at.warning and approvals.status(item) == "manager"
    at.text_input(key=f"ap_action_manager_{item}").set_value("לתקן את המעקה")
    at.date_input(key=f"ap_due_manager_{item}").set_value(DUE)
    at.button(key=f"ap_ok_manager_{item}").click().run()
    assert approvals.status(item) == "officer"
    assert at.text_input(key=f"ap_action_officer_{item}").value == "לתקן את המעקה"
    # proposed_text: the markdown inside the container ap_proposed_officer_<item>
    assert "לתקן את המעקה" in proposed_text(at, item)
    at.text_input(key=f"ap_action_officer_{item}").set_value("לתקן ולסמן")
    at.button(key=f"ap_ok_officer_{item}").click().run()
    assert not at.exception and actions()[0].text == "לתקן ולסמן"

def test_passed_manager_date_is_empty_and_blocks():
    ...  # append a manager Decision dated yesterday; officer screen renders without
         # exception, date value is None, Approve shows a warning

def test_reject_in_the_screen_needs_a_reason():
    ...  # ap_no_manager_<item> with no reason: warning, status "manager";
         # with ap_reason_manager_<item> = "כפול": status "rejected", no action

def test_resubmitting_a_rejected_report_shows_the_reason():
    ...  # reject with "כפול", submit the same report in the m03 tab: an error containing "כפול"
```

- [ ] **Step 2:** Run them. Expected: FAIL, `app.approval_ui` missing.
- [ ] **Step 3:** Implement the screen; switch server, m03 tab, m04 tab (`approval_ui.render()`, then `render_sif_export()`, then the old photo approval) and m05 source; delete the two m03 files.
- [ ] **Step 4:** Move the old tests to the new API, keeping their assertions: `store.add_pending` → `approvals.submit_incident`; `store.list_pending` → `[i.incident for v in approvals.waiting().values() for i in v]`; `store.submit` / `store.approve` → a test helper that approves through the officer; drop their `default_store_path` patches. Carry over from the deleted file: unknown employee id is 400, reporter not in the incident record, submit tab names the manager and shows no approval controls, submit needs a reporter. The SIF test asserts the download is absent after the manager's approval and counts 1 after the officer's.
- [ ] **Step 5:** Run the full suite. Expected: all pass.
- [ ] **Step 6:** Commit `feat(m03): incidents need the manager and then the safety officer`.

### Task 4: Photo findings use the shared queue

**Files:**
- Modify: `modules/m02_photo_hazards/ui.py`, `modules/m02_photo_hazards/analyze.py`, `common/schemas.py` (remove `Finding.approved_by_officer`), `app/approval_ui.py`, `modules/m04_corrective_actions/ui.py`
- Delete: `modules/m02_photo_hazards/action_queue.py`, `tests/test_m02_queue.py`
- Test: `tests/test_m02_ui.py`, `tests/test_m02_analyze.py`, `tests/test_approvals.py`, `tests/test_approval_ui.py`

**Interfaces:**
- Consumes: `approvals.submit_finding`, `imaging.downscale`.
- Produces: m02 widget keys `m02_reporter` (selectbox of employee ids, no default) and `m02_submit`.

The analysis state also keeps the downscaled image bytes. The section "Send for approval / שליחה לאישור" sends every finding; success message names the first approver and the count; already-submitted and rejected findings are reported, not queued, and a rejected one shows its `rejection_reason`. No reporter chosen: warning, nothing queued. `render_approval`, the owner, due date and send-to-queue controls are removed. The card for a finding shows the image if `image_path` returns one, hazard, risk level, reporter.

- [ ] **Step 1:** Write the failing tests:

```python
def test_photo_is_sent_for_approval_from_the_employee_tab():
    at = analyzed_tab()                      # demo, first eval image
    at.button(key="m02_submit").click().run()
    assert at.warning and approvals.waiting() == {}
    at.selectbox(key="m02_reporter").set_value("E003").run()
    at.button(key="m02_submit").click().run()
    items = approvals.waiting()["E001"]
    assert items and all(approvals.image_path(i).exists() for i in items)
    assert not at.checkbox

def test_card_renders_without_its_image():
    ...  # submit with image bytes, delete the file; screen() has no exception, shows the hazard
```

  Keep the escaping test, now drawing `approval_ui.render()` over a submitted finding with the Markdown payloads. Move from the deleted file: `default_due_date` ordering and "same file name, different images are both queued; same image again is not" (through `submit_finding`).
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement; delete the old module, the schema field and its uses.
- [ ] **Step 4:** Run the full suite. Expected: all pass; `grep -rn approved_by_officer modules common app tests` finds nothing.
- [ ] **Step 5:** Commit `feat(m02): photo findings go through the shared approval queue`.

### Task 5: Waiting items join the escalation report

**Files:**
- Modify: `modules/m04_corrective_actions/escalation.py`, `modules/m04_corrective_actions/ui.py`
- Test: `tests/test_m04_escalation.py`, `tests/test_m04_eval_ui_workflow.py`

**Interfaces:**
- Consumes: `approvals.waiting`, `approvals.status`, `approvals.level`, `approvals.days_waiting`.
- Produces:

```python
WAIT_LIMIT_DAYS = {"critical": 1, "high": 3, "serious": 3}   # anything else: DEFAULT_WAIT_DAYS
DEFAULT_WAIT_DAYS = 7

@dataclass(frozen=True)
class WaitingEscalation:
    item: Item
    stage: Stage
    days_waiting: int
    escalate_to: str       # "safety officer" if stage == "manager", else "plant management"

def escalate_waiting(today: date) -> list[WaitingEscalation]   # days_waiting > limit, oldest first
```

The report file gets a section "Waiting for approval" after the overdue actions. In the tab, the overdue table gains a column `kind` with `overdue action` / `waiting approval` (bilingual in `VALUE_LABELS`), and waiting rows show the item id, escalate-to, days and the first approver as owner. In demo mode the tab's report date is `DEMO_DATE`, so a test submits with `submitted_on` set explicitly.

- [ ] **Step 1:** Write the failing tests:

```python
@pytest.mark.parametrize("level, days, escalated", [
    ("critical", 1, False), ("critical", 2, True),
    ("high", 3, False), ("high", 4, True),
    ("low", 7, False), ("low", 8, True)])
def test_waiting_finding_is_escalated_after_its_limit(level, days, escalated):
    ...  # finding submitted today - days, at the manager stage

def test_target_depends_on_the_stage():
    ...  # waiting at the manager -> "safety officer"; after manager approval -> "plant management"

def test_decided_items_are_never_escalated():
    ...  # an approved item and a rejected item, both 30 days old: escalate_waiting == []

def test_report_and_tab_list_waiting_items():
    ...  # report text contains the item id under "Waiting for approval";
         # the tab's table has a "waiting approval" row
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the full suite. Expected: all pass.
- [ ] **Step 5:** Commit `feat(m04): escalate items left waiting for approval`.

### Task 6: The toolbox talk reads findings and approved actions

**Files:**
- Modify: `modules/m05_toolbox_talk/source.py`, `modules/m05_toolbox_talk/talk.py`, `modules/m05_toolbox_talk/ui.py`
- Test: `tests/test_m05_talk.py`, `tests/test_m05_ui_workflow.py`

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class Event:
    event_id: str          # incident_id or finding_id
    on: date               # incident: occurred_on; finding: submitted_on
    level: str             # severity or risk_level
    category: str          # finding: "safety walk"
    what: str              # description_he or hazard
    causes: tuple[str, ...] = ()
    action: str = ""       # the officer-approved action
    @classmethod
    def from_incident(cls, incident: Incident, action: str = "") -> "Event"

def month_events(month: str) -> list[Event]     # replaces month_incidents; approved wins over seed
def build_prompt(month: str, events: list[Event]) -> str
```

`ui.DEMO_MONTH = "2026-11"` is the default month in demo mode; live mode uses `latest_month()`. Above the write button, a section "Events in this talk / האירועים בשיחה" (key `m05_events`) shows a table of `month_events(month)`: date, source (incident / photo finding), level, category. No `what`, `causes` or `action` columns. A bad month shows the existing error instead of the table. The prompt says "Events of this month (incidents and safety-walk findings; names and contact details removed)" and adds `corrective action: <scrubbed>` when there is one.

- [ ] **Step 1:** Write the failing tests:

```python
def test_approved_finding_and_its_action_reach_the_prompt():
    approve_finding(hazard="כבל חשוף", action="להחליף את הכבל")   # through both stages
    prompt = build_prompt(THIS_MONTH, month_events(THIS_MONTH))
    assert "כבל חשוף" in prompt and "להחליף את הכבל" in prompt

def test_manager_approval_alone_is_not_read():
    ...  # THIS_MONTH events do not contain the item

def test_names_in_an_approved_action_are_scrubbed():
    ...  # action holds an employee's full name; leaked_words(prompt) == []

def test_demo_default_month_stays_november():
    ...  # after approve_finding, the m05 tab's m05_month value is "2026-11"

def test_events_table_shows_an_approved_finding_in_demo():
    ...  # approve_finding this month, set m05_month to it: the m05_events table has a
         # "photo finding" row and no column holding the hazard text
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement; update existing callers (`month_incidents` → `month_events` and `event_id`, `build_prompt` gets `Event.from_incident(...)`).
- [ ] **Step 4:** Run the full suite. Expected: all pass.
- [ ] **Step 5:** Commit `feat(m05): the talk covers approved findings and their actions`.

### Task 7: On-screen texts describe the two stations

**Files:**
- Modify: `app/ui_kit.py`, `app/registry.py`, `modules/m02_photo_hazards/ui.py`, `modules/m03_incident_intake/ui.py`, `modules/m04_corrective_actions/ui.py`
- Test: `tests/test_approval_ui.py`

- [ ] **Step 1:** Write the failing test:

```python
def test_both_process_strips_show_manager_then_officer():
    for strip in (ui_kit.PHOTO, ui_kit.INCIDENT):
        en = [e for e, _ in strip]
        assert en.index("Manager approves") + 1 == en.index("Officer approves")
```

- [ ] **Step 2:** Run it. Expected: FAIL.
- [ ] **Step 3:** Add `("Manager approves", "אישור המנהל")`, `("Officer approves", "אישור הממונה")` to both strips; change the info boxes, the captions under the results and the overview bullets to "the reporter's manager, then the safety officer".
- [ ] **Step 4:** Run the full suite, then open the app (`.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py`) and walk one photo and one report to the action table.
- [ ] **Step 5:** Commit `docs(app): tab texts show manager then officer`.

### Task 8: Documentation and GIFs

**Files:**
- Modify: `SPEC.md`, `README.md`, the READMEs of m02, m03, m04, m05, `scripts/capture_gifs.py`, `docs/gifs/`

- [ ] **Step 1:** Update the text as in spec §9: a dated decision row, §2 connections, §6 contracts (`Finding` field removed, `Item` / `Decision` added), §7 rows m02, m03, m05; English and Hebrew parts of `README.md`; the m05 demo-month limitation.
- [ ] **Step 2:** In `capture_gifs.py`, m02 and m03 pick a reporter, send, approve as manager (owner from the list), then as officer with the "Manager proposed" line in frame; m05 shows the events table.
- [ ] **Step 3:** Run `.venv\Scripts\python.exe scripts/capture_gifs.py --only m02 m03 m04 m05` and look at each GIF.
- [ ] **Step 4:** Run `.venv\Scripts\python.exe scripts/check_readme_sections.py` and the full suite. Expected: both pass.
- [ ] **Step 5:** Commit `docs: describe the shared approval queue and recapture GIFs`.
