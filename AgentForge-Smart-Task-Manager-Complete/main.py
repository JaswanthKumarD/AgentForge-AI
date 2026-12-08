from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "tasks.db"
INDEX_PATH = BASE_DIR / "index.html"

app = FastAPI(
    title="Smart Task Manager",
    description="A complete task manager with CRUD operations and SQLite persistence.",
    version="2.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@contextmanager
def database():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

@app.on_event("startup")
def initialize_database():
    with database() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)

class TaskUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)

def serialize(row):
    task = dict(row)
    task["completed"] = bool(task["completed"])
    return task

@app.get("/", include_in_schema=False)
def home():
    if not INDEX_PATH.exists():
        raise HTTPException(500, "index.html is missing.")
    return FileResponse(INDEX_PATH)

@app.get("/api/health")
def health():
    return {"status": "ok", "database": "connected", "app": "Smart Task Manager"}

@app.get("/api/project-info")
def project_info():
    return {
        "name": "Smart Task Manager",
        "version": "2.0.0",
        "features": ["create", "read", "update", "delete", "complete", "dashboard"],
    }

@app.get("/api/tasks")
def get_tasks():
    with database() as conn:
        rows = conn.execute(
            "SELECT * FROM tasks ORDER BY completed ASC, id DESC"
        ).fetchall()
    tasks = [serialize(row) for row in rows]
    return {
        "tasks": tasks,
        "total": len(tasks),
        "completed": sum(task["completed"] for task in tasks),
        "pending": sum(not task["completed"] for task in tasks),
    }

@app.post("/api/tasks", status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate):
    title = payload.title.strip()
    if not title:
        raise HTTPException(422, "Task title cannot be empty.")
    now = datetime.now(timezone.utc).isoformat()
    with database() as conn:
        cursor = conn.execute(
            """INSERT INTO tasks(title, description, completed, created_at, updated_at)
               VALUES (?, ?, 0, ?, ?)""",
            (title, payload.description.strip(), now, now),
        )
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return serialize(row)

@app.put("/api/tasks/{task_id}")
def update_task(task_id: int, payload: TaskUpdate):
    title = payload.title.strip()
    if not title:
        raise HTTPException(422, "Task title cannot be empty.")
    now = datetime.now(timezone.utc).isoformat()
    with database() as conn:
        cursor = conn.execute(
            """UPDATE tasks SET title = ?, description = ?, updated_at = ?
               WHERE id = ?""",
            (title, payload.description.strip(), now, task_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(404, "Task not found.")
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
    return serialize(row)

@app.patch("/api/tasks/{task_id}/complete")
def toggle_task(task_id: int):
    now = datetime.now(timezone.utc).isoformat()
    with database() as conn:
        row = conn.execute(
            "SELECT completed FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Task not found.")
        new_value = 0 if row["completed"] else 1
        conn.execute(
            "UPDATE tasks SET completed = ?, updated_at = ? WHERE id = ?",
            (new_value, now, task_id),
        )
        updated = conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
    return serialize(updated)

@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int):
    with database() as conn:
        cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        if cursor.rowcount == 0:
            raise HTTPException(404, "Task not found.")
    return {"message": "Task deleted successfully.", "id": task_id}
