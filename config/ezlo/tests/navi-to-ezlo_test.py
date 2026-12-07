#!/usr/bin/env python3
"""navi-to-ezlo.py のregression。`mise run test:ezlo` から実行する。

navi の cheat を正として ezlo の spec を生成するため、変換が静かに壊れると ezlo の picker から
recipe が消えるか、navi と違う値が入る。cheat を一時 directory に書いて変換し、`ezlo check` で
spec を検証し、type の generator と raw 展開を実際に zsh で動かした出力を確かめる。
"""

import os
import re
import shlex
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

SHELL = r"""% sh, demo

# quoted placeholders
echo "a<x>b" "<y>" 'q<z>'

# array expansion
for i in "${<array>[@]}"; do echo $i; done

# loop over lines
find . | while read -r f
do
  echo "$f"
done

# continued line
echo a \
  b

# condition
if <condition>; then echo ok; fi

# command
docker exec <command>

# variants
git diff<_--stat> <file>

# dependency only in generator
git rm <path>

# colliding names
echo <foo-bar> <foo_bar>

# ansi-c quote
echo $'a<x>b'

# fragment dependency
git log <val>

# regex delimiter
echo <word>

$ _--stat: echo -e "\n --stat\n --name-only"
$ x: echo x1
$ y: echo y1
$ z: echo z1
$ array: echo a1
$ condition: echo true
$ file: echo f
$ dir: echo d
$ path: printf '%s/a\n' "<dir>"
$ foo-bar: echo 1
$ foo_bar: echo 2
$ word: printf 'a   b\n' --- --delimiter '\s\s+' --column 2
$ val: printf '%s\n' <_dep> "<_dep>" '<_dep>'
$ _dep: echo -e "\n -m --merges"
"""

PUBLIC = r"""% sec

# use token
echo <tok>
"""

SECRET = r"""% sec

# secret use
echo <tok> <x>

$ tok: echo SECRET
$ x: echo sx
"""

MARKERS = r"""% sk

# keep
echo ok

; ezlo:skip
# dropped
echo <q>

% sql

; ezlo:skip
# sql
select <a> from t
select 1;

% plain

# plain
echo hi
"""

# 引数の語を作る候補は、ezlo の引用を避けて recipe の本文へ書き込む
INLINE = r"""% inl

# multi word candidate
git log <opt> <regex>

# quoted multi word candidate
curl -H '<hdr>'

# adjacent placeholders
git log <pre><file>

# escape map
echo <ref>

# multi select
echo "<one>" <many>

# multi select used by a generator
echo <via>

$ opt: echo -e "--pickaxe-regex -S\n-G"
$ hdr: echo -e "\naccept: application/json"
$ pre: echo -e "-- \n-L :class:"
$ file: git ls-files
$ regex: echo r
$ via: printf '%s\n' "<dep>"
$ dep: printf 'a\nb\n' --- --multi
$ one: printf 'a\nb\n' --- --multi
$ many: printf 'a\nb\n' --- --multi
$ ref: printf '%s\n' a b --- --map 'printf "%q" "$(cat)"'
"""

# `.secret.` が名前の途中にあるだけの cheat は公開の spec のまま
NOT_SECRET = r"""% ns

# name only
echo <tok>

$ tok: echo public
"""

PLAIN = r"""% sh, demo

# from plain
echo <y>
"""

# 同名の `.cheat` と `.cheat.md` は navi と同じく 1 つの spec にまとまる
SAME_STEM_MD = r"""% same

# from md
echo md
"""

SAME_STEM_PLAIN = r"""% same

# from plain
echo plain
"""

ENV = {"PATH": "/usr/bin:/bin"}


def convert(cheats: dict[str, str]) -> dict[str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp, "cheats"), Path(tmp, "out")
        src.mkdir()
        out.mkdir()
        (out / "stale.ezlo").write_text("")
        for name, text in cheats.items():
            (src / name).write_text(text, encoding="utf-8")
        subprocess.run([sys.executable, str(SCRIPT), str(src), str(out)], check=True)
        assert (os.stat(out).st_mode & 0o777) == 0o700, "出力 directory は 0700"
        for path in out.glob("*.ezlo"):
            assert (os.stat(path).st_mode & 0o777) == 0o600, f"{path.name} は 0600"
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


def recipe(spec: str, label: str) -> str:
    match = re.search(
        rf'^recipe "\[[^\]]*\] {re.escape(label)}"\n((?:  .*\n)+)', spec, re.MULTILINE
    )
    assert match, f"recipe {label} not found:\n{spec}"
    return match.group(1)


def render_failure_keeps_outputs(delimiter: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp, "cheats"), Path(tmp, "out")
        src.mkdir()
        out.mkdir()
        (out / "keep.ezlo").write_text("keep")
        (src / "a.cheat").write_text("% a\n\n# ok\necho 1\n")
        (src / "b.cheat").write_text(
            f"% b\n\n# ng\necho <x>\n\n$ x: echo a --- --delimiter '{delimiter}'\n"
        )
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(src), str(out)],
            capture_output=True,
            check=False,
        )
        assert result.returncode != 0, "変換できない cheat はエラーにする"
        # 全件の変換が終わる前に失敗しても、既存の spec を先に消さない
        assert (out / "keep.ezlo").read_text() == "keep"
        assert not (out / "a.ezlo").exists()


def main() -> int:
    assert shutil.which("ezlo"), "ezlo が PATH に無い。mise install で導入する"
    for delimiter in (r"\q", r"\\s+", r"\\d+", r"\\\s+"):
        render_failure_keeps_outputs(delimiter)
    specs = convert(
        {
            "git.cheat.md": CHEAT,
            "shared.cheat": SHARED,
            "shell.cheat.md": SHELL,
            "sec.cheat.md": PUBLIC,
            "sec.secret.cheat.md": SECRET,
            "markers.cheat.md": MARKERS,
            "same.cheat.md": SAME_STEM_MD,
            "same.cheat": SAME_STEM_PLAIN,
            "inline.cheat.md": INLINE,
            "a.secret.backup.cheat.md": NOT_SECRET,
        }
    )
    assert sorted(specs) == [
        "a.secret.backup.ezlo",
        "git.ezlo",
        "inline.ezlo",
        "markers.ezlo",
        "same.ezlo",
        "sec.ezlo",
        "sec.secret.ezlo",
        "shared.ezlo",
        "shell.ezlo",
    ], sorted(specs)
    git = specs["git.ezlo"]

    assert (
        'recipe "[git, log] show log of a branch"\n  $ git log <branch> <option>' in git
    ), git
    assert 'recipe "[git, log] show \\"quoted\\" files of a branch"' in git, git
    assert "  arg <file...> git_log__file" in git, git
    # fence の中の `$ x:` は変数ではなく snippet の本文
    assert '"[git, log] fenced snippet"\n  $ $ fence: <branch>\n' in git, git
    assert "type git_log__file(branch = arg.branch)" in git, git

    branch = run_generator(type_command(git, "git_log__branch"), **ENV)
    assert branch == "origin/main\tmain  origin/main\norigin/dev\tdev  origin/dev\n", (
        branch
    )
    # 空行の候補は ezlo が捨てるため生成しない
    option = run_generator(type_command(git, "git_log__option"), **ENV)
    assert option == "--stat\t--stat\n", option
    file = run_generator(type_command(git, "git_log__file"), branch="dev", **ENV)
    assert file == "DEV/A\tdev/a\nDEV/B\tdev/b\n", file

    # navi は同じタグの変数をファイルをまたいで共有する
    shared = specs["shared.ezlo"]
    assert "  $ echo <option> done\n  arg <option> git_log__option" in shared, shared

    shell = specs["shell.ezlo"]
    # ezlo は値を自分でクォートするため、cheat のクォートは placeholder の外へ出す
    quoted = recipe(shell, "quoted placeholders")
    assert """  $ echo "a"<x>"b" <y> 'q'<z>\n""" in quoted, quoted
    # `${<array>[@]}` は展開の一部なので placeholder の外へ出さない
    assert '  $ for i in "${<array>[@]}"; do echo $i; done\n' in recipe(
        shell, "array expansion"
    )
    # do / then を含む複数行は `; `、継続行は空白で 1 行にする
    assert '  $ find . | while read -r f; do echo "$f"; done\n' in recipe(
        shell, "loop over lines"
    )
    assert "  $ echo a b\n" in recipe(shell, "continued line")
    # command / condition は ezlo のクォートで 1 語になるため、zsh で語に分けて展開する
    condition = recipe(shell, "condition")
    assert "  $ if ${(Q)${(z)${:-<condition>}}}; then echo ok; fi\n" in condition, (
        condition
    )
    assert "  $ docker exec ${(Q)${(z)${:-<command>}}}\n" in recipe(shell, "command")
    # 断片の変数は候補ごとの recipe に展開する
    assert "  $ git diff <file>\n" in recipe(shell, "variants")
    assert "  $ git diff --stat <file>\n" in recipe(shell, "variants (--stat)")
    assert "  $ git diff --name-only <file>\n" in recipe(
        shell, "variants (--name-only)"
    )
    # generator だけが使う変数は、本文の後ろの注釈で ezlo に先に聞かせる
    path = recipe(shell, "dependency only in generator")
    assert "  $ git rm <path> # <dir>\n" in path, path
    assert "  arg <dir> sh_demo__dir\n" in path, path
    assert "type sh_demo__path(dir = arg.dir)" in shell, shell
    # `foo-bar` と `foo_bar` は同じ名前に潰さない
    collide = recipe(shell, "colliding names")
    names = re.findall(r"<(\w+)>", collide.splitlines()[0])
    assert len(set(names)) == 2, collide
    word = run_generator(type_command(shell, "sh_demo__word"), **ENV)
    assert word == "b\ta   b\n", word

    # `$'...'` の中の placeholder は、引用を閉じて開き直す
    assert "  $ echo $'a'<x>$'b'\n" in recipe(shell, "ansi-c quote")
    # generator の中では、引用符の外の値は navi と同じく語に分かれ、引用符の中は 1 語のまま
    val = run_generator(
        type_command(shell, "sh_demo__val"), **{"_dep": " -m --merges", **ENV}
    )
    one = " -m --merges"
    assert val == f"-m\t-m\n--merges\t--merges\n{one}\t{one}\n{one}\t{one}\n", val
    # 何も足さない候補は空白 1 つの値として残す
    fragment = run_generator(type_command(shell, "sh_demo___dep"), **ENV)
    assert fragment == f" \t(empty)\n{one}\t{one}\n", fragment
    # 空白 1 つの値は語に分かれて 0 語になる（何も足さない選択肢）
    words = subprocess.run(
        ["zsh", "-f", "-c", 'x=" "; w=(${=x}); print -r -- $#w'],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert words == "0\n", words

    # 実際の条件 recipe に ezlo と同じ引用済みの値を挿入して実行する。
    test_spec = convert(
        {"test.cheat": "% test\n# compare\n[ <condition> ] && echo yes || echo no\n"}
    )["test.ezlo"]
    template = recipe(test_spec, "compare").splitlines()[0].removeprefix("  $ ")
    for value, expected in [
        ("1 -eq 2", "no"),
        ("2 -eq 2", "yes"),
        ('-n "text"', "yes"),
        ('-n "$var"', "yes"),  # 変数は再展開しないという制約
    ]:
        result = subprocess.run(
            [
                "zsh", "-f", "-c",
                'var=""; ' + template.replace("<condition>", shlex.quote(value)),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        assert result.stdout.strip() == expected, (value, result.stdout)

    # Vim のコマンドだけを除外し、後続の shell recipe と同じタグの候補を残す。
    other_source = SCRIPT.parents[2] / "navi/cheats/other.cheat.md"
    other = convert({"other.cheat.md": other_source.read_text()})["other.ezlo"]
    assert "vim :" not in other, other
    assert "code --list-extensions" in other, other
    assert "arg <event> other__event" in recipe(
        other, "act : list workflows for a specific event [-l:list]"
    ), other
    assert "arg <scope> other__scope" in recipe(other, "claude : mcp add"), other

    # command の raw 展開は zsh で語に分かれる
    raw = subprocess.run(
        [
            "zsh",
            "-f",
            "-c",
            "w=(${(Q)${(z)${:-\"sh -c 'echo a b'\"}}}); print -r -- $#w $w",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert raw == "3 sh -c echo a b\n", raw

    # 公開する spec には secret の変数を混ぜない
    assert "arg <tok>" not in specs["sec.ezlo"], specs["sec.ezlo"]
    assert "arg <tok> sec__tok" in specs["sec.secret.ezlo"], specs["sec.secret.ezlo"]

    markers = specs["markers.ezlo"]
    assert "echo ok" in markers and "echo <q>" not in markers, markers
    assert "select" not in markers and "echo hi" in markers, markers

    inline = specs["inline.ezlo"]
    # 引用符の外の複数語の候補は、1 語に引用されないよう候補ごとの recipe にする
    assert "  $ git log --pickaxe-regex -S <regex>\n" in recipe(
        inline, "multi word candidate (--pickaxe-regex -S)"
    ), inline
    assert "  $ git log -G <regex>\n" in recipe(inline, "multi word candidate (-G)")
    # 引用符の中の候補は元から 1 語なので値のまま
    quoted = recipe(inline, "quoted multi word candidate")
    assert quoted.startswith("  $ curl -H <hdr>\n"), quoted
    assert "arg <hdr> inl__hdr" in quoted, quoted
    # 引用符の中でしか使わない複数選択は、navi と同じく 1 つの値にまとめる
    multi = recipe(inline, "multi select")
    assert "  $ echo <one> <many>\n" in multi, multi
    assert "arg <one> inl__one" in multi and "arg <many...> inl__many" in multi, multi
    # 隣の placeholder と 1 語を作る候補は本文へ書き込み、隣は値のまま
    assert "  $ git log -L :class:<file>\n" in recipe(
        inline, "adjacent placeholders (-L :class:)"
    ), inline
    # navi の `%q` の escape は ezlo の引用と二重にならないよう外す
    assert "%q" not in type_command(inline, "inl__ref"), inline
    assert run_generator(type_command(inline, "inl__ref"), **ENV) == "a\ta\nb\tb\n"

    # generator の中で引用符に入れて使う複数選択も、1 つの値にまとめる
    via = recipe(inline, "multi select used by a generator")
    assert "arg <dep> inl__dep" in via, via

    # `.secret.` が途中にあるだけの cheat は公開の spec のまま
    assert "arg <tok> ns__tok" in specs["a.secret.backup.ezlo"]

    same = specs["same.ezlo"]
    assert "echo md" in same and "echo plain" in same, same
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
