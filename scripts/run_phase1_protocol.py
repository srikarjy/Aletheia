"""Phase 1 interoperability check for Aletheia MCP and A2A surfaces."""

from __future__ import annotations

import asyncio
import json
import io
import os
import sys
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("OPENAI_API_KEY", "phase1-test-key")
os.environ.setdefault("ANTHROPIC_API_KEY", "phase1-test-key")
os.environ.setdefault("MOCK_RETRIEVAL", "true")

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402


async def check_mcp() -> dict:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_server"],
        cwd=ROOT,
        env=env,
    )
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            listed = await session.list_tools()
            names = sorted(tool.name for tool in listed.tools)
            result = await session.call_tool(
                "aletheia_analyze_dna_degradation",
                {"params": {"sequence": "ATGCATGC", "k": 3}},
            )
            return {
                "status": "success" if "aletheia_analyze_dna_degradation" in names and not result.isError else "error",
                "summary": "Real MCP stdio client discovered and called Aletheia.",
                "tools": names,
            }


def check_a2a() -> dict:
    from fastapi.testclient import TestClient
    from auth_helpers import mint_test_token
    from app.main import app

    with TestClient(app, headers={"Authorization": f"Bearer {mint_test_token('phase1', 'student')}"}) as client:
        card = client.get("/.well-known/agent-card.json")
        response = client.post(
            "/a2a",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "message/send",
                "params": {"message": {"metadata": {"sequence": "ATGC"}, "parts": []}},
            },
        )
    valid = card.status_code == 200 and card.json().get("url", "").endswith("/a2a") and response.json().get("result", {}).get("status", {}).get("state") == "completed"
    return {"status": "success" if valid else "error", "summary": "HTTP A2A Agent Card and message/send completed.", "card_status": card.status_code, "message_status": response.status_code}


async def main() -> dict:
    # Keep the machine-readable harness result on stdout. FastAPI/httpx and the
    # MCP SDK may emit informational logs while the protocol checks run.
    with redirect_stdout(io.StringIO()):
        checks = [await check_mcp(), check_a2a()]
    return {
        "phase": "phase-1-protocol-foundation",
        "status": "success" if all(check["status"] == "success" for check in checks) else "error",
        "summary": "Aletheia Phase 1 protocol checks completed.",
        "next_actions": ["Add a real external MCP client and independent A2A peer before remote deployment."],
        "checks": checks,
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main()), indent=2))
