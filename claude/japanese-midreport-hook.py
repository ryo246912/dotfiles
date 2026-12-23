#!/usr/bin/env python3
# ツール呼び出しの直前に書いた途中報告が英語なら、以降の報告を日本語で書くよう Claude に伝える PostToolUse / PostToolUseFailure hook。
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
import time
from pathlib import Path

CONTEXT = (
    "japanese-midreport: ツール呼び出しの前に書いた途中報告が英語でした。\n"
    "{quoted}\n"
    "ユーザーは日本語での応答を求めています。以降の途中報告と最終回答は日本語で書いてください。"
    "この報告を今すぐ書き直す必要はありません。"
)
REQUIRED = ("DISABLED", "head", "is_mid_report_english")
TAIL_BYTES = 256 * 1024
WAIT_SECONDS = 1


def scan(lines: list[bytes], tool_use_id: str) -> tuple[list[str], bool] | None:
    # 1 つの応答は content のブロックごとに別のエントリとして記録されるので、エントリをまたいで直前のツール呼び出しからの本文を集める。
    # 戻り値の bool は、範囲内で区切り（直前のツール呼び出しかユーザーの発言）を見つけたか。
    pending: list[str] = []
    bounded = False
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict):
            continue
        if entry.get("type") == "user":
            pending = []
            bounded = True
            continue
        if entry.get("type") != "assistant":
            continue
        for block in entry.get("message", {}).get("content") or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                if block.get("id") == tool_use_id:
                    return pending, bounded
                pending = []
                bounded = True
            elif block.get("type") == "text":
                pending.append(block.get("text") or "")
            elif (
                block.get("type") == "thinking"
                and entry.get("thinkingDisplay") == "updates"
            ):
                pending.append(block.get("thinking") or "")
    return None


def report_before(path: str, tool_use_id: str) -> list[str] | None:
    # 対象のツール呼び出しは末尾付近にあるので、長い transcript を毎回先頭から読まないよう末尾から読む範囲を広げる。
    with open(path, "rb") as f:
        size = f.seek(0, 2)
        window = TAIL_BYTES
        while True:
            offset = max(size - window, 0)
            f.seek(offset)
            lines = f.read().splitlines()
            if offset:
                lines = lines[1:]
            found = scan(lines, tool_use_id)
            if found is not None and (found[1] or not offset):
                return found[0]
            if not offset:
                return None
            window *= 4


def wait_report(path: str, tool_use_id: str, wait: float) -> list[str]:
    # transcript への書き込みは hook の起動と非同期なので、対象のツール呼び出しが記録されるまで少し待つ。
    deadline = time.monotonic() + wait
    while True:
        texts = report_before(path, tool_use_id)
        if texts is not None:
            return texts
        if time.monotonic() >= deadline:
            return []
        time.sleep(0.1)


def warn(message: str) -> None:
    # 終了コード 0 の stderr は debug ログにしか出ず、判定が止まっても気づけないため、systemMessage でユーザーに見せる。
    print(json.dumps({"systemMessage": "japanese-midreport: " + message}))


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
    try:
        spec.loader.exec_module(module)
    except Exception as e:  # noqa: BLE001
        # japanese-guard の更新で読み込めなくなっても、ツール呼び出しのたびにエラーで止めないよう警告だけ出す。
        warn(
            f"{path} を読み込めません（{e!r}）。"
            "claude/japanese-midreport-hook.py を japanese-guard の現在の版に合わせてください。"
        )
        return None
    return module


def main() -> int:
    try:
        payload = json.loads(sys.stdin.buffer.read())
    except (UnicodeDecodeError, json.JSONDecodeError):
        return 0
    if not isinstance(payload, dict):
        return 0
    path = payload.get("agent_transcript_path") or payload.get("transcript_path")
    tool_use_id = payload.get("tool_use_id")
    if not path or not tool_use_id:
        return 0
    # subagent のツール呼び出しは親の transcript に載らないことがあり、待つとツール呼び出しのたびに遅れるので待たない。
    wait = (
        0
        if payload.get("agent_id") and not payload.get("agent_transcript_path")
        else WAIT_SECONDS
    )
    try:
        texts = [t for t in wait_report(path, tool_use_id, wait) if t.strip()]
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
        warn(
            f"japanese-guard に {', '.join(missing)} がありません。"
            "claude/japanese-midreport-hook.py を japanese-guard の現在の関数に合わせてください。"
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
                    "hookEventName": payload.get("hook_event_name") or "PostToolUse",
                    "additionalContext": CONTEXT.format(quoted=quoted),
                }
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
