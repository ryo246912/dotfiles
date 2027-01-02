#!/usr/bin/env python3
# navi の cheat を ezlo の spec（.ezlo）に変換する。
# シェルの引用の走査と変数の依存解決が多く、mise tasks の shell に埋め込むと読めなくなるため Python のファイルにする。
"""Convert navi cheats into ezlo specs.

usage: navi-to-ezlo.py [--check] [--public-only] <navi cheats dir> <output dir>

cheat の `; ezlo:skip` は navi が読み飛ばす行で、次の `%` タグまでの snippet を ezlo に出さない。
psql のプロンプトで打つ `\\l+`、SQL、JavaScript など、zsh で実行できないものに使う。
"""

import argparse
import ctypes
import fcntl
import itertools
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

PH_RE = re.compile(r"<(\w[\w\-]*)>")
NAVI_VAR_LINE_RE = re.compile(r"^\$\s*([^:]+):(.*)")
# navi の --column の既定の区切り（src/finder/post.rs の \s\s+）
DEFAULT_DELIMITER = r"[[:space:]][[:space:]]+"
# ezlo は値を 1 語として引用するため、シェルが複数語に分けて解釈する placeholder だけ別扱いにする
RAW_NAME_RE = re.compile(r"(^|_)(command|cmd)\d*$|^condition$")
HEADER = "# navi-to-ezlo.py で config/navi/cheats から生成したファイル。直接編集せず `mise run ezlo:sync` で更新する。\n"
# navi は選んだ値をシェルに渡す前に `%q` で escape するが、ezlo は挿入する値を自分で引用するため、
# 同じ escape を残すと値が二重に escape されて参照名が解決できなくなる
ESCAPE_MAP_RE = re.compile(r"""printf\s+["']%q["']\s+"\$\(cat\)\"""")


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
    mode: str = ""
    lines: list[str] = field(default_factory=list)


@dataclass
class Tok:
    kind: str  # ch / ph / qo / qc / nl / cont
    val: str
    ctx: str  # 直近で開いている引用符（"'"、'"'、"$'"）。無ければ ""
    raw: str = ""


def parse_opts(text: str) -> Opts:
    opts = Opts()
    parts = iter(shlex.split(text))
    for part in parts:
        if part == "--multi":
            opts.multi = True
        elif part in ("--expand", "--prevent-extra"):
            continue
        else:
            # 値が --multi のような文字列でも、次の option として解釈しない。
            value = next(parts, None)
            if value is None:
                raise ValueError(f"option の値がありません: {part}")
            if part in ("--headers", "--header-lines"):
                opts.headers = int(value)
                if opts.headers < 0:
                    raise ValueError("headers は 0 以上で指定してください")
            elif part == "--column":
                opts.column = int(value)
                if opts.column < 1:
                    raise ValueError("column は 1 以上で指定してください")
            elif part == "--delimiter":
                opts.delimiter = value
            elif part == "--map":
                opts.map = value
            # --fzf-overrides・--query・--preview は ezlo に相当が無いため捨てる
    return opts


def parse_cheat(text: str, variables: dict[str, dict[str, Variable]]) -> list[Snippet]:
    """navi の src/parser.rs の read_lines と同じ規則で snippet と変数を読む。"""
    snippets: list[Snippet] = []
    tags = ""
    mode = ""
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
            mode = ""
        elif line.startswith((";", "@")):
            marker = line[1:].strip()
            if marker == "ezlo:skip":
                mode = "skip"
        elif line.startswith("#"):
            current = Snippet(tags, line[1:].strip(), mode)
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
    return [
        s
        for s in snippets
        if s.mode != "skip" and any(line.strip() for line in s.lines)
    ]


def slug(name: str) -> str:
    # ezlo のプレースホルダは小文字・数字・_ しか認識しないため、navi の変数名を寄せる
    return re.sub(r"[^a-z0-9_]", "_", name.lower())


def unique(base: str, taken: set[str]) -> str:
    name, n = base, 2
    while name in taken:
        name, n = f"{base}_{n}", n + 1
    taken.add(name)
    return name


def tokenize(text: str) -> list[Tok]:
    """シェルの引用符と `$(` の入れ子を追い、placeholder が置かれた引用の中かどうかを付ける。"""
    toks: list[Tok] = []
    stack: list[str] = []
    i, n = 0, len(text)

    def quote() -> str:
        return stack[-1] if stack and stack[-1] in ("'", '"') else ""

    while i < n:
        top = stack[-1] if stack else ""
        c = text[i]
        ctx = quote()
        if top == "$'":
            if c == "\\" and i + 1 < n:
                toks.append(Tok("ch", text[i : i + 2], "$'", text[i : i + 2]))
                i += 2
                continue
            if c == "<" and (match := PH_RE.match(text, i)):
                toks.append(Tok("ph", match.group(1), "$'", match.group(0)))
                i = match.end()
                continue
            if c == "'":
                stack.pop()
                toks.append(Tok("qc", "$'", "$'", c))
            else:
                toks.append(Tok("ch", c, "$'", c))
            i += 1
            continue
        if c == "\n":
            toks.append(Tok("nl", c, ctx, c))
            i += 1
            continue
        if top != "'" and c == "\\" and i + 1 < n:
            if text[i + 1] == "\n":
                toks.append(Tok("cont", "", ctx, text[i : i + 2]))
            else:
                toks.append(Tok("ch", text[i : i + 2], ctx, text[i : i + 2]))
            i += 2
            continue
        if c == "<" and (i == 0 or text[i - 1] != "\\"):
            match = PH_RE.match(text, i)
            if match:
                toks.append(Tok("ph", match.group(1), ctx, match.group(0)))
                i = match.end()
                continue
        if top == "'":
            if c == "'":
                stack.pop()
                toks.append(Tok("qc", c, "'", c))
            else:
                toks.append(Tok("ch", c, "'", c))
        elif top == '"':
            if c == '"':
                stack.pop()
                toks.append(Tok("qc", c, '"', c))
            elif text.startswith("$(", i):
                stack.append(")")
                toks.append(Tok("ch", "$(", '"', "$("))
                i += 2
                continue
            else:
                toks.append(Tok("ch", c, '"', c))
        else:
            if text.startswith("$'", i):
                stack.append("$'")
                toks.append(Tok("qo", "$'", "", "$'"))
                i += 2
                continue
            if text.startswith("$(", i):
                stack.append(")")
                toks.append(Tok("ch", "$(", "", "$("))
                i += 2
                continue
            if c in ("'", '"'):
                stack.append(c)
                toks.append(Tok("qo", c, "", c))
            elif c == "(":
                stack.append(")")
                toks.append(Tok("ch", c, "", c))
            elif c == ")" and top == ")":
                stack.pop()
                toks.append(Tok("ch", c, "", c))
            else:
                toks.append(Tok("ch", c, "", c))
        i += 1
    if stack:
        raise ValueError(
            f"引用符や括弧が閉じていません（末尾の行 {text.count(chr(10)) + 1}）"
        )
    return toks


def single_line(template: str, multi: set[str]) -> str:
    """複数行は改行を復元して同じ zsh 内で評価し、引用や構文をそのまま保つ。

    ezlo の $ 行には実改行を書けない。固定部分は ANSI-C 引用、単一選択値は printf %q、複数選択値は ${(@q)values}
    で評価前に再引用する。値の中の改行・引用・シェル構文を eval のコードにしない。
    """
    if "\n" not in template:
        return template
    parts: list[str] = []
    literal: list[str] = []

    def flush() -> None:
        if literal:
            text = "".join(literal)
            text = text.replace("\\", "\\\\").replace("'", "\\'")
            text = text.replace("\n", "\\n").replace("\r", "\\r")
            parts.append("$'" + text + "'")
            literal.clear()

    for tok in tokenize(template):
        if tok.kind == "ph":
            flush()
            if tok.val in multi:
                # 複数選択は各語を引用してから空白で結ぶ。単一選択の語との連結は変えない。
                parts.append(
                    f'''"$(values=(<{tok.val}>); printf '%s' "${{(j: :)${{(@q)values}}}}")"'''
                )
            else:
                parts.append(f"\"$(printf '%q' <{tok.val}>)\"")
        else:
            literal.append(tok.raw)
    flush()
    return "eval " + "".join(parts)


def standalone(toks: list[Tok], idx: int) -> bool:
    before = toks[idx - 1] if idx else None
    after = toks[idx + 1] if idx + 1 < len(toks) else None
    head = (
        before is None or before.kind in ("nl", "cont") or before.raw[-1] in " \t;|&("
    )
    tail = after is None or after.kind in ("nl", "cont") or after.raw[0] in " \t;|&)"
    return head and tail


def substitute(toks: list[Tok], on_ph) -> str:
    """placeholder を置き換える。引用の中なら、引用を閉じて置換後の語を挟み、また開く。

    ezlo は値を単独でシェルの引用にするため、元の cheat の引用符が残ると値が二重に引用される。
    """
    out: list[str] = []
    fresh = -2
    skip = False
    for idx, tok in enumerate(toks):
        if skip:
            skip = False
            continue
        if tok.kind == "ph":
            repl, wrap = on_ph(tok.val, tok.ctx, standalone(toks, idx))
            # `"${<var>[@]}"` のように変数名の位置に置く値は、引用を閉じると展開が壊れる
            name_position = (
                tok.ctx == '"' and idx > 0 and toks[idx - 1].raw.endswith(("$", "{"))
            )
            if tok.ctx and wrap and not name_position:
                if fresh == len(out) - 1:
                    out.pop()
                else:
                    out.append("'" if tok.ctx == "$'" else tok.ctx)
                out.append(repl)
                nxt = toks[idx + 1] if idx + 1 < len(toks) else None
                if nxt and nxt.kind == "qc" and nxt.val == tok.ctx:
                    skip = True
                else:
                    out.append(tok.ctx)
                    fresh = len(out) - 1
            else:
                out.append(repl)
        else:
            out.append(tok.raw)
            if tok.kind == "qo":
                fresh = len(out) - 1
    return "".join(out)


def names_of(text: str) -> list[str]:
    return list(dict.fromkeys(t.val for t in tokenize(text) if t.kind == "ph"))


def static_candidates(
    var: Variable | None, *, validate: bool = True
) -> list[str] | None:
    """`echo -e "a\\nb"` だけで作った候補は、実行せずに文字列として読む。"""
    if var is None or re.search(r"[$`]", var.command):
        return None
    # 同じ引用符をまたいで別の引数・シェル構文まで候補へ取り込まない。
    match = re.fullmatch(r"""echo -e (?:"([^"]*)"|'([^']*)')""", var.command, re.DOTALL)
    if not match:
        if not re.match(r"""echo -e ["']""", var.command):
            return None
        if not validate and any(
            tok.ctx == "" and tok.kind == "ch" and tok.val in ("|", "&", ";")
            for tok in tokenize(var.command)
        ):
            return None
        if validate:
            raise ValueError(
                "静的候補の echo -e は単一の引用リテラルだけにしてください"
            )
        # 探索時は不正なリテラルも残し、断片・複数語・隣接による展開要否を判定する。
        # この値を本文へ書き込む前に、必ず validate=True で読み直す。
        return var.command[len("echo -e ") :].split(r"\n")
    literal = next(group for group in match.groups() if group is not None)
    # シェルの引用解除と echo -e の二段階で読む escape は、再現できる改行だけ扱う。
    if validate and re.search(r"\\(?!n)", literal):
        raise ValueError("静的候補では \\n 以外の escape を再現できません")
    return literal.replace("\\n", "\n").split("\n")


def awk_delimiter(delimiter: str | None) -> str:
    """navi の delimiter は Rust の正規表現。awk の正規表現で解釈できる形にする。"""
    if delimiter is None:
        return DEFAULT_DELIMITER
    classes = {
        r"\s": "[[:space:]]",
        r"\S": "[^[:space:]]",
        r"\d": "[0-9]",
        r"\w": "[A-Za-z0-9_]",
    }
    result: list[str] = []
    inside_class = False
    class_first = False
    i = 0
    while i < len(delimiter):
        char = delimiter[i]
        if char == "\\":
            escape = delimiter[i : i + 2]
            # awk -F は文字列と ERE の二段階で escape を読む。記号は文字クラスにする。
            # 既存の文字クラス内とリテラルのバックスラッシュは、安全に再現できないので拒否する。
            if not inside_class and escape in classes:
                result.append(classes[escape])
            elif not inside_class and len(escape) == 2 and escape[1] in ".|()*+?${}":
                result.append("[" + escape[1] + "]")
            else:
                raise ValueError(f"awk に変換できない delimiter です: {delimiter!r}")
            i += 2
            continue
        if inside_class and char == "[" and delimiter[i + 1 : i + 2] in (":", ".", "="):
            # POSIX の [:name:] などの内側の ] は、外側の文字クラスを閉じない。
            end = delimiter.find(delimiter[i + 1] + "]", i + 2)
            if end == -1:
                raise ValueError(f"awk に変換できない delimiter です: {delimiter!r}")
            result.append(delimiter[i : end + 2])
            i = end + 2
            class_first = False
            continue
        if char == "[" and not inside_class:
            inside_class = True
            class_first = True
        elif inside_class and char == "^" and class_first:
            pass
        elif inside_class and char == "]" and not class_first:
            inside_class = False
        elif inside_class:
            class_first = False
        result.append(char)
        i += 1
    if inside_class:
        raise ValueError(f"awk に変換できない delimiter です: {delimiter!r}")
    return "".join(result)


def quote(text: str) -> str:
    return "'" + text.replace("'", "'\\''") + "'"


class Types:
    """1 つの spec の type を集め、同じ定義を共有して名前を衝突させない。"""

    def __init__(self) -> None:
        self.by_key: dict[tuple, str] = {}
        self.bodies: list[str] = []
        self.taken: set[str] = set()

    def get(
        self,
        tags: str,
        name: str,
        var: Variable,
        variables: dict[str, Variable],
        arg_of: dict[str, str],
    ) -> str:
        deps = [d for d in names_of(var.command)]
        key = (tags, name, tuple(arg_of[d] for d in deps))
        if key in self.by_key:
            return self.by_key[key]
        type_name = unique(
            f"{re.sub(r'[^a-z0-9_]+', '_', tags.lower()).strip('_')}__{slug(name)}",
            self.taken,
        )
        self.by_key[key] = type_name
        params: dict[str, str] = {}
        taken: set[str] = set()
        for dep in deps:
            params[dep] = unique(slug(dep), taken)
        signature = (
            "(" + ", ".join(f"{params[d]} = arg.{arg_of[d]}" for d in deps) + ")"
            if deps
            else ""
        )
        self.bodies.append(
            "\n".join(
                [
                    f"type {type_name}{signature}",
                    f"  $ {generator(var, params, variables, name.startswith('_'))}",
                    "  cols value line",
                    "  insert value",
                    "  show line",
                ]
            )
        )
        return type_name


def generator(
    var: Variable,
    params: dict[str, str],
    variables: dict[str, Variable],
    fragment: bool,
) -> str:
    """navi の変数の定義を、行ごとに「値<TAB>表示」を出す ezlo の type の $ 行にする。"""
    opts = var.opts

    def on_ph(name: str, ctx: str, _standalone: bool):
        # navi は値をそのまま文字列に差し込むため、引用符の外では語に分かれる。zsh は変数を
        # 展開しても語に分けないので、`${=x}` で同じにする
        if ctx == '"':
            return f"${{{params[name]}}}", False
        if ctx:
            return f'"${{{params[name]}}}"', True
        return f"${{={params[name]}}}", False

    command = substitute(tokenize(var.command), on_ph)
    pipeline = [f"( {command} )"]
    if opts.headers:
        pipeline.append(f"tail -n +{opts.headers + 1}")
    # navi は選んだ行から --column の列を取り出すが、ezlo は挿入する列を生成時に決めるため、
    # 値と元の行を別の列にする。ezlo は値が空の候補を捨てるので、通常の変数は空行を出さない。
    # 断片の変数（generator だけが使うもの）は空行が「何も足さない」選択肢なので、捨てられない
    # 空白 1 つを値にして残す（`${=x}` は空白だけの値を語に分けると 0 語になる）
    value = f"${opts.column}" if opts.column else "$0"
    keep = (
        'if (v == "") { v = " "; d = "(empty)" } print v "\\t" d }'
        if fragment
        else 'if (v != "") print v "\\t" d }'
    )
    awk = f'{{ v = {value}; d = $0; gsub(/\\t/, "  ", v); gsub(/\\t/, "  ", d); {keep}'
    pipeline.append(f"awk -F {quote(awk_delimiter(opts.delimiter))} {quote(awk)}")
    if opts.map and not ESCAPE_MAP_RE.fullmatch(opts.map.strip()):
        pipeline.append(
            "while IFS= read -r row; do"
            f" print -r -- \"$(print -r -- \"${{row%%$'\\t'*}}\" | ( {opts.map} ))\"$'\\t'\"${{row#*$'\\t'}}\";"
            " done"
        )
    # navi の設定（config/navi/config.yaml の shell.command）に合わせて zsh で実行する。
    # rc を読まないのは、起動を速くして ezlo の generator の時間制限に収めるため
    return "zsh -f -c " + quote(" | ".join(pipeline))


def words_inline(tok: Tok, candidates: list[str]) -> bool:
    """候補自体を本文へ書き込まないと意味が変わるか。

    ezlo は挿入する値を 1 語に引用する。`_` で始まる断片の変数と、引用符の外にある複数語の候補
    （`--pickaxe-regex -S`）は、引用すると別の引数になる。引用符の中の候補は元から 1 語なので対象外。
    """
    return tok.val.startswith("_") or (
        tok.ctx == "" and any(len(c.split()) > 1 for c in candidates)
    )


def expand_fragments(
    text: str, defined: dict[str, Variable]
) -> list[tuple[str, list[str]]]:
    """本文へ書き込むべき静的な候補の変数を、候補ごとの recipe に展開する。

    ezlo は挿入する値を引用するため、空白や空の候補を値として渡すと別の引数になる。
    候補を recipe の本文へ書き込めば、選ばない場合に引数が増えない。
    """
    toks = tokenize(text)
    static = {
        t.val: c
        for t in toks
        if t.kind == "ph"
        and (c := static_candidates(defined.get(t.val), validate=False)) is not None
    }
    if any(
        t.kind == "ph" and t.val.startswith("_") and t.val not in static for t in toks
    ):
        raise ValueError("動的な断片の変数は本文へ展開できません")
    inline = {
        t.val
        for t in toks
        if t.kind == "ph" and t.val in static and words_inline(t, static[t.val])
    }
    # 隣の placeholder と 1 語を作る候補（`<file_option><ls_files>`）は、引用すると別の語になる。
    # 隣が本文へ展開される変数なら語は繋がるので、展開の対象にしない
    for i, tok in enumerate(toks):
        if tok.kind != "ph" or tok.val not in static:
            continue
        for j in (i - 1, i + 1):
            if (
                0 <= j < len(toks)
                and toks[j].kind == "ph"
                and toks[j].val not in inline
            ):
                inline.add(tok.val)
    fragments = [n for n in static if n in inline]
    if not fragments:
        return [(text, [])]
    results = []
    choices = []
    for name in fragments:
        # 本文へ展開する候補は元の generator を使わず静的に読むため、escape を検証する。
        candidates = static_candidates(defined[name])
        assert candidates is not None
        opts = defined[name].opts
        # 生成時に任意の shell map を実行しない。列抽出も同じ結果を保証できる範囲だけ扱う。
        if (
            opts.column is not None
            or opts.delimiter is not None
            or (opts.map and not ESCAPE_MAP_RE.fullmatch(opts.map.strip()))
        ):
            raise ValueError(
                f"静的展開では column / delimiter / map を再現できません: {name}"
            )
        choices.append(list(dict.fromkeys(candidates[opts.headers :])))
    for combo in itertools.product(*choices):
        picked = dict(zip(fragments, combo))
        body = "".join(
            picked[t.val] if t.kind == "ph" and t.val in picked else t.raw for t in toks
        )
        results.append((body, [c.strip() for c in combo if c.strip()]))
    return results


def render_snippet(
    snippet: Snippet,
    text: str,
    extra: list[str],
    defined: dict[str, Variable],
    types: Types,
) -> str:
    toks = tokenize(text)
    body_names = list(dict.fromkeys(t.val for t in toks if t.kind == "ph"))
    # 候補の生成に使う変数は、本文に無いと ezlo が聞かないため、本文の末尾のコメントに置いて聞かせる
    deps: list[str] = []
    seen = set(body_names)
    quoted: dict[str, list[bool]] = {}
    queue = [n for n in body_names if n in defined]
    while queue:
        for tok in tokenize(defined[queue.pop(0)].command):
            if tok.kind != "ph":
                continue
            quoted.setdefault(tok.val, []).append(bool(tok.ctx))
            if tok.val not in seen:
                seen.add(tok.val)
                deps.append(tok.val)
                if tok.val in defined:
                    queue.append(tok.val)
    taken: set[str] = set()
    arg_of = {name: unique(slug(name), taken) for name in [*body_names, *deps]}

    def on_ph(name: str, ctx: str, is_standalone: bool):
        quoted.setdefault(name, []).append(bool(ctx))
        if not ctx and is_standalone and RAW_NAME_RE.search(arg_of[name]):
            return f"${{(Q)${{(z)${{:-<{arg_of[name]}>}}}}}}", False
        return f"<{arg_of[name]}>", True

    template = substitute(toks, on_ph)
    if deps:
        template += " # " + " ".join(f"<{arg_of[d]}>" for d in deps)
    args = []
    multi_names: set[str] = set()
    for name in [*body_names, *deps]:
        var = defined.get(name)
        if var is None:
            continue
        type_name = types.get(snippet.tags, name, var, defined, arg_of)
        # navi は引用符の中の複数選択を 1 つの文字列にまとめて渡すが、ezlo は選んだ値を別々の語にする。
        # 引用符の中でしか使わない変数は、単一選択にして 1 語のまま渡す
        multi = var.opts.multi and not all(quoted.get(name, [False]))
        if multi:
            multi_names.add(arg_of[name])
        dots = "..." if multi else ""
        args.append(f"  arg <{arg_of[name]}{dots}> {type_name}")
    label = f"[{snippet.tags}] {snippet.comment}"
    if extra:
        label += f" ({' '.join(extra)})"
    label = label.replace("\\", "\\\\").replace('"', '\\"')
    return "\n".join(
        [f'recipe "{label}"', f"  $ {single_line(template, multi_names)}", *args]
    )


def render(snippets: list[Snippet], variables: dict[str, dict[str, Variable]]) -> str:
    types = Types()
    recipes: list[str] = []
    for snippet in snippets:
        text = "\n".join(snippet.lines).strip()
        defined = variables.get(snippet.tags, {})
        for body, extra in expand_fragments(text, defined):
            recipes.append(render_snippet(snippet, body, extra, defined, types))
    if not recipes:
        return ""
    return HEADER + "\n" + "\n\n".join([*types.bodies, *recipes]) + "\n"


def write_private(path: Path, text: str) -> None:
    # 非公開の cheat から作った spec を、書き込みの開始時点から所有者だけが読める状態にする。
    # umask に頼らず、開く時点で 0600 を指定する
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def exchange(stage: Path, output: Path) -> None:
    """既存 directory と検証済み directory を 1 回の操作で交換する。失敗時は両方を残す。"""
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        rename = libc.renamex_np
        rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        args = (os.fsencode(stage), os.fsencode(output), 2)  # RENAME_SWAP
    elif sys.platform.startswith("linux"):
        rename = libc.renameat2
        rename.argtypes = [
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_uint,
        ]
        args = (
            -100,
            os.fsencode(stage),
            -100,
            os.fsencode(output),
            2,
        )  # RENAME_EXCHANGE
    else:
        raise OSError("この OS では directory の atomic exchange に対応していません")
    rename.restype = ctypes.c_int
    if rename(*args) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(output))


def publish(
    output: Path, render_source: Callable[[], dict[str, str]], check: bool = False
) -> None:
    """Git・dotfiles の収集外で検証し、排他した上で directory を atomic に交換する。"""
    if output.is_symlink() or (output.exists() and not output.is_dir()):
        raise ValueError(f"出力先は通常の directory にしてください: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    # 同じ mount 内に置いて directory の交換を可能にする。同期先のこの作業領域は
    # .gitignore と 3 つの mise*.toml の dotfiles exclude の両方で除外する。
    work = output.parent / ".ezlo-sync"
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (work / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        # 強制終了後の残骸も収集対象にはならない。現在の出力は交換の前後とも完全な一式。
        for stale in work.glob("stage.*"):
            shutil.rmtree(stale)
        # 入力の読み取りも同じロック内に置き、古い世代の後出し公開を防ぐ。
        rendered = render_source()
        stage = Path(tempfile.mkdtemp(prefix="stage.", dir=work))
        try:
            for name, text in rendered.items():
                write_private(stage / f"{name}.ezlo", text)
            if check and rendered:
                subprocess.run(
                    ["ezlo", "check", *map(str, sorted(stage.glob("*.ezlo")))],
                    check=True,
                )
            if output.exists():
                exchange(stage, output)
            else:
                stage.rename(output)
        finally:
            shutil.rmtree(stage, ignore_errors=True)


def output_name(path: Path) -> str:
    return path.name.removesuffix(".md").removesuffix(".cheat")


def render_source(source: Path, public_only: bool = False) -> dict[str, str]:
    if not source.is_dir():
        raise ValueError(f"入力 directory がありません: {source}")
    cheats = sorted(source.glob("*.cheat")) + sorted(source.glob("*.cheat.md"))
    # navi は同じタグの変数をファイルをまたいで共有する。非公開の cheat の変数は
    # 公開の spec に混ざるとコミットされるため、公開の変数とは別に集める
    public: dict[str, dict[str, Variable]] = {}
    private: dict[str, dict[str, Variable]] = {}
    parsed: dict[str, list[Snippet]] = {}
    for path in cheats:
        is_secret = output_name(path).endswith(".secret")
        if public_only and is_secret:
            continue
        try:
            snippets = parse_cheat(
                path.read_text(encoding="utf-8"), private if is_secret else public
            )
        except ValueError as error:
            message = "非公開 cheat を解析できません" if is_secret else str(error)
            raise SystemExit(f"{path}: {message}") from None
        parsed.setdefault(output_name(path), []).extend(snippets)
    merged = {
        tags: {**public.get(tags, {}), **private.get(tags, {})}
        for tags in {*public, *private}
    }
    # 途中の cheat の変換で失敗したときに、既存の spec だけが消えて残りが壊れないよう、
    # 全件を描画し終えてから出力 directory を触る
    rendered: dict[str, str] = {}
    for name, snippets in parsed.items():
        variables = merged if name.endswith(".secret") else public
        try:
            text = render(snippets, variables) if snippets else ""
        except ValueError as error:
            message = (
                "非公開 cheat を変換できません"
                if name.endswith(".secret")
                else str(error)
            )
            raise SystemExit(f"{name}: {message}") from None
        if text:
            rendered[name] = text
    return rendered


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="ezlo check に成功した出力だけを公開する"
    )
    parser.add_argument(
        "--public-only", action="store_true", help="公開 cheat だけを読み取り生成する"
    )
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source, output = args.source, args.output
    if not source.is_dir():
        parser.error(f"入力 directory がありません: {source}")
    publish(
        output,
        lambda: render_source(source, public_only=args.public_only),
        check=args.check,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
