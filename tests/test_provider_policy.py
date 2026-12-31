"""Provider policy checks with synthetic configuration and in-memory HTTP only."""

import httpx
import pytest
from fastapi.testclient import TestClient

from veraprose.api import app
from veraprose.providers import PROVIDERS, call_llm

client = TestClient(app, base_url="http://localhost")
DUMMY = "test-only-placeholder"


@pytest.fixture
def requests(monkeypatch):
    captured = []
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")

    def respond(self, request):
        captured.append(request)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "Sample."}}],
                "content": [{"type": "text", "text": "Sample."}],
                "candidates": [{"content": {"parts": [{"text": "Sample."}]}}],
            },
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    for spec in PROVIDERS.values():
        if spec.env_var:
            monkeypatch.setenv(spec.env_var, DUMMY)
    return captured


def rewrite(**options):
    return client.post(
        "/api/rewrite", json={"text": "Sample.", "max_repair_passes": 0, **options}
    )


@pytest.mark.parametrize("provider", [s.id for s in PROVIDERS.values() if s.env_var])
def test_custom_destination_never_inherits_server_configuration(requests, provider):
    response = rewrite(provider=provider, base_url="https://example.invalid/v1")
    if PROVIDERS[provider].local:
        assert response.status_code == 200
        assert "authorization" not in requests[0].headers
    else:
        assert response.status_code == 400
        assert not requests


def test_explicit_custom_key(requests):
    assert (
        rewrite(
            provider="openai",
            base_url="https://example.invalid",
            api_key="explicit-placeholder",
        ).status_code
        == 200
    )
    assert requests[0].headers["authorization"] == "Bearer explicit-placeholder"


def test_default_gemini_header(requests):
    assert rewrite(provider="gemini").status_code == 200
    assert not requests[0].url.query
    assert requests[0].headers["x-goog-api-key"] == DUMMY


@pytest.mark.parametrize(
    "origin",
    ["http://localhost:8000", "http://127.0.0.1:8000", "https://example.invalid"],
)
def test_studio_origins(origin):
    response = client.options(
        "/api/rewrite",
        headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
    )
    assert response.headers.get("access-control-allow-origin") == (
        origin if origin.startswith("http:") else None
    )


@pytest.mark.parametrize("error", [ValueError, RuntimeError])
def test_api_error_is_generic(monkeypatch, error):
    def fail(*args, **kwargs):
        raise error(DUMMY)

    monkeypatch.setattr("veraprose.api.run_pipeline", fail)
    response = rewrite(provider="gemini", api_key=DUMMY)
    assert response.status_code in {400, 502}
    assert DUMMY not in response.text


def test_adapter_error_is_generic(requests, monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ConnectError(DUMMY)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", fail)
    with pytest.raises((RuntimeError, httpx.HTTPError)) as exc:
        call_llm(provider="gemini", system_prompt="", user_prompt="")
    assert DUMMY not in str(exc.value)


def test_validation_does_not_echo_payload():
    response = rewrite(provider="openai", api_key={"invalid": DUMMY})
    assert response.status_code == 422
    assert DUMMY not in response.text
