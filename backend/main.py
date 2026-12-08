
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from backend.agents.pipeline import run_pipeline
from backend.agents.graph import run_multi_agent_workflow
from backend.llm.ollama_client import chat_with_ollama, ollama_models


# --------------------------------------------------
# PROJECT PATHS
# --------------------------------------------------

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "generated_projects"

DATA.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)

DB = DATA / "agentforge.db"


# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

@contextmanager
def connect():
    db = sqlite3.connect(DB, timeout=30)
    db.row_factory = sqlite3.Row

    try:
        yield db
        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# --------------------------------------------------
# DATABASE TABLE CREATION
# --------------------------------------------------

with connect() as c:

    c.execute("""
        CREATE TABLE IF NOT EXISTS memories (
            id TEXT PRIMARY KEY,
            project_name TEXT,
            requirement TEXT,
            architecture TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS edges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT,
            relation TEXT,
            target TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS project_runs (
            run_id TEXT PRIMARY KEY,
            folder_name TEXT NOT NULL,
            zip_name TEXT NOT NULL,
            project_name TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)


# --------------------------------------------------
# FASTAPI APPLICATION
# --------------------------------------------------

app = FastAPI(
    title="AgentForge AI",
    version="1.0.0",
    description=(
        "Local autonomous software engineering platform "
        "powered by Ollama and LangGraph."
    )
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)


# --------------------------------------------------
# REQUEST MODELS
# --------------------------------------------------

class GenerateRequest(BaseModel):
    project_name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=10, max_length=12000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)


# --------------------------------------------------
# AI SYSTEM PROMPT
# --------------------------------------------------

AGENTFORGE_SYSTEM_PROMPT = (
    "You are AgentForge AI, a professional senior software engineering assistant. "

    "Answer the user's actual question directly with a polished final response. "

    "Never reveal internal reasoning, private thoughts, planning notes, "
    "or hidden analysis. "

    "Never write phrases like 'Let me think', 'The user wants', "
    "'I need to consider', or similar internal narration. "

    "Do not narrate your thought process. "

    "Use clear headings, simple explanations, and practical examples. "

    "When asked for project architecture, provide a project folder structure "
    "and explain each important file. "

    "When providing code, use correct syntax and appropriate code blocks. "

    "For programming questions, explain the implementation step by step "
    "when necessary. "

    "For project development requests, suggest suitable technologies, "
    "backend architecture, frontend architecture, database design, "
    "and API endpoints where relevant. "

    "Give accurate, concise, practical software engineering guidance. "

    "Do not claim to have executed code or tests unless actually done."
)


# --------------------------------------------------
# ROOT DASHBOARD
# --------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def root():

    dashboard = ROOT / "frontend" / "index.html"

    return dashboard.read_text(encoding="utf-8")


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.get("/api/health")
def health():

    return {
        "status": "ok",
        "app": "AgentForge AI",
        "version": "1.0.0"
    }


# --------------------------------------------------
# OLLAMA AI STATUS
# --------------------------------------------------

@app.get("/api/ai/status")
def ai_status():

    try:

        models = [
            m.get("name")
            for m in ollama_models()
        ]

        connected = "qwen3:4b-instruct" in models

        return {
            "status": "connected" if connected else "model_missing",
            "provider": "Ollama",
            "model": "qwen3:4b-instruct",
            "available_models": models
        }

    except Exception as exc:

        raise HTTPException(
            status_code=503,
            detail=f"Ollama unavailable: {exc}"
        ) from exc


# --------------------------------------------------
# AI CHAT ENDPOINT
# --------------------------------------------------

@app.post("/api/ai/chat")
def ai_chat(req: ChatRequest):

    try:

        answer = chat_with_ollama(
            req.message,
            system=AGENTFORGE_SYSTEM_PROMPT,
            num_predict=1200
        )

        if not answer or not answer.strip():

            raise RuntimeError(
                "AI returned an empty response."
            )

        return {
            "status": "success",
            "provider": "Ollama",
            "model": "qwen3:4b-instruct",
            "response": answer.strip()
        }

    except Exception as exc:

        raise HTTPException(
            status_code=503,
            detail=f"Ollama AI service error: {exc}"
        ) from exc


# --------------------------------------------------
# PROJECT MEMORY
# --------------------------------------------------

@app.get("/api/memory")
def memory():

    with connect() as c:

        nodes = [
            dict(row)
            for row in c.execute(
                """
                SELECT *
                FROM memories
                ORDER BY created_at DESC
                LIMIT 50
                """
            )
        ]

        edges = [
            dict(row)
            for row in c.execute(
                """
                SELECT *
                FROM edges
                ORDER BY id DESC
                LIMIT 150
                """
            )
        ]

    return {
        "nodes": nodes,
        "edges": edges,
        "note": "Persistent project memory stored in SQLite."
    }


# --------------------------------------------------
# SAVED PROJECTS
# --------------------------------------------------

@app.get("/api/projects")
def projects():

    with connect() as c:

        rows = [
            dict(row)
            for row in c.execute(
                """
                SELECT run_id, project_name, folder_name, created_at
                FROM project_runs
                ORDER BY created_at DESC
                LIMIT 30
                """
            )
        ]

    return {
        "projects": rows
    }


# --------------------------------------------------
# PROJECT NAME SANITIZATION
# --------------------------------------------------

def _safe_project_slug(name: str) -> str:

    slug = re.sub(
        r"[^A-Za-z0-9_-]+",
        "-",
        name
    ).strip("-_")[:45]

    return slug or "Generated-Project"


# --------------------------------------------------
# PROJECT ZIP CREATION
# --------------------------------------------------

def _zip_project(folder: Path, zip_path: Path):

    with zipfile.ZipFile(
        zip_path,
        "w",
        zipfile.ZIP_DEFLATED
    ) as archive:

        for file in folder.rglob("*"):

            if (
                file.is_file()
                and "__pycache__" not in file.parts
                and file.suffix != ".pyc"
            ):

                archive.write(
                    file,
                    file.relative_to(folder)
                )


# --------------------------------------------------
# MULTI-AGENT WORKFLOW
# --------------------------------------------------

@app.post("/api/agents/run")
def run_agents(req: GenerateRequest):

    run_id = uuid.uuid4().hex[:12]

    folder_name = (
        f"{_safe_project_slug(req.project_name)}-{run_id}"
    )

    target = (OUT / folder_name).resolve()

    zip_path = OUT / f"{folder_name}.zip"

    try:

        result = run_multi_agent_workflow(
            project_name=req.project_name,
            description=req.description,
            output_dir=target
        )

        _zip_project(
            target,
            zip_path
        )

        architecture = result.get(
            "architecture",
            ""
        )

        # Save project memory

        with connect() as c:

            c.execute(
                """
                INSERT INTO memories(
                    id,
                    project_name,
                    requirement,
                    architecture
                )
                VALUES(?,?,?,?)
                """,
                (
                    run_id,
                    req.project_name,
                    req.description,
                    json.dumps(architecture)
                )
            )

            relations = [
                ("HAS_REQUIREMENT", req.project_name),
                (
                    "HAS_ARCHITECTURE",
                    "LangGraph-generated architecture"
                ),
                ("GENERATED", folder_name),
                (
                    "HAS_TEST_REPORT",
                    json.dumps(result.get("validation", {}))
                )
            ]

            for relation, destination in relations:

                c.execute(
                    """
                    INSERT INTO edges(
                        source,
                        relation,
                        target
                    )
                    VALUES(?,?,?)
                    """,
                    (
                        run_id,
                        relation,
                        destination
                    )
                )

            c.execute(
                """
                INSERT INTO project_runs(
                    run_id,
                    folder_name,
                    zip_name,
                    project_name
                )
                VALUES(?,?,?,?)
                """,
                (
                    run_id,
                    folder_name,
                    zip_path.name,
                    req.project_name
                )
            )

        return {
            "status": "completed",
            "run_id": run_id,
            "project_name": req.project_name,
            "model": "qwen3:4b-instruct",
            "agents": result.get("agent_log", []),
            "requirements": result.get("requirements", ""),
            "architecture": result.get("architecture", ""),
            "testing": result.get("validation", {}),
            "review": result.get("review", ""),
            "files": result.get("files", []),
            "generated_folder": f"generated_projects/{folder_name}",
            "download_url": f"/api/download/{run_id}",
            "note": (
                "Static checks were performed. "
                "Review generated source code before production use."
            )
        }

    except Exception as exc:

        if target.exists():

            shutil.rmtree(
                target,
                ignore_errors=True
            )

        if zip_path.exists():

            zip_path.unlink(
                missing_ok=True
            )

        raise HTTPException(
            status_code=500,
            detail=f"Agent workflow failed: {exc}"
        ) from exc


# --------------------------------------------------
# DOWNLOAD GENERATED PROJECT
# --------------------------------------------------

@app.get("/api/download/{run_id}")
def download_project(run_id: str):

    with connect() as c:

        row = c.execute(
            """
            SELECT zip_name, project_name
            FROM project_runs
            WHERE run_id = ?
            """,
            (run_id,)
        ).fetchone()

    if not row:

        raise HTTPException(
            status_code=404,
            detail="Project run not found."
        )

    path = OUT / row["zip_name"]

    if not path.is_file():

        raise HTTPException(
            status_code=404,
            detail="Project ZIP is missing."
        )

    return FileResponse(
        path,
        media_type="application/zip",
        filename=row["zip_name"]
    )


# --------------------------------------------------
# GENERATED PROJECT FILE LIST
# --------------------------------------------------

@app.get("/api/projects/{run_id}/files")
def project_files(run_id: str):

    with connect() as c:

        row = c.execute(
            """
            SELECT folder_name
            FROM project_runs
            WHERE run_id = ?
            """,
            (run_id,)
        ).fetchone()

    if not row:

        raise HTTPException(
            status_code=404,
            detail="Project run not found."
        )

    folder = OUT / row["folder_name"]

    if not folder.is_dir():

        raise HTTPException(
            status_code=404,
            detail="Project folder is missing."
        )

    return {
        "files": [
            {
                "path": str(
                    p.relative_to(folder)
                ).replace("\\", "/"),
                "size": p.stat().st_size
            }
            for p in folder.rglob("*")
            if p.is_file()
        ]
    }


# --------------------------------------------------
# LEGACY DETERMINISTIC GENERATION ENDPOINT
# --------------------------------------------------

@app.post("/api/generate")
def generate_legacy(req: GenerateRequest):

    run_id = uuid.uuid4().hex[:10]

    target = OUT / (
        f"{_safe_project_slug(req.project_name)}"
        f"-legacy-{run_id}"
    )

    try:

        result = run_pipeline(
            req.description,
            req.project_name,
            target
        )

        with connect() as c:

            c.execute(
                """
                INSERT INTO memories(
                    id,
                    project_name,
                    requirement,
                    architecture
                )
                VALUES(?,?,?,?)
                """,
                (
                    run_id,
                    req.project_name,
                    req.description,
                    json.dumps(result["architecture"])
                )
            )

            for relation, destination in [
                ("HAS_REQUIREMENT", req.project_name),
                ("GENERATED_LEGACY", str(target.name))
            ]:

                c.execute(
                    """
                    INSERT INTO edges(
                        source,
                        relation,
                        target
                    )
                    VALUES(?,?,?)
                    """,
                    (
                        run_id,
                        relation,
                        destination
                    )
                )

        result["run_id"] = run_id

        result["generated_folder"] = str(
            target.relative_to(ROOT)
        )

        return result

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=str(exc)
        ) from exc


# --------------------------------------------------
# APPLICATION ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        "backend.main:app",
        host="127.0.0.1",
        port=8000,
        reload=False
    )
