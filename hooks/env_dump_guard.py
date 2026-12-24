#!/usr/bin/env python3
# Copyright 2026 Synergistic Solutions Unlimited LLC
# SPDX-License-Identifier: Apache-2.0
"""Refuse shell commands that print the whole environment or a variable whose name looks like a secret."""
import re
import sys

from hookio import main
from shellread import walk

NAME = "env-dump-guard"
DEFAULTS = {
    "secret_name_pattern": r"TOKEN|SECRET|PASSW|CREDENTIAL|PRIVATE|COOKIE|(?:^|_)(?:KEY|APIKEY|AUTH|PASS|DSN)(?:_|$)",
    "allowed_names": [],
}
ADVICE = "Name the one harmless variable you need, for example `printenv PATH`, or test that a variable is set " \
         "without printing it: `[ -n \"$NAME\" ]`."


def ps_shows_environment(args):
    """`ps e...` (BSD style) and `ps -E` (macOS) print each process's environment."""
    skip = False
    for a in args:
        if skip:
            skip = False
            continue
        letters = a.lstrip("-")
        if not letters.isalpha():
            continue
        if "E" in letters if a.startswith("-") else "e" in letters:
            return True
        skip = letters[-1] in "opuUgGtC"
    return False


def dumps(c):
    """Reason when this command prints the whole environment."""
    args = c.args
    if c.name == "env" and not {"--help", "--version"} & set(args):
        return "`env` with no command prints the whole environment"
    if c.name == "printenv" and not [a for a in args if not a.startswith("-")]:
        return "`printenv` with no name prints the whole environment"
    if c.name == "set" and not args:
        return "`set` with no arguments prints every shell variable"
    if c.name in ("export", "declare", "typeset") and not [a for a in args if not a.startswith("-")]:
        if not any(a.startswith("-") and set(a) & set("fF") for a in args):
            return "`%s` with no name prints every variable" % c.name
    if c.name == "ps" and ps_shows_environment(args):
        return "these `ps` options print process environments"
    read = args + [w.text for op, w in c.redirects if op == "<"]
    if any(re.search(r"/proc/[^/]+/environ$", a) for a in read):
        return "/proc/*/environ holds a process's whole environment"
    return None


def check(commands, config, tool_input):
    pattern, allowed = re.compile(config["secret_name_pattern"], re.I), set(config["allowed_names"])

    def secret(names):
        return next((n for n in names if n not in allowed and pattern.search(n)), None)

    for c in walk(commands):
        reason = dumps(c)
        if reason:
            return reason
        names = []
        if c.name in ("echo", "printf", "print"):
            names = [v for w in c.words[1:] for v in w.variables]
        elif c.name in ("printenv", "export", "declare", "typeset"):
            if c.name == "printenv" or any(a.startswith("-") and "p" in a for a in c.args):
                names = [a for a in c.args if not a.startswith("-")]
        elif c.name in ("cat", "tee") and c.stdin:
            names = c.stdin.variables
        found = secret(names)
        if found:
            return "this prints $%s, which looks like a secret" % found
    return None


if __name__ == "__main__":
    sys.exit(main(NAME, check, DEFAULTS, ADVICE))
