import asyncio

from app.a2a import JSONRPCRequest, a2a_jsonrpc, agent_card
from app.auth import Principal, Role
from app.mcp_server import mcp


def test_mcp_lists_and_executes_auditable_tools():
    async def check():
        tools = await mcp.list_tools()
        names = {tool.name for tool in tools}
        assert "aletheia_analyze_dna_degradation" in names
        assert "aletheia_audit_learning_response" in names
        result = await mcp.call_tool("aletheia_analyze_dna_degradation", {"params": {"sequence": "ATGC", "k": 1}})
        assert result
    asyncio.run(check())


def test_a2a_learning_audit_task():
    async def check():
        principal = Principal(sub="learning-a2a", role=Role.student)
        response = await a2a_jsonrpc(
            JSONRPCRequest(jsonrpc="2.0", id=3, method="message/send", params={"message": {"metadata": {
                "operation": "learning_coach_audit",
                "question": "Why does temperature affect reaction rate?",
                "student_attempt": "Higher temperature increases effective collisions.",
                "course_context": "Collision theory explains molecular motion and effective collisions.",
                "learning_objective": "Explain collision theory.",
            }, "parts": []}}),
            principal,
        )
        assert response["result"]["status"]["state"] == "completed"
    asyncio.run(check())


def test_agent_card_and_a2a_task_lifecycle():
    card = agent_card()
    assert card["url"].endswith("/a2a")
    assert card["skills"][0]["id"] == "dna-degradation-audit"

    async def check():
        principal = Principal(sub="test-a2a", role=Role.student)
        response = await a2a_jsonrpc(
            JSONRPCRequest(jsonrpc="2.0", id=1, method="message/send", params={"message": {"metadata": {"sequence": "ATGC"}, "parts": []}}),
            principal,
        )
        assert response["result"]["status"]["state"] == "completed"
        task_id = response["result"]["id"]
        fetched = await a2a_jsonrpc(
            JSONRPCRequest(jsonrpc="2.0", id=2, method="tasks/get", params={"id": task_id}),
            principal,
        )
        assert fetched["result"]["id"] == task_id
    asyncio.run(check())
