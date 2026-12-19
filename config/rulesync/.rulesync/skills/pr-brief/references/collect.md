# 段階 1: 情報を集め、差分を振り分ける

pr-brief skill の段階 1。軽いモデル（Haiku）で行う前提で、**考えるより集める**ことに徹する。前提の説明や
意図の文章は段階 2 が書くので、ここでは書かない。

入力: `<この skill のディレクトリ>`（以下 `<skill>`）と `<作業ディレクトリ>`（以下 `<work>`）。`<work>/target.json` に
対象（`get_stack.py` の出力）がある。

出力（すべて `<work>` に置く）:

| ファイル                 | 中身                                                                                                  |
| ------------------------ | ----------------------------------------------------------------------------------------------------- |
| `pr-<N>.json`            | 各 PR の `gh pr view` の結果                                                                          |
| `diff.patch`             | 全体の差分（stack なら、一番下の未 merge の PR の base から一番上の head）                            |
| `hunks.json`             | pr-code-structure-review の `split_hunks.py` の出力                                                   |
| `hunks-index.txt`        | hunk の一覧（1 hunk 1 行）                                                                            |
| `code-structure-review/` | pr-code-structure-review に渡す材料と、コード解説の候補（`code_structure_review` が true のときだけ） |
| `notes.md`               | 段階 2 への引き継ぎメモ（下の書式）                                                                   |
| `shas.json`              | 根拠リンク用の SHA（`{"base_sha": "...", "head_sha": "..."}`）                                        |
| `ticket.json`            | 関連するチケットの内容（見つかったときだけ。`references/ticket.md`）                                  |

## 1. PR の情報を取る

前回の画像を今回の証拠として使わないよう、作業ディレクトリ内の旧`screenshots`を別名へ退避し、今回の空のディレクトリを用意する（撮影・結果取り込みは段階3）。退避先は日時とUUIDで一意にする。
変更ファイルの数は `changedFiles` を使う（`files` は 100 件までしか返らない）。

`target.json` の `prs` の各 PR について:

```bash
gh pr view <N> --json number,title,url,state,isDraft,author,body,baseRefName,headRefName,headRefOid,files,changedFiles,additions,deletions,labels,comments,reviews,closingIssuesReferences > <work>/pr-<N>.json
```

## 2. 差分を取り、hunk に分ける

カレントディレクトリが対象リポジトリなら手元で取る。`<diff_base>` と `<top_pr>` は `target.json` にある。

```bash
git fetch origin <diff_base>
git fetch origin pull/<top_pr>/head   # 別々に取る（まとめて取ると FETCH_HEAD の 1 行目が base 側になる）
git rev-parse FETCH_HEAD              # target.json の top_head_sha と一致すること
git diff origin/<diff_base>...FETCH_HEAD > <work>/diff.patch
python3 <skill>/../pr-code-structure-review/scripts/split_hunks.py <work>/diff.patch --out <work>/hunks.json --index > <work>/hunks-index.txt
```

根拠のリンクがずれないよう、変更前の SHA（merge base）と head の SHA を固定して記録する。

```bash
printf '{"base_sha": "%s", "head_sha": "%s"}\n' "$(git merge-base origin/<diff_base> FETCH_HEAD)" "$(git rev-parse FETCH_HEAD)" > <work>/shas.json
```

`FETCH_HEAD` が `top_head_sha` と違えば、段階 0 のあとに PR が更新されている。`get_stack.py` を同じ引数で実行し直して
`target.json` を上書きしてから、この手順をやり直す（資料の対象 SHA と解説する差分をそろえるため）。上書きするときは、
段階 0 でメインが追記した `behavior_mode`・`behavior_skip_reason`・`code_structure_review` を元の値のまま残す。

手元に無ければ、単体の PR は `gh pr diff <N> > <work>/diff.patch`、stack は
`gh api repos/<owner>/<repo>/compare/<diff_base>...<top_head_sha> -H "Accept: application/vnd.github.diff"` を使う。
`shas.json` の `base_sha` は `gh api repos/<owner>/<repo>/compare/<diff_base>...<top_head_sha> --jq .merge_base_commit.sha`、
`head_sha` は `top_head_sha` にする。

## 3. コード解説の候補を点数付けする

前回の結果が混ざらないよう、`code_structure_review` の値によらず先に `rm -rf <work>/code-structure-review` で消す。`target.json` の `code_structure_review` が
false ならここで終える（消さないと、前回の `code-structure-review.json` を `render_brief.py` が読んで章が残る）。true なら、pr-code-structure-review の段階 2 が
読む材料を `<work>/code-structure-review/` に置く。

- `threads.json`: `target.json` の `prs` の各 PR について、`<skill>/../pr-code-structure-review/references/collect.md` の 2. と同じ問い合わせで
  レビュースレッドを取り、配列をつなげて 1 つにする（`jq -s 'add'`）
- `shas.json`: `<work>/shas.json` の値に `"dirty": false` を足したもの
- `candidates.json`: 次のコマンドで作る

  ```bash
  python3 <skill>/../pr-code-structure-review/scripts/score_hunks.py --repo <リポジトリのルート> --hunks <work>/hunks.json \
    --threads <work>/code-structure-review/threads.json --rev-range <base_sha>..<head_sha> \
    --out <work>/code-structure-review/candidates.json --index > <work>/code-structure-review/candidates.txt
  ```

- `target.json`: `{"kind": "pr", "repo_root": "<リポジトリのルート>", "repo": "<owner/name>", "label": "#<最上位の PR 番号>",
  "pr": <最上位の PR 番号>, "files": [], "ranged": false, "comment": null, "doc": null, "max": 3, "verify": true,
  "mode": "auto", "selected": [<candidates.json の上位 3 件の id>]}`。候補が無ければ `selected` は `[]`

## 4. 関連するチケットを取る

前に作った資料のチケットが残らないよう、先に `rm -rf <work>/ticket.json <work>/ticket-images` で消す。そのうえで `<skill>/references/ticket.md` に従い、
PR に紐づくチケット（Linear・Notion・Jira・GitHub Issue など）を探す。見つかって中身が取れれば `ticket.json` に書く。
見つからなければ何もしない。

## 5. 引き継ぎメモを書く

変更した画面・API・ジョブから呼ばれる差分外の既存処理（query hook・既存クライアント・stack 内の他 PR を含む）も辿り、API 呼び出し候補（`fetch`・`mutation`・生成クライアント・HTTP メソッド・query hook）を機械検索し、呼び出し箇所を読み直して `<work>/api_calls.json` に配列で保存する。
書式: `[{"path": "web/foo.ts", "lines": "20-25", "call": "client.addresses.create", "endpoint": "POST /addresses"}]`。
該当なしでも `[]` を保存する。単なる変数名などは除き、未解決の呼び出しは候補として残す。notes にも `api_calls` の見出しを作り、候補・関連する既存処理を渡す。
この一覧は ER 図の必須判定にも使われるため、最上位 PR だけに絞らず stack 全体を確認する。

`<work>/notes.md` に、段階 2 がコードを読む場所を絞れるよう、事実だけを箇条書きで書く。推測は「推測」と書く。

```markdown
# 目的・背景

- PR 本文・関連 issue・チケットに書かれた目的、受け入れ条件（引用は短く）

# 議論になっている点

- レビューコメントで出ている論点（誰が・何を）

# 変更のエントリポイント

- 画面・API・ジョブなど、変更が始まる場所と、そのファイル

# 関係する画面

- 変更が関わる画面の名前・URL（ルーティングの定義のファイルと行）・その画面のファイル

# 関係するテーブル

- 関係する画面に出るデータのテーブル・リレーション（モデル・スキーマ定義のファイル）
  - 今回関係する表示部分を起点に、画面の項目 → API・取得処理 → テーブル・カラム・中間テーブルをたどり、根拠のファイルと行を集める。
    DB 自体に変更がなくても調べる。段階 2 が Mermaid で base 側の ER 図を作れるよう、対象画面と参照する revision を notes に明記する。

# 変更前のコードで読むべき場所

- 前提（今の機能）を説明するのに読むべき base 側のファイルと関数（なぜ読むか 1 行）

# スキーマ・API・設定の変更

- migration、API の入出力、設定値、feature flag、権限の変更（無ければ「なし」）

# 動かし方

- アプリの起動コマンド・ポート（README・package.json の scripts・mise の task から）、必要な設定・データ

# 規約

- CLAUDE.md・AGENTS.md・docs のうち、変更箇所に関係するもの（ファイル名と要点）
```

## 終わり方

最後に 1 行だけ返す: `files=<数> hunks=<数> lines=<追加+削除> candidates=<数>`。
