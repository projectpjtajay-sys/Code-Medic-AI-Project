# CodeMedic AI — Project

Single place for the demo: **backend** and **frontend** side by side.

## Folders

| Folder | Stack | Role |
|--------|--------|------|
| **`BE/`** | Python, FastAPI | REST API, multi-agent pipeline, Ollama + rule fallback, GitHub integration |
| **`FE/`** | Angular 19 | Dashboard: code input, GitHub URL, bugs / fix / explanation panels |

## Quick start

**If you moved the project** and `uvicorn` fails with `bad interpreter`, delete the old venv and recreate:

`rm -rf .venv && python3 -m venv .venv`

On many Linux installs only `python3` exists (there is no `python` command).

1. **Backend**

   ```bash
   cd ~/Pictures/Code-Medic-AI-Project/BE
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   python3 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

2. **Frontend** (another terminal)

   ```bash
   cd ~/Pictures/Code-Medic-AI-Project/FE
   npm install
   ng serve --open
   ```

3. Optional: [Ollama](https://ollama.com) + `ollama pull llama3` for local LLM (see **`BE/README.md`**).

More detail: **`BE/README.md`** (API, env vars) and **`FE/README.md`** (Angular).
