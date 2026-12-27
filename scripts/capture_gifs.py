"""Record one GIF per module tab of the Streamlit app, in demo mode, into docs/gifs/.

Needs the optional extra (`uv sync --extra gif`) and an installed Microsoft Edge, or Chrome with
`--channel chrome`; no browser is downloaded. The app runs from a temporary copy of the repo, so
queue and log files written while clicking through the tabs never reach the working tree.

Usage: python scripts/capture_gifs.py [--only m01 m02 ...] [--channel chrome]
"""
import argparse
import io
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import timedelta
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
os.environ["EHS_MODE"] = "demo"  # the same "today" here as in the app
sys.path.insert(0, str(ROOT))  # the tab names live in app/labels.py (one place)
from app import labels  # noqa: E402
from common import approvals, clock  # noqa: E402
from common.schemas import Finding  # noqa: E402

OUT = ROOT / "docs" / "gifs"
APP_DIRS = [".streamlit", "app", "common", "modules", "data", "fixtures", "docs"]
VIEWPORT = {"width": 1100, "height": 800}
GIF_WIDTH = 900
MAX_BYTES = 3_000_000
OWNER = approvals.person_name("E006")  # who the manager assigns the action to


class Tab:
    """One browser tab on one app tab: actions on the active panel, plus the recorded frames."""

    def __init__(self, page, role: str, title: str):
        self.page = page
        self.frames: list[tuple[bytes, int]] = []
        self.panel = page.locator('[role="tabpanel"]:visible').last  # innermost: the module tab
        self.open(role, title)

    def open(self, role: str, title: str) -> None:
        """Two-level navigation: the page tab (employees or managers), then the module tab."""
        self.page.get_by_role("tab", name=role, exact=True).click()
        self.page.get_by_role("tab", name=title, exact=True).click()
        self.settle()

    def settle(self) -> None:
        time.sleep(0.8)
        self.page.wait_for_function(
            "() => !document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=30_000)
        time.sleep(1.2)

    def wait_for_tables(self) -> None:
        self.panel.locator('[data-testid="stDataFrame"] canvas').first.wait_for(timeout=30_000)
        time.sleep(1.5)

    def shot(self, ms: int = 2200) -> None:
        errors = self.page.locator(
            '[data-testid="stException"], [data-testid="stAlertContentError"]').filter(visible=True)
        if errors.count():
            raise RuntimeError(f"error box on screen: {errors.first.inner_text()}")
        self.page.mouse.move(0, 0)  # no hover toolbar over the content
        time.sleep(0.5)
        self.frames.append((self.page.screenshot(), ms))

    def scroll_to(self, text: str) -> None:
        self.panel.get_by_text(text).first.evaluate("e => e.scrollIntoView({block: 'start'})")
        self.page.mouse.wheel(0, -70)  # keep the line clear of Streamlit's top bar
        time.sleep(0.8)

    def click(self, name: str) -> None:
        self.panel.get_by_role("button", name=name).click()
        self.settle()

    def select(self, label: str, option: str | int) -> None:
        box = self.panel.get_by_test_id("stSelectbox").filter(has_text=label).first.get_by_role("combobox")
        options = self.page.get_by_role("option")
        for _ in range(4):  # the first click can land while the layout still moves and close at once
            box.click()
            try:
                options.first.wait_for(timeout=3_000)
                break
            except Exception:
                continue
        (options.nth(option) if isinstance(option, int) else options.filter(has_text=option)).click()
        self.settle()

    def fill(self, label: str, text: str) -> None:
        box = self.panel.get_by_role("textbox", name=label)
        box.fill(text)
        box.press("Enter")
        self.settle()

    def expect(self, text: str) -> None:
        self.panel.get_by_text(text).first.wait_for(timeout=30_000)


def m01(t: Tab) -> None:
    t.expect("Weekly e-mail")
    t.wait_for_tables()
    t.shot(2500)
    t.scroll_to("Report date")  # the overdue, due soon and exceptions counts
    t.shot(3000)
    t.scroll_to("Late or due soon")
    t.shot(3000)
    t.scroll_to("Records to check")
    t.shot()
    t.scroll_to("Weekly e-mail")
    t.shot()
    t.select("Manager", 1)
    t.scroll_to("Weekly e-mail")
    t.shot(3000)


def approve_first(t: Tab, owner: str | None = None) -> None:
    """Press Approve on the first waiting card. The manager also has to choose an owner."""
    if owner:
        t.select("Owner", owner)
    t.panel.get_by_role("button", name="Approve", exact=True).first.click()
    t.settle()


def officer_turn(t: Tab) -> None:
    """Switch the approver to the safety officer and frame what the manager proposed."""
    t.select("Approver (demo, no login)", "ממונה בטיחות")
    t.expect("Manager proposed")
    t.scroll_to("Approver (demo, no login)")
    t.shot(3000)
    t.scroll_to("Manager proposed")
    t.shot(3000)


def m02(t: Tab) -> None:
    t.expect("Demo mode")
    t.panel.get_by_role("button", name="Analyze photo").wait_for()
    t.shot()
    t.select("pick an eval image", "img05.jpg")
    t.scroll_to("...or pick an eval image")
    t.shot()
    t.click("Analyze photo")
    t.expect("Findings for img05.jpg")
    t.scroll_to("Findings for img05.jpg")
    t.shot(3000)
    t.select("Who is reporting", 2)  # a worker with a direct manager
    t.click("Send for approval")
    t.expect("Sent for approval")
    t.panel.get_by_text("Sent for approval").scroll_into_view_if_needed()
    t.shot(2500)
    t.open(MANAGERS, labels.CORRECTIVE)  # the direct manager approves in this tab
    t.expect("Waiting for approval")
    # img05 has a critical finding, so the officer is listed first; show the manager's step
    t.select("Approver (demo, no login)", approvals.person_name("E001"))
    t.scroll_to("Approver (demo, no login)")
    t.shot(3000)
    approve_first(t, OWNER)
    officer_turn(t)
    approve_first(t)
    t.expect("Approved: the corrective action was added")
    t.scroll_to("Approved: the corrective action was added")
    t.shot(3000)


def m03(t: Tab) -> None:
    t.select("Sample report", "ru_02")
    t.shot()
    t.click("Analyze report")
    t.expect("Missing in the report")
    t.scroll_to("Missing in the report")
    t.shot(3500)
    t.scroll_to("5 Why (draft")
    t.shot(3000)
    t.select("Who is reporting", 2)  # a worker with a direct manager
    t.click("Submit incident")
    t.expect("Sent for approval")
    t.panel.get_by_text("Sent for approval").scroll_into_view_if_needed()
    t.shot(2500)
    t.open(MANAGERS, labels.CORRECTIVE)  # the direct manager approves in this tab
    t.expect("Waiting for approval")
    t.scroll_to("Approver (demo, no login)")
    t.shot(3000)
    action = t.panel.get_by_role("textbox", name="Corrective action")
    action.fill("להחליף את הכבל הפגום ולהתקין תעלת מגן")
    action.press("Enter")
    t.settle()
    due = t.panel.get_by_test_id("stDateInput").filter(has_text="Due date")
    due.get_by_role("spinbutton").first.click()  # year, month and day are separate segments
    t.page.keyboard.type(f"{clock.today() + timedelta(days=7):%Y%m%d}")
    t.page.keyboard.press("Escape")  # close the calendar
    t.settle()
    t.scroll_to("Reported by")  # the original report, above the form
    t.shot(3000)
    approve_first(t, OWNER)
    t.expect("Manager proposed")  # only the officer's card is left, so the selector moved there
    t.scroll_to("Manager proposed")
    t.shot(3000)
    approve_first(t)
    t.expect("Approved incidents")
    t.scroll_to("Approved incidents")
    t.shot(3000)


def seed_m04(workdir: Path) -> None:
    """One officer-approved photo finding in the temporary queue, so the tab has a message to show."""
    approvals.queue_dir = lambda: workdir / "data" / "queue"
    approvals.submit_finding(Finding(
        finding_id="img03-01", image_ref="img03.jpg", hazard="מטף חסום על ידי משטחים",
        risk_level="high", suggested_action="לפנות את המשטחים"), None)
    approvals.approve("F-img03-01", "officer", "לפנות את המשטחים ולסמן אזור אסור לאחסון סביב המטף",
                      OWNER, clock.today() + timedelta(days=7))


def m04(t: Tab) -> None:
    t.expect("Overdue actions")
    t.wait_for_tables()
    t.shot(2500)
    t.scroll_to("Message to the person assigned")
    t.shot(3500)
    t.scroll_to("Plain Python, no AI.")
    t.shot(3000)
    t.select("Acting as (demo, no login)", approvals.person_name("E001"))  # an action owner
    t.fill("What was done", "המגן האקוסטי הוחזר, ונוספה בדיקה לאחר תחזוקה")
    t.scroll_to("The owner reports it done.")
    t.shot(3000)
    t.click("Report done")
    t.select("Acting as (demo, no login)", approvals.OFFICER)
    t.fill("How it was verified", "נבדק בשטח: המגן במקום והבדיקה ברשימה")
    t.scroll_to("The owner reports it done.")
    t.shot(3500)
    t.click("Verify and close")
    t.scroll_to("Closed · נסגרה")
    t.shot(2500)
    t.panel.get_by_role("button", name="Check").click()
    t.settle()
    t.scroll_to("What the AI found")
    t.shot(3500)


def m05(t: Tab) -> None:
    t.expect("Demo mode")
    t.panel.get_by_role("button", name="Write talk").wait_for()
    t.shot()
    t.scroll_to("Events in this talk")
    t.wait_for_tables()
    t.shot(3000)
    t.click("Write talk")
    t.expect("שאלות לדיון")
    t.scroll_to("The talk and 3 questions")
    t.shot(3500)
    t.scroll_to("שאלות לדיון")
    t.shot(3500)


EMPLOYEES, MANAGERS = labels.EMPLOYEES, labels.MANAGERS
SCENARIOS = {
    "m01": (MANAGERS, labels.COMPLIANCE, m01),
    "m02": (EMPLOYEES, labels.PHOTO_HAZARDS, m02),
    "m03": (EMPLOYEES, labels.INCIDENT_INTAKE, m03),
    "m04": (MANAGERS, labels.CORRECTIVE, m04),
    "m05": (MANAGERS, labels.TOOLBOX, m05),
}


def save_gif(frames: list[tuple[bytes, int]], path: Path) -> None:
    images = []
    for png, _ in frames:
        img = Image.open(io.BytesIO(png)).convert("RGB")
        img = img.resize((GIF_WIDTH, round(img.height * GIF_WIDTH / img.width)), Image.LANCZOS)
        images.append(img.quantize(colors=256, method=Image.Quantize.MEDIANCUT,
                                   dither=Image.Dither.NONE))
    images[0].save(path, save_all=True, append_images=images[1:], loop=0, optimize=True,
                   duration=[ms for _, ms in frames])


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_app(workdir: Path, port: int) -> subprocess.Popen:
    for name in APP_DIRS:
        shutil.copytree(ROOT / name, workdir / name,
                        ignore=shutil.ignore_patterns("__pycache__", "queue", "gifs"))
    # no keys and no .env reach the app: demo mode only
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("EHS_") and not k.endswith("_API_KEY")}
    env |= {"EHS_MODE": "demo", "PYTHONPATH": str(workdir)}
    return subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app/streamlit_app.py",
         "--server.headless=true", "--server.address=127.0.0.1", f"--server.port={port}",
         "--browser.gatherUsageStats=false", "--client.toolbarMode=minimal",
         "--theme.base=light"],
        cwd=workdir, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_for(url: str, proc: subprocess.Popen) -> None:
    for _ in range(120):
        if proc.poll() is not None:
            raise RuntimeError("streamlit exited before it was ready")
        try:
            urllib.request.urlopen(f"{url}/_stcore/health", timeout=1).close()
            return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("streamlit did not start")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", nargs="+", choices=list(SCENARIOS), default=list(SCENARIOS))
    ap.add_argument("--channel", default="msedge", help="installed browser: msedge or chrome")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    too_big = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for key in args.only:
            role, title, scenario = SCENARIOS[key]
            workdir = Path(tmp) / key  # a fresh copy per GIF: no queue left over from another tab
            port = free_port()
            url = f"http://127.0.0.1:{port}"
            app = start_app(workdir, port)
            if key == "m04":
                seed_m04(workdir)
            try:
                wait_for(url, app)
                with sync_playwright() as p:
                    browser = p.chromium.launch(channel=args.channel)
                    page = browser.new_page(viewport=VIEWPORT)
                    page.goto(url)
                    tab = Tab(page, role, title)
                    scenario(tab)
                    browser.close()
            finally:
                app.terminate()
                app.wait(timeout=30)
            path = OUT / f"{key}.gif"
            save_gif(tab.frames, path)
            size = path.stat().st_size
            print(f"{path.relative_to(ROOT).as_posix()}: {len(tab.frames)} frames, {size / 1e6:.2f} MB")
            if size > MAX_BYTES:
                too_big.append(path.name)
    if too_big:
        sys.exit(f"over {MAX_BYTES / 1e6:.0f} MB: {', '.join(too_big)}")


if __name__ == "__main__":
    main()
