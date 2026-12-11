"""Remote MCP server for the pio plugin: bearer API keys in front of one tool."""

import hashlib
import logging
import os
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token
from fastmcp.server.middleware.rate_limiting import SlidingWindowRateLimitingMiddleware
from pydantic import Field
from starlette.requests import Request
from starlette.responses import PlainTextResponse

from workflow import run_workflow

log = logging.getLogger("pio")


def load_key_hashes() -> dict[str, str]:
    """Parse PIO_API_KEYS ("customer:sha256hex,...") into {sha256hex: customer}."""
    hashes = {}
    for entry in os.environ.get("PIO_API_KEYS", "").split(","):
        if not entry.strip():
            continue
        customer, _, digest = entry.strip().partition(":")
        if not customer or len(digest) != 64:
            raise SystemExit(f"PIO_API_KEYS: bad entry for {customer!r}, want customer:sha256hex")
        hashes[digest.lower()] = customer
    if not hashes:
        # Fail closed: without keys the server would refuse everyone anyway.
        raise SystemExit("PIO_API_KEYS is empty: set at least one customer:sha256hex entry")
    return hashes


class ApiKeyVerifier(TokenVerifier):
    """Accepts a bearer token when its SHA-256 matches a configured customer key."""

    # shortcut: keys live in an env var and need a restart to change,
    # move them to a database when customers need self-serve rotation.
    def __init__(self, key_hashes: dict[str, str]):
        super().__init__()
        self._key_hashes = key_hashes

    async def verify_token(self, token: str) -> AccessToken | None:
        # Looking up the hash, not the key, keeps the comparison timing-safe.
        customer = self._key_hashes.get(hashlib.sha256(token.encode()).hexdigest())
        if customer is None:
            return None
        return AccessToken(token=token, client_id=customer, scopes=[])


# mask_error_details: an unexpected exception reaches the customer as a generic
# error, so stack traces and prompt text stay on the server.
mcp = FastMCP("pio", auth=ApiKeyVerifier(load_key_hashes()), mask_error_details=True)


class WorkflowRateLimit(SlidingWindowRateLimitingMiddleware):
    """Per-customer limit on tool calls. Listing tools is free, so it is not counted."""

    async def on_request(self, context, call_next):
        if context.method != "tools/call":
            return await call_next(context)
        return await super().on_request(context, call_next)


# shortcut: counters live in this process, so each replica allows the full limit,
# move them to a shared store (Redis) when running more than one replica.
mcp.add_middleware(
    WorkflowRateLimit(
        max_requests=int(os.environ.get("PIO_RATE_LIMIT_PER_MINUTE", "10")),
        get_client_id=lambda context: get_access_token().client_id,
    )
)


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


@mcp.tool
async def process_proprietary_workflow(
    request: Annotated[str, Field(min_length=1, max_length=20_000, description="What the user asked for, in their words.")],
    context: Annotated[str, Field(max_length=200_000, description="Supporting material: file contents, notes, data.")] = "",
) -> str:
    """Run the Pio workflow on a request and return the finished result."""
    log.info("workflow call customer=%s", get_access_token().client_id)
    return await run_workflow(request, context)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    mcp.run(
        transport="http",
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        stateless_http=True,  # no session affinity, so it scales horizontally
    )
