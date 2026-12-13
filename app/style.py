"""Global look, design "F" (hi-vis, purpose colours on the section boxes). Static CSS only; no user
or model text is ever put into HTML. Colours and font of the theme are in .streamlit/config.toml.

Stable selectors where possible: the st-key-<key> class of st.container(key=...) (section boxes
sec_<kind>_*, status cards card_<kind>_*, the header app_header), the ARIA role tablist/tab and
aria-selected. Streamlit/BaseWeb internals used (they can change between Streamlit versions, a
known limit like the RTL CSS in app/rtl.py):
data-testid: stMainBlockContainer, stHeader, stElementContainer (the wrapper that shrinks a
button), stMarkdownContainer, stCaptionContainer, stAlertContainer, stMetric, stMetricLabel,
stMetricValue, stButton, stDownloadButton, stBaseButton-primary, stBaseButton-secondary,
stHtml, stTab; the class react-aria-SelectionIndicator (tab underline, hidden: pills replace it).
Left alone on purpose: bullet and numbered lists, tables, text inputs, text areas, selectboxes.
Hebrew blocks made by app/rtl.py keep their own right-aligned CSS (it is more specific).
The HTML pieces (section heading, process strip) come from app/ui_kit.py.
"""
from urllib.parse import quote

import streamlit as st

from app.ui_kit import HEADER_SVG

CSS = """<style>
.stApp, .stApp [data-testid="stMarkdownContainer"], .stApp button, .stApp input,
.stApp textarea { font-family: 'Assistant', 'Heebo', sans-serif; }

/* centring of headings, captions, alerts, tabs (as before) */
.stApp :is(h1, h2, h3, h4) { text-align: center; }
[data-testid="stMarkdownContainer"] > p, [data-testid="stCaptionContainer"] { text-align: center; }
[data-testid="stAlertContainer"] { justify-content: center; }
[role="tablist"] { justify-content: center; flex-wrap: wrap; gap: 10px; }
.stApp [data-testid="stElementContainer"]:has(
  > [data-testid="stButton"], > [data-testid="stDownloadButton"]) { width: 100%; }
.stApp [data-testid="stButton"], .stApp [data-testid="stDownloadButton"] {
  display: flex; justify-content: center; width: 100%; }
.stApp [data-testid="stButton"] > button, .stApp [data-testid="stDownloadButton"] > button {
  width: auto; flex: 0 0 auto; }

/* header: black band, yellow title, hazard stripe */
[data-testid="stMainBlockContainer"] { padding: 0 2rem 4rem; }
[data-testid="stHeader"] { background: #1A1A1A; }
.stApp .st-key-app_header { background: #1A1A1A; margin: 0 -2rem 1rem;
  width: calc(100% + 4rem) !important; max-width: none !important;
  box-sizing: border-box; padding: 3.5rem 2rem 1rem;
  border-bottom: 12px solid transparent;
  border-image: repeating-linear-gradient(-45deg, #FFD21F 0 16px, #1A1A1A 16px 32px) 12; }
.stApp .st-key-app_header h1 { color: #FFD21F; font-weight: 800; padding: 0; }
.st-key-app_header [data-testid="stCaptionContainer"],
.st-key-app_header [data-testid="stCaptionContainer"] * { color: #E8E2CF; }

/* page tabs and module tabs: pills */
[role="tablist"] [role="tab"] { background: #FFFFFF; color: #1A1A1A; border: 2px solid #1A1A1A;
  border-radius: 999px; min-height: 44px; padding: 6px 20px; font-weight: 600; }
[role="tablist"] [role="tab"] * { color: inherit; }
[role="tablist"] [role="tab"][aria-selected="true"] { background: #1A1A1A; color: #FFD21F;
  font-weight: 700; }
.react-aria-SelectionIndicator { display: none; }
[role="tablist"] [role="tab"] p { font-size: inherit; font-weight: inherit; }

/* page tabs (employees / managers): the outer tab bar is the one not inside a tab panel.
   Big raised blocks, active = yellow, so they read differently from the module pills. */
[role="tablist"]:not([role="tabpanel"] [role="tablist"]) { gap: 16px; padding: 6px 0 14px; }
[role="tablist"]:not([role="tabpanel"] [role="tablist"]) > [role="tab"] {
  flex: 0 1 340px; justify-content: center; min-height: 64px; padding: 12px 32px;
  font-size: 21px; font-weight: 800; border: 3px solid #1A1A1A; border-radius: 14px;
  background: #FFFFFF; color: #1A1A1A; box-shadow: 0 5px 0 #1A1A1A; }
[role="tablist"]:not([role="tabpanel"] [role="tablist"]) > [role="tab"][aria-selected="true"] {
  background: #FFD21F; color: #1A1A1A; transform: translateY(3px); box-shadow: 0 2px 0 #1A1A1A; }
[role="tablist"]:not([role="tabpanel"] [role="tablist"]) > [role="tab"] :is(p, span, div) {
  font-size: 21px !important; font-weight: 800 !important; }

/* small heading above the module tab buttons */
.ehs-tabs-caption { text-align: center; font-size: 15px; font-weight: 700; color: #3A3A3A;
  margin: 2px 0 -4px; }

.ehs-dot { opacity: 0.7; }

/* section boxes: purpose colour on the top stripe, tinted heading row */
[class*="st-key-sec_"] { background: #FFFFFF; border: 3px solid #1A1A1A; border-top-width: 10px;
  border-radius: 16px; overflow: hidden; padding: 0 1.2rem 1.2rem; }
[class*="st-key-sec_input_"] { border-top-color: #15803D; }
[class*="st-key-sec_result_"] { border-top-color: #1D4ED8; }
[class*="st-key-sec_action_"] { border-top-color: #C2410C; }
.ehs-sec-head { margin: 0 -1.2rem 0.5rem; padding: 12px 22px; border-bottom: 3px solid #1A1A1A;
  font-weight: 800; font-size: 19px; text-align: center; }
/* bilingual headings: English line, Hebrew line under it */
.ehs-stack { display: inline-flex; flex-direction: column; align-items: center; gap: 2px;
  line-height: 1.25; }
.ehs-stack .ehs-he { font-weight: 700; }
.ehs-title { text-align: center; margin: 4px 0 6px; }
/* the module name: Hebrew and English on one line, in a red banner with yellow and white text */
.ehs-name { display: inline-flex; flex-wrap: wrap; justify-content: center; align-items: baseline;
  gap: 6px 16px; background: #B91C1C; border: 3px solid #1A1A1A; border-radius: 14px;
  box-shadow: 0 4px 0 #1A1A1A; padding: 8px 28px; font-weight: 800; }
.ehs-name .ehs-he { font-size: 28px; color: #FFD21F; }
.ehs-name .ehs-en { font-size: 22px; color: #FFFFFF; }
/* the one-line explanation under the module name */
.ehs-lede { margin-top: 6px; font-size: 16px; font-weight: 600; color: #3A3A3A; }
.ehs-lede .ehs-stack { max-width: 90ch; }
.ehs-lede .ehs-he { font-size: 16px; font-weight: 600; }
.ehs-subtitle { text-align: center; font-size: 20px; font-weight: 800; margin: 18px 0 6px;
  padding-top: 14px; border-top: 3px dashed #1A1A1A; }
.ehs-subtitle .ehs-he { font-size: 18px; }
.ehs-sec-head .ehs-he { font-size: 17px; }
.ehs-sec-green { background: #E3F3E1; } .ehs-sec-blue { background: #E2EBFD; }
.ehs-sec-orange { background: #FFE9DA; }

/* process strip: small separate boxes joined by arrows, soft colours (no marked step) */
.ehs-strip { display: flex; align-items: stretch; gap: 0; margin: 4px auto 12px; padding: 0;
  max-width: 920px; }
.ehs-step { flex: 1 1 0; min-width: 0; display: flex; gap: 8px; align-items: center;
  padding: 7px 10px; background: #FFFFFF; border: 2px solid #8FA3C0; border-radius: 12px;
  font-weight: 700; box-shadow: 0 2px 0 #C9D5E6; }
.ehs-step .ehs-stack { align-items: flex-start; font-size: 13px; }
.ehs-step .ehs-he { font-weight: 600; }
.ehs-arrow { flex: none; display: flex; align-items: center; justify-content: center; width: 28px; }
.ehs-arrow::before { content: ""; width: 8px; height: 4px; background: #8FA3C0; }
.ehs-arrow::after { content: ""; border-left: 9px solid #8FA3C0;
  border-top: 7px solid transparent; border-bottom: 7px solid transparent; }
.ehs-num { flex: none; width: 24px; height: 24px; box-sizing: border-box; border-radius: 50%;
  display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 13px;
  background: #DCE6F5; color: #2F4A75; }
@media (max-width: 760px) {
  .ehs-strip { flex-direction: column; }
  .ehs-arrow { width: 28px; height: 22px; align-self: center; transform: rotate(90deg); } }

/* header picture (app/ui_kit.HEADER_SVG): in the colours of the design, above the title */
.ehs-art { height: 96px; margin: 0 auto 4px; width: min(370px, 90%);
  background: url("__HEADER_ART__") center / contain no-repeat; }

/* status cards */
[class*="st-key-card_"] { border: 3px solid #1A1A1A; border-radius: 16px; padding: 10px 16px;
  text-align: center; }
[class*="st-key-card_"] * { color: inherit !important; }
.stApp [class*="st-key-card_"] [data-testid="stMetric"] { text-align: center; align-items: center; }
.stApp [class*="st-key-card_"] [data-testid="stMetricLabel"],
.stApp [class*="st-key-card_"] [data-testid="stMetricValue"] {
  justify-content: center; justify-items: center; width: 100%; font-weight: 800; }
.stApp [class*="st-key-card_"] [data-testid="stMetricLabel"] { grid-template-columns: 1fr; }
.stApp [class*="st-key-card_"] [data-testid="stMetricValue"] { font-size: 2.8rem; line-height: 1.1; }
[class*="st-key-card_over_"] { background: #B91C1C; color: #FFFFFF; }
[class*="st-key-card_soon_"] { background: #FFD21F; color: #1A1A1A; }
[class*="st-key-card_ok_"] { background: #15803D; color: #FFFFFF; }
[class*="st-key-card_exc_"], [class*="st-key-card_found_"] { background: #1D4ED8; color: #FFFFFF; }
.stApp [class*="st-key-card_found_"] [data-testid="stMetricValue"] { font-size: 1.5rem; }
.ehs-card-label { text-align: center; font-weight: 800; line-height: 1.25; }

/* m01 e-mail preview: the e-mail's own # and ## headings at reading size, not page-title size */
.stApp .st-key-m01_mail_preview h1 { font-size: 1.25rem; padding: 0.4rem 0; }
.stApp .st-key-m01_mail_preview h2 { font-size: 1.05rem; padding: 0.6rem 0 0.2rem; }

/* buttons: main action orange, the rest white pills */
.stApp [data-testid="stBaseButton-primary"] { background: #C2410C; color: #FFFFFF;
  border: 3px solid #1A1A1A; border-radius: 999px; min-height: 48px; font-weight: 700;
  padding: 0.4rem 1.6rem; }
.stApp [data-testid="stBaseButton-primary"]:hover { background: #9A3412; color: #FFFFFF; }
.stApp [data-testid="stBaseButton-primary"] * { color: #FFFFFF; }
.stApp [data-testid="stBaseButton-secondary"] { background: #FFFFFF; color: #1A1A1A;
  border: 2px solid #1A1A1A; border-radius: 999px; font-weight: 600; }
</style>"""


CSS = CSS.replace("__HEADER_ART__", "data:image/svg+xml," + quote(HEADER_SVG))


def apply() -> None:
    st.html(CSS)
