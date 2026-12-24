#!/usr/bin/env python3
# Copyright 2026 Synergistic Solutions Unlimited LLC
# SPDX-License-Identifier: Apache-2.0
"""Refuse whole-suite test runs, so that an agent runs the tests for the code it changed."""
import os
import re
import sys

from hookio import main
from shellread import walk

NAME = "test-gate"
DEFAULTS = {
    "suite_paths": [".", "test", "tests", "Tests", "__tests__", "spec", "src", "e2e"],
    "skip_runners": [],
}
ADVICE = "Name the test file, or filter by test name."
INFORMATIONAL = {"--help", "-h", "--version", "--collect-only", "--co", "--listTests", "--list-tests", "--list"}

# Options whose next word is a value, not a test path.
VALUES = {
    "pytest": {"-n", "-p", "-c", "-o", "-W", "--rootdir", "--confcutdir", "--ignore", "--junitxml", "--cov-config"},
    "jest": {"-c", "--config", "--maxWorkers", "-w", "--rootDir", "--outputFile", "--reporters"},
    "vitest": {"-c", "--config", "-r", "--root", "--dir", "--outputFile", "--reporter"},
    "playwright": {"-c", "--config", "--project", "--reporter", "-j", "--workers", "--output"},
    "node": {"-r", "--require", "--import", "--test-reporter", "--test-reporter-destination"},
    "go": {"-o", "-coverprofile", "-timeout", "-count", "-tags"},
    "cargo": {"-p", "--package", "--features", "-F", "--target", "--target-dir", "--manifest-path", "-j", "--profile"},
    "flutter": {"-r", "--reporter", "-j", "--concurrency", "-d", "--coverage-path"},
}
# Options that narrow the run to named tests.
FILTERS = {
    "pytest": ("-k", "-m", "--lf", "--last-failed", "--deselect"),
    "jest": ("-t", "--testNamePattern", "--testPathPattern", "--testPathPatterns", "--findRelatedTests",
             "--onlyChanged", "-o"),
    "vitest": ("-t", "--testNamePattern", "--changed"),
    "playwright": ("-g", "--grep", "--last-failed", "--only-changed"),
    "node": ("--test-name-pattern",),
    "go": ("-run",),
    "cargo": ("--test", "-p", "--package"),
    "flutter": ("--name", "--plain-name"),
    "swift": ("--filter",),
    "gradle": ("--tests",),
    "unittest": ("-k", "-p", "--pattern"),
}


def runner(argv):
    """(runner, its arguments) when this command runs tests, else None."""
    name, args = argv[0].rsplit("/", 1)[-1], argv[1:]
    if name in ("npx", "bunx", "pnpx"):
        rest = [a for a in args if not a.startswith("-")]
        return runner(args[args.index(rest[0]):]) if rest else None
    if name in ("poetry", "uv", "bundle", "pnpm", "yarn", "npm") and args[:1] in (["run"], ["exec"]):
        rest = args[1:]
        while rest and rest[0].startswith("-"):
            rest = rest[1:]
        if name in ("pnpm", "yarn", "npm") and rest[:1] == ["test"]:
            return "script", rest[1:]
        return runner(rest) if rest else None
    if name in ("npm", "pnpm", "yarn") and args:
        if args[0] in ("test", "t"):
            return "script", args[1:]
        return runner(args) if args[0] in ("jest", "vitest", "playwright") else None
    if re.fullmatch(r"python[\d.]*", name) and "-m" in args[:-1]:
        module = args[args.index("-m") + 1]
        return (module, args[args.index("-m") + 2:]) if module in ("pytest", "unittest") else None
    if name in ("pytest", "py.test"):
        return "pytest", args
    if name == "jest":
        return "jest", args
    if name == "vitest":
        return "vitest", args[1:] if args[:1] and args[0] in ("run", "watch", "dev") else args
    if name == "node" and "--test" in args:
        return "node", [a for a in args if a != "--test"]
    if name in ("dart", "flutter") and args[:1] == ["test"]:
        return "flutter", args[1:]
    if name in ("playwright", "go", "cargo", "swift") and args[:1] == ["test"]:
        return name, args[1:]
    if name in ("gradle", "gradlew") and any(re.fullmatch(r"(?:.*:)?test(?:\w*UnitTest)?", a) for a in args):
        return "gradle", args
    if name == "xcodebuild" and {"test", "test-without-building"} & set(args):
        return "xcodebuild", args
    return None


def positionals(kind, args):
    skip = False
    for a in args:
        if skip:
            skip = False
        elif a == "--":
            return
        elif a.startswith("-"):
            skip = a in VALUES.get(kind, ())
        else:
            yield a


def is_targeted(kind, args, config):
    if INFORMATIONAL & set(args):
        return True
    if any(a == f or a.startswith(f + "=") for a in args for f in FILTERS.get(kind, ())):
        return True
    if kind == "xcodebuild":
        return any(a.startswith("-only-testing") for a in args)
    if kind == "script":  # `npm test -- path`, `yarn test path`
        args = [a for a in args if a != "--"]
    named = [a for a in positionals(kind, args) if os.path.normpath(a) not in config["suite_paths"]]
    if kind == "go":  # with no package, `go test` covers only the current directory
        return not any(a.endswith("...") for a in positionals(kind, args))
    if kind in ("swift", "gradle"):
        return False
    if kind == "unittest":
        return bool(named) and named[0] != "discover"
    if kind in ("pytest", "node", "flutter"):
        return any(re.search(r"[/.]|::", a) for a in named)
    return bool(named)


def check(commands, config, tool_input):
    for c in walk(commands):
        found = runner(c.argv) if c.words else None
        if found and found[0] not in config["skip_runners"] and not is_targeted(found[0], found[1], config):
            return "this `%s` command runs a whole test suite" % ("package.json test" if found[0] == "script" else found[0])
    return None


if __name__ == "__main__":
    sys.exit(main(NAME, check, DEFAULTS, ADVICE))
