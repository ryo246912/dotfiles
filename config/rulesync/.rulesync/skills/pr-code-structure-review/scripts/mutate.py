"""作業ツリーの写しに変異を 1 つずつ入れてテストを走らせ、各変異で落ちたテストの数を記録する。

    python3 mutate.py --repo REPO --sandbox WORK/mutants/c1 --spec WORK/mutations/c1.json \\
        --out WORK/mutations/c1.result.json [--budget 240] [--timeout 120] [--keep]

変異は作業ツリーではなく写しに入れる。--sandbox にリポジトリと同じ構成を作り、spec の copy に挙げたファイルと
その親ディレクトリ、cwd とその親ディレクトリだけを実体で置き、それ以外（node_modules など）は元の場所への symlink にする。
テストはこの写しの中で spec の command を実行する。終わったら --sandbox を消す（--keep で残す）。

spec の書式:

    {"card": "c1",
     "copy": ["src/lib/a.ts", "src/lib/__tests__/a.test.ts"],    # リポジトリのルートからのパス
     "cwd": "services/web-app/where-admin",                       # command を実行する場所（同上）
     "command": ["npx", "tsx", "--test", "src/lib/__tests__/a.test.ts"],
     "mutants": [{"id": "r1", "reason": "r1", "kind": "mutation", "file": "src/lib/a.ts",
                  "lines": [33, 33], "find": "count -= 1", "replace": "count = 0",
                  "description": "減らす代わりに 0 に戻す"}]}

mutants の kind は mutation（解説の各行に 1 つ。最大 10 個）か rewrite（書き換え案。find に置き換える範囲全体）。
find は lines の範囲（省略時はファイル全体）で 1 回だけ現れる文字列にする。reason は解説の表の行の id。

result の書式:

    {"card": "c1", "command": [...], "baseline": {"status": "passed", "failed": 0, "seconds": 3.1},
     "mutants": [{"id": "r1", ..., "status": "killed", "failed": 1, "seconds": 2.9, "output": "末尾"}]}

status は killed（テストが落ちた）、survived（通った）、timeout、error（適用できない・実行できない・
構文エラーなどでテストの失敗を確かめられない）、not-run（予算切れ）。baseline が通らないか、通ったテストの数を
読めなければ変異は走らせず、すべて not-run にする。終わったとき、写しの外（symlink の先）で追跡中・未追跡の
ファイルが変わっていれば結果を書かずに終了コード 3 で止める。テストの書き込みを防いだり元に戻したりはせず、
無視対象のファイルへの書き込みは検出しない。
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

MARKER = ".pr-code-structure-review-sandbox"
MAX_MUTATIONS = 10
FAILED = [
    re.compile(r"^(?:#|ℹ)\s*fail\s+(\d+)", re.MULTILINE),  # node:test
    re.compile(r"Tests?:?\s+(?:.*?\s)?(\d+) failed", re.MULTILINE),  # vitest・jest
    re.compile(r"=+ (?:.*?\s)?(\d+) failed", re.MULTILINE),  # pytest
    re.compile(r"^FAILED \((?:failures|errors)=(\d+)", re.MULTILINE),  # unittest
]
RAN = [
    re.compile(r"^(?:#|ℹ)\s*tests\s+(\d+)", re.MULTILINE),  # node:test
    re.compile(r"Tests?:?\s+(?:.*?\s)?(\d+) (?:passed|total)", re.MULTILINE),  # vitest・jest
    re.compile(r"=+ (?:.*?\s)?(\d+) passed", re.MULTILINE),  # pytest
    re.compile(r"^Ran (\d+) tests?", re.MULTILINE),  # unittest
]
# 変異で構文・型・import・名前の解決が壊れてもテストは落ちるが、その行の理由を確かめたことにはならない
BROKEN = re.compile(
    r"\bSyntaxError\b|\berror TS\d+|\bIndentationError\b|\bImportError\b|\bModuleNotFoundError\b"
    r"|Cannot find module|Failed to import test module|\bNameError\b|\bReferenceError\b"
)


class SpecError(Exception):
    pass


def digest(paths: list[Path]) -> dict[str, str]:
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def inside(sandbox: Path, path: Path) -> Path:
    resolved = path.resolve()
    if path.is_symlink() or not resolved.is_relative_to(sandbox.resolve()):
        raise SpecError(f"写しの外を書き換えようとした: {path}")
    return resolved


def build_sandbox(repo: Path, sandbox: Path, copy: list[str], cwd: str) -> None:
    if sandbox.exists():
        if not (sandbox / MARKER).exists():
            raise SpecError(f"{sandbox} は既にあり、このスクリプトが作ったものではない")
        shutil.rmtree(sandbox)
    sandbox.mkdir(parents=True)
    (sandbox / MARKER).write_text("", encoding="utf-8")
    # cwd が symlink だと、テストが写しでなく元の場所のコードを読む
    real_dirs = {Path(), Path(cwd), *Path(cwd).parents}
    for item in copy:
        real_dirs.update(Path(item).parents)
    copies = {Path(item) for item in copy}

    def mirror(relative: Path) -> None:
        for entry in sorted((repo / relative).iterdir()):
            child = relative / entry.name
            # 写しを plan/ の下に作るとき、その祖先を symlink にするとテストの走査が写し自身に入り込む
            if child == Path(".git") or sandbox.resolve().is_relative_to(entry.resolve()):
                continue
            target = sandbox / child
            if child in copies:
                shutil.copy2(entry, target)
            elif child in real_dirs and entry.is_dir() and not entry.is_symlink():
                target.mkdir()
                mirror(child)
            else:
                target.symlink_to(entry)

    mirror(Path())
    for item in copies:
        if not (sandbox / item).is_file() or (sandbox / item).is_symlink():
            raise SpecError(f"copy のファイルが無い: {item}")


def apply(sandbox: Path, mutant: dict) -> None:
    path = inside(sandbox, sandbox / mutant["file"])
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    first, last = mutant.get("lines") or [1, len(lines)]
    head, body, tail = lines[: first - 1], "".join(lines[first - 1 : last]), lines[last:]
    if body.count(mutant["find"]) != 1:
        raise SpecError(
            f"find が {first}-{last} 行に {body.count(mutant['find'])} 回現れる（1 回にする）"
        )
    body = body.replace(mutant["find"], mutant["replace"])
    path.write_text("".join(head) + body + "".join(tail), encoding="utf-8")


def count(patterns: list[re.Pattern], text: str) -> int | None:
    for pattern in patterns:
        found = pattern.findall(text)
        if found:
            return int(found[-1])
    return None


def worktree_state(repo: Path, sandbox: Path) -> str:
    pathspec = ["--", "."]
    if sandbox.resolve().is_relative_to(repo):
        pathspec.append(f":(exclude){sandbox.resolve().relative_to(repo)}")
    result = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain=v1", "-z", "--untracked-files=all"]
        + pathspec,
        capture_output=True,
        check=False,
    )
    diff = subprocess.run(
        ["git", "-C", str(repo), "diff", "HEAD", "--binary", *pathspec],
        capture_output=True,
        check=False,
    )
    state = hashlib.sha256(result.stdout + b"\0" + diff.stdout)
    # 無視対象（node_modules やキャッシュ）は正当な実行でも毎回変わるため、内容は比べない
    untracked = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "--others", "--exclude-standard", "-z", *pathspec],
        capture_output=True,
        check=False,
    )
    for name in sorted(filter(None, untracked.stdout.split(b"\0"))):
        file = repo / os.fsdecode(name)
        state.update(name + b"\0")
        if file.is_file() and not file.is_symlink():
            content = hashlib.sha256()
            with file.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1 << 20), b""):
                    content.update(chunk)
            state.update(content.digest())
    return state.hexdigest()


def run(command: list[str], cwd: Path, timeout: float) -> dict:
    started = time.monotonic()
    try:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except OSError as error:
        return {
            "status": "error",
            "failed": None,
            "ran": None,
            "broken": False,
            "seconds": 0,
            "output": str(error),
        }
    try:
        out, _ = process.communicate(timeout=timeout)
        status = "passed" if process.returncode == 0 else "failed"
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        out, _ = process.communicate()
        status = "timeout"
    text = out.decode("utf-8", errors="replace")
    return {
        "status": status,
        "failed": count(FAILED, text),
        "ran": count(RAN, text),
        "broken": bool(BROKEN.search(text)),
        "seconds": round(time.monotonic() - started, 1),
        "output": text[-1500:],
    }


def judge(outcome: dict) -> str:
    if outcome["status"] == "passed":
        return "survived"
    if outcome["status"] != "failed":
        return outcome["status"]
    if not outcome["failed"] or outcome["broken"]:
        return "error"
    return "killed"


def load_spec(path: Path) -> dict:
    spec = json.loads(path.read_text(encoding="utf-8"))
    for key in ("card", "copy", "cwd", "command", "mutants"):
        if key not in spec:
            raise SpecError(f"spec に {key} が無い")
    mutations = [m for m in spec["mutants"] if m.get("kind", "mutation") == "mutation"]
    if len(mutations) > MAX_MUTATIONS:
        raise SpecError(f"mutation は 1 枚につき {MAX_MUTATIONS} 個まで")
    for mutant in spec["mutants"]:
        for key in ("id", "file", "find", "replace"):
            if key not in mutant:
                raise SpecError(f"mutant に {key} が無い: {mutant}")
        if mutant["file"] not in spec["copy"]:
            raise SpecError(f"変異させるファイルは copy に入れる: {mutant['file']}")
    for item in spec["copy"] + [spec["cwd"]]:
        if Path(item).is_absolute() or ".." in Path(item).parts:
            raise SpecError(f"リポジトリのルートからの相対パスにする: {item}")
    return spec


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--sandbox", required=True, type=Path)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--budget", type=float, default=240, help="1 枚あたりの秒数の上限")
    parser.add_argument("--timeout", type=float, default=120, help="1 回のテストの秒数の上限")
    parser.add_argument("--keep", action="store_true", help="終わっても写しを消さない")
    args = parser.parse_args()

    repo = args.repo.resolve()
    sandbox = args.sandbox.absolute()
    if sandbox.resolve().is_relative_to(repo) and not sandbox.resolve().is_relative_to(
        repo / "plan"
    ):
        print("--sandbox はリポジトリの外か plan/ の下にする", file=sys.stderr)
        return 2
    try:
        spec = load_spec(args.spec)
        originals = [repo / item for item in spec["copy"]]
        before = digest(originals)
        state = worktree_state(repo, sandbox)
        build_sandbox(repo, sandbox, spec["copy"], spec["cwd"])
    except (SpecError, OSError, json.JSONDecodeError) as error:
        print(error, file=sys.stderr)
        return 2

    cwd = sandbox / spec["cwd"]
    result = {"card": spec["card"], "command": spec["command"], "mutants": []}
    deadline = time.monotonic() + args.budget
    try:
        result["baseline"] = run(spec["command"], cwd, min(args.timeout, args.budget))
        baseline = result["baseline"]
        healthy = baseline["status"] == "passed" and (baseline["ran"] or 0) > 0
        for mutant in spec["mutants"]:
            record = {key: mutant.get(key) for key in ("id", "reason", "kind", "description")}
            record["kind"] = record["kind"] or "mutation"
            remaining = deadline - time.monotonic()
            if not healthy or remaining <= 0:
                record["status"] = "not-run"
                record["why"] = (
                    "baseline が通らないか、走ったテストの数を読めない"
                    if not healthy
                    else "時間の予算切れ"
                )
                result["mutants"].append(record)
                continue
            try:
                # 前の変異の実行が写しに残したファイル（キャッシュなど）を持ち込まないよう、毎回作り直す
                build_sandbox(repo, sandbox, spec["copy"], spec["cwd"])
                apply(sandbox, mutant)
            except (SpecError, OSError) as error:
                record.update(status="error", why=str(error))
                result["mutants"].append(record)
                continue
            outcome = run(spec["command"], cwd, min(args.timeout, remaining))
            record.update(outcome, status=judge(outcome))
            if record["status"] == "error":
                record["why"] = (
                    "テストが落ちた件数を読めないか、構文・型・import・名前の解決のエラーで落ちた"
                )
            result["mutants"].append(record)
    finally:
        if not args.keep:
            shutil.rmtree(sandbox, ignore_errors=True)
    if digest(originals) != before or worktree_state(repo, sandbox) != state:
        print("作業ツリーのファイルが変わった。結果は使わない", file=sys.stderr)
        return 3
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for record in result["mutants"]:
        print(f"{record['id']} {record['status']} failed={record.get('failed')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
