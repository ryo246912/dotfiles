#!/usr/bin/env python3
# ツール呼び出しの直前に書いた途中報告が英語なら、以降の報告を日本語で書くよう Claude に伝える PostToolUse hook。
# japanese-guard の Stop hook はターンの終わりにしか差し戻せず、ターン中は英語の途中報告が続くため、ツール呼び出しの
# たびに検査する。画面に出た報告は書き換えられないので、ここでは書き直させず、次の報告から日本語に戻させる。
# hook は標準入力の JSON を読み、ツール呼び出しのたびに動くので、起動の遅い mise tasks ではなくスクリプトにする。
#
# 英語かどうかの判定は japanese-guard の is_mid_report_english を使う。Stop hook と基準（JAPANESE_GUARD_* の環境変数を含む）を揃えるため。
# japanese-guard の取得先を探す mise where は遅いので、途中報告があるときだけ呼ぶ。
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

CONTEXT = (
    "japanese-midreport: ツール呼び出しの前に書いた途中報告が英語でした。\n"
    "{quoted}\n"
    "ユーザーは日本語での応答を求めています。以降の途中報告と最終回答は日本語で書いてください。"
    "この報告を今すぐ書き直す必要はありません。"
)
REQUIRED = ("DISABLED", "head", "is_mid_report_english")


def report_before(path: str, tool_use_id: str) -> list[str]:
    # 1 つの応答は content のブロックごとに別のエントリとして記録されるので、エントリをまたいで直前のツール呼び出しからの本文を集める。
    pending: list[str] = []
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not isinstance(entry, dict) or entry.get("type") != "assistant":
                continue
            for block in entry.get("message", {}).get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    if block.get("id") == tool_use_id:
                        return pending
                    pending = []
                elif block.get("type") == "text":
                    pending.append(block.get("text") or "")
                elif (
                    block.get("type") == "thinking"
                    and entry.get("thinkingDisplay") == "updates"
                ):
                    pending.append(block.get("thinking") or "")
    return []


def load_guard():
    try:
        root = subprocess.run(
            ["mise", "where", "http:claude-code-japanese-guard"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    path = Path(root) / "hooks" / "japanese-guard.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("japanese_guard", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    try:
        payload = json.loads(sys.stdin.buffer.read())
    except (UnicodeDecodeError, json.JSONDecodeError):
        return 0
    if not isinstance(payload, dict):
        return 0
    path = payload.get("transcript_path")
    tool_use_id = payload.get("tool_use_id")
    if not path or not tool_use_id:
        return 0
    try:
        texts = [t for t in report_before(path, tool_use_id) if t.strip()]
    except OSError:
        return 0
    if not texts:
        return 0
    guard = load_guard()
    if guard is None:
        return 0
    missing = [name for name in REQUIRED if not hasattr(guard, name)]
    if missing:
        # japanese-guard は main ブランチを追うため、更新で内部の関数名が変わることがある。毎回のツール呼び出しを
        # エラーで止めないよう、警告だけ出して通す。
        print(
            f"japanese-midreport: japanese-guard に {', '.join(missing)} がありません。"
            "claude/japanese-midreport-hook.py を japanese-guard の現在の関数に合わせてください。",
            file=sys.stderr,
        )
        return 0
    if guard.DISABLED:
        return 0
    hits = [guard.head(t) for t in texts if guard.is_mid_report_english(t)]
    if not hits:
        return 0
    quoted = "\n".join("- " + h for h in hits[:5])
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": CONTEXT.format(quoted=quoted),
                }
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
