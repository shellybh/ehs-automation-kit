# Design and plan: a draft message to the owner of an approved action

Date: 2026-12-26. Status: approved. Extends m04 (`SPEC.md` §7).

## Intent
After the safety officer approves an item, nobody tells the owner (the person assigned to do
the action) that they have an action to do.
The kit drafts the message; a person sends it.

**Goals:** a ready message per approved action, shown in the Corrective actions tab, downloadable
there and written to files by one command.

**Non-goals:** real sending, reminders, a new message when the officer sends an action back,
messages for the seeded demo actions.

**Anti-goals:** the reporter's name or the incident description in the message; an approval that
fails because of the message.

## Approaches
| Approach | For | Against |
|---|---|---|
| **A. Build the text from the saved decision (chosen)** | always matches what was approved; nothing extra to write or repair | a file exists only after a download or the command |
| B. Write a file inside `approve()` | a file exists at once | a second write that can fail after the approval was saved (removed on purpose in PR #10) |

## Rules
- Included: officer-approved actions that are open and not reported done.
- Text (Hebrew, plain `.txt`): action id, owner, action, due date, background (a photo finding's
  hazard, or an incident's location if known), how to report done, the demo disclaimer.
- Plain Python, no model. Nothing is sent, and the screen says so.
- An unreadable item line drops the background, not the message. An unreadable decision gives no
  message; the tab already warns, and the command warns too.
- Line breaks in saved text become spaces. The file name holds only letters, digits, `-` and `_`.

## Plan
1. `modules/m04_corrective_actions/owner_message.py`: `pending() -> list[CorrectiveAction]`,
   `message(action, item) -> str`, `file_name(action_id) -> str`, `write_messages(out_dir, today)
   -> list[Path]` (`<out>/<today>/owner_messages/`), `main()`. Tests first: `tests/test_m04_owner_message.py`.
2. `render()` in `modules/m04_corrective_actions/owner_message_ui.py`, called by the tab after the
   approvals. Tests first, in the same file.
3. Module README and top README (English and Hebrew), including that nobody is notified.
