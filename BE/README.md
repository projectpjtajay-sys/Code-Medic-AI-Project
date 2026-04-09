# CodeMedic AI

**Autonomous Bug Detection and Repair System** — a demo-ready, modular multi-agent pipeline with a FastAPI backend and Angular dashboard. Uses **Ollama** (local, free) when available; otherwise **rule-based** analysis still runs for class presentations.

## Architecture (multi-agent)

1. **Code Analyzer** — language detection, Python `ast` parsing, light JavaScript structure.
2. **Bug Detector** — syntax/smell/security rules + optional LLM findings.
3. **Fix Generator** — optional full-file LLM fix, or small deterministic transforms.
4. **Explanation Agent** — LLM or template explanation (what / why / how).

**Data flow:** `POST /analyze/code` → `services/pipeline.py` → agents → JSON → Angular UI.

## Prerequisites

- Python 3.10+
- Node.js 20+ (for Angular)
- [Ollama](https://ollama.com) (optional but recommended for “real AI” demo)

## 1. Ollama (local LLM, 100% free)

1. Install Ollama from https://ollama.com  
2. Pull a model:

   ```bash
   ollama pull llama3
   ```

   Optionally: `ollama pull mistral` (used as fallback in code).

3. Ensure the server is running (usually `ollama serve` or the desktop app).

The backend calls `POST http://localhost:11434/api/generate`. Override with env:

- `CODEMEDIC_OLLAMA_BASE_URL` — default `http://localhost:11434`
- `CODEMEDIC_OLLAMA_MODEL` — default `llama3` (also matches `llama3.2`, `llama3:latest`, etc.)
- `CODEMEDIC_OLLAMA_FALLBACK_MODEL` — default `mistral`
- `CODEMEDIC_OLLAMA_TAGS_TIMEOUT_SEC` — default `8` (health check to `/api/tags`)
- `CODEMEDIC_OLLAMA_TAGS_RETRIES` — default `3`
- `CODEMEDIC_OLLAMA_TIMEOUT_SEC` — default `45` seconds **per** `/api/generate` call. If `llama3.2:3b` often times out on CPU, raise this (e.g. `90`) or use a smaller model. After **one** timeout, further LLM steps in the same request are skipped so you do not wait three times in a row.

If Ollama is **not** running—or the server is up but **no model is pulled**—the API still works using **rule-based** detection and simple fixes. The backend checks `/api/tags` so it does not hammer `/api/generate` with 404s when models are missing.

## 2. Backend (FastAPI)

From this monorepo, the API lives in **`BE/`**:

```bash
cd ~/Pictures/Code-Medic-AI-Project/BE
# If the folder was moved and you see "bad interpreter" from uvicorn, run: rm -rf .venv
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python3 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Use `python3` / `python3 -m uvicorn` on Linux when the `python` or `uvicorn` shim is missing.

- Swagger UI: http://localhost:8000/docs  
- Health: http://localhost:8000/health  

### API

| Method | Path | Description |
|--------|------|-------------|
| POST | `/analyze/code` | Body: `{ "code": "...", "language": "python" \| "javascript" \| null }` |
| POST | `/analyze/github` | Body: `{ "repo_url": "https://github.com/owner/repo" }` |
| GET | `/history` | List recent analysis runs (optional `?limit=100`). Entries are appended after successful analyzes. |
| DELETE | `/history/{id}` | Remove one history entry. |
| DELETE | `/history` | Clear all history entries. |
| GET | `/system/status` | Ollama reachability, installed models, GitHub limits, history file stats. |
| GET | `/settings/server` | Read-only server config (Ollama URL, models, timeouts, GitHub caps). |
| GET | `/settings/preferences` | User preferences JSON (`BE/data/user_preferences.json`). |
| PUT | `/settings/preferences` | Partial update: `default_language_hint`, `show_toast_on_analysis_complete`, `default_repo_url`. |

Response includes `bugs`, `fixed_code`, `explanation`, `llm_used`, `ollama_available` (Ollama + model present), and `structure`.

### Terminal smoke tests

With the API running on port 8000:

```bash
cd ~/Pictures/Code-Medic-AI-Project/BE
chmod +x scripts/smoke_test.sh
./scripts/smoke_test.sh http://127.0.0.1:8000
```

## 3. Frontend (Angular)

The UI lives in **`../FE/`** (sibling folder):

```bash
cd ~/Pictures/Code-Medic-AI-Project/FE
npm install
ng serve --open
```

Default dev server: http://localhost:4200  

The app proxies `/analyze` to `http://localhost:8000` (see `FE/proxy.conf.json`). Start the backend on port **8000** first (or change the proxy target).

## GitHub integration

Public repositories are fetched via the GitHub API (no token required; rate limits apply). The backend analyzes up to **12** `.py` / `.js` files per repo (configurable with `CODEMEDIC_GITHUB_MAX_FILES`).

## Project layout (backend folder `BE/`)

```
BE/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── dependencies.py
│   ├── agents/
│   ├── services/
│   ├── routers/
│   ├── schemas/
│   ├── utils/
│   └── models/
├── requirements.txt
└── README.md
```

The full CodeMedic project also includes **`FE/`** (Angular) next to **`BE/`** under `~/Pictures/Code-Medic-AI-Project/`.

## Demo script (for your teacher)

1. Start Ollama and `ollama pull llama3`.  
2. Start backend → open **Swagger** at `/docs`.  
3. `POST /analyze/code` with a small buggy Python snippet (e.g. bare `except:`).  
4. Show **bugs** (red), **before/after** (green), **explanation** (blue).  
5. Run `POST /analyze/github` on a small public repo.

## License

Educational / demo project — use and adapt freely for coursework.
