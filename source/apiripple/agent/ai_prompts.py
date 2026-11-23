"""MCP prompt templates mirroring in-app AI tasks (no LLM calls)."""

from __future__ import annotations

from typing import Any

from apiripple.ai.prompts import list_tasks, system_prompt


def prompt_catalog() -> list[dict[str, Any]]:
    tasks = list_tasks()
    return [
        {
            "name": task_id.replace(".", "_"),
            "description": f"System instructions for APIRipple task {task_id}",
            "arguments": _arguments_for(task_id),
        }
        for task_id in tasks
    ]


def _arguments_for(task_id: str) -> list[dict[str, Any]]:
    if task_id == "brief.draft":
        return [
            {
                "name": "change_ids",
                "description": "Comma-separated change row ids",
                "required": True,
            },
            {"name": "title", "description": "Brief title", "required": False},
        ]
    if task_id == "change.explain":
        return [{"name": "change_id", "description": "Change row id", "required": True}]
    if task_id == "vault.ask":
        return [{"name": "question", "description": "Question for the vault", "required": True}]
    return []


def render_prompt(name: str, arguments: dict[str, Any]) -> dict[str, str]:
    task_id = name.replace("_", ".", 1) if "." not in name else name
    if task_id not in list_tasks():
        raise ValueError(f"Unknown prompt: {name}")
    system = system_prompt(task_id)
    user = _build_user(task_id, arguments)
    return {"task_id": task_id, "system": system, "user": user}


def _build_user(task_id: str, arguments: dict[str, Any]) -> str:
    if task_id == "brief.draft":
        ids = str(arguments.get("change_ids") or "").strip()
        title = str(arguments.get("title") or "Change brief").strip()
        return (
            f"Title: {title}\nChange ids: {ids}\n\n"
            "Use MCP tools list_changes, diff_document, and get_document to gather evidence, "
            "then draft the brief in Markdown."
        )
    if task_id == "change.explain":
        cid = arguments.get("change_id")
        return (
            f"Change id: {cid}\n\n"
            "Use MCP tools list_changes and diff_document for this id, then explain the change."
        )
    if task_id == "vault.ask":
        question = str(arguments.get("question") or "").strip()
        return f"Question: {question}\n\nUse MCP search_docs and get_document to answer."
    return ""
