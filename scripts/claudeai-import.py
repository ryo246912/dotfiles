#!/usr/bin/env python3
# JSONL の変換・検証を TOML 内に埋め込むと読みづらいため、mise task ではなく単独スクリプトにする。
"""claude.ai の conversations.json を Claude Code のローカルセッションに変換する。"""

import argparse
import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path

# 非公開の保存形式なので、動作確認した形式に固定する。
VERSION = "2.1.292"


def text_of(message):
    return "\n".join(
        block.get("text", "")
        for block in (message.get("content") or [])
        if block.get("type") == "text" and block.get("text")
    ).strip()


def convert(conversation, project, cwd):
    sid = conversation["uuid"]
    # 入力値をファイル名に使うため、出力先の外を指せない UUID に限定する。
    uuid.UUID(sid)
    path = project / f"{sid}.jsonl"
    if path.exists():
        return 0
    lines = [{
        "type": "custom-title",
        "customTitle": conversation.get("name") or "(untitled)",
        "sessionId": sid,
    }]
    parent = None
    for message in conversation["chat_messages"]:
        text = text_of(message)
        if not text:
            continue
        sender = message["sender"]
        if sender not in ("human", "assistant"):
            raise ValueError("unsupported sender")
        message_uuid = str(uuid.uuid4())
        base = {
            "parentUuid": parent, "isSidechain": False, "uuid": message_uuid,
            "timestamp": message["created_at"], "userType": "external",
            "cwd": cwd, "sessionId": sid, "version": VERSION,
        }
        if sender == "human":
            lines.append({**base, "type": "user", "message": {
                "role": "user", "content": text,
            }})
        else:
            lines.append({**base, "type": "assistant", "message": {
                "id": "msg_" + message_uuid.replace("-", "")[:24],
                "type": "message", "role": "assistant", "model": "claude-imported",
                "content": [{"type": "text", "text": text}],
                "stop_reason": "end_turn", "stop_sequence": None,
                "usage": {"input_tokens": 0, "output_tokens": 0},
            }})
        parent = message_uuid
    count = len(lines) - 1
    if not count:
        return 0
    timestamp = datetime.fromisoformat(
        conversation["updated_at"].replace("Z", "+00:00")
    ).timestamp()
    project.mkdir(parents=True, exist_ok=True)
    try:
        # 存在確認後に別プロセスが作成しても、既存セッションを上書きしない。
        with path.open("x", encoding="utf-8") as output:
            for line in lines:
                output.write(json.dumps(line, ensure_ascii=False) + "\n")
    except FileExistsError:
        return 0
    os.utime(path, (timestamp, timestamp))
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, metavar="conversations.json")
    parser.add_argument("config_dir", type=Path, help="CLAUDE_CONFIG_DIR のパス")
    parser.add_argument("cwd", type=Path, help="実在する取り込み専用ディレクトリの絶対パス")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--uuid", help="試験変換する会話の UUID")
    mode.add_argument("--all", action="store_true", help="全会話を変換する")
    args = parser.parse_args()
    cwd = args.cwd.expanduser()
    if not cwd.is_absolute() or not cwd.is_dir():
        parser.error("cwd must be an existing absolute directory")
    config_dir = args.config_dir.expanduser().absolute()
    if config_dir.exists() and not config_dir.is_dir():
        parser.error("config_dir must be a directory")
    project = config_dir / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
    try:
        with args.source.expanduser().open(encoding="utf-8") as source:
            data = json.load(source)
        if not isinstance(data, list):
            parser.error("source must contain a conversation array")
        if args.uuid:
            uuid.UUID(args.uuid)
            data = [c for c in data if c["uuid"] == args.uuid]
            if not data:
                parser.error("requested UUID was not found")
        done = skipped = 0
        for conversation in data:
            count = convert(conversation, project, str(cwd))
            if count:
                done += 1
            else:
                skipped += 1
    except (ValueError, KeyError, TypeError, AttributeError):
        # JSON の例外には会話本文が含まれ得るため、そのまま表示しない。
        parser.error("invalid export data; expected conversations with UUIDs and text blocks")
    except OSError as error:
        parser.error(f"file operation failed: {error.strerror}")
    print(f"converted={done} skipped={skipped} dir={project}")


if __name__ == "__main__":
    main()
