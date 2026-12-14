# Sophia — Local Philosophy AI Chat

A full-stack philosophy dialogue application connecting a **React + Tailwind CSS** interface to a **FastAPI** backend powered strictly by a **local AI engine** (**Canonical Ubuntu Inference Snap** such as `gemma4-e2b-qat`, or **local Ollama**), with **SQLite** conversation persistence and rolling **10-turn context window** management.

---

## Consolidated Project Structure

```text
Ai chat Philocophy/
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example                 # Template environment configuration
│   ├── .env                         # Local runtime configuration (gitignored)
│   ├── pyproject.toml               # Pytest configuration
│   ├── requirements.txt             # Python dependencies
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py                # Pydantic settings + loopback-only URL validator
│   │   ├── prompts.py               # Strictly enforced Sophia philosophy system prompt
│   │   ├── schemas.py               # Request/response models (extra="forbid" on /chat)
│   │   ├── database.py              # SQLite schema, turn persistence, last-10-turns query
│   │   ├── llm_client.py            # Local Canonical Snap & Ollama async clients
│   │   └── main.py                  # FastAPI routes (/health, /chat, /conversations)
│   └── tests/
│       └── test_api.py              # Automated backend tests
└── frontend/
    ├── index.html
    ├── package.json
    ├── postcss.config.js
    ├── tailwind.config.js
    ├── vite.config.js               # Dev server + /api proxy to http://127.0.0.1:8000
    └── src/
        ├── App.jsx
        ├── index.css
        ├── main.jsx
        ├── api/
        │   └── chatApi.js           # Fetch client for FastAPI endpoints
        └── components/
            ├── Chat.jsx             # Chat state, history sidebar, input form, loading spinner
            └── MessageBubble.jsx    # Styled user and Sophia message bubbles
```

---

## Prerequisites

1. **Python 3.11+** (tested on Python 3.14.8) with `venv` and `pip`.
2. **Node.js 20+** and **npm** (tested on Node v24.24.0 / npm 11.21.3).
3. **One local AI brain** (no external cloud APIs are permitted):
   - **Option A — Canonical Ubuntu `gemma4` Inference Snap (`gemma4-e2b-qat`, default)**:
     - Verify status with `gemma4 status`.
     - If `http.port` and `webui.http.port` are both set to `8337`, separate them so the OpenAI-compatible API (`/v1`) does not collide with the WebUI:
       ```bash
       gemma4 set webui.http.port=8338
       gemma4 status
       ```
     - You can also chat directly in your terminal via `gemma4 chat`.
   - **Option B — Local Ollama (`gemma4:e4b`)**:
     - Install from [https://ollama.com](https://ollama.com), run `ollama serve`, and pull a model (`ollama pull gemma4:e4b`).
     - Set `LLM_PROVIDER=ollama` in `backend/.env`.

---

## Backend Setup (FastAPI + SQLite)

1. Navigate to `backend` and create a virtual environment:
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Configure `backend/.env`:
   ```bash
   cp .env.example .env
   ```
   Key variables in `backend/.env`:
   - `LLM_PROVIDER=canonical` — Set to `canonical` (Ubuntu `gemma4` snap) or `ollama`.
   - `CANONICAL_BASE_URL=http://127.0.0.1:8337/v1` — Loopback-only Canonical OpenAI-compatible URL.
   - `CANONICAL_MODEL=gemma4-e2b-qat` — Active Canonical snap model.
   - `OLLAMA_BASE_URL=http://127.0.0.1:11434` — Loopback-only Ollama URL (when `LLM_PROVIDER=ollama`).
   - `OLLAMA_MODEL=gemma4:e4b` — Local Ollama model tag.
   - `LLM_TIMEOUT_SECONDS=120.0` — Inference timeout before returning HTTP `504`.
   - `DATABASE_PATH=data/philosophy_chat.db` — SQLite database path.
   - `MAX_CONTEXT_TURNS=10` — Prior user+assistant turns sent per request.
4. Start the FastAPI server:
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
5. (Optional) Run the backend test suite:
   ```bash
   pytest -v
   ```

---

## Frontend Setup (React + Vite + Tailwind CSS)

1. In a separate terminal, navigate to `frontend` and install dependencies:
   ```bash
   cd frontend
   npm install
   ```
2. Start the development server (with `/api` proxied to `http://127.0.0.1:8000`):
   ```bash
   npm run dev
   ```
   Open [http://localhost:5173](http://localhost:5173) in your browser.
3. Build for production:
   ```bash
   npm run build
   npm run preview
   ```

---

## Architecture & Guardrails

- **Strict AI Persona Enforcement (`backend/app/prompts.py`, `backend/app/schemas.py`)**:
  - `SYSTEM_PROMPT` defines **Sophia**, a Socratic philosophy mentor, as a server-side constant.
  - `ChatRequest` uses `extra="forbid"`, rejecting any client payload that attempts to pass extra fields such as `system_prompt`.
  - `build_ollama_messages()` always prepends `{"role": "system", "content": SYSTEM_PROMPT}` and filters persisted history to `user` and `assistant` roles only (also enforced by SQLite `CHECK(role IN ('user', 'assistant'))`).
- **Strict Local-Only Constraint (`backend/app/config.py`, `backend/app/llm_client.py`)**:
  - `Settings` validates both `CANONICAL_BASE_URL` and `OLLAMA_BASE_URL` at startup and raises a `ValueError` for any non-loopback host (`localhost`, `127.0.0.1`, `::1` only).
  - Connection errors return HTTP `503` and timeouts return HTTP `504` without writing partial or failed turns to SQLite.
- **Persistence & Context Window (`backend/app/database.py`)**:
  - Every successful turn saves both the user prompt and assistant reply atomically to SQLite (`conversations` and `messages` tables).
  - `get_recent_context_messages(..., max_turns=10)` retrieves the last 10 turns (up to 20 messages) in chronological order so full history is preserved in SQLite while prompt context stays bounded.
