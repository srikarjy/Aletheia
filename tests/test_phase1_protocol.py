import json
import subprocess
import sys


def test_phase1_protocol_script_exercises_real_mcp_stdio_and_http_a2a():
    result = subprocess.run(
        [sys.executable, "scripts/run_phase1_protocol.py"],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    assert payload["phase"] == "phase-1-protocol-foundation"
    assert payload["status"] == "success"
    assert all(check["status"] == "success" for check in payload["checks"])
