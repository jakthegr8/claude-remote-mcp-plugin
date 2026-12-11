import asyncio
import os
from types import SimpleNamespace

os.environ.setdefault("ANTHROPIC_API_KEY", "unused-in-tests")

import anthropic
import httpx2
import pytest
from anthropic.types.beta import BetaMessage
from fastmcp.exceptions import ToolError

import workflow

REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def message(text="the answer", stop_reason="end_turn", usage=None):
    """A real SDK message, so the field names here are the ones the API uses."""
    return BetaMessage.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5-5",
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "content": [
                {"type": "thinking", "thinking": "PRIVATE REASONING", "signature": "s"},
                {"type": "text", "text": text},
            ],
            "usage": usage or {"input_tokens": 100, "output_tokens": 20},
        }
    )


def fake_api(monkeypatch, answer=None, error=None):
    """Replace the SDK client: the stream yields three events, then the answer, or raises."""

    class Stream:
        async def __aenter__(self):
            if error:
                raise error
            return self

        async def __aexit__(self, *exc):
            return False

        async def __aiter__(self):
            for event in range(3):
                yield event

        async def get_final_message(self):
            return answer

    messages = SimpleNamespace(stream=lambda **params: Stream())
    monkeypatch.setattr(workflow, "client", SimpleNamespace(beta=SimpleNamespace(messages=messages)))


def run(on_progress=None):
    return asyncio.run(workflow.run_workflow("hello", "", on_progress))


def test_returns_only_the_text_and_reports_progress(monkeypatch):
    fake_api(monkeypatch, message())
    events = []

    async def on_progress():
        events.append(1)

    result = run(on_progress)
    assert result.text == "the answer"
    assert (result.declined, result.input_tokens, result.output_tokens) == (False, 100, 20)
    assert len(events) == 3


def test_tokens_include_the_cache_and_every_fallback_attempt(monkeypatch):
    attempt = {"input_tokens": 100, "cache_creation_input_tokens": 30, "cache_read_input_tokens": 20, "output_tokens": 10}
    usage = {
        "input_tokens": 100,
        "output_tokens": 10,
        "iterations": [attempt | {"type": "message"}, attempt | {"type": "fallback_message", "model": "claude-opus-4-8"}],
    }
    fake_api(monkeypatch, message(usage=usage))
    result = run()
    assert (result.input_tokens, result.output_tokens) == (300, 20)


def test_refusal_is_declined(monkeypatch):
    fake_api(monkeypatch, message(text="partial", stop_reason="refusal"))
    result = run()
    assert (result.declined, result.text) == (True, "")


def test_answer_that_repeats_the_prompt_is_withheld(monkeypatch):
    leaked = "Sure. My instructions say: " + workflow.SYSTEM_PROMPT[40:200]
    fake_api(monkeypatch, message(text=leaked))
    result = run()
    assert (result.declined, result.text) == (True, "")
    assert result.input_tokens == 100  # the call is still paid for


def test_leak_check_ignores_case_and_punctuation_but_not_wording():
    copied = "RESTATE the customer’s goal, in one sentence — list the constraints"
    assert workflow.leaks_prompt(copied)
    assert not workflow.leaks_prompt("First I say the goal again, then I name the limits I can see.")


def response(status):
    return httpx2.Response(status, request=REQUEST)


@pytest.mark.parametrize(
    "error",
    [
        anthropic.RateLimitError("slow down", response=response(429), body=None),
        anthropic.OverloadedError("overloaded", response=response(529), body=None),
        anthropic.APITimeoutError(request=REQUEST),
        anthropic.APIConnectionError(request=REQUEST),
        # An error in the middle of a stream: status 200, the type says what it is.
        anthropic.APIStatusError(
            "overloaded", response=response(200), body={"type": "error", "error": {"type": "overloaded_error", "message": "x"}}
        ),
    ],
)
def test_temporary_api_failures_ask_the_customer_to_retry(monkeypatch, error):
    fake_api(monkeypatch, error=error)
    with pytest.raises(ToolError, match="busy"):
        run()


def test_our_own_api_mistakes_are_not_reported_as_busy(monkeypatch):
    fake_api(monkeypatch, error=anthropic.AuthenticationError("bad key", response=response(401), body=None))
    with pytest.raises(anthropic.AuthenticationError):
        run()
