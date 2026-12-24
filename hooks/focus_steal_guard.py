#!/usr/bin/env python3
# Copyright 2026 Synergistic Solutions Unlimited LLC
# SPDX-License-Identifier: Apache-2.0
"""Refuse shell commands that raise a window or take over the pointer or keyboard on macOS."""
import re
import sys

from hookio import main
from shellread import walk

NAME = "focus-steal-guard"
DEFAULTS = {
    "input_commands": ["cliclick", "xdotool"],
    "window_commands": ["xed", "code", "subl", "mate", "zed"],
}
ADVICE = "Use a command-line or background alternative, or ask the person at the computer."
SCRIPTED = re.compile(r"\bactivate\b|\bfrontmost\b|\bkeystroke\b|\bkey code\b|\bsystem events\b|"
                      r"\bdisplay (?:dialog|alert)\b|\bchoose (?:file|folder|from list)\b", re.I)
INFORMATIONAL = {"--version", "-v", "--help", "-h", "--list-extensions"}


def opens_in_foreground(args):
    """`open` takes focus unless -g is given. Everything after --args belongs to the opened app."""
    own = args[:args.index("--args")] if "--args" in args else args
    flags = "".join(a[1:] for a in own if re.fullmatch(r"-[A-Za-z]+", a))
    return bool(own) and "g" not in flags and "--background" not in own


def check(commands, config, tool_input):
    for c in walk(commands):
        if c.name == "open" and opens_in_foreground(c.args):
            return "`open` without -g brings an app to the front"
        if c.name == "osascript" and SCRIPTED.search(" ".join(c.args) + " " + (c.stdin.text if c.stdin else "")):
            return "this AppleScript raises a window or sends keyboard or pointer input"
        if c.name in config["input_commands"]:
            return "`%s` controls the pointer or keyboard" % c.name
        if c.name in config["window_commands"] and not (c.args and set(c.args) <= INFORMATIONAL):
            return "`%s` opens an editor window" % c.name
        if c.name == "screencapture" and any(re.fullmatch(r"-[A-Za-z]*[iwW][A-Za-z]*", a) for a in c.args):
            return "interactive `screencapture` takes the pointer"
    return None


if __name__ == "__main__":
    sys.exit(main(NAME, check, DEFAULTS, ADVICE))
