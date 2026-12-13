---
description: Open the ZERO office, a local live view of this session and its subagents
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/zero_office/server.py" *)
disable-model-invocation: true
---

!`python3 "${CLAUDE_PLUGIN_ROOT}/zero_office/server.py" --background --session "${CLAUDE_SESSION_ID}"`

The ZERO office server status is above. Tell the user, in one or two short lines, the local URL to open in a browser (it only listens on 127.0.0.1 and refreshes by itself). Do not run anything else.
