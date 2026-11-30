"""code-why.json と変異の結果から、コード解説の HTML を作る。

    python3 render_code_why.py --workdir WORK --out plan/code-why-<対象名>_<タイトル>.html [--repo REPO]
    python3 render_code_why.py --workdir WORK --check   # 検証だけ

WORK/mutations/<カードの id>.result.json（mutate.py の出力）があれば、各行の変異の結果をそこから読む。
結果を code-why.json に書き写さない。コードの行は repo_root（--repo で上書き）の sha から読み、
sha が無ければ作業ツリーから読む。pr-brief は load・render_cards・nav_links・assets を import して
自分のページに埋め込む。

code-why.json の書式（? は省略可）:

    {"title": "retryAfterReissueAuth.ts", "repo": "owner/name", "sha": "fa02ea86...", "repo_root": "/abs",
     "target": {"kind": "pr|path|review-comment", "label": "#3667", "url"?: "...", "comment"?: "..."},
     "verify": "run|skipped",
     "cards": [{
       "id": "c1", "title": "同時の再発行を 1 本にまとめる inFlight", "summary": "1 行の要約",
       "kinds": ["A", "B"], "location": {"path": "src/a.ts", "lines": [13, 38]},
       "question"?: "レビューコメントで聞かれたこと（意味のあるものだけ）",
       "doc"?: {"path": "design.md", "lines": [200, 200], "text": "文書の文", "match": "コードとの対応",
                "mismatch"?: "食い違い（事実だけ）"},
       # A（解説が要る箇所）
       "problem"?: {"premise": "前提", "if_absent": "放っておくと何が起きるか"},
       "timeline"?: {"mermaid": "sequenceDiagram ...", "note"?: "..."},   # 順序の問題が無ければ省く
       "reasons"?: [{"id": "r1", "lines": [21, 23], "code": "inFlight ??= ...", "breaks": "無いと何が壊れるか",
                     "survivor"?: {"verdict": "missing-test|unnecessary", "why": "根拠"}}],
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
     "skipped": [{"path": "...", "lines": [1, 2], "why": "選ばれなかった候補（score・目印）"}],
     "unknowns": ["確かめられなかったこと"]}

A のカードは problem と reasons、B のカードは history と cause を必須にする。根拠の無い記述は本文に「推測」と書く。
変異が生き残った行（survived）には survivor を必須にする。
"""

import argparse
import html
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_VERSION = "1.0"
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


class CodeWhyError(Exception):
    pass


def inline(text: str) -> str:
    """`code` と [文字](URL) だけを HTML にする。"""
    parts = re.split(r"(`[^`]+`)", text or "")
    out = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            out.append(f"<code>{esc(part[1:-1])}</code>")
        else:
            out.append(
                re.sub(
                    r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
                    r'<a href="\2">\1</a>',
                    esc(part),
                )
            )
    return "".join(out)


def safe_url(url: str | None) -> str | None:
    return url if url and re.match(r"^https?://", url) else None


def lines_label(lines: list[int] | None) -> str:
    if not lines:
        return ""
    return f"L{lines[0]}" if lines[0] == lines[-1] else f"L{lines[0]}-{lines[-1]}"


def validate(data: dict) -> list[str]:
    errors = []
    for key in ("title", "target", "cards"):
        if key not in data:
            errors.append(f"{key} が無い")
    ids = set()
    for index, card in enumerate(data.get("cards", [])):
        where = f"cards[{index}]（{card.get('id', '?')}）"
        for key in ("id", "title", "summary", "kinds", "location", "verdict", "verdict_reason"):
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
        if "A" in kinds:
            if not (card.get("problem") or {}).get("premise"):
                errors.append(f"{where}: A のカードには problem.premise が要る")
            if not card.get("reasons"):
                errors.append(f"{where}: A のカードには reasons が要る")
        if "B" in kinds:
            if not card.get("history"):
                errors.append(f"{where}: B のカードには history が要る")
            if (card.get("cause") or {}).get("category") not in CAUSES:
                errors.append(f"{where}: cause.category は {'・'.join(CAUSES)} のどれか")
        for item in card.get("history") or []:
            if (item.get("source") or {}).get("kind") not in SOURCES:
                errors.append(f"{where}: history の source.kind は {'・'.join(sorted(SOURCES))}")
        for reason in card.get("reasons") or []:
            for key in ("id", "lines", "breaks"):
                if not reason.get(key):
                    errors.append(f"{where}: reasons の {key} が無い")
            mutation = reason.get("mutation") or {}
            if mutation.get("status") == "survived":
                survivor = reason.get("survivor") or {}
                if survivor.get("verdict") not in SURVIVORS or not survivor.get("why"):
                    errors.append(
                        f"{where}: {reason.get('id')} は変異が生き残ったので survivor が要る"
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
        for reason in card.get("reasons") or []:
            mutants = by_reason.get(reason.get("id"))
            if mutants:
                # 1 行に複数の変異を入れたときは、1 つでも生き残れば守られていないとみなす
                survived = [m for m in mutants if m.get("status") == "survived"]
                reason["mutation"] = survived[0] if survived else mutants[0]
                reason["mutations"] = mutants


def load(workdir: Path) -> dict:
    data = json.loads((workdir / "code-why.json").read_text(encoding="utf-8"))
    merge_results(data, workdir)
    errors = validate(data)
    if errors:
        raise CodeWhyError("code-why.json が不正:\n" + "\n".join(f"- {e}" for e in errors))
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
        if result.returncode == 0:
            return result.stdout.decode("utf-8", errors="replace").splitlines()
    file = root / path
    if file.is_file():
        return file.read_bytes().decode("utf-8", errors="replace").splitlines()
    return None


def guard(mutation: dict | None) -> tuple[str, str]:
    status = (mutation or {}).get("status")
    if status in ("killed", "timeout"):
        return "guarded", "守られている"
    if status == "survived":
        return "unguarded", "守られていない"
    return "unverified", "未検証"


def mutation_cell(reason: dict) -> str:
    mutations = reason.get("mutations") or []
    css, label = guard(reason.get("mutation"))
    if not mutations:
        return f'<span class="cw-guard cw-{css}">{label}</span>'
    rows = []
    for mutant in mutations:
        failed = mutant.get("failed")
        count = f"失敗 {failed} 件" if failed is not None else mutant.get("status", "")
        why = f"（{esc(mutant['why'])}）" if mutant.get("why") else ""
        rows.append(f"<li>{inline(mutant.get('description') or '')}: {esc(count)}{why}</li>")
    out = (
        f'<span class="cw-guard cw-{css}">{label}</span><ul class="cw-mutants">{"".join(rows)}</ul>'
    )
    survivor = reason.get("survivor")
    if survivor:
        out += (
            f'<p class="cw-survivor"><strong>{esc(SURVIVORS[survivor["verdict"]])}</strong>: '
            f"{inline(survivor['why'])}</p>"
        )
    return out


def source_html(data: dict, source: dict) -> str:
    label = esc(source.get("ref") or source.get("path") or source["kind"])
    url = safe_url(source.get("url"))
    if not url and data.get("repo") and source["kind"] == "commit" and source.get("ref"):
        url = f"https://github.com/{data['repo']}/commit/{source['ref']}"
    if not url and data.get("repo") and data.get("sha") and source.get("path"):
        anchor = ""
        if source.get("lines"):
            first, last = source["lines"][0], source["lines"][-1]
            anchor = f"#L{first}" + (f"-L{last}" if last != first else "")
        url = f"https://github.com/{data['repo']}/blob/{data['sha']}/{source['path']}{anchor}"
    body = f'<a href="{esc(url)}">{label}</a>' if url else f"<code>{label}</code>"
    return f'<span class="cw-source">{esc(source["kind"])}: {body}</span>'


def code_block(data: dict, card: dict, repo: Path | None, prefix: str) -> str:
    location = card["location"]
    first, last = location["lines"]
    code = read_code(data, location["path"], repo)
    reasons = card.get("reasons") or []
    owner: dict[int, str] = {}
    for reason in reasons:
        start, end = reason["lines"][0], reason["lines"][-1]
        for number in range(start, end + 1):
            owner.setdefault(number, reason["id"])
    rows = []
    if code is None:
        rows.append('<div class="cw-line"><span></span><code>（コードを読めない）</code></div>')
    else:
        for number in range(first, min(last, len(code)) + 1):
            rid = owner.get(number)
            attr = f' data-reason="{prefix}{card["id"]}-{rid}"' if rid else ""
            css = " cw-has-reason" if rid else ""
            rows.append(
                f'<div class="cw-line{css}"><button type="button" class="cw-ln"{attr}>{number}</button>'
                f"<code>{esc(code[number - 1])}</code></div>"
            )
    panels = []
    for reason in reasons:
        css, label = guard(reason.get("mutation"))
        panels.append(
            f'<div class="cw-panel" id="{prefix}{card["id"]}-{reason["id"]}" hidden>'
            f"<strong>{esc(lines_label(reason['lines']))}</strong> "
            f'<span class="cw-guard cw-{css}">{label}</span><p>{inline(reason["breaks"])}</p></div>'
        )
    hint = (
        '<p class="cw-hint">色の付いた行番号を押すと、その行の理由がここに出る。</p>'
        if reasons
        else ""
    )
    return (
        f'<div class="cw-code"><div class="cw-lines">{"".join(rows)}</div>'
        f'<aside class="cw-aside">{hint}{"".join(panels)}</aside></div>'
    )


def diff_block(diff: str) -> str:
    rows = []
    for line in diff.splitlines():
        css = {"+": "add", "-": "del", "@": "meta"}.get(line[:1], "")
        if line.startswith(("+++", "---")):
            css = "meta"
        rows.append(f'<span class="cw-d {css}">{esc(line)}</span>')
    return f'<pre class="cw-diff">{"".join(rows)}</pre>'


def mermaid_block(code: str) -> str:
    # 閉じたカードの中で描くと寸法が 0 になるため、開いたときに cards.js が描く
    return f'<pre class="cw-mermaid">{esc(code)}</pre>'


def card_html(data: dict, card: dict, number: int, repo: Path | None, prefix: str) -> str:
    cid = f"{prefix}{card['id']}"
    location = card["location"]
    kinds = "".join(f'<span class="cw-kind cw-kind-{k}">{k}</span>' for k in card["kinds"])
    verdict = card["verdict"]
    parts = []
    if card.get("question"):
        parts.append(
            f'<p class="cw-question"><strong>聞かれたこと</strong>: {inline(card["question"])}</p>'
        )
    doc = card.get("doc")
    if doc:
        mismatch = (
            f'<p class="cw-mismatch"><strong>食い違い</strong>: {inline(doc["mismatch"])}</p>'
            if doc.get("mismatch")
            else ""
        )
        parts.append(
            f"<h4>文書との対応</h4><blockquote>{inline(doc.get('text', ''))}"
            f"<footer>{esc(doc.get('path', ''))} {esc(lines_label(doc.get('lines')))}</footer></blockquote>"
            f"<p>{inline(doc.get('match', ''))}</p>{mismatch}"
        )
    parts.append(code_block(data, card, repo, prefix))
    problem = card.get("problem")
    if problem:
        parts.append(
            f"<h4>解決している問題</h4><dl class='cw-dl'><dt>前提</dt><dd>{inline(problem['premise'])}</dd>"
            f"<dt>放っておくと</dt><dd>{inline(problem.get('if_absent', ''))}</dd></dl>"
        )
    timeline = card.get("timeline")
    if timeline and timeline.get("mermaid"):
        note = f"<p>{inline(timeline['note'])}</p>" if timeline.get("note") else ""
        parts.append(f"<h4>失敗の時系列</h4>{mermaid_block(timeline['mermaid'])}{note}")
    reasons = card.get("reasons")
    if reasons:
        rows = "".join(
            f'<tr id="{cid}-row-{esc(r["id"])}"><td>{esc(lines_label(r["lines"]))}</td>'
            f"<td><code>{esc(r.get('code', ''))}</code></td><td>{inline(r['breaks'])}</td>"
            f"<td>{mutation_cell(r)}</td></tr>"
            for r in reasons
        )
        run = card.get("mutation_run") or {}
        baseline = run.get("baseline") or {}
        meta = ""
        if run:
            meta = (
                f'<p class="cw-meta">テスト: <code>{esc(" ".join(run.get("command") or []))}</code>'
                f"（変異なしで {esc(baseline.get('status', '?'))}）</p>"
            )
        elif card.get("verify_note"):
            meta = f'<p class="cw-meta">未検証: {inline(card["verify_note"])}</p>'
        parts.append(
            "<h4>行ごとの理由</h4><div class='table-wrap'><table class='cw-table'><thead><tr>"
            "<th>行</th><th>書き方</th><th>無いと何が壊れるか</th><th>変異での確認</th></tr></thead>"
            f"<tbody>{rows}</tbody></table></div>{meta}"
        )
    alternatives = card.get("alternatives")
    if alternatives:
        rows = "".join(
            f"<tr><td>{inline(a['approach'])}</td><td>{inline(a['why_not'])}</td></tr>"
            for a in alternatives
        )
        parts.append(
            "<h4>代替案との比較</h4><div class='table-wrap'><table class='cw-table'><thead><tr>"
            f"<th>別の書き方</th><th>選ばない理由</th></tr></thead><tbody>{rows}</tbody></table></div>"
        )
    history = card.get("history")
    if history:
        items = "".join(
            f"<li>{inline(h['what'])} {source_html(data, h['source'])}</li>" for h in history
        )
        parts.append(f"<h4>経緯</h4><ol class='cw-history'>{items}</ol>")
    cause = card.get("cause")
    if cause:
        parts.append(
            f"<h4>原因の分類</h4><p><span class='cw-cause'>{esc(CAUSES[cause['category']])}</span> "
            f"{inline(cause.get('detail', ''))}</p><p>{inline(cause.get('followup', ''))}</p>"
        )
    verdict_parts = [f"<p>{inline(card['verdict_reason'])}</p>"]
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
        verdict_parts.append(
            f"<h5>書き換えの下書き</h5>{diff_block(rewrite['diff'])}"
            f"<p class='cw-meta'>この書き換えで: {esc(state)}</p>{note}"
        )
    spec = card.get("spec_change")
    if spec:
        verdict_parts.append(
            "<dl class='cw-dl'>"
            f"<dt>要件</dt><dd>{inline(spec['requirement'])}</dd>"
            f"<dt>簡単にするなら</dt><dd>{inline(spec['simpler'])}</dd>"
            f"<dt>影響</dt><dd>{inline(spec['impact'])}</dd></dl>"
            "<p class='cw-meta'>仕様を変えるかは人が決める。</p>"
        )
    parts.append(f"<h4>判定</h4>{''.join(verdict_parts)}")
    evidence = card.get("evidence")
    if evidence:
        parts.append(
            "<h4>根拠の補足</h4><ul class='cw-evidence'>"
            + "".join(f"<li>{inline(e)}</li>" for e in evidence)
            + "</ul>"
        )
    where = f"{location['path']}:{lines_label(location['lines'])}"
    return (
        f'<details class="cw-card cw-verdict-{verdict}" id="{cid}">'
        f'<summary><span class="cw-num">{number}</span>'
        f'<span class="cw-title">{inline(card["title"])}</span>{kinds}'
        f'<span class="cw-badge">{VERDICTS[verdict]}</span>'
        f'<span class="cw-summary">{inline(card["summary"])}</span>'
        f'<code class="cw-where">{esc(where)}</code></summary>'
        f'<div class="cw-body">{"".join(parts)}</div></details>'
    )


def render_cards(data: dict, repo: Path | None = None, prefix: str = "cw-") -> str:
    cards = "".join(
        card_html(data, card, number, repo, prefix)
        for number, card in enumerate(data["cards"], start=1)
    )
    if data.get("verify") == "skipped":
        cards = (
            '<p class="cw-meta">--no-verify のため、変異でのテストは走らせていない。</p>' + cards
        )
    return f'<div class="cw-cards">{cards}</div>'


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


def nav_links(data: dict, prefix: str = "cw-") -> list[tuple[str, str]]:
    return [
        (f"{prefix}{card['id']}", f"{number}. {card['title']}（{VERDICTS[card['verdict']]}）")
        for number, card in enumerate(data["cards"], start=1)
    ]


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
        f"<p class='cw-question'><strong>コメント</strong>: {inline(target['comment'])}</p>"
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
    except (CodeWhyError, OSError, json.JSONDecodeError) as error:
        print(error, file=sys.stderr)
        return 1
    if args.check:
        print(f"ok: {len(data['cards'])} cards")
        return 0
    if not args.out:
        parser.error("--out か --check を指定する")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    problem = check_out(args.out)
    if problem:
        print(problem, file=sys.stderr)
        return 1
    generated = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    args.out.write_text(build_page(data, args.repo, generated), encoding="utf-8")
    print(args.out)
    for number, card in enumerate(data["cards"], start=1):
        print(f"{number}. {card['title']} [{VERDICTS[card['verdict']]}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
