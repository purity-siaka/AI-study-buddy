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


def test_http_error_messages_are_friendly():
    assert "key was rejected" in str(llm._http_error(401, "{}"))
    limited = llm._http_error(429, '[{"error": {"message": "quota"}}]')
    assert limited.status == 429 and "free usage limit" in str(limited)
    assert "model name" in str(llm._http_error(404, '{"error": {"message": "model not found"}}'))
    assert "having trouble" in str(llm._http_error(503, "oops"))


def test_autodetect_and_placeholder_key(monkeypatch):
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "STUDY_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    assert llm.active_provider() is None
    monkeypatch.setenv("ANTHROPIC_API_KEY", "your-key-here")
    assert llm.active_provider() is None
    monkeypatch.setenv("GROQ_API_KEY", "gsk_realkey_123456")
    assert llm.active_provider() == "groq"


def test_save_settings_writes_env_and_validates(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("OTHER=keep\nGEMINI_API_KEY=old_key_value_1\n")
    monkeypatch.setattr(llm, "ENV_PATH", env)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    llm.save_settings("gemini", "new_key_value_2")
    text = env.read_text()
    assert "OTHER=keep" in text and "GEMINI_API_KEY=new_key_value_2" in text and "old_key" not in text
    assert "STUDY_PROVIDER=gemini" in text
    with pytest.raises(ValueError):
        llm.save_settings("gemini", "bad key with spaces")
    with pytest.raises(ValueError):
        llm.save_settings("nope")
