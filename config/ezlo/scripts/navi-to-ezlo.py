#!/usr/bin/env python3
# navi の cheat を ezlo の spec（.ezlo）に変換する。
# 文字列処理と変数の依存解決が多く、mise tasks の shell に埋め込むと読めなくなるため Python のファイルにする。
"""Convert navi cheats into ezlo specs.

usage: navi-to-ezlo.py <navi cheats dir> <output dir>
"""

import re
import shlex
import sys
from dataclasses import dataclass, field
from pathlib import Path

# navi の src/deser/mod.rs の VAR_REGEX と同じ（エスケープした \<var> は置換しない）
NAVI_VAR_RE = re.compile(r"(\\?)<(\w[\w\-]*)>")
NAVI_VAR_LINE_RE = re.compile(r"^\$\s*([^:]+):(.*)")
# navi の --column の既定の区切り（src/finder/post.rs の \s\s+）
DEFAULT_DELIMITER = r"[[:space:]][[:space:]]+"
HEADER = "# navi-to-ezlo.py で config/navi/cheats から生成したファイル。直接編集せず `mise run ezlo:sync` で更新する。\n"


@dataclass
class Opts:
    multi: bool = False
    headers: int = 0
    column: int | None = None
    delimiter: str | None = None
    map: str | None = None


@dataclass
class Variable:
    command: str
    opts: Opts


@dataclass
class Snippet:
    tags: str
    comment: str
    lines: list[str] = field(default_factory=list)


def parse_opts(text: str) -> Opts:
    opts = Opts()
    rest = []
    for part in shlex.split(text):
        if part == "--multi":
            opts.multi = True
        elif part in ("--expand", "--prevent-extra"):
            pass
        else:
            rest.append(part)
    for flag, value in zip(rest[::2], rest[1::2]):
        if flag in ("--headers", "--header-lines"):
            opts.headers = int(value)
        elif flag == "--column":
            opts.column = int(value)
        elif flag == "--delimiter":
            opts.delimiter = value
        elif flag == "--map":
            opts.map = value
        # --fzf-overrides・--query・--preview などの fzf 向けの指定は ezlo に相当が無いため捨てる
    return opts


def parse_cheat(text: str, variables: dict[str, dict[str, Variable]]) -> list[Snippet]:
    """navi の src/parser.rs の read_lines と同じ規則で snippet と変数を読む。"""
    snippets: list[Snippet] = []
    tags = ""
    current: Snippet | None = None
    variable_cmd = ""
    inside_fence = False
    for line in text.split("\n"):
        if line == "":
            if current and current.lines:
                current.lines.append("")
        elif line.startswith("%"):
            current = None
            tags = line[1:].strip()
        elif line.startswith((";", "@")):
            pass
        elif line.startswith("#"):
            current = Snippet(tags, line[1:].strip())
            snippets.append(current)
        elif variable_cmd or (
            line.startswith("$") and ":" in line and not inside_fence
        ):
            current = None
            variable_cmd += line.rstrip("\\")
            if not line.endswith("\\"):
                match = NAVI_VAR_LINE_RE.match(variable_cmd)
                variable_cmd = ""
                if match:
                    command, _, opts = match.group(2).partition("---")
                    variables.setdefault(tags, {})[match.group(1).strip()] = Variable(
                        command.strip(), parse_opts(opts)
                    )
        elif line.startswith("```"):
            inside_fence = not inside_fence
        elif current:
            current.lines.append(line)
    return [s for s in snippets if any(line.strip() for line in s.lines)]


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9_]", "_", name.lower())


def placeholder(name: str) -> str:
    # ezlo のプレースホルダは小文字・数字・_ しか認識しないため、navi の変数名を寄せる
    return slug(name)


def quote(text: str) -> str:
    return "'" + text.replace("'", "'\\''") + "'"


def join_lines(lines: list[str]) -> str:
    """複数行の snippet は navi の widget（config/zsh/lazy/widget.zsh）と同じく 1 行にまとめる。"""
    joined = " ".join(line.rstrip("\\").strip() for line in lines if line.strip())
    return re.sub(r" {2,}", " ", joined)


def substitute(text: str, repl) -> str:
    return NAVI_VAR_RE.sub(
        lambda m: m.group(0) if m.group(1) else repl(m.group(2)), text
    )


def generator(var: Variable) -> str:
    """navi の変数の定義を、行ごとに「値<TAB>表示」を出す ezlo の type の $ 行にする。"""
    opts = var.opts
    pipeline = [
        "( "
        + substitute(var.command, lambda name: "${" + placeholder(name) + "}")
        + " )"
    ]
    if opts.headers:
        pipeline.append(f"tail -n +{opts.headers + 1}")
    # navi は選んだ行から --column の列を取り出すが、ezlo は挿入する列を生成時に決めるため、
    # 値と元の行を別の列にする。ezlo は値が空の行を捨てるので、navi で「何も足さない」選択肢として
    # 使う空行は空白 1 文字にする
    value = f"${opts.column}" if opts.column else "$0"
    awk = (
        f'{{ v = {value}; d = $0; gsub(/\\t/, "  ", v); gsub(/\\t/, "  ", d);'
        ' if (v == "") v = " "; if (d == "") d = "(empty)"; print v "\\t" d }'
    )
    pipeline.append(f"awk -F {quote(opts.delimiter or DEFAULT_DELIMITER)} {quote(awk)}")
    if opts.map:
        pipeline.append(
            "while IFS= read -r row; do"
            f" print -r -- \"$(print -r -- \"${{row%%$'\\t'*}}\" | ( {opts.map} ))\"$'\\t'\"${{row#*$'\\t'}}\";"
            " done"
        )
    # navi の設定（config/navi/config.yaml の shell.command）に合わせて zsh で実行する。
    # rc を読まないのは、起動を速くして ezlo の generator の時間制限に収めるため
    return "zsh -f -c " + quote(" | ".join(pipeline))


def render(snippets: list[Snippet], variables: dict[str, dict[str, Variable]]) -> str:
    types: dict[str, str] = {}
    recipes: list[str] = []
    for snippet in snippets:
        template = join_lines(snippet.lines)
        names = [m.group(2) for m in NAVI_VAR_RE.finditer(template) if not m.group(1)]
        template = substitute(template, lambda name: f"<{placeholder(name)}>")
        defined = variables.get(snippet.tags, {})
        args = []
        for name in dict.fromkeys(names):
            var = defined.get(name)
            if var is None:
                continue
            type_name = f"{slug(snippet.tags)}__{placeholder(name)}"
            if type_name not in types:
                params = [
                    placeholder(m.group(2))
                    for m in NAVI_VAR_RE.finditer(var.command)
                    if not m.group(1)
                ]
                params = list(dict.fromkeys(params))
                signature = (
                    "(" + ", ".join(f"{p} = arg.{p}" for p in params) + ")"
                    if params
                    else ""
                )
                types[type_name] = "\n".join(
                    [
                        f"type {type_name}{signature}",
                        f"  $ {generator(var)}",
                        "  cols value line",
                        "  insert value",
                        "  show line",
                    ]
                )
            dots = "..." if var.opts.multi else ""
            args.append(f"  arg <{placeholder(name)}{dots}> {type_name}")
        label = f"[{snippet.tags}] {snippet.comment}".replace("\\", "\\\\").replace(
            '"', '\\"'
        )
        recipes.append("\n".join([f'recipe "{label}"', f"  $ {template}", *args]))
    return HEADER + "\n" + "\n\n".join([*types.values(), *recipes]) + "\n"


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    source, output = Path(sys.argv[1]), Path(sys.argv[2])
    cheats = sorted(source.glob("*.cheat")) + sorted(source.glob("*.cheat.md"))
    variables: dict[str, dict[str, Variable]] = {}
    # navi は同じタグの変数をファイルをまたいで共有するため、全ファイルを読んでから変換する
    parsed = {
        path: parse_cheat(path.read_text(encoding="utf-8"), variables)
        for path in cheats
    }
    output.mkdir(parents=True, exist_ok=True)
    for stale in output.glob("*.ezlo"):
        stale.unlink()
    for path, snippets in parsed.items():
        if not snippets:
            continue
        name = path.name.removesuffix(".md").removesuffix(".cheat")
        target = output / f"{name}.ezlo"
        target.write_text(render(snippets, variables), encoding="utf-8")
        # ezlo は他人やグループが書き込める spec を読み飛ばす
        target.chmod(0o644)
    return 0


if __name__ == "__main__":
    sys.exit(main())
