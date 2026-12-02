import json

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _no_real_calls(monkeypatch):
    async def fake_stream(system, messages, max_tokens=1600):
        for piece in ("Hello", " world"):
            yield piece

    async def fake_complete(system, prompt, max_tokens=4000):
        if "flashcards" in prompt:
            return '[{"q": "2+2?", "a": "4"}]'
        return json.dumps(
            [{"question": "Q?", "options": ["a", "b", "c", "d"], "answer": 0, "explanation": "e"}]
        )

    monkeypatch.setattr(llm, "stream_text", fake_stream)
    monkeypatch.setattr(llm, "complete_text", fake_complete)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200 and "Study Buddy" in r.text


def test_chat_streams_sse():
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 200
    events = [json.loads(line[5:]) for line in r.text.split("\n\n") if line.startswith("data:")]
    assert "".join(e.get("t", "") for e in events) == "Hello world"
    assert events[-1] == {"done": True}


def test_chat_rejects_empty_messages():
    assert client.post("/api/chat", json={"messages": []}).status_code == 422


def test_quiz_ok_and_validation():
    ok = client.post("/api/quiz", json={"source": "photosynthesis", "count": 1})
    assert ok.status_code == 200 and ok.json()["questions"][0]["answer"] == 0
    assert client.post("/api/quiz", json={"source": "x", "count": 99}).status_code == 422


def test_flashcards_ok():
    r = client.post("/api/flashcards", json={"source": "arithmetic", "count": 1})
    assert r.status_code == 200 and r.json()["cards"] == [{"q": "2+2?", "a": "4"}]


def test_missing_key_gives_503(monkeypatch):
    async def boom(*a, **k):
        raise llm.MissingKeyError("No API key found.")

    monkeypatch.setattr(llm, "complete_text", boom)
    r = client.post("/api/flashcards", json={"source": "anything", "count": 1})
    assert r.status_code == 503 and "API key" in r.json()["detail"]
