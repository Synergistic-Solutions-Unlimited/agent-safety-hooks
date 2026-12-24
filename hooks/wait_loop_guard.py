#!/usr/bin/env python3
# Copyright 2026 Synergistic Solutions Unlimited LLC
# SPDX-License-Identifier: Apache-2.0
"""Refuse long sleeps and waits that have no deadline."""
import re
import sys

from hookio import main
from shellread import duration

NAME = "wait-loop-guard"
DEFAULTS = {"max_sleep_seconds": 30, "max_wait_seconds": 600, "allow_background": True}
ADVICE = "Give the wait a deadline, for example `for i in {1..20}; do CHECK && break; sleep 5; done`, " \
         "or run it as a background task."


def iterations(words):
    """How many times `for NAME in WORDS` runs, or None when the text does not say."""
    if len(words) < 2 or words[1] != "in":
        return None
    total = 0
    for w in words[2:]:
        span = re.fullmatch(r"\{(\d+)\.\.(\d+)\}", w)
        seq = re.fullmatch(r"\$\(\s*seq\s+(?:(\d+)\s+)?(\d+)\s*\)", w)
        if span:
            total += abs(int(span[2]) - int(span[1])) + 1
        elif seq:
            total += max(0, int(seq[2]) - int(seq[1] or 1) + 1)
        elif re.search(r"[$*?`\[{]", w):
            return None
        else:
            total += 1
    return total


def has_deadline(kind, condition, limit):
    """True for `while read ...` and for a condition that is only a $SECONDS test within the limit."""
    if len(condition) != 1:
        return False
    if kind == "while" and condition[0].name == "read":
        return True
    argv = [a for a in condition[0].argv if a not in ("[", "[[", "]", "]]", "test")]
    operators = ("-lt", "-le") if kind == "while" else ("-gt", "-ge")
    return len(argv) == 3 and argv[0] in ("$SECONDS", "${SECONDS}") and argv[1] in operators \
        and argv[2].isdigit() and int(argv[2]) <= limit


def scan(commands, config, bounded=False, endless=False, turns=1):
    """`bounded`: a timeout covers this text. `endless`: an enclosing loop has no deadline."""
    longest, limit = config["max_sleep_seconds"], config["max_wait_seconds"]
    loops = []  # one dict per open loop
    for c in commands:
        for word in c.keywords:
            if word in ("while", "until", "for", "select"):
                loops.append({"kind": word, "condition": [], "in_body": False, "endless": False,
                              "turns": iterations(c.header) if word == "for" else None})
            elif word == "do" and loops:
                loop = loops[-1]
                loop["in_body"] = True
                if loop["kind"] in ("while", "until"):
                    loop["endless"] = not has_deadline(loop["kind"], loop["condition"], limit)
            elif word == "done" and loops:
                loops.pop()
        if loops and not loops[-1]["in_body"] and c.words:
            loops[-1]["condition"].append(c)
        covered = bounded or (c.timeout is not None and c.timeout <= limit)
        no_end = endless or any(l["endless"] or (l["kind"] in ("while", "until") and not l["in_body"]) for l in loops)
        repeat = turns
        for l in loops:
            repeat *= l["turns"] or 1
        if c.name == "sleep":
            parts = [duration(a) for a in c.args]
            if not parts or None in parts:
                return "the length of this `sleep` is not a plain number"
            if sum(parts) > longest:
                return "`sleep` is longer than %g seconds" % longest
            if no_end and not covered:
                return "this loop sleeps with no deadline"
            if sum(parts) * repeat > limit and not covered:
                return "this loop can sleep for more than %g seconds in total" % limit
        if not covered:
            if c.name == "watch":
                return "`watch` never ends by itself"
            if c.name == "tail" and any(re.fullmatch(r"-[A-Za-z0-9]*[fF]|--follow(=.*)?|--retry", a) for a in c.args):
                return "`tail -f` never ends by itself"
        for child in c.children:
            reason = scan(child, config, covered, no_end, repeat)
            if reason:
                return reason
    return None


def check(commands, config, tool_input):
    if config["allow_background"] and tool_input.get("run_in_background") is True:
        return None
    return scan(commands, config)


if __name__ == "__main__":
    sys.exit(main(NAME, check, DEFAULTS, ADVICE))
