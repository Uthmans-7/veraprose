"""Test inbound host policy in memory, without contacting providers."""

from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from veraprose.api import app

client = TestClient(app, base_url="http://localhost")


def test_rewrite_rejects_unknown_host_before_provider(monkeypatch):
    provider = Mock(return_value=("Sample.", "test"))
    monkeypatch.setattr("veraprose.pipeline.call_llm", provider)
    response = client.post(
        "/api/rewrite",
        headers={"Host": "other.invalid:8000", "Origin": "http://other.invalid:8000"},
        json={"text": "Sample.", "provider": "openai", "max_repair_passes": 0},
    )
    provider.assert_not_called()
    assert response.status_code == 400


@pytest.mark.parametrize("host", ["localhost", "LOCALHOST:12345", "127.0.0.1:80"])
def test_loopback(host):
    assert client.get("/api/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize(
    "host", ["localhost.invalid", "testserver", "localhost:abc", "127.0.0.1:65536"]
)
def test_exact_hosts_only(monkeypatch, host):
    monkeypatch.setenv("VERAPROSE_ALLOWED_HOSTS", "*, *.invalid")
    assert client.get("/api/health", headers={"Host": host}).status_code == 400


def test_extra_hosts(monkeypatch):
    monkeypatch.setenv("VERAPROSE_ALLOWED_HOSTS", " studio.lan, 192.168.1.8 ")
    for host in ["studio.lan:9000", "192.168.1.8"]:
        assert client.get("/api/health", headers={"Host": host}).status_code == 200
    assert client.get("/api/health", headers={"Host": "unknown.lan"}).status_code == 400
