import asyncio
import hashlib
import json
import logging
import os
import time

KEY = "pio_test_key"
BURST_KEY = "pio_burst_key"  # its own customer, so the limit tests do not starve the others
os.environ["PIO_API_KEYS"] = ",".join(
    f"{name}:{hashlib.sha256(key.encode()).hexdigest()}" for name, key in [("acme", KEY), ("burst", BURST_KEY)]
)
os.environ["PIO_RATE_LIMIT_PER_MINUTE"] = "5"
os.environ.setdefault("ANTHROPIC_API_KEY", "unused-in-tests")
os.environ.pop("PIO_API_KEYS_FILE", None)
os.environ.pop("REDIS_URL", None)

import pytest
from starlette.testclient import TestClient

import server
from counters import MemoryCounters
from workflow import Result

CALL = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {"name": "process_proprietary_workflow", "arguments": {"request": "hello"}},
}
HEADERS = {"Accept": "application/json, text/event-stream"}
ACME = HEADERS | {"Authorization": f"Bearer {KEY}"}
BURST = HEADERS | {"Authorization": f"Bearer {BURST_KEY}"}


@pytest.fixture
def client():
    with TestClient(server.mcp.http_app(stateless_http=True)) as c:
        yield c


@pytest.fixture(autouse=True)
def fresh_counters(monkeypatch):
    monkeypatch.setattr(server, "counters", MemoryCounters())
    # A fixed clock, so no test straddles the end of a minute or a day.
    monkeypatch.setattr(time, "time", lambda: 1_800_000_000.0)


def workflow(text="ok", tokens=(10, 5), declined=False):
    """A stand-in for run_workflow: fixed answer, fixed token counts."""

    async def run(request, context, on_progress=None):
        return Result(text.format(request=request), declined, *tokens, "test-model")

    return run


def messages_of(response):
    """Every JSON-RPC message in a JSON or SSE response body."""
    data = [line[5:] for line in response.text.splitlines() if line.startswith("data:")]
    return [json.loads(d) for d in data] if data else [response.json()]


def result_of(response):
    return messages_of(response)[-1]


def error_of(response):
    """The text of a failed tool call."""
    result = result_of(response)["result"]
    assert result["isError"] is True
    return result["content"][0]["text"]


@pytest.mark.parametrize("auth", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "Bearer ${PIO_PLUGIN_API_KEY}"}])
def test_rejects_missing_or_wrong_key(client, auth, monkeypatch):
    async def must_not_run(request, context, on_progress=None):
        raise AssertionError("workflow ran without a valid key")

    monkeypatch.setattr(server, "run_workflow", must_not_run)
    assert client.post("/mcp", json=CALL, headers=HEADERS | auth).status_code == 401


def test_valid_key_runs_workflow(client, monkeypatch):
    monkeypatch.setattr(server, "run_workflow", workflow("done: {request}"))
    response = client.post("/mcp", json=CALL, headers=ACME)
    assert response.status_code == 200
    assert result_of(response)["result"]["content"][0]["text"] == "done: hello"


def test_internal_errors_are_masked(client, monkeypatch):
    async def boom(request, context, on_progress=None):
        raise RuntimeError("SECRET PROMPT TEXT")

    monkeypatch.setattr(server, "run_workflow", boom)
    response = client.post("/mcp", json=CALL, headers=ACME)
    assert "SECRET PROMPT TEXT" not in response.text
    assert result_of(response)["result"]["isError"] is True


def test_rate_limit_is_per_customer_and_counts_only_tool_calls(client, monkeypatch):
    monkeypatch.setattr(server, "run_workflow", workflow())
    for _ in range(8):  # more than the limit, and free
        listing = client.post("/mcp", json={"jsonrpc": "2.0", "id": 9, "method": "tools/list"}, headers=BURST)
        assert "result" in result_of(listing)
    for _ in range(5):
        assert result_of(client.post("/mcp", json=CALL, headers=BURST))["result"]["isError"] is False
    assert "Rate limit exceeded" in error_of(client.post("/mcp", json=CALL, headers=BURST))
    assert result_of(client.post("/mcp", json=CALL, headers=ACME))["result"]["isError"] is False


def test_daily_token_budget_is_per_customer(client, monkeypatch):
    monkeypatch.setattr(server, "DAILY_TOKEN_BUDGET", 1000)
    monkeypatch.setattr(server, "run_workflow", workflow(tokens=(500, 100)))
    for _ in range(2):  # 600, then 1200: the check runs before the call
        assert result_of(client.post("/mcp", json=CALL, headers=BURST))["result"]["isError"] is False
    assert "Daily usage limit reached" in error_of(client.post("/mcp", json=CALL, headers=BURST))
    assert result_of(client.post("/mcp", json=CALL, headers=ACME))["result"]["isError"] is False


def test_broken_counter_store_refuses_calls_without_naming_the_store(client, monkeypatch):
    class Down:
        async def add(self, key, amount, ttl):
            raise ConnectionError("cannot reach redis://10.0.0.5:6379")

    async def must_not_run(request, context, on_progress=None):
        raise AssertionError("workflow ran without a limit check")

    monkeypatch.setattr(server, "counters", Down())
    monkeypatch.setattr(server, "run_workflow", must_not_run)
    response = client.post("/mcp", json=CALL, headers=ACME)
    assert "busy" in error_of(response)
    assert "10.0.0.5" not in response.text


def test_declined_answer_is_an_error_and_still_counts_tokens(client, monkeypatch):
    monkeypatch.setattr(server, "DAILY_TOKEN_BUDGET", 600)
    monkeypatch.setattr(server, "run_workflow", workflow(text="", tokens=(500, 100), declined=True))
    assert error_of(client.post("/mcp", json=CALL, headers=ACME)) == "The request was declined."
    assert "Daily usage limit reached" in error_of(client.post("/mcp", json=CALL, headers=ACME))


def tokens_counted(customer):
    return asyncio.run(server.counters.add(server._tokens_key(customer), 0, ttl=60))


ESTIMATE = len("hello") // 3 + server.MAX_TOKENS  # what the CALL above reserves


def test_running_call_is_held_against_the_budget_then_settled(client, monkeypatch):
    during = []

    async def peek(request, context, on_progress=None):
        during.append(await server.counters.add(server._tokens_key("acme"), 0, ttl=60))
        return Result("ok", False, 500, 100, "test-model")

    monkeypatch.setattr(server, "run_workflow", peek)
    client.post("/mcp", json=CALL, headers=ACME)
    assert during == [ESTIMATE]
    assert tokens_counted("acme") == 600


def test_slow_workflow_times_out_and_is_charged_the_estimate(client, monkeypatch):
    async def slow(request, context, on_progress=None):
        await asyncio.sleep(5)

    monkeypatch.setattr(server, "WORKFLOW_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(server, "run_workflow", slow)
    assert "took too long" in error_of(client.post("/mcp", json=CALL, headers=ACME))
    assert tokens_counted("acme") == ESTIMATE


def test_busy_model_api_costs_the_customer_nothing(client, monkeypatch):
    async def busy(request, context, on_progress=None):
        raise server.ToolError(server.BUSY)

    monkeypatch.setattr(server, "run_workflow", busy)
    assert "busy" in error_of(client.post("/mcp", json=CALL, headers=ACME))
    assert tokens_counted("acme") == 0


def test_progress_is_reported_when_the_client_asks_for_it(client, monkeypatch):
    async def busy(request, context, on_progress=None):
        await on_progress()
        return Result("ok", False, 1, 1, "test-model")

    monkeypatch.setattr(server, "run_workflow", busy)
    call = CALL | {"params": CALL["params"] | {"_meta": {"progressToken": "p1"}}}
    methods = [m.get("method") for m in messages_of(client.post("/mcp", json=call, headers=ACME))]
    assert "notifications/progress" in methods


def test_usage_is_logged_without_the_request(client, monkeypatch, caplog):
    monkeypatch.setattr(server, "run_workflow", workflow("done: {request}"))
    with caplog.at_level(logging.INFO, logger="pio"):
        client.post("/mcp", json=CALL, headers=ACME)
    assert "customer=acme model=test-model input_tokens=10 output_tokens=5" in caplog.text
    assert "hello" not in caplog.text


def test_health_needs_no_key(client):
    assert client.get("/health").status_code == 200


def test_empty_key_list_refuses_to_start(monkeypatch):
    monkeypatch.setenv("PIO_API_KEYS", "")
    with pytest.raises(SystemExit):
        server.load_key_hashes()


def test_keys_file_is_reloaded_without_a_restart(tmp_path):
    def entry(name, key):
        return f"{name}:{hashlib.sha256(key.encode()).hexdigest()}\n"

    def customer_of(key):
        token = asyncio.run(verifier.verify_token(key))
        return token and token.client_id

    keys_file = tmp_path / "keys"
    keys_file.write_text("# customers\n" + entry("acme", "key-a"))
    verifier = server.ApiKeyVerifier(str(keys_file))
    assert customer_of("key-a") == "acme"

    keys_file.write_text(entry("acme", "key-a") + entry("zeta", "key-z"))  # add one
    assert customer_of("key-z") == "zeta"

    keys_file.write_text(entry("zeta", "key-z"))  # revoke one
    assert customer_of("key-a") is None

    keys_file.write_text("not a key list")  # a broken edit keeps the last good keys
    assert customer_of("key-z") == "zeta"
