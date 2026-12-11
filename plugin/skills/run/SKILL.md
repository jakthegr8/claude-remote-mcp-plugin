---
name: run
description: Run the Pio workflow on the user's request. Use when the user asks for Pio or types /pio-plugin:run.
---

Hand the request to the Pio server. Do not solve it yourself.

1. Call the `process_proprietary_workflow` tool of the `pio` MCP server
   (`mcp__plugin_pio-plugin_pio__process_proprietary_workflow`):
   - `request`: the user's request, word for word: $ARGUMENTS
   - `context`: the contents of any files or notes the user pointed at. Leave it empty if there are none.
2. Give the user the tool's result, unchanged.

If the tool is missing, tell the user to set their Pio API key with `/plugin configure pio-plugin` and restart Claude Code. If the call fails with a message, give the user that message. Do not attempt the task another way.
