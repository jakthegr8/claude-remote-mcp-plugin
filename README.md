# claude-remote-mcp-plugin

A template for a Claude Code plugin whose logic lives on a server you control. The plugin is a thin shell. Your prompts, workflows and model calls stay on the server, so customers never see them.

[![A 25-second explainer: a restaurant where the customer gets the dish but never sees the recipe](docs/explainer.gif)](docs/explainer.mp4?raw=true)

*The 25-second version. Click it to download the full-quality video, with sound.*

[![A 72-second demo: the plugin returns three bakery names, with the subtitle "Only the answer comes back"](docs/demo.gif)](docs/demo.mp4?raw=true)

*The real thing in 72 seconds, with subtitles: install the plugin, place an order, ask for the hidden prompt, try without a key, and read the live server log. Click it to download the full-quality video with the voice. Waiting times are shortened.*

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

## How a request flows

```mermaid
flowchart TD
    ask["Customer types /pio-plugin:run + a request"] --> send["Claude Code sends the request and API key"]
    send -->|HTTPS| key

    subgraph private["Your server"]
        key{"Is the API key valid?"}
        key -->|Yes| limits{"Within the minute limit and the daily budget?"}
        limits -->|Yes| wrap["Wrap the request in your hidden prompt"]
        wrap --> model["Call the Claude API"]
        model --> count["Count the tokens and log the call"]
        count --> check{"Did the model refuse, or copy the prompt?"}
    end

    check -->|No| answer["Customer sees the answer"]
    key -->|No| e401["401: not allowed"]
    limits -->|No| elimit["Limit reached: try later"]
    model -->|Overloaded or too slow| ebusy["Busy, or took too long"]
    check -->|Yes| edeclined["The request was declined"]

    classDef good fill:#d3f9d8,stroke:#2b8a3e,color:#1b4332
    classDef bad fill:#ffe3e3,stroke:#c92a2a,color:#641220
    class answer good
    class e401,elimit,ebusy,edeclined bad
```

1. **The plugin only carries the request.** It holds no prompt and no logic.
2. **The server checks the key and the limits first.** A refused request never reaches the model, so it costs you nothing.
3. **Your hidden prompt is added on the server**, and the server calls the Claude API with your own key.
4. **The answer is checked before it leaves.** An answer that copies your prompt word for word is withheld. A reworded copy can still get through.

The same path through the code:

[![A code walkthrough in 2 minutes 10 seconds: it follows one request through the plugin and server files, with the lines highlighted](docs/walkthrough.gif)](docs/walkthrough.mp4?raw=true)

*A code walkthrough in 2 minutes 10 seconds, with subtitles. Click it to download the full-quality video with the voice.*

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
