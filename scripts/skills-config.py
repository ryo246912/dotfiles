#!/usr/bin/env python3
"""Browse personal skill files without editing distributed skill sources.

Ownership checks, template creation and remote argument handling are kept in
Python because embedding them in a mise shell task would obscure these checks.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys


def choose(rows, prompt):
    if not rows:
        raise ValueError("編集できる個人ファイル・設定例がありません")
    if not sys.stdin.isatty():
        raise ValueError("対話端末で実行してください。一覧だけなら --list を使えます")
    if shutil.which("fzf"):
        # JSON encoding keeps filenames with control characters on one line.
        labels = [f"{i}\t{json.dumps(row, ensure_ascii=False)}" for i, row in enumerate(rows)]
        result = subprocess.run(["fzf", "--no-multi", "--delimiter=\t", "--with-nth=2..",
                                 "--prompt=" + prompt + "> "], input="\n".join(labels),
                                capture_output=True, text=True)
        if result.returncode in (1, 130):
            raise SystemExit(0)
        result.check_returncode()
        return int(result.stdout.split("\t", 1)[0])
    for i, row in enumerate(rows, 1):
        print(f"{i}: {json.dumps(row, ensure_ascii=False)}")
    value = input(prompt + "（番号、空欄で終了）: ").strip()
    if not value:
        raise SystemExit(0)
    if not value.isdecimal() or not 1 <= int(value) <= len(rows):
        raise ValueError("一覧の番号を指定してください")
    return int(value) - 1


def personal(relative):
    parts = relative.parts
    return (relative.name == "config.md"
            or (len(parts) == 2 and parts[0] in {"pr-author-all-review", "pr-reviewer-all-review"}
                and relative.suffix == ".md" and relative.name != "SKILL.md")
            or (len(parts) > 2 and parts[:2] == ("pr-behavior-review", "lessons")))


def template_target(path):
    if path.name.endswith(".example.md"):
        return path.with_name(path.name.removesuffix(".example.md") + ".md")
    if path.name.endswith(".md.example"):
        return path.with_name(path.name.removesuffix(".example"))
    return None


def discover(home, state):
    manifest = state / "owned-files.json"
    owned = json.loads(manifest.read_text()) if manifest.exists() else {}
    if not isinstance(owned, dict) or not all(isinstance(k, str) for k in owned):
        raise ValueError("スキルの所有情報が不正です")
    roots = [("Claude", Path(os.environ.get("CLAUDE_CONFIG_DIR", home / ".claude")) / "skills", ".claude"),
             ("Codex", home / ".agents/skills", ".agents")]
    rows = []
    for label, root, harness in roots:
        if not root.is_dir():
            continue
        for directory, dirs, files in os.walk(root, followlinks=False):
            current = Path(directory)
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in {"__pycache__", "node_modules"}
                             and not (current / d).is_symlink())
            for name in sorted(files):
                file = current / name
                relative = file.relative_to(root)
                if len(relative.parts) < 2 or file.is_symlink() or not file.is_file() or name.startswith("."):
                    continue
                if not (root / relative.parts[0] / "SKILL.md").is_file():
                    continue
                key = f"{harness}/skills/{relative.as_posix()}"
                managed_skill = f"{harness}/skills/{relative.parts[0]}/SKILL.md" in owned
                target = template_target(file)
                if target:
                    target_key = f"{harness}/skills/{target.relative_to(root).as_posix()}"
                    if (not target.exists() and not target.is_symlink() and target_key not in owned
                            and (managed_skill or personal(target.relative_to(root)))):
                        rows.append({"environment": label, "path": str(target), "template": str(file)})
                elif name != "SKILL.md" and key not in owned and file.suffix not in {".pyc", ".example"}:
                    if managed_skill or personal(relative):
                        rows.append({"environment": label, "path": str(file), "template": None})
    return rows


def edit(row, editor):
    path = Path(row["path"])
    command = shlex.split(editor)
    if not command or not shutil.which(command[0]):
        raise ValueError("VISUAL / EDITOR に利用できるエディタを指定してください")
    if path.is_symlink():
        raise ValueError("ファイルのsymlinkは編集しません: " + str(path))
    if row["template"]:
        # Exclusive creation never overwrites a setting created since discovery.
        data = Path(row["template"]).read_bytes()
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
    if not os.access(path, os.W_OK) or not os.access(path.parent, os.W_OK):
        raise ValueError("配置先は書き込みできません。sbxのマウント設定などを確認してください: " + str(path))
    subprocess.run([*command, str(path)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--local", action="store_true", help="ローカルの設定を開く")
    group.add_argument("--sbx", metavar="NAME", help="指定sandbox内で設定を開く")
    parser.add_argument("--list", action="store_true", help="候補のパスをJSONで表示（内容は読まない）")
    parser.add_argument("--editor", help="エディタのコマンド（既定 VISUAL / EDITOR / vi）")
    args = parser.parse_args()
    if not args.local and not args.sbx and not args.list and shutil.which("sbx"):
        listing = subprocess.run(["sbx", "ls"], capture_output=True, text=True, check=True)
        names = [line.split()[0] for line in listing.stdout.splitlines()[1:] if line.strip()]
        names = [n for n in names if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", n)]
        selected = choose(["ローカル", *["sbx:" + n for n in names]], "環境")
        if selected:
            args.sbx = names[selected - 1]
    if args.sbx:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.sbx):
            raise ValueError("sandbox名が不正です")
        command = ["sbx", "exec"]
        if not args.list:
            if not sys.stdin.isatty():
                raise ValueError("sbxの編集は対話端末で実行してください")
            command += ["-i", "-t"]
        command += ["-u", "agent", args.sbx, "python3", "-c", Path(__file__).read_text(), "--local"]
        if args.list:
            command += ["--list"]
        if args.editor:
            command += ["--editor", args.editor]
        subprocess.run(command, check=True)
        return
    home = Path.home()
    state = Path(os.environ.get("XDG_STATE_HOME", home / ".local/state")) / "dotfiles-skills"
    rows = discover(home, state)
    if args.list:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    index = choose([f"{r['environment']}  {r['path']}" + (" [exampleから作成]" if r["template"] else "")
                    for r in rows], "個人設定")
    # Refresh ownership and existence before editing a selection.
    if rows[index] not in discover(home, state):
        raise ValueError("候補が変更されました。タスクを再実行してください")
    edit(rows[index], args.editor or os.environ.get("VISUAL") or os.environ.get("EDITOR") or "vi")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
