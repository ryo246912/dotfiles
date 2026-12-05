#!/usr/bin/env python3
"""navi-to-ezlo.py のregression。`mise run test:ezlo` から実行する。

navi の cheat を正として ezlo の spec を生成するため、変換が静かに壊れると ezlo の picker から
recipe が消えるか、navi と違う値が入る。cheat を一時 directory に書いて変換し、生成した spec と
type の generator を実際に zsh で動かした出力を確かめる。
"""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/navi-to-ezlo.py"

CHEAT = r"""% git, log

# show log of a branch
git log <branch> <option>

# show "quoted" files of a branch
git show <branch>:<file>

# fenced snippet
```sh
$ fence: <branch>
```

$ branch: printf 'main  origin/main\ndev  origin/dev\n' --- --column 2 --header-lines 0
$ option: printf '\n--stat\n'
$ file: printf '%s\n' "<branch>/a" "<branch>/b" --- --multi --map "tr a-z A-Z"
"""

SHARED = r"""% git, log

# multi line snippet
echo <option> \
  done
"""


def convert(cheats: dict[str, str]) -> dict[str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp, "cheats"), Path(tmp, "out")
        src.mkdir()
        out.mkdir()
        (out / "stale.ezlo").write_text("")
        for name, text in cheats.items():
            (src / name).write_text(text, encoding="utf-8")
        subprocess.run([sys.executable, str(SCRIPT), str(src), str(out)], check=True)
        if shutil.which("ezlo"):
            subprocess.run(["ezlo", "check", *map(str, out.glob("*.ezlo"))], check=True)
        return {p.name: p.read_text(encoding="utf-8") for p in out.glob("*.ezlo")}


def type_command(spec: str, name: str) -> str:
    match = re.search(rf"^type {name}\b.*\n  \$ (.*)$", spec, re.MULTILINE)
    assert match, f"type {name} not found:\n{spec}"
    return match.group(1)


def run_generator(command: str, **params: str) -> str:
    return subprocess.run(
        ["sh", "-c", command], capture_output=True, text=True, check=True, env=params
    ).stdout


def main() -> int:
    specs = convert({"git.cheat.md": CHEAT, "shared.cheat": SHARED})
    assert sorted(specs) == ["git.ezlo", "shared.ezlo"], sorted(specs)
    git = specs["git.ezlo"]

    assert (
        'recipe "[git, log] show log of a branch"\n  $ git log <branch> <option>' in git
    ), git
    assert 'recipe "[git, log] show \\"quoted\\" files of a branch"' in git, git
    assert "  arg <file...> git__log__file" in git, git
    # fence の中の `$ x:` は変数ではなく snippet の本文
    assert '"[git, log] fenced snippet"\n  $ $ fence: <branch>\n' in git, git
    assert "type git__log__file(branch = arg.branch)" in git, git

    branch = run_generator(type_command(git, "git__log__branch"), PATH="/usr/bin:/bin")
    assert branch == "origin/main\tmain  origin/main\norigin/dev\tdev  origin/dev\n", (
        branch
    )
    option = run_generator(type_command(git, "git__log__option"), PATH="/usr/bin:/bin")
    assert option == " \t(empty)\n--stat\t--stat\n", option
    file = run_generator(
        type_command(git, "git__log__file"), PATH="/usr/bin:/bin", branch="dev"
    )
    assert file == "DEV/A\tdev/a\nDEV/B\tdev/b\n", file

    # navi は同じタグの変数をファイルをまたいで共有する
    shared = specs["shared.ezlo"]
    assert "  $ echo <option> done\n  arg <option> git__log__option" in shared, shared
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
