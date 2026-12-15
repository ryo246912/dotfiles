#!/usr/bin/env python3
# app-server との双方向通信を TOML に埋め込まず保守するため、mise task ではなく skill に同梱する。
"""取得済みの Codex Cloud 会話本文を、新しいローカル Codex スレッドに取り込む。"""

import argparse
import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path


def import_history(data, cwd, codex_home):
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        raise ValueError("messages must be an array")
    items = []
    for message in data["messages"]:
        if not isinstance(message, dict):
            raise ValueError("each message must be an object")
        role, text = message["role"], message["content"]
        if role not in ("user", "assistant") or not isinstance(text, str):
            raise ValueError("messages must contain user/assistant roles and string content")
        if text.strip():
            items.append({"type": "message", "role": role, "content": [{
                "type": "input_text" if role == "user" else "output_text", "text": text,
            }]})
    if not items:
        raise ValueError("no nonempty messages")
    codex_home.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "CODEX_HOME": str(codex_home)}
    process = subprocess.Popen(
        ["codex", "app-server"], cwd=cwd, env=env,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8",
    )
    responses = queue.Queue()

    def read_responses():
        for line in process.stdout:
            responses.put(line)
        responses.put(None)

    reader = threading.Thread(target=read_responses, daemon=True)
    reader.start()
    request_id = 0

    def rpc(method, params):
        nonlocal request_id
        request_id += 1
        process.stdin.write(json.dumps({
            "id": request_id, "method": method, "params": params,
        }, ensure_ascii=False) + "\n")
        process.stdin.flush()
        deadline = time.monotonic() + 30
        while True:
            line = responses.get(timeout=max(0, deadline - time.monotonic()))
            if line is None:
                raise RuntimeError("app-server exited before replying")
            response = json.loads(line)
            if response.get("id") != request_id:
                continue
            if "error" in response:
                # サーバーのエラーに元の会話が含まれ得るので、そのまま表示しない。
                raise RuntimeError(f"{method} failed (code {response['error'].get('code')})")
            return response["result"]

    thread_id = None
    try:
        rpc("initialize", {"clientInfo": {
            "name": "cloud-import-codex", "version": "1.0.0",
        }})
        process.stdin.write('{"method":"initialized"}\n')
        process.stdin.flush()
        result = rpc("thread/start", {
            "cwd": str(cwd), "approvalPolicy": "never", "sandbox": "read-only",
            "ephemeral": False,
        })
        thread_id = result["thread"]["id"]
        rpc("thread/inject_items", {"threadId": thread_id, "items": items})
        print(f"imported={len(items)} thread={thread_id}")
        print(f"CODEX_HOME={codex_home}")
        print("Resume from the import cwd using: codex resume " + thread_id)
    except Exception:
        if thread_id:
            print(f"incomplete thread={thread_id}; do not treat it as a completed import")
        raise
    finally:
        process.stdin.close()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        reader.join(timeout=1)
        process.stdout.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="messages 配列を持つ取得済み会話 JSON")
    parser.add_argument("codex_home", type=Path, help="取り込み先の CODEX_HOME")
    parser.add_argument("cwd", type=Path, help="実在する取り込み専用 cwd の絶対パス")
    args = parser.parse_args()
    cwd = args.cwd.expanduser()
    if not cwd.is_absolute() or not cwd.is_dir():
        parser.error("cwd must be an existing absolute directory")
    codex_home = args.codex_home.expanduser().absolute()
    if codex_home.exists() and not codex_home.is_dir():
        parser.error("codex_home must be a directory")
    try:
        with args.source.expanduser().open(encoding="utf-8") as source:
            data = json.load(source)
        import_history(data, cwd, codex_home)
    except (ValueError, KeyError, TypeError):
        parser.error("invalid conversation JSON; expected messages with role and content")
    except queue.Empty:
        parser.error("app-server did not reply within 30 seconds")
    except RuntimeError as error:
        parser.error(str(error))
    except OSError as error:
        parser.error(f"file/process operation failed: {error.strerror}")


if __name__ == "__main__":
    main()
