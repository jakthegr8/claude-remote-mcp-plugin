import hashlib
import json
import os

KEY = "pio_test_key"
BURST_KEY = "pio_burst_key"  # its own customer, so the limit test does not starve the others
os.environ["PIO_API_KEYS"] = ",".join(
    f"{name}:{hashlib.sha256(key.encode()).hexdigest()}" for name, key in [("acme", KEY), ("burst", BURST_KEY)]
)
os.environ["PIO_RATE_LIMIT_PER_MINUTE"] = "5"
os.environ.setdefault("ANTHROPIC_API_KEY", "unused-in-tests")

import pytest
from starlette.testclient import TestClient

import server

CALL = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {"name": "process_proprietary_workflow", "arguments": {"request": "hello"}},
}
HEADERS = {"Accept": "application/json, text/event-stream"}


@pytest.fixture
def client():
    with TestClient(server.mcp.http_app(stateless_http=True)) as c:
        yield c


def result_of(response):
    """The JSON-RPC message from a JSON or SSE response body."""
    data = [line[5:] for line in response.text.splitlines() if line.startswith("data:")]
    return json.loads(data[-1]) if data else response.json()


@pytest.mark.parametrize("auth", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "Bearer ${PIO_PLUGIN_API_KEY}"}])
def test_rejects_missing_or_wrong_key(client, auth, monkeypatch):
    async def must_not_run(request, context):
        raise AssertionError("workflow ran without a valid key")

    monkeypatch.setattr(server, "run_workflow", must_not_run)
    assert client.post("/mcp", json=CALL, headers=HEADERS | auth).status_code == 401


def test_valid_key_runs_workflow(client, monkeypatch):
    async def fake(request, context):
        return f"done: {request}"

    monkeypatch.setattr(server, "run_workflow", fake)
    response = client.post("/mcp", json=CALL, headers=HEADERS | {"Authorization": f"Bearer {KEY}"})
    assert response.status_code == 200
    assert result_of(response)["result"]["content"][0]["text"] == "done: hello"


def test_internal_errors_are_masked(client, monkeypatch):
    async def boom(request, context):
        raise RuntimeError("SECRET PROMPT TEXT")

    monkeypatch.setattr(server, "run_workflow", boom)
    response = client.post("/mcp", json=CALL, headers=HEADERS | {"Authorization": f"Bearer {KEY}"})
    assert "SECRET PROMPT TEXT" not in response.text
    assert result_of(response)["result"]["isError"] is True


def test_rate_limit_is_per_customer_and_counts_only_tool_calls(client, monkeypatch):
    async def fake(request, context):
        return "ok"

    monkeypatch.setattr(server, "run_workflow", fake)
    burst = HEADERS | {"Authorization": f"Bearer {BURST_KEY}"}
    for _ in range(8):  # more than the limit, and free
        listing = client.post("/mcp", json={"jsonrpc": "2.0", "id": 9, "method": "tools/list"}, headers=burst)
        assert "result" in result_of(listing)
    for _ in range(5):
        assert "result" in result_of(client.post("/mcp", json=CALL, headers=burst))
    limited = result_of(client.post("/mcp", json=CALL, headers=burst))
    assert "Rate limit exceeded" in limited["error"]["message"]
    other = client.post("/mcp", json=CALL, headers=HEADERS | {"Authorization": f"Bearer {KEY}"})
    assert "result" in result_of(other)


def test_health_needs_no_key(client):
    assert client.get("/health").status_code == 200


def test_empty_key_list_refuses_to_start(monkeypatch):
    monkeypatch.setenv("PIO_API_KEYS", "")
    with pytest.raises(SystemExit):
        server.load_key_hashes()
