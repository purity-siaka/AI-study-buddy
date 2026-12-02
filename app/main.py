"""FastAPI app: serves the UI and a small JSON / SSE API."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

from . import __version__, llm, prompts  # noqa: E402
from .schemas import CardsRequest, ChatRequest, QuizRequest, SummarizeRequest  # noqa: E402

log = logging.getLogger("study-buddy")
STATIC = Path(__file__).parent / "static"

app = FastAPI(title="AI Study Buddy", version=__version__)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _api_error(exc: Exception) -> HTTPException:
    if isinstance(exc, llm.MissingKeyError):
        return HTTPException(503, str(exc))
    if isinstance(exc, llm.BadModelOutput):
        return HTTPException(502, str(exc))
    log.exception("Upstream error")
    return HTTPException(502, "The AI service had a problem. Wait a moment and try again.")


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


def _stream(system: str, messages: list[dict]) -> StreamingResponse:
    async def gen():
        try:
            async for piece in llm.stream_text(system, messages):
                yield _sse({"t": piece})
            yield _sse({"done": True})
        except Exception as exc:  # surfaced to the UI as an event, since headers are already sent
            yield _sse({"error": _api_error(exc).detail})

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
async def health():
    return {"ok": True, "version": __version__, "model": llm.model_name()}


@app.post("/api/chat")
async def chat(req: ChatRequest):
    return _stream(prompts.TUTOR, [m.model_dump() for m in req.messages])


@app.post("/api/summarize")
async def summarize(req: SummarizeRequest):
    msg = [{"role": "user", "content": f"Here are my notes:\n\n{req.notes}"}]
    return _stream(prompts.SUMMARIZE, msg)


@app.post("/api/quiz")
async def quiz(req: QuizRequest):
    prompt = (
        f"Write {req.count} {req.difficulty}-difficulty multiple-choice questions.\n\n"
        f"Topic or notes:\n{req.source}"
    )
    try:
        raw = await llm.complete_text(prompts.QUIZ, prompt)
        return {"questions": llm.normalize_quiz(llm.extract_json(raw))}
    except Exception as exc:
        raise _api_error(exc) from exc


@app.post("/api/flashcards")
async def flashcards(req: CardsRequest):
    prompt = f"Write {req.count} flashcards.\n\nTopic or notes:\n{req.source}"
    try:
        raw = await llm.complete_text(prompts.CARDS, prompt)
        return {"cards": llm.normalize_cards(llm.extract_json(raw))}
    except Exception as exc:
        raise _api_error(exc) from exc
