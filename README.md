# agent-safety-hooks

Small PreToolUse hooks for Claude Code and Codex. Each one reads a shell command before the agent runs it, and refuses a few kinds that tend to cause trouble by accident.

**These are guardrails against accidents, not a security boundary.** An agent, or anyone else, who wants to get around them can. For real isolation, use a sandbox, a separate user account or a virtual machine, and keep secrets out of the agent's environment.

| Hook | Refuses, for example |
|---|---|
| `no_sound_guard.py` | `afplay`, `say`, AppleScript that beeps or changes the volume, opening a media file |
| `focus_steal_guard.py` | `open` without `-g`, AppleScript that activates an app or types keys, editor windows (macOS) |
| `env_dump_guard.py` | `env`, `printenv`, `export -p`, or `echo $API_TOKEN` |
| `wait_loop_guard.py` | long sleeps, `while true; do ...; sleep 5; done`, `tail -f`, `watch` |
| `test_gate.py` | a whole test suite (`pytest`, `npm test`, `cargo test` and others) with no file or filter |

The hooks look at the commands that would run, including inside `bash -c`, `$(...)` and `eval`. Text in a commit message or a `grep` pattern doesn't count.

## Install

You need Python 3.9 or later. There are no other dependencies, and the hooks don't use the network.

1. Clone this repository somewhere the agent doesn't normally edit.
2. Copy the entries you want from an example into your own settings, and replace `/path/to`:
   - Claude Code: [`examples/claude-settings.json`](examples/claude-settings.json) goes in `~/.claude/settings.json` or a project's `.claude/settings.json`.
   - Codex: [`examples/codex-hooks.json`](examples/codex-hooks.json) goes in `~/.codex/hooks.json`. Hook support varies by Codex version, so check that yours reads this file.
3. Try one by hand. The text after `--check` is judged, never run:

   ```
   python3 hooks/no_sound_guard.py --check 'say hello'; echo $?
   ```

Exit codes: `0` allows, `2` refuses with a reason on stderr, and `1` means the hook couldn't run (bad config or input). In Claude Code, exit code `1` shows an error but doesn't stop the command.

## Configure

`--config` is optional. [`examples/guards.json`](examples/guards.json) lists every setting with its default value. Leave out anything you don't want to change. A list replaces the default list.

| Hook | Setting | Meaning |
|---|---|---|
| all | `on_unreadable` | `allow` (default) or `refuse` a command the hook can't read, such as one with an unclosed quote |
| `no-sound-guard` | `sound_commands`, `media_extensions` | programs that play sound; file types that `open` would play |
| `focus-steal-guard` | `input_commands`, `window_commands` | programs that control the pointer or keyboard; programs that open a window |
| `env-dump-guard` | `secret_name_pattern`, `allowed_names` | regular expression for names that look secret; names to allow anyway |
| `wait-loop-guard` | `max_sleep_seconds`, `max_wait_seconds`, `allow_background` | longest single sleep; longest wait in total; allow waits in Claude Code background tasks |
| `test-gate` | `suite_paths`, `skip_runners` | paths that count as the whole suite; runners to ignore, such as `cargo` |

## Limits

- The hooks read shell text only. They don't look inside script files, programs, or code passed to Python, Node and similar.
- The shell reader covers common syntax, not all of it. Expect some misses and some wrong refusals.
- An agent that can edit your settings or `guards.json` can change or remove the hooks.
- `env_dump_guard.py` goes by variable names. It can't tell what a value holds.

## Tests

```
python3 tests/test_guards.py
```

The tests pass commands to the hooks as text and don't run them.

## Contributing

Pull requests are closed for now. For security problems, see [SECURITY.md](SECURITY.md).

## License

Copyright 2026 Synergistic Solutions Unlimited LLC. Licensed under the [Apache License 2.0](LICENSE).

Unofficial. Not affiliated with or endorsed by Anthropic, OpenAI or Apple. Product names belong to their owners.
