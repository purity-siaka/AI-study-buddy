"""AI provider layer.

Free options (Gemini, Groq, OpenRouter, Ollama) all speak the OpenAI-style chat API, so one small
httpx client covers them. Claude is supported as an optional paid provider.
"""
from __future__ import annotations

import json
import os
import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

PROVIDERS: dict[str, dict[str, Any]] = {
    "gemini": {
        "label": "Google Gemini",
        "tag": "Free",
        "free": True,
        "note": "Best free start. Needs a Google account, no card.",
        "base": "https://generativelanguage.googleapis.com/v1beta/openai",
        "key_env": "GEMINI_API_KEY",
        "model": "gemini-flash-latest",
        "get_key_url": "https://aistudio.google.com/apikey",
        "steps": [
            "Open Google AI Studio and sign in with your Google account.",
            "Click Create API key, then copy the key.",
            "Paste it below and press Save and test.",
        ],
    },
    "groq": {
        "label": "Groq",
        "tag": "Free",
        "free": True,
        "note": "Very fast. Free key, no card.",
        "base": "https://api.groq.com/openai/v1",
        "key_env": "GROQ_API_KEY",
        "model": "llama-3.3-70b-versatile",
        "get_key_url": "https://console.groq.com/keys",
        "steps": [
            "Open the Groq console and sign up.",
            "Click Create API Key, name it, then copy the key.",
            "Paste it below and press Save and test.",
        ],
    },
    "openrouter": {
        "label": "OpenRouter",
        "tag": "Free models",
        "free": True,
        "note": "One key, many free models.",
        "base": "https://openrouter.ai/api/v1",
        "key_env": "OPENROUTER_API_KEY",
        "model": "openrouter/free",
        "get_key_url": "https://openrouter.ai/keys",
        "steps": [
            "Open OpenRouter and sign in.",
            "Create a key, then copy it.",
            "Paste it below. If the model is rejected, pick any model ending in :free on openrouter.ai/models.",
        ],
    },
    "ollama": {
        "label": "Ollama on this PC",
        "tag": "Free, offline",
        "free": True,
        "note": "No key and no internet needed. Uses your own computer, so it is slower.",
        "base": "http://localhost:11434/v1",
        "key_env": None,
        "model": "llama3.2",
        "get_key_url": "https://ollama.com/download",
        "steps": [
            "Install Ollama from ollama.com and open it.",
            "In a terminal run: ollama pull llama3.2",
            "Press Save and test below.",
        ],
    },
    "anthropic": {
        "label": "Claude",
        "tag": "Paid",
        "free": False,
        "note": "Highest quality. Needs credit on an Anthropic account.",
        "base": None,
        "key_env": "ANTHROPIC_API_KEY",
        "model": "claude-sonnet-5-5",
        "get_key_url": "https://console.anthropic.com",
        "steps": [
            "Open console.anthropic.com, add a few dollars of credit under Billing.",
            "Create a key under API Keys and copy it.",
            "Paste it below. Claude also needs: pip install anthropic",
        ],
    },
}
AUTO_ORDER = ("gemini", "groq", "openrouter", "anthropic")


# ---------- errors ----------
class ProviderError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


class MissingKeyError(ProviderError):
    def __init__(self, message: str = "Connect an AI first. Open Setup and paste a free key."):
        super().__init__(message, 503)


class BadModelOutput(ProviderError):
    pass


def _http_error(status: int, body: str) -> ProviderError:
    detail = ""
    try:
        j = json.loads(body)
        if isinstance(j, list) and j:
            j = j[0]
        err = j.get("error", j) if isinstance(j, dict) else j
        detail = err.get("message", "") if isinstance(err, dict) else str(err)
    except (ValueError, AttributeError):
        detail = body[:200]
    low = detail.lower()
    if status in (401, 403):
        return ProviderError("The API key was rejected. Open Setup, copy the key again and paste it with no spaces.")
    if status == 429:
        return ProviderError(
            "The free usage limit was reached for now. Wait a minute and try again, "
            "or pick another free provider in Setup.",
            429,
        )
    if status == 402:
        return ProviderError("That provider needs credit on the account. Pick a free option in Setup.")
    if status in (400, 404) and "model" in low:
        return ProviderError("That model name isn't available. Open Setup and use the default model.")
    if status >= 500:
        return ProviderError("The AI service is having trouble. Try again in a moment.")
    return ProviderError(f"The AI service refused the request (error {status}).")


def _map_exception(exc: Exception, provider: str) -> ProviderError:
    if isinstance(exc, ProviderError):
        return exc
    name = type(exc).__name__
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):  # anthropic SDK status errors
        return _http_error(status, str(getattr(exc, "message", "")))
    if "Timeout" in name:
        return ProviderError("The AI took too long to answer. Try again, or use a shorter input.")
    if "Connect" in name or "Network" in name:
        if provider == "ollama":
            return ProviderError(
                "Can't reach Ollama. Install it from ollama.com, open it, then run: ollama pull llama3.2"
            )
        return ProviderError("Can't reach the AI service. Check your internet connection and try again.")
    return ProviderError("The AI service had a problem. Wait a moment and try again.")


# ---------- configuration ----------
def _clean_key(pid: str) -> str:
    env = PROVIDERS[pid]["key_env"]
    if not env:
        return ""
    key = os.getenv(env, "").strip()
    return "" if key in ("", "your-key-here") else key


def autodetect() -> str | None:
    return next((pid for pid in AUTO_ORDER if _clean_key(pid)), None)


def active_provider() -> str | None:
    pid = os.getenv("STUDY_PROVIDER", "").strip().lower()
    if pid in PROVIDERS and (pid == "ollama" or _clean_key(pid)):
        return pid
    return autodetect()


def model_name(pid: str | None = None) -> str:
    pid = pid or active_provider()
    if not pid:
        return ""
    override = os.getenv("STUDY_MODEL", "").strip()
    if override and pid == os.getenv("STUDY_PROVIDER", "").strip().lower():
        return override
    if pid == "anthropic" and os.getenv("ANTHROPIC_MODEL"):
        return os.getenv("ANTHROPIC_MODEL", "")
    return PROVIDERS[pid]["model"]


def public_settings() -> dict:
    pid = active_provider()
    return {
        "configured": pid is not None,
        "provider": pid,
        "label": PROVIDERS[pid]["label"] if pid else "",
        "model": model_name(pid) if pid else "",
        "providers": [
            {
                "id": k,
                "label": v["label"],
                "tag": v["tag"],
                "free": v["free"],
                "note": v["note"],
                "needs_key": v["key_env"] is not None,
                "has_key": bool(_clean_key(k)),
                "default_model": v["model"],
                "get_key_url": v["get_key_url"],
                "steps": v["steps"],
            }
            for k, v in PROVIDERS.items()
        ],
    }


_KEY_RE = re.compile(r"[A-Za-z0-9._\-]{8,400}")
_MODEL_RE = re.compile(r"[A-Za-z0-9._:/\-]{1,100}")


def update_env_file(updates: dict[str, str | None], path: Path | None = None) -> None:
    path = path or ENV_PATH
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    remaining = dict(updates)
    out: list[str] = []
    for line in lines:
        name = line.split("=", 1)[0].strip()
        if name in remaining and not line.lstrip().startswith("#"):
            value = remaining.pop(name)
            if value is not None:
                out.append(f"{name}={value}")
        else:
            out.append(line)
    out += [f"{k}={v}" for k, v in remaining.items() if v is not None]
    tmp = path.with_suffix(".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    tmp.replace(path)


def save_settings(provider: str, api_key: str = "", model: str = "") -> None:
    if provider not in PROVIDERS:
        raise ValueError("Unknown provider.")
    api_key, model = api_key.strip().strip("\"'"), model.strip()
    cfg = PROVIDERS[provider]
    updates: dict[str, str | None] = {"STUDY_PROVIDER": provider}
    if api_key:
        if not cfg["key_env"]:
            raise ValueError("This provider doesn't use a key.")
        if not _KEY_RE.fullmatch(api_key):
            raise ValueError("That key looks wrong. Copy it again and paste it with no spaces or line breaks.")
        updates[cfg["key_env"]] = api_key
    elif cfg["key_env"] and not _clean_key(provider):
        raise ValueError("Paste your API key first.")
    if model and model != cfg["model"]:
        if not _MODEL_RE.fullmatch(model):
            raise ValueError("That model name has characters that aren't allowed.")
        updates["STUDY_MODEL"] = model
    else:
        updates["STUDY_MODEL"] = None
    for k, v in updates.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    try:
        update_env_file(updates)
    except OSError:  # still works for this session even if the file can't be written
        pass


# ---------- calls ----------
def _headers(pid: str) -> dict[str, str]:
    h = {"Content-Type": "application/json"}
    key = _clean_key(pid)
    if key:
        h["Authorization"] = f"Bearer {key}"
    if pid == "openrouter":
        h["X-Title"] = "Study Buddy"
    return h


def _require() -> str:
    pid = active_provider()
    if not pid:
        raise MissingKeyError()
    return pid


async def stream_text(system: str, messages: list[dict], max_tokens: int = 1600) -> AsyncIterator[str]:
    pid = _require()
    try:
        if pid == "anthropic":
            async for piece in _anthropic_stream(system, messages, max_tokens):
                yield piece
            return
        import httpx

        body = {
            "model": model_name(pid),
            "messages": [{"role": "system", "content": system}, *messages],
            "max_tokens": max_tokens,
            "stream": True,
        }
        timeout = httpx.Timeout(30.0, read=120.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST", PROVIDERS[pid]["base"] + "/chat/completions", json=body, headers=_headers(pid)
            ) as r:
                if r.status_code >= 400:
                    raise _http_error(r.status_code, (await r.aread()).decode("utf-8", "replace"))
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        choice = (json.loads(data).get("choices") or [{}])[0]
                    except ValueError:
                        continue
                    piece = (choice.get("delta") or {}).get("content")
                    if piece:
                        yield piece
    except Exception as exc:
        raise _map_exception(exc, pid) from exc


async def complete_text(system: str, prompt: str, max_tokens: int = 6000) -> str:
    pid = _require()
    try:
        if pid == "anthropic":
            return await _anthropic_complete(system, prompt, max_tokens)
        import httpx

        body = {
            "model": model_name(pid),
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, read=180.0)) as client:
            r = await client.post(PROVIDERS[pid]["base"] + "/chat/completions", json=body, headers=_headers(pid))
        if r.status_code >= 400:
            raise _http_error(r.status_code, r.text)
        content = ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content")
        if not content:
            raise ProviderError("The AI sent back an empty answer. Try again.")
        return content
    except Exception as exc:
        raise _map_exception(exc, pid) from exc


async def _anthropic_client():
    try:
        from anthropic import AsyncAnthropic
    except ImportError as exc:
        raise ProviderError("Claude needs one more package. In the black window run: pip install anthropic") from exc
    return AsyncAnthropic(api_key=_clean_key("anthropic"), max_retries=3, timeout=90.0)


async def _anthropic_stream(system, messages, max_tokens):
    client = await _anthropic_client()
    async with client.messages.stream(
        model=model_name("anthropic"), max_tokens=max_tokens, system=system, messages=messages
    ) as stream:
        async for chunk in stream.text_stream:
            yield chunk


async def _anthropic_complete(system, prompt, max_tokens):
    client = await _anthropic_client()
    resp = await client.messages.create(
        model=model_name("anthropic"),
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


# ---------- output parsing ----------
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
        raise BadModelOutput("The AI didn't return a usable answer. Try again.")
    closer = "]" if cleaned[start] == "[" else "}"
    end = cleaned.rfind(closer)
    if end <= start:
        raise BadModelOutput("The AI's answer was cut off. Try again with fewer items.")
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise BadModelOutput("The AI's answer was malformed. Try again.") from exc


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
        raise BadModelOutput("Couldn't build a quiz from that. Try adding more detail.")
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
        raise BadModelOutput("Couldn't build flashcards from that. Try adding more detail.")
    return cards
