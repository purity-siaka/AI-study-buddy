"""FastAPI app: serves the UI and a small JSON / SSE API."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

from . import __version__, llm, prompts  # noqa: E402
from .schemas import CardsRequest, ChatRequest, QuizRequest, SettingsRequest, SummarizeRequest  # noqa: E402

log = logging.getLogger("study-buddy")
STATIC = Path(__file__).parent / "static"
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}

class NoCacheStatic(StaticFiles):
    """Always revalidate, so an update is never hidden behind a stale cached file."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


app = FastAPI(title="Study Buddy by Mikasa Labs", version=__version__)
app.mount("/static", NoCacheStatic(directory=STATIC), name="static")


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, llm.ProviderError):
        return HTTPException(exc.status, str(exc))
    log.exception("Unexpected error")
    return HTTPException(500, "Something unexpected went wrong. Try again.")


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


def _stream(system: str, messages: list[dict]) -> StreamingResponse:
    # Check configuration up front so a missing key is a clean 503, not a half-open stream.
    if llm.active_provider() is None:
        raise HTTPException(503, str(llm.MissingKeyError()))

    async def gen():
        try:
            async for piece in llm.stream_text(system, messages):
                yield _sse({"t": piece})
            yield _sse({"done": True})
        except Exception as exc:  # headers are already sent, so report as an event
            yield _sse({"error": _http_error(exc).detail})

    return StreamingResponse(
        gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


async def _generate(parser, system: str, prompt: str):
    """Ask for JSON and parse it; retry once because models occasionally slip."""
    last: Exception | None = None
    for _ in range(2):
        raw = await llm.complete_text(system, prompt)
        try:
            return parser(llm.extract_json(raw))
        except llm.BadModelOutput as exc:
            last = exc
    raise last  # type: ignore[misc]


def _local_only(request: Request) -> None:
    """Settings change files on this computer, so only the local browser may use them."""
    if os.getenv("ALLOW_REMOTE_SETUP") == "1":
        return
    host = request.client.host if request.client else ""
    origin = request.headers.get("origin")
    if host not in LOCAL_HOSTS or (origin and urlparse(origin).netloc != request.headers.get("host")):
        raise HTTPException(403, "Setup can only be changed from the computer running Study Buddy.")


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/api/health")
async def health():
    return {"ok": True, "version": __version__, "configured": llm.active_provider() is not None}


@app.get("/api/settings")
async def get_settings():
    return llm.public_settings()


@app.post("/api/settings")
async def set_settings(req: SettingsRequest, request: Request):
    _local_only(request)
    try:
        llm.save_settings(req.provider, req.api_key, req.model)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return llm.public_settings()


@app.post("/api/settings/test")
async def test_settings(request: Request):
    _local_only(request)
    try:
        reply = await llm.complete_text("Reply with the single word: ready", "Say it.", max_tokens=200)
    except Exception as exc:
        raise _http_error(exc) from exc
    return {"ok": True, "reply": reply.strip()[:80]}


@app.post("/api/chat")
async def chat(req: ChatRequest):
    return _stream(prompts.TUTOR, [m.model_dump() for m in req.messages])


@app.post("/api/summarize")
async def summarize(req: SummarizeRequest):
    return _stream(prompts.SUMMARIZE, [{"role": "user", "content": f"Here are my notes:\n\n{req.notes}"}])


@app.post("/api/quiz")
async def quiz(req: QuizRequest):
    prompt = (
        f"Write {req.count} {req.difficulty}-difficulty multiple-choice questions.\n\n"
        f"Topic or notes:\n{req.source}"
    )
    try:
        return {"questions": await _generate(llm.normalize_quiz, prompts.QUIZ, prompt)}
    except Exception as exc:
        raise _http_error(exc) from exc


@app.post("/api/flashcards")
async def flashcards(req: CardsRequest):
    prompt = f"Write {req.count} flashcards.\n\nTopic or notes:\n{req.source}"
    try:
        return {"cards": await _generate(llm.normalize_cards, prompts.CARDS, prompt)}
    except Exception as exc:
        raise _http_error(exc) from exc
