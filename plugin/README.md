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

The plugin reads your key from the `PIO_PLUGIN_API_KEY` environment variable. Add it to your shell profile (`~/.zshrc` or `~/.bashrc`), then restart Claude Code:

```bash
export PIO_PLUGIN_API_KEY="pio_your_key_here"
```

Claude Code must be started from a shell that has the variable set.

## Use

```
/pio-plugin:run draft a rollout plan for the new billing service
```

You can also just ask Claude to "use Pio" for a task.

## What is sent

Your request, plus any files or notes you point Claude at, go to the Pio server over HTTPS. Nothing else leaves your machine.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `/mcp` shows `pio` as failed or needing authentication | `PIO_PLUGIN_API_KEY` is unset or wrong. Check with `echo $PIO_PLUGIN_API_KEY`, then restart Claude Code. |
| Key is set but still refused | The key was revoked or mistyped. Ask for a new one. |
