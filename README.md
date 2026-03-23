# Agentic Project Planner

End-to-end app that turns a vague **mega-goal** into a **structured, persisted project plan** using an LLM with **JSON-only structured prompting**, **Pydantic validation**, and **SQLite** persistence. Includes **recursive refinement** (break a task into smaller steps) and **complete/pending** state.

## Architecture

| Layer | Stack |
|--------|--------|
| **Frontend** | Vite + React + TypeScript (responsive dashboard) |
| **Backend** | Python **FastAPI** REST API |
| **Intelligence** | Structured system prompts + `response_format: json_object` (OpenAI-compatible) + Pydantic schemas |
| **Persistence** | **SQLite** via SQLAlchemy |

### Viva talking points

1. **Structured prompting** — The model is instructed it is a “Project Management API” and must return **only valid JSON** matching a known schema.
2. **JSON bridge** — Responses are parsed and validated with **Pydantic** (`MegaGoalLLMResponse`, `RefineLLMResponse`) before touching the DB or UI.
3. **Persistence** — Creating a plan performs DB **inserts**; refresh loads via **GET** `/api/projects/{id}` from SQLite, not the LLM.
4. **Recursive refinement** — **POST** `/api/tasks/{task_id}/refine` sends parent context to the LLM and stores new rows with `parent_id` set (nested tree).

## Prerequisites

- Python **3.11+** (tested through **3.14**; if `pip install` tries to compile `pydantic-core`, upgrade pip and use the flexible versions in `requirements.txt`)
- Node.js 18+

## Backend

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env   # Windows — or: cp .env.example .env
```

Edit `.env`:

- Set `OPENAI_API_KEY` for real LLM calls (OpenAI-compatible endpoint).
- If the key is **empty**, the API uses a **built-in mock** decomposition so you can demo without credits.

Run:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- API docs: http://127.0.0.1:8000/docs  
- Health: http://127.0.0.1:8000/api/health  

SQLite file: `backend/projects.db` (created on first run).

## Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173 — Vite proxies `/api` to the backend on port 8000.

For production builds, set `VITE_API_BASE` to your API origin (e.g. `https://api.example.com`).

## API summary

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/projects` | List saved projects |
| `POST` | `/api/projects` | Body `{ "mega_goal": "..." }` — LLM decompose → save 5–8 root tasks |
| `GET` | `/api/projects/{id}` | Load project + nested tasks |
| `PATCH` | `/api/tasks/{id}` | Body `{ "status": "pending" \| "complete" }` |
| `POST` | `/api/tasks/{id}/refine` | LLM sub-steps → save as children |

## License

MIT (adjust as needed for your course).
