"""Right-to-left display for Hebrew text in the Streamlit tabs.

Text from a model or a user is never put into HTML. It stays in st.markdown (HTML off) with Markdown
syntax escaped; only the static CSS below flips the direction of the containers made by block().
"""
import re
from collections.abc import Iterator
from contextlib import contextmanager

import streamlit as st

CSS = """<style>
[class*="st-key-rtl_"] [data-testid="stMarkdownContainer"] { direction: rtl; text-align: right; }
[class*="st-key-rtl_"] [data-testid="stMarkdownContainer"] :is(ol, ul) {
  padding-inline-start: 1.2em; padding-left: 0; margin-left: 0; }
[class*="st-key-rtl_"] [data-testid="stMarkdownContainer"] li, [class*="st-key-rtl_"] li p {
  text-align: right !important; }
[class*="st-key-rtl_"] [data-testid="stMarkdownContainer"] > p { text-align: right; }
</style>"""

_SPECIAL = re.compile(r"([\\`*_{}\[\]()<>#+\-.!|~$&])")


def md_escape(text: str) -> str:
    """Backslash-escape Markdown syntax, so the text cannot add HTML, images or [links]."""
    return _SPECIAL.sub(r"\\\1", text)


@contextmanager
def block(key: str) -> Iterator[None]:
    """Everything written with st.markdown inside this block reads right to left."""
    st.html(CSS)
    with st.container(key=f"rtl_{key}"):
        yield
