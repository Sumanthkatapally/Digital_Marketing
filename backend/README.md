# Backend Service

Python FastAPI service exposing Reddit marketing insights.

## Setup

```bash
python -m venv .venv
. .venv/bin/activate  # use .venv\Scripts\activate on Windows
pip install -r requirements.txt
```

Create a `.env` file (optional) if you plan to use OpenAI for content generation:

```
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4.1-mini
MASTODON_INSTANCE=https://mastodon.social
```

## Run

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Endpoints

- GET /api/subreddit/{name} - Fetch data-driven insights for the target subreddit
- POST /api/variants - Generate Reddit-native post variants (uses OpenAI responses API when available)
- POST /api/campaign-plan - Full Reddit campaign blueprint (overview, audience signals, timing, variants, next steps)
- GET /health - Healthcheck

## Observing Reddit Data

The backend now logs Reddit requests, listing counts, top keywords, and generated variant titles. Run the server with `uvicorn --reload` and watch the terminal output to inspect the live data being pulled.
