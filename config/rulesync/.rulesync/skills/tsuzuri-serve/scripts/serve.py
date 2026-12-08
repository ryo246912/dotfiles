#!/usr/bin/env python3
"""tsuzuri の閲覧アプリを、エージェントのセッションから切り離して起動し、ホストのブラウザで開ける URL を出す。"""

# 閲覧アプリは 127.0.0.1 で待ち受け、Host と Origin を確かめるので、devcontainer / sbx では port を公開せず
# mac-host への reverse tunnel（ensure-plannotator-tunnel）でホストの同じ port へ渡す。
# T3 Code などはターンの終わりにバックグラウンドのコマンドを止めるため、別セッションで起動してすぐ戻る。
import argparse
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = "https://github.com/MaryCache/tsuzuri.git"
PORTS = range(8770, 8790)
HOME = Path.home()
TUNNEL = HOME / ".config/devcontainer/scripts/ensure-plannotator-tunnel"
SSH_CONFIG = HOME / ".config/ssh/config"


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
            subprocess.run(["git", "-C", work, *args], check=True)
        shutil.rmtree(app_dir, ignore_errors=True)
        work.rename(app_dir)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return app_dir


def listening(port):
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def in_container():
    if not os.access(TUNNEL, os.X_OK) or not SSH_CONFIG.is_file():
        return False
    return (
        re.search(
            r"^Host mac-host$",
            SSH_CONFIG.read_text(encoding="utf-8", errors="replace"),
            re.MULTILINE,
        )
        is not None
    )


def start(server, record, port, log_dir):
    log = log_dir / f"{port}.log"
    args = [
        sys.executable,
        "-u",
        server,
        *([record] if record else []),
        "--port",
        str(port),
    ]
    with log.open("w", encoding="utf-8") as out:
        proc = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    for _ in range(50):
        if listening(port):
            return proc, log
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    proc.kill()
    return None, log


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
    args = parser.parse_args()

    record = str(Path(args.record).resolve()) if args.record else None
    server = ensure_app(*pinned_release()) / "app/server.py"
    tunnel = in_container()
    log_dir = HOME / ".cache/tsuzuri-serve"
    log_dir.mkdir(parents=True, exist_ok=True)

    for port in [args.port] if args.port else PORTS:
        if listening(port):
            continue
        proc, log = start(server, record, port, log_dir)
        if proc is None:
            sys.exit(
                f"{log.read_text(encoding='utf-8', errors='replace')}error: 閲覧アプリを起動できませんでした（{log}）"
            )
        # ホストの同じ port を別の container が使っていれば tunnel が失敗するので、次の port で試す。
        if (
            tunnel
            and subprocess.run(
                [TUNNEL, str(port)], capture_output=True, check=False
            ).returncode
            != 0
        ):
            proc.kill()
            continue
        print(f"tsuzuri: http://localhost:{port}/")
        print(f"pid: {proc.pid}（止めるときは kill {proc.pid}）")
        print(f"log: {log}")
        return 0
    sys.exit("error: 閲覧アプリを起動できる port がありません。")


if __name__ == "__main__":
    sys.exit(main())
