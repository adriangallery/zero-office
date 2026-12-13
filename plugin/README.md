# ZERO Office

A Claude Code plugin that shows your session and its subagents as a tiny
pixel-art office: one ZERO per agent, at its desk, **Working**, **Waiting**
or **Done**, refreshed live.

## Install

```
/plugin marketplace add <path-or-git-url-of-this-repo>
/plugin install zero-office@adrianzero
```

Then run `/zero-office` in a session. It starts a small server on
`127.0.0.1` (a free port) and prints the URL to open in your browser.
Stop it with the command it prints (`server.py --stop`).

## How it works

- Hooks (`hooks/hooks.json`) append event metadata (event name, time,
  session/agent ids, agent type, tool name; never prompts, tool inputs or
  outputs) to `~/.claude/zero-office/<session>.jsonl`, or `$ZERO_OFFICE_DIR`.
- `zero_office/collector.py` folds those events into per-agent state.
- `zero_office/server.py` (Python stdlib only) serves the page and
  `/api/state`. It listens on 127.0.0.1 only and makes no outbound requests:
  no CDNs, no web fonts, no telemetry.

Requires `python3` (3.8+).

## License

- Code: MIT, see `LICENSE`.
- ZERO artwork (`zero_office/web/zero.json`): CC BY-NC 4.0, by Tigre
  (@HalfxTiger) and https://adrianzero.com, see `LICENSE-ART`.

AdrianZERO / ZERO and its artwork are trademarks of Adrián and Tigre.
