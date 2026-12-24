# 差分 task・対話適用・Git hook で同じ対象判定を共有するため、mise task 内への重複を避ける。
"""Vicinae の秘密値を差分から隠し、自動適用では一覧の更新を保留する。"""

import json
import os
import subprocess
import sys

PRIVATE_TARGETS = {
    os.path.expanduser(f"~/.local/share/vicinae/{kind}/{kind}.json")
    for kind in ("shortcuts", "snippets")
}


def main():
    action, *targets = sys.argv[1:]
    if action not in ("diff", "apply-auto") or (action == "apply-auto" and targets):
        raise ValueError("expected diff [target ...] or apply-auto")
    # status の reason やエラーには描画値が入り得るため、そのまま出力しない。
    result = subprocess.run(
        ["mise", "bootstrap", "dotfiles", "status", "--json", *targets],
        capture_output=True,
        text=True,
        check=True,
    )
    status = json.loads(result.stdout)
    if not isinstance(status, dict):
        raise TypeError("invalid status report")
    status = status.get("dotfiles", status)
    if not isinstance(status, dict):
        raise TypeError("invalid dotfiles report")
    selected = []
    show_private = os.environ.get("DOTFILES_SHOW_SENSITIVE_DIFF") == "1"
    for entry in status["files"] + status.get("edits", []):
        if entry.get("mode") in ("track", "track-local"):
            continue
        target = entry.get("target", entry.get("path"))
        if not isinstance(target, str):
            raise TypeError("missing target")
        private = os.path.normpath(os.path.expanduser(target)) in PRIVATE_TARGETS
        if private and action == "apply-auto":
            print(
                f"保留: {target}（Vicinae 終了後に mise run bootstrap:dotfiles:apply）", flush=True
            )
            continue
        if action == "diff" and private and not show_private:
            changed = entry["state"] != "applied"
            print(f"{target}: {'変更あり' if changed else '変更なし'}（内容は非表示）", flush=True)
            continue
        if target not in selected:
            selected.append(target)
    # 空の target で mise を呼ぶと全件が対象になるため、必ずここで止める。
    if not selected:
        return
    command = ["mise", "bootstrap", "dotfiles"]
    if action == "diff":
        command += ["diff"]
    else:
        command += ["apply", "--yes"]
        os.environ["MISE_HISTORY_ENABLED"] = "0"
    subprocess.run([*command, *selected], check=True)


if __name__ == "__main__":
    try:
        main()
    except (subprocess.CalledProcessError, ValueError, TypeError, KeyError, OSError):
        print(
            "error: dotfiles の状態取得または処理に失敗しました"
            "（秘密値保護のため詳細は非表示。mise bootstrap dotfiles status で対象の状態を確認）",
            file=sys.stderr,
        )
        sys.exit(1)
