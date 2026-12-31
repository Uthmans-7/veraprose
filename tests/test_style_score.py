import json

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from veraprose.api import app
from veraprose.cli import app as cli
from veraprose.mcp_server import TOOLS, dispatch_tool


def test_style_score_contract():
    client = TestClient(app, base_url="http://localhost")
    text = "It rained today."
    args = ["audit", "--text", text]
    runner = CliRunner()
    report = client.post("/api/audit", json={"text": text}).json()
    assert set(report) == {
        "overall_risk_score", "risk_band", "metrics", "flagged_spans",
        "window_scores", "recommendations", "watermark_report", "neural_signals",
    }
    assert "risk_score" in report["window_scores"][0]
    assert json.loads(runner.invoke(cli, [*args, "--json"]).stdout) == report
    assert dispatch_tool("audit_prose", {"text": text}) == report
    for surface in (
        runner.invoke(cli, args).stdout,
        client.get("/").text,
        client.get("/openapi.json").text,
        next(tool["description"] for tool in TOOLS if tool["name"] == "audit_prose"),
    ):
        assert "Style pattern score" in surface
        assert "does not predict Turnitin or any other AI detector" in surface
