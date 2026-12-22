import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from common import llm
from common.config import Settings


class Out(BaseModel):
    label: str
    score: int


def settings(mode="demo", provider="gemini", tmp_path=None):
    return Settings(mode=mode, provider=provider, gemini_model="g-model",
                    claude_model="claude-haiku-test", gemini_key="k", anthropic_key="k",
                    fixtures_dir=tmp_path / "fixtures", log_path=tmp_path / "log.jsonl")


def test_demo_reads_fixture_without_key(tmp_path):
    d = tmp_path / "fixtures" / "m99"
    d.mkdir(parents=True)
    (d / "case1.json").write_text(json.dumps({"label": "a", "score": 1}))
    s = Settings(mode="demo", fixtures_dir=tmp_path / "fixtures", log_path=tmp_path / "l")
    assert llm.generate("m99", "case1", Out, "p", settings=s) == Out(label="a", score=1)
    assert not (tmp_path / "l").exists()  # demo mode costs nothing, logs nothing


def test_demo_missing_fixture_is_clear_error(tmp_path):
    with pytest.raises(llm.LLMError, match="fixture"):
        llm.generate("m99", "nope", Out, "p", settings=settings(tmp_path=tmp_path))


def test_demo_invalid_fixture_raises(tmp_path):
    d = tmp_path / "fixtures" / "m99"
    d.mkdir(parents=True)
    (d / "bad.json").write_text('{"label": "a"}')
    with pytest.raises(llm.LLMError):
        llm.generate("m99", "bad", Out, "p", settings=settings(tmp_path=tmp_path))


class FakeGemini:
    calls = 0
    replies: list = []

    def __init__(self, api_key):
        self.models = self

    def generate_content(self, model, contents, config):
        type(self).calls += 1
        text = type(self).replies.pop(0)
        return SimpleNamespace(text=text, usage_metadata=SimpleNamespace(
            prompt_token_count=7, candidates_token_count=3))


def test_live_gemini_valid_and_logged(tmp_path, monkeypatch):
    FakeGemini.calls, FakeGemini.replies = 0, ['{"label": "x", "score": 2}']
    monkeypatch.setattr(llm.genai, "Client", FakeGemini)
    s = settings("live", "gemini", tmp_path)
    assert llm.generate("m99", "n", Out, "p", settings=s).score == 2
    row = json.loads((tmp_path / "log.jsonl").read_text())
    assert (row["provider"], row["model"], row["input_tokens"], row["output_tokens"]) == \
        ("gemini", "g-model", 7, 3)


def test_live_one_retry_then_success(tmp_path, monkeypatch):
    FakeGemini.calls = 0
    FakeGemini.replies = ["not json", '```json\n{"label":"x","score":1}\n```']
    monkeypatch.setattr(llm.genai, "Client", FakeGemini)
    s = settings("live", tmp_path=tmp_path)
    assert llm.generate("m99", "n", Out, "p", settings=s).score == 1
    assert FakeGemini.calls == 2


def test_live_two_failures_raise_no_silent_default(tmp_path, monkeypatch):
    FakeGemini.calls, FakeGemini.replies = 0, ["bad", '{"label": "x"}']
    monkeypatch.setattr(llm.genai, "Client", FakeGemini)
    with pytest.raises(llm.LLMError):
        llm.generate("m99", "n", Out, "p", settings=settings("live", tmp_path=tmp_path))
    assert FakeGemini.calls == 2



class Long(BaseModel):
    text: str

    @__import__("pydantic").field_validator("text")
    @classmethod
    def _long_enough(cls, v):
        if len(v.split()) < 5:
            raise ValueError(f"the text must be at least 5 words, got {len(v.split())}")
        return v


def test_retry_says_what_was_wrong_but_not_the_answer_itself(tmp_path, monkeypatch):
    """The model can only fix a rule it is told about; its own text is not echoed back."""
    seen = []

    class Recording(FakeGemini):
        def generate_content(self, model, contents, config):
            seen.append(contents if isinstance(contents, str) else str(contents))
            return super().generate_content(model, contents, config)

    Recording.calls, Recording.replies = 0, ['{"text": "SECRETWORD too short"}',
                                             '{"text": "one two three four five six"}']
    monkeypatch.setattr(llm.genai, "Client", Recording)
    assert llm.generate("m99", "n", Long, "p", settings=settings("live", tmp_path=tmp_path))
    retry = seen[1]
    assert "the text must be at least 5 words, got 3" in retry
    assert "SECRETWORD" not in retry


class FakeAnthropic:
    def __init__(self, api_key):
        self.messages = self

    def create(self, model, max_tokens, messages, system=None):
        return SimpleNamespace(content=[SimpleNamespace(text='{"label": "c", "score": 9}')],
                               usage=SimpleNamespace(input_tokens=1_000_000, output_tokens=0))


def test_live_claude_dispatch_and_cost(tmp_path, monkeypatch):
    monkeypatch.setattr(llm.anthropic, "Anthropic", FakeAnthropic)
    s = settings("live", "claude", tmp_path)
    assert llm.generate("m99", "n", Out, "p", image=b"png", settings=s).label == "c"
    row = json.loads((tmp_path / "log.jsonl").read_text())
    assert row["provider"] == "claude" and row["estimated_cost_usd"] == 0.1


def test_live_requires_key_and_real_model(tmp_path):
    s = Settings(mode="live", provider="gemini", gemini_key=None, gemini_model="g",
                 log_path=tmp_path / "l")
    with pytest.raises(llm.LLMError, match="GEMINI_API_KEY"):
        llm.generate("m", "n", Out, "p", settings=s)
    s = Settings(mode="live", provider="gemini", gemini_key="k", log_path=tmp_path / "l")
    with pytest.raises(llm.LLMError, match="EHS_GEMINI_MODEL"):
        llm.generate("m", "n", Out, "p", settings=s)


def test_error_message_never_contains_key(tmp_path, monkeypatch):
    class Boom(FakeGemini):
        def generate_content(self, **kw):
            raise RuntimeError("auth failed for key super-secret")

    monkeypatch.setattr(llm.genai, "Client", Boom)
    s = replace(settings("live", tmp_path=tmp_path), gemini_key="super-secret")
    with pytest.raises(llm.LLMError) as e:
        llm.generate("m", "n", Out, "p", settings=s)
    assert "super-secret" not in str(e.value)


def test_claude_answer_cut_off_at_max_tokens_is_not_retried(tmp_path, monkeypatch):
    calls = []

    class Cut(FakeAnthropic):
        def create(self, model, max_tokens, messages, system=None):
            calls.append(max_tokens)
            return SimpleNamespace(stop_reason="max_tokens",
                                   content=[SimpleNamespace(text='{"label": "c"')],
                                   usage=SimpleNamespace(input_tokens=1, output_tokens=max_tokens))

    monkeypatch.setattr(llm.anthropic, "Anthropic", Cut)
    with pytest.raises(llm.LLMError, match="cut off"):
        llm.generate("m99", "n", Out, "p", settings=settings("live", "claude", tmp_path))
    assert calls == [llm.CLAUDE_MAX_TOKENS]  # one call, no identical retry


def test_claude_cap_fits_the_biggest_answers():
    assert llm.CLAUDE_MAX_TOKENS >= 8192


def test_gemini_answer_cut_off_is_not_retried(tmp_path, monkeypatch):
    class Cut(FakeGemini):
        def generate_content(self, model, contents, config):
            type(self).calls += 1
            stop = SimpleNamespace(finish_reason=SimpleNamespace(name="MAX_TOKENS"))
            return SimpleNamespace(
                text='{"label": ', candidates=[stop],
                usage_metadata=SimpleNamespace(prompt_token_count=1, candidates_token_count=1))

    Cut.calls = 0
    monkeypatch.setattr(llm.genai, "Client", Cut)
    with pytest.raises(llm.LLMError, match="cut off"):
        llm.generate("m99", "n", Out, "p", settings=settings("live", tmp_path=tmp_path))
    assert Cut.calls == 1


def _busy(code):
    class Busy(Exception):
        pass
    e = Busy("secret-detail")
    e.code = code
    return e


@pytest.mark.parametrize("code", [429, 503])
def test_busy_provider_is_waited_out_then_succeeds(tmp_path, monkeypatch, code):
    sleeps = []
    monkeypatch.setattr(llm.time, "sleep", sleeps.append)

    class Flaky(FakeGemini):
        def generate_content(self, model, contents, config):
            type(self).calls += 1
            if type(self).calls < 3:
                raise _busy(code)
            return SimpleNamespace(text='{"label": "x", "score": 1}',
                                   usage_metadata=SimpleNamespace(prompt_token_count=1,
                                                                  candidates_token_count=1))

    Flaky.calls = 0
    monkeypatch.setattr(llm.genai, "Client", Flaky)
    assert llm.generate("m", "n", Out, "p", settings=settings("live", tmp_path=tmp_path)).label == "x"
    assert sleeps == list(llm.BUSY_WAITS_SECONDS[:2])


def test_busy_forever_gives_up_with_code_and_no_detail(tmp_path, monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)

    class Down(FakeGemini):
        def generate_content(self, **kw):
            type(self).calls += 1
            raise _busy(429)

    Down.calls = 0
    monkeypatch.setattr(llm.genai, "Client", Down)
    with pytest.raises(llm.LLMError, match="429") as e:
        llm.generate("m", "n", Out, "p", settings=settings("live", tmp_path=tmp_path))
    assert "secret-detail" not in str(e.value)
    assert Down.calls == len(llm.BUSY_WAITS_SECONDS) + 1


def test_a_plain_client_error_is_not_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda s: pytest.fail("must not wait"))

    class Bad(FakeGemini):
        def generate_content(self, **kw):
            type(self).calls += 1
            raise _busy(404)

    Bad.calls = 0
    monkeypatch.setattr(llm.genai, "Client", Bad)
    with pytest.raises(llm.LLMError, match="404"):
        llm.generate("m", "n", Out, "p", settings=settings("live", tmp_path=tmp_path))
    assert Bad.calls == 1


def test_gemini_gets_the_schema_as_structured_output(tmp_path, monkeypatch):
    seen = {}

    class Spy(FakeGemini):
        def generate_content(self, model, contents, config):
            seen["schema"] = config.response_json_schema
            return SimpleNamespace(text='{"label": "x", "score": 1}',
                                   usage_metadata=SimpleNamespace(prompt_token_count=1,
                                                                  candidates_token_count=1))

    monkeypatch.setattr(llm.genai, "Client", Spy)
    llm.generate("m", "n", Out, "p", settings=settings("live", tmp_path=tmp_path))
    assert seen["schema"] == Out.model_json_schema()


def test_min_call_interval_spaces_the_calls(monkeypatch):
    sleeps, clock = [], [100.0]
    monkeypatch.setenv("EHS_MIN_CALL_INTERVAL", "5")
    monkeypatch.setattr(llm.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(llm.time, "sleep", lambda s: (sleeps.append(s), clock.__setitem__(0, clock[0] + s)))
    monkeypatch.setattr(llm, "_last_call", 0.0)
    llm._throttle()          # first call: no wait
    clock[0] += 2
    llm._throttle()          # 2 s later: waits the remaining 3 s
    assert sleeps == [3.0]


def test_no_interval_means_no_waiting(monkeypatch):
    monkeypatch.delenv("EHS_MIN_CALL_INTERVAL", raising=False)
    monkeypatch.setattr(llm.time, "sleep", lambda s: pytest.fail("must not wait"))
    llm._throttle()
    llm._throttle()
