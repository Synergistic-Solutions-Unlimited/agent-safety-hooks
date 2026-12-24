# Copyright 2026 Synergistic Solutions Unlimited LLC
# SPDX-License-Identifier: Apache-2.0
"""Read shell text into the commands it would run, without running or expanding anything.

This covers the everyday parts of sh, bash and zsh: quoting, pipes, lists, here-documents,
command substitution, `sh -c`, `eval` and common prefix commands. It is not a full shell parser.
"""
import re
import shlex
from dataclasses import dataclass, field
from typing import List, Optional

SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
KEYWORDS = {"while", "until", "do", "done", "if", "then", "elif", "else", "fi", "esac", "!", "{", "}"}
HEADERS = {"for", "case", "select", "function"}

# Prefix commands that run another command, with their options that take a separate value.
WRAPPERS = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-T"},
    "env": {"-u", "-C", "-P", "-S"},
    "command": set(),
    "builtin": set(),
    "exec": {"-a"},
    "nohup": set(),
    "time": {"-f", "-o"},
    "nice": {"-n"},
    "caffeinate": {"-t", "-w"},
    "arch": set(),
    "timeout": {"-s", "-k", "--signal", "--kill-after"},
    "gtimeout": {"-s", "-k", "--signal", "--kill-after"},
    "xargs": {"-I", "-n", "-P", "-L", "-s", "-E", "-d", "-a", "-J", "-R"},
}
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*\+?=")
OPERATORS = ("&&", "||", ";;", "|&", ";", "|", "&", "\n", "(", ")")
REDIRECTS = ("&>>", "<<<", "<<-", "<<", ">>", ">|", ">&", "<&", "&>", ">", "<")
VARIABLE = re.compile(r"\$(?:([A-Za-z_]\w*)|\{!?([A-Za-z_]\w*)(:?\+)?)")
MAX_DEPTH = 8


class Unreadable(ValueError):
    """The text has an unclosed quote, bracket or here-document, or nests too deeply."""


@dataclass
class Word:
    text: str = ""
    active: str = ""  # the part where the shell would expand variables
    substitutions: List[str] = field(default_factory=list)

    @property
    def variables(self):
        """Names whose value is expanded here. `${NAME:+x}` never expands to the value of NAME."""
        return [a or b for a, b, plus in VARIABLE.findall(self.active) if not plus]


@dataclass
class Command:
    words: List[Word] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    header: Optional[List[str]] = None  # the words of a `for`, `case`, `select` or `function` line
    redirects: list = field(default_factory=list)  # (operator, Word)
    stdin: Optional[Word] = None  # here-document or here-string text
    timeout: Optional[float] = None  # seconds, from a `timeout N` prefix
    children: List[List["Command"]] = field(default_factory=list)

    @property
    def argv(self):
        return [w.text for w in self.words]

    @property
    def name(self):
        return self.words[0].text.rsplit("/", 1)[-1] if self.words else ""

    @property
    def args(self):
        return self.argv[1:]


def duration(text):
    """Seconds in a `sleep` or `timeout` value such as 30, 1.5m or 2h; None if it is not a literal."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([smhd]?)", text)
    return float(m[1]) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}[m[2]] if m else None


def _close(s, i, end):
    """Index of the character that closes the substitution whose body starts at i."""
    depth, quote = 1, None
    while i < len(s):
        c = s[i]
        if c == "\\" and quote != "'":
            i += 2
            continue
        if quote:
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif end == "`":
            if c == "`":
                return i
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if not depth:
                return i
        i += 1
    raise Unreadable("unclosed command substitution")


def _expandable(text):
    """A Word for here-document text, where quotes are plain characters but expansions still happen."""
    word, i, plain = Word(text=text), 0, []
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text.startswith("$(", i) or text[i] == "`":
            start = i + (2 if text[i] == "$" else 1)
            stop = _close(text, start, ")" if text[i] == "$" else "`")
            if not text.startswith("$((", i):
                word.substitutions.append(text[start:stop])
            i = stop + 1
            continue
        plain.append(text[i])
        i += 1
    word.active = "".join(plain)
    return word


def _tokens(s):
    """Yield ("op", text), ("redirect", text) and ("word", Word)."""
    out, word, quote, i, waiting = [], None, None, 0, []

    def flush():
        nonlocal word
        if word is not None:
            out.append(("word", word))
        word = None

    while i < len(s):
        c = s[i]
        if quote == "'":
            if c == "'":
                quote = None
            else:
                word.text += c
            i += 1
            continue
        if c == "\\":
            if s[i + 1:i + 2] == "\n":
                i += 2
                continue
            word = word or Word()
            nxt = s[i + 1:i + 2]
            word.text += nxt if not quote or nxt in '$`"\\' else c + nxt
            i += 2
            continue
        if s.startswith("$(", i) or c == "`" or (not quote and re.match(r"[<>]\(", s[i:i + 2])):
            word = word or Word()
            start = i + (1 if c == "`" else 2)
            stop = _close(s, start, "`" if c == "`" else ")")
            if not s.startswith("$((", i):
                word.substitutions.append(s[start:stop])
            word.text += s[i:stop + 1]
            i = stop + 1
            continue
        if quote:
            if c == '"':
                quote = None
            else:
                word.text += c
                word.active += c
            i += 1
            continue
        if c in "'\"":
            word, quote = word or Word(), c
            i += 1
            continue
        if c in " \t\r":
            flush()
            i += 1
            continue
        if c == "#" and word is None:
            end = s.find("\n", i)
            i = len(s) if end < 0 else end
            continue
        redirect = next((r for r in REDIRECTS if s.startswith(r, i)), None)
        if redirect:
            if word is not None and word.text.isdigit():
                word = None  # a file-descriptor number such as the 2 in 2>file
            flush()
            i += len(redirect)
            if redirect in ("<<", "<<-"):
                m = re.compile(r"[ \t]*((?:'[^'\n]*'|\"[^\"\n]*\"|\\.|[^\s;|&()<>'\"\\])+)").match(s, i)
                if not m:
                    raise Unreadable("here-document without a delimiter")
                body = Word()
                waiting.append((body, "".join(shlex.split(m[1])), redirect == "<<-", bool(re.search(r"['\"\\]", m[1]))))
                out += [("redirect", "<<"), ("word", body)]
                i = m.end()
            else:
                out.append(("redirect", redirect))
            continue
        operator = next((o for o in OPERATORS if s.startswith(o, i)), None)
        if operator:
            flush()
            out.append(("op", operator))
            i += len(operator)
            if operator == "\n":
                for body, delimiter, tabs, quoted in waiting:
                    lines = []
                    while True:
                        if i >= len(s):
                            raise Unreadable("unclosed here-document")
                        end = s.find("\n", i)
                        end = len(s) if end < 0 else end
                        line, i = s[i:end], end + 1
                        line = line.lstrip("\t") if tabs else line
                        if line == delimiter:
                            break
                        lines.append(line)
                    text = "\n".join(lines)
                    found = Word(text=text) if quoted else _expandable(text)
                    body.text, body.active, body.substitutions = found.text, found.active, found.substitutions
                    # The next command starts on a new line.
                    out.append(("op", "\n"))
                waiting = []
            continue
        word = word or Word()
        word.text += c
        word.active += c
        i += 1
    if quote:
        raise Unreadable("unclosed quote")
    if waiting:
        raise Unreadable("unclosed here-document")
    flush()
    return out


def _unwrap(command):
    """Drop assignments and prefix commands, so that words[0] is the program that runs."""
    words = command.words
    while words:
        if ASSIGNMENT.match(words[0].text):
            if len(words) == 1:
                words = []
                break
            words = words[1:]
            continue
        name = words[0].text.rsplit("/", 1)[-1]
        if name not in WRAPPERS or (name == "command" and words[1:] and re.fullmatch(r"-[pvV]*[vV]", words[1].text)):
            break
        rest = words[1:]
        while rest and rest[0].text.startswith("-"):
            rest = rest[2 if rest[0].text in WRAPPERS[name] else 1:]
        if name in ("timeout", "gtimeout") and rest:
            command.timeout, rest = duration(rest[0].text), rest[1:]
        while name in ("env", "sudo") and rest and ASSIGNMENT.match(rest[0].text):
            rest = rest[1:]
        if not rest:
            break  # nothing left to run: keep the prefix itself, for example a bare `env`
        words = rest
    command.words = words


def _finish(command, depth):
    every = command.words + [w for _, w in command.redirects]
    for word in every:
        for body in word.substitutions:
            command.children.append(parse(body, depth + 1))
    while command.words and command.words[0].text in KEYWORDS:
        command.keywords.append(command.words.pop(0).text)
    if command.words and command.words[0].text in HEADERS:
        command.keywords.append(command.words[0].text)
        command.header, command.words = command.argv[1:], []
    _unwrap(command)
    name, args = command.name, command.args
    if name in SHELLS:
        flag = next((i for i, a in enumerate(args) if re.fullmatch(r"-[A-Za-z]*c", a)), None)
        if flag is not None and flag + 1 < len(args):
            command.children.append(parse(args[flag + 1], depth + 1))
        elif command.stdin is not None:
            command.children.append(parse(command.stdin.text, depth + 1))
    elif name == "eval":
        command.children.append(parse(" ".join(args), depth + 1))
    elif name == "find":
        for i, a in enumerate(args):
            if a in ("-exec", "-execdir", "-ok", "-okdir"):
                run = []
                for w in command.words[i + 2:]:
                    if w.text in (";", "+"):
                        break
                    run.append(w)
                inner = Command(words=run)
                _finish(inner, depth + 1)
                command.children.append([inner])
    return command


def parse(text, depth=0):
    """List of Commands in order. Raises Unreadable when the text cannot be split reliably."""
    if depth > MAX_DEPTH:
        raise Unreadable("nested too deeply")
    commands, current, redirect = [], Command(), None
    for kind, value in _tokens(text) + [("op", ";")]:
        if kind == "redirect":
            redirect = value
        elif kind == "word":
            if redirect:
                current.redirects.append((redirect, value))
                if redirect in ("<<", "<<<"):
                    current.stdin = value
                redirect = None
            else:
                current.words.append(value)
        else:
            redirect = None
            if current.words or current.redirects:
                commands.append(_finish(current, depth))
            current = Command()
    return commands


def walk(commands):
    """Every command, including those inside substitutions, `sh -c`, `eval` and `find -exec`."""
    for command in commands:
        yield command
        for child in command.children:
            yield from walk(child)
