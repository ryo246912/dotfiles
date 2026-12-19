#!/usr/bin/env python3
# JSONL の変換・検証を TOML 内に埋め込むと読みづらいため、mise task ではなく単独スクリプトにする。
"""claude.ai の conversations.json を Claude Code のローカルセッションに変換する。"""

import argparse
import ctypes
import errno
import json
import os
import re
import sys
import tempfile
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


def publish(temporary, path):
    try:
        os.link(temporary, path)
        return
    except OSError as error:
        if error.errno not in (
            errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS, errno.EXDEV
        ):
            raise
    # 排他コピーでは途中の内容が見えるため、OS の上書き禁止 rename で公開する。
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        rename = libc.renamex_np
        rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        arguments = (os.fsencode(temporary), os.fsencode(path), 4)  # RENAME_EXCL
    elif sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        rename = libc.renameat2
        rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                           ctypes.c_char_p, ctypes.c_uint]
        arguments = (-100, os.fsencode(temporary), -100, os.fsencode(path), 1)
    else:
        raise OSError(errno.ENOTSUP, "atomic no-replace publish is unsupported")
    rename.restype = ctypes.c_int
    if rename(*arguments) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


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
    # 完成したファイルだけを公開し、同時作成された既存セッションも上書きしない。
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=project,
                                     prefix=".import-", delete=False) as output:
        temporary = Path(output.name)
        try:
            for line in lines:
                output.write(json.dumps(line, ensure_ascii=False) + "\n")
            output.close()
            os.utime(temporary, (timestamp, timestamp))
            try:
                publish(temporary, path)
            except FileExistsError:
                return 0
        finally:
            temporary.unlink(missing_ok=True)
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
    if any(ord(character) > 0xFFFF for character in str(cwd)):
        parser.error("cwd contains non-BMP characters; choose a BMP-only import directory")
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
    if len(slug) > 200:
        parser.error("cwd encoding exceeds 200 characters; choose a shorter import directory")
    project = config_dir / "projects" / slug
    if args.uuid is not None:
        try:
            uuid.UUID(args.uuid)
        except ValueError:
            parser.error("--uuid must be a nonempty valid UUID")
    try:
        with args.source.expanduser().open(encoding="utf-8") as source:
            data = json.load(source)
        if not isinstance(data, list):
            parser.error("source must contain a conversation array")
        if args.uuid is not None:
            data = [c for c in data if c["uuid"] == args.uuid]
            if not data:
                parser.error("requested UUID was not found")
    except (ValueError, KeyError, TypeError, AttributeError):
        parser.error("invalid export data; expected a conversation array with UUIDs")
    except OSError as error:
        parser.error(f"file operation failed: {error.strerror}")
    done = skipped = failed = 0
    for index, conversation in enumerate(data, 1):
        try:
            count = convert(conversation, project, str(cwd))
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            # 本文や不正な識別子は表示せず、検証済み UUID と位置だけで失敗元を示す。
            sid = conversation.get("uuid") if isinstance(conversation, dict) else None
            try:
                sid = str(uuid.UUID(sid))
            except (ValueError, TypeError, AttributeError):
                sid = "invalid-uuid"
            print(f"conversation={index} uuid={sid}: conversion failed", file=sys.stderr)
            failed += 1
            continue
        if count:
            done += 1
        else:
            skipped += 1
    print(f"converted={done} skipped={skipped} failed={failed} dir={project}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
