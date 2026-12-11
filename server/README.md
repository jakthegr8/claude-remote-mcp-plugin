# pio server

Remote MCP server (Streamable HTTP) behind the pio plugin. It checks the customer's API key, runs the workflow with its own Claude API call, and returns only the result.

| File | Role |
|---|---|
| `workflow.py` | **The secret part**: prompts, template, model call. Put your logic here. |
| `server.py` | API-key check, per-customer limits, the `process_proprietary_workflow` tool, `/health`. |
| `counters.py` | Where the limits are counted: in memory, or in Redis when `REDIS_URL` is set. |
| `test_server.py`, `test_workflow.py`, `test_counters.py` | Auth, limits, masking, prompt-leak and tool tests. The model call is faked. |

## Run locally

Needs [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env
```

Make a customer key. Give the key to the customer and keep only the hash:

```bash
python3 -c "import secrets,hashlib; k='pio_'+secrets.token_urlsafe(32); print('key: ', k); print('hash:', hashlib.sha256(k.encode()).hexdigest())"
```

In `.env`, set `PIO_API_KEYS=acme:<hash>` and `ANTHROPIC_API_KEY`. Then:

```bash
uv run --env-file .env server.py
```

The MCP endpoint is `http://127.0.0.1:8000/mcp`. `GET /health` answers without a key.

Run the tests:

```bash
uv run pytest
```

Try it from Claude Code with the local plugin:

```bash
claude --plugin-dir ../plugin plugin configure pio-plugin@inline --values-stdin <<< '{"api_key": "<key>"}'
```

```bash
PIO_PLUGIN_URL=http://127.0.0.1:8000/mcp claude --plugin-dir ../plugin
```

The first command saves the key for the plugin loaded from this folder. You run it once. Then type `/pio-plugin:run <a request>`.

## Deploy

The `Dockerfile` runs on any container host (Fly.io, Cloud Run, Render, ECS).

```bash
docker build -t pio-server .
```

```bash
docker run --env-file .env -p 8000:8000 pio-server
```

On the host:

1. Set `PIO_API_KEYS` (or `PIO_API_KEYS_FILE`) and `ANTHROPIC_API_KEY` as secrets. Do not bake them into the image.
2. Serve it over HTTPS only. The customer's key travels in a header.
3. Point the health check at `/health`.
4. Put the public URL in `../plugin/.mcp.json`, in place of `https://pio.example.com/mcp`.
5. If you run more than one replica, set `REDIS_URL`. Without it each replica counts the limits alone, so each allows the full limits.

## Customers

- Add one: append `name:<hash>` to `PIO_API_KEYS` and restart.
- Revoke one: remove its entry and restart.
- To do both without a restart, set `PIO_API_KEYS_FILE` to a file with one `name:<hash>` per line (`#` starts a comment). The server re-reads the file after every edit. If an edit breaks the file, the server logs an error and the last good keys stay active.
- Each call logs one line: `workflow call customer=<name> model=<model> input_tokens=<n> output_tokens=<n> seconds=<n> tokens_today=<n> declined=<bool>`. That is enough to bill from. Requests, answers and keys are never logged.
- Each customer gets `PIO_RATE_LIMIT_PER_MINUTE` workflow calls a minute (default 10). Past that, the call fails with `Rate limit exceeded` until the minute rolls over. Listing tools and connecting are not counted.
- Each customer gets `PIO_DAILY_TOKEN_BUDGET` tokens a day (default 2,000,000), input plus output, counting cached input and every fallback attempt. Past that, calls fail with `Daily usage limit reached` until 00:00 UTC. Set it from what a customer pays you and what the model costs per token.

## What the customer sees when a call fails

| Message | Cause |
|---|---|
| `Rate limit exceeded` | Over `PIO_RATE_LIMIT_PER_MINUTE`. |
| `Daily usage limit reached` | Over `PIO_DAILY_TOKEN_BUDGET`. |
| `The service is busy. Try again in a minute.` | The Claude API was rate limited, overloaded or unreachable after the SDK's own retries, or the counters could not be reached. |
| `The request took too long` | Over `PIO_WORKFLOW_TIMEOUT_SECONDS` (default 300). |
| `The request was declined.` | The model refused, or the answer repeated the prompt. The log says which. |
| `Error calling tool` | Anything else, with the detail hidden. The cause is in the server log. |

While a call runs, the server streams the model's answer to itself and sends the customer a progress notification every two seconds. The answer goes to the customer only when it is complete and has passed the prompt check.

## What is hidden, and what is not

Hidden from customers: everything in `workflow.py`, the model you use, your `ANTHROPIC_API_KEY`, and error details (`mask_error_details`).

Visible to customers: the tool name, its description, its two parameters, and the result text.

Limits to know:

- A model can be talked into repeating parts of its prompt. The example prompt tells it not to, and the server withholds any answer that repeats 8 consecutive words of `SYSTEM_PROMPT`. That catches copied wording. It does not catch a paraphrase or a translation. Never put credentials or customer data in a prompt.
- The daily budget is checked before a call starts. Each running call is held against it at a rough estimate (about 3 characters a token, plus the largest possible answer), then corrected to the real usage. So a customer can pass the budget by one call at most. A call that times out is charged the estimate.
- The rate limit uses one fixed window per minute, so a burst across the boundary can reach twice the limit.
- Without `REDIS_URL` both limits are counted in memory, per process: each replica allows the full limits, and a restart resets them. With `REDIS_URL`, a Redis outage makes every call fail with the busy message. No call runs uncounted.
- The model call uses the API's refusal fallback (`fallbacks="default"`): if the model declines for safety reasons, the API retries on another model. Remove those two lines in `workflow.py` to turn it off.
