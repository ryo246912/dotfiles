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
HEREDOC = re.compile(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def is_root(word):
    return word in ("/*", "/.*") or (
        word.startswith("/") and os.path.normpath(word) in ("/", "//")
    )


def strip_heredocs(text):
    lines, ends = [], []
    for line in text.split("\n"):
        if ends:
            if (line.lstrip("\t") if ends[0][0] else line) == ends[0][1]:
                ends.pop(0)
            continue
        lines.append(line)
        ends = [(m.group(1) == "-", m.group(3)) for m in HEREDOC.finditer(line)]
    return "\n".join(lines)


def substitutions(token):
    i = 0
    while i < len(token):
        if token.startswith("$(", i):
            depth, j = 1, i + 2
            while j < len(token) and depth:
                depth += {"(": 1, ")": -1}.get(token[j], 0)
                j += 1
            yield token[i + 2 : j - 1]
            i = j
        elif token[i] == "`":
            j = token.find("`", i + 1)
            if j < 0:
                return
            yield token[i + 1 : j]
            i = j + 1
        else:
            i += 1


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
    try:
        lexer = shlex.shlex(
            strip_heredocs(command), posix=True, punctuation_chars=PUNCTUATION
        )
        lexer.whitespace = " \t\r"
        lexer.whitespace_split = True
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
        elif any(blocks(body, root_cwd) for body in substitutions(token)):
            return True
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
