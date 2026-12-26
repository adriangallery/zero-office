# ZERO Office privacy policy

Last updated: 26 December 2026. Applies to the `zero-office` plugin for
Claude Code, published by AdrianZERO (https://adrianzero.com).

**In short:** the plugin keeps a small activity log on your own computer.
It sends nothing to us or to anyone else.

## What it stores

Hooks add one line per Claude Code event to a local file. Each line holds:

- the time and the event name (for example `PreToolUse` or `SubagentStop`)
- the session, agent and tool-call identifiers
- the agent type, the tool name and the notification type
- how the session started (for example `startup` or `resume`)

It never stores your prompts, Claude's replies, messages, tool inputs or
outputs, file contents or transcript paths. Agent types and tool names are
kept as Claude Code reports them, so names you gave to your own agents or MCP
tools can appear.

While the office is open, `server.json` also holds the local server's process
id and port.

## Where it is stored and what it is for

In `~/.claude/zero-office/`, or in `$ZERO_OFFICE_DIR` if you set it. The data
is used only to draw the office page. The page is served on `127.0.0.1`, so
other computers cannot open it.

## What is shared

Nothing. The plugin has no telemetry, analytics or accounts, and makes no
requests to the internet. We never receive your data.

## How long it is kept

The files stay on your computer until you delete them; the plugin does not
delete them for you, and uninstalling it may leave them behind. To delete
them, close your Claude Code sessions, stop the office and remove the folder:

```
rm -r ~/.claude/zero-office
```

If you set `ZERO_OFFICE_DIR`, delete the `.jsonl` files and `server.json` in
that folder instead.

## Contact and changes

Questions: https://github.com/adriangallery/zero-office/issues (public, so
please leave out private information). Changes to this policy are published in
this file, and its history is on GitHub.
