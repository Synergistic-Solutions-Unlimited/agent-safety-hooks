# Copyright 2026 Synergistic Solutions Unlimited LLC
# SPDX-License-Identifier: Apache-2.0
"""Allow and refuse cases for every guard. The commands below are text; none of them is ever run."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HOOKS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks")
sys.path.insert(0, HOOKS)

import env_dump_guard  # noqa: E402
import focus_steal_guard  # noqa: E402
import no_sound_guard  # noqa: E402
import test_gate  # noqa: E402
import wait_loop_guard  # noqa: E402
from hookio import decide, load_config  # noqa: E402

CASES = {
    no_sound_guard: {
        "refuse": [
            "afplay ding.wav",
            "say done",
            "make && say 'build finished'",
            "bash -c 'afplay ding.wav'",
            "echo $(say hi)",
            "sudo -u me nohup say hi",
            "osascript -e 'beep 3'",
            "osascript -e 'set volume output volume 50'",
            "osascript <<'EOF'\nsay \"hello\"\nEOF",
            "tput bel",
            "printf '\\a' > /dev/tty",
            "open song.mp3",
            "find . -name '*.wav' -exec afplay {} \\;",
        ],
        "allow": [
            "echo 'say hello'",
            "git commit -m 'stop calling afplay'",
            "grep -rn afplay src",
            "command -v say",
            "say -o greeting.aiff hello",
            "cat > notes.txt <<'EOF'\nafplay ding.wav\nEOF",
            "osascript -e 'display notification \"done\"'",
            "open report.pdf",
            "ls -la  # say hi",
        ],
    },
    focus_steal_guard: {
        "refuse": [
            "open report.pdf",
            "open -a Safari",
            "open https://example.com",
            "open -a Notes --args -g",
            "osascript -e 'tell application \"Finder\" to activate'",
            "osascript -l JavaScript -e 'Application(\"Safari\").activate()'",
            "osascript -e 'tell application \"System Events\" to keystroke \"a\"'",
            "osascript <<'EOF'\ndisplay dialog \"hi\"\nEOF",
            "cliclick c:10,10",
            "code .",
            "screencapture -i shot.png",
            "sh -c 'open -a Safari'",
        ],
        "allow": [
            "open -g report.pdf",
            "open -ga Safari",
            "echo open report.pdf",
            "osascript -e 'display notification \"done\"'",
            "code --version",
            "screencapture -x shot.png",
            "python3 -c 'open(\"f.txt\")'",
            "xcrun simctl list",
        ],
    },
    env_dump_guard: {
        "refuse": [
            "env",
            "env | sort",
            "sudo env",
            "FOO=1 env",
            "env FOO=1",
            "printenv",
            "printenv API_TOKEN",
            "export",
            "export -p",
            "declare -p",
            "declare -p API_TOKEN",
            "set | grep PATH",
            "echo $API_TOKEN",
            "echo \"key: ${AWS_SECRET_ACCESS_KEY}\"",
            "printf '%s' \"$DB_PASSWORD\"",
            "cat <<EOF\n$API_TOKEN\nEOF",
            "cat <<< $API_TOKEN",
            "x=$(env)",
            "bash -c 'printenv'",
            "cat /proc/1/environ",
            "ps eww",
            "ps auxe",
            "ps -E -p 12",
        ],
        "allow": [
            "printenv PATH",
            "echo $HOME",
            "echo '$API_TOKEN'",
            "echo \\$API_TOKEN",
            "echo ${API_TOKEN:+set}",
            "[ -n \"$API_TOKEN\" ] && echo yes",
            "env FOO=1 make",
            "env -u FOO make",
            "export FOO=1",
            "declare -f",
            "set -euo pipefail",
            "cat <<'EOF'\n$API_TOKEN\nEOF",
            "ps -ef",
            "ps aux",
            "ps -o etime -p 12",
            "echo $MONKEY $KEYBOARD",
            "git commit -m 'explain env and printenv'",
        ],
    },
    wait_loop_guard: {
        "refuse": [
            "sleep 60",
            "sleep 2m",
            "sleep $N",
            "make; sleep 45",
            "while true; do sleep 5; done",
            "while true; do check && break; sleep 5; done",
            "until curl -s localhost; do sleep 1; done",
            "until test -f done.txt\ndo\n  sleep 2\ndone",
            "while sleep 5; do check; done",
            "while true; do bash -c 'sleep 5'; done",
            "while true || [ $SECONDS -lt 60 ]; do sleep 5; done",
            "while [ $SECONDS -lt 7200 ]; do sleep 5; done",
            "for i in {1..500}; do sleep 30; done",
            "for i in $(seq 1 500); do sleep 30; done",
            "timeout 7200 bash -c 'while true; do sleep 5; done'",
            "watch ls",
            "tail -f server.log",
            "tail -n 5 -F server.log | grep -m1 ready",
        ],
        "allow": [
            "sleep 5",
            "for i in {1..20}; do check && break; sleep 5; done",
            "for i in $(seq 20); do sleep 5; done",
            "for i in 1 2 3; do sleep 10; done",
            "timeout 300 bash -c 'until check; do sleep 5; done'",
            "timeout 60 tail -f server.log",
            "while [ $SECONDS -lt 300 ]; do check && break; sleep 5; done",
            "until [[ $SECONDS -ge 300 ]]; do sleep 5; done",
            "while read -r f; do sleep 1; done < list.txt",
            "while read -r f; do echo $f; done < list.txt",
            "tail -n 50 server.log",
            "echo 'while true; do sleep 99; done'",
            "while true; do check && break; done; sleep 5",
        ],
    },
    test_gate: {
        "refuse": [
            "pytest",
            "pytest tests/",
            "pytest -q -n 4",
            "python3 -m pytest -x",
            "poetry run pytest",
            "python -m unittest",
            "python -m unittest discover",
            "npm test",
            "npm run test",
            "yarn test",
            "npx jest",
            "npx vitest run",
            "npx --yes playwright test",
            "node --test",
            "go test ./...",
            "cargo test",
            "cargo test --release",
            "swift test",
            "swift test --parallel",
            "flutter test",
            "./gradlew test",
            "./gradlew :app:testDebugUnitTest",
            "xcodebuild test -scheme App",
            "cd app && bash -c 'pytest'",
        ],
        "allow": [
            "pytest tests/test_login.py",
            "pytest tests/test_login.py::test_ok",
            "pytest -k login",
            "pytest tests/unit",
            "pytest --collect-only",
            "python -m unittest tests.test_login",
            "npm test -- login.test.js",
            "yarn test login",
            "npx jest login",
            "npx vitest run src/login.test.ts",
            "npx playwright test login.spec.ts",
            "node --test login.test.js",
            "go test ./login",
            "go test ./... -run TestLogin",
            "cargo test login",
            "cargo test -p parser",
            "swift test --filter LoginTests",
            "flutter test test/login_test.dart",
            "./gradlew test --tests LoginTest",
            "xcodebuild test -scheme App -only-testing:AppTests/LoginTests",
            "xcodebuild build -scheme App",
            "pip install pytest",
            "npm run build",
            "git commit -m 'run pytest'",
        ],
    },
}


def verdict(guard, text, tool_input=None, **settings):
    config = dict(guard.DEFAULTS, on_unreadable="allow", **{})
    config.update(settings)
    return decide(guard.check, text, config, tool_input)


class Tables(unittest.TestCase):
    pass


def add(guard, kind, number, text):
    def case(self):
        reason = verdict(guard, text)
        (self.assertIsNotNone if kind == "refuse" else self.assertIsNone)(reason, "%r: %s" % (text, reason))
    setattr(Tables, "test_%s_%s_%02d" % (guard.__name__, kind, number), case)


for _guard, _kinds in CASES.items():
    for _kind, _texts in _kinds.items():
        for _n, _text in enumerate(_texts, 1):
            add(_guard, _kind, _n, _text)


class Settings(unittest.TestCase):
    def test_lists_and_limits_can_change(self):
        self.assertIsNotNone(verdict(no_sound_guard, "chime", sound_commands=["chime"]))
        self.assertIsNone(verdict(no_sound_guard, "say hi", sound_commands=["chime"]))
        self.assertIsNone(verdict(focus_steal_guard, "code .", window_commands=[]))
        self.assertIsNone(verdict(env_dump_guard, "echo $CSRF_TOKEN_NAME", allowed_names=["CSRF_TOKEN_NAME"]))
        self.assertIsNone(verdict(wait_loop_guard, "sleep 60", max_sleep_seconds=90))
        self.assertIsNone(verdict(test_gate, "cargo test", skip_runners=["cargo"]))

    def test_background_waits(self):
        background = {"run_in_background": True}
        self.assertIsNone(verdict(wait_loop_guard, "tail -f x.log", background))
        self.assertIsNotNone(verdict(wait_loop_guard, "tail -f x.log", background, allow_background=False))

    def test_unreadable_text(self):
        for text in ("echo 'open quote", "cat <<EOF\nno end", "echo $(date"):
            self.assertIsNone(verdict(env_dump_guard, text))
            self.assertIsNotNone(verdict(env_dump_guard, text, on_unreadable="refuse"))

    def test_example_config_matches_the_defaults(self):
        path = os.path.join(os.path.dirname(HOOKS), "examples", "guards.json")
        with open(path) as fh:
            self.assertEqual(set(json.load(fh)), {g.NAME for g in CASES})
        for guard in CASES:
            defaults = dict(guard.DEFAULTS, on_unreadable="allow")
            self.assertEqual(load_config(path, guard.NAME, guard.DEFAULTS), defaults)


class Protocol(unittest.TestCase):
    """Runs each guard as a hook would: JSON on stdin, exit code and stderr out."""

    def run_guard(self, guard, stdin, *args):
        return subprocess.run([sys.executable, os.path.join(HOOKS, guard.__name__ + ".py"), *args],
                              input=stdin, capture_output=True, text=True, timeout=20)

    def test_every_guard_allows_and_refuses(self):
        for guard, kinds in CASES.items():
            for kind, code in (("refuse", 2), ("allow", 0)):
                payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": kinds[kind][0]}})
                result = self.run_guard(guard, payload)
                self.assertEqual(result.returncode, code, (guard.NAME, kind, result.stderr))
                self.assertEqual(bool(result.stderr), code == 2)
                self.assertEqual(result.stdout, "")

    def test_cmd_field_and_argument_list(self):
        for command in ("say hi", ["bash", "-lc", "say hi"]):
            payload = json.dumps({"tool_name": "exec_command", "tool_input": {"cmd": command}})
            self.assertEqual(self.run_guard(no_sound_guard, payload).returncode, 2)

    def test_other_tools_pass(self):
        payload = json.dumps({"tool_name": "Read", "tool_input": {"file_path": "say.txt"}})
        self.assertEqual(self.run_guard(no_sound_guard, payload).returncode, 0)

    def test_bad_input_and_bad_config_exit_1(self):
        self.assertEqual(self.run_guard(no_sound_guard, "not json").returncode, 1)
        for body in ("{", '{"no-sound-guard": {"typo": []}}', '{"no-sound-guard": {"sound_commands": "say"}}'):
            with tempfile.NamedTemporaryFile("w", suffix=".json") as fh:
                fh.write(body)
                fh.flush()
                result = self.run_guard(no_sound_guard, "{}", "--config", fh.name)
            self.assertEqual(result.returncode, 1, body)
            self.assertIn("did not run", result.stderr)

    def test_check_option(self):
        self.assertEqual(self.run_guard(test_gate, "", "--check", "pytest").returncode, 2)


if __name__ == "__main__":
    unittest.main()
