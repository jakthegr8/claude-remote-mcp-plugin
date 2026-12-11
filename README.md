# claude-remote-mcp-plugin

A template for a Claude Code plugin whose logic lives on a server you control. The plugin is a thin shell. Your prompts, workflows and model calls stay on the server, so customers never see them.

[![A 25-second explainer: a restaurant where the customer gets the dish but never sees the recipe](docs/explainer.gif)](docs/explainer.mp4)

*The 25-second version. Click it for the full-quality video, with sound.*

New here? Read the [friendly guide](GUIDE.md): how it works, how to run it, and how to explain it, in plain words.

| Folder | What it is | Who sees it |
|---|---|---|
| [`plugin/`](plugin/README.md) | The Claude Code plugin: a manifest, an MCP connection, one pass-through skill. No logic. | Customers |
| [`server/`](server/README.md) | The remote MCP server (Python, FastMCP): API-key check, per-customer rate limit and daily token budget, prompts, model calls. | Only you |

```
Claude Code ── /pio-plugin:run ──> plugin ── HTTPS + Bearer key ──> server ── Claude API
                                                                      └─ prompts stay here
```

The example product is called `pio`. Its prompt in `server/workflow.py` is a placeholder.

## Use this template

1. Copy it into a **private** repository of your own. This repository is public: never commit real prompts to it or to a public fork.
2. Put your logic in `server/workflow.py` and deploy `server/`. See [`server/README.md`](server/README.md).
3. Rename `pio` and `PIO_` to your product's name, and set your server's URL in `plugin/.mcp.json`.
4. In `plugin/.claude-plugin/`, put your own privacy policy URL in `plugin.json` and your own icon at `icon.png` (a square PNG, 512 to 2048 px). The ones here are placeholders.
5. Publish **only the contents of `plugin/`** as a public repository for your customers.

Anyone who can read `server/workflow.py` has your prompts, so `server/` must stay private.

## Licence

[MIT](LICENSE)

The explainer video's music is by Sascha Ende at [ende.app](https://ende.app/en), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its sound effects are by [Kenney](https://kenney.nl/), under CC0.
