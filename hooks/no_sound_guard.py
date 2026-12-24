#!/usr/bin/env python3
# Copyright 2026 Synergistic Solutions Unlimited LLC
# SPDX-License-Identifier: Apache-2.0
"""Refuse shell commands that play sound or change the volume on the host."""
import re
import sys

from hookio import main
from shellread import walk

NAME = "no-sound-guard"
DEFAULTS = {
    "sound_commands": ["afplay", "say", "play", "ffplay", "mpg123", "mpg321", "mpv", "vlc", "cvlc", "mplayer",
                       "aplay", "paplay", "pw-play", "espeak", "espeak-ng", "spd-say"],
    "media_extensions": ["mp3", "wav", "aif", "aiff", "m4a", "caf", "aac", "flac", "ogg", "opus", "mp4", "m4v",
                         "mov", "mkv", "webm"],
}
ADVICE = "Check the result silently, for example with a unit test, a log or the file's metadata."
SPOKEN = re.compile(r"\b(?:beep|say|play|playpause)\b|\bset\s+volume\b|\b(?:output|sound)\s+volume\b", re.I)
BELL = re.compile(r"\\a|\\0?07|\\x07|\x07")


def check(commands, config, tool_input):
    players = set(config["sound_commands"])
    media = tuple("." + e.lower().lstrip(".") for e in config["media_extensions"])
    for c in walk(commands):
        if c.name in players:
            if c.name == "say" and any(a == "-o" or a.startswith("--output-file") for a in c.args):
                continue  # writes a file instead of speaking
            return "`%s` plays sound" % c.name
        if c.name == "osascript":
            text = " ".join(c.args) + " " + (c.stdin.text if c.stdin else "")
            if SPOKEN.search(text):
                return "this AppleScript can play sound or change the volume"
        if c.name == "tput" and "bel" in c.args:
            return "`tput bel` rings the terminal bell"
        if c.name in ("printf", "echo") and any(w.text.startswith("/dev/tty") for _, w in c.redirects) \
                and BELL.search(" ".join(c.args)):
            return "this writes a bell character to the terminal"
        if c.name in ("open", "xdg-open") and any(a.lower().endswith(media) for a in c.args) and "-R" not in c.args:
            return "`%s` would play a media file" % c.name
    return None


if __name__ == "__main__":
    sys.exit(main(NAME, check, DEFAULTS, ADVICE))
