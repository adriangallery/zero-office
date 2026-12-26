# ZERO Office

A Claude Code plugin that shows your session and its subagents as a tiny
pixel-art office: one ZERO per agent, at its desk, **Working**, **Waiting**
or **Done**, refreshed live.

## Install

```
/plugin marketplace add adriangallery/zero-office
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

## Examples

1. **Watch one session.** Run `/zero-office` and open the URL it prints. You
   see one ZERO for your session, with its status and current tool.
2. **Watch subagents.** With the office open, ask Claude: "Use three subagents
   to review the tests, the docs and the error handling." Each subagent gets
   its own desk and changes to Done when it finishes.
3. **See every recent session.** Add `?all=1` to the office address, for
   example `http://127.0.0.1:PORT/?all=1`. It shows sessions from the last
   24 hours.

## Troubleshooting

- **The office is empty or misses a session.** Hooks load when a session
  starts. Start a new Claude Code session after installing the plugin.
- **`could not start the server`.** Check that `python3 --version` works and
  shows 3.8 or later, then run `/zero-office` again.
- **The page does not open.** Open it on the computer that runs Claude Code:
  the server listens on `127.0.0.1` only. Run `/zero-office` again to get the
  current address.

## Privacy

The plugin stores activity metadata on your computer and sends nothing
anywhere. See the [privacy policy](https://github.com/adriangallery/zero-office/blob/main/plugin/PRIVACY.md).

## Support

Report problems, including security ones, at
https://github.com/adriangallery/zero-office/issues. For security problems,
leave the sensitive details out and ask for a private contact.

## License

- Code: MIT, see `LICENSE`.
- ZERO artwork (`zero_office/web/zero.json`): CC BY-NC 4.0, by Tigre
  (@HalfxTiger) and https://adrianzero.com, see `LICENSE-ART`.

AdrianZERO / ZERO and its artwork are trademarks of Adrián and Tigre.
