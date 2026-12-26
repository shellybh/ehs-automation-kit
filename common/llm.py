"""Thin LLM layer. Demo mode: saved fixture. Live mode: gemini or claude adapter.

generate() always returns a validated Pydantic object or raises LLMError.
"""
import base64
import json
import os
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TypeVar

import anthropic
from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from common.config import PLACEHOLDER_CLAUDE, PLACEHOLDER_GEMINI, Settings, get_settings
from common.cost_log import log_call

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


# Output cap for the Claude path. A cut-off answer is never retried (the retry would be cut at the
# same place): it raises LLMError("... cut off ...") so the caller sees the real cause.
CLAUDE_MAX_TOKENS = 8192
# Provider overload (HTTP 429 / 5xx): wait and try again, up to len(...) more times. These waits
# are separate from the one retry for an invalid answer. Free tiers allow only ~15 calls a minute.
BUSY_WAITS_SECONDS = (20, 45, 90)
_busy: ContextVar[tuple] = ContextVar("busy", default=None)


@contextmanager
def busy_waits(seconds: tuple[int, ...], on_wait: Callable[[int], object]) -> Iterator[None]:
    """Inside the block a busy provider is waited out for `seconds` instead, and on_wait(seconds) is
    called before each wait. For a person at a screen; evals, scheduled runs and the m03
    endpoint keep the long waits."""
    token = _busy.set((seconds, on_wait))
    try:
        yield
    finally:
        _busy.reset(token)


def _is_busy(e: Exception) -> bool:
    code = getattr(e, "code", None) or getattr(e, "status_code", None)
    return isinstance(code, int) and (code == 429 or code >= 500)


def _mime(image: bytes) -> str:
    """Sniff the image type so JPEG (m02 downscale output) and PNG both work."""
    return "image/jpeg" if image[:3] == bytes([0xFF, 0xD8, 0xFF]) else "image/png"


_last_call = 0.0


def _throttle() -> None:
    """EHS_MIN_CALL_INTERVAL (seconds, default 0): keep a long eval under a free tier's calls per minute."""
    global _last_call
    gap = float(os.environ.get("EHS_MIN_CALL_INTERVAL") or 0)
    wait = _last_call + gap - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_call = time.monotonic()


def _call_gemini(s: Settings, prompt: str, system: str | None, image: bytes | None,
                 schema: type[BaseModel] | None = None):
    parts = [prompt]
    if image:
        parts.append(types.Part.from_bytes(data=image, mime_type=_mime(image)))
    client = genai.Client(api_key=s.gemini_key)
    resp = client.models.generate_content(
        model=s.gemini_model, contents=parts,
        # with a schema Gemini enforces the keys and types itself (no wrong or missing field names)
        config=types.GenerateContentConfig(
            system_instruction=system, response_mime_type="application/json",
            response_json_schema=schema.model_json_schema() if schema else None))
    u = resp.usage_metadata
    cands = getattr(resp, "candidates", None) or []
    if cands and getattr(getattr(cands[0], "finish_reason", None), "name", "") == "MAX_TOKENS":
        raise LLMError("gemini answer was cut off at the output limit (MAX_TOKENS)")
    return resp.text or "", u.prompt_token_count or 0, u.candidates_token_count or 0


def _call_claude(s: Settings, prompt: str, system: str | None, image: bytes | None,
                 schema: type[BaseModel] | None = None):  # schema is in the prompt text only
    content: list = [{"type": "text", "text": prompt}]
    if image:
        content.insert(0, {"type": "image", "source": {
            "type": "base64", "media_type": _mime(image),
            "data": base64.b64encode(image).decode()}})
    client = anthropic.Anthropic(api_key=s.anthropic_key)
    kwargs = {"system": system} if system else {}
    resp = client.messages.create(model=s.claude_model, max_tokens=CLAUDE_MAX_TOKENS,
                                  messages=[{"role": "user", "content": content}], **kwargs)
    if getattr(resp, "stop_reason", None) == "max_tokens":
        raise LLMError(f"claude answer was cut off at max_tokens={CLAUDE_MAX_TOKENS}")
    return resp.content[0].text, resp.usage.input_tokens, resp.usage.output_tokens


def _parse(text: str, schema: type[T]) -> T:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())  # models like to add fences
    return schema.model_validate_json(text)


def _demo(module: str, name: str, schema: type[T], s: Settings) -> T:
    path = s.fixtures_dir / module / f"{name}.json"
    if not path.exists():
        raise LLMError(f"Demo mode: fixture not found: {path}")
    try:
        return _parse(path.read_text(encoding="utf-8"), schema)
    except ValidationError as e:
        raise LLMError(f"Fixture {path} does not match {schema.__name__}: {e}") from e


def generate(module: str, name: str, schema: type[T], prompt: str, *,
             system: str | None = None, image: bytes | None = None,
             settings: Settings | None = None) -> T:
    s = settings or get_settings()
    if s.mode == "demo":
        return _demo(module, name, schema, s)
    if s.mode != "live":
        raise LLMError(f"EHS_MODE must be demo or live, got {s.mode!r}")

    if s.provider == "gemini":
        key, model, env_key, env_model, placeholder, call = (
            s.gemini_key, s.gemini_model, "GEMINI_API_KEY", "EHS_GEMINI_MODEL",
            PLACEHOLDER_GEMINI, _call_gemini)
    elif s.provider == "claude":
        key, model, env_key, env_model, placeholder, call = (
            s.anthropic_key, s.claude_model, "ANTHROPIC_API_KEY", "EHS_CLAUDE_MODEL",
            PLACEHOLDER_CLAUDE, _call_claude)
    else:
        raise LLMError(f"EHS_LLM_PROVIDER must be gemini or claude, got {s.provider!r}")
    if not key:
        raise LLMError(f"Live mode needs {env_key} in .env")
    if model == placeholder:
        raise LLMError(f"Live mode needs {env_model} set to a real model name")

    full = (f"{prompt}\n\nAnswer with JSON only, matching this schema:\n"
            f"{json.dumps(schema.model_json_schema())}")
    last_error = ""
    waits, on_wait = _busy.get() or (BUSY_WAITS_SECONDS, None)
    for _attempt in (1, 2):  # one retry on a broken response
        for wait in (*waits, None):
            try:
                _throttle()
                text, t_in, t_out = call(s, full, system, image, schema)
                break
            except LLMError:
                raise  # truncation: a retry would be cut off at the same place
            except Exception as e:  # SDK errors may echo request details: never pass them on raw
                if wait is not None and _is_busy(e):
                    if on_wait:
                        on_wait(wait)
                    time.sleep(wait)
                    continue
                code = getattr(e, "code", None) or getattr(e, "status_code", None)
                if _is_busy(e):
                    raise LLMError(f"{s.provider} is busy ({type(e).__name__} {code}): try again in a "
                                   "few minutes") from None
                raise LLMError(f"{s.provider} call failed ({type(e).__name__}"
                               f"{f' {code}' if isinstance(code, int) else ''})") from None
        log_call(s.provider, model, t_in, t_out, path=s.log_path)
        try:
            return _parse(text, schema)
        except ValidationError as e:
            last_error = str(e)
            # the rule that failed, so the model can fix it; never the answer itself (input values)
            reasons = "; ".join(f"{'.'.join(map(str, err['loc'])) or 'answer'}: {err['msg']}"
                                for err in e.errors())[:600]
            full += (f"\n\nYour previous answer was invalid ({e.error_count()} errors): {reasons}. "
                     "Write a new answer that fixes this.")
    raise LLMError(f"{module}/{name}: no valid {schema.__name__} after 2 attempts: {last_error}")
