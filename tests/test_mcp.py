"""Tests for the VeraProse stdio MCP JSON-RPC 2.0 server."""

import json

from veraprose.mcp_server import handle_rpc_message


def test_mcp_initialize_and_tools_list() -> None:
    init_resp = handle_rpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "veraprose-mcp"

    # Notification returns None
    assert handle_rpc_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    list_resp = handle_rpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp is not None
    tool_names = {t["name"] for t in list_resp["result"]["tools"]}
    assert tool_names == {
        "audit_prose",
        "extract_facts",
        "verify_facts",
        "build_voice_profile",
        "naturalize_prose",
    }


def test_mcp_tool_calls_execute_end_to_end() -> None:
    audit_resp = handle_rpc_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "audit_prose",
                "arguments": {"text": "In today's fast-paced digital world, it is important to note that AI works."},
            },
        }
    )
    assert audit_resp is not None
    assert audit_resp["result"]["isError"] is False
    parsed = json.loads(audit_resp["result"]["content"][0]["text"])
    assert parsed["overall_risk_score"] > 30.0

    nat_resp = handle_rpc_message(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "naturalize_prose",
                "arguments": {
                    "text": "Furthermore, this pipeline utilizes `fast_hash` to save 22% latency.",
                    "provider": "local-clean",
                },
            },
        }
    )
    assert nat_resp is not None
    assert nat_resp["result"]["isError"] is False
    nat_data = json.loads(nat_resp["result"]["content"][0]["text"])
    assert "`fast_hash`" in nat_data["rewritten"]
    # "Furthermore," -> "Also," and utilizes -> uses keep the claim (0.3.2).
    assert nat_data["fact_audit"]["decision"] == "clear"
