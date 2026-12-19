import pytest
from pydantic import ValidationError

from common import data, llm
from common.config import Settings
from modules.m04_corrective_actions import classify as c

DEMO = Settings(mode="demo")
LIVE = Settings(mode="live")


def _item(i="A001", cls="ppe", sc=None, s=None, missing=None):
    return c.Item(id=i, control_class=cls, rationale="r", suggested_class=sc,
                  stronger_suggestion=s, missing_info=missing)


def _actions(n=2):
    return data.load_corrective_actions()[:n]


def _fake(monkeypatch, items):
    calls = []

    def gen(module, name, schema, prompt, **kw):
        calls.append(prompt)
        return c.Batch(items=items)
    monkeypatch.setattr(llm, "generate", gen)
    return calls


def test_one_call_for_all_actions_and_no_owner_names_sent(monkeypatch):
    actions = data.load_corrective_actions()
    calls = _fake(monkeypatch, [_item(i) for i in c.unique_by_text(actions)])
    out = c.classify(actions, settings=LIVE)
    assert len(calls) == 1 and len(out) == len(actions)
    assert all(a.control_class == "ppe" for a in out)  # duplicates share the result
    assert not any(a.owner in calls[0] for a in actions)
    assert all(a.control_class is None for a in actions)  # input not mutated


def test_suggestion_is_stored_with_its_level(monkeypatch):
    _fake(monkeypatch, [_item("A001", "ppe", "engineering", "guard"), _item("A002", "elimination")])
    a, b = c.classify(_actions(), settings=LIVE)
    assert a.stronger_suggestion == "engineering: guard" and b.stronger_suggestion is None


def test_missing_information_is_flagged_not_guessed(monkeypatch):
    _fake(monkeypatch, [_item("A001", None, missing="which hazard?"), _item("A002")])
    a, _ = c.classify(_actions(), settings=LIVE)
    assert a.control_class is None and "which hazard?" in a.classification_rationale


@pytest.mark.parametrize("kwargs", [
    {"cls": None},  # no class and no explanation
    {"cls": "engineering", "sc": "ppe", "s": "x"},  # weaker
    {"cls": "engineering", "sc": "engineering", "s": "x"},  # same level
    {"cls": "ppe", "s": "x"},  # suggestion without a level
    {"cls": None, "missing": "m", "sc": "engineering", "s": "x"},
])
def test_inconsistent_items_are_rejected(kwargs):
    with pytest.raises(ValidationError):
        _item(**kwargs)


@pytest.mark.parametrize("ids", [["A001"], ["A001", "A002", "ZZZ"], ["A001", "A001", "A002"]])
def test_live_wrong_ids_raise(monkeypatch, ids):
    _fake(monkeypatch, [_item(i) for i in ids])
    with pytest.raises(llm.LLMError):
        c.classify(_actions(), settings=LIVE)


def test_demo_fixture_covers_all_seeded_actions():
    out = c.classify(data.load_corrective_actions(), settings=DEMO)
    assert all(a.control_class and a.classification_rationale for a in out)


def test_demo_leaves_unknown_actions_unclassified():
    new = _actions(1)[0].model_copy(update={"action_id": "F-new", "text": "brand new"})
    [out] = c.classify([new], settings=DEMO)
    assert out.control_class is None and "demo" in out.classification_rationale.lower()


def test_empty_list_makes_no_call(monkeypatch):
    calls = _fake(monkeypatch, [])
    assert c.classify([], settings=LIVE) == [] and not calls


def test_unclassifiable_item_may_omit_the_rationale():
    """Found in the first live run: the prompt says to null control_class and explain in
    missing_info, and a model then returns rationale null."""
    from modules.m04_corrective_actions.classify import Item
    item = Item(id="a", control_class=None, rationale=None, missing_info="no hazard named")
    assert item.rationale is None
    with pytest.raises(ValueError, match="missing_info"):
        Item(id="b", control_class=None, rationale=None)
