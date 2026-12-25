"""Names and contact details leave the text of a corrective action before the m04 prompt."""
from common import data, llm
from common.config import Settings
from common.data import load_employees
from common.privacy import REDACTED, scrub
from modules.m04_corrective_actions import classify as c
from modules.m04_corrective_actions import eval as ev

LIVE = Settings(mode="live")
NAME = load_employees()[2].name


def test_names_and_contacts_never_reach_the_prompt(monkeypatch):
    a = data.load_corrective_actions()[0]
    dirty = a.model_copy(update={"text": f"לתאם עם {NAME} בטלפון 050-1234567 להחליף את הכבל"})
    prompts = []

    def gen(module, name, schema, prompt, **kw):
        prompts.append(prompt)
        return c.Batch(items=[c.Item(id=a.action_id, control_class="engineering", rationale="r")])
    monkeypatch.setattr(llm, "generate", gen)
    [out] = c.classify([dirty], settings=LIVE)
    assert not any(word in prompts[0] for word in NAME.split()) and "050-1234567" not in prompts[0]
    assert REDACTED in prompts[0] and "להחליף את הכבל" in prompts[0]
    assert out.control_class == "engineering" and out.text == dirty.text  # shown as written


def test_scrub_leaves_the_eval_and_demo_texts_unchanged():
    """So the measured m04 scores still describe the prompt that is sent."""
    texts = [r["text"] for r in ev.load_eval_set()["actions"]]
    texts += [a.text for a in data.load_corrective_actions()]
    assert [t for t in texts if scrub(t) != t] == []
