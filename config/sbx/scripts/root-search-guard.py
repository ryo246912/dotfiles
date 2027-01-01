#!/usr/bin/env python3
"""PreToolUse hook that blocks file searches starting from the filesystem root."""

# hook は標準入力の JSON を読み、ツール呼び出しのたびに動くので、起動の遅い mise tasks ではなくスクリプトにする。
# permissions の deny は `find / ...` の前方一致しか書けず、`find -L /` や `sudo find /`・`bash -c` 経由を拾えないうえ、
# 拒否の理由を agent に返せないため、hook でコマンドを分解して判定する。
import json
import os
import re
import shlex
import sys
from itertools import takewhile

REASON = (
    "root-search-guard: ルート（/）からのファイル全体検索（find / bfs / fd）は禁止しています。"
    "ディスク全体を走査して I/O を占有し、同じマシンの sandbox や install が極端に遅くなるためです。"
    "リポジトリ配下なら `git ls-files` / `git grep` で探してください。"
    "ライブラリや実行ファイルは `ldconfig -p`・`pkg-config --variable=libdir <pkg>`・`python -c 'import x; print(x.__file__)'`・"
    "`mise where <tool>`・`which` などで場所を確認し、見当を付けたディレクトリに絞って探してください。"
)
SEARCHERS = {"find", "gfind", "bfs", "fd", "fdfind"}
FIND_EXEC = {"-exec", "-execdir", "-ok", "-okdir"}
FD_EXEC = {"-x", "--exec", "-X", "--exec-batch"}
FIND_OPTIONS = {"-H", "-L", "-P"}
SHELLS = {"bash", "sh", "zsh", "dash"}
SHELL_LINE = re.compile(r"(?:^|[\s;&|(])(?:\S*/)?(?:bash|sh|zsh|dash)(?:\s|$)")
WRAPPERS = {
    "sudo",
    "doas",
    "env",
    "nice",
    "ionice",
    "nohup",
    "time",
    "timeout",
    "command",
    "builtin",
    "exec",
    "xargs",
    "stdbuf",
}
KEYWORDS = {"$", "{", "}", "!", "if", "elif", "then", "else", "while", "until", "do"}
PUNCTUATION = ";&|()<>\n`"
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def is_root(word):
    return word.startswith("/") and bool(
        re.fullmatch(r"//?(\.?\*+)?", os.path.normpath(word))
    )


def strip_heredocs(text):
    lines, body, ends, scripts, expanded = [], [], [], [], []
    for line in text.split("\n"):
        if not ends:
            lines.append(line)
            shell = bool(SHELL_LINE.search(line))
            ends = [
                (m.group(1) == "-", m.group(3), shell, not m.group(2))
                for m in HEREDOC.finditer(line)
            ]
            continue
        dash, end, shell, unquoted = ends[0]
        if (line.lstrip("\t") if dash else line) == end:
            (scripts if shell else expanded if unquoted else []).append("\n".join(body))
            ends.pop(0)
            body = []
            continue
        body.append(line)
    # 終端行が無いものは <<EOF に見えた別の文字列なので、本文として捨てずに検査する。
    return "\n".join(lines + body), scripts, expanded


def closing_paren(text, start):
    depth, quote, i = 1, None, start
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\" and quote == '"':
                i += 1
            elif c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if not depth:
                return i
        i += 1
    return len(text)


def scan(text, heredoc=False):
    out, subs, quote, word_start, i = [], [], None, True, 0
    while i < len(text):
        c = text[i]
        if quote == "'":
            out.append(c)
            quote = None if c == "'" else quote
            i += 1
            continue
        if c == "\\" and i + 1 < len(text):
            if text[i + 1] != "\n":
                out.append(text[i : i + 2])
            word_start = False
            i += 2
            continue
        if c == "#" and quote is None and word_start and not heredoc:
            while i < len(text) and text[i] != "\n":
                i += 1
            continue
        if text.startswith("$(", i) and not text.startswith("$((", i):
            end = closing_paren(text, i + 2)
            subs.append(text[i + 2 : end])
            out.append(text[i : end + 1])
            i, word_start = end + 1, False
            continue
        if c == "`":
            end = text.find("`", i + 1)
            end = len(text) if end < 0 else end
            subs.append(text[i + 1 : end])
            out.append(text[i : end + 1])
            i, word_start = end + 1, False
            continue
        if heredoc:
            pass
        elif c == '"':
            quote = None if quote == '"' else '"'
        elif c == "'" and quote is None:
            quote = "'"
        out.append(c)
        word_start = quote is None and (c.isspace() or c in ";&|()<>")
        i += 1
    return "".join(out), subs


def is_root_search(words, root_cwd):
    while words and "=" in words[0] and not words[0].startswith("="):
        words = words[1:]
    if not words:
        return False
    name = os.path.basename(words[0])
    if name in WRAPPERS:
        rest = [
            i
            for i, w in enumerate(words)
            if os.path.basename(w) in SEARCHERS | SHELLS | {"eval"}
        ]
        return bool(rest) and is_root_search(words[rest[0] :], root_cwd)
    args = words[1:]
    if name == "eval":
        return blocks(" ".join(args[1:] if args[:1] == ["--"] else args), root_cwd)
    if name in SHELLS:
        for i, arg in enumerate(args[:-1]):
            if arg.startswith("-") and not arg.startswith("--") and "c" in arg:
                return blocks(args[i + 1], root_cwd)
        return False
    if name not in SEARCHERS:
        return False
    stops = FD_EXEC if name.startswith("fd") else FIND_EXEC
    for i, arg in enumerate(args):
        if arg in stops:
            command = list(takewhile(lambda w: w not in (";", "+"), args[i + 1 :]))
            if is_root_search(command, root_cwd):
                return True
            args = args[:i]
            break
    if name in ("find", "gfind"):
        paths, options = [], iter(args)
        for arg in options:
            if arg in FIND_OPTIONS or arg == "--" or re.fullmatch(r"-O\d*", arg):
                continue
            if arg == "-D":
                next(options, None)
                continue
            if arg.startswith("-") or arg in ("(", "!"):
                break
            paths.append(arg)
        return any(is_root(p) for p in paths) or (
            root_cwd and not any(p.startswith("/") for p in paths)
        )
    absolute = False
    for arg in args:
        value = arg.split("=", 1)[1] if arg.startswith("--") and "=" in arg else arg
        if is_root(value):
            return True
        absolute = absolute or value.startswith("/")
    return root_cwd and not absolute


def blocks(command, root_cwd=False):
    text, scripts, expanded = strip_heredocs(command)
    text, subs = scan(text)
    subs += [sub for body in expanded for sub in scan(body, heredoc=True)[1]]
    if any(blocks(body, root_cwd) for body in scripts + subs):
        return True
    try:
        text = re.sub(r"\$(?=['\"])", "", text)
        lexer = shlex.shlex(text, posix=True, punctuation_chars=PUNCTUATION)
        lexer.whitespace = " \t\r"
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        return False
    words, inputs, redirect = [], [], None
    for token in tokens + [";"]:
        punctuation = bool(token) and all(c in PUNCTUATION for c in token)
        if redirect and not punctuation:
            if redirect == "<<<":
                inputs.append(token)
            redirect = None
            continue
        redirect = None
        if punctuation and set(token) <= set("<>&") and set(token) & set("<>"):
            if words and words[-1].isdigit():
                words.pop()
            redirect = token
            continue
        if punctuation or token in KEYWORDS:
            if is_root_search(words, root_cwd):
                return True
            if any(os.path.basename(w) in SHELLS for w in words) and any(
                blocks(i, root_cwd) for i in inputs
            ):
                return True
            if words[:1] == ["cd"]:
                rest = words[1:]
                while rest and rest[0].startswith("-") and rest[0] != "-":
                    if rest.pop(0) == "--":
                        break
                root_cwd = bool(rest) and is_root(rest[0])
            words, inputs = [], []
        else:
            words.append(token)
    return False


def main():
    copilot = "--copilot" in sys.argv[1:]
    try:
        event = json.load(sys.stdin)
        copilot = copilot or "toolArgs" in event
        tool = event.get("tool_input", event.get("toolArgs", {}))
        if isinstance(tool, str):
            tool = json.loads(tool)
        command = tool.get("command", tool.get("cmd", ""))
        root_cwd = any(
            is_root(str(d)) for d in (tool.get("workdir"), event.get("cwd")) if d
        )
    except (ValueError, TypeError, AttributeError):
        return 0
    if isinstance(command, list) and all(isinstance(c, str) for c in command):
        command = shlex.join(command)
    path, pattern = tool.get("path"), tool.get("pattern")
    if not (
        (isinstance(command, str) and blocks(command, root_cwd))
        or (isinstance(path, str) and is_root(path))
        or (
            event.get("tool_name") == "Glob"
            and isinstance(pattern, str)
            and re.match(r"/(\*|\*\*)/", pattern + "/")
        )
    ):
        return 0
    if copilot:
        print(
            json.dumps(
                {"permissionDecision": "deny", "permissionDecisionReason": REASON},
                ensure_ascii=False,
            )
        )
        return 0
    print(REASON, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
