#!/usr/bin/env python3
# app-server との双方向通信を TOML に埋め込まず保守するため、mise task ではなく skill に同梱する。
"""取得済みの Codex Cloud 会話本文を、新しいローカル Codex スレッドに取り込む。"""

import argparse
import json
import os
import queue
import signal
import subprocess
import threading
import time
from pathlib import Path


def message_items(data):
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
    return items


def import_history(items, cwd, codex_home):
    codex_home.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "CODEX_HOME": str(codex_home)}
    process = subprocess.Popen(
        ["codex", "app-server"], cwd=cwd, env=env,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8", start_new_session=True,
    )
    responses = queue.Queue()

    def read_responses():
        try:
            for line in process.stdout:
                responses.put(line)
        except (OSError, UnicodeError):
            pass  # RPC 側が終了通知を受けて、本文を含まないエラーを報告する。
        finally:
            responses.put(None)

    reader = threading.Thread(target=read_responses, daemon=True)
    reader.start()
    request_id = 0

    def send(payload, deadline):
        completed = queue.Queue()

        def write_request():
            try:
                process.stdin.write(payload)
                process.stdin.flush()
                completed.put(None)
            except (OSError, ValueError):
                completed.put("app-server input closed before sending")

        writer = threading.Thread(target=write_request, daemon=True)
        writer.start()
        error = completed.get(timeout=max(0, deadline - time.monotonic()))
        if error:
            raise RuntimeError(error)

    def rpc(method, params):
        nonlocal request_id
        request_id += 1
        deadline = time.monotonic() + 30
        send(json.dumps({
            "id": request_id, "method": method, "params": params,
        }, ensure_ascii=False) + "\n", deadline)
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
        send('{"method":"initialized"}\n', time.monotonic() + 30)
        result = rpc("thread/start", {
            "cwd": str(cwd), "approvalPolicy": "never", "sandbox": "read-only",
            "ephemeral": False,
        })
        thread_id = result["thread"]["id"]
        rpc("thread/inject_items", {"threadId": thread_id, "items": items})
        print(f"imported={len(items)} thread={thread_id}")
        print(f"CODEX_HOME={codex_home}")
        print("Resume from the import cwd using: codex resume " + thread_id)
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        if thread_id:
            print(f"incomplete thread={thread_id}; do not treat it as a completed import")
        raise RuntimeError("invalid app-server response") from error
    except Exception:
        if thread_id:
            print(f"incomplete thread={thread_id}; do not treat it as a completed import")
        raise
    finally:
        # pipe を継承した子孫も停止し、writer/reader のロック待ちを解放する。
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass  # 猶予後は、直接の子だけでなく残った子孫も強制終了する。
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=5)

        def close_pipes():
            for pipe in (process.stdin, process.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass

        # 別 session に逃げた子孫が pipe を保持していても終了処理を止めない。
        closer = threading.Thread(target=close_pipes, daemon=True)
        closer.start()
        closer.join(timeout=1)
        reader.join(timeout=1)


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
        items = message_items(data)
    except (ValueError, KeyError, TypeError):
        parser.error("invalid conversation JSON; expected messages with role and content")
    except OSError as error:
        parser.error(f"file operation failed: {error.strerror}")
    try:
        import_history(items, cwd, codex_home)
    except queue.Empty:
        parser.error("app-server send/reply timed out after 30 seconds")
    except RuntimeError as error:
        parser.error(str(error))
    except OSError as error:
        parser.error(f"file/process operation failed: {error.strerror}")


if __name__ == "__main__":
    main()
