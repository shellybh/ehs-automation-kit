"""Monthly toolbox talk: this month's incidents (scrubbed) -> a short talk and 3 questions in Hebrew.

Python decides whether there is anything to talk about: a month with no incident calls no model
and writes no talk. The model's answer is checked for personal details before it is returned.
Run: python -m modules.m05_toolbox_talk.talk --month 2026-11 --out reports/m05
"""
import argparse
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

from app.rtl import md_escape
from common import llm
from common.config import Settings, get_settings
from modules.m05_toolbox_talk.privacy import has_personal_details, scrub
from modules.m05_toolbox_talk.source import Event, month_events

MODULE = "m05_toolbox_talk"
# A short talk for the start of a shift: about 1 to 3 minutes read aloud at 90-160 words a minute.
# Decided 2026-12-20 after the first live runs (the model writes 140 to 340 words; a 225-word talk is fine).
MIN_WORDS, MAX_WORDS = 150, 500
TARGET_WORDS = "200-350"  # what the prompt asks for, inside the accepted range
SYSTEM = ("You write short toolbox talks for production workers, for a safety officer. "
          "Use only the incident summaries you are given. Never invent an incident, a figure or a "
          "person. Causes marked as hypotheses are to be checked, not stated as facts.")


class PersonalDataError(ValueError):
    """A name or contact detail appeared in the model's answer, so the talk is refused."""


class TalkPoint(BaseModel):
    key_he: str  # a short key phrase: the renderer makes it bold
    text_he: str


class TalkSection(BaseModel):
    heading_he: str  # one topic: the renderer makes it a heading
    points: list[TalkPoint] = Field(min_length=2, max_length=6)


class ToolboxTalk(BaseModel):
    """The structure comes from the schema and the renderer, never from Markdown in model text."""
    title_he: str
    sections: list[TalkSection] = Field(min_length=2, max_length=5)  # one paragraph per topic
    questions_he: list[str] = Field(min_length=3, max_length=3)

    def talk_strings(self) -> list[str]:
        """Every string of the talk body, in reading order."""
        return [t for sec in self.sections
                for t in (sec.heading_he, *[x for p in sec.points for x in (p.key_he, p.text_he)])]

    def all_strings(self) -> list[str]:
        return [self.title_he, *self.talk_strings(), *self.questions_he]

    @model_validator(mode="after")
    def _is_a_short_talk(self) -> "ToolboxTalk":
        words = sum(len(t.split()) for t in self.talk_strings())
        if not MIN_WORDS <= words <= MAX_WORDS:
            raise ValueError(f"the talk must be short (about 1 to 3 minutes read aloud) "
                             f"({MIN_WORDS}-{MAX_WORDS} words), got {words}")
        return self


@dataclass(frozen=True)
class NoIncidents:
    """No approved incident in the month: nothing is invented, no model is called."""
    month: str
    message: str = "אין אירועים בחודש זה, לכן לא נכתבה שיחה."


def _line(event: Event) -> str:
    what = scrub(event.what)
    if event.source == "finding":
        line = f"- risk: {event.level}; safety-walk photo finding; hazard: {what}"
    else:
        causes = "; ".join(scrub(w) for w in event.causes) or "none stated"
        scale = "severity" if event.source == "accident" else "risk"
        line = (f"- type: {event.source.replace('_', ' ')}; {scale}: {event.level}; "
                f"category: {event.category}; what happened: {what}; causes: {causes}")
    return f"{line}; corrective action: {scrub(event.action)}" if event.action else line


def build_prompt(month: str, events: list[Event]) -> str:
    """Only scrubbed text leaves Python: no id, no reporter, no employee name."""
    return (f"Month: {month}. Events of this month (incidents and safety-walk findings; names and "
            "contact details removed):\n" + "\n".join(_line(e) for e in events)
            + "\n\nWrite a short toolbox talk (about 2 minutes) in Hebrew for production workers: "
              "one main lesson, what happened in general terms, what to do, and why it matters. "
              "Split it into 3 or 4 sections, one per topic (heading_he plus 3 or 4 points). "
              "Each point has a short key phrase (key_he, 2-5 words) and two full sentences "
              "(text_he, about 20 words together): what to do, and why. Use plain text only, no "
              "Markdown or formatting characters. All sections together should be "
              f"{TARGET_WORDS} words; fewer than {MIN_WORDS} words is rejected, so do not shorten. "
              "Then write exactly 3 questions in Hebrew for the group to discuss. "
              "Do not mention any person.")


def make_talk(month: str, settings: Settings | None = None) -> ToolboxTalk | NoIncidents:
    events = month_events(month)
    if not events:
        return NoIncidents(month)
    s = settings or get_settings()
    talk = llm.generate(MODULE, month, ToolboxTalk, build_prompt(month, events),
                        system=SYSTEM, settings=s)
    # raw strings, not the JSON dump: JSON writes a line break as the two characters \n
    if any(has_personal_details(f) for f in talk.all_strings()):
        raise PersonalDataError("The talk contains a name or contact detail and was refused.")
    return talk


def to_markdown(result: ToolboxTalk | NoIncidents, month: str) -> str:
    if isinstance(result, NoIncidents):
        return f"# שיחת בטיחות {month}\n\n{result.message}\n"
    esc = md_escape  # model text is untrusted: bold and headings come from this renderer only
    lines = [f"# שיחת בטיחות {month}", "", f"## {esc(result.title_he)}", ""]
    for sec in result.sections:
        lines += [f"### {esc(sec.heading_he)}", ""]
        lines += [f"- **{esc(p.key_he)}**: {esc(p.text_he)}" for p in sec.points]
        lines.append("")
    lines.append("## שאלות לדיון")
    lines += [f"{n}. {esc(q)}" for n, q in enumerate(result.questions_he, 1)]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> Path:
    parser = argparse.ArgumentParser(description="Write the monthly toolbox talk (demo data).")
    parser.add_argument("--month", required=True, help="YYYY-MM, by event date")
    parser.add_argument("--out", default="reports/m05", help="output folder")
    args = parser.parse_args(argv)
    result = make_talk(args.month)
    path = Path(args.out) / f"talk-{args.month}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(to_markdown(result, args.month), encoding="utf-8")
    return path


if __name__ == "__main__":
    print(main())
