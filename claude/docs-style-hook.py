#!/usr/bin/env python3
# Claude の書いた日本語を、人が読みやすい形に直させる hook。Stop と PostToolUse（Write / Edit / MultiEdit）に登録する。
#
# - Stop: 最後の応答を yomiyasu の lint に通し、英語の術語を無理に和訳した語（版、台帳、背景実行など）があれば
#   1 ターンに 1 回だけ書き直させる。
# - PostToolUse: HTML か Markdown の文書を書いたら、本文を同じ lint に通す。あわせて、ファイルごとに 1 回だけ
#   i-have-adhd の書き方を文書向けにしたチェックリストを返し、書き出した結果をもとに直させる。
#   i-have-adhd の規則（冒頭に結論、箇条書きの数など）は機械で判定できないので、検出ではなく見直しを求める。
#   「OK か確かめる」だけでは自分の文書を甘く判定しやすいので、引用や件数など事実を書き出させる。
#
# yomiyasu の lint は APM で配布した skill のものを使う。skill は追加アカウントと sbx へ skills ディレクトリごと
# 共有されるので、mise で別に取得しない（バージョンも skill と揃う）。
# 文体の規則（読点や長文など）は応答では誤検知が多いので、術語の規則だけを拾う。
# 語の一覧は dotfiles の config/yomiyasu/words を使う。devcontainer では ~/.config が配置されないため、
# hook の実体（dotfiles の checkout）から探す。
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RULES = {"translated_term", "calque", "slop_vocabulary", "project_term"}
MAX_FINDINGS = 10
WORDS = Path(__file__).resolve().parents[1] / "config" / "yomiyasu" / "words"
HTML_SUFFIXES = (".html", ".htm")
MARKDOWN_SUFFIXES = (".md", ".markdown")
# lint は行頭のタグを Markdown の HTML ブロックとみなして飛ばすので、タグを外した本文を渡す。
# コードは lint の対象外と揃えるため、pre と code の中身も外す。
HIDDEN_BLOCKS = re.compile(
    r"<(script|style|pre|code)\b[^>]*>.*?</\1\s*>|<!--.*?-->", re.IGNORECASE | re.DOTALL
)
# インライン要素まで改行にすると「<b>背景</b>実行」のような語が分かれて lint をすり抜けるので、改行にするのはブロック要素だけにする。
# インライン要素は種類が多く漏れやすいので、列挙するのはブロック要素の側にする。
BLOCK_TAG = re.compile(
    r"</?(?:address|article|aside|blockquote|body|br|caption|dd|details|dialog|div|dl|dt|fieldset|figcaption|figure"
    r"|footer|form|h[1-6]|head|header|hr|html|li|main|nav|ol|p|section|summary|table|tbody|td|tfoot|th|thead|title"
    r"|tr|ul)\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>",
    re.IGNORECASE,
)
TAG = re.compile(r"<(?:[^>\"']|\"[^\"]*\"|'[^']*')*>")
# 引用（>）やリスト（-、1.）の中のコードブロックも本文と誤らないよう、行頭のこれらの記号を読み飛ばしてから fence を探す。
MARKDOWN_FENCE = re.compile(
    r"((?:[ \t]*(?:>|(?:[-*+]|\d{1,9}[.)])(?=[ \t])))*)([ \t]*)(`{3,}|~{3,})(.*)"
)

CHECKLIST = """\
docs-style: `{path}` は人が読む文書です。次の 5 点を、該当箇所を書き出してから判断し、違反があれば Edit で直してください。
1. 冒頭（最初の見出しから 3 行）を引用する。結論と、読者が次にすることが入っていなければ冒頭に足す
2. 6 項目以上の箇条書きと表を、見出しと項目数で挙げる。関連する項目をまとめて分けられるなら分ける（全件が要る一覧は残す）
3. 手順を文章でつないだ段落（「〜して、〜してから」）を挙げる。番号付きの手順にする
4. 「少し」「しばらく」「いくつか」など量や時間のあいまいな表現を挙げる。数や単位に直す
5. 前置き、まとめの繰り返し、締めのあいさつを挙げる。削る
書き出した結果がすべて「なし」なら、直さずに終えてかまいません。"""


def has_japanese(text: str) -> bool:
    return any("぀" <= ch <= "ヿ" or "一" <= ch <= "鿿" for ch in text)


def find_lint() -> Path | None:
    for base in (os.environ.get("CLAUDE_CONFIG_DIR"), str(Path.home() / ".claude")):
        if not base:
            continue
        path = Path(base) / "skills" / "yomiyasu" / "scripts" / "yomiyasu_lint.py"
        if path.is_file():
            return path
    return None


def lint_terms(text: str, cwd: str | None, edited: str | None = None) -> list[str]:
    if not has_japanese(text):
        return []
    lint = find_lint()
    if lint is None:
        return []
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                str(lint),
                "--json",
                *(["--words", str(WORDS)] if WORDS.is_dir() else []),
                "-",
            ],
            input=text.encode(),
            capture_output=True,
            timeout=10,
            check=False,
            cwd=cwd if cwd and os.path.isdir(cwd) else None,
        )
        findings = json.loads(result.stdout).get("findings", [])
    except (
        OSError,
        subprocess.TimeoutExpired,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ):
        return []

    hits = [f for f in findings if f.get("rule") in RULES]
    if edited is not None:
        # Edit の断片だけを lint すると、pre や script の内側の断片を本文と誤るので、ファイル全体を lint して書いた行に絞る。
        # 空行や記号だけの行はどの指摘にも部分一致してしまうので、日本語を含む行だけで照合する。
        edited_lines = [
            line.strip() for line in edited.splitlines() if has_japanese(line)
        ]
        hits = [
            f
            for f in hits
            if any(
                line in f.get("snippet", "") or f.get("snippet", "").strip() in line
                for line in edited_lines
            )
        ]
    lines = [
        f"- {f.get('snippet', '').strip()}\n  {f.get('message', '').strip()}"
        for f in hits[:MAX_FINDINGS]
    ]
    if len(hits) > MAX_FINDINGS:
        lines.append(f"- ほか {len(hits) - MAX_FINDINGS} 件")
    return lines


def html_text(source: str) -> str:
    text = TAG.sub("", BLOCK_TAG.sub("\n", HIDDEN_BLOCKS.sub("\n", source)))
    return "\n".join(
        line.strip() for line in html.unescape(text).splitlines() if line.strip()
    )


def written_fragments(tool_name: str, tool_input: dict) -> list[str]:
    if tool_name == "Write":
        return [tool_input.get("content") or ""]
    if tool_name == "Edit":
        return [tool_input.get("new_string") or ""]
    if tool_name == "MultiEdit":
        return [e.get("new_string") or "" for e in tool_input.get("edits") or []]
    return []


def source_before_edit(source: str, response: dict) -> str | None:
    original = response.get("originalFile")
    if isinstance(original, str):
        return original
    # PostToolUse では削除済みなので、Edit が返す差分を逆適用して削除前の位置を調べる。
    patches = response.get("structuredPatch") or []
    if not patches:
        return None
    lines = source.splitlines()
    for patch in reversed(patches):
        start = max(0, patch["newStart"] - 1)
        patch_lines = patch["lines"]
        after = [line[1:] for line in patch_lines if line.startswith((" ", "+"))]
        before = [line[1:] for line in patch_lines if line.startswith((" ", "-"))]
        if lines[start : start + len(after)] != after:
            return None
        lines[start : start + len(after)] = before
    return "\n".join(lines)


def markdown_code_spans(source: str) -> list[tuple[int, int]]:
    spans = []
    opening = None
    offset = 0
    for line in source.splitlines(keepends=True):
        fence = MARKDOWN_FENCE.match(line)
        if fence:
            container, indent, marker, tail = fence.groups()
            if opening is None:
                # 記号なしで 4 文字以上字下げした行は、インデントのコードブロックの中身なので fence にしない。
                if (container or len(indent.expandtabs(4)) < 4) and (
                    marker[0] != "`" or "`" not in tail
                ):
                    opening = (offset, marker, container.count(">"))
            elif (
                # コードの中の「- ```」や「> ```」で閉じないよう、閉じる fence には開いたときと同じ引用の深さだけを認める。
                not container.replace(">", "").strip()
                and container.count(">") == opening[2]
                and marker[0] == opening[1][0]
                and len(marker) >= len(opening[1])
                and not tail.strip()
            ):
                spans.append((opening[0], offset + len(line)))
                opening = None
        offset += len(line)
    if opening is not None:
        spans.append((opening[0], len(source)))
    return spans


def outside_hidden_blocks(
    source: str, fragments: list[str], *, markdown: bool = False
) -> list[str]:
    # Edit の断片は script や pre の開始タグを含まないことが多いので、断片だけでは本文か判断できない。ファイル内の位置で判断する。
    spans = (
        markdown_code_spans(source)
        if markdown
        else [m.span() for m in HIDDEN_BLOCKS.finditer(source)]
    )

    def hidden(fragment: str) -> bool:
        # 同じ文字列が本文にもあれば、どちらを直したか分からないので本文とみなす。
        starts = [m.start() for m in re.finditer(re.escape(fragment), source)]
        return bool(starts) and all(
            any(s <= start and start + len(fragment) <= e for s, e in spans)
            for start in starts
        )

    return [f for f in fragments if not hidden(f)]


def first_visit(session_id: str, path: str) -> bool:
    # 同じファイルへの 2 回目以降の Edit でチェックリストを出すと、直すたびに見直しを繰り返すので 1 回に限る。
    key = hashlib.sha256(f"{session_id}\0{os.path.realpath(path)}".encode()).hexdigest()
    state = Path(tempfile.gettempdir()) / "docs-style-hook"
    try:
        state.mkdir(mode=0o700, exist_ok=True)
        os.close(os.open(state / key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        return False
    except OSError:
        return True
    return True


def on_stop(payload: dict) -> str | None:
    # block 後の再停止では通す。通さないと、残してよい語でも書き直しを繰り返す。
    if payload.get("stop_hook_active"):
        return None
    hits = lint_terms(payload.get("last_assistant_message") or "", payload.get("cwd"))
    if not hits:
        return None
    return (
        "yomiyasu: 直前の応答に、英語の術語を無理に和訳した可能性のある語があります。\n"
        + "\n".join(hits)
        + "\n\n該当する語は、開発現場で定着したカタカナ語か英語（`` ` `` で囲む）に直し、応答全体を書き直してください。"
        "文脈上その語が正しい場合は、書き直さずに同じ内容で終えてかまいません。"
    )


def on_post_tool_use(payload: dict) -> str | None:
    tool_input = payload.get("tool_input") or {}
    path = tool_input.get("file_path") or ""
    if path.lower().endswith(HTML_SUFFIXES):
        to_text = html_text
    elif path.lower().endswith(MARKDOWN_SUFFIXES):
        to_text = str
    else:
        return None
    fragments = [
        f for f in written_fragments(payload.get("tool_name") or "", tool_input) if f
    ]
    try:
        source = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        source = None
    if source is not None:
        visible = outside_hidden_blocks(source, fragments, markdown=to_text is str)
        edits = (
            tool_input.get("edits") or []
            if payload.get("tool_name") == "MultiEdit"
            else [tool_input]
            if payload.get("tool_name") == "Edit"
            else []
        )
        deleted = [e.get("old_string") or "" for e in edits if not e.get("new_string")]
        if deleted:
            before = source_before_edit(source, payload.get("tool_response") or {})
            # 変更前の位置が分からないときは本文削除を見落とさないよう、見直しの対象にする。
            deleted = (
                outside_hidden_blocks(before, deleted, markdown=to_text is str)
                if before is not None
                else deleted
            )
        # コードの中だけを直したときは、読む本文が変わっていないので見直させない。
        if (fragments or edits) and not (visible or deleted):
            return None
        fragments = visible
    written = to_text("\n".join(fragments))
    text = written if source is None else to_text(source)
    if not has_japanese(text):
        return None
    sections = []
    if first_visit(payload.get("session_id") or "", path):
        sections.append(CHECKLIST.format(path=path))
    hits = lint_terms(text, payload.get("cwd"), written)
    if hits:
        sections.append(
            "yomiyasu: 書いた本文に、英語の術語を無理に和訳した可能性のある語があります。\n"
            + "\n".join(hits)
            + "\n\n該当する語は、開発現場で定着したカタカナ語か英語に Edit で直してください。"
            "文脈上その語が正しい場合は、直さなくてかまいません。"
        )
    return "\n\n".join(sections) or None


def main() -> int:
    if os.environ.get("DOCS_STYLE_HOOK_DISABLE") == "1":
        return 0
    try:
        payload = json.loads(sys.stdin.buffer.read())
    except (UnicodeDecodeError, json.JSONDecodeError):
        return 0
    if not isinstance(payload, dict):
        return 0
    event = payload.get("hook_event_name")
    if event == "Stop":
        reason = on_stop(payload)
    elif event == "PostToolUse":
        reason = on_post_tool_use(payload)
    else:
        return 0
    if reason:
        # ロケールに依らず出力できるよう、非 ASCII は \u でエスケープする。
        print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
