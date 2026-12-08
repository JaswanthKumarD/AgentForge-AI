
"""AgentForge AI - Hybrid LangGraph Multi-Agent Workflow."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path, PurePosixPath
from typing import TypedDict, Any

from langgraph.graph import StateGraph, START, END

from backend.llm.ollama_client import chat_with_ollama
from backend.agents.pipeline import run_pipeline as fallback_pipeline


# ==================================================
# STATE
# ==================================================

class AgentForgeState(TypedDict, total=False):
    project_name: str
    description: str
    output_dir: str
    requirements: str
    architecture: str
    development: str
    testing: str
    review: str
    files: list
    validation: dict
    agent_log: list
    status: str


# ==================================================
# COMMON HELPERS
# ==================================================

def _ask(agent: str, prompt: str, limit: int = 700) -> str:
    result = chat_with_ollama(
        prompt,
        system=(
            f"You are {agent}, an AgentForge AI software engineering agent. "
            "Give direct, practical and accurate answers. "
            "Never reveal internal reasoning. "
            "Do not claim code was executed unless it actually was."
        ),
        num_predict=limit,
    )

    if not isinstance(result, str) or not result.strip():
        raise ValueError(f"{agent} returned an empty response.")

    return result.strip()


def _record(state, name, summary):
    logs = list(state.get("agent_log", []))

    logs.append({
        "name": name,
        "status": "completed",
        "summary": summary,
    })

    return logs


def _safe_relative_path(raw: str) -> str:
    raw = str(raw).strip().replace("\\", "/")

    if not raw:
        raise ValueError("Empty generated file path.")

    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        raise ValueError(f"Absolute path rejected: {raw}")

    path = PurePosixPath(raw)

    if ".." in path.parts:
        raise ValueError(f"Unsafe path rejected: {raw}")

    blocked = {".env", ".git", ".venv", "__pycache__"}

    if any(part in blocked for part in path.parts):
        raise ValueError(f"Restricted path rejected: {raw}")

    if len(raw) > 140:
        raise ValueError("Generated file path is too long.")

    return str(path)


def _extract_json(text: str) -> dict:
    if not text:
        raise ValueError("Empty AI response.")

    text = text.strip()

    text = re.sub(
        r"^\s*```(?:json)?\s*",
        "",
        text,
        flags=re.I
    )

    text = re.sub(r"\s*```\s*$", "", text)

    try:
        result = json.loads(text)

        if isinstance(result, dict):
            return result

    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()

    for index, char in enumerate(text):
        if char == "{":
            try:
                result, _ = decoder.raw_decode(text[index:])

                if isinstance(result, dict):
                    return result

            except json.JSONDecodeError:
                continue

    raise ValueError("AI did not return valid JSON.")


# ==================================================
# REQUIREMENT AGENT
# ==================================================

def requirement_agent(state: AgentForgeState) -> dict:
    try:
        result = _ask(
            "Requirement Analysis Agent",
            f"""
Analyze this software project.

Project: {state['project_name']}

User request:
{state['description'][:1500]}

Provide concise structured Markdown containing:

1. User roles
2. Functional requirements
3. Non-functional requirements
4. Main screens
5. Database entities
6. Acceptance criteria
7. Assumptions

Use free and local technologies.
""",
            650,
        )

    except Exception as exc:
        result = (
            f"Requirements derived from user description:\n"
            f"{state['description']}\n\n"
            f"Local analysis fallback: {exc}"
        )

    return {
        "requirements": result,
        "agent_log": _record(
            state,
            "Requirement Agent",
            "Project requirements prepared."
        ),
    }


# ==================================================
# ARCHITECTURE AGENT
# ==================================================

def architecture_agent(state: AgentForgeState) -> dict:
    try:
        result = _ask(
            "Software Architecture Agent",
            f"""
Design a practical runnable web application.

Project: {state['project_name']}

Requirements:
{state['requirements'][:1800]}

Prefer:
- Python FastAPI
- SQLite
- HTML
- CSS
- JavaScript

Explain modules, API routes, database design,
frontend structure, backend structure and security.
Keep it concise and implementable.
""",
            700,
        )

    except Exception as exc:
        result = """
Local architecture:

Frontend: HTML, CSS and JavaScript
Backend: Python FastAPI
Database: SQLite
API: REST endpoints
Testing: Python AST and HTML validation

AI architecture fallback: """ + str(exc)

    return {
        "architecture": result,
        "agent_log": _record(
            state,
            "Architecture Agent",
            "Software architecture prepared."
        ),
    }


# ==================================================
# DEVELOPMENT AGENT - AI + FALLBACK
# ==================================================

def development_agent(state: AgentForgeState) -> dict:
    output_dir = Path(state["output_dir"]).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    required = {
        "main.py",
        "index.html",
        "requirements.txt",
        "README.md",
    }

    prompt = f"""
You are a professional full-stack developer.

Generate a working application.

Project:
{state['project_name']}

User request:
{state['description'][:1000]}

Requirements:
{state.get('requirements', '')[:1200]}

Architecture:
{state.get('architecture', '')[:800]}

Return ONLY valid JSON.

Exact structure:

{{
  "files": [
    {{"path":"main.py","content":"complete FastAPI source code"}},
    {{"path":"index.html","content":"complete HTML CSS JavaScript"}},
    {{"path":"requirements.txt","content":"fastapi\\nuvicorn"}},
    {{"path":"README.md","content":"setup instructions"}}
  ],
  "run_instructions":"python -m uvicorn main:app --reload"
}}

Rules:
- All four files are mandatory.
- Every file must have non-empty content.
- main.py must serve index.html.
- Implement useful functionality matching the request.
- Use SQLite when required.
- Use only free local dependencies.
- Return valid JSON, without Markdown.
"""

    ai_files = []
    ai_error = ""

    # Attempt AI generation twice.
    for attempt in range(2):
        try:
            current_prompt = prompt

            if attempt == 1:
                current_prompt += (
                    "\nIMPORTANT: Previous response was invalid. "
                    "Return all four complete files in valid JSON only."
                )

            raw = _ask(
                "Software Development Agent",
                current_prompt,
                2600,
            )

            obj = _extract_json(raw)
            generated = obj.get("files")

            if not isinstance(generated, list) or not generated:
                raise ValueError("Empty files array.")

            temporary = []

            for item in generated:
                if not isinstance(item, dict):
                    continue

                if "path" not in item or "content" not in item:
                    continue

                path = _safe_relative_path(item["path"])
                content = item["content"]

                if not isinstance(content, str) or not content.strip():
                    continue

                if len(content) > 180000:
                    raise ValueError(f"File too large: {path}")

                temporary.append({
                    "path": path,
                    "content": content,
                })

            paths = {item["path"] for item in temporary}

            if not required.issubset(paths):
                raise ValueError(
                    "Missing files: "
                    + ", ".join(sorted(required - paths))
                )

            ai_files = temporary
            break

        except Exception as exc:
            ai_error = str(exc)

    # Use deterministic local pipeline if AI generation fails.
    if not ai_files:
        result = fallback_pipeline(
            state["description"],
            state["project_name"],
            output_dir,
        )

        written = []

        # pipeline.py returns file names as strings.
        for item in result.get("files", []):
            rel = str(item)
            file_path = output_dir / rel

            written.append({
                "path": rel,
                "size": (
                    file_path.stat().st_size
                    if file_path.is_file()
                    else 0
                ),
            })

        return {
            "development": (
                "Generated using local deterministic fallback. "
                "AI generation issue: " + ai_error
            ),
            "files": written,
            "agent_log": _record(
                state,
                "Development Agent",
                "AI generation fallback used. Local starter project generated."
            ),
        }

    # Save successful AI-generated files.
    written = []

    for item in ai_files:
        rel = item["path"]
        target = (output_dir / rel).resolve()

        if output_dir not in target.parents:
            raise ValueError(f"Unsafe output path: {rel}")

        target.parent.mkdir(parents=True, exist_ok=True)

        target.write_text(
            item["content"],
            encoding="utf-8"
        )

        written.append({
            "path": rel,
            "size": len(item["content"]),
        })

    return {
        "development": "AI-generated application successfully.",
        "files": written,
        "agent_log": _record(
            state,
            "Development Agent",
            f"Generated {len(written)} AI source files."
        ),
    }


# ==================================================
# TESTING AGENT
# ==================================================

def testing_agent(state: AgentForgeState) -> dict:
    root = Path(state["output_dir"])
    checks = []

    required = [
        "main.py",
        "index.html",
        "requirements.txt",
        "README.md",
    ]

    for name in required:
        checks.append({
            "check": f"{name} exists",
            "passed": (root / name).is_file(),
        })

    py_files = list(root.rglob("*.py"))
    syntax_errors = []

    for file in py_files:
        try:
            ast.parse(
                file.read_text(encoding="utf-8")
            )

        except (SyntaxError, UnicodeDecodeError) as exc:
            syntax_errors.append({
                "file": str(file.relative_to(root)),
                "error": str(exc),
            })

    checks.append({
        "check": "Python syntax",
        "passed": bool(py_files) and not syntax_errors,
        "details": syntax_errors,
    })

    html_file = root / "index.html"
    html_valid = False

    if html_file.is_file():
        html = html_file.read_text(
            encoding="utf-8",
            errors="replace"
        )

        html_valid = (
            "<html" in html.lower()
            and "</html>" in html.lower()
        )

    checks.append({
        "check": "HTML structure",
        "passed": html_valid,
    })

    passed = sum(
        1 for item in checks
        if item["passed"]
    )

    result = {
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "note": (
            "Static checks only. "
            "Application execution was not sandbox-tested."
        ),
    }

    return {
        "validation": result,
        "testing": json.dumps(result, indent=2),
        "agent_log": _record(
            state,
            "Testing Agent",
            f"Static validation: {passed}/{len(checks)} checks passed."
        ),
    }


# ==================================================
# REVIEW AGENT
# ==================================================

def review_agent(state: AgentForgeState) -> dict:
    try:
        result = _ask(
            "Code Review and Security Agent",
            f"""
Review this generated project.

Project:
{state['project_name']}

Requirements:
{state.get('requirements', '')[:1000]}

Generated files:
{json.dumps(state.get('files', []))[:1000]}

Testing:
{state.get('testing', '')[:1000]}

Return concise Markdown with:
1. Strengths
2. Risks
3. Missing features
4. Security recommendations
5. Manual checks

Do not claim execution.
""",
            550,
        )

    except Exception as exc:
        result = (
            "Local review fallback:\n"
            "Inspect authentication, input validation, database handling, "
            "and error handling before production.\n"
            f"AI review unavailable: {exc}"
        )

    return {
        "review": result,
        "status": "completed",
        "agent_log": _record(
            state,
            "Review & Security Agent",
            "Project review completed."
        ),
    }


# ==================================================
# LANGGRAPH
# ==================================================

_graph = StateGraph(AgentForgeState)

_graph.add_node("requirements", requirement_agent)
_graph.add_node("architecture", architecture_agent)
_graph.add_node("development", development_agent)
_graph.add_node("testing", testing_agent)
_graph.add_node("review", review_agent)

_graph.add_edge(START, "requirements")
_graph.add_edge("requirements", "architecture")
_graph.add_edge("architecture", "development")
_graph.add_edge("development", "testing")
_graph.add_edge("testing", "review")
_graph.add_edge("review", END)

agentforge_graph = _graph.compile()


# ==================================================
# PUBLIC WORKFLOW
# ==================================================

def run_multi_agent_workflow(
    project_name: str,
    description: str,
    output_dir: str | Path
) -> dict[str, Any]:

    state: AgentForgeState = {
        "project_name": project_name,
        "description": description,
        "output_dir": str(output_dir),
        "agent_log": [],
        "status": "running",
    }

    result = agentforge_graph.invoke(state)

    return dict(result)
