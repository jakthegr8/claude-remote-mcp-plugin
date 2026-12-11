"""Remote MCP server for the pio plugin: bearer API keys in front of one tool."""

import asyncio
import hashlib
import logging
import os
import time
from pathlib import Path
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token, get_context
from fastmcp.server.middleware import Middleware
from pydantic import Field
from starlette.requests import Request
from starlette.responses import PlainTextResponse

from counters import make_counters
from workflow import BUSY, MAX_TOKENS, run_workflow

log = logging.getLogger("pio")

RATE_LIMIT_PER_MINUTE = int(os.environ.get("PIO_RATE_LIMIT_PER_MINUTE", "10"))
DAILY_TOKEN_BUDGET = int(os.environ.get("PIO_DAILY_TOKEN_BUDGET", "2000000"))
WORKFLOW_TIMEOUT_SECONDS = float(os.environ.get("PIO_WORKFLOW_TIMEOUT_SECONDS", "300"))

counters = make_counters()


def parse_key_hashes(text: str) -> dict[str, str]:
    """Parse "customer:sha256hex" entries into {sha256hex: customer}.

    Entries are split on commas and newlines. A "#" starts a comment.
    """
    hashes = {}
    for line in text.splitlines():
        for entry in line.split("#")[0].split(","):
            if not entry.strip():
                continue
            customer, _, digest = entry.strip().partition(":")
            if not customer or len(digest) != 64:
                raise ValueError(f"bad entry for {customer!r}, want customer:sha256hex")
            hashes[digest.lower()] = customer
    return hashes


def load_key_hashes(keys_file: str | None = None) -> dict[str, str]:
    """Read the keys at startup: from the file if one is given, else from PIO_API_KEYS."""
    source = "PIO_API_KEYS_FILE" if keys_file else "PIO_API_KEYS"
    try:
        hashes = parse_key_hashes(Path(keys_file).read_text() if keys_file else os.environ.get("PIO_API_KEYS", ""))
    except (OSError, ValueError) as e:
        raise SystemExit(f"{source}: {e}")
    if not hashes:
        # Fail closed: without keys the server would refuse everyone anyway.
        raise SystemExit(f"{source} is empty: set at least one customer:sha256hex entry")
    return hashes


def _stamp(path: str) -> tuple[int, int]:
    stat = os.stat(path)
    return stat.st_mtime_ns, stat.st_size


class ApiKeyVerifier(TokenVerifier):
    """Accepts a bearer token when its SHA-256 matches a configured customer key."""

    # shortcut: keys are a list you edit by hand, move them to a database
    # when customers need self-serve rotation.
    def __init__(self, keys_file: str | None = None):
        super().__init__()
        self._keys_file = keys_file
        self._key_hashes = load_key_hashes(keys_file)
        self._stamp = _stamp(keys_file) if keys_file else None

    def _reload_if_changed(self) -> None:
        """Re-read the keys file after an edit, so adding or revoking a key needs no restart."""
        try:
            stamp = _stamp(self._keys_file)
            if stamp == self._stamp:
                return
            self._stamp = stamp  # set first, so a broken file is reported once, not on every request
            self._key_hashes = parse_key_hashes(Path(self._keys_file).read_text())
            log.info("keys file reloaded: %d keys", len(self._key_hashes))
        except (OSError, ValueError) as e:
            # A broken edit must not lock every customer out: the last good keys stay.
            log.error("keys file not reloaded, the previous keys stay active: %s", e)

    async def verify_token(self, token: str) -> AccessToken | None:
        if self._keys_file:
            self._reload_if_changed()
        # Looking up the hash, not the key, keeps the comparison timing-safe.
        customer = self._key_hashes.get(hashlib.sha256(token.encode()).hexdigest())
        if customer is None:
            return None
        return AccessToken(token=token, client_id=customer, scopes=[])


# mask_error_details: an unexpected exception reaches the customer as a generic
# error, so stack traces and prompt text stay on the server.
mcp = FastMCP("pio", auth=ApiKeyVerifier(os.environ.get("PIO_API_KEYS_FILE")), mask_error_details=True)


def _calls_key(customer: str) -> str:
    return f"pio:calls:{customer}:{int(time.time() // 60)}"


def _tokens_key(customer: str) -> str:
    return f"pio:tokens:{customer}:{time.strftime('%Y%m%d', time.gmtime(time.time()))}"


class Limits(Middleware):
    """Per-customer limits on every tool call. Listing tools is free, so it is not counted."""

    async def on_call_tool(self, context, call_next):
        customer = get_access_token().client_id
        try:
            calls = await counters.add(_calls_key(customer), 1, ttl=120)
            tokens = await counters.add(_tokens_key(customer), 0, ttl=2 * 86400)
        except Exception:
            # Without the counters nobody runs for free. mask_error_details does not
            # cover middleware, so the store's address must not reach the customer.
            log.exception("limit counters unavailable")
            raise ToolError(BUSY) from None
        # shortcut: one fixed window per minute, so a burst across the boundary
        # can reach twice the limit, use a sliding window if that matters.
        if calls > RATE_LIMIT_PER_MINUTE:
            raise ToolError(f"Rate limit exceeded: {RATE_LIMIT_PER_MINUTE} calls a minute. Try again in a minute.")
        # The count includes an estimate for every call still running (see the
        # tool), so a customer passes the budget by one call at most.
        if tokens >= DAILY_TOKEN_BUDGET:
            raise ToolError("Daily usage limit reached. It resets at 00:00 UTC.")
        return await call_next(context)


mcp.add_middleware(Limits())


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


@mcp.tool
async def process_proprietary_workflow(
    request: Annotated[str, Field(min_length=1, max_length=20_000, description="What the user asked for, in their words.")],
    context: Annotated[str, Field(max_length=200_000, description="Supporting material: file contents, notes, data.")] = "",
) -> str:
    """Run the Pio workflow on a request and return the finished result."""
    customer = get_access_token().client_id
    ctx = get_context()
    started = time.monotonic()
    events = 0
    last_report = 0.0

    async def on_progress() -> None:
        # One notification every two seconds at most: enough to show the call is alive.
        nonlocal events, last_report
        events += 1
        if time.monotonic() - last_report >= 2:
            last_report = time.monotonic()
            await ctx.report_progress(events, message="Working on it")

    # Reserve a rough cost before the call, so that calls still running count
    # against the budget. About 3 characters a token, plus the largest answer.
    estimate = (len(request) + len(context)) // 3 + MAX_TOKENS
    await counters.add(_tokens_key(customer), estimate, ttl=2 * 86400)
    charge = 0  # a call that fails before the model answers costs the customer nothing
    try:
        async with asyncio.timeout(WORKFLOW_TIMEOUT_SECONDS):
            result = await run_workflow(request, context, on_progress)
        charge = result.input_tokens + result.output_tokens
    except TimeoutError:
        charge = estimate  # the model ran, but its usage never arrived
        log.warning("workflow timeout customer=%s seconds=%.0f", customer, WORKFLOW_TIMEOUT_SECONDS)
        raise ToolError("The request took too long. Try again with a shorter request.") from None
    finally:
        try:
            tokens_today = await counters.add(_tokens_key(customer), charge - estimate, ttl=2 * 86400)
        except Exception:
            # The answer is already paid for, so it still goes back. The estimate
            # stays counted, and Limits refuses calls while the store stays down.
            log.exception("tokens not settled customer=%s", customer)
            tokens_today = -1
    # Requests, answers and keys are never logged.
    log.info(
        "workflow call customer=%s model=%s input_tokens=%d output_tokens=%d seconds=%.1f tokens_today=%d declined=%s",
        customer, result.model, result.input_tokens, result.output_tokens,
        time.monotonic() - started, tokens_today, result.declined,
    )
    if result.declined:
        raise ToolError("The request was declined.")
    return result.text


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    mcp.run(
        transport="http",
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        stateless_http=True,  # no session affinity, so it scales horizontally
    )
