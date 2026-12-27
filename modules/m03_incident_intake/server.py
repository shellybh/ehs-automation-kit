"""Small local HTTP endpoint for n8n: POST /incident {"text": ..., "employee_id": ...} -> queued for
approval (status, incident_id and a message only), or status "incomplete" when the event date is missing.

Binds to 127.0.0.1 only, no auth, demo data only. Run: python -m modules.m03_incident_intake.server
"""
import json
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common import approvals, llm
from common.config import Settings, get_settings
from modules.m03_incident_intake.extract import (
    IncompleteReport,
    NameInOutputError,
    extract_incident,
)

DEFAULT_PORT = 8765
MAX_BODY = 64_000
MESSAGES = {"pending_approval": "Report received. It awaits the approval of the reporter's manager "
                                "and of the safety officer.",
            "already_approved": "Report received earlier. It was approved.",
            "already_rejected": "Report received earlier. It was rejected."}


def handle_request(payload: dict, settings: Settings | None = None) -> tuple[int, dict]:
    text = payload.get("text") if isinstance(payload, dict) else None
    if not isinstance(text, str) or not text.strip():
        return 400, {"error": "field 'text' (non-empty string) is required"}
    reporter = payload.get("employee_id") or None  # optional: without it the officer approves
    if reporter is not None and str(reporter) not in approvals.employees():
        return 400, {"error": "unknown employee_id"}
    try:
        dates = {k: date.fromisoformat(payload[k]) if payload.get(k) else None
                 for k in ("reported_on", "occurred_on")}
        result = extract_incident(text, settings=settings, **dates)
    except NameInOutputError as e:
        return 422, {"error": str(e)}
    except (ValueError, TypeError) as e:  # bad date or undetectable language
        return 400, {"error": str(e)}
    except llm.LLMError:  # the message can quote model output, i.e. report content
        return 502, {"error": "extraction failed"}
    if isinstance(result, IncompleteReport):  # 200 so n8n passes the question back to the caller
        return 200, {"status": "incomplete", "reason": result.reason,
                     "message": result.message + " Resend with 'occurred_on' (YYYY-MM-DD)."}
    # approved in the app before m05 sees it
    try:
        outcome = approvals.submit_incident(result, reporter_id=reporter, source_text=text.strip())
        incident_id = approvals.incident_id_for(result, reporter)
    except ValueError:  # another process held the queue for too long; nothing was saved
        return 503, {"error": "the approval queue is busy, send again"}
    status = "pending_approval" if outcome in ("queued", "already_pending") else outcome
    # no report content leaves the endpoint: the SIF record is downloaded in the app after approval
    return 200, {"status": status, "incident_id": incident_id, "message": MESSAGES[status]}


def make_server(port: int = DEFAULT_PORT, settings: Settings | None = None) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: dict) -> None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/health":
                self._send(200, {"status": "ok"})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/incident":
                return self._send(404, {"error": "not found"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if n < 0:
                return self._send(400, {"error": "invalid Content-Length"})
            if n > MAX_BODY:
                return self._send(413, {"error": "body too large"})
            try:
                payload = json.loads((self.rfile.read(n) or b"{}").decode("utf-8"))
            except ValueError:  # bad UTF-8 or bad JSON
                return self._send(400, {"error": "body is not valid UTF-8 JSON"})
            self._send(*handle_request(payload, settings))

        def log_message(self, *args):  # keep report text out of the console
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    s = get_settings()
    print(f"m03 endpoint on http://127.0.0.1:{DEFAULT_PORT}/incident (mode: {s.mode})")
    make_server(DEFAULT_PORT, s).serve_forever()
