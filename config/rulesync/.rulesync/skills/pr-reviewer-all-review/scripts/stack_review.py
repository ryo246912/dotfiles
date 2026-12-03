"""PR stack をまとめてレビューするために、stack 全体の差分の範囲を出し、そこに付けた指摘を各 PR の行へ振り分ける。

    python3 stack_review.py range --prs 12 > stack.json         # 12 を含む stack の未 merge の PR すべて
    python3 stack_review.py range --prs 12 --no-stack           # 12 だけ
    python3 stack_review.py range --prs 12 13                   # 指定した PR だけ
    python3 stack_review.py range --stack 7                     # stack 番号で
    python3 stack_review.py map --range-file stack.json --input targets.json

range は PR を base と head のつながりで下から並べ、各 PR の head と base を fetch して、
対象全体（一番下の PR の merge-base から一番上の head）と各 PR の差分の範囲を JSON で出す。
PR を 1 つだけ渡すと、Stacks API でその PR を含む stack を探し、merge・close されていない PR すべてを対象にする。
stack に入っていない、または Stacked PRs が無効（API が 404）なら、その PR だけを対象にする。

map の入力は一番上の head での行番号（crit のコメントの行）。
[{"no": 1, "path": "app/a.py", "start_line": 10, "end_line": 12}, ...]
git blame で各行を足したコミットを探し、範囲内の行を足した PR のうち一番上の PR に振り分け、
その PR の head での行番号に直す。stack で変わっていない行だけのコメントは pr を null にする。
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

PR_FIELDS = "number,title,url,state,baseRefName,headRefName,baseRefOid,headRefOid"
BLAME_HEADER = re.compile(r"^([0-9a-f]{40}) (\d+) (\d+)(?: \d+)?$")


def run(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(args, check=check, capture_output=True, text=True)


def git(*args: str) -> str:
    return run("git", *args).stdout.strip()


def is_ancestor(commit: str, of: str) -> bool:
    return run("git", "merge-base", "--is-ancestor", commit, of, check=False).returncode == 0


def stacks_api(path: str) -> object | None:
    result = run("gh", "api", path, check=False)
    if result.returncode != 0:
        if "HTTP 404" in result.stderr:
            return None
        sys.exit(result.stderr.strip())
    return json.loads(result.stdout)


def resolve_numbers(repo: str, args: argparse.Namespace) -> tuple[list[int], int | None]:
    """対象の PR 番号と stack 番号を返す。"""
    if args.stack is not None:
        stack = stacks_api(f"repos/{repo}/stacks/{args.stack}")
        if stack is None:
            sys.exit(f"stack #{args.stack} が見つからない（Stacked PRs が無効な repository かもしれない）")
    elif len(args.prs) == 1 and not args.no_stack:
        found = stacks_api(f"repos/{repo}/stacks?pull_request={args.prs[0]}")
        stack = found[0] if found else None
    else:
        stack = None
    if stack is None:
        return list(dict.fromkeys(args.prs)), None
    return [entry["number"] for entry in stack["pull_requests"]], stack["number"]


def order_stack(prs: list[dict]) -> list[dict]:
    """base と head のブランチのつながりで、trunk 側から上へ並べる。1 本につながらなければ終了する。"""
    by_base = {pr["baseRefName"]: pr for pr in prs}
    heads = {pr["headRefName"] for pr in prs}
    bottoms = [pr for pr in prs if pr["baseRefName"] not in heads]
    if len(bottoms) != 1 or len(by_base) != len(prs):
        chain = ", ".join(f'#{pr["number"]} {pr["baseRefName"]} <- {pr["headRefName"]}' for pr in prs)
        sys.exit(f"PR が 1 本の stack につながらない（途中の PR が抜けているか、分岐している）: {chain}")
    ordered = [bottoms[0]]
    while ordered[-1]["headRefName"] in by_base:
        ordered.append(by_base[ordered[-1]["headRefName"]])
    return ordered


def cmd_range(args: argparse.Namespace) -> int:
    repo = args.repo or json.loads(run("gh", "repo", "view", "--json", "nameWithOwner").stdout)["nameWithOwner"]
    numbers, stack_number = resolve_numbers(repo, args)
    prs = [json.loads(run("gh", "pr", "view", str(n), "--repo", repo, "--json", PR_FIELDS).stdout) for n in numbers]
    excluded = [pr["number"] for pr in prs if pr["state"] != "OPEN"]
    if stack_number is not None:
        prs = [pr for pr in prs if pr["state"] == "OPEN"]
    if not prs:
        sys.exit(f"stack #{stack_number} に open の PR が無い")
    ordered = order_stack(prs)
    shas = {sha for pr in ordered for sha in (pr["baseRefOid"], pr["headRefOid"])}
    run("git", "fetch", "--no-tags", "--quiet", "origin", *sorted(shas))

    entries = [
        {
            "number": pr["number"],
            "title": pr["title"],
            "url": pr["url"],
            "state": pr["state"],
            "base": git("merge-base", pr["baseRefOid"], pr["headRefOid"]),
            "head": pr["headRefOid"],
            "head_ref": pr["headRefName"],
        }
        for pr in ordered
    ]
    top = entries[-1]["head"]
    base = git("merge-base", ordered[0]["baseRefOid"], top)
    json.dump(
        {
            "repo": repo,
            "stack_number": stack_number,
            "is_stack": len(entries) > 1,
            "base": base,
            "head": top,
            "range": f"{base}..{top}",
            "prs": entries,
            "excluded": excluded if stack_number is not None else [],
        },
        sys.stdout,
        ensure_ascii=False,
        indent=2,
    )
    print()
    return 0


def blame(base: str, head: str, path: str, lines: tuple[int, int] | None = None) -> dict[int, tuple]:
    """head の行番号 → (コミット, そのコミットでのファイル名, 元の行番号, 範囲の外か)。"""
    cmd = ["git", "blame", "--porcelain"]
    if lines:
        cmd += ["-L", f"{lines[0]},{lines[1]}"]
    result = run(*cmd, f"{base}..{head}", "--", path, check=False)
    if result.returncode != 0:
        return {}
    filenames: dict[str, str] = {}
    boundaries: set[str] = set()
    out: dict[int, tuple] = {}
    current = None
    for row in result.stdout.splitlines():
        header = BLAME_HEADER.match(row)
        if header:
            current = (header.group(1), int(header.group(2)), int(header.group(3)))
        elif row.startswith("filename "):
            filenames[current[0]] = row[len("filename ") :]
        elif row == "boundary":
            boundaries.add(current[0])
        elif row.startswith("\t"):
            sha, orig, final = current
            out[final] = (sha, filenames[sha], orig, sha in boundaries)
    return out


def map_target(stack: dict, target: dict) -> dict:
    start = target["start_line"]
    end = target.get("end_line") or start
    result = {**target, "pr": None, "path_in_pr": None, "start_line_in_pr": None, "line_in_pr": None}
    top = blame(stack["base"], stack["head"], target["path"], (start, end))
    if len(top) != end - start + 1:
        return {**result, "reason": "一番上の head でその行を blame できない"}

    owners = []
    for sha, *_rest, outside in top.values():
        if outside:
            continue
        owner = next((i for i, pr in enumerate(stack["prs"]) if is_ancestor(sha, pr["head"])), None)
        if owner is None:
            return {**result, "reason": f"{sha} を含む PR が stack に無い"}
        owners.append(owner)
    if not owners:
        return {**result, "reason": "stack で変わっていない行だけに付いている"}

    pr = stack["prs"][max(owners)]
    result["pr"] = pr["number"]
    candidates = dict.fromkeys([target["path"], top[end][1], top[start][1]])
    for path in candidates:
        identities = {v[:3]: line for line, v in blame(stack["base"], pr["head"], path).items()}
        start_in_pr = identities.get(top[start][:3])
        end_in_pr = identities.get(top[end][:3])
        if start_in_pr and end_in_pr:
            return {
                **result,
                "path_in_pr": path,
                "start_line_in_pr": start_in_pr if start_in_pr != end_in_pr else None,
                "line_in_pr": end_in_pr,
            }
    return {**result, "reason": f"#{pr['number']} の head で同じ行が見つからない"}


def cmd_map(args: argparse.Namespace) -> int:
    stack = json.loads(Path(args.range_file).read_text())
    targets = json.loads(Path(args.input).read_text())
    json.dump([map_target(stack, t) for t in targets], sys.stdout, ensure_ascii=False, indent=2)
    print()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    range_parser = sub.add_parser("range", help="stack の差分の範囲と各 PR の範囲を出す")
    target = range_parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--prs", nargs="+", type=int, help="PR 番号（順不同）。1 つだけならその PR を含む stack 全体")
    target.add_argument("--stack", type=int, help="stack 番号（github.com の stack の UI に出る番号）")
    range_parser.add_argument("--no-stack", action="store_true", help="PR を 1 つだけ渡したときも stack に広げない")
    range_parser.add_argument("--repo", help="owner/name（省略時はカレントディレクトリのリポジトリ）")
    range_parser.set_defaults(func=cmd_range)
    map_parser = sub.add_parser("map", help="一番上の head の行を各 PR の行へ振り分ける")
    map_parser.add_argument("--range-file", required=True, help="range の出力")
    map_parser.add_argument("--input", required=True, help="[{no, path, start_line, end_line}] の JSON")
    map_parser.set_defaults(func=cmd_map)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
