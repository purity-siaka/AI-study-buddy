import pytest

from app import llm


def test_extract_json_plain():
    assert llm.extract_json('[{"q": "a", "a": "b"}]') == [{"q": "a", "a": "b"}]


def test_extract_json_fenced_and_chatty():
    text = 'Sure! Here you go:\n```json\n[{"q": "a", "a": "b"}]\n```\nHope that helps.'
    assert llm.extract_json(text)[0]["q"] == "a"


def test_extract_json_rejects_prose():
    with pytest.raises(llm.BadModelOutput):
        llm.extract_json("I cannot do that.")


def test_normalize_quiz_drops_invalid_items():
    good = {"question": "Q?", "options": ["a", "b", "c", "d"], "answer": 1, "explanation": "because"}
    bad_count = {"question": "Q?", "options": ["a", "b"], "answer": 0}
    bad_index = {"question": "Q?", "options": ["a", "b", "c", "d"], "answer": 7}
    assert llm.normalize_quiz([good, bad_count, bad_index]) == [good]


def test_normalize_quiz_all_invalid_raises():
    with pytest.raises(llm.BadModelOutput):
        llm.normalize_quiz([{"nope": 1}])


def test_normalize_cards_accepts_wrapped_object():
    data = {"cards": [{"q": " x ", "a": "y"}, {"q": "", "a": "z"}]}
    assert llm.normalize_cards(data) == [{"q": "x", "a": "y"}]
