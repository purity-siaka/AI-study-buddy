"""Thin wrapper around the Anthropic SDK plus output validation helpers."""
from __future__ import annotations

import json
import os
import re
from collections.abc import AsyncIterator
from typing import Any

DEFAULT_MODEL = "claude-sonnet-5-5"


class MissingKeyError(RuntimeError):
    pass


class BadModelOutput(ValueError):
    pass


def model_name() -> str:
    return os.getenv("ANTHROPIC_MODEL", DEFAULT_MODEL)


_client: Any = None


def get_client() -> Any:
    """Create the client lazily so the app can start (and show a helpful error) without a key."""
    global _client
    if _client is None:
        key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        if not key or key == "your-key-here":
            raise MissingKeyError(
                "No API key found. Add ANTHROPIC_API_KEY to the .env file, then restart the server."
            )
        from anthropic import AsyncAnthropic

        _client = AsyncAnthropic(api_key=key, max_retries=3, timeout=90.0)
    return _client


async def stream_text(system: str, messages: list[dict], max_tokens: int = 1600) -> AsyncIterator[str]:
    client = get_client()
    async with client.messages.stream(
        model=model_name(), max_tokens=max_tokens, system=system, messages=messages
    ) as stream:
        async for chunk in stream.text_stream:
            yield chunk


async def complete_text(system: str, prompt: str, max_tokens: int = 4000) -> str:
    client = get_client()
    resp = await client.messages.create(
        model=model_name(),
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


_FENCE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$", re.MULTILINE)


def extract_json(text: str) -> Any:
    """Parse JSON from a model reply, tolerating code fences and stray prose."""
    cleaned = _FENCE.sub("", text.strip()).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start = min((i for i in (cleaned.find("["), cleaned.find("{")) if i != -1), default=-1)
    if start == -1:
        raise BadModelOutput("The model did not return JSON.")
    closer = "]" if cleaned[start] == "[" else "}"
    end = cleaned.rfind(closer)
    if end <= start:
        raise BadModelOutput("The model returned incomplete JSON.")
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise BadModelOutput("The model returned malformed JSON.") from exc


def normalize_quiz(data: Any) -> list[dict]:
    if isinstance(data, dict):
        data = data.get("questions", data.get("quiz", []))
    items = []
    for raw in data if isinstance(data, list) else []:
        try:
            options = [str(o).strip() for o in raw["options"]]
            answer = int(raw["answer"])
            question = str(raw["question"]).strip()
        except (KeyError, TypeError, ValueError):
            continue
        if len(options) != 4 or not 0 <= answer <= 3 or not question or not all(options):
            continue
        items.append(
            {
                "question": question,
                "options": options,
                "answer": answer,
                "explanation": str(raw.get("explanation", "")).strip(),
            }
        )
    if not items:
        raise BadModelOutput("Could not build a quiz from that. Try adding more detail.")
    return items


def normalize_cards(data: Any) -> list[dict]:
    if isinstance(data, dict):
        data = data.get("cards", data.get("flashcards", []))
    cards = []
    for raw in data if isinstance(data, list) else []:
        try:
            q, a = str(raw["q"]).strip(), str(raw["a"]).strip()
        except (KeyError, TypeError):
            continue
        if q and a:
            cards.append({"q": q, "a": a})
    if not cards:
        raise BadModelOutput("Could not build flashcards from that. Try adding more detail.")
    return cards
