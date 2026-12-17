#!/usr/bin/env python3
"""tsuzuri の閲覧アプリを、エージェントのセッションから切り離して起動し、ホストのブラウザで開ける URL を出す。"""

# 閲覧アプリは 127.0.0.1 でしか待ち受けないため、devcontainer / sbx では公開した固定 port で中継する。
# Host と Origin はブラウザのまま（localhost:<host port>）届くので、閲覧アプリの確認は通る。
# T3 Code などはターンの終わりにバックグラウンドのコマンドを止めるため、別セッションで起動してすぐ戻る。
import argparse
import contextlib
import json
import os
import re
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = "https://github.com/MaryCache/tsuzuri.git"
PORTS = range(8770, 8790)
# devcontainer.json の appPort と sbx-agent の TSUZURI_SANDBOX_PORT で公開している port。
SANDBOX_PORT = 8770
HOME = Path.home()
HOST_PORT_FILE = HOME / ".tsuzuri-host-port"
# devcontainer と sbx の image だけが持つ mise の設定。
CONTAINER_MARKER = Path("/mise/config.toml")
LOG_DIR = HOME / ".cache/pr-tsuzuri"
STATE_FILE = LOG_DIR / "relay.json"


def lockfile_candidates():
    yield HOME / ".apm/apm.lock.yaml"
    # sbx では ~/.apm がないが、ホストの dotfiles はホストと同じパスにマウントされている。
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        if not os.environ.get(name):
            continue
        host_home = Path(os.environ[name]).parent
        yield host_home / ".apm/apm.lock.yaml"
        yield host_home / "dotfiles/apm/apm.lock.yaml"
    yield HOME / "dotfiles/apm/apm.lock.yaml"


def pinned_release():
    """APM の skill と閲覧アプリのバージョンを揃えるため、lockfile の tag と commit を返す。"""
    for lockfile in lockfile_candidates():
        if not lockfile.is_file():
            continue
        entry = re.search(
            r"^- repo_url: marycache/tsuzuri\n(?:  .*\n)*",
            lockfile.read_text(encoding="utf-8", errors="replace"),
            re.MULTILINE | re.IGNORECASE,
        )
        if not entry:
            continue
        ref = re.search(
            r"^  resolved_ref: (v\d+\.\d+\.\d+)$", entry.group(0), re.MULTILINE
        )
        commit = re.search(
            r"^  resolved_commit: ([0-9a-f]{40})$", entry.group(0), re.MULTILINE
        )
        if ref and commit:
            return ref.group(1), commit.group(1)
    sys.exit(
        "error: apm.lock.yaml に tsuzuri の tag と commit が見つかりません。dotfiles を apply してください。"
    )


def ensure_app(ref, commit):
    app_dir = (
        Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share") / "tsuzuri" / ref
    )
    head = subprocess.run(
        ["git", "-C", app_dir, "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if (app_dir / "app/server.py").is_file() and head.stdout.strip() == commit:
        return app_dir
    app_dir.parent.mkdir(parents=True, exist_ok=True)
    # 中断した取得が app_dir に残ると再取得されないため、一時ディレクトリで取得し終えてから置き換える。
    work = Path(tempfile.mkdtemp(prefix=f"{ref}.", dir=app_dir.parent))
    try:
        for args in (
            ["init", "-q"],
            ["fetch", "-q", "--depth", "1", REPO, commit],
            ["checkout", "-q", "FETCH_HEAD"],
        ):
            if subprocess.run(["git", "-C", work, *args], check=False).returncode:
                sys.exit(
                    f"error: tsuzuri {ref}（{commit}）を取得できませんでした。上の git の出力を確認してください。"
                )
        shutil.rmtree(app_dir, ignore_errors=True)
        work.rename(app_dir)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return app_dir


def listening(port):
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def published_host_port():
    """コンテナの中なら、公開した SANDBOX_PORT に割り当てられた host port を返す。"""
    try:
        text = HOST_PORT_FILE.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    return int(text) if text.isdigit() else None


def pipe(src, dst):
    try:
        while data := src.recv(65536):
            dst.sendall(data)
    except OSError:
        pass
    finally:
        with contextlib.suppress(OSError):
            dst.shutdown(socket.SHUT_WR)


def relay(listen_port, target_port):
    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            try:
                upstream = socket.create_connection(("127.0.0.1", target_port))
            except OSError:
                return
            with upstream:
                back = threading.Thread(target=pipe, args=(upstream, self.request))
                back.start()
                pipe(self.request, upstream)
                back.join()

    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    with Server(("0.0.0.0", listen_port), Handler) as server:
        server.serve_forever()


def cmdline(pid):
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[:-1]
    except OSError:
        return None


def stop_previous():
    """固定 port は1つしかないので、前に起動した閲覧アプリと中継を止める。"""
    try:
        procs = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    # kill で止めた後に PID が別のプロセスへ再利用されていても止めないよう、起動したコマンドと照合する。
    for entry in procs:
        with contextlib.suppress(OSError, TypeError, KeyError, AttributeError):
            if cmdline(entry["pid"]) == [arg.encode() for arg in entry["args"]]:
                os.kill(entry["pid"], signal.SIGTERM)
    for _ in range(20):
        if not listening(SANDBOX_PORT):
            break
        time.sleep(0.1)
    STATE_FILE.unlink(missing_ok=True)


def start(args, port, log):
    with log.open("w", encoding="utf-8") as out:
        proc = subprocess.Popen(
            [str(arg) for arg in args],
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    for _ in range(50):
        if listening(port):
            return proc
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    proc.kill()
    return None


def start_server(server, record, port):
    log = LOG_DIR / f"{port}.log"
    args = [
        sys.executable,
        "-u",
        server,
        *([record] if record else []),
        "--port",
        str(port),
    ]
    return start(args, port, log), log


def fail(log):
    sys.exit(
        f"{log.read_text(encoding='utf-8', errors='replace')}error: 閲覧アプリを起動できませんでした（{log}）"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "record",
        nargs="?",
        help="記録フォルダ（<文書の名前>.tsuzuri）。省くとライブラリから始まる",
    )
    parser.add_argument(
        "--port",
        type=int,
        help=f"待ち受ける port。省くと {PORTS.start}-{PORTS.stop - 1} の空きを使う",
    )
    parser.add_argument("--relay", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.relay:
        relay(args.port, args.relay)
        return 0

    record = str(Path(args.record).resolve()) if args.record else None
    server = ensure_app(*pinned_release()) / "app/server.py"
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    host_port = published_host_port()
    if not host_port and CONTAINER_MARKER.is_file():
        sys.exit(
            f"error: {HOST_PORT_FILE} がないため、ホストで開ける port が分かりません。"
            "devcontainer は作り直すか post-start.sh を実行し、sbx は sbx-agent で接続し直してください。"
        )
    if host_port and args.port == SANDBOX_PORT:
        sys.exit(
            f"error: port {SANDBOX_PORT} は中継に使うので、別の port を指定してください。"
        )
    if host_port:
        stop_previous()
        if listening(SANDBOX_PORT):
            sys.exit(f"error: port {SANDBOX_PORT} を別のプロセスが使っています。")

    if args.port:
        if listening(args.port):
            sys.exit(f"error: 指定した port {args.port} は使われています。")
        port = args.port
    else:
        ports = [p for p in PORTS if not (host_port and p == SANDBOX_PORT)]
        port = next((p for p in ports if not listening(p)), None)
        if port is None:
            sys.exit("error: 閲覧アプリを起動できる port がありません。")
    proc, log = start_server(server, record, port)
    if proc is None:
        fail(log)
    procs = [proc]
    url_port = port
    if host_port:
        relay_log = LOG_DIR / "relay.log"
        relay_args = [
            sys.executable,
            "-u",
            __file__,
            "--relay",
            str(port),
            "--port",
            str(SANDBOX_PORT),
        ]
        relay_proc = start(relay_args, SANDBOX_PORT, relay_log)
        if relay_proc is None:
            proc.kill()
            fail(relay_log)
        procs.append(relay_proc)
        STATE_FILE.write_text(
            json.dumps([{"pid": p.pid, "args": p.args} for p in procs]),
            encoding="utf-8",
        )
        url_port = host_port
    pids = [p.pid for p in procs]

    print(f"tsuzuri: http://localhost:{url_port}/")
    print(
        f"pid: {' '.join(map(str, pids))}（止めるときは kill {' '.join(map(str, pids))}）"
    )
    print(f"log: {log}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
