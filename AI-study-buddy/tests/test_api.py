import json

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _configured(monkeypatch, tmp_path):
    """Pretend a free provider is connected and never touch the network or the real .env."""
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "STUDY_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key_12345")
    monkeypatch.setenv("STUDY_PROVIDER", "groq")
    monkeypatch.setattr(llm, "ENV_PATH", tmp_path / ".env")

    async def fake_stream(system, messages, max_tokens=1600):
        for piece in ("Hello", " world"):
            yield piece

    async def fake_complete(system, prompt, max_tokens=6000):
        if "flashcards" in prompt:
            return '[{"q": "2+2?", "a": "4"}]'
        if "multiple-choice" in prompt:
            return json.dumps(
                [{"question": "Q?", "options": ["a", "b", "c", "d"], "answer": 0, "explanation": "e"}]
            )
        return "ready"

    monkeypatch.setattr(llm, "stream_text", fake_stream)
    monkeypatch.setattr(llm, "complete_text", fake_complete)


def test_health_and_index():
    assert client.get("/api/health").json()["configured"] is True
    r = client.get("/")
    assert r.status_code == 200 and "Study Buddy" in r.text


def test_chat_streams_sse():
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    events = [json.loads(line[5:]) for line in r.text.split("\n\n") if line.startswith("data:")]
    assert "".join(e.get("t", "") for e in events) == "Hello world"
    assert events[-1] == {"done": True}


def test_chat_rejects_empty_messages():
    assert client.post("/api/chat", json={"messages": []}).status_code == 422


def test_quiz_and_cards_ok():
    q = client.post("/api/quiz", json={"source": "photosynthesis", "count": 1})
    assert q.status_code == 200 and q.json()["questions"][0]["answer"] == 0
    c = client.post("/api/flashcards", json={"source": "arithmetic", "count": 1})
    assert c.json()["cards"] == [{"q": "2+2?", "a": "4"}]
    assert client.post("/api/quiz", json={"source": "x", "count": 99}).status_code == 422


def test_quiz_retries_once_on_bad_output(monkeypatch):
    replies = iter(["not json at all", '[{"question":"Q","options":["a","b","c","d"],"answer":2}]'])

    async def flaky(system, prompt, max_tokens=6000):
        return next(replies)

    monkeypatch.setattr(llm, "complete_text", flaky)
    r = client.post("/api/quiz", json={"source": "anything", "count": 1})
    assert r.status_code == 200 and r.json()["questions"][0]["answer"] == 2


def test_not_configured_gives_503(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    monkeypatch.delenv("STUDY_PROVIDER")
    chat = client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert chat.status_code == 503 and "Setup" in chat.json()["detail"]

    async def boom(*a, **k):
        raise llm.MissingKeyError()

    monkeypatch.setattr(llm, "complete_text", boom)
    assert client.post("/api/flashcards", json={"source": "anything", "count": 1}).status_code == 503


def test_rate_limit_maps_to_429(monkeypatch):
    async def limited(*a, **k):
        raise llm.ProviderError("slow down", 429)

    monkeypatch.setattr(llm, "complete_text", limited)
    assert client.post("/api/flashcards", json={"source": "anything", "count": 1}).status_code == 429


def test_settings_roundtrip_hides_key(tmp_path):
    r = client.post("/api/settings", json={"provider": "gemini", "api_key": "AIzaSyTestKey_1234567890"})
    assert r.status_code == 200 and r.json()["provider"] == "gemini"
    assert "AIzaSyTestKey" not in json.dumps(client.get("/api/settings").json())
    assert "GEMINI_API_KEY=AIzaSyTestKey_1234567890" in (tmp_path / ".env").read_text()


def test_settings_reject_bad_input():
    assert client.post("/api/settings", json={"provider": "nope"}).status_code == 422
    bad = client.post("/api/settings", json={"provider": "gemini", "api_key": "abc\nEVIL=1 12345678"})
    assert bad.status_code == 422


def test_settings_blocks_foreign_origin():
    r = client.post(
        "/api/settings",
        json={"provider": "ollama"},
        headers={"Origin": "https://evil.example", "Host": "127.0.0.1:8000"},
    )
    assert r.status_code == 403


def test_settings_test_endpoint():
    assert client.post("/api/settings/test").json()["ok"] is True
