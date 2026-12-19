"""作業ディレクトリの brief.json・hunks.json・code-structure-review/・スクリーンショットから、資料の HTML を 1 ファイルで作る。

    python3 render_brief.py --workdir ./.pr-reviewer-artifacts/pr-123/brief --out './.pr-reviewer-artifacts/pr-123/brief/pr-123_土地一覧の検索条件を追加.html'

モデルは中身（brief.json）だけを書き、HTML・CSS・図の座標・差分の表はすべてここで作る。
文章の中では `コード`・**強調**・[文字](URL) が使える。書くことが無い項目は省くか空にする（その章は出ない）。
スクリーンショットは <workdir>/screenshots/manifest.json があれば、手順の id・画面の shot で対応させて埋め込む。
<workdir>/code-structure-review/code-structure-review.json があれば、pr-code-structure-review の render_code_structure_review.py で「コード解説」の章を作る。

brief.json の書式:

    {
      "title": "資料のタイトル（stack なら stack 全体を表す名前）",
      "repo": "owner/name",
      "base_sha": "変更前の SHA（根拠のリンク用）", "head_sha": "head の SHA（stack なら一番上の PR）",
      "prs": [{"number": 123, "title": "...", "url": "...", "state": "open", "author": "alice",
               "base": "main", "head": "feature", "files": 3,  # files は pr-<N>.json の changedFiles（件数）
               "additions": 10, "deletions": 2,
               "summary": "stack のとき: この PR が受け持つ範囲を 1〜2 行", "current": true}],
      "stack": {"number": 7, "trunk": "main", "url": "https://..."},           # stack でなければ null か省く
      "mode": "pr",                                      # "ticket" なら TL;DR・スタック構成・前提知識・変更内容だけを出す
      "ticket": {...},                                   # 省けば <workdir>/ticket.json を使う（書式は下）
      "related_prs": [{"number": 123, "title": "...", "url": "...", "state": "open", "summary": "..."}],  # チケットモード用
      "tldr": ["1 行目", "2 行目", "3 行目"],
      # 変更の範囲: 画面（fe）・サーバー（be）・データベース（db）・インフラ（infra）のどこが変わるか。
      # 層と部品（parts）の paths のパスで始まるファイルをそこに数える（長く一致するほうを優先。部品に当たらない層の
      # ファイルは層の「その他」、どの層にも当たらないファイルは全体の「その他」）
      "scope": {"fe": {"summary": "層で何が変わるか 1 文", "paths": ["web/src/"],
                       "parts": [{"name": "アプローチ一覧", "detail": "/approaches", "paths": ["web/src/pages/approaches/"],
                                  "summary": "部品で何が変わるか 1 文"}]},
                "be": {"summary": "...", "paths": ["api/"], "parts": [...]},
                "db": {"summary": "migration なし など", "paths": ["api/migrations/"]},
                "infra": {"summary": "...", "paths": ["terraform/", ".github/workflows/"], "parts": [...]}},
      "pictures": [<render_pictures.py の指定>],
      "background": {
        # 関係する画面。ほかの項目の "page" はこの id を指す（どの画面の話かを示すため）
        "pages": [{"id": "list", "name": "アプローチ一覧", "url": "/approaches",
                   "looks": "見た目（レイアウトと主な部品）", "shot": "page-list",  # shot はスクリーンショットの id（任意）
                   # 画像に映る内容が、どのテーブルのどのレコード・カラムか（画像の下に出る。manual_test.steps[] にも書ける）
                   "records": [{"ui": "カードの見出し", "table": "approaches", "record": "id=1（seed の test-land-1）", "column": "name"}],
                   "evidence": [{"path": "app/routes.ts", "lines": "10"}]}],
        "current": [{"text": "今の機能の説明", "page": "list", "where": "画面のどこか（見た目の言葉で）",
                     "evidence": [{"path": "app/x.ts", "lines": "10-20"}]}],
        "glossary": [{"term": "用語", "meaning": "意味", "page": "list", "where": "画面のどこに出るか", "code": "コード上の名前"}],
        "data_model": {"note": "補足",
                       "trace": [{"entry": "画面の呼び出し元 path:line", "steps": ["router.py:10", "model.py:20"], "result": "参照するテーブル"}],
                       "evidence": [{"path": "schema.sql", "lines": "10-20", "side": "base"}],
                       "tables": "erDiagram ...",           # 今回の変更に関わるテーブルの構造（カラム・PK/FK・リレーション）
                       "mapping": [{"page": "list", "ui": "画面の項目", "column": "approaches.status"}],
                       "before": "erDiagram ...", "after": "erDiagram ..."}  # スキーマが変わるときだけ
      },
      "changes": {
        "before_after": [{"aspect": "観点", "page": "list", "where": "画面のどこか", "before": "変更前", "after": "変更後"}],
        "sequences": [{"title": "難しいやりとりの名前", "mermaid": "sequenceDiagram ..."}]
      },
      "interfaces": [{"kind": "DB / API / 設定 / flag", "target": "対象", "change": "変更", "compat": "互換性・移行"}],
      "manual_test": {
        "environment": "ユーザーが用意した起動済みのlocal／preview",
        "execution": {"status": "BLOCKED", "head_sha": "確認したSHA", "url": "http://localhost:3000",
                      "account": "テスト管理者 / admin", "run_at": "実行日時", "note": "全体の状況"},
        "preparation": [{"id": "prep-1", "title": "確認データを作る", "actions": ["データ作成操作"],
                         "head_sha": "操作時点の環境SHA（不明なら不明）", "sha_note": "SHAの確認方法",
                         "expected": ["目的の状態になる"], "status": "PASS", "actual": "実際に確認した結果"}],
        "data": [{"purpose": "表示確認", "record": "id=1 / テスト項目", "state": "下書き",
                  "url": "http://localhost:3000/items/1", "source": "作成"}],
        "cleanup": ["手動確認用にデータを保持。削除方法: ..."],
        "lesson_capture": {"status": "SAVED", "files": ["behavor/owner/repo/preview-login.md"], "note": "保存後に内容を確認"},
        "preconditions": ["feature flag・権限・アカウントなど"],
        "seed": {"note": "何のデータを入れるか", "run": "SQL クライアントで対象 DB に接続し、下の SQL を貼り付けて直接実行する手順", "language": "sql",
                 "script": "INSERT INTO ...（標準 SQL）", "cleanup": "入れたデータだけを削除する標準 SQL"},
        "steps": [{"id": "step-1", "title": "何を確かめるか", "url": "http://localhost:3000/x",
                   "actions": ["「新規作成」ボタンを押す", "「名前」に test と入力して「保存」を押す"],
                   "expected": ["一覧の先頭に test が出る"], "status": "NOT RUN", "actual": "",
                   "pending": ["未確認の条件と、確認に必要な次の操作"],
                   "image_note": "未実行のため未撮影", "caution": "破壊的な操作の注意（任意）"}]
      },
      "focus": [{"path": "app/x.ts", "lines": "10", "why": "なぜ見るべきか"}],
      "unknowns": ["調べきれなかったこと・置いた仮定"]
    }

evidence と focus の path は、base_sha（evidence）・head_sha（focus）の GitHub のリンクになる。evidence に
"side": "head" を付けると head 側にする。

ticket（ticket.json）の書式。前提知識の先頭に「チケットの内容」として出る:

    {"id": "ABC-123", "source": "Linear", "url": "https://...", "title": "...", "status": "In Progress",
     "fetched": true,                       # 取得できなかったら false（id と url だけ出す）
     "summary": "チケットの要約", "requirements": ["やること"], "acceptance": ["受け入れ条件"],
     "links": [{"title": "仕様書", "url": "https://..."}],
     # チケットの本文。要約せずに転記する。各セクションは「チケットの本文」に開閉できる形で出る（最初は閉じている）
     "sections": [{"title": "背景", "body": "本文", "images": [{"path": "ticket-images/1.png", "alt": "...", "caption": "..."}]}],
     "comments": [{"author": "alice", "date": "2026-10-01", "body": "本文"}]}

sections・comments の body では、空行で段落、`- ` で箇条書き、`1. ` で番号付き、`#` で始まる行で小見出し、
``` で囲んだ部分でコードになる。1 行に `![説明](ticket-images/1.png)` だけを書くと、その位置に画像を埋め込む。
画像は <workdir>/ticket-images/ の下のファイルだけを埋め込む（http(s) の URL ならリンクにする）。
"""

import argparse
import base64
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / "pr-code-structure-review" / "scripts")
)

import render_code_structure_review
from render_code_structure_review import url_spans
from render_pictures import render_picture

SCHEMA_VERSION = "1.4"
LARGE_HUNK_LINES = 300

PAGE = Path(__file__).resolve().parent.parent / "assets" / "page.html"
esc = html.escape


def inline(text: str) -> str:
    """`code`・**強調**・[文字](URL)・裸の URL だけを HTML にする。"""
    kept: list[str] = []

    def keep(html_text: str) -> str:  # コードとリンクの中は強調にしないよう、目印に置き換えておく
        kept.append(html_text)
        return f"\0{len(kept) - 1}\0"

    source = text.replace("\0", "")  # 目印に使う NUL は入力から除く
    source = re.sub(r"`([^`]+)`", lambda m: keep(f"<code>{esc(m.group(1))}</code>"), source)
    pieces, pos = [], 0
    for start, end, anchor in url_spans(source):
        pieces += [source[pos:start], keep(anchor)]
        pos = end
    # 強調は全体にまとめて掛ける。断片ごとだと URL をまたぐ **…** が閉じない
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc("".join(pieces) + source[pos:]))
    return re.sub(r"\0(\d+)\0", lambda m: kept[int(m.group(1))], out)


def blob_link(brief: dict, path: str, lines: str | None, side: str) -> str:
    sha = brief.get("head_sha" if side == "head" else "base_sha")
    label = f"{path}:{lines}" if lines else path
    if not (brief.get("repo") and sha):
        return f"<code>{esc(label)}</code>"
    anchor = ""
    if lines:
        start, _, end = str(lines).partition("-")
        anchor = f"#L{start}" + (f"-L{end}" if end else "")
    url = f"https://github.com/{brief['repo']}/blob/{sha}/{quote(path, safe='/')}{anchor}"
    return f'<a href="{esc(url)}"><code>{esc(label)}</code></a>'


def safe_url(url: str | None) -> str | None:
    """Href に入れてよい URL（http / https）だけを返す。それ以外（javascript: など）は None。"""
    return url if url and re.match(r"^https?://", url) else None


def link(url: str | None, label: str) -> str:
    """http(s) の URL ならリンクに、それ以外ならリンクにせず文字だけを出す。"""
    safe = safe_url(url)
    return f'<a href="{esc(safe)}">{label}</a>' if safe else label


def pr_url(brief: dict, pr: dict) -> str | None:
    """取得した URL を優先し、省略時はリポジトリと PR 番号から補う。"""
    if pr.get("url"):
        return safe_url(pr["url"])
    if brief.get("repo") and pr.get("number"):
        return f"https://github.com/{brief['repo']}/pull/{pr['number']}"
    return None


def table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def section(sid: str, title: str, body: str) -> tuple[str, str, str]:
    return sid, title, f'<section id="{sid}"><h2>{esc(title)}</h2>{body}</section>'


def mermaid(code: str) -> str:
    return f'<pre class="mermaid">{esc(code)}</pre>'


def render_hunk(hunk: dict, blob_url: str | None) -> str:
    path = esc(hunk["path"])
    if hunk["old_path"] != hunk["path"]:
        path = f"{esc(hunk['old_path'])} → {path}"
    if blob_url and hunk["status"] != "deleted":
        href = f"{blob_url}/{quote(hunk['path'], safe='/')}#L{hunk['new_start']}"
        path = f'<a href="{esc(href)}">{path}</a>'
    rows = []
    for sign, old_no, new_no, text in hunk["lines"]:
        kind = {"+": "add", "-": "del", "\\": "meta"}.get(sign, "ctx")
        rows.append(
            f'<tr class="{kind}"><td class="ln">{old_no or ""}</td><td class="ln">{new_no or ""}</td>'
            f'<td class="sign">{esc(sign) if sign in "+-" else ""}</td><td class="code">{esc(text)}</td></tr>'
        )
    body = (
        f'<table class="diff"><tbody>{"".join(rows)}</tbody></table>'
        if rows
        else f'<p class="evidence">差分の行なし（{esc(hunk["status"])}）</p>'
    )
    open_attr = "" if len(hunk["lines"]) > LARGE_HUNK_LINES else " open"
    return (
        f'<details class="hunk" id="{hunk["id"]}"{open_attr}><summary><span class="hunk-id">{hunk["id"]}</span>'
        f'<code class="hunk-path">{path}</code><span class="hunk-range">{esc(hunk["header"].split(" @@")[0] + " @@" if hunk["lines"] else "")}</span>'
        f'<span class="added">+{hunk["added"]}</span> <span class="removed">−{hunk["removed"]}</span></summary>'
        f'<div class="diff-wrap">{body}</div></details>'
    )


def header(brief: dict) -> str:
    prs = brief.get("prs", [])
    meta = []
    ticket = brief.get("ticket")
    if ticket:
        meta.append(
            f'<span class="badge">{link(ticket.get("url"), esc(ticket.get("id", "チケット")))}</span>'
        )
    if brief.get("stack"):
        meta.append(
            f'<span class="badge"><a href="#stack">stack #{esc(str(brief["stack"]["number"]))} · {len(prs)} PR</a></span>'
        )
        meta.append(f"<span>{link(brief['stack'].get('url'), 'stack を GitHub で開く')}</span>")
    for pr in prs[:1] if not brief.get("stack") else []:
        meta.append(
            f"<span>{link(pr_url(brief, pr), esc(brief.get('repo', '')) + '#' + str(pr['number']))}</span>"
        )
        meta.append(f"<span>作成者 {esc(pr.get('author', ''))}</span>")
        meta.append(
            f"<span><code>{esc(pr.get('base', ''))}</code> ← <code>{esc(pr.get('head', ''))}</code></span>"
        )
    if brief.get("head_sha"):
        commit_url = (
            f"https://github.com/{brief['repo']}/commit/{brief['head_sha']}"
            if brief.get("repo")
            else None
        )
        sha_label = "<code>" + esc(brief["head_sha"][:7]) + "</code>"
        meta.append(f"<span>head {link(commit_url, sha_label)}</span>")
    meta.append(f"<span>生成 {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}</span>")
    meta.append(f"<span>skills schema v{SCHEMA_VERSION}</span>")
    return f'<header><h1>{esc(brief["title"])}</h1><div class="meta">{"".join(meta)}</div></header>'


def stack_section(brief: dict) -> str:
    blocks = []
    for pr in brief.get("prs", []):
        state = pr.get("state", "open").lower()
        cls = " ".join(
            c
            for c in ("current" if pr.get("current") else "", "merged" if state == "merged" else "")
            if c
        )
        size = (
            f'<span class="tag">{pr.get("files", 0)} files</span><span class="added">+{pr.get("additions", 0)}</span>'
            f'<span class="removed">−{pr.get("deletions", 0)}</span>'
        )
        blocks.append(
            f'<li class="{cls}"><div class="stack-head">{link(pr_url(brief, pr), "#" + str(pr["number"]))}'
            f'<strong>{link(pr_url(brief, pr), esc(pr["title"]))}</strong><span class="tag">{esc(state)}</span>{size}</div>'
            f'<p class="stack-sum">{inline(pr.get("summary", ""))}</p></li>'
        )
    trunk = esc(brief["stack"].get("trunk", ""))
    return f'<ol class="stack-blocks">{"".join(blocks)}</ol><div class="stack-trunk">{trunk}</div>'


def ticket_block(ticket: dict, workdir: Path) -> str:
    title = esc(ticket.get("title") or "")
    label = f"{esc(ticket.get('id', ''))} {title}".strip()
    meta = " · ".join(esc(v) for v in (ticket.get("source"), ticket.get("status")) if v)
    parts = [
        f'<h3 id="background-ticket">チケットの内容</h3><p><strong>{link(ticket.get("url"), label)}</strong>'
        + (f' <span class="tag">{meta}</span>' if meta else "")
        + "</p>"
    ]
    if not ticket.get("fetched", True):
        parts.append(
            '<p class="evidence">チケットの内容は取得できなかった（ID と URL だけを載せている）</p>'
        )
    if ticket.get("summary"):
        parts.append(f"<p>{inline(ticket['summary'])}</p>")
    for key, heading in (("requirements", "やること"), ("acceptance", "受け入れ条件")):
        if ticket.get(key):
            parts.append(
                f"<h4>{heading}</h4><ul>"
                + "".join(f"<li>{inline(i)}</li>" for i in ticket[key])
                + "</ul>"
            )
    if ticket.get("links"):
        items = "".join(
            f"<li>{link(l.get('url'), esc(l.get('title') or l.get('url', '')))}</li>"
            for l in ticket["links"]
        )
        parts.append(f"<h4>関連リンク</h4><ul>{items}</ul>")
    parts.append(ticket_body(ticket, workdir))
    return "".join(parts)


def page_ref(brief: dict, page_id: str | None, where: str | None = None) -> str:
    """「どの画面の・どこか」を、画面の一覧へのリンクと URL つきで出す。"""
    pages = {p["id"]: p for p in (brief.get("background") or {}).get("pages", [])}
    parts = []
    if page_id:
        page = pages[page_id]
        url = (
            f" {link(page['url'], '<code>' + esc(page['url']) + '</code>')}"
            if page.get("url")
            else ""
        )
        parts.append(f'<a href="#page-{esc(page_id)}">{esc(page.get("name") or page_id)}</a>{url}')
    if where:
        parts.append(inline(where))
    return " · ".join(parts)


def evidence_links(brief: dict, evidence: list[dict]) -> str:
    links = [blob_link(brief, e["path"], e.get("lines"), e.get("side", "base")) for e in evidence]
    return f'<p class="evidence">根拠: {" / ".join(links)}</p>' if links else ""


def load_shots(workdir: Path) -> dict:
    manifest_path = workdir / "screenshots" / "manifest.json"
    return (
        {s["id"]: s for s in json.loads(manifest_path.read_text())}
        if manifest_path.exists()
        else {}
    )


def records_html(records: list | None) -> str:
    """画面に映る内容が、どのテーブルのどのレコード（カラム）かの一覧。"""
    if not records:
        return ""
    items = "".join(
        f"<li>{inline(r['ui'])} ← <code>{esc(r['table'])}</code>"
        + (f" {inline(r['record'])}" if r.get("record") else "")
        + (f" の <code>{esc(r['column'])}</code>" if r.get("column") else "")
        + "</li>"
        for r in records
    )
    return f'<ul class="records">{items}</ul>'


def shot_figure(workdir: Path, shot: dict | None, title: str, records: list | None = None) -> str:
    base = (workdir / "screenshots").resolve()
    path = (base / shot.get("path", "")).resolve() if shot else base
    if (
        shot
        and shot.get("ok")
        and path.is_relative_to(base)
        and path.is_file()
        and path.suffix.lower() in IMAGE_TYPES
    ):
        uri = image_data_uri(path)
        return (
            f'<figure><img src="{uri}" alt="{esc(title)}" loading="lazy" />'
            f"<figcaption>{esc(title)}{records_html(records)}</figcaption></figure>"
        )
    if shot:
        return f'<p class="evidence">スクリーンショットを撮れなかった: {esc(shot.get("error") or "画像ファイルが無い、または保存先・形式が不正")}</p>'
    return ""


def pages_block(brief: dict, workdir: Path) -> str:
    """関係する画面の一覧（名前・URL・見た目・スクリーンショット）。"""
    shots = load_shots(workdir)
    cards = []
    for page in (brief.get("background") or {}).get("pages", []):
        name = page.get("name") or page["id"]
        url = page.get("url", "")
        url_html = (
            link(url, f"<code>{esc(url)}</code>")
            if safe_url(url)
            else (f"<code>{esc(url)}</code>" if url else "")
        )
        figure = (
            shot_figure(workdir, shots.get(page.get("shot")), name, page.get("records"))
            if page.get("shot")
            else ""
        )
        if figure:
            figure = f'<details class="page-shot"><summary>画面を見る</summary>{figure}</details>'
        looks = f"<p>{inline(page['looks'])}</p>" if page.get("looks") else ""
        cards.append(
            f'<div class="page-card" id="page-{esc(page["id"])}"><div class="page-head"><strong>{esc(name)}</strong>{url_html}</div>'
            f"{looks}{evidence_links(brief, page.get('evidence', []))}{figure}</div>"
        )
    return (
        f'<h3 id="background-pages">関係する画面</h3><div class="page-cards">{"".join(cards)}</div>'
        if cards
        else ""
    )


def background_section(brief: dict, workdir: Path) -> str:
    bg = brief.get("background") or {}
    parts = [ticket_block(brief["ticket"], workdir)] if brief.get("ticket") else []
    parts.append(pages_block(brief, workdir))
    if bg.get("current"):
        parts.append('<h3 id="background-current">今の機能</h3>')
        for item in bg["current"]:
            where = page_ref(brief, item.get("page"), item.get("where"))
            if where:
                parts.append(f'<p class="where">📍 {where}</p>')
            parts.append(f"<p>{inline(item['text'])}</p>")
            parts.append(evidence_links(brief, item.get("evidence", [])))
    if bg.get("glossary"):
        with_where = any(g.get("page") or g.get("where") for g in bg["glossary"])
        rows = [
            [inline(g["term"]), inline(g["meaning"])]
            + ([page_ref(brief, g.get("page"), g.get("where"))] if with_where else [])
            + [f"<code>{esc(g.get('code', ''))}</code>"]
            for g in bg["glossary"]
        ]
        headers = ["用語", "意味"] + (["画面のどこ"] if with_where else []) + ["コード上の名前"]
        parts.append('<h3 id="background-glossary">用語集</h3>' + table(headers, rows))
    model = bg.get("data_model")
    if model:
        parts.append(
            '<h3 id="background-data-model">データモデル（今回の変更に関わるテーブル）</h3>'
        )
        if model.get("note"):
            parts.append(f"<p>{inline(model['note'])}</p>")
        if model.get("trace"):
            rows = [
                [
                    inline(t["entry"]),
                    " → ".join(inline(step) for step in t["steps"]),
                    inline(t["result"]),
                ]
                for t in model["trace"]
            ]
            parts.append("<h4>データの追跡結果</h4>" + table(["エントリポイント", "追跡経路", "結果"], rows))
        if not model.get("tables"):
            parts.append(evidence_links(brief, model.get("evidence", [])))
        if model.get("tables"):
            caption = evidence_links(brief, model.get("evidence", []))
            parts.append(
                f"<figure>{mermaid(model['tables'])}<figcaption>{caption}</figcaption></figure>"
            )
        if model.get("mapping"):
            rows = [
                [
                    page_ref(brief, m.get("page")),
                    inline(m["ui"]),
                    f"<code>{esc(m['column'])}</code>",
                ]
                for m in model["mapping"]
            ]
            parts.append(
                "<h4>画面の項目とテーブルの対応</h4>"
                + table(["画面", "画面の項目", "テーブル.カラム"], rows)
            )
        if model.get("before") and model.get("after"):
            parts.append(
                f"<h4>スキーマの変更前</h4>{mermaid(model['before'])}<h4>スキーマの変更後</h4>{mermaid(model['after'])}"
            )
        elif model.get("before") or model.get("after"):
            parts.append(mermaid(model.get("after") or model["before"]))
    return "".join(parts)


def changes_section(brief: dict) -> str:
    changes = brief.get("changes") or {}
    parts = []
    if changes.get("before_after"):
        with_where = any(r.get("page") or r.get("where") for r in changes["before_after"])
        rows = [
            [inline(r["aspect"])]
            + ([page_ref(brief, r.get("page"), r.get("where"))] if with_where else [])
            + [inline(r["before"]), inline(r["after"])]
            for r in changes["before_after"]
        ]
        headers = ["観点"] + (["場所"] if with_where else []) + ["変更前", "変更後"]
        parts.append("<h3>変更前と変更後</h3>" + table(headers, rows))
    for seq in changes.get("sequences", []):
        parts.append(f"<h3>{esc(seq['title'])}</h3>{mermaid(seq['mermaid'])}")
    stacked = {pr["number"] for pr in brief.get("prs", [])} if brief.get("stack") else set()
    related = [pr for pr in brief.get("related_prs") or [] if pr["number"] not in stacked]
    if related:
        items = "".join(
            f"<li>{link(pr_url(brief, pr), '#' + str(pr['number']))} {esc(pr.get('title', ''))}"
            f' <span class="tag">{esc(pr.get("state", ""))}</span>'
            + (f" — {inline(pr['summary'])}" if pr.get("summary") else "")
            + "</li>"
            for pr in related
        )
        parts.append(f"<h3>関連する PR</h3><ul>{items}</ul>")
    return "".join(parts)


IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}
MAX_TICKET_IMAGE = 5 * 1024 * 1024
MAX_TICKET_IMAGES = 20  # 1 つのチケットで埋め込む枚数の上限（HTML が大きくなりすぎないように）


def image_data_uri(path: Path) -> str:
    mime = IMAGE_TYPES.get(path.suffix.lower(), "image/png")
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def ticket_image(workdir: Path, src: str, alt: str, caption: str, budget: list[int]) -> str:
    """チケットの画像を埋め込む。<workdir>/ticket-images/ の外のファイル、大きすぎるもの、上限を超えた分は埋め込まない。

    budget は残りの枚数（[n]）。チケット全体で共有する。
    """
    src = src.strip().removeprefix("<").removesuffix(">")
    label = esc(caption or alt or src)
    if safe_url(src):
        return f'<p class="evidence">画像（取り込めなかった）: {link(src, label)}</p>'
    base = (workdir / "ticket-images").resolve()
    path = (workdir / src).resolve()
    if (
        not path.is_relative_to(base)
        or path.suffix.lower() not in IMAGE_TYPES
        or not path.is_file()
    ):
        return f'<p class="evidence">画像が見つからない: <code>{esc(src)}</code></p>'
    if path.stat().st_size > MAX_TICKET_IMAGE:
        return f'<p class="evidence">画像が大きすぎるので載せていない: <code>{esc(src)}</code></p>'
    if budget[0] <= 0:
        return f'<p class="evidence">画像が多いので載せていない（{MAX_TICKET_IMAGES} 枚まで）: <code>{esc(src)}</code></p>'
    budget[0] -= 1
    figcaption = f"<figcaption>{inline(caption)}</figcaption>" if caption else ""
    return f'<figure><img src="{image_data_uri(path)}" alt="{esc(alt)}" loading="lazy" />{figcaption}</figure>'


def render_list(items: list[tuple[int, str, str, int]]) -> str:
    """(字下げ, ul / ol, 文字, 番号) の並びを、字下げで入れ子にしたリストにする。番号付きは最初の番号から始める。"""
    out, stack = [], []  # stack: (字下げ, タグ)
    for indent, tag, text, number in items:
        while stack and indent < stack[-1][0]:
            out.append(f"</li></{stack.pop()[1]}>")
        if stack and indent == stack[-1][0] and tag != stack[-1][1]:
            out.append(f"</li></{stack.pop()[1]}>")
        if not stack or indent > stack[-1][0]:
            start = f' start="{number}"' if tag == "ol" and number != 1 else ""
            out.append(f"<{tag}{start}><li>")
            stack.append((indent, tag))
        else:
            out.append("</li><li>")
        out.append(inline(text))
    while stack:
        out.append(f"</li></{stack.pop()[1]}>")
    return "".join(out)


def rich_text(text: str, workdir: Path, budget: list[int]) -> str:
    """チケットの本文を HTML にする（段落・箇条書き・小見出し・コード・画像）。"""
    out, para, items, code = [], [], [], None

    def flush() -> None:
        nonlocal para, items
        if para:
            out.append("<p>" + "<br />".join(inline(line) for line in para) + "</p>")
        if items:
            out.append(render_list(items))
        para, items = [], []

    for line in text.splitlines():
        if code is not None:
            if line.strip().startswith("```"):
                out.append(f"<pre><code>{esc(chr(10).join(code))}</code></pre>")
                code = None
            else:
                code.append(line)
            continue
        stripped = line.strip()
        bullet = re.match(r"^[-*] (.*)", stripped)
        number = re.match(r"^(\d+)[.)] (.*)", stripped)
        image = re.fullmatch(r"!\[([^\]]*)\]\((<[^>\s]+>|[^)\s]+)\)", stripped)
        if stripped.startswith("```"):
            flush()
            code = []
        elif not stripped:
            if para:  # 箇条書きは空行をはさんでも続く（番号を振り直さない）
                flush()
        elif image:
            flush()
            out.append(ticket_image(workdir, image.group(2), image.group(1), "", budget))
        elif stripped.startswith("#"):
            flush()
            out.append(f"<h5>{inline(stripped.lstrip('#').strip())}</h5>")
        elif bullet or number:
            if para:
                flush()
            indent = len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip())
            if bullet:
                items.append((indent, "ul", bullet.group(1), 1))
            else:
                items.append((indent, "ol", number.group(2), int(number.group(1))))
        else:
            if items:
                flush()
            para.append(stripped)
    if code is not None:
        out.append(f"<pre><code>{esc(chr(10).join(code))}</code></pre>")
    flush()
    return "".join(out)


def ticket_body(ticket: dict, workdir: Path) -> str:
    """チケットの本文とコメントを、セクションごとに開閉できる形で出す。"""
    blocks, budget = [], [MAX_TICKET_IMAGES]
    for sec in ticket.get("sections") or []:
        body = rich_text(sec.get("body", ""), workdir, budget)
        images = "".join(
            ticket_image(
                workdir, img.get("path", ""), img.get("alt", ""), img.get("caption", ""), budget
            )
            for img in sec.get("images") or []
        )
        count = f' <span class="tag">画像 {len(sec["images"])}</span>' if sec.get("images") else ""
        blocks.append(
            f'<details class="ticket-sec"><summary>{inline(sec.get("title") or "本文")}{count}</summary>'
            f'<div class="ticket-body">{body}{images}</div></details>'
        )
    comments = ticket.get("comments") or []
    if comments:
        items = "".join(
            f'<div class="ticket-comment"><p class="evidence">{esc(c.get("author", ""))}'
            f"{' · ' + esc(c['date']) if c.get('date') else ''}</p>{rich_text(c.get('body', ''), workdir, budget)}</div>"
            for c in comments
        )
        blocks.append(
            f'<details class="ticket-sec"><summary>コメント <span class="tag">{len(comments)} 件</span></summary>'
            f'<div class="ticket-body">{items}</div></details>'
        )
    return "<h4>チケットの本文</h4>" + "".join(blocks) if blocks else ""


def steps_list(value: str | list[str], tag: str) -> str:
    """操作・期待結果は 1 つずつの配列でも、1 つの文でも書ける。配列ならリストにする。"""
    if isinstance(value, list):
        return f"<{tag}>" + "".join(f"<li>{inline(v)}</li>" for v in value) + f"</{tag}>"
    return inline(value)


def status_badge(status: str) -> str:
    """判定は文言と色の両方で区別する。classへ任意の入力を入れない。"""
    colors = {"PASS": "pass", "FAIL": "fail", "BLOCKED": "blocked", "NOT RUN": "not-run"}
    meanings = {
        "PASS": "期待動作を確認",
        "FAIL": "実行して期待動作との不一致を確認",
        "BLOCKED": "環境や条件の不足により検証できない",
        "NOT RUN": "未実行",
    }
    return f'<span class="test-status test-status-{colors.get(status, "not-run")}" title="{esc(meanings.get(status, status))}">{esc(status)}</span>'


def manual_test_section(brief: dict, workdir: Path) -> str:
    test = brief.get("manual_test") or {}
    shots = load_shots(workdir)
    parts = []
    if test.get("environment"):
        parts.append(f"<h3>環境</h3><p>{inline(test['environment'])}</p>")
    if test.get("preconditions"):
        parts.append(
            "<h3>前提</h3><ul>"
            + "".join(f"<li>{inline(p)}</li>" for p in test["preconditions"])
            + "</ul>"
        )
    execution = test.get("execution") or {}
    if execution:

        def cell(key: str) -> str:
            if key == "status":
                return status_badge(execution[key])
            value = inline(str(execution[key]))
            if key == "head_sha":
                if execution[key] == "不明":
                    value += "（briefのSHAとの対応未確認）"
                elif brief.get("head_sha") and execution[key] != brief["head_sha"]:
                    value += f"（briefのSHA <code>{esc(brief['head_sha'][:7])}</code> と異なる）"
            return value

        rows = [
            [label, cell(key)]
            for key, label in (
                ("status", "状況"),
                ("head_sha", "確認したSHA"),
                ("url", "確認先URL"),
                ("account", "アカウント・ロール"),
                ("run_at", "実行日時"),
                ("note", "補足"),
            )
            if execution.get(key)
        ]
        parts.append("<h3>実施状況</h3>" + table(["項目", "記録"], rows))
    seed = test.get("seed")
    if seed:
        lang = esc(seed.get("language", ""))
        parts.append("<h3>テストデータを入れる</h3>")
        if seed.get("note"):
            parts.append(f"<p>{inline(seed['note'])}</p>")
        if seed.get("run"):
            parts.append(f'<p class="evidence">実行手順: {inline(seed["run"])}</p>')
        parts.append(
            f'<pre class="seed"><code data-lang="{lang}">{esc(seed.get("script", ""))}</code></pre>'
        )
        if seed.get("cleanup"):
            parts.append(
                f'<details><summary>後片付け</summary><pre class="seed"><code data-lang="{lang}">{esc(seed["cleanup"])}</code></pre></details>'
            )

    def render_steps(items: list, heading: str) -> str:
        steps = []
        for step in items:
            rows = []
            if step.get("url"):
                rows.append(
                    f"<dt>URL</dt><dd>{link(step['url'], '<code>' + esc(step['url']) + '</code>')}</dd>"
                )
            if step.get("head_sha"):
                rows.append(f"<dt>観測した環境のSHA</dt><dd>{esc(step['head_sha'])}</dd>")
            if step.get("sha_note"):
                rows.append(f"<dt>SHAの確認方法・補足</dt><dd>{inline(step['sha_note'])}</dd>")
            rows.append(f"<dt>操作</dt><dd>{steps_list(step.get('actions', ''), 'ol')}</dd>")
            rows.append(f"<dt>期待結果</dt><dd>{steps_list(step.get('expected', ''), 'ul')}</dd>")
            rows.append(f"<dt>判定</dt><dd>{status_badge(step.get('status', 'NOT RUN'))}</dd>")
            if step.get("actual"):
                rows.append(f"<dt>実結果</dt><dd>{inline(step['actual'])}</dd>")
            if step.get("pending"):
                rows.append(
                    f"<dt>未確認・続行条件</dt><dd>{steps_list(step['pending'], 'ul')}</dd>"
                )
            caution = (
                f'<p class="callout">{inline(step["caution"])}</p>' if step.get("caution") else ""
            )
            figure = shot_figure(
                workdir, shots.get(step.get("id")), step.get("title", ""), step.get("records")
            )
            note = step.get("image_note")
            if note:
                figure += f'<p class="evidence">{inline(note)}</p>'
            elif not figure:
                figure = (
                    '<p class="evidence">画像なし（未実行、または証拠画像を取得できなかった）</p>'
                )
            steps.append(
                f'<li id="{esc(step.get("id", ""))}"><h4>{inline(step.get("title", ""))}</h4>'
                f'<dl class="step">{"".join(rows)}</dl>{caution}{figure}</li>'
            )
        return f'<h3>{heading}</h3><ol class="steps">{"".join(steps)}</ol>' if steps else ""

    parts.append(render_steps(test.get("preparation", []), "手動準備・データ準備"))
    if test.get("data"):
        rows = [
            [inline(str(item.get(k, ""))) for k in ("purpose", "record", "state")]
            + [
                link(item.get("url"), esc(item.get("url") or "")),
                inline(str(item.get("source", ""))),
            ]
            for item in test["data"]
        ]
        parts.append(
            "<h3>準備済みデータ</h3>"
            + table(["用途", "ID・表示名", "状態", "開くURL", "作成／再利用"], rows)
        )
    parts.append(render_steps(test.get("steps", []), "動作確認"))
    if test.get("cleanup"):
        parts.append("<h3>後片付け・手動確認への引き継ぎ</h3>" + steps_list(test["cleanup"], "ul"))
    lesson = test.get("lesson_capture") or (
        {"status": "未記録", "note": "終了前の知見保存確認は未記録"} if execution else {}
    )
    if lesson:
        rows = [
            [label, inline(str(lesson[key]))]
            for key, label in (
                ("status", "保存状況"),
                ("note", "確認内容"),
            )
            if lesson.get(key)
        ]
        if lesson.get("files"):
            rows.append(["知見ファイル", steps_list(lesson["files"], "ul")])
        parts.append("<h3>終了前の知見保存確認</h3>" + table(["項目", "記録"], rows))
    return "".join(parts)


def check_manual_test(brief: dict) -> list[str]:
    """準備・確認のID、判定、実行結果とSHAの対応を検査する。"""
    test = brief.get("manual_test") or {}
    errors = []
    ids = set()
    has_executed_step = False
    has_item_sha_difference = False
    statuses = {"PASS", "FAIL", "BLOCKED", "NOT RUN"}
    for kind in ("preparation", "steps"):
        for i, step in enumerate(test.get(kind, [])):
            name = f"manual_test.{kind}[{i}]"
            step_id = step.get("id")
            if not isinstance(step_id, str) or not step_id or step_id in ids:
                errors.append(f"{name}: idは準備・確認全体で一意の文字列にする")
            else:
                ids.add(step_id)
            status = step.get("status", "NOT RUN")
            if status not in statuses:
                errors.append(f"{name}: 判定はPASS / FAIL / BLOCKED / NOT RUN")
            if "head_sha" in step or "sha_note" in step:
                if not isinstance(step.get("head_sha"), str) or not step["head_sha"].strip():
                    errors.append(f"{name}: 環境のSHAは文字列にする（不明なら「不明」）")
                if not isinstance(step.get("sha_note"), str) or not step["sha_note"].strip():
                    errors.append(f"{name}: SHAの確認方法をsha_noteに書く")
            if step.get("head_sha") and step["head_sha"] != brief.get("head_sha"):
                has_item_sha_difference = True
            pending = step.get("pending", [])
            if not isinstance(pending, list) or any(not isinstance(item, str) for item in pending):
                errors.append(f"{name}: pendingは未確認事項の文字列配列にする")
            if status == "PASS" and pending:
                errors.append(f"{name}: 未確認事項が残る場合はPASSにしない")
            if status in {"PASS", "FAIL"}:
                has_executed_step = True
            if status in {"PASS", "FAIL"} and not step.get("actual"):
                errors.append(f"{name}: 実行済みの判定にはactualが必要")
    execution = test.get("execution") or {}
    if "execution" in test and not isinstance(test["execution"], dict):
        errors.append("manual_test.executionはオブジェクトにする")
        execution = {}
    if has_executed_step and not execution:
        errors.append("実行済みステップにはexecutionと確認したhead_shaが必要")
    if "execution" in test and execution.get("status") not in statuses:
        errors.append("manual_test.execution.statusが不正")
    if has_executed_step or execution.get("status") in {"PASS", "FAIL"}:
        if not execution.get("head_sha"):
            errors.append("実行済みの結果には確認したhead_shaが必要")
        elif (
            brief.get("head_sha")
            and (execution["head_sha"] != brief["head_sha"] or has_item_sha_difference)
            and (not isinstance(execution.get("note"), str) or not execution["note"].strip())
        ):
            errors.append(
                "動作確認のSHAがbriefのSHAと異なる場合は、SHAの差と確認方法をexecution.noteに書く"
            )
    if "execution" in test and not isinstance(test.get("lesson_capture"), dict):
        errors.append("実行結果には終了前確認のlesson_captureが必要")
    lesson = test.get("lesson_capture")
    if lesson is not None:
        if not isinstance(lesson, dict):
            errors.append("manual_test.lesson_captureはオブジェクトにする")
        else:
            if lesson.get("status") not in {"SAVED", "NO_CHANGE", "FAILED", "NOT_RUN"}:
                errors.append("manual_test.lesson_capture.statusが不正")
            files = lesson.get("files", [])
            valid_files = isinstance(files, list) and all(
                isinstance(path, str)
                and path.strip()
                and "\\" not in path
                and not PurePosixPath(path).is_absolute()
                and ".." not in PurePosixPath(path).parts
                and len(PurePosixPath(path).parts) == 4
                and PurePosixPath(path).parts[0] in {"behavor", "lessons"}
                and PurePosixPath(path).suffix == ".md"
                for path in files
            )
            if not valid_files:
                errors.append(
                    "lesson_capture.filesはbehavor/以下（旧記録はlessons/以下）の相対Markdownパスの配列にする（絶対パス・親参照は不可）"
                )
            if lesson.get("status") == "SAVED" and (not valid_files or not files):
                errors.append("知見保存済みの場合は確認したファイルパスが必要")
            if not isinstance(lesson.get("note"), str) or not lesson["note"].strip():
                errors.append("lesson_capture.noteに保存確認・不要・失敗等の理由を書く")
    return errors


def check_page_refs(brief: dict) -> list[str]:
    """Page に書いた id が background.pages にあるか確かめる。"""
    bg = brief.get("background") or {}
    ids = [p["id"] for p in bg.get("pages", [])]
    known = set(ids)
    duplicated = sorted({i for i in ids if ids.count(i) > 1})
    places = [
        ("background.current", bg.get("current")),
        ("background.glossary", bg.get("glossary")),
        ("background.data_model.mapping", (bg.get("data_model") or {}).get("mapping")),
        ("changes.before_after", (brief.get("changes") or {}).get("before_after")),
    ]
    return [f"background.pages の id が重複している: {duplicated}"] * bool(duplicated) + [
        f"{name}[{i}] の page {item['page']!r} が background.pages に無い"
        for name, items in places
        for i, item in enumerate(items or [])
        if item.get("page") and item["page"] not in known
    ]


SCOPE_LAYERS = (
    ("fe", "画面（FE）"),
    ("be", "サーバー（BE）"),
    ("db", "データベース（DB）"),
    ("infra", "インフラ"),
)


def scope_section(brief: dict, hunks: dict | None) -> str:
    """画面・サーバー・データベース・インフラのどこが変わるかを、層ごとに部品の行で出す。数は差分から数える。"""
    scope = brief.get("scope") or {}
    # (パスの先頭, 層, 部品の番号)。部品の番号が None なら、層の paths（どの部品にも当たらない分）
    prefixes = []
    for key, _ in SCOPE_LAYERS:
        layer = scope.get(key) or {}
        prefixes += [(p, key, None) for p in layer.get("paths", [])]
        for i, part in enumerate(layer.get("parts", [])):
            prefixes += [(p, key, i) for p in part.get("paths", [])]
    prefixes.sort(key=lambda item: -len(item[0]))

    def new_stat() -> dict:
        return {"files": set(), "added": 0, "removed": 0}

    stats = {
        (key, i): new_stat()
        for key, _ in SCOPE_LAYERS
        for i in [None, *range(len((scope.get(key) or {}).get("parts", [])))]
    }
    stats[("other", None)] = new_stat()
    for hunk in (hunks or {}).values():
        key, part = next(
            ((k, i) for p, k, i in prefixes if hunk["path"].startswith(p)), ("other", None)
        )
        for target in {(key, part), (key, "total")}:
            stat = stats.setdefault(target, new_stat())
            stat["files"].add(hunk["path"])
            stat["added"] += hunk["added"]
            stat["removed"] += hunk["removed"]
    known = hunks is not None  # 差分が無いときは、変わるかどうかを決めつけない（summary だけ出す）

    def size(stat: dict) -> str:
        if not stat["files"]:
            return ""
        return (
            f'<span class="tag">{len(stat["files"])} files</span>'
            f'<span class="added">+{stat["added"]}</span><span class="removed">−{stat["removed"]}</span>'
        )

    blocks = []
    for key, name in SCOPE_LAYERS + (("other", "その他"),):
        layer = scope.get(key) or {}
        total = stats.get((key, "total"), new_stat())
        if key == "other" and not total["files"]:
            continue
        changed = bool(total["files"])
        rows = []
        parts = layer.get("parts", [])
        for i, part in enumerate(
            parts + [{"name": "その他"}] if stats[(key, None)]["files"] and parts else parts
        ):
            stat = stats[(key, i if i < len(parts) else None)]
            if known and not stat["files"] and not part.get("summary"):
                continue
            detail = f"<code>{esc(part['detail'])}</code>" if part.get("detail") else ""
            rows.append(
                f'<tr class="{"" if stat["files"] or not known else "unchanged"}"><th>{esc(part["name"])}{detail}</th>'
                f'<td>{inline(part.get("summary", ""))}</td><td class="scope-size"><span class="scope-meta">{size(stat)}</span></td></tr>'
            )
        summary = (
            inline(layer["summary"])
            if layer.get("summary")
            else ("変更なし" if known and not changed else "")
        )
        table_html = (
            f'<table class="scope-parts"><tbody>{"".join(rows)}</tbody></table>' if rows else ""
        )
        cls = (
            "scope-layer"
            + ("" if changed or not known else " unchanged")
            + (" other" if key == "other" else "")
        )
        blocks.append(
            f'<div class="{cls}"><div class="scope-head"><strong>{name}</strong>'
            f'<span class="scope-summary">{summary}</span><span class="scope-meta">{size(total)}</span></div>'
            f"{table_html}</div>"
        )
    return f'<div class="scope">{"".join(blocks)}</div>'


def check_data_model(brief: dict, api_calls: list) -> list[str]:
    """ER 図の省略には追跡結果と根拠が必要。API の利用を省略理由にしない。"""
    bg = brief.get("background") or {}
    model = bg.get("data_model") or {}
    tables = model.get("tables")
    errors = []
    # API の変更だけでなく、既存 API の呼び出しも拾う。
    api_pattern = r"(?i)(\bAPI\b|fetch|mutation|\b(?:GET|POST|PUT|PATCH|DELETE)\s+/|生成クライアント|クライアント.*呼び出し)"
    api_context = json.dumps(
        {"interfaces": brief.get("interfaces"), "changes": brief.get("changes")}, ensure_ascii=False
    )
    needs_tables = bool(api_calls) or bool(re.search(api_pattern, api_context))
    trace = model.get("trace")
    required = bool(tables) or bool(model) or bool(bg.get("pages")) or needs_tables
    text = lambda value: isinstance(value, str) and bool(value.strip())
    valid_trace = (
        isinstance(trace, list)
        and bool(trace)
        and all(
            isinstance(item, dict)
            and text(item.get("entry"))
            and text(item.get("result"))
            and isinstance(item.get("steps"), list)
            and bool(item["steps"])
            and all(text(step) for step in item["steps"])
            for item in trace
        )
    )
    if required and not valid_trace:
        errors.append(
            "data_model.trace に空でない文字列の entry・result と、空でない文字列配列 steps が必要"
        )
    evidence = model.get("evidence")
    if required and (
        not isinstance(evidence, list)
        or not evidence
        or any(
            not isinstance(e, dict)
            or not text(e.get("path"))
            or type(e.get("lines")) not in (str, int)
            or not str(e["lines"]).strip()
            or e.get("side", "base") not in ("base", "head")
            for e in evidence
        )
    ):
        errors.append(
            "data_model.evidence に辿ったファイルの path と lines が必要（side は base または head）"
        )
    if tables:
        if not isinstance(tables, str) or not re.match(r"^\s*erDiagram\b", tables):
            errors.append("background.data_model.tables は Mermaid の erDiagram ソースにする")
        return errors
    if needs_tables:
        errors.append("API 呼び出し・変更があるため background.data_model.tables の ER 図が必要")
    if model or bg.get("pages") or needs_tables:
        if not model.get("note"):
            errors.append("ER 図を省略する場合は background.data_model.note に調査結果を書く")
        elif re.search(r"(?i)(API|テーブル|DB|downloaded_)", str(model["note"])):
            errors.append(
                "data_model.note に API・テーブル・DB・downloaded_ の言及があるため ER 図を省略できない"
            )
    return errors


def build(workdir: Path) -> tuple[str, list[str]]:
    brief = json.loads((workdir / "brief.json").read_text())
    shas_path = workdir / "shas.json"
    if shas_path.exists():  # 段階 1 が固定した SHA を、brief に無ければ使う
        for key, value in json.loads(shas_path.read_text()).items():
            brief.setdefault(key, value)
    ticket_path = workdir / "ticket.json"
    if ticket_path.exists() and "ticket" not in brief:
        brief["ticket"] = json.loads(ticket_path.read_text())
    ticket_mode = brief.get("mode") == "ticket"
    errors = [f"brief.json に {key} が無い" for key in ("title", "tldr") if not brief.get(key)]

    hunks_path = workdir / "hunks.json"
    has_hunks = hunks_path.exists()
    hunks = None
    if has_hunks and not ticket_mode:
        hunks = {h["id"]: h for h in json.loads(hunks_path.read_text())["hunks"]}
    code_structure_review = None
    if (
        workdir / "code-structure-review" / "code-structure-review.json"
    ).exists() and not ticket_mode:
        try:
            code_structure_review = render_code_structure_review.load(
                workdir / "code-structure-review"
            )
        except (
            render_code_structure_review.CodeStructureReviewError,
            ValueError,
            OSError,
        ) as error:
            errors.append(f"code-structure-review/: {error}")

    api_calls = []
    api_calls_path = workdir / "api_calls.json"
    if not api_calls_path.exists() and (has_hunks or ticket_mode):
        errors.append("api_calls.json が必要（候補なしでも [] を保存する）")
    if api_calls_path.exists():
        try:
            api_calls = json.loads(api_calls_path.read_text())
            if not isinstance(api_calls, list):
                errors.append("api_calls.json は API 呼び出し候補の配列にする")
                api_calls = []
        except (ValueError, OSError) as error:
            errors.append(f"api_calls.json を読めない: {error}")
    errors += check_data_model(brief, api_calls)
    errors += check_page_refs(brief)
    if not ticket_mode:
        errors += check_manual_test(brief)
    for i, focus in enumerate([] if ticket_mode else brief.get("focus", []), start=1):
        if focus.get("side", "head") not in ("base", "head"):
            errors.append(f"focus[{i}].side は base または head にする")
        if "lines" in focus:
            value = focus["lines"]
            match = (
                re.fullmatch(r"([1-9][0-9]*)(?:-([1-9][0-9]*))?", str(value))
                if type(value) in (str, int)
                else None
            )
            if not match or int(match[1]) > int(match[2] or match[1]):
                errors.append(f"focus[{i}].lines は正の行番号 N または昇順の N-N にする: {value!r}")
    errors += [
        f"scope の {key!r} は fe / be / db / infra のどれか"
        for key in (brief.get("scope") or {})
        if key not in dict(SCOPE_LAYERS)
    ]
    pictures = []
    for i, spec in enumerate([] if ticket_mode else brief.get("pictures", []), start=1):
        try:
            pictures.append(render_picture(spec, i))
        except (KeyError, ValueError) as error:
            errors.append(f"pictures[{i - 1}]: {error!r}")
    if errors:
        return "", errors

    sections = []
    tldr = "".join(f"<p>{inline(line)}</p>" for line in brief["tldr"])
    sections.append(section("tldr", "TL;DR", f'<div class="tldr">{tldr}</div>'))
    if brief.get("scope") and not ticket_mode:
        sections.append(
            section(
                "scope",
                "変更の範囲",
                scope_section(brief, hunks),
            )
        )
    if pictures:
        legend = (
            '<div class="legend"><span>変わらない</span><span class="lg-changed">変わる</span>'
            '<span class="lg-added">増える</span><span class="lg-removed">なくなる</span></div>'
        )
        sections.append(
            section(
                "pictures", "絵で見る", legend + f'<div class="pictures">{"".join(pictures)}</div>'
            )
        )
    for sid, title, body in (
        ("background", "前提知識", background_section(brief, workdir)),
        ("changes", "変更内容", changes_section(brief)),
    ):
        if body:
            sections.append(section(sid, title, body))
    # チケットモードは TL;DR・スタック構成・前提知識・変更内容だけ
    interfaces = None if ticket_mode else brief.get("interfaces")
    if interfaces is not None:
        body = (
            table(
                ["種類", "対象", "変更", "互換性・移行"],
                [
                    [
                        inline(i["kind"]),
                        inline(i["target"]),
                        inline(i["change"]),
                        inline(i.get("compat", "")),
                    ]
                    for i in interfaces
                ],
            )
            if interfaces
            else "<p>なし</p>"
        )
        sections.append(section("interfaces", "スキーマ・API・設定の差分", body))
    body = "" if ticket_mode else manual_test_section(brief, workdir)
    if body:
        sections.append(section("manual-test", "動作確認方法", body))
    if brief.get("stack"):
        sections.append(section("stack", "スタック構成", stack_section(brief)))
    if code_structure_review:
        sections.append(
            section(
                "code-structure-review",
                "コード解説",
                render_code_structure_review.render_cards(code_structure_review)
                + render_code_structure_review.rest_html(code_structure_review),
            )
        )
    if brief.get("focus") and not ticket_mode:
        items = []
        blob = (
            f"https://github.com/{brief['repo']}/blob/{brief['head_sha']}"
            if brief.get("repo") and brief.get("head_sha")
            else None
        )
        for index, focus in enumerate(brief["focus"], start=1):
            file_hunks = [
                h for h in (hunks or {}).values() if focus["path"] in (h["path"], h["old_path"])
            ]
            side = focus.get(
                "side",
                "base"
                if file_hunks and all(h["status"] == "deleted" for h in file_hunks)
                else "head",
            )
            line_range = str(focus.get("lines", ""))
            match = re.fullmatch(r"(\d+)(?:-(\d+))?", line_range)
            start, end = (int(match[1]), int(match[2] or match[1])) if match else (None, None)
            matches = []
            for hunk in file_hunks:
                column = 1 if side == "base" else 2
                rows = [row[column] for row in hunk["lines"] if row[column] is not None]
                if (
                    start is None
                    or (rows and min(rows) <= end and max(rows) >= start)
                    or (not rows and start <= hunk["new_start"] <= end)
                ):
                    # 同じ hunk が複数の重点箇所に出ることがあるため、この表示用の ID にする
                    matches.append(render_hunk({**hunk, "id": f"focus-{index}-{hunk['id']}"}, blob))
            diff = (
                "".join(matches)
                or '<p class="evidence">該当する差分なし（指定範囲はソースリンクで確認）</p>'
            )
            items.append(
                f'<article class="focus-item"><h3>{blob_link(brief, focus["path"], focus.get("lines"), side)}</h3><p>{inline(focus["why"])}</p>{diff}</article>'
            )
        sections.append(section("focus", "重点的に見る箇所", "".join(items)))
    if brief.get("unknowns") and not ticket_mode:
        items = "".join(f"<li>{inline(u)}</li>" for u in brief["unknowns"])
        sections.append(section("unknowns", "未確認事項", f"<ul>{items}</ul>"))

    nav_items = []
    for sid, title, _ in sections:
        nav_items.append(f'<a href="#{sid}">{esc(title)}</a>')
        if sid == "background":
            bg = brief.get("background") or {}
            headings = [
                ("background-ticket", "チケット内容", brief.get("ticket")),
                ("background-pages", "関係する画面", bg.get("pages")),
                ("background-current", "今の機能", bg.get("current")),
                ("background-glossary", "用語集", bg.get("glossary")),
                ("background-data-model", "ER図・データモデル", bg.get("data_model")),
            ]
            links = "".join(
                f'<li><a href="#{anchor}">{label}</a></li>'
                for anchor, label, present in headings
                if present
            )
            if links:
                nav_items.append(f'<ul class="nav-sub">{links}</ul>')
        if sid == "code-structure-review":
            links = "".join(
                f'<li><a href="#{esc(anchor)}">{esc(label)}</a></li>'
                for anchor, label in render_code_structure_review.nav_links(code_structure_review)
            )
            nav_items.append(f'<ul class="nav-sub">{links}</ul>')
    nav = '<nav aria-label="目次">' + "".join(nav_items) + "</nav>"
    content = header(brief) + "".join(body for _, _, body in sections)
    values = {
        "title": esc(brief["title"]),
        "head_sha": esc(brief.get("head_sha", "")),
        "generated": dt.datetime.now().isoformat(timespec="seconds"),
        "nav": nav,
        "content": content,
        "extras": render_code_structure_review.assets() if code_structure_review else "",
    }
    # 1 回の置換で埋める（差し込んだ値の中に {{...}} があっても、それは置き換えない）
    page = re.sub(
        r"\{\{(title|head_sha|generated|nav|content|extras)\}\}",
        lambda m: values[m.group(1)],
        PAGE.read_text(),
    )
    return page, []


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    page, errors = build(args.workdir)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(page)
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
