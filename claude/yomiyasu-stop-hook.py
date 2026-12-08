#!/usr/bin/env python3
# Claude の最後の応答を yomiyasu の lint に通し、英語の術語を無理に和訳した語（版、台帳、背景実行など）があれば
# 1 ターンに 1 回だけ書き直させる Stop hook。
#
# yomiyasu の lint は APM で配布した skill のものを使う。skill は追加アカウントと sbx へ skills ディレクトリごと
# 共有されるので、mise で別に取得しない（バージョンも skill と揃う）。
# 文体の規則（読点や長文など）は応答では誤検知が多いので、術語の規則だけを拾う。
# 語の一覧は dotfiles の config/yomiyasu/words を使う。devcontainer では ~/.config が配置されないため、
# hook の実体（dotfiles の checkout）から探す。
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

RULES = {"translated_term", "calque", "slop_vocabulary", "project_term"}
MAX_FINDINGS = 10
WORDS = Path(__file__).resolve().parents[1] / "config" / "yomiyasu" / "words"


def find_lint() -> Path | None:
    for base in (os.environ.get("CLAUDE_CONFIG_DIR"), str(Path.home() / ".claude")):
        if not base:
            continue
        path = Path(base) / "skills" / "yomiyasu" / "scripts" / "yomiyasu_lint.py"
        if path.is_file():
            return path
    return None


def main() -> int:
    if os.environ.get("YOMIYASU_STOP_HOOK_DISABLE") == "1":
        return 0
    try:
        payload = json.loads(sys.stdin.buffer.read())
    except (UnicodeDecodeError, json.JSONDecodeError):
        return 0
    # block 後の再停止では通す。通さないと、残してよい語でも書き直しを繰り返す。
    if payload.get("stop_hook_active"):
        return 0
    message = payload.get("last_assistant_message") or ""
    if not any("぀" <= ch <= "ヿ" or "一" <= ch <= "鿿" for ch in message):
        return 0
    lint = find_lint()
    if lint is None:
        return 0

    cwd = payload.get("cwd")
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                str(lint),
                "--json",
                *(["--words", str(WORDS)] if WORDS.is_dir() else []),
                "-",
            ],
            input=message.encode(),
            capture_output=True,
            timeout=10,
            check=False,
            cwd=cwd if cwd and os.path.isdir(cwd) else None,
        )
        findings = json.loads(result.stdout).get("findings", [])
    except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError, json.JSONDecodeError):
        return 0

    hits = [f for f in findings if f.get("rule") in RULES]
    if not hits:
        return 0
    lines = [
        f"- {f.get('snippet', '').strip()}\n  {f.get('message', '').strip()}"
        for f in hits[:MAX_FINDINGS]
    ]
    if len(hits) > MAX_FINDINGS:
        lines.append(f"- ほか {len(hits) - MAX_FINDINGS} 件")
    reason = (
        "yomiyasu: 直前の応答に、英語の術語を無理に和訳した可能性のある語があります。\n"
        + "\n".join(lines)
        + "\n\n該当する語は、開発現場で定着したカタカナ語か英語（`` ` `` で囲む）に直し、応答全体を書き直してください。"
        "文脈上その語が正しい場合は、書き直さずに同じ内容で終えてかまいません。"
    )
    # ロケールに依らず出力できるよう、非 ASCII は \u でエスケープする。
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
