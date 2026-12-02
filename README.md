# Study Buddy

A study companion powered by Claude. Four tools in one lightweight web app:

- **Ask**: a tutor that explains step by step, streams its answer, and checks you understood.
- **Quiz**: multiple-choice questions from a topic or your notes, with explanations.
- **Cards**: flashcards you can flip, mark as known, and export to Anki as CSV.
- **Notes**: turn messy notes into a revision sheet.

Plus a focus timer (25 minutes on, 5 off), light and dark themes, and keyboard shortcuts.
Your chat, quiz and deck are saved in your browser, so nothing is lost on refresh.

## Quick start (Windows)

1. Get an API key at https://console.anthropic.com
2. Double-click **run.bat**. It creates a virtual environment, installs dependencies (with retries
   for slow connections), and opens `.env` for you to paste the key.
3. Run **run.bat** again. The app opens at http://127.0.0.1:8000.

### Manual start (any OS)

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install --default-timeout=120 -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env, then add your key
python -m uvicorn app.main:app --reload
```

## Project layout

```
app/
  main.py        FastAPI routes (JSON + streaming SSE)
  llm.py         Anthropic client, JSON extraction and validation
  prompts.py     All system prompts, easy to tune
  schemas.py     Request validation and size limits
  static/        index.html, styles.css, app.js (no build step, no CDN)
tests/           pytest suite with the AI calls mocked
run.bat          One-click setup and launch on Windows
Dockerfile       Container build
.github/         CI: ruff + pytest
```

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Status and model name |
| POST | `/api/chat` | Tutor reply, streamed as SSE |
| POST | `/api/summarize` | Revision sheet, streamed as SSE |
| POST | `/api/quiz` | `{source, count, difficulty}` returns questions |
| POST | `/api/flashcards` | `{source, count}` returns cards |

Interactive docs are at `/docs` while the server runs.

## Development

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

## Docker

```bash
docker build -t study-buddy .
docker run --rm -p 8000:8000 --env-file .env study-buddy
```

## Configuration

| Variable | Default | Notes |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | none | Required |
| `ANTHROPIC_MODEL` | `claude-sonnet-5-5` | Any current Claude model |

## Ideas to extend

PDF upload for notes, spaced-repetition scheduling for cards, per-topic score history,
and user accounts with a database instead of browser storage.
