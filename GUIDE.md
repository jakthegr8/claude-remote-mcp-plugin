# The friendly guide

This guide explains the whole project in plain words: what it is, how it works, how to run it, how to use it, and how to explain it to someone else.

## 1. The idea, as a story

Imagine you own a restaurant with a **secret recipe**.

- People come in and sit at a table.
- A **waiter** takes their order and walks it to the kitchen.
- The **kitchen door is locked**. Only people with a **membership card** get their order through.
- Inside, the **chef** cooks using your **secret recipe book**.
- The waiter brings back the **finished dish**.

The customer eats the dish. The customer never sees the recipe book. Even the waiter never sees it.

That is this project. The "dish" is an answer from an AI. The "recipe" is your prompt and your business logic.

| In the story | In real life | Where it lives |
|---|---|---|
| Customer at the table | A person using Claude Code | Their computer |
| Waiter | The **plugin** | `plugin/` |
| Order slip | The request the person types | sent over the internet |
| Membership card | An **API key** | the customer keeps it |
| Guard at the kitchen door | The key check | `server/server.py` |
| "10 orders a minute" sign | The **rate limit** | `server/server.py` |
| Kitchen | The **server** | `server/` |
| Secret recipe book | Your prompts and logic | `server/workflow.py` |
| Chef | An AI model your server calls | Claude API |
| Finished dish | The result text | sent back to the customer |

### Why build it this way?

A normal Claude Code plugin keeps its instructions in a text file on the customer's computer. Anyone can open that file and read it. That is like printing your recipe on the menu.

Here, the plugin holds no recipe at all. It only knows how to carry an order to the kitchen.

## 2. The picture

```
 THE CUSTOMER'S COMPUTER                        YOUR SERVER (private)
┌───────────────────────────┐                ┌──────────────────────────────┐
│ Claude Code               │                │ 1. Guard: is the key real?   │
│   └─ pio-plugin           │  order + key   │ 2. Counter: too many orders? │
│        "carry this to     │ ─────────────> │ 3. Recipe book (workflow.py) │
│         the kitchen"      │     HTTPS      │ 4. Chef: a Claude API call   │
│                           │ <───────────── │                              │
│   shows the result        │  finished dish │    the recipe never leaves   │
└───────────────────────────┘                └──────────────────────────────┘
```

There are **two AIs** in this picture, and it helps to keep them apart:

- **The customer's Claude** runs inside Claude Code. The customer pays for it. It only carries the order.
- **Your Claude** is called by your server. **You** pay for it. It does the real work, using your recipe.

## 3. What happens when someone uses it

Say the customer types this in Claude Code:

```
/pio-plugin:run draft a rollout plan for the new billing service
```

1. Claude Code opens the plugin's skill file. The skill says one thing: "send this request to the Pio server and show what comes back."
2. Claude Code sends the request to your server. It attaches the customer's API key.
3. The server's **guard** checks the key. Wrong key or no key: the server answers "401, not allowed" and stops.
4. The server's **counters** check two things: how many orders this customer sent this minute, and how much they have used today. Over either limit: the server says so and stops. Nothing is spent.
5. The server checks the request is not empty and not too big.
6. The server opens the **recipe book**: it wraps the request in your hidden prompt.
7. The server calls the Claude API with that hidden prompt. This is the chef cooking.
8. The server checks the answer does not copy the recipe, then sends back **only the final text**.
9. The customer's Claude shows that text.

At no point does the hidden prompt travel to the customer.

## 4. What is in the box

### The plugin: the waiter (`plugin/`)

| File | What it does |
|---|---|
| `.claude-plugin/plugin.json` | The name tag. Says "I am `pio-plugin`, version 0.2.0", and tells Claude Code to ask the customer for their key. |
| `.claude-plugin/icon.png` | The picture shown next to the plugin's name. A placeholder: swap in your own. |
| `.claude-plugin/marketplace.json` | Lets people install the plugin straight from a GitHub repository. |
| `.mcp.json` | The address of the kitchen, and the rule "show the membership card with every order". |
| `skills/run/SKILL.md` | The waiter's only instruction: carry the order, bring back the dish, do not cook. |
| `README.md` | Instructions for your customers. |
| `LICENSE` | The licence that goes out with the plugin when you publish this folder on its own. |

The plugin uses two settings on the customer's computer:

| Setting | Meaning |
|---|---|
| API key | The customer's key. Required. Claude Code asks for it when the plugin is installed, and keeps it in the computer's password store (the Keychain on a Mac). |
| `PIO_PLUGIN_URL` | The server's address. Optional. Used for testing on your own computer. |

### The server: the kitchen (`server/`)

| File | What it does |
|---|---|
| `workflow.py` | **The secret recipe book.** The hidden prompt, the template, and the call to the Claude API. Your real logic goes here. |
| `server.py` | The guard, the limits, and the one tool customers can call: `process_proprietary_workflow`. |
| `counters.py` | Where the counts for the limits are kept: in memory, or in Redis when you run several copies of the server. |
| `test_server.py`, `test_workflow.py`, `test_counters.py` | 30 automatic checks that the guard, the limits, the recipe check and the tool behave. |
| `.env.example` | A sample settings file. You copy it to `.env` and fill it in. |
| `Dockerfile` | A recipe for packing the server into a box that runs on any hosting company. |
| `pyproject.toml`, `uv.lock` | The list of software the server needs, with exact versions. |
| `README.md` | Short instructions for running and deploying. |

The server reads these settings:

| Setting | Meaning |
|---|---|
| `PIO_API_KEYS` | The list of customers allowed in. Required, unless you use the file below. |
| `PIO_API_KEYS_FILE` | The same list kept in a file, one customer per line. The server re-reads it after every edit, so no restart. |
| `ANTHROPIC_API_KEY` | Your own key for the Claude API. It pays for the chef. Required. |
| `PIO_RATE_LIMIT_PER_MINUTE` | Orders allowed per customer per minute. Default 10. |
| `PIO_DAILY_TOKEN_BUDGET` | How much one customer may use per day, counted in tokens (the units the Claude API bills in). Default 2,000,000. |
| `PIO_WORKFLOW_TIMEOUT_SECONDS` | How long one order may take before the server gives up. Default 300. |
| `REDIS_URL` | Optional. The address of a Redis database, so several copies of the server share the same counts. |
| `HOST`, `PORT` | Where the server listens. Defaults: `127.0.0.1` and `8000`. |

## 5. Run it on your own computer

You need three things first:

- [uv](https://docs.astral.sh/uv/), a tool that runs Python projects.
- [Claude Code](https://claude.com/claude-code).
- An Anthropic API key, from the [Claude Console](https://platform.claude.com/).

Do these steps in order.

**Step 1. Get the code.**

```bash
git clone https://github.com/jakthegr8/claude-remote-mcp-plugin.git
```

```bash
cd claude-remote-mcp-plugin/server
```

**Step 2. Make your settings file.**

```bash
cp .env.example .env
```

**Step 3. Make a membership card for a test customer.**

```bash
python3 -c "import secrets,hashlib; k='pio_'+secrets.token_urlsafe(32); print('key: ', k); print('hash:', hashlib.sha256(k.encode()).hexdigest())"
```

It prints two lines:

- `key:` is the card. The customer keeps it. Copy it somewhere for step 7.
- `hash:` is a fingerprint of the card. The server keeps only this.

**Step 4. Fill in `.env`.** Open it in a text editor and set:

```
PIO_API_KEYS=acme:<the hash from step 3>
ANTHROPIC_API_KEY=<your Anthropic key>
```

`acme` is the customer's name. Pick any name.

**Step 5. Start the kitchen.**

```bash
uv run --env-file .env server.py
```

Leave this window open. The server is now listening at `http://127.0.0.1:8000/mcp`.

**Step 6. Check it is alive.** In a second window:

```bash
curl http://127.0.0.1:8000/health
```

You should see `ok`.

**Step 7. Open Claude Code with the plugin.** In the second window, from the `server` folder. First save the key for the plugin. You do this once:

```bash
claude --plugin-dir ../plugin plugin configure pio-plugin@inline --values-stdin <<< '{"api_key": "<the key from step 3>"}'
```

Then open Claude Code:

```bash
PIO_PLUGIN_URL=http://127.0.0.1:8000/mcp claude --plugin-dir ../plugin
```

**Step 8. Place an order.** Inside Claude Code, type:

```
/pio-plugin:run plan a birthday party for ten kids
```

You should get back a plan. In the first window, the server prints `workflow call customer=acme`.

**Optional: run the automatic checks.**

```bash
uv run pytest
```

You should see `30 passed`.

## 6. Make it your own

1. **Copy the project into a private repository.** The public one is a template. Your real recipe must never go into a public place.
2. **Write your recipe.** Open `server/workflow.py`. Replace `SYSTEM_PROMPT` with your real instructions. Change `run_workflow` if your logic needs more steps.
3. **Rename it.** Replace `pio` and `PIO_` with your product's name, in both folders.
4. **Put the server on the internet.** Build the box and give it to a hosting company (Fly.io, Cloud Run, Render, and others all work):

   ```bash
   docker build -t pio-server .
   ```

   On the host, set `PIO_API_KEYS` and `ANTHROPIC_API_KEY` as secrets, and make sure the address starts with `https://`.
5. **Tell the plugin where the kitchen is.** In `plugin/.mcp.json`, replace `https://pio.example.com/mcp` with your server's address.
6. **Publish only the `plugin/` folder** as its own public repository. That is what customers install.
7. **Hand out membership cards.** Make a key for each customer (step 3 above). Add `name:hash` to `PIO_API_KEYS`, separated by commas, and restart the server. Or keep the list in a file and set `PIO_API_KEYS_FILE`: then you only edit the file, with no restart.

What a customer then does:

```
/plugin install pio-plugin --marketplace <owner>/<repo>
```

Claude Code asks them for their key during the install. They paste it in, restart Claude Code and type `/pio-plugin:run ...`.

**To take a card away:** remove that customer's entry from `PIO_API_KEYS` and restart the server. With `PIO_API_KEYS_FILE`, remove their line from the file: the card stops working at the next order.

## 7. The locks on the kitchen

| Lock | What it stops |
|---|---|
| **Key check** | People without a card. The server refuses to even start if no cards are set up. |
| **Fingerprints, not cards** | The server stores only a fingerprint (a SHA-256 hash) of each key. If someone steals the server's settings, they still do not have the keys. |
| **Rate limit** | One customer sending a flood of orders. Only real orders are counted. A refused order costs you nothing. |
| **Daily budget** | One customer running up your bill slowly. Each customer has a daily allowance of tokens. When it is used up, orders are refused until midnight UTC. |
| **Time limit** | An order that never finishes. After 5 minutes the server gives up and says so. |
| **Size limits** | Giant orders. A request is at most 20,000 characters, the extra context at most 200,000. |
| **Error masking** | Accidents that would show your insides. If something breaks, the customer sees only "Error calling tool". |
| **Text only** | The AI's private thinking is never sent back. Only its final answer is. |
| **Recipe check** | An answer that copies the recipe. If the answer repeats 8 words in a row from your prompt, the server throws it away and says the request was declined. |

### What the locks do not do

Be honest about these when you explain the project:

- **An AI can be tricked into retelling its instructions in other words.** The example prompt tells it not to, and the recipe check catches a word-for-word copy. A reworded or translated copy still gets through. Never put passwords or other customers' data in a prompt.
- **The daily budget can be passed by one order.** It is checked before each order starts. Orders already cooking are counted at a rough guess until they finish, so the most a customer can go over is the one order that crosses the line.
- **The counts are kept in memory unless you set `REDIS_URL`.** If you run two copies of the server without Redis, each one allows the full limits. A restart also forgets the counts.
- **Customers can see the outside of the tool:** its name, its description and its two inputs. They cannot see what happens inside.

## 8. How to explain it to others

**In ten seconds:**

> It is a Claude Code plugin where the plugin is just a messenger. The real instructions stay on our server, so customers get the results but never see how we make them.

**In one minute:**

> Normally a plugin's instructions sit in a file on the user's machine, where anyone can read them. We split it in two. The plugin on the user's machine only forwards the request to our server, with the user's API key. Our server checks the key, checks they are not sending too many requests, then runs our private prompt through the Claude API and sends back only the answer. The prompt never leaves our server.

**To an engineer:**

> The plugin ships a `.mcp.json` pointing at a remote Streamable HTTP MCP server, with the customer's bearer key, plus one skill that forwards the request to a single tool. The server is Python with FastMCP. A custom `TokenVerifier` matches the SHA-256 of the bearer token against configured hashes. A middleware enforces a per-customer rate limit and a daily token budget on `tools/call`, with counters in memory or in Redis. The tool streams a server-side Claude API call with the proprietary system prompt, and returns only the text blocks, after checking that they do not repeat the prompt. It runs stateless, so it scales horizontally, and it ships with a Dockerfile.

### Questions people ask

**Can a customer read my prompt?**
Not by looking at the plugin: it is not in there. The only route is tricking the AI into repeating it. The prompt tells it not to, and the server withholds an answer that copies the prompt word for word. A reworded copy cannot be fully ruled out.

**Why not just put the prompt in the skill file?**
Because skill files are plain text on the customer's computer.

**Who pays for the AI?**
Both sides pay for their own part. The customer pays for their Claude Code. You pay for the Claude API call your server makes.

**What if a customer's key leaks?**
Remove their entry from `PIO_API_KEYS`, restart, and give them a new key. With `PIO_API_KEYS_FILE` you only edit the file.

**Does the customer's own Claude do the work?**
No. It carries the request and shows the answer. Your server's AI call does the work.

**What leaves the customer's computer?**
The request they typed and any files or notes they pointed Claude at. Tell your customers this.

## 9. When something goes wrong

| What you see | What it means | What to do |
|---|---|---|
| Server exits with `PIO_API_KEYS is empty` | No customers are set up. | Add `name:hash` to `PIO_API_KEYS` in `.env`. |
| Server exits with `bad entry` | An entry is not `name:hash`, or the hash is not 64 characters. | Make the key again with step 3 and paste the `hash:` line. |
| `/mcp` in Claude Code does not list `pio` | No key is saved for the plugin. | Run `/plugin configure pio-plugin` in Claude Code, then restart it. |
| `/mcp` in Claude Code shows `pio` failed, HTTP 401 | The key is wrong. | Run `/plugin configure pio-plugin` and enter the key again, then restart Claude Code. |
| `Rate limit exceeded` | Too many orders in one minute. | Wait a minute, or raise `PIO_RATE_LIMIT_PER_MINUTE`. |
| `Daily usage limit reached` | This customer has used today's allowance. | Wait until midnight UTC, or raise `PIO_DAILY_TOKEN_BUDGET`. |
| `The service is busy. Try again in a minute.` | The Claude API was overloaded or unreachable, or the server could not reach Redis. | Try again. If it keeps happening, read the server's own window. |
| `The request took too long` | The order ran past the time limit. | Send a shorter request, or raise `PIO_WORKFLOW_TIMEOUT_SECONDS`. |
| `The request was declined` | The AI refused the request, or its answer copied the hidden prompt. | Rephrase the request. The server's own window says which of the two it was. |
| `Error calling tool 'process_proprietary_workflow'` | Something broke inside the server. The detail is hidden on purpose. | Read the server's own window. Most often `ANTHROPIC_API_KEY` is wrong. |
| Server runs in Docker but nothing can reach it | It is listening only inside the box. | Do not set `HOST` in `.env`. The Dockerfile sets it correctly. |

## 10. What has been tested

- The 30 automatic checks pass.
- A running server refused a missing key and a wrong key, and accepted a right one.
- Claude Code connected to the server through the plugin.
- The rate limit refused the order past the limit, and did not count tool listings.
- The Docker box was built and answered correctly.
- Against a stand-in for the Claude API on the same machine: a normal order, a slow order with progress messages, an order that tried to copy the recipe, an overloaded API, and an order past the daily budget all behaved as described above.
- Two copies of the server sharing one Redis refused the fourth order when the limit was three. With Redis stopped, orders were refused and not run for free.
- A key removed from the keys file stopped working without a restart.
- On a server hosted on Azure, with a real Anthropic key: a normal order came back with a full plan, and an order asking for the hidden prompt was refused by the AI.

If your own first run fails, start with the table in section 9.

## 11. Small dictionary

| Word | Plain meaning |
|---|---|
| **Plugin** | An add-on for Claude Code. |
| **Skill** | A text file telling Claude how to do one job. |
| **MCP** | Model Context Protocol. The common language Claude uses to talk to outside tools. |
| **MCP server** | A program that offers tools to Claude in that language. |
| **Tool** | One thing the server can do when asked. This project has one. |
| **Streamable HTTP** | The way MCP messages travel over the normal web. |
| **API key** | A long secret password for a program. |
| **Bearer token** | A key sent with a request, in a line that says `Authorization: Bearer <key>`. |
| **Hash** | A fingerprint of some text. Easy to make from the text, impossible to turn back into it. |
| **Rate limit** | A rule like "at most 10 requests a minute". |
| **System prompt** | The hidden instructions that tell an AI how to behave. The recipe. |
| **FastMCP** | The Python toolkit this server is built with. |
| **Docker** | A way to pack a program and everything it needs into one box. |
| **Environment variable** | A named setting a program reads when it starts. |
