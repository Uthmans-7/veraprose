"""Integration tests for the VeraProse FastAPI server and Web Studio."""

from fastapi.testclient import TestClient

from veraprose.api import app

client = TestClient(app, base_url="http://localhost")


def test_studio_ui_and_health() -> None:
    ui_res = client.get("/")
    assert ui_res.status_code == 200
    assert "VeraProse Studio" in ui_res.text

    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"


def test_providers_endpoint() -> None:
    res = client.get("/api/providers")
    assert res.status_code == 200
    ids = {p["id"] for p in res.json()["providers"]}
    assert {"local-clean", "ollama", "openai", "anthropic", "gemini"} <= ids


def test_audit_facts_voice_and_rewrite_endpoints() -> None:
    sample = (
        "In today's fast-paced world, it is important to note that solar adoption grew "
        "by an estimated 27.4% in 2025 [3]. Furthermore, the grid utilizes battery storage."
    )

    audit_res = client.post("/api/audit", json={"text": sample})
    assert audit_res.status_code == 200
    assert audit_res.json()["overall_risk_score"] > 35.0

    facts_res = client.post("/api/facts", json={"text": sample})
    assert facts_res.status_code == 200
    assert facts_res.json()["counts"].get("percentage") == 1

    voice_res = client.post(
        "/api/voice",
        json={
            "name": "test-voice",
            "samples": ["Short sentences work well. Keep facts intact."],
        },
    )
    assert voice_res.status_code == 200
    assert voice_res.json()["name"] == "test-voice"

    rewrite_res = client.post(
        "/api/rewrite",
        json={"text": sample, "provider": "local-clean", "mode": "balanced"},
    )
    assert rewrite_res.status_code == 200
    body = rewrite_res.json()
    # Local Clean only trims filler, so the claims are unchanged (0.3.2).
    assert body["fact_audit"]["decision"] == "clear"
    assert (
        body["audit_after"]["overall_risk_score"]
        < body["audit_before"]["overall_risk_score"]
    )


def test_studio_script_controls_are_present():
    import re

    html = client.get("/").text
    controls = set(re.findall(r'\$\("([^"]+)"\)', html))
    assert "preserveMarkup" in controls
    assert controls <= set(re.findall(r'id="([^"]+)"', html))


def test_ollama_host_and_explicit_override(monkeypatch):
    import httpx

    from veraprose.providers import call_llm

    urls = []

    def respond(self, request):
        urls.append(str(request.url))
        return httpx.Response(200, json={"message": {"content": "Done"}})

    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setenv("OLLAMA_HOST", "http://ollama:11434/")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    for override in (None, "http://localhost:9999"):
        call_llm(provider="ollama", system_prompt="", user_prompt="", base_url=override)
    assert urls == ["http://ollama:11434/api/chat", "http://localhost:9999/api/chat"]
