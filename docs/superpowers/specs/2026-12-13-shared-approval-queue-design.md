# Design: one approval queue for photo findings and incident reports

Date: 2026-12-13. Status: approved. Amended 2026-12-13 after review: rejection reason, owner
from a list, escalation of waiting items, the manager's proposal shown to the officer, the m05
events table. Amends `SPEC.md` (§2, §6, §7).

## 1. Intent

Simplify the flows. Everything reported from the floor passes the same two stations, and only
what the safety officer approved moves on.

```
m02 photo finding ──┐
                    ├─> direct manager ─> safety officer ─┬─> corrective actions (m04)
m03 incident report ┘                                     └─> toolbox talk (m05)

m01 compliance dates (medical checks and training): unchanged, separate
```

## 2. Goals, non-goals, anti-goals

**Goals:** one queue, one set of rules and one approval screen for both sources.

**Non-goals:** returning an item from the officer to the manager, notifications, a history screen,
login or permissions, migrating old runtime files (`data/queue/` is gitignored demo state).

**Anti-goals:** anything reaching the action queue, the toolbox talk or the SIF export without the
officer's approval; a reporter's name reaching a prompt or the SIF export.

## 3. Approaches

| Approach | For | Against |
|---|---|---|
| **A. One shared approval queue (chosen)** | one logic, one screen, one set of tests | largest change to existing code |
| B. Add an officer stage to each module | touches less working code | same logic twice, the flows drift apart |
| C. Shared stage logic, separate storage and screens | less change than A | still two approval areas for the user |

## 4. Rules

**Amended 2026-12-25**, replacing what rules 2, 3, 4 and 8 say on these points:
- A manager's rejection is a recommendation. The item goes to the officer with the reason, and only
  the officer ends it.
- A report is an accident (with a severity), or a near miss or a hazard (with a risk level).
- A `serious` or `critical` accident, or a near miss, hazard or finding with a `critical` risk, waits at the manager and at the officer from the start. The
  officer may decide first; the manager may propose until then. Its wait is escalated once, to
  plant management. Other findings start at the manager.
- The officer may correct the report type and the severity or risk level when approving. The corrected value goes to m05
  and the SIF export; the model's value stays in the items file.

1. **Submit.** m02: the employee analyzes a photo, picks who is reporting and presses "Send for
   approval"; each finding becomes its own item. m03: as today (app or local endpoint).
2. **Who is first.** The reporter's direct manager. A reporter with no manager, or a report with no
   employee id, goes straight to the safety officer, who then makes the only approval.
3. **Manager.** Fills or edits three fields: corrective action, owner, due date. Approve moves the
   item to the officer. Reject ends it.
4. **Officer.** Sees the manager's three fields, may edit them, then approves or rejects. Reject is
   final. There is no return to the manager.
5. **All three fields are required** to approve at either stage; the due date cannot be in the past.
   An officer approving after the manager's date passed must pick a new one.
   The owner is chosen from a list: every employee plus "ממונה בטיחות". No free text, so the
   overdue escalation always names a real person.
   **A reason is required to reject** at either stage. It is stored with the decision.
6. **On officer approval:** the item gets one `CorrectiveAction` in m04 (`I-<incident_id>` or
   `F-<finding_id>`, source `incident` / `finding`), read from the officer's decision (since 2026-12-26:
   one write, so a failed write leaves no action without an approval), and the item becomes visible to m05 and, for
   incidents, to the SIF export.
7. **Resubmitting** the same report or photo creates no second item (ids already depend on content);
   the message says whether it is pending, approved or rejected, and for a rejected item shows the
   rejection reason. **Changed 2026-12-26:** this holds for the same reporter. The same report from
   another reporter is a separate item, and the card of an item that may be a duplicate lists the
   similar ones (`approvals.similar`). Nothing is merged or blocked.
8. **Waiting items are escalated** (plain Python, no AI). An item still waiting for approval longer
   than its limit, counted in days from submission, joins the escalation report:

   | Level | Limit |
   |---|---|
   | finding `critical` / incident `critical` | 1 day |
   | finding `high` / incident `serious` | 3 days |
   | anything else | 7 days |

   Waiting at the manager: escalated to the safety officer. Waiting at the officer: escalated to
   plant management. (Lead's call: the targets reuse the existing ladder names.)

Prefill at the manager stage:

| Field | Photo finding | Incident |
|---|---|---|
| Corrective action | the model's suggestion | empty |
| Owner | empty (**changed 2026-12-26**) | empty (**changed 2026-12-26**) |
| Due date | by risk level (today's `DAYS_BY_RISK`) | empty |

The owner is always chosen, also for an item that starts at the officer. It was prefilled with the
manager or the officer until 2026-12-26; since then a draft message goes to the owner, so an unnoticed
default would address the wrong person. The officer still sees the owner the manager chose.

## 5. Data

- New shared module (proposed `common/approvals.py`) holds storage and rules. It replaces
  `modules/m03_incident_intake/store.py`, `approval.py` and `enqueue_approved` in m02.
- Storage stays append-only JSON lines under `data/queue/`, because the app and the endpoint are
  separate processes: one file of submitted items, one of decisions. An item's stage is derived
  from its decisions.
- **Changed 2026-12-26:** a lock file (`data/queue/.lock`) is held from the check to the write, also
  between processes. A line that cannot be read no longer stops the queue: the rest goes on, and the
  m04 and m05 tabs and the escalation report name the file and the line. An unreadable decision counts
  as no decision, so the item waits again; it is never taken as an approval.
- **Item:** id, source, reporter id (may be empty), submission date, the payload (`Incident` or
  `Finding`), and for findings the saved downscaled image.
- **Decision:** item id, stage (manager / officer), approve or reject, the three fields, the
  rejection reason, date.
- The action is written before the officer's decision, so a retry after a failure skips the action
  that already exists (same as today).
- `Finding.approved_by_officer` is removed: the decisions file is now the only source of truth.
  `CorrectiveAction` and `Incident` do not change.

## 6. Screens

- Approvals stay at the top of the Corrective actions tab, as one section replacing the two
  existing ones.
- One selector, "Approver (demo, no login)": each manager who has items waiting, and the safety
  officer, each with a count. Each sees only the items at their own stage.
- A card shows the source (photo or report), risk or severity, the reporter, the details (photo and
  hazard, or description, missing fields and 5 Why), the three editable fields (owner as a list),
  a rejection reason field, Approve and Reject. The report details themselves are not editable.
- At the officer stage, a read-only line above the fields shows what the manager proposed
  (action, owner, due date), so a change by the officer is visible.
- Days waiting are shown on each card.
- After a manager approves, a message says the item moved to the safety officer.
- The SIF download stays in the same tab and counts officer-approved incidents only.
- m02 employee tab: gains the reporter selector and the send button; the old owner / due date /
  "send to queue" controls are removed.
- Process strips, info texts, the overview text and the endpoint message say
  "manager, then safety officer".
- The overdue table in the Corrective actions tab and the escalation report file (`escalation.py`)
  list waiting items (rule 8) next to overdue actions, with a column saying which it is.

## 7. Toolbox talk (m05)

- Sources: the seeded incidents (as today), approved incidents and approved findings.
- Month: an incident by its event date, a finding by its submission date.
- For each approved item the prompt also gets the approved corrective action. All text goes through
  the existing name and contact scrubbing; the answer is checked as today.
- The tab shows, before the talk, a table of the events the talk is built from: date, source
  (incident / photo finding), severity or risk, category. Computed in Python, so it reflects newly
  approved items in demo mode too. No description text in the table.
- **Demo mode:** the talk is a fixture for 2026-11 only, so the default month stays 2026-11 even
  after newer items are approved, and newly approved items do not change the demo text. The m05
  README states this.

## 8. Tests (the gate)

- A two-stage approval for each source ends with exactly one action in the queue.
- Manager approval alone: nothing in the queue, in m05 or in the SIF export.
- Rejection at either stage: the same three stay empty, and resubmitting is refused.
- A reporter with no manager, and a report with no employee id, need the officer only.
- The officer's edits are what reaches the action queue.
- A missing field or a past due date blocks approval; an owner outside the list is refused; a
  reject without a reason is refused.
- A waiting item past its limit is escalated to the right target; one within it is not; an
  approved or rejected item is never escalated.
- The m05 events table lists a newly approved finding in demo mode.
- No reporter name in the m05 prompt, its output or the SIF export.
- Existing approval, queue and UI tests are rewritten to the new module; m01 tests are untouched.

## 9. Documentation

`SPEC.md` (dated decision, §2 connections, §6 contracts, §7 m02/m03/m05), `README.md`, the m02,
m03, m04 and m05 READMEs, and new GIFs for the changed tabs.

## 10. Left to the builder

File and function names inside the shared module, the layout inside a card, and whether
`append_actions` / `load_queue` move next to it.
