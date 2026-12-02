"""Minimal A2A JSON-RPC surface for Aletheia.

The implementation keeps the A2A transport thin and delegates scientific work
to the same typed functions used by MCP and FastAPI. It supports Agent Card
discovery, message/send, and tasks/get for deterministic first-slice tasks.
"""

import os
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.auth import Principal, require_user
from app.dna_degradation import analyze_sequence
from app.learning_auditor import audit_learning_response


router = APIRouter(tags=["a2a"])
_tasks: dict[str, dict] = {}


def agent_card() -> dict:
    base_url = os.environ.get("ALETHEIA_PUBLIC_URL", "http://localhost:8000").rstrip("/")
    return {
        "name": "Aletheia",
        "description": "Evidence-conscious scientific AI for auditable biological reasoning.",
        "version": "0.1.0",
        "protocolVersion": "0.3.0",
        "url": f"{base_url}/a2a",
        "preferredTransport": "JSONRPC",
        "capabilities": {"streaming": False, "pushNotifications": False},
        "skills": [
            {"id": "dna-degradation-audit", "name": "DNA degradation audit", "description": "Audit representation loss from ATGC through transformer stages.", "tags": ["DNA", "transformer", "provenance"]},
        ],
        "authentication": {"schemes": ["Bearer"]},
    }


class JSONRPCRequest(BaseModel):
    model_config = ConfigDict(extra="allow")
    jsonrpc: str = Field("2.0")
    id: str | int | None = None
    method: str
    params: dict = Field(default_factory=dict)


def _error(request_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _extract_text(params: dict) -> str:
    message = params.get("message") or {}
    parts = message.get("parts") or []
    for part in parts:
        if part.get("kind") in {"text", None} and isinstance(part.get("text"), str):
            return part["text"].strip()
    return ""


@router.get("/.well-known/agent-card.json", include_in_schema=False)
async def get_agent_card() -> dict:
    return agent_card()


@router.post("/a2a")
async def a2a_jsonrpc(request: JSONRPCRequest, principal: Principal = Depends(require_user)) -> dict:
    if request.jsonrpc != "2.0":
        return _error(request.id, -32600, "jsonrpc must be '2.0'")

    if request.method == "tasks/get":
        task_id = request.params.get("id")
        task = _tasks.get(task_id)
        if task is None or task.get("owner") != principal.sub:
            return _error(request.id, -32004, "task not found")
        return {"jsonrpc": "2.0", "id": request.id, "result": task["task"]}

    if request.method != "message/send":
        return _error(request.id, -32601, "method not supported; use message/send or tasks/get")

    message = _extract_text(request.params)
    metadata = (request.params.get("message") or {}).get("metadata") or {}
    sequence = metadata.get("sequence")
    if metadata.get("operation") == "learning_coach_audit":
        try:
            result = audit_learning_response(
                question=str(metadata.get("question", "")),
                student_attempt=str(metadata.get("student_attempt", "")),
                course_context=str(metadata.get("course_context", "")),
                learning_objective=str(metadata.get("learning_objective", "")),
                reference_answer=metadata.get("reference_answer"),
            )
        except ValueError as exc:
            return _error(request.id, -32602, str(exc))
        task_id = str(uuid4())
        task = {
            "id": task_id,
            "status": {"state": "completed"},
            "artifacts": [{"name": "learning-response-audit", "parts": [{"kind": "data", "data": result}]}],
            "history": [{"role": "agent", "parts": [{"kind": "text", "text": "Learning response audit completed."}]}],
        }
        _tasks[task_id] = {"owner": principal.sub, "task": task}
        return {"jsonrpc": "2.0", "id": request.id, "result": task}
    if not sequence and message.lower().startswith("analyze dna "):
        sequence = message[len("analyze dna ") :].strip()
    if not isinstance(sequence, str) or not sequence:
        return _error(request.id, -32602, "provide message.metadata.sequence or text 'analyze dna ATGC'")

    try:
        result = analyze_sequence(sequence)
    except ValueError as exc:
        return _error(request.id, -32602, str(exc))

    task_id = str(uuid4())
    task = {
        "id": task_id,
        "status": {"state": "completed"},
        "artifacts": [{"name": "dna-degradation-audit", "parts": [{"kind": "data", "data": result}]}],
        "history": [{"role": "agent", "parts": [{"kind": "text", "text": "DNA representation audit completed."}]}],
    }
    _tasks[task_id] = {"owner": principal.sub, "task": task}
    return {"jsonrpc": "2.0", "id": request.id, "result": task}
