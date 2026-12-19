"""code-structure-review.json と変異の結果から、コード解説の HTML を作る。

    python3 render_code_structure_review.py --workdir WORK --out plan/code-structure-review-<対象名>_<タイトル>.html [--repo REPO]
    python3 render_code_structure_review.py --workdir WORK --check   # 検証だけ

WORK/mutations/<カードの id>.result.json（mutate.py の出力）があれば、各行の変異の結果をそこから読む。
結果を code-structure-review.json に書き写さない。コードの行は repo_root（--repo で上書き）の sha から読み、
sha が無ければ作業ツリーから読む。pr-brief は load・render_cards・rest_html・nav_links・assets を import して
自分のページに埋め込む。

ページは「overview → 前提 → 部品ごとの節（コードは常に表示、解説は折りたたみ）→ 全体の流れ」の順に並ぶ。

code-structure-review.json の書式（? は省略可）:

    {"title": "retry.ts", "repo": "owner/name", "sha": "fa02ea86...", "repo_root": "/abs",
     "target": {"kind": "pr|path|review-comment", "label": "#123", "url"?: "...", "comment"?: "..."},
     "verify": "run|skipped",
     "overview": "このファイルは 3 つの部品でできています。どれも〜への対策です。",
     "premise"?: {"title": "なぜ〜が必要か", "points": ["前提の箇条"]},
     "cards": [{
       "id": "c1", "title": "`retryOnce`: 失敗したら 1 回だけ送り直す", "kinds": ["A", "B"],
       "location": {"path": "src/a.ts", "lines": [13, 38]},
       "question"?: "レビューコメントで聞かれたこと（意味のあるものだけ）",
       "doc"?: {"path": "design.md", "lines": [200, 200], "text": "文書の文", "match": "コードとの対応",
                "mismatch"?: "食い違い（事実だけ）"},
       "lead"?: "見出しの下に常に出す 1〜2 文（例: 2 つの問題に対処しています）",
       # 節の中身。parts があれば小節（3-a・3-b）ごとに同じ項目を書く
       "code"?: [[13, 20], [27, 35]],          # 表示する行。省略時は parts が無ければ location.lines
       "notes"?: [{"line": 28, "text": "ここから issue() は失敗する（③を防ぐ）"}],  # 行末のコメント
       "explain"?: ["段落。「- 」で始まる要素は箇条書きにまとめる"],
       "timeline"?: {"lead"?: "対策が無いと", "steps": ["ログアウトが始まる", "← ここで壊れる"]},
       "reasons"?: [{"id": "r1", "lines": [21, 23], "code": "inFlight ??= ...", "why": "なぜ必要か",
                     "survivor"?: {"verdict": "missing-test|unnecessary", "why": "根拠"}}],
       "after"?: ["表の後に書く補足の段落"],
       "parts"?: [{"title": "`inFlight`: 同時の発行を 1 本にまとめる", "lead"?, "code", "notes"?,
                   "explain"?, "timeline"?, "reasons"?, "after"?}],
       "alternatives"?: [{"approach": "別の書き方", "why_not": "選ばない理由"}],
       # B（込み入った・不要に見える箇所）
       "history"?: [{"what": "何があったか",
                     "source": {"kind": "commit|pr|review|ticket|spec|external|test", "ref": "95f42aa702",
                                "url"?: "https://...", "path"?: "...", "lines"?: [1, 2]}}],
       "cause"?: {"category": "spec|external|legacy|patchwork|misunderstanding|unknown",
                  "detail": "分類の中身", "followup": "代わりの案・まだ要るか・誰に聞くか"},
       # 共通
       "verdict": "best|reasonable|improvable|needs-spec", "verdict_reason": "根拠",
       "rewrite"?: {"diff": "unified diff", "note"?: "..."},             # improvable では必須
       "spec_change"?: {"requirement": "...", "simpler": "...", "impact": "..."},  # needs-spec では必須
       "verify_note"?: "未検証の理由など", "evidence"?: ["推測でない根拠の補足"]}],
     "flow"?: {"title": "全体の流れ（`client.ts` との関係）", "tree": "呼び出しの木（テキスト）",
               "notes": ["なぜこう分けているか"]},
     "skipped": [{"path": "...", "lines": [1, 2], "why": "選ばれなかった候補（score・目印）"}],
     "unknowns": ["確かめられなかったこと"]}

A のカードは reasons（parts の中でもよい）、B のカードは history と cause を必須にする。reasons の id は
parts を含めてカードの中で一意にする。根拠の無い記述は本文に「推測」と書く。変異が生き残った行（survived）には
survivor を必須にする。
"""

import argparse
import html
import json
import re
import subprocess
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_VERSION = "1.1"
esc = html.escape
VERDICTS = {
    "best": "最善",
    "reasonable": "妥当",
    "improvable": "改善余地あり",
    "needs-spec": "仕様の判断が要る",
}
CAUSES = {
    "spec": "仕様の要請",
    "external": "外部の制約",
    "legacy": "経緯の名残",
    "patchwork": "修正の上塗り",
    "misunderstanding": "実装の誤解",
    "unknown": "不明",
}
SURVIVORS = {"missing-test": "テストが足りない", "unnecessary": "その書き方が不要"}
SOURCES = {"commit", "pr", "review", "ticket", "spec", "external", "test"}
HASH_COMMENT = {".py", ".sh", ".bash", ".zsh", ".rb", ".yaml", ".yml", ".toml", ".pl", ".r"}
DASH_COMMENT = {".sql", ".lua", ".hs"}


class CodeStructureReviewError(Exception):
    pass


def inline(text: str) -> str:
    """`code`・[文字](URL)・裸の URL だけを HTML にする。"""
    parts = re.split(r"(`[^`]+`)", text or "")
    out = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            out.append(f"<code>{esc(part[1:-1])}</code>")
        else:
            out.append(link_urls(part))
    return "".join(out)


URL_START = re.compile(r"\[([^\]]+)\]\((?=https?://)|https?://")
URL_CHAR = re.compile(r"[A-Za-z0-9\-._~:/?#@!$&'()*+,;=%\[\]]")
URL_LAST = re.compile(r"[A-Za-z0-9\-_~/#=&%)]")  # 文末の句読点や閉じていない括弧は URL に含めない


def url_end(text: str, pos: int, markdown: bool) -> int | None:
    """秘匿対象の候補を広く走査する。裸 URL の本文境界はここでは決めない。"""
    depth = 0
    for i in range(pos, len(text)):
        ch = text[i]
        # 区切りの後の別 URL は個別に秘匿する。値の中の token=https://... は分割しない。
        if (
            not markdown
            and i > pos
            and text[i - 1] in "、。・,;"
            and text.startswith(("http://", "https://"), i)
        ):
            return i
        if ch == ")" and depth == 0:
            return i
        if ch in "()":
            depth += 1 if ch == "(" else -1
        elif ch.isspace() or (not markdown and ord(ch) < 128 and not URL_CHAR.match(ch)):
            return None if markdown else i
    return None if markdown else len(text)


def bare_url_end(url: str) -> int:
    """候補からリンク・表示範囲を選ぶ。句読点の先に URL 構文があれば走査を切らない。"""
    # ASCII 終端だけでは token=秘密値 が本文へ漏れる。日本語の文末句読点を
    # 本文の区切りとして扱い、後方に ASCII URL 文字がある場合は候補内に残す。
    last_ascii = max((i for i, ch in enumerate(url) if URL_CHAR.match(ch)), default=-1)
    end = len(url)
    for i, ch in enumerate(url):
        if ch in "、。！？・" and i > last_ascii:
            end = i
            break
    # Unicode の閉じ括弧・引用符は対応する開きがある場合にはパスの一部。
    # 対応しないものと末尾句読点は本文に残す。候補の走査自体は既に完了している。
    opens = {"Pe": 0, "Pf": 0}
    last = 0
    for i, ch in enumerate(url[:end]):
        category = unicodedata.category(ch)
        if category in ("Ps", "Pi"):
            opens["Pe" if category == "Ps" else "Pf"] += 1
        paired = category in opens and opens[category] > 0
        if category in opens and not paired:
            return last
        if paired:
            opens[category] -= 1
        if URL_LAST.match(ch) or (ord(ch) > 127 and not category.startswith("P")) or paired:
            last = i + 1
    return last


SECRET_KEY = re.compile(
    r"token|key|secret|signature|password|passwd|credential|code", re.IGNORECASE
)


def mask_secrets(url: str) -> str | None:
    """認証情報や秘密のクエリ・フラグメントを *** にした URL を返す。秘密が無ければ None。"""
    try:
        parts = urlsplit(url)
    except ValueError:
        return re.sub(r"[?#].*", "?***", url)
    found = "@" in parts.netloc
    netloc = "***@" + parts.netloc.rpartition("@")[2] if found else parts.netloc

    def mask(params: str) -> str:
        nonlocal found
        out = []
        for param in params.split("&"):
            name, sep, value = param.partition("=")
            if sep and value and SECRET_KEY.search(unquote(name)):
                param, found = f"{name}=***", True
            out.append(param)
        return "&".join(out)

    masked = urlunsplit((parts.scheme, netloc, parts.path, mask(parts.query), mask(parts.fragment)))
    return masked if found else None


def url_spans(text: str, *, plain_text: bool = False):
    """文中の URL ごとに (開始, 終了, リンクの HTML) を返す。"""
    pos = 0
    while m := URL_START.search(text, pos):
        label = m.group(1)
        end = url_end(text, m.end(), label is not None)
        if end is None:
            pos = m.end()
            continue
        start = m.end() if label is not None else m.start()
        candidate = text[start:end]
        if label is None:
            display_end = bare_url_end(candidate)
            # 境界判定で秘密の query/fragment を本文に取り残さないための安全弁。
            # 切り離す本文側にも秘密があれば、表示範囲に秘密があっても候補全体を秘匿する。
            suffix_secret = mask_secrets("https://example.invalid/" + candidate[display_end:])
            if mask_secrets(candidate) is None or (
                mask_secrets(candidate[:display_end]) is not None and suffix_secret is None
            ):
                end = start + display_end
        url = text[start:end]
        pos = end + (label is not None)
        masked = mask_secrets(url)
        if label is not None:
            label = sanitize_url_text(label)
        if masked is None:
            output = (
                (label or url) if plain_text else f'<a href="{esc(url)}">{esc(label or url)}</a>'
            )
            yield m.start(), pos, output
        else:  # HTML は共有されるので、秘密を含む URL はリンクにも文字にも残さない
            output = f"{label} ({masked})" if label else masked
            yield m.start(), pos, output if plain_text else esc(output)


def link_urls(text: str) -> str:
    out, pos = [], 0
    for start, end, anchor in url_spans(text):
        out += [esc(text[pos:start]), anchor]
        pos = end
    return "".join(out + [esc(text[pos:])])


def sanitize_url_text(text: str) -> str:
    """共有レポートのURL秘匿規則を、HTML化せず説明文にも適用する。"""
    out, pos = [], 0
    for start, end, value in url_spans(text, plain_text=True):
        out += [text[pos:start], value]
        pos = end
    return "".join(out + [text[pos:]])


def safe_url(url: str | None) -> str | None:
    return url if url and re.match(r"^https?://", url) else None


def lines_label(lines: list[int] | None) -> str:
    if not lines:
        return ""
    return f"L{lines[0]}" if lines[0] == lines[-1] else f"L{lines[0]}-{lines[-1]}"


def sections(card: dict) -> list[dict]:
    return [card, *(card.get("parts") or [])]


def all_reasons(card: dict) -> list[dict]:
    return [reason for section in sections(card) for reason in section.get("reasons") or []]


def validate(data: dict) -> list[str]:
    errors = []
    for key in ("title", "target", "overview", "cards"):
        if key not in data:
            errors.append(f"{key} が無い")
    ids = set()
    for index, card in enumerate(data.get("cards", [])):
        where = f"cards[{index}]（{card.get('id', '?')}）"
        for key in ("id", "title", "kinds", "location", "verdict", "verdict_reason"):
            if not card.get(key):
                errors.append(f"{where}: {key} が無い")
        if card.get("id") in ids:
            errors.append(f"{where}: id が重複している")
        ids.add(card.get("id"))
        if not re.fullmatch(r"[A-Za-z0-9_-]+", str(card.get("id", ""))):
            errors.append(f"{where}: id は英数字・-・_ だけにする")
        kinds = card.get("kinds") or []
        if not kinds or set(kinds) - {"A", "B"}:
            errors.append(f"{where}: kinds は A・B の組み合わせ")
        if card.get("verdict") not in VERDICTS:
            errors.append(f"{where}: verdict は {'・'.join(VERDICTS)} のどれか")
        location = card.get("location") or {}
        if not location.get("path") or len(location.get("lines") or []) != 2:
            errors.append(f"{where}: location は path と lines [開始, 終了]")
        elif Path(location["path"]).is_absolute() or ".." in Path(location["path"]).parts:
            errors.append(f"{where}: location.path は repo_root からの相対パスにする")
        for part in card.get("parts") or []:
            if not part.get("title"):
                errors.append(f"{where}: parts の title が無い")
            if not part.get("code"):
                errors.append(f"{where}: parts の各小節には code（表示する行）が要る")
        for section in sections(card):
            for span in section.get("code") or []:
                if len(span) != 2 or span[0] > span[1]:
                    errors.append(f"{where}: code は [開始, 終了] の並び")
            if section.get("timeline") and not section["timeline"].get("steps"):
                errors.append(f"{where}: timeline には steps が要る")
        reasons = all_reasons(card)
        if "A" in kinds and not reasons:
            errors.append(f"{where}: A のカードには reasons が要る")
        if "B" in kinds and not card.get("history"):
            errors.append(f"{where}: B のカードには history が要る")
        if ("B" in kinds or "cause" in card) and (card.get("cause") or {}).get(
            "category"
        ) not in CAUSES:
            errors.append(f"{where}: cause.category は {'・'.join(CAUSES)} のどれか")
        for item in card.get("history") or []:
            if not isinstance(item.get("what"), str) or not item["what"].strip():
                errors.append(f"{where}: history の各項目には what（何が起きたか）が要る")
            if (item.get("source") or {}).get("kind") not in SOURCES:
                errors.append(f"{where}: history の source.kind は {'・'.join(sorted(SOURCES))}")
        reason_ids = [reason.get("id") for reason in reasons]
        if len(reason_ids) != len(set(reason_ids)):
            errors.append(f"{where}: reasons の id が重複している（parts を含めて一意にする）")
        for reason in reasons:
            for key in ("id", "lines", "why"):
                if not reason.get(key):
                    errors.append(f"{where}: reasons の {key} が無い")
            survived = (reason.get("mutation") or {}).get("status") == "survived"
            if survived or "survivor" in reason:
                survivor = reason.get("survivor") or {}
                if survivor.get("verdict") not in SURVIVORS or not survivor.get("why"):
                    errors.append(
                        f"{where}: {reason.get('id')} の survivor は verdict"
                        f"（{'・'.join(SURVIVORS)}）と why が要る"
                        + ("（変異が生き残ったので必須）" if survived else "")
                    )
        if card.get("verdict") == "improvable" and not (card.get("rewrite") or {}).get("diff"):
            errors.append(f"{where}: improvable には rewrite.diff が要る")
        if card.get("verdict") == "needs-spec":
            spec = card.get("spec_change") or {}
            if not all(spec.get(k) for k in ("requirement", "simpler", "impact")):
                errors.append(f"{where}: needs-spec には spec_change が要る")
    return errors


def merge_results(data: dict, workdir: Path) -> None:
    for card in data.get("cards", []):
        path = workdir / "mutations" / f"{card.get('id')}.result.json"
        if not path.is_file():
            continue
        result = json.loads(path.read_text(encoding="utf-8"))
        card["mutation_run"] = {
            "command": result.get("command"),
            "baseline": result.get("baseline"),
        }
        by_reason: dict[str, list] = {}
        for mutant in result.get("mutants", []):
            if mutant.get("kind") == "rewrite":
                card.setdefault("rewrite", {})["mutation"] = mutant
            elif mutant.get("reason"):
                by_reason.setdefault(mutant["reason"], []).append(mutant)
        for reason in all_reasons(card):
            mutants = by_reason.get(reason.get("id"))
            if mutants:
                # 1 行に複数の変異を入れたときは、1 つでも生き残れば守られていないとみなす
                survived = [m for m in mutants if m.get("status") == "survived"]
                reason["mutation"] = survived[0] if survived else mutants[0]
                reason["mutations"] = mutants


def load(workdir: Path) -> dict:
    data = json.loads((workdir / "code-structure-review.json").read_text(encoding="utf-8"))
    try:
        merge_results(data, workdir)
        errors = validate(data)
    except (AttributeError, TypeError, KeyError) as error:
        raise CodeStructureReviewError(
            f"code-structure-review.json の形が不正: {error!r}"
        ) from error
    if errors:
        raise CodeStructureReviewError(
            "code-structure-review.json が不正:\n" + "\n".join(f"- {e}" for e in errors)
        )
    return data


def read_code(data: dict, path: str, repo: Path | None) -> list[str] | None:
    root = repo or (Path(data["repo_root"]) if data.get("repo_root") else None)
    if root is None:
        return None
    if data.get("sha"):
        result = subprocess.run(
            ["git", "-C", str(root), "show", f"{data['sha']}:{path}"],
            capture_output=True,
            check=False,
        )
        if result.returncode != 0:
            return None
        return result.stdout.decode("utf-8", errors="replace").splitlines()
    file = (root / path).resolve()
    if not file.is_relative_to(root.resolve()) or not file.is_file():
        return None
    return file.read_bytes().decode("utf-8", errors="replace").splitlines()


def guard(mutation: dict | None) -> tuple[str, str]:
    status = (mutation or {}).get("status")
    if status == "killed":
        return "guarded", "守られている"
    if status == "survived":
        return "unguarded", "守られていない"
    return "unverified", "未検証"


def comment_mark(path: str) -> str:
    suffix = Path(path).suffix.lower()
    if suffix in HASH_COMMENT:
        return "#"
    if suffix in DASH_COMMENT:
        return "--"
    return "//"


def source_html(data: dict, source: dict) -> str:
    label = esc(source.get("ref") or source.get("path") or source["kind"])
    url = safe_url(source.get("url"))
    if not url and data.get("repo") and source["kind"] == "commit" and source.get("ref"):
        url = f"https://github.com/{data['repo']}/commit/{quote(source['ref'], safe='')}"
    if not url and data.get("repo") and data.get("sha") and source.get("path"):
        anchor = ""
        if source.get("lines"):
            first, last = source["lines"][0], source["lines"][-1]
            anchor = f"#L{first}" + (f"-L{last}" if last != first else "")
        url = f"https://github.com/{data['repo']}/blob/{data['sha']}/{quote(source['path'], safe='/')}{anchor}"
    body = f'<a href="{esc(url)}">{label}</a>' if url else f"<code>{label}</code>"
    return f'<span class="csr-source">{esc(source["kind"])}: {body}</span>'


def code_block(code: list[str] | None, path: str, section: dict, spans: list, cid: str) -> str:
    owner: dict[int, str] = {}
    for reason in section.get("reasons") or []:
        for number in range(reason["lines"][0], reason["lines"][-1] + 1):
            owner.setdefault(number, reason["id"])
    notes = {note["line"]: note["text"] for note in section.get("notes") or []}
    mark = comment_mark(path)
    rows = []
    if code is None:
        rows.append('<div class="csr-line"><span></span><code>（コードを読めない）</code></div>')
    else:
        for index, (first, last) in enumerate(spans):
            if index:
                rows.append('<div class="csr-line csr-gap"><span></span><code>…</code></div>')
            for number in range(first, min(last, len(code)) + 1):
                rid = owner.get(number)
                attr = f' data-reason="{cid}-{esc(rid)}"' if rid else ""
                css = " csr-has-reason" if rid else ""
                note = (
                    f'<span class="csr-note">  {mark} {inline(notes[number])}</span>'
                    if number in notes
                    else ""
                )
                rows.append(
                    f'<div class="csr-line{css}"><button type="button" class="csr-ln"{attr}>{number}</button>'
                    f"<code>{esc(code[number - 1])}{note}</code></div>"
                )
    return f'<div class="csr-code">{"".join(rows)}</div>'


def paragraphs(items: list[str] | None) -> str:
    out, bullets = [], []
    for item in [*(items or []), None]:
        if item is not None and item.startswith("- "):
            bullets.append(f"<li>{inline(item[2:])}</li>")
            continue
        if bullets:
            out.append(f"<ul>{''.join(bullets)}</ul>")
            bullets = []
        if item is not None:
            out.append(f"<p>{inline(item)}</p>")
    return "".join(out)


def timeline_block(timeline: dict | None) -> str:
    if not timeline:
        return ""
    lead = f"<p>{inline(timeline['lead'])}</p>" if timeline.get("lead") else ""
    steps = "".join(
        f'<li><span class="csr-step">{chr(0x2460 + i) if i < 20 else f"({i + 1})"}</span>'
        f"{inline(step)}</li>"
        for i, step in enumerate(timeline["steps"])
    )
    return f'{lead}<ol class="csr-timeline">{steps}</ol>'


def reasons_table(section: dict, cid: str) -> str:
    reasons = section.get("reasons")
    if not reasons:
        return ""
    rows = []
    for reason in reasons:
        css, label = guard(reason.get("mutation"))
        survivor = reason.get("survivor")
        extra = (
            f'<p class="csr-survivor"><strong>{esc(SURVIVORS[survivor["verdict"]])}</strong>: '
            f"{inline(survivor['why'])}</p>"
            if survivor
            else ""
        )
        rows.append(
            f'<tr id="{cid}-{esc(reason["id"])}"><td><code>{esc(reason.get("code", ""))}</code>'
            f'<span class="csr-lines-label">{esc(lines_label(reason["lines"]))}</span></td>'
            f"<td>{inline(reason['why'])}{extra}</td>"
            f'<td><span class="csr-guard csr-{css}">{label}</span></td></tr>'
        )
    return (
        "<div class='table-wrap'><table class='csr-table csr-reasons'><thead><tr>"
        "<th>書き方</th><th>なぜ必要か</th><th>テスト</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def section_html(
    data: dict, card: dict, section: dict, repo: Path | None, cid: str, default_code: bool
) -> tuple[str, str]:
    path = card["location"]["path"]
    spans = section.get("code") or ([card["location"]["lines"]] if default_code else [])
    out = []
    if section.get("lead"):
        out.append(f'<p class="csr-lead">{inline(section["lead"])}</p>')
    if spans:
        out.append(code_block(read_code(data, path, repo), path, section, spans, cid))
    body = (
        paragraphs(section.get("explain"))
        + timeline_block(section.get("timeline"))
        + reasons_table(section, cid)
        + paragraphs(section.get("after"))
    )
    return "".join(out), body


def explain_details(body: str, label: str = "解説") -> str:
    if not body:
        return ""
    return (
        f'<details class="csr-explain"><summary>{label}</summary>'
        f'<div class="csr-explain-body">{body}</div></details>'
    )


def mutation_details(card: dict) -> str:
    run = card.get("mutation_run")
    if not run:
        if card.get("verify_note"):
            return (
                f'<p class="csr-meta">テストでの確認: 未検証（{inline(card["verify_note"])}）</p>'
            )
        return ""
    baseline = (run.get("baseline") or {}).get("status", "?")
    items = []
    for reason in all_reasons(card):
        for mutant in reason.get("mutations") or []:
            failed = mutant.get("failed")
            count = f"失敗 {failed} 件" if failed is not None else mutant.get("status", "")
            why = f"（{esc(mutant['why'])}）" if mutant.get("why") else ""
            items.append(
                f"<li><code>{esc(reason.get('code', ''))}</code>: "
                f"{inline(mutant.get('description') or '')} → {esc(count)}{why}</li>"
            )
    note = f"<p>{inline(card['verify_note'])}</p>" if card.get("verify_note") else ""
    return (
        '<details class="csr-mutation"><summary>変異テストの結果</summary>'
        f'<p class="csr-meta">テスト: <code>{esc(" ".join(run.get("command") or []))}</code>'
        f"（変異なしで {esc(baseline)}）。各行を壊した写しでテストを走らせ、落ちれば「守られている」。</p>"
        f"{note}<ul>{''.join(items)}</ul></details>"
    )


def verdict_html(data: dict, card: dict) -> str:
    out = []
    alternatives = card.get("alternatives")
    if alternatives:
        rows = "".join(
            f"<tr><td>{inline(a['approach'])}</td><td>{inline(a['why_not'])}</td></tr>"
            for a in alternatives
        )
        out.append(
            "<h5>ほかの書き方</h5><div class='table-wrap'><table class='csr-table'><thead><tr>"
            f"<th>別の書き方</th><th>選ばない理由</th></tr></thead><tbody>{rows}</tbody></table></div>"
        )
    history = card.get("history")
    if history:
        items = "".join(
            f"<li>{inline(h['what'])} {source_html(data, h['source'])}</li>" for h in history
        )
        out.append(f"<h5>経緯</h5><ol class='csr-history'>{items}</ol>")
    cause = card.get("cause")
    if cause:
        out.append(
            f"<h5>こうなった原因</h5><p><span class='csr-cause'>{esc(CAUSES[cause['category']])}</span> "
            f"{inline(cause.get('detail', ''))}</p><p>{inline(cause.get('followup', ''))}</p>"
        )
    out.append(f"<h5>判定: {VERDICTS[card['verdict']]}</h5><p>{inline(card['verdict_reason'])}</p>")
    rewrite = card.get("rewrite")
    if rewrite and rewrite.get("diff"):
        mutation = rewrite.get("mutation")
        if mutation:
            failed = mutation.get("failed")
            state = {"survived": "テストは通る", "killed": f"テストが {failed} 件落ちる"}.get(
                mutation.get("status"), f"確認できない（{mutation.get('status')}）"
            )
        else:
            state = "テストは走らせていない"
        note = f"<p>{inline(rewrite['note'])}</p>" if rewrite.get("note") else ""
        out.append(
            f"<h5>書き換えの下書き</h5>{diff_block(rewrite['diff'])}"
            f"<p class='csr-meta'>この書き換えで: {esc(state)}</p>{note}"
        )
    spec = card.get("spec_change")
    if spec:
        out.append(
            "<dl class='csr-dl'>"
            f"<dt>要件</dt><dd>{inline(spec['requirement'])}</dd>"
            f"<dt>簡単にするなら</dt><dd>{inline(spec['simpler'])}</dd>"
            f"<dt>影響</dt><dd>{inline(spec['impact'])}</dd></dl>"
            "<p class='csr-meta'>仕様を変えるかは人が決める。</p>"
        )
    evidence = card.get("evidence")
    if evidence:
        out.append(
            "<h5>根拠の補足</h5><ul class='csr-evidence'>"
            + "".join(f"<li>{inline(e)}</li>" for e in evidence)
            + "</ul>"
        )
    out.append(mutation_details(card))
    return "".join(out)


def diff_block(diff: str) -> str:
    rows = []
    for line in diff.splitlines():
        css = {"+": "add", "-": "del", "@": "meta"}.get(line[:1], "")
        if line.startswith(("+++", "---")):
            css = "meta"
        rows.append(f'<span class="csr-d {css}">{esc(line)}</span>')
    return f'<pre class="csr-diff">{"".join(rows)}</pre>'


def card_html(data: dict, card: dict, number: int, repo: Path | None, prefix: str) -> str:
    cid = f"{prefix}{card['id']}"
    location = card["location"]
    verdict = card["verdict"]
    head = []
    if card.get("question"):
        head.append(
            f'<p class="csr-question"><strong>聞かれたこと</strong>: {inline(card["question"])}</p>'
        )
    doc = card.get("doc")
    doc_body = ""
    if doc:
        head.append(
            f"<blockquote>{inline(doc.get('text', ''))}"
            f"<footer>{esc(doc.get('path', ''))} {esc(lines_label(doc.get('lines')))}</footer></blockquote>"
        )
        mismatch = (
            f'<p class="csr-mismatch"><strong>食い違い</strong>: {inline(doc["mismatch"])}</p>'
            if doc.get("mismatch")
            else ""
        )
        doc_body = f"<h5>文書との対応</h5><p>{inline(doc.get('match', ''))}</p>{mismatch}"
    parts = card.get("parts") or []
    visible, body = section_html(data, card, card, repo, cid, default_code=not parts)
    out = [*head, visible, explain_details(doc_body + body)]
    for index, part in enumerate(parts):
        part_visible, part_body = section_html(data, card, part, repo, cid, default_code=False)
        out.append(
            f'<section class="csr-part"><h4>{number}-{chr(ord("a") + index)}. {inline(part["title"])}</h4>'
            f"{part_visible}{explain_details(part_body)}</section>"
        )
    out.append(explain_details(verdict_html(data, card), "判定と経緯"))
    where = f"{location['path']}:{lines_label(location['lines'])}"
    return (
        f'<section class="csr-card csr-verdict-{verdict}" id="{cid}">'
        f'<h3><span class="csr-num">{number}.</span> {inline(card["title"])}'
        f'<span class="csr-badge">{VERDICTS[verdict]}</span></h3>'
        f'<p class="csr-where"><code>{esc(where)}</code></p>{"".join(out)}</section>'
    )


def render_cards(data: dict, repo: Path | None = None, prefix: str = "csr-") -> str:
    out = [f'<p class="csr-overview">{inline(data["overview"])}</p>']
    if data.get("verify") == "skipped":
        out.append('<p class="csr-meta">--no-verify のため、変異でのテストは走らせていない。</p>')
    out.append(
        '<p class="csr-tools"><button type="button" class="csr-open-all">すべての解説を開く</button></p>'
    )
    premise = data.get("premise")
    if premise:
        points = "".join(f"<li>{inline(p)}</li>" for p in premise.get("points") or [])
        out.append(
            f'<section class="csr-premise" id="{prefix}premise">'
            f"<h3>前提: {inline(premise['title'])}</h3><ul>{points}</ul></section>"
        )
    out.extend(
        card_html(data, card, number, repo, prefix)
        for number, card in enumerate(data["cards"], start=1)
    )
    flow = data.get("flow")
    if flow:
        out.append(
            f'<section class="csr-flow" id="{prefix}flow"><h3>{inline(flow.get("title") or "全体の流れ")}</h3>'
            f'<pre class="csr-tree">{esc(flow.get("tree", ""))}</pre>'
            f"{explain_details(paragraphs(flow.get('notes')))}</section>"
        )
    return f'<div class="csr-cards">{"".join(out)}</div>'


def rest_html(data: dict) -> str:
    out = []
    if data.get("skipped"):
        items = "".join(
            f"<li><code>{esc(s['path'])}:{esc(lines_label(s.get('lines')))}</code> {inline(s.get('why', ''))}</li>"
            for s in data["skipped"]
        )
        out.append(f"<h3>解説しなかった候補</h3><ul>{items}</ul>")
    if data.get("unknowns"):
        items = "".join(f"<li>{inline(u)}</li>" for u in data["unknowns"])
        out.append(f"<h3>確かめられなかったこと</h3><ul>{items}</ul>")
    return "".join(out)


def nav_links(data: dict, prefix: str = "csr-") -> list[tuple[str, str]]:
    links = []
    if data.get("premise"):
        links.append((f"{prefix}premise", f"前提: {data['premise']['title'].replace('`', '')}"))
    links.extend(
        (
            f"{prefix}{card['id']}",
            f"{number}. {card['title'].replace('`', '')}（{VERDICTS[card['verdict']]}）",
        )
        for number, card in enumerate(data["cards"], start=1)
    )
    if data.get("flow"):
        links.append(
            (f"{prefix}flow", (data["flow"].get("title") or "全体の流れ").replace("`", ""))
        )
    return links


def assets() -> str:
    css = (ROOT / "assets" / "cards.css").read_text(encoding="utf-8")
    js = (ROOT / "assets" / "cards.js").read_text(encoding="utf-8")
    return f"<style>{css}</style><script>{js}</script>"


def build_page(data: dict, repo: Path | None, generated: str) -> str:
    target = data["target"]
    url = safe_url(target.get("url"))
    label = esc(target.get("label", ""))
    label = f'<a href="{esc(url)}">{label}</a>' if url else label
    comment = (
        f"<p class='csr-question'><strong>コメント</strong>: {inline(target['comment'])}</p>"
        if target.get("comment")
        else ""
    )
    links = nav_links(data)
    nav = (
        '<nav><a href="#cards">コード解説</a><ul class="nav-sub">'
        + "".join(f'<li><a href="#{esc(i)}">{esc(t)}</a></li>' for i, t in links)
        + '</ul><a href="#rest">未確認事項</a></nav>'
    )
    content = (
        f"<header><h1>{esc(data['title'])}</h1><div class='meta'><span>{label}</span>"
        f"<span>{esc((data.get('sha') or '')[:10])}</span><span>{esc(generated)}</span>"
        f"<span>skills schema version {SCHEMA_VERSION}</span></div>"
        f"{comment}</header>"
        f'<section id="cards"><h2>コード解説</h2>{render_cards(data, repo)}</section>'
        f'<section id="rest"><h2>未確認事項</h2>{rest_html(data) or "<p>なし</p>"}</section>'
    )
    page = (ROOT / "assets" / "page.html").read_text(encoding="utf-8")
    values = {
        "title": esc(data["title"]),
        "generated": esc(generated),
        "nav": nav,
        "content": content,
        "extras": assets(),
    }
    return re.sub(r"\{\{(title|generated|nav|content|extras)\}\}", lambda m: values[m[1]], page)


def check_out(out: Path) -> str | None:
    if out.is_symlink():
        return f"{out} は symlink なので書かない"
    # 作業ディレクトリより上（macOS の /tmp など）は環境の symlink がありうるので、下の階層だけを見る
    base = Path.cwd()
    for parent in out.absolute().parents:
        if parent == base or not parent.is_relative_to(base):
            break
        if parent.is_symlink():
            return f"{parent} が symlink なので {out} に書かない"
    tracked = subprocess.run(
        ["git", "-C", str(out.parent), "ls-files", "--error-unmatch", out.name],
        capture_output=True,
        check=False,
    )
    if tracked.returncode == 0:
        return f"{out} は git で管理されているので書かない"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--repo", type=Path, help="コードを読むリポジトリ（省略時は repo_root）")
    parser.add_argument("--check", action="store_true", help="検証だけして HTML は書かない")
    args = parser.parse_args()
    try:
        data = load(args.workdir)
    except (CodeStructureReviewError, OSError, json.JSONDecodeError) as error:
        print(error, file=sys.stderr)
        return 1
    if args.check:
        print(f"ok: {len(data['cards'])} cards")
        return 0
    if not args.out:
        parser.error("--out か --check を指定する")
    problem = check_out(args.out)
    if problem:
        print(problem, file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    generated = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    args.out.write_text(build_page(data, args.repo, generated), encoding="utf-8")
    print(args.out)
    for number, card in enumerate(data["cards"], start=1):
        print(f"{number}. {card['title']} [{VERDICTS[card['verdict']]}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
