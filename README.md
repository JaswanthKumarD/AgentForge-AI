# AgentForge AI — Complete Local Edition

A local-first software engineering assistant using **Ollama (`qwen3:4b-instruct`)**, **LangGraph**, **FastAPI**, and **SQLite**.

## What is included

- Dark responsive dashboard served at `http://127.0.0.1:8000/`
- Local Qwen3 chat endpoint
- Five sequential LangGraph agents:
  1. Requirement analysis
  2. Architecture design
  3. Source-file development
  4. Static validation
  5. Code/security review
- Actual generated text source files saved under `generated_projects/`
- Downloadable ZIP for each generated project
- SQLite project memory and relationship records
- Swagger API documentation at `/docs`
- Legacy deterministic `/api/generate` endpoint retained

## Requirements

- Windows 10/11
- Python 3.10+
- Ollama installed and running
- Ollama model `qwen3:4b-instruct` already downloaded

## Quick start (Windows)

1. Extract this ZIP.
2. Make sure Ollama is running. In a terminal, verify:
   ```cmd
   ollama list
   ```
   The list should contain `qwen3:4b-instruct`.
3. Double-click `START_AGENTFORGE.bat`. It opens a separate backend window and then opens the dashboard.
4. Open `http://127.0.0.1:8000/`.

The first start creates `.venv` and installs Python packages. Internet is needed for the initial pip installation. Model inference is local and does not require a paid API key.

## Manual start

```cmd
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open the dashboard at `http://127.0.0.1:8000/` and API docs at `http://127.0.0.1:8000/docs`.

## Main API routes

- `GET /api/health` — backend health
- `GET /api/ai/status` — Ollama and model status
- `POST /api/ai/chat` — local Qwen3 chat
- `POST /api/agents/run` — execute the LangGraph software-generation workflow
- `GET /api/projects` — recent generated projects
- `GET /api/projects/{run_id}/files` — generated file listing
- `GET /api/download/{run_id}` — download project ZIP
- `GET /api/memory` — saved project memory
- `POST /api/generate` — legacy deterministic starter generator

## Important safety and quality boundary

The workflow generates source code and performs static checks (required-file checks, Python syntax parsing, and basic HTML structure checks). It **does not execute generated application code**, run arbitrary install scripts, or deploy projects automatically. The review agent gives a model-based review, not a formal security audit. Review generated files and run them in a separate development environment before using them with real users or data.

Generated code quality depends on the local model, prompt size, available RAM/CPU/GPU, and inference time. Large projects may need several minutes or multiple iterations. If a response is cut off, simplify the requirement and retry.

## Project data

- SQLite database: `data/agentforge.db`
- New generated projects and ZIPs: `generated_projects/`
- Existing prototype project examples have been retained.
