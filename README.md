# Study Buddy by Mikasa Labs

A study companion with four tools in one lightweight web app:

- **Ask**: a tutor that explains step by step, streams its answer, and checks you understood.
- **Quiz**: multiple-choice questions from a topic or your notes, with explanations.
- **Cards**: flashcards you can flip, mark as known, and export to Anki as CSV.
- **Notes**: turn messy notes into a revision sheet.

Plus a focus timer, light and dark themes in the Mikasa Labs palette, and keyboard shortcuts.
Chat, quiz and deck are saved in your browser.

## Quick start (Windows)

1. Double-click **run.bat**. It sets up everything and opens the app in your browser.
   If the install drops (slow connection), just run it again.
2. Open **Setup** in the app, choose a free provider, paste its key, press **Save and test**.

No file editing and no restart needed.

## Free AI options

| Provider | Cost | Get a key |
| --- | --- | --- |
| Google Gemini | Free tier | https://aistudio.google.com/apikey |
| Groq | Free tier | https://console.groq.com/keys |
| OpenRouter | Free models | https://openrouter.ai/keys |
| Ollama (on your PC) | Free, offline, no key | https://ollama.com/download then `ollama pull llama3.2` |
| Claude | Paid | https://console.anthropic.com (also `pip install anthropic`) |

Free tiers have usage limits and providers change them and their model names over time. If you see
"model isn't available", open Setup, expand **Advanced**, and enter a current model name from the
provider's site.

## Manual start (any OS)

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install --default-timeout=120 -r requirements.txt
python run.py
```

## Project layout

```
app/
  main.py        FastAPI routes (JSON + streaming SSE, local-only setup endpoints)
  llm.py         Provider layer, friendly error messages, output validation
  prompts.py     All system prompts
  schemas.py     Request validation and size limits
  static/        index.html, styles.css, app.js, img/ (no build step, no CDN)
tests/           pytest suite with AI calls mocked
run.py           Starts the server on a free port and opens the browser
run.bat          One-click setup and launch on Windows
```

## Development

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

## Docker

```bash
docker build -t study-buddy .
docker run --rm -p 8000:8000 -e ALLOW_REMOTE_SETUP=1 study-buddy
```
Setup only works from the same computer unless `ALLOW_REMOTE_SETUP=1` is set. Only enable it on
a network you trust, or pass keys with `--env-file` instead.

## Configuration

| Variable | Notes |
| --- | --- |
| `STUDY_PROVIDER` | `gemini`, `groq`, `openrouter`, `ollama` or `anthropic` (Setup writes this) |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY` | Key for that provider |
| `STUDY_MODEL` | Optional model override for the active provider |
