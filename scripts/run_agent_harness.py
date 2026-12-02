"""Exercise Aletheia's MCP and A2A surfaces without an LLM or external writes."""

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.a2a import a2a_jsonrpc
from app.a2a import JSONRPCRequest
from app.auth import Principal, Role
from app.mcp_server import mcp


async def run() -> dict:
    checks = []
    tools = await mcp.list_tools()
    tool_names = sorted(tool.name for tool in tools)
    checks.append({"name": "mcp_tool_discovery", "status": "success" if tool_names else "error", "summary": f"Discovered {len(tool_names)} MCP tools", "artifacts": tool_names})

    mcp_result = await mcp.call_tool("aletheia_analyze_dna_degradation", {"params": {"sequence": "ATGCATGC", "k": 3}})
    checks.append({"name": "mcp_tool_execution", "status": "success" if mcp_result else "error", "summary": "MCP DNA audit returned a result", "artifacts": []})

    learning_result = await mcp.call_tool("aletheia_audit_learning_response", {"params": {
        "question": "Why does temperature affect reaction rate?",
        "student_attempt": "Higher temperature increases effective collisions.",
        "course_context": "Collision theory explains molecular motion and effective collisions.",
        "learning_objective": "Explain collision theory.",
    }})
    checks.append({"name": "mcp_learning_audit", "status": "success" if learning_result else "error", "summary": "MCP learning-response audit returned a result", "artifacts": []})

    principal = Principal(sub="harness", role=Role.admin)
    a2a_result = await a2a_jsonrpc(
        JSONRPCRequest(jsonrpc="2.0", id=1, method="message/send", params={"message": {"metadata": {"sequence": "ATGC"}, "parts": []}}),
        principal,
    )
    checks.append({"name": "a2a_message_send", "status": "success" if "result" in a2a_result else "error", "summary": "A2A message/send completed", "artifacts": [a2a_result.get("result", {}).get("id")]})

    invalid_result = await a2a_jsonrpc(
        JSONRPCRequest(jsonrpc="2.0", id=2, method="message/send", params={"message": {"metadata": {"sequence": "ATGX"}, "parts": []}}),
        principal,
    )
    checks.append({"name": "a2a_invalid_input", "status": "success" if "error" in invalid_result else "error", "summary": "A2A invalid DNA input failed closed", "artifacts": []})
    return {"status": "success" if all(check["status"] == "success" for check in checks) else "error", "summary": "Aletheia MCP/A2A harness completed", "next_actions": ["Run against a real MCP client and a real A2A peer."] , "checks": checks}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))
