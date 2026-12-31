"""Zero-dependency Model Context Protocol (MCP) stdio server for VeraProse.

Exposes VeraProse tools (`audit_prose`, `extract_facts`, `verify_facts`,
`build_voice_profile`, `naturalize_prose`) over JSON-RPC 2.0 stdio for
Claude Code, Cursor, Codex, Windsurf, and other MCP-compatible agents.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from veraprose import __version__
from veraprose.analyzer import audit_text
from veraprose.fact_guard import extract_facts, verify_facts
from veraprose.models import RewriteRequest
from veraprose.pipeline import run_pipeline
from veraprose.voice import build_voice_profile, load_voice_profile, save_voice_profile

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "audit_prose",
        "description": (
            "Audit text locally for AI writing patterns, burstiness (sentence-length variation), "
            "readability, sliding windows, and hidden Unicode/homoglyph watermarks. "
            "The Style pattern score summarizes local patterns. It does not predict Turnitin or any other AI detector."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Prose to audit."},
                "include_neural": {
                    "type": "boolean",
                    "description": "Attempt optional Binoculars/Fast-DetectGPT neural scoring if veraprose[ml] is installed.",
                    "default": False,
                },
            },
            "required": ["text"],
        },
    },
    {
        "name": "extract_facts",
        "description": (
            "Extract deterministic factual anchors (numbers, percentages, currencies, dates, "
            "citations, quotes, URLs, and epistemic qualifiers) prior to editing."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Source prose."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "verify_facts",
        "description": (
            "Compare drafts. Only clear sets passed=true. The anchor_match_score "
            "measures source anchor retention only."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "original": {"type": "string", "description": "Original source prose."},
                "rewritten": {"type": "string", "description": "Candidate rewritten prose."},
            },
            "required": ["original", "rewritten"],
        },
    },
    {
        "name": "build_voice_profile",
        "description": (
            "Extract a reusable stylometric author voice profile from 1+ writing samples "
            "and optionally persist it locally."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Profile name (e.g., 'academic', 'blog')."},
                "samples": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "One or more passages written in the user's real voice.",
                },
                "save": {"type": "boolean", "default": False},
            },
            "required": ["name", "samples"],
        },
    },
    {
        "name": "naturalize_prose",
        "description": (
            "Run the VeraProse 3-pass structure-first, markup-safe, fact-locked pipeline "
            "using offline local-clean, local Ollama, or a BYOK provider."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Draft prose (plain text, Markdown, or LaTeX)."},
                "provider": {
                    "type": "string",
                    "default": "local-clean",
                    "description": "Provider ID: local-clean, ollama, openai, anthropic, gemini, groq, openrouter.",
                },
                "model": {"type": "string", "description": "Optional model override."},
                "mode": {
                    "type": "string",
                    "enum": ["balanced", "structural", "academic", "casual", "minimal"],
                    "default": "balanced",
                },
                "voice_name": {"type": "string", "description": "Optional saved voice profile name."},
                "voice_samples": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional inline author voice samples.",
                },
                "preserve_markup": {"type": "boolean", "default": True},
            },
            "required": ["text"],
        },
    },
]


def dispatch_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute a named MCP tool and return structured JSON payload."""
    if name == "audit_prose":
        report = audit_text(
            arguments["text"],
            include_neural=bool(arguments.get("include_neural", False)),
        )
        return report.model_dump()

    if name == "extract_facts":
        return extract_facts(arguments["text"]).model_dump()

    if name == "verify_facts":
        return verify_facts(arguments["original"], arguments["rewritten"]).model_dump()

    if name == "build_voice_profile":
        profile = build_voice_profile(arguments["name"], arguments["samples"])
        if arguments.get("save"):
            save_voice_profile(profile)
        return profile.model_dump()

    if name == "naturalize_prose":
        voice_profile = (
            load_voice_profile(arguments["voice_name"])
            if arguments.get("voice_name")
            else None
        )
        req = RewriteRequest(
            text=arguments["text"],
            provider=arguments.get("provider", "local-clean"),
            model=arguments.get("model"),
            mode=arguments.get("mode", "balanced"),
            voice_profile=voice_profile,
            voice_samples=arguments.get("voice_samples") or [],
            preserve_markup=bool(arguments.get("preserve_markup", True)),
        )
        return run_pipeline(req).model_dump()

    raise KeyError(f"Unknown MCP tool: {name}")


def handle_rpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 MCP message and return a response dict (or None for notifications)."""
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications have no id and expect no reply
    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "veraprose-mcp", "version": __version__},
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        try:
            payload = dispatch_tool(tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {"type": "text", "text": json.dumps(payload, indent=2)}
                    ],
                    "isError": False,
                },
            }
        except Exception as exc:  # noqa: BLE001 - isolate failures at the RPC boundary
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    if req_id is None:
        return None

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> None:
    """Run the VeraProse MCP server over newline-delimited JSON-RPC stdio."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        response = handle_rpc_message(msg)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
