#!/usr/bin/env python3
"""PreToolUse hook that blocks file searches starting from the filesystem root."""

# hook は標準入力の JSON を読み、ツール呼び出しのたびに動くので、起動の遅い mise tasks ではなくスクリプトにする。
# permissions の deny は `find / ...` の前方一致しか書けず、`find -L /` や `sudo find /`・`bash -c` 経由を拾えないうえ、
# 拒否の理由を agent に返せないため、hook でコマンドを分解して判定する。
import json
import os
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
# find の -exec などの後ろは実行するコマンドの引数なので、検索の起点として見ない。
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
    "command",
    "exec",
    "xargs",
    "stdbuf",
}
PUNCTUATION = ";&|()<>\n`"


def is_root(word):
    return word in ("/*", "/.*") or (
        word.startswith("/") and os.path.normpath(word) in ("/", "//")
    )


def strip_wrappers(words):
    while words:
        name = os.path.basename(words[0])
        if "=" in words[0] and not words[0].startswith("="):
            words = words[1:]
        elif name in WRAPPERS:
            words = words[1:]
            while words and words[0].startswith("-"):
                words = words[1:]
        elif name == "timeout":
            words = words[1:]
            while words and words[0].startswith("-"):
                words = words[1:]
            words = words[1:]
        else:
            return words
    return words


def is_root_search(words):
    words = strip_wrappers(words)
    if not words:
        return False
    name = os.path.basename(words[0])
    args = words[1:]
    if name in SHELLS:
        for i, arg in enumerate(args):
            if (
                arg.startswith("-")
                and not arg.startswith("--")
                and "c" in arg
                and i + 1 < len(args)
            ):
                return blocks(args[i + 1])
        return False
    if name not in SEARCHERS:
        return False
    stops = FD_EXEC if name.startswith("fd") else FIND_EXEC
    for arg in args:
        if arg in stops:
            return False
        if is_root(arg) or (
            arg.startswith("--") and "=" in arg and is_root(arg.split("=", 1)[1])
        ):
            return True
    return False


def blocks(command):
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=PUNCTUATION)
        lexer.whitespace = " \t\r"
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        return False
    words = []
    for token in tokens + [";"]:
        if (
            token
            and all(c in PUNCTUATION for c in token)
            or token in ("$", "{", "}", "!", "then", "do", "else")
        ):
            if is_root_search(words):
                return True
            words = []
        elif ("$(" in token or "`" in token) and blocks(
            token.replace("$(", ";").replace("`", ";")
        ):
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
    except (ValueError, TypeError, AttributeError):
        return 0
    if isinstance(command, list) and all(isinstance(c, str) for c in command):
        command = shlex.join(command)
    # Claude Code の Grep・Glob ツールも path に / を渡すか、Glob の pattern を /** で始めるとディスク全体を走査する。
    path, pattern = tool.get("path"), tool.get("pattern")
    if not (
        (isinstance(command, str) and blocks(command))
        or (isinstance(path, str) and is_root(path))
        or (isinstance(pattern, str) and pattern.startswith("/**"))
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
