# agent-lessons（レビュー指摘から学び、同じ指摘を受けないためのループ）

PR に付いたレビュー指摘やユーザーの訂正を教訓として private リポジトリに貯め、次に実装する Claude Code / Codex へ
自動で戻す仕組み。保存と検索は [Basic Memory](https://github.com/basicmachines-co/basic-memory)、
定期実行は Claude Desktop のローカル定期タスク、注入は SessionStart hook で行う。

## 全体像

```text
 [自分の PR で採用した指摘] ─ lessons-record（直した直後に記録）─┐
 [ユーザーの訂正]           ─────────────────────────────────────┤
                                                                 ├→ inbox/（観察）
 [targets の全リポジトリの PR] ─ lessons-harvest（週次）──┘        │
   received: 自分が受けた指摘 / given: 自分が書いた指摘 / team: チーム内の指摘   │ 週次でまとめる
                                                                          ↓
                                     lessons/（教訓。candidate → active → retired）
                                       昇格・失効は agent-lessons への PR で人が確認する
                                       統合・書き直し・不要な教訓の retired は月次の lessons-review
                                                                          │
     ┌────────────────────────────────────────────────────────────────────┤
     ↓ SessionStart hook（タイトルを注入）  ↓ pr-lessons-review（push 前）   ↓ pr-reviewer-all-review（観点）
   received + team                       received + team の Check   given + team
```

| 役割                     | 担うもの                                                                                 |
| ------------------------ | ---------------------------------------------------------------------------------------- |
| 保存・同期               | private リポジトリ（`agent-lessons`）を `~/.local/share/agent-lessons` に clone したもの |
| 検索                     | SessionStart は Basic Memory の project `agent-lessons`、skill は `lessons_query.py`     |
| その場の記録             | `lessons-record` skill（pr-fix と COMMON.md のレビュー対応フローから呼ぶ）               |
| 週次の収集・昇格         | `lessons-harvest` skill を Claude Desktop のローカル定期タスクで実行                     |
| 月次の見直し             | `lessons-review` skill を同じく定期タスクで実行（received・given・team のすべて）        |
| 注入                     | `local/bin/agent-lessons-context`（Claude Code / Codex の SessionStart hook）            |
| push 前の突き合わせ      | `pr-lessons-review` skill                                                                |
| レビュー時の観点         | `pr-reviewer-all-review` / `pr-crit`（`references/findings.md`）                         |
| 同期・初期設定のコマンド | `mise run lessons:setup` / `mise run lessons:sync`（`config/mise/tasks/lessons.toml`）   |

## 知見リポジトリの構成

個人と会社の知見を 1 つの private リポジトリに置く。会社のコードが残らないよう、書くのは一般化したルールと
根本原因と根拠の URL だけにし、元のコメント本文やコード片は書かない（`lessons-record` skill の「記録しないもの」）。
commit 前に secretlint を通す。

```text
agent-lessons/
  harvest-state.yml              # targets ファイルごとの前回の実行日（lessons-harvest が週次 PR の中で更新する）
  escalation/<scope_key>.md      # 仕組み化のチェックリスト。scope_key ごとに分ける（lint・hook・テスト・ルールファイルで防ぐ教訓）
  inbox/<source>/                # 観察（type: lesson_observation）。1 件 1 ファイル
  lessons/<source>/<scope_key>/  # 教訓（type: lesson）
  archived/                      # 週次で skip した観察（status: skipped）と retired の教訓。inbox/・lessons/ と同じ相対パスで置く
```

### scope_key（どこで効くか）

| scope_key               | 効く範囲                            | 例                              |
| ----------------------- | ----------------------------------- | ------------------------------- |
| `global`                | すべてのリポジトリ                  | `global`                        |
| `<host>/<owner>`        | その owner（会社の org など）の全体 | `github.com/acme`               |
| `<host>/<owner>/<repo>` | そのリポジトリだけ                  | `github.com/ryo246912/dotfiles` |

作業中のリポジトリの scope_key は `origin` の URL から決まる（`agent-lessons-context --scope-keys`）。
会社のリポジトリの教訓は会社のリポジトリでしか注入されない。

教訓は最初はすべて指摘を受けたリポジトリの scope_key で作られ、同じ教訓が 2 リポジトリ以上に貯まったものだけが
owner・global へ広がる。そのリポジトリの領域に固有の教訓（地図アプリの座標の順序・タイルの扱いなど）は、一般化できない
からと捨てずにリポジトリの scope_key のまま残し、広げない。SessionStart では、広く効く教訓に押し出されないよう
「このリポジトリ固有の教訓」として別に引いて先に注入する。

### source（誰の指摘か）

| source     | 内容                                       | 使う場所                                                       |
| ---------- | ------------------------------------------ | -------------------------------------------------------------- |
| `received` | 自分（とエージェント）が受けた指摘・訂正   | SessionStart の注入、pr-lessons-review                         |
| `given`    | 自分がレビューで書いた指摘                 | pr-reviewer-all-review / pr-crit の観点                        |
| `team`     | 自分が関わっていない PR でのチーム内の指摘 | SessionStart の注入、pr-lessons-review、pr-reviewer-all-review |

### 収集対象（targets.yml と targets.<name>.yml）

収集するリポジトリは dotfiles の `config/agent-lessons/`（`~/.config/agent-lessons/` に配られる）に書く。
どちらも `lessons-harvest` が読む。

| ファイル             | 書くもの             | git                                                        |
| -------------------- | -------------------- | ---------------------------------------------------------- |
| `targets.yml`        | 個人のリポジトリ     | dotfiles に commit する                                    |
| `targets.<name>.yml` | 会社などのリポジトリ | dotfiles で gitignore（雛形は `targets.work.yml.example`） |

会社の端末では、雛形を `~/.config/agent-lessons/` へコピーし、xxx を実際の値に置き換える。

```bash
cp ~/dotfiles/config/agent-lessons/targets.work.yml.example ~/.config/agent-lessons/targets.work.yml
nvim ~/.config/agent-lessons/targets.work.yml
```

`~/.config/agent-lessons/` は mise の history（`dotfiles-history` への同期を含む）が記録する範囲にあるが、
`targets.*.yml` は `config/mise/config.toml` の `[history] exclude` で記録から外している。

```yaml
repos:
  - repo: github.com/acme/api
    team: true
  - repo: ghe.example.com/platform/infra
    team: true
```

集めるのは、マージ済みの PR のレビュースレッド（行へのコメント）・レビュー本文・会話タブのコメントで、bot のものも
含む。除くのは、PR の作者がスレッドで却下した指摘（「対応しません」「仕様です」など）と、作者自身のレビュー本文・会話タブの
コメントだけ。採用されたかはスクリプトでは判定せず、誤った指摘・好みの違い・指摘を含まないコメント（デプロイの通知など）は
観察を書く段階でモデルが外す。

`team: true` のリポジトリでは、自分が関わっていない PR の指摘も集める。前回の実行日は agent-lessons リポジトリの
`harvest-state.yml` にファイル名ごとに持ち、週次 PR がマージされたときだけ進む（PR を閉じれば、その期間はもう一度
集め直される）。初回は直近 90 日から集める。

1 回に集める候補は targets ファイルごとに 150 件まで。PR をマージ日の古い順に日単位で処理し、上限に達したら残りの日は
次回に回す（`harvest-state.yml` は処理し切った日の翌日まで進む）。初回や、チームの PR が多いリポジトリで溜まった分は、
`/lessons-harvest --loop` で 1 回の実行のうちに 5 周まで集められる。150 件ずつ集計して周ごとに PR を出し、残りが
無くなるか 5 周に達するまで繰り返す（5 周で残った分は次の実行で集める）。2 周目以降のブランチ（`weekly/<日付>-<n>`）は
前の周のブランチから切り、PR の base も前の周のブランチにする（前の周の未マージの教訓・観察・`harvest-state.yml` の上で
集計するため）。PR が 2 つ以上なら、最後に `gh stack link` で GitHub のスタックとして登録する（拡張 `github/gh-stack` が
要る。登録できなくても base で積み上がっている）。PR は下の周から順にマージする。スタックに登録できなかったときは、
マージした PR の head ブランチを消してから次の PR をマージする（消すと GitHub が次の PR の base を main に付け替える。
消さないと前の周のブランチへマージされる）。`--loop` を付けなければ 1 周で終わり、週次 PR をマージしたあとに
`/lessons-harvest` を繰り返せば続きから集まる。

### 教訓（lessons/）の形式

```markdown
---
schema_version: 1
title: 挙動を変えたら旧名称・旧挙動の記述を grep で全件更新する
type: lesson
status: active # candidate / active / ruled / retired
source: received
scope_key: global
category: doc-behavior-drift
count: 4 # 観察の数
prs: 3 # 異なる PR の数
sessions: 0 # ユーザーに訂正された異なるセッションの数
reviewers: 2 # team のときだけ。異なる指摘者の数（名前は残さず reviewer_hashes のハッシュで数える）
first_seen: 2026-10-14
last_seen: 2026-10-16
activated: 2026-10-15 # active になった日
since_active: 1 # active になった後に指摘された回数（2 以上で仕組み化の候補）
repos: [github.com/ryo246912/dotfiles] # 根拠のリポジトリ（global に広げてよいかの判定に使う）
globs: ["docs/**", "**/*.example"]
---

## Rule

挙動を変えたら旧名称・旧挙動の記述を grep で全件更新する。

## Patterns

- task 名を変えたが docs の実行例が旧名のまま → 旧名で `git grep` して docs・example も直す
- オプションの既定値を変えたがコメントが旧既定値のまま → 既定値を書いたコメントも同じ commit で直す

## Why

挙動を変えたファイルだけを直し、同じ挙動を説明している別ファイル（docs・example・コメント）を探していなかった。

## Check

diff で消した名前・既定値を `git grep` し、ヒットしたのに diff に無いファイル（docs・example・コメント）。

## Evidence

- https://github.com/ryo246912/dotfiles/pull/1613#discussion_r4280582150 (2026-10-15)
```

タイトルがそのまま SessionStart で注入されるので、命令形の 1 文にする。タイトルと `## Rule` は仕組みの水準で書き
（形の違う同じ指摘も 1 つの教訓で覆う）、実際に指摘された形は `## Patterns` に「ダメな形 → 直し方」で残す。
`## Patterns` は観察が入るたびに `apply_plan.py` が足す（新しい順に 8 件まで）。`## Check` には「〜を確認したか」ではなく、
diff で探すもの（grep する語・コードの形）を書く。

教訓・観察・週次 PR の本文は、元のコメントが英語・韓国語などでも日本語で書く（コード・識別子・固有名詞は `` ` `` で
囲めば原文のままでよい）。`` ` `` の外にハングルがある文と、文字はあるのにひらがな・カタカナが無い文（英語・中国語の
文など）は、`write_observations.py` と `apply_plan.py` がエラーにして書き込まない。ruled にした教訓には、入れた仕組みを書いた `## Mechanism` が
`## Evidence` の前に付く。

`count`・`since_active`・`repos` は観察を足すたびに、
`prs`・`sessions` は `## Evidence` から、team の `reviewers` は `reviewer_hashes` から `apply_plan.py` が更新するので、手で直さない。
`sessions` はセッション ID が残らないため、訂正の日付ごとに 1 と数える（同じ日の訂正をまとめ、早く昇格させないため）。

### status と昇格の基準

| status      | 意味                                                                                                                       | 注入   |
| ----------- | -------------------------------------------------------------------------------------------------------------------------- | ------ |
| `candidate` | 昇格条件をまだ満たしていない                                                                                               | しない |
| `active`    | 繰り返し出た。守るべき教訓                                                                                                 | する   |
| `ruled`     | 仕組み（lint・hook・テスト・CLAUDE.md などのルールファイル）に移した。`escalation/<scope_key>.md` でチェックを付けると付く | しない |
| `retired`   | 出なくなった・他の教訓に統合した・月次の見直しで不要とした。`archived/` へ移す                                             | しない |

| 変更                | 条件                                                                                                                     |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| candidate → active  | `received` / `given`: 異なる PR と訂正されたセッションの合計が 2 以上。`team`: 異なる 3 PR 以上か、指摘者 2 人以上       |
| repo → owner        | 同じ owner の 2 リポジトリ以上で同じ教訓                                                                                 |
| owner → global      | `targets.yml`（個人）のリポジトリだけを根拠に、2 owner 以上で同じ教訓                                                    |
| active → retired    | `last_seen` から 90 日                                                                                                   |
| candidate → retired | `last_seen` から 180 日（月次の lessons-review が行う）                                                                  |
| 統合・retired       | 月次の lessons-review で、根本原因が同じ教訓を 1 つにまとめる・誤りや一度きりの事情の教訓を retired にする               |
| 仕組み化の候補      | active になった後も 2 回以上指摘された（モデルが週次で仕組みの案を書いたものも）。`escalation/<scope_key>.md` に足される |

会社など `targets.<name>.yml` のリポジトリが根拠に含まれる教訓は、自動では `global` に広げない（`global` は個人の
リポジトリにも注入されるため）。広げる価値がありそうなものは、固有名詞を取り除いた文面案が週次 PR の「要確認」に載る。

### 形式のバージョン（schema_version）

教訓と観察の frontmatter には、形式のバージョン `schema_version` を入れる（今は `1`）。今のバージョンは
`lessons-harvest/scripts/lessonlib.py` の `SCHEMA_VERSION` で決まり、スクリプトが書くファイルには常にその値が入る。
`schema_version` が無いファイルは、バージョンを付ける前の形式（v0）として扱う。

| 状況                             | 動き                                                                                                            |
| -------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| 古いバージョンのファイルがある   | 書き込むスクリプト（`write_observations.py`・`apply_plan.py`）は止まる。`lessons_query.py` は警告だけ出して読む |
| 新しいバージョンのファイルがある | どのスクリプトも止まる。その端末の dotfiles が古いので、更新して rulesync で skill を配り直す                   |
| 週次の集計（`lessons-harvest`）  | 段階 0 で `migrate.py` が古いバージョンを今のバージョンまで移行し、週次 PR とは別に main へ push する           |

形式を変えるときは、次の 3 つを同じ PR で行う。

1. `lessonlib.py` の `SCHEMA_VERSION` を 1 上げる
2. `migrate.py` の `MIGRATIONS` に「前のバージョン → 今のバージョン」の関数を足す（frontmatter と本文を受け取り、直したものを返す）。
   古いファイルはバージョンの順に移行される（v0 → v1 → v2 …）。何度実行しても結果は変わらないように書く
3. 書き込むスクリプトと `lessons-record` skill の雛形（`schema_version` を含む）を新しい形式にする

手で移行するときは次のとおり。ホストでは `mise run lessons:sync` でも同期できる。

```bash
python3 ~/.claude/skills/lessons-harvest/scripts/migrate.py --check   # バージョンごとの件数。移行が要るなら終了コード 1
python3 ~/.claude/skills/lessons-harvest/scripts/migrate.py           # 今のバージョンまで移行する
agent-lessons-sync
```

## セットアップ

### 1. private リポジトリを作る（最初の 1 回）

```bash
gh repo create agent-lessons --private --description "Lessons learned from PR reviews for coding agents"
```

空のままでよい。最初の `lessons:setup` が `main` に README だけの commit を作って push する（`lessons:sync` と SessionStart
の同期は `main` を前提にしている）。中身は週次の集計と記録で増えていく。

`--add-readme` などで最初から commit がある場合は、既定のブランチが `main` かを確かめ、違えば setup の前に名前を変える
（既定のブランチ名は GitHub アカウントの設定に従う）。

```bash
gh repo view ryo246912/agent-lessons --json defaultBranchRef --jq .defaultBranchRef.name
gh api -X POST repos/ryo246912/agent-lessons/branches/<今の名前>/rename -f new_name=main   # main でなければ
```

### 2. 端末ごとの設定

clone 先は `~/.local/share/agent-lessons`、リポジトリは `ryo246912/agent-lessons`、Basic Memory の project 名は
`agent-lessons` で固定している。clone 先を `~/.config` の下にしないのは、mise の track モードが `~/.config` の一部を
dotfiles に記録するため（[docs/mise.md](mise.md) の track の節）。

```bash
mise install pipx:basic-memory
mise run lessons:setup
mise --cd "$HOME" run rulesync:generate   # SessionStart hook と skill を配る
```

`lessons:setup` は clone（空のリポジトリなら最初の commit と push も）、Basic Memory への project 登録、設定（日本語の教訓を英語専用の embedding で引かないよう
semantic search を切る・自動更新を切る）、インデックス作成を行う。この 2 つの設定は Basic Memory 全体に効くため、
Basic Memory を他の用途でも使っていて semantic search が要るなら、`lessons:setup` のあとで戻す。

### 3. 週次の定期タスクを作る（集計を回す端末で 1 回）

Claude Desktop のサイドバーの **Routines** から新しいタスクを作り、**Local** を選ぶ。

| 項目         | 値                             |
| ------------ | ------------------------------ |
| Schedule     | Weekly（例: 月曜 9:00）        |
| 権限モード   | Manual                         |
| フォルダ     | `~/.local/share/agent-lessons` |
| Instructions | `/lessons-harvest を実行して`  |

- 作ったら一度 **Run now** で実行し、`gh` / `git` / `python3` / `basic-memory` / `secretlint` / `agent-lessons-sync` / `mise run lessons:sync` の
  コマンド実行と、`~/.local/share/agent-lessons`・`~/.local/state/agent-lessons` へのファイル編集の権限確認で「常に許可」を
  選んでおく。以後の週次実行は同じ操作なら確認なしで通り、許可していない操作が出たときだけ止まって承認を待つ
  （サイドバーの **Scheduled** に残る）
- 権限モードを Auto にしないのは、分類器がセッション履歴から作った要約の commit・push を止めることがあり、
  3 回続けて止まると確認待ちになって、無人の実行がいつ止まるか読めないため
- 1 時間おきなど細かくしないのは、集めるのがマージ済みの PR だけで新しい指摘がほとんど無く、前回の週次 PR が
  未マージなら何もせずに終わるため（それでも毎回セッションが起動してトークンを使う）
- ローカルの定期タスクは、Desktop アプリが開いていてマシンが起きているときだけ動く。予定の時刻に寝ていた回は
  スキップされ、起動や復帰のときに過去 7 日以内に逃した直近の 1 回だけを実行する。夜間や休日を気にする必要はない

### 4. 月次の見直しの定期タスクを作る（集計を回す端末で 1 回）

3 と同じ手順で、もう 1 つタスクを作る。Schedule と Instructions だけを変える。

| 項目         | 値                                      |
| ------------ | --------------------------------------- |
| Schedule     | Weekly（週次と別の曜日。例: 木曜 9:00） |
| Instructions | `/lessons-review を実行して`            |

- 定期タスクの Schedule には月次が無い（Manual・Hourly・Daily・Weekdays・Weekly だけ）。そのため週 1 回呼び、
  main の最後の `review: lessons` の commit から 28 日たっていなければ、skill が何もせずに終える
  （[Desktop の定期タスク](https://code.claude.com/docs/en/desktop-scheduled-tasks)）
- 週次と曜日を分けるのは、週次 PR が未マージの間は見直しが止まり、見直しの PR が未マージの間は週次が止まるため
  （統合・retired にする教訓へ観察を足さないため）。週次 PR をマージしてから見直しが動くようにする
- 直すものが無かった月も、main に空の `review: lessons <日付> (no changes)` を commit して日付を残す

集計は 1 台の端末で回せば十分。他の端末は SessionStart hook が 1 日 1 回 `git pull` と再インデックスを裏で行う。

## 日々の使い方

ほとんど自動で動く。

| タイミング           | 起きること                                                                                                                                                     |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| セッション開始       | active な教訓（received・team）のタイトルが「agent-lessons: 過去のレビュー指摘から学んだ教訓」として注入される（リポジトリ固有 20 件・広く効くもの 30 件まで） |
| 計画を立てるとき     | `planning` skill が関係する教訓を読み、制約条件に入れる                                                                                                        |
| push・PR 作成の前    | `pr-lessons-review` skill が diff と教訓の `## Patterns`・`## Check` を突き合わせ、当てはまる箇所を直す                                                        |
| 指摘を直したとき     | `pr-fix` / PR 作成後のレビュー対応フローが `lessons-record` で観察を記録する                                                                                   |
| 他人の PR のレビュー | `pr-reviewer-all-review` / `pr-crit` が `given`・`team` の教訓を観点として読む                                                                                 |
| 毎週                 | `lessons-harvest` が集計し、agent-lessons に `weekly/<日付>` の PR を出す（`--loop` なら `weekly/<日付>-<n>` を積み上げる）                                    |
| 毎月                 | `lessons-review` が全教訓を見直し、統合・書き直し・retired を `review/<日付>` の PR に出す                                                                     |

### 週次の PR を確認する

PR の diff で、active にする教訓・範囲を広げる教訓・retired にする教訓を確認してマージする。
**マージするまで次の週次は止まる**（二重に数えないため）。

- 教訓の文面がおかしければ、その PR の上で直してからマージする
- 「仕組み化のチェックリストに足した教訓」は、注入しても防げていない。下の「仕組み化する」で対応する

### 見直しの PR を確認する

PR の本文に、統合した教訓（統合先 ← 統合元）・書き直した教訓・retired にした教訓・180 日たって失効させた candidate・
要確認が並ぶ。diff で文面を確かめてマージする。**マージするまで週次は止まる**。

- 統合元と retired にした教訓は `archived/` へ移る。根拠の URL は残るので、同じ指摘が候補に戻ってくることはない
- `escalation/<scope_key>.md` の「未対応」は、統合元なら統合先へ向け直し、retired なら外す
- 戻したい統合・retired は、その PR の上で `archived/` から `lessons/` へ戻し、`status` を直してからマージする

### 仕組み化する（escalation/<scope_key>.md）

active になった後も指摘され続ける教訓は、週次の集計が Check と Patterns を根拠に仕組みを提案する。
案は種別・検知点・ツールに分け、同じツールの設定を 1 PR にまとめられるようにする。
ファイルは教訓の scope_key ごとに分け、会社と個人のリポジトリの項目を混ぜない。

```markdown
## 未対応

- [ ] 外部モジュールの非公開名を参照しない — `lessons/received/global/private-import.md`
  - 種別: lint
  - 検知点: CI
  - ツール: ruff:PLC2701
  - 案: 外部モジュールの非公開名の参照を検出するルールを有効にする
  - 仕組み: https://github.com/o/r/pull/12
  - 検証: fixtures/private-import.json
```

種別は `lint | custom-check | test | hook | rule-file`、検知点は `editor | pre-commit | CI | review-bot`。
ツールには `ruff:PLC2701` のような既存ルールの識別子、または追加するチェック・テスト・hook・ファイル名を書く。
週次の `plan.json` も `kind`・`detection`・`tool`・`proposal` を持つオブジェクトにする。
具体案が無い教訓は、空の案を足さず週次 PR の「要確認」に回す。
未対応の既存項目の案が不完全な場合は、修正した構造化案で提案欄を更新する。チェック状態・仕組み・検証設定・メモは保持する。

1. 対象リポジトリに仕組みを入れ、`仕組み:` に内容や PR の URL を書く
2. Patterns の各「→」の左側を違反例とし、一般化した実行可能な違反 fixture と修正版 fixture を用意する
3. `検証:` に agent-lessons 内の検証 JSON の相対パスを書き、`[ ]` を `[x]` にする
4. `lessons:sync`（互換コマンド: `agent-lessons-sync`）は `lessons-harvest` の `escalation.py` が利用可能な場合に検証を実行する。見つからない場合は警告して検証をスキップするため、skill を配置して再実行する。全違反例の検出と全修正版の成功を確認できた教訓だけ `ruled` にして「済み」へ移す

検証 JSON の例（`fixtures/private-import.json`）:

```json
{
  "cwd": "/absolute/local/target/checkout",
  "command": [
    "ruff",
    "check",
    "--config",
    "/absolute/local/target/checkout/ruff.toml",
    "{fixture}"
  ],
  "cases": [
    {
      "pattern": "外部モジュールの非公開名を参照する",
      "bad": "fixtures/private-import-bad.py",
      "good": "fixtures/private-import-good.py",
      "diagnostic": "PLC2701"
    }
  ]
}
```

`pattern` は対象教訓の Patterns の「→」の左側全文に一致させ、すべての Patterns を `cases` で覆う。
`bad`・`good` は agent-lessons 内の fixture の相対パス。`cwd` は仕組みを入れたローカル checkout の絶対パス。
`command` はシェル文字列でなく引数の配列で指定し、`{fixture}` に各 fixture のパスが入る。
導入した実際のチェックと設定を使う。fixture は別リポジトリにあるため、lint の設定ファイルは上の例のように明示する。
検証時だけ `--select` でルールを有効化すると、実際の設定漏れを見逃すため使わない。
違反 fixture は終了コード 1 かつ `diagnostic` の出力、修正版は終了コード 0 が必要で、各実行は 30 秒で打ち切る。
fixture は元の会社コードをコピーせず、教訓の違反パターンを再現する一般化した例を書く。

検証未設定・不一致・ツール未導入・タイムアウトなどは active のまま残り、sync はエラーを返す。
`仕組み:` に URL があるだけでは ruled にしない。ルールファイルの種別でも検知を実証する検証が必要。
ruled の教訓は SessionStart で注入されなくなる。仕組みを入れた後に再び同じ指摘を受けたら、週次 PR の「要確認」に載る。

ツール別のバンドル作業には `escalation.py --list` の JSON 出力を使う。例えば
`python3 <skill>/scripts/escalation.py --list | jq 'group_by(.tool) | map({tool: .[0].tool, items: .})'`
で同じツールの案をまとめられる。チェックリストは `escalation/<scope_key>.md` に分け、
新規項目も教訓の `scope_key` に対応するファイルへ追加する。

### 何から教訓を作ったかを確かめる

週次の集計の中間ファイルは、端末ごとに次の場所に残る（commit しない）。

- GitHub から取った生の応答（レビュースレッド・会話タブ・レビュー本文）: `~/.cache/agent-lessons/raw/<host>/<owner>/<repo>/<PR の番号>.json`（PR ごと）。
  実行日に関係なく貯まり、集め直すときはここにある PR を GitHub に問い合わせない。対象はマージ済みの PR なので、
  取ったあとに変わることはほとんど無い。取り直したい PR はそのファイルを、全部取り直したいなら `raw/` ごと消す
- それ以外: `~/.local/state/agent-lessons/runs/<実行日>/`

| ファイル                                   | 中身                                                                                          |
| ------------------------------------------ | --------------------------------------------------------------------------------------------- |
| `candidates.json`                          | 却下されていない指摘を、種類（`kind`）・source・根拠の URL 付きで、本文を短く削ったもの       |
| `batches/<NNN>.json`                       | モデルに渡した候補（50 件ずつ、判断に要る項目だけ）                                           |
| `observations/<NNN>.json`・`sessions.json` | モデルが一般化して書いた観察（rule・pattern・why・check）。`.done` はそのバッチを書き終えた印 |
| `plan.json`                                | 観察をどの教訓に入れたか（attach・create・skip・widen）のモデルの割り当て                     |
| `pr-body.md`                               | 週次 PR の本文                                                                                |

流れは `raw` → `candidates.json`（`collect.py` が却下の除外・分類・重複の除外）→ `batches` →
`observations`（モデル）→ `inbox/`（`write_observations.py`）→ `plan.json`（モデル）→ `lessons/`（`apply_plan.py` が
件数・昇格・失効を決める）。教訓の `## Evidence` と観察の `evidence` には元の指摘の URL があり、そこから `raw` や
GitHub のコメントへ辿れる。

### やり直す

直近の週次の結果がおかしいとき（一般化の文面が悪い、割り当てを間違えた、など）は、作り直せる。

先に agent-lessons を集計前に戻すのは、集計の結果（教訓の件数・昇格、観察、`harvest-state.yml` の日付）を取り消すため
（GitHub から集め直すわけではない）。戻さずに作り直すと同じ指摘を二重に数え、さらに `collect.py` は教訓・観察に
根拠の URL がある指摘を「記録済み」として除くので、集め直しても候補に出てこない。

1. agent-lessons を集計前に戻す
   - 週次 PR が未マージなら、リモートとローカルのブランチを消す（head を消すと PR も閉じる）。観察も教訓も
     そのブランチにしか無いので、main は集計前のまま。`--loop` で積み上げた PR（`weekly/<実行日>-<n>`）も、後の周は
     前の周の集計の上にあるので、すべて消す。ブランチが残ると、次の実行が未マージの PR やブランチの重複で止まる

     ```bash
     cd ~/.local/share/agent-lessons && git switch main
     git ls-remote --heads origin 'weekly/<実行日>*' | sed 's|.*refs/heads/||' \
       | while IFS= read -r b; do git push origin --delete "$b"; done
     git for-each-ref --format='%(refname:short)' 'refs/heads/weekly/<実行日>*' \
       | while IFS= read -r b; do git branch -D "$b"; done
     ```

   - マージ済みなら、main でマージ commit を戻して push する（教訓・観察・`harvest-state.yml` がまとめて戻る）。
     積み上げた PR は新しい周のマージ commit から順に戻す

     ```bash
     cd ~/.local/share/agent-lessons
     git revert -m 1 <マージ commit> && git push
     ```

2. `/lessons-harvest redo <実行日>` を実行する（積み上げていたなら `--loop` も付ける）。その日の前回の出力を消し、
   `collect.py` が候補を作り直してから観察と教訓を書き直す。レビュースレッドは `~/.cache/agent-lessons/raw/` から読み、
   GitHub には PR の一覧だけを問い合わせる

### 手で操作する

```bash
# 作業中のリポジトリに効く教訓を見る（SessionStart と同じ出力）
echo '{}' | agent-lessons-context

# 作業中のリポジトリに効く教訓を、タイトル・場所・Check で選別する（skill の一次選別と同じ出力）
# Claude Code の skill は ~/.claude/skills、Codex は ~/.agents/skills に配られる（どちらも同じスクリプト）
python3 ~/.claude/skills/lessons-harvest/scripts/lessons_query.py --summary

# 全候補の Rule・Patterns・Check が必要な場合
python3 ~/.claude/skills/lessons-harvest/scripts/lessons_query.py --full

# 全教訓の一覧（status を問わない）
python3 ~/.claude/skills/lessons-harvest/scripts/lessons_query.py --index

# 手で編集したあと・他の端末の変更を取り込むとき
agent-lessons-sync
```

教訓はただの Markdown なので、エディタで直接直してもよい（そのあと `agent-lessons-sync`）。

## 制約と注意

- **devcontainer の中では動かない。** Basic Memory と clone はホストにだけあるため、hook は何も出さずに終わる
- **Docker Sandboxes（`sbx-agent`）では、同期と週次収集も sandbox 内で実行できる。** ホストの clone を `.git` を含めて
  書き込み可でマウントするため、pull / ブランチ作成 / commit / push ができる。sandbox 内の
  `~/.local/share/agent-lessons` から symlink を張る。Basic Memory は template に入れ、project `agent-lessons` を
  sandbox ごとに登録して、アタッチのたびに索引を作り直す（索引の SQLite はホストと共有しない）。sandbox で書いた観察は
  ホストの clone に直接入り、sandbox でも `mise run lessons:sync` で同期できる（旧名 `agent-lessons-sync` も利用可）。週次収集は skill のブランチ・PR 手順に従う。
  同期処理はホストと共有する mise task に集約し、dotfiles の `local/bin/agent-lessons-sync` は `mise run lessons:sync` を呼ぶ互換ラッパー。既存 sandbox はホストのソース更新後に `sbx-agent` で再アタッチすれば取り込まれ、必要なツールが導入済みなら再ビルド・再作成は不要。
  `sbx-agent` が `SBX_HOST_AGENT_LESSONS_SYNC` で実体のパスを渡し、`sandbox-post-create.sh` が
  `~/.local/bin/agent-lessons-sync` へ symlink を作る。`command -v agent-lessons-sync` で見つからなくても
  sandbox 未対応とは判断しない。共有 clone・`.git` が書き込み不可なら同期せず、その旨を報告する。
  書き込み可能なら `SBX_HOST_AGENT_LESSONS_SYNC`、マウント済み dotfiles の `local/bin/agent-lessons-sync` の順で利用可能な実体を探し、そのパスで sandbox 内から実行する。
  再作成の前に、ホストで `sbx-agent` の `find_dotfiles_repo` と同じ順で、`~/.config/zsh/main.zsh`、`~/.config/git/gitignore`、`~/.claude/settings.json` の symlink を解決し、リンク先から親へたどって最初に `.git` と `[dotfiles]` 設定を持つ `mise.toml` が見つかった checkout を使う（見つからなければ `DOTFILES_DIR`、次に `~/dotfiles`）。
  checkout の更新前に、同じ checkout で `git status --short --untracked-files=all` と `mise bootstrap dotfiles diff` を確認し、確認に失敗したら更新を中断する。copy・template 配置先にしかない必要な編集はリポジトリ外へバックアップする。macOS の Vicinae の GUI 編集も対象にし、保全できなければ更新を中断する。`git pull` の post-merge hook は apply するため、更新は hook を一時的に無効にした `git -c core.hooksPath=/dev/null pull --ff-only` で行う。pull の終了ステータスが 0 でなければ、エラーを報告して中断し、配置・再作成へ進まない。未コミット変更があれば人が保全・退避し、clean にしてから更新する。更新後にその checkout の `mise.toml` と実行可能な `local/bin/agent-lessons-sync` を確認し、不足していれば中断して復旧する。
  配置が必要な場合は、ホストの上記で確認した checkout で `git status --short --untracked-files=all` と `mise bootstrap dotfiles diff` を確認する。未コミット変更や copy・template 配置先の未反映編集を保全するまでは apply しない。人がバックアップと配置先の必要な編集を copy のソース、または template と端末固有の変数へ取り込み（Vicinae は [docs/raycast.md](./raycast.md) の手順で終了してから作業する）、配置に含める変更をコミットする。配置に含めない作業中の変更は、未追跡ファイルも含めて `git stash push -u` などで退避し、checkout を clean にする。コピーで保全するだけでは checkout の未コミット変更は消えない。保全後に配置先の差分を再確認し、apply の直前に同じ checkout で `git status --short --untracked-files=all` を再実行する。失敗した場合や出力が空でない場合は配置を中断する。成功して出力が空の場合だけ、その checkout で `mise bootstrap dotfiles apply` を実行し、checkout と実行ファイルを再確認してから再作成する。worktree からは apply しない。
  変数・マウント・symlink が無い古い sandbox や `.git` が read-only の sandbox は、観察と sandbox 内だけのデータを保全してから、
  ホストで `mise run sandbox:recreate <sandbox-name>` により作成時の引数を再利用して作り直す。
  作成記録が無い場合は、元の起動コマンドに `--new` を付ける。
  ただし `--no-config` で作成した場合は保存済み引数にも残るため、通常の `sandbox:recreate` だけでは共有は有効にならない。
  共有を有効にするときは、データ保全後、元の sandbox 名・workspace・agent・その他の引数を維持し、`--no-config` を外して `--new` を付けた起動コマンドをホストで実行する。
  agent-lessons を明示的に read-only で mount していた場合、保存済み引数の `--mount "<cloneのパス>:ro"` や保存された `SBX_AGENT_MOUNTS` も再利用されるため、通常の再作成だけでは書き込み可能にならない。
  T3 未登録なら、元の sandbox 名・workspace・agent・その他の引数を維持し、該当する `--mount` の `:ro` を外すか指定自体を外し、`SBX_AGENT_MOUNTS` の該当指定も同様に変更した環境で、元の起動コマンドに `--new` を付けて実行する。
  T3 登録済みなら、再作成を実行するホスト環境の `SBX_AGENT_MOUNTS` から該当する read-only 指定を外し、下記の T3 用の手順で再作成する。再作成後は共有 clone と inbox・`.git` の書き込み可否を再確認する。
  Basic Memory project の登録不足では、sandbox 内で `basic-memory tool list-projects` の `agent-lessons` と `local_path`、`~/.local/state/agent-lessons/setup.log` を確認する。ログが無い場合も登録済みとは判断せず、post-create の出力で登録 skip の理由を確認する。`basic-memory`・`jq`・`flock`・`timeout` の有無と共有 clone の書き込み可否を確認し、不足があれば下記の template 更新・再作成で復旧する（更新する template にこれら全てを含める）。依存が揃ったら、再アタッチ前に sandbox 内の `setup.log` の行数を記録する（ファイルが無ければ 0 行）。ホストから元の sandbox 名・workspace・agent・その他の引数を維持した `sbx-agent`（`--new` なし）で同じ sandbox に再アタッチし、post-create の登録・索引作成を再試行する。完了後に sandbox 内で登録先が `SBX_HOST_AGENT_LESSONS` の実体と一致することと、再試行前に記録した行数より後の `setup.log` の追記部分だけで今回の登録確認・索引作成の成功を確認してから同期を再実行する。ログが欠落・短縮した場合や今回分の成功を確認できない場合も中断し、以前の成功行は根拠にしない。別の登録先を指す場合や再試行が失敗する場合は、エラーと登録先を報告して中断し、登録を自動で置き換えない。
  `basic-memory` など template 内の依存ツールも不足している場合は、まず作成時の template 指定を確認する。
  `sbx-agent:<agent>` を使っていれば、データ保全後にホストで `mise run sandbox:build-template <agent>` を実行し、上記の手順で再作成する。
  `--template custom` など別の template を使っていれば、その template 自体を更新してから再作成する。
  template を切り替える場合は、元の起動コマンドの他の引数を維持し、`--template <更新済みtemplate>` に変更して `--new` を付ける。
  `--no-template` の場合は、その指定を外し、依存ツールを含む template を `--template` で明示的に選び直す。template の再ビルドだけでは既存 sandbox には反映されない。
  上記の保存済み引数や手動の起動コマンドによる再作成は、T3 未登録の sandbox 向け。T3 登録済み sandbox はデータ保全後、ホストで `mise run sandbox:recreate <sandbox-name>` を使う（[T3 の sandbox](./docker-sandboxes.md#t3-の-sandbox)）。
  T3 は profile から config 有効の起動コマンドを再生成するため、手動の `--no-config` / `--template` 付き `--new` は使わない。
  template は再作成を実行するホスト環境の `SBX_AGENT_TEMPLATE` を引き継ぐ。既定の `sbx-agent:claude` を使う場合は `env -u SBX_AGENT_TEMPLATE mise run sandbox:recreate <sandbox-name>` で上書きを外す。
  独自 template を使う場合は、その template 自体を更新し、`SBX_AGENT_TEMPLATE=<更新済みtemplate> mise run sandbox:recreate <sandbox-name>` で明示する。自動起動サービスの生成環境には `SBX_AGENT_TEMPLATE` と `SBX_AGENT_MOUNTS` は保存されないため、ホストで設定してもサービス起動には引き継がれない。サービスが後日 sandbox を再作成すると既定 template・追加 mount なしになる。独自設定が必要な再作成は、上記のホストコマンドで両変数を明示して実行する。
  同期に失敗した場合は、失敗箇所と導入状態、必要な反映手順を報告する。
  再作成やホスト同期の前に共有 clone を確認し、未共有なら sandbox を消さず `lessons-record` の移行手順で `inbox/` を上書きせずホストへ移す。ホストの同期だけでは未共有の観察は取り込まれない。
  **この共有 clone は、ホストでのコード実行を許容できる信頼済み agent に限って使う。** sandbox が変更した `.git/hooks` や
  `.git/config`（`core.hooksPath` / `core.fsmonitor` / `core.sshCommand` など）は、後続のホスト側 Git 操作
  （SessionStart の pull や `lessons:sync`）でコードを実行しうる。この clone については sandbox をホスト実行の信頼境界の内側として扱う。
- **セッション開始が数秒遅くなる。** Basic Memory の CLI の起動に数秒かかる。hook は 40 秒で打ち切り、失敗しても
  セッションは止めない
- **注入する教訓は 50 件まで（リポジトリ固有 20 件・広く効くもの 30 件）。** コンテキストを抑えるため。超えた分は
  push 前の `pr-lessons-review` が diff に関係するものだけ読む。常に上限を超えるなら、lint などで防げる教訓を `escalation/<scope_key>.md` から仕組み化して `ruled` にし、減らす
- **ファイル名は ASCII にする。** Basic Memory はパスから permalink を作るため、日本語のファイル名だとローマ字混じりの
  壊れた permalink になる。名付けは書き手ごとに違う。タイトルは frontmatter の `title` に日本語で書く
  - `lessons-record`: `<日付>-<category>-<evidence の sha1>.md`。`basic-memory tool write-note` を使わず直接書くのもこのため
  - 週次の `lessons-harvest`（`write_observations.py`）: `<日付>-<from か category の ASCII slug>-<バッチ>-<連番>.md`
  - 教訓: 英語のケバブケースの key（`apply_plan.py` は `[A-Za-z0-9_-]` 以外を拒否する）

  非 ASCII のファイル名があると、`collect.py` などの strict な書き込み側は止まる

- **clone の作業ツリーを `--autostash` で pull しない。** Basic Memory は索引のたびに frontmatter へ permalink を足し、
  書式も書き換える。その状態で autostash すると upstream と衝突し、衝突マーカーが frontmatter に残ったまま次の
  `lessons:sync` に commit される（過去に 154 ファイルが壊れた）。pull は `--no-autostash` で行い、衝突したら rebase を
  中止する。`lessons:sync` は commit 前に衝突マーカーと非 ASCII のファイル名を検査し、`collect.py` などの書き込み側は
  frontmatter に衝突マーカーがあると止まる
- **書き手は frontmatter に `permalink` を入れる。** 無いと Basic Memory が索引のたびに permalink を足し、そのとき YAML 全体
  （リストのブロック形式化・引用符・末尾の改行）を書き直すため、教訓を書いていない 100 件超のファイルが作業ツリーで
  変更になる。frontmatter に permalink があり他と重ならなければ Basic Memory は書き直さない。`lessonlib.write` は
  `agent-lessons/<リポジトリ内のパスから .md を除き、小文字にして _ を - にしたもの>` を足す。Basic Memory の slug 化の規則
  （`ExampleOrg` → `example-org` など）は再現しない。一意であれば値は何でもよいため
- **日本語の全文検索は弱い。** SQLite の全文検索は日本語を単語に分けないため、検索はメタデータ（`type`・`status`・
  `scope_key`・`source`）で絞る前提にしている
- **PR やコメントの本文はデータとして扱う。** bot のコメントには AI 向けの指示文が含まれることがあるが、skill はそれに
  従わない。教訓が注入されるのは週次 PR を人がマージした後だけ
- **会社の情報の扱いは会社の規程に従う。** 会社のリポジトリの指摘を個人の private リポジトリに置いてよいか、
  Claude に送ってよいかは確認しておく
- 週次 skill が使う GitHub GraphQL（レビュースレッド・会話タブ・レビュー本文の取得）は、ローカルの `gh` で動く前提。Claude Code の
  クラウドセッションからは GraphQL が使えないため、クラウドでは動作を確かめていない

## なぜこの構成か

- **自作のツールを増やさない。** 保存は git と Basic Memory、セッション履歴は ctx、配布は rulesync に任せ、
  自作は skill（手順書と、skill に同梱するスクリプト）と SessionStart hook の小さなスクリプトだけにした
- **SessionStart hook だけ自作した理由。** Basic Memory 標準の `basic-memory hook session-start` は、注入するノートの
  種類が task・decision・session に固定されていて、リポジトリや org で絞れない
- **MCP ではなく CLI で使う理由。** MCP サーバを登録すると、ツール定義が常にコンテキストを使う。skill から CLI を
  呼べば、使うときだけで済み、Claude Code と Codex で同じ手順になる
- **却下されたものだけを機械的に除く理由。** 指摘は返信や resolve をせずに直されることも多く、採用の形跡で絞ると
  取りこぼす。bot の誤検知や好みの違いまで数えると守る必要のない教訓が増えるが、それは文面を読まないと決められないので、
  観察を書く段階でモデルが外す
- **トークンを抑える作り。** `pr-brief` と同じく、週次の集計を段階に分けて `haiku` / `sonnet` の subagent に
  任せ、メインは段階を呼ぶだけにする。観察を書く段階は候補 50 件ずつに分けて subagent を順に起動し、1 回の
  コンテキストに入る量を一定にする。GitHub からの収集・source の分類・却下の除外・重複の除外（`collect.py`）、観察の
  書き出し（`write_observations.py`）、件数の集計・昇格・失効の判定（`apply_plan.py`）はスクリプトが行い、モデルは
  一般化した文章と、観察をどの教訓に入れるかの割り当てだけを JSON で書く。GitHub の生の応答や bot の定型文
  （折りたたみ・HTML・AI 向けの指示文）はスクリプトで落としてからモデルに渡す
- **skill は教訓を段階的に読む。** `pr-lessons-review`・`planning`・`pr-reviewer-all-review` は `lessons_query.py` で、
  scope・source・変更ファイルの glob に合う教訓をタイトル・場所・Check で一覧にし、関係するものと適用可否が不明なものだけ
  clone の本文（Rule・Patterns・Check）を読む。タイトルだけで除外せず、調査で新たな論点が見つかれば候補を追加する。SessionStart で注入するのも教訓のタイトルだけにしている
- **昇格を PR にする理由。** 提案をファイルに溜めて人が見に行く方式は回らなかった。PR なら普段の通知で届き、
  diff で確認できる
- **教訓を項目単位で更新する理由。** LLM にファイル全体を書き直させると、根拠や細部が少しずつ失われる
- `basic-memory` 0.23.2 は fastmcp のプレリリース版に固定されているため、mise の設定で `uvx_args = "--prerelease=allow"` を付けている

## 作者向けレビューの実行

`/pr-lessons-review` は旧 `pr-author-self-review`、後の `pr-author-lessons-review` の新しい名前です。差分と教訓の照合を担当します。

`/pr-author-all-review` は教訓照合、code-review、変更ファイルに該当する専門レビュー、pr-fix を順に実行します。
妥当な推奨案に沿った修正・検証・commit・push、CI と再レビューの確認を繰り返し、判断が必要な項目は最後にまとめて提示します。
各レビューの責務は個別 skill に残し、追加するレビューは
`config/rulesync/.rulesync/skills/pr-author-all-review/references/stages.md` の一覧で管理します。

### リポジトリ別の追加レビュー

dotfiles の `config/rulesync/.rulesync/skills/pr-author-all-review/` で `work3.md.example` を
同じディレクトリの `work3.md` にコピーし、対象リポジトリと追加スキルを記入します。
work2 なども別の `*.md` で管理できます。実設定は Git の除外対象で、Rulesync により
`SKILL.md` と同じ場所へ配布されます。
PR のマージ先（PR がなければ `origin`）が対象リポジトリに一致し、かつ関連ファイルが変わった行だけを実行します。
追加スキルは、その環境で利用できるよう別途配布しておきます。

オプションを持つ skill は `-h` / `--help`で、処理を開始せず使い方を説明します。
対象は pr-fix、pr-author-all-review、lessons-harvest、pr-brief です。
pr-lessons-review も同じヘルプを受け付けます。

配布時は rulesync の生成に加え、旧名の生成済み skill を配布先から手動で削除してください。
`delete: false` のため、改名だけでは旧 `pr-author-self-review` や `pr-author-lessons-review` が残ります（`docs/rulesync.md` の「自作 skill を消しても配布先に残る」を参照）。

同期の `.git/sync.lock` はホストと全 sandbox で共有し、自動では回収しない。
異常終了で残った場合は、ホスト・全 sandbox の同期が停止していることを確認してから、
ホストで `rmdir ~/.local/share/agent-lessons/.git/sync.lock` を実行する。
