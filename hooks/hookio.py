# Copyright 2026 Synergistic Solutions Unlimited LLC
# SPDX-License-Identifier: Apache-2.0
"""Shared PreToolUse plumbing: arguments, config, hook input and exit codes.

Exit codes: 0 allow, 2 refuse (reason on stderr), 1 the guard could not run (error on stderr).
"""
import argparse
import json
import shlex
import sys

from shellread import Unreadable, parse


class ConfigError(ValueError):
    pass


def load_config(path, name, defaults):
    """Defaults overlaid with this guard's section of the JSON config. A list replaces the default list."""
    config = dict(defaults, on_unreadable="allow")
    if path is None:
        return config
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as e:
        raise ConfigError("cannot read config %s: %s" % (path, e))
    section = data.get(name, {}) if isinstance(data, dict) else None
    if not isinstance(section, dict):
        raise ConfigError("config must map guard names to objects")
    for key, value in section.items():
        if key not in config:
            raise ConfigError("%s: unknown setting %r" % (name, key))
        default = config[key]
        number = isinstance(default, (int, float)) and not isinstance(default, bool)
        same = isinstance(value, (int, float)) and not isinstance(value, bool) if number else type(value) is type(default)
        if not same or (isinstance(value, list) and not all(isinstance(v, str) for v in value)):
            raise ConfigError("%s: wrong type for %r" % (name, key))
        config[key] = value
    if config["on_unreadable"] not in ("allow", "refuse"):
        raise ConfigError("%s: on_unreadable must be allow or refuse" % name)
    return config


def command_text(tool_input):
    """The shell command in a hook payload: `command` or `cmd`, as a string or an argument list."""
    if not isinstance(tool_input, dict):
        return ""
    value = tool_input.get("command", tool_input.get("cmd", ""))
    if isinstance(value, list):
        return shlex.join(str(v) for v in value)
    return value if isinstance(value, str) else ""


def decide(check, text, config, tool_input=None):
    """Reason to refuse, or None. `check(commands, config, tool_input)` gets the parsed commands."""
    try:
        commands = parse(text)
    except Unreadable as e:
        return "the command could not be read (%s)" % e if config["on_unreadable"] == "refuse" else None
    return check(commands, config, tool_input or {})


def main(name, check, defaults, advice, argv=None):
    ap = argparse.ArgumentParser(prog=name, description="PreToolUse guard. Reads the hook JSON on stdin.")
    ap.add_argument("--config", help="JSON config file")
    ap.add_argument("--check", metavar="COMMAND", help="judge this text instead of stdin; it is never run")
    args = ap.parse_args(argv)
    try:
        config = load_config(args.config, name, defaults)
        if args.check is not None:
            tool_input = {"command": args.check}
        else:
            payload = json.load(sys.stdin)
            tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
        reason = decide(check, command_text(tool_input), config, tool_input if isinstance(tool_input, dict) else {})
    except Exception as e:
        print("%s did not run: %s" % (name, e), file=sys.stderr)
        return 1
    if reason:
        print("%s refused: %s. %s" % (name, reason, advice), file=sys.stderr)
        return 2
    return 0
