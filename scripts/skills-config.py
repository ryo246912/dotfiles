#!/usr/bin/env python3
"""Browse personal skill files without editing distributed skill sources.

Personal-file filtering, template creation and interactive selection are kept in
Python because embedding them in a mise shell task would obscure these checks.
"""

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def choose(rows, prompt):
    if not rows:
        raise ValueError("編集できる個人ファイル・設定例がありません")
    if not sys.stdin.isatty():
        raise ValueError("対話端末で実行してください。一覧だけなら --list を使えます")
    if shutil.which("fzf"):
        # JSON encoding keeps filenames with control characters on one line.
        labels = [f"{i}\t{json.dumps(row, ensure_ascii=False)}" for i, row in enumerate(rows)]
        result = subprocess.run(
            ["fzf", "--multi", "--delimiter=\t", "--with-nth=2..", "--prompt=" + prompt + "> "],
            input="\n".join(labels),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode in (1, 130):
            raise SystemExit(0)
        result.check_returncode()
        return [int(line.split("\t", 1)[0]) for line in result.stdout.splitlines()]
    for i, row in enumerate(rows, 1):
        print(f"{i}: {json.dumps(row, ensure_ascii=False)}")
    value = (
        input(prompt + "（番号をカンマか空白で複数指定可、空欄で終了）: ").replace(",", " ").split()
    )
    if not value:
        raise SystemExit(0)
    if not all(v.isdecimal() and 1 <= int(v) <= len(rows) for v in value):
        raise ValueError("一覧の番号を指定してください")
    return list(dict.fromkeys(int(v) - 1 for v in value))


def personal(relative, source):
    parts = relative.parts
    if parts[:2] == ("host", "presets"):
        # Check this before generic config.md rules, including for example targets.
        # A missing checkout cannot establish which presets skills:sync overwrites.
        return (
            len(parts) == 3
            and relative.suffix == ".md"
            and relative.name != "SKILL.md"
            and (source / "host/SKILL.md").is_file()
            and not (source / relative).exists()
        )
    return (
        relative.name == "config.md"
        or (
            len(parts) == 2
            and parts[0] in {"pr-author-all-review", "pr-reviewer-all-review"}
            and relative.suffix == ".md"
            and relative.name != "SKILL.md"
        )
        or (len(parts) > 2 and parts[:2] == ("pr-behavior-review", "lessons"))
    )


def template_target(path):
    if path.name.endswith(".example.md"):
        return path.with_name(path.name.removesuffix(".example.md") + ".md")
    if path.name.endswith(".md.example"):
        return path.with_name(path.name.removesuffix(".example"))
    return None


def discover(home):
    roots = [("Claude", home / ".claude/skills"), ("Codex", home / ".agents/skills")]
    source = home / "Programming/private/skills/skills"
    if (
        any((root / "host/presets").is_dir() for _, root in roots)
        and not (source / "host/SKILL.md").is_file()
    ):
        print(
            "警告: skills の checkout で host skill を確認できないため、host のプリセットを除外します。"
            "mise run skills:sync を実行してください",
            file=sys.stderr,
        )
    # Claude and Codex copies share one entry so a single edit updates both.
    grouped = {}
    for label, root in roots:
        if not root.is_dir():
            continue
        for directory, dirs, files in os.walk(root, followlinks=False):
            current = Path(directory)
            dirs[:] = sorted(
                d
                for d in dirs
                if not d.startswith(".")
                and d not in {"__pycache__", "node_modules"}
                and not (current / d).is_symlink()
            )
            for name in sorted(files):
                file = current / name
                relative = file.relative_to(root)
                if (
                    len(relative.parts) < 2
                    or file.is_symlink()
                    or not file.is_file()
                    or name.startswith(".")
                ):
                    continue
                if not (root / relative.parts[0] / "SKILL.md").is_file():
                    continue
                target = template_target(file)
                if target:
                    if (
                        not target.exists()
                        and not target.is_symlink()
                        and personal(target.relative_to(root), source)
                    ):
                        grouped.setdefault(str(target.relative_to(root)), {})[label] = {
                            "environment": label,
                            "path": str(target),
                            "template": str(file),
                        }
                elif (
                    name != "SKILL.md"
                    and file.suffix not in {".pyc", ".example"}
                    and personal(relative, source)
                ):
                    grouped.setdefault(str(relative), {})[label] = {
                        "environment": label,
                        "path": str(file),
                        "template": None,
                    }
    return [
        {"relative": rel, "copies": [copies[label] for label, _ in roots if label in copies]}
        for rel, copies in sorted(grouped.items())
    ]


def write_copy(source, copy):
    path = Path(copy["path"])
    if path.is_symlink():
        raise ValueError("ファイルのsymlinkは編集しません: " + str(path))
    if not os.access(path.parent, os.W_OK) or (path.exists() and not os.access(path, os.W_OK)):
        raise ValueError("配置先は書き込みできません。権限を確認してください: " + str(path))
    data = source.read_bytes()
    if path.exists():
        if path.read_bytes() == data:
            return
        # Same-directory temp file + replace keeps a failed write from truncating the target.
        fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".skills-config-")
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
            shutil.copymode(path, temp)
            os.replace(temp, path)
        except BaseException:
            os.unlink(temp)
            raise
        return
    # Exclusive creation never overwrites a setting created since discovery.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def edit(row, editor):
    command = shlex.split(editor)
    if not command or not shutil.which(command[0]):
        raise ValueError("VISUAL / EDITOR に利用できるエディタを指定してください")
    copies = row["copies"]
    existing = [c for c in copies if not c["template"]]
    # Claude is edited first; differing Codex content is overwritten with the result.
    primary = existing[0] if existing else copies[0]
    if primary["template"]:
        write_copy(Path(primary["template"]), primary)
    elif any(
        Path(c["path"]).read_bytes() != Path(primary["path"]).read_bytes() for c in existing[1:]
    ):
        print(
            "警告: Claude と Codex で内容が異なります。編集後の内容で両方を揃えます",
            file=sys.stderr,
        )
    subprocess.run([*command, primary["path"]], check=True)
    for copy in copies:
        if copy is not primary:
            write_copy(Path(primary["path"]), copy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--list", action="store_true", help="候補のパスをJSONで表示（内容は読まない）"
    )
    parser.add_argument("--editor", help="エディタのコマンド（既定 VISUAL / EDITOR / vi）")
    args = parser.parse_args()
    home = Path.home()
    rows = discover(home)
    if args.list:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    labels = [
        f"{r['relative']}  [{'+'.join(c['environment'] for c in r['copies'])}]"
        + (" [exampleから作成]" if any(c["template"] for c in r["copies"]) else "")
        for r in rows
    ]
    selected = [rows[i] for i in choose(labels, "個人設定")]
    editor = args.editor or os.environ.get("VISUAL") or os.environ.get("EDITOR") or "vi"
    for row in selected:
        # Refresh candidates and existence before each edit; earlier edits may have changed them.
        if row not in discover(home):
            raise ValueError("候補が変更されました。タスクを再実行してください")
        print(f"編集: {row['relative']}", file=sys.stderr)
        edit(row, editor)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
