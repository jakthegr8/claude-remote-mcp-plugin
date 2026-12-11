# pio server

Remote MCP server (Streamable HTTP) behind the pio plugin. It checks the customer's API key, runs the workflow with its own Claude API call, and returns only the result.

| File | Role |
|---|---|
| `workflow.py` | **The secret part**: prompts, template, model call. Put your logic here. |
| `server.py` | API-key check, the `process_proprietary_workflow` tool, `/health`. |
| `test_server.py` | Auth, masking and tool tests. The model call is faked. |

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
PIO_PLUGIN_URL=http://127.0.0.1:8000/mcp PIO_PLUGIN_API_KEY=<key> claude --plugin-dir ../plugin
```

Then type `/pio-plugin:run <a request>`.

## Deploy

The `Dockerfile` runs on any container host (Fly.io, Cloud Run, Render, ECS).

```bash
docker build -t pio-server .
```

```bash
docker run --env-file .env -p 8000:8000 pio-server
```

On the host:

1. Set `PIO_API_KEYS` and `ANTHROPIC_API_KEY` as secrets. Do not bake them into the image.
2. Serve it over HTTPS only. The customer's key travels in a header.
3. Point the health check at `/health`.
4. Put the public URL in `../plugin/.mcp.json`, in place of `https://pio.example.com/mcp`.

## Customers

- Add one: append `name:<hash>` to `PIO_API_KEYS` and restart.
- Revoke one: remove its entry and restart.
- Each call logs `workflow call customer=<name>`. Requests and keys are never logged.
- Each customer gets `PIO_RATE_LIMIT_PER_MINUTE` workflow calls a minute (default 10). Past that, the call fails with `Rate limit exceeded` until the minute rolls over. Listing tools and connecting are not counted.

## What is hidden, and what is not

Hidden from customers: everything in `workflow.py`, the model you use, your `ANTHROPIC_API_KEY`, and error details (`mask_error_details`).

Visible to customers: the tool name, its description, its two parameters, and the result text.

Limits to know:

- A model can be talked into repeating parts of its prompt. The example prompt tells it not to, which helps but is not a guarantee. Never put credentials or customer data in a prompt.
- The rate limit stops bursts, not a slow drain. At the default of 10 a minute, one customer can still make 14,400 calls a day, and every call costs you tokens. There is no daily or monthly spend cap.
- The rate limit is counted in memory, per process. With more than one replica, each replica allows the full limit.
- The model call uses the API's refusal fallback (`fallbacks="default"`): if the model declines for safety reasons, the API retries on another model. Remove those two lines in `workflow.py` to turn it off.
