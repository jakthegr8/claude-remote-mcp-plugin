# pio-plugin

Runs the Pio workflow from Claude Code. The work happens on the Pio server: this plugin only sends your request there and shows the result.

## Install

In Claude Code (2.1.275 or later):

```
/plugin install pio-plugin --marketplace <owner>/<repo>
```

On older versions, in two steps:

```
/plugin marketplace add <owner>/<repo>
/plugin install pio-plugin@pio
```

## Set your API key

When you install the plugin with `/plugin install` inside Claude Code, it asks for your Pio API key. Claude Code keeps the key in your system's secure storage (the Keychain on macOS), not in a settings file.

To set or change the key later, run this inside Claude Code, then restart Claude Code:

```
/plugin configure pio-plugin@pio
```

If you install from a shell with `claude plugin install`, nothing asks for the key. Set it afterwards with the command above, or from the shell (Claude Code 2.1.285 or later):

```bash
claude plugin configure pio-plugin@pio --values-stdin <<< '{"api_key": "pio_your_key_here"}'
```

## Use

```
/pio-plugin:run draft a rollout plan for the new billing service
```

You can also just ask Claude to "use Pio" for a task.

## What is sent

Your request, plus any files or notes you point Claude at, go to the Pio server over HTTPS. Nothing else leaves your machine.

Privacy policy: <https://pio.example.com/privacy>

## Troubleshooting

| Symptom | Fix |
|---|---|
| `/mcp` does not list `pio` at all | No key is set yet. Run `/plugin configure pio-plugin@pio`, then restart Claude Code. |
| `/mcp` shows `pio` as failed or needing authentication | The key is wrong. Run `/plugin configure pio-plugin@pio` and enter it again, then restart Claude Code. |
| Key is set but still refused | The key was revoked or mistyped. Ask for a new one. |
