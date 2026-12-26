"""Reusable pieces of the visual design (section boxes, process strip, status cards, header picture).

The HTML here is built only from constants written in the code (headings, step names, the colour
key). Every argument is still passed through html.escape, so even a wrong call cannot add markup.
User and model text never goes through this file: it stays in st.markdown (escaped) as before.
The CSS that styles these pieces is in app/style.py.
"""
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from html import escape

import streamlit as st

from app.labels import bi
from common import llm

# purpose colour of a section box: what the user gives, what the system found, what the user does
KINDS = {"input": "green", "result": "blue", "action": "orange"}
CARD_KINDS = ("over", "soon", "ok", "exc", "found")

# the steps of every module tab
PHOTO = [("Photo", "תמונה"), ("AI drafts", "AI מנסח"), ("Python checks", "בדיקת Python"),
         ("Manager approves", "אישור המנהל"), ("Officer approves", "אישור הממונה"),
         ("Action queue", "תור פעולות")]
INCIDENT = [("Report", "דיווח"), ("AI drafts", "AI מנסח"), ("Python checks", "בדיקת Python"),
            ("Manager approves", "אישור המנהל"), ("Officer approves", "אישור הממונה")]
COMPLIANCE = [("Data", "נתונים"), ("Python checks", "בדיקת Python"), ("You review", "בדיקה שלך"),
              ("Manager e-mail", "מייל למנהל")]
CORRECTIVE = [("Actions", "פעולות"), ("Overdue check", "בדיקת איחורים"), ("AI classifies", "AI מסווג"),
              ("Officer decides", "הממונה מחליט")]
TOOLBOX = [("Incidents", "אירועים"), ("Names removed", "הסרת שמות"), ("AI writes", "AI כותב"),
           ("Officer reviews", "הממונה בודק")]


def _bi_html(en: str, he: str) -> str:
    return (f'<span>{escape(en)}</span><span class="ehs-dot" aria-hidden="true"> · </span>'
            f'<span dir="rtl" lang="he">{escape(he)}</span>')


def _stack_html(en: str, he: str) -> str:
    """English on the first line, Hebrew on its own line under it."""
    return (f'<span class="ehs-stack"><span class="ehs-en">{escape(en)}</span>'
            f'<span class="ehs-he" dir="rtl" lang="he">{escape(he)}</span></span>')


def title(name: tuple[str, str], line_en: str, line_he: str) -> None:
    """The heading of a module tab: its name as on the tab button, Hebrew and English on ONE line
    (a red banner), then one line that says what the tab does (English, Hebrew under it)."""
    en, he = name
    st.html('<div class="ehs-title"><div class="ehs-name" role="heading" aria-level="2" dir="rtl">'
            f'<span class="ehs-he" lang="he">{escape(he)}</span>'
            f'<span class="ehs-en" dir="ltr">{escape(en)}</span></div>'
            f'<div class="ehs-lede">{_stack_html(line_en, line_he)}</div></div>')


def tabs_caption() -> None:
    """The small heading above the row of module tab buttons."""
    st.html(f'<div class="ehs-tabs-caption">{_bi_html("Modules to choose from", "מודולים לבחירתך")}'
            '</div>')


def subtitle(en: str, he: str) -> None:
    """A smaller heading for a second part inside a tab (English over Hebrew, rule above)."""
    st.html(f'<div class="ehs-subtitle" role="heading" aria-level="3">{_stack_html(en, he)}</div>')


@contextmanager
def section(kind: str, en: str, he: str, key: str) -> Iterator[None]:
    """A box with a coloured top stripe and a tinted bilingual heading. kind: input, result, action."""
    if kind not in KINDS:
        raise ValueError(f"unknown section kind {kind!r}")
    with st.container(border=True, key=f"sec_{kind}_{key}"):
        st.html(f'<div class="ehs-sec-head ehs-sec-{KINDS[kind]}">{_stack_html(en, he)}</div>')
        yield


# drawn by CSS (.ehs-arrow): st.html strips inline SVG
ARROW = '<span class="ehs-arrow" aria-hidden="true"></span>'


def process_strip(steps: Sequence[tuple[str, str]]) -> None:
    """Steps (en, he) in order, as small separate boxes joined by arrows."""
    cells = [f'<div class="ehs-step" role="listitem"><span class="ehs-num">{i + 1}</span>'
             f'<span class="ehs-step-text">{_stack_html(en, he)}</span></div>'
             for i, (en, he) in enumerate(steps)]
    st.html(f'<div class="ehs-strip" role="list" aria-label="Process">{ARROW.join(cells)}</div>')


def status_card(kind: str, en: str, he: str, value: int | str, key: str) -> None:
    """A coloured st.metric in a keyed container (class st-key-card_<kind>_<key>).

    The label is drawn above the number as English, then Hebrew on its own line; the metric keeps
    the "English · עברית" label for screen readers and tests, but hides it on screen.
    """
    if kind not in CARD_KINDS:
        raise ValueError(f"unknown card kind {kind!r}")
    with st.container(key=f"card_{kind}_{key}"):
        st.html(f'<div class="ehs-card-label" aria-hidden="true">{_stack_html(en, he)}</div>')
        st.metric(bi(en, he), value, label_visibility="collapsed")


# Decorative header picture: a hard hat, a traffic cone, a green first-aid sign and a blue
# "ear protection" sign, in the colours of the design. Fixed SVG with no text. st.html strips
# SVG, so app/style.py draws it as the CSS background of an empty, aria-hidden div.
HEADER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 110">'
    '<path d="M28 78 Q28 30 72 26 Q116 30 116 78 Z" fill="#FFD21F"/>'
    '<rect x="62" y="26" width="20" height="52" rx="6" fill="#E5B400"/>'
    '<rect x="16" y="74" width="112" height="13" rx="6.5" fill="#FFD21F"/>'
    '<rect x="16" y="83" width="112" height="4" rx="2" fill="#E5B400"/>'
    '<path d="M188 14 L218 92 L158 92 Z" fill="#EA580C"/>'
    '<path d="M179 38 L197 38 L203 54 L173 54 Z" fill="#FFFFFF"/>'
    '<path d="M168 66 L208 66 L213 79 L163 79 Z" fill="#FFFFFF"/>'
    '<rect x="146" y="90" width="84" height="10" rx="4" fill="#C2410C"/>'
    '<rect x="252" y="24" width="68" height="68" rx="10" fill="#15803D" stroke="#FFFFFF" '
    'stroke-width="3"/>'
    '<path d="M278 38 h16 v14 h14 v16 h-14 v14 h-16 v-14 h-14 v-16 h14 Z" fill="#FFFFFF"/>'
    '<circle cx="372" cy="58" r="36" fill="#1D4ED8" stroke="#FFFFFF" stroke-width="3"/>'
    '<path d="M352 66 V54 a20 20 0 0 1 40 0 V66" fill="none" stroke="#FFFFFF" stroke-width="6" '
    'stroke-linecap="round"/>'
    '<rect x="344" y="58" width="15" height="22" rx="6" fill="#FFFFFF"/>'
    '<rect x="385" y="58" width="15" height="22" rx="6" fill="#FFFFFF"/>'
    '</svg>')


def header_art() -> None:
    """The decorative picture in the black page header (drawn by the .ehs-art CSS)."""
    st.html('<div class="ehs-art" aria-hidden="true"></div>')


# A person is waiting, so half a minute in all; then an error asks them to try again later.
SCREEN_WAITS_SECONDS = (10, 20)


def busy_message(seconds: int) -> str:
    return (f"The model is busy. Trying again in {seconds} seconds. · "
            f"המודל עמוס. ננסה שוב בעוד {seconds} שניות.")


@contextmanager
def model_call() -> Iterator[None]:
    """Around every call to the model: a spinner, and a message while a busy provider is waited out."""
    note = st.empty()
    with (st.spinner("Waiting for the model · ממתינים למודל"),
          llm.busy_waits(SCREEN_WAITS_SECONDS, lambda seconds: note.info(busy_message(seconds)))):
        try:
            yield
        finally:
            note.empty()


def broken_lines_warning(lines: list[str]) -> None:
    """Say what is missing from the page. File names and line numbers only, no content."""
    if lines:
        st.warning(f"Saved lines that cannot be read: {', '.join(lines)}. What they hold is missing here, "
                   "and an item whose decision cannot be read waits for a decision again. · "
                   "יש שורות שמורות שלא ניתן לקרוא. התוכן שלהן חסר כאן, ופריט שההחלטה עליו לא נקראת "
                   "חוזר לאישור.")
