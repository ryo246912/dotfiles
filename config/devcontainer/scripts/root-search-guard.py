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
SHELLS = {"bash", "sh", "zsh", "dash"}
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
    "exec",
    "xargs",
    "stdbuf",
}
KEYWORDS = {"$", "{", "}", "!", "if", "elif", "then", "else", "while", "until", "do"}
PUNCTUATION = ";&|()<>\n`"
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def is_root(word):
    return word in ("/*", "/.*") or (
        word.startswith("/") and os.path.normpath(word) in ("/", "//")
    )


def strip_heredocs(text):
    lines, body, ends = [], [], []
    for line in text.split("\n"):
        if not ends:
            lines.append(line)
            ends = [(m.group(1) == "-", m.group(3)) for m in HEREDOC.finditer(line)]
            continue
        body.append(line)
        if (line.lstrip("\t") if ends[0][0] else line) == ends[0][1]:
            ends.pop(0)
            body = []
    # 終端行が無いものは <<EOF に見えた別の文字列なので、本文として捨てずに検査する。
    return "\n".join(lines + body)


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


def scan(text):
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
        if c == "#" and quote is None and word_start:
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
        if c == '"':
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
            i for i, w in enumerate(words) if os.path.basename(w) in SEARCHERS | SHELLS
        ]
        return bool(rest) and is_root_search(words[rest[0] :], root_cwd)
    args = words[1:]
    if name in SHELLS:
        for i, arg in enumerate(args[:-1]):
            if arg.startswith("-") and not arg.startswith("--") and "c" in arg:
                return blocks(args[i + 1], root_cwd)
        return False
    if name not in SEARCHERS:
        return False
    stops = FD_EXEC if name.startswith("fd") else FIND_EXEC
    absolute = False
    for arg in args:
        if arg in stops:
            break
        value = arg.split("=", 1)[1] if arg.startswith("--") and "=" in arg else arg
        if is_root(value):
            return True
        absolute = absolute or value.startswith("/")
    return root_cwd and not absolute


def blocks(command, root_cwd=False):
    text, subs = scan(strip_heredocs(command))
    if any(blocks(body, root_cwd) for body in subs):
        return True
    try:
        lexer = shlex.shlex(text, posix=True, punctuation_chars=PUNCTUATION)
        lexer.whitespace = " \t\r"
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        return False
    words = []
    for token in tokens + [";"]:
        if (token and all(c in PUNCTUATION for c in token)) or token in KEYWORDS:
            if is_root_search(words, root_cwd):
                return True
            if words[:1] == ["cd"]:
                root_cwd = len(words) > 1 and is_root(words[1])
            words = []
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
