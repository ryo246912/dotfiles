---
name: lessons-record
description: 採用したレビュー指摘やユーザーの訂正を、次の実装で同じ指摘を受けないための教訓として agent-lessons（Basic Memory）の inbox に 1 件記録する skill。pr-fix などで指摘を直した直後や、ユーザーに実装を訂正されたときに使う。
targets:
  - claudecode
  - codexcli
---

# 教訓を 1 件記録する

レビュー指摘を直した直後のエージェントが、**なぜその指摘を受けたか**を一番正確に言える。その場で
agent-lessons の inbox に観察（`type: lesson_observation`）として書き残す。集計・昇格・注入は
週次の `lessons-harvest` と SessionStart hook が行うので、ここでは 1 件書くだけにする。
仕組みの全体は dotfiles の `docs/agent-lessons.md` にある。

記録に失敗しても本来の作業（修正・push・返信）は止めない。失敗したことだけをユーザーに伝える。

## 記録するもの・しないもの

記録する:

- 採用して直したレビュー指摘（人間・bot のどちらでも）
- ユーザーに実装やドキュメントを訂正された内容（「違う」「全部確認して」など）
- CI で失敗し、原因を直したもの

記録しない:

- 採用しなかった指摘（誤検知・好みの違い・この PR の範囲外）
- その場限りの事情（特定のバグの詳細、一時的な環境の問題）
- 秘密情報、個人名、5 行を超えるコード片。会社のリポジトリの指摘も同じリポジトリに入るため、本文はルールと
  根本原因の要約にとどめ、元の文面やコードは根拠の URL から辿れるようにする

sandbox では記録前に `~/.local/share/agent-lessons` がホストの共有 clone を指す symlink で、
リンク先の clone、記録先の inbox、および `.git` が書き込み可能であることを確認する。
共有または書き込み可否を確認できなければ書き込みや同期を行わず、
ホスト側で記録するようユーザーに伝える。ホストの通常の clone は symlink でなくてもよい。
既に共有されていない sandbox に観察を書いていた場合は sandbox を消さず、該当する `inbox/` の
ファイルをホストの clone の同じ相対パスへ、既存ファイルを上書きせずに移すよう案内する。
同名ファイルがあれば内容を比較し、同一なら重複として移さない。異なる場合は、移行する側を
衝突しない ASCII 名（元の拡張子の前に `-sandbox-<ファイル内容の sha1>` を付ける）に変更し、
frontmatter の `permalink` も新しい相対パスから `.md` を除いた値に更新して両方を保持する。
ハッシュ付きの移行先も存在する場合は `permalink` 行を除いて内容を比較し、同一なら移さない。
異なる場合はハッシュの後に `-2`, `-3` と連番を付け、空き名まで同様に比較し、上書きせず保存する。
移行後にホストで `mise run lessons:sync` を実行する。ホストの同期だけでは sandbox 内の観察は取り込まれない。

## 1. 項目を決める

| 項目        | 決め方                                                                                                                       |
| ----------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `source`    | 自分（とエージェント）の PR に付いた指摘・自分への訂正は `received`。自分がレビューで書いた指摘は `given`                    |
| `scope_key` | 作業中のリポジトリで `agent-lessons-context --scope-keys` を実行し、配列の最後（`<host>/<owner>/<repo>`）を使う              |
| `category`  | 指摘の種類を英語のケバブケースで（例: `doc-behavior-drift`、`shell-output-parsing`、`missing-test`）                         |
| タイトル    | 次に守るべきことを命令形の 1 文で（例: 「挙動を変えたら旧名称・旧挙動の記述を grep で全件更新する」）。指摘の要約は書かない  |
| `globs`     | この教訓が効くファイルの glob。どこでも効くなら `[]`                                                                         |
| `evidence`  | 指摘のスレッド URL（`https://github.com/<owner>/<repo>/pull/<n>#discussion_r<id>`）。訂正なら `session: <YYYY-MM-DD> <要旨>` |

`title` と `evidence` は YAML の二重引用符で囲むので、中の `"` は `\"`、`\` は `\\` にエスケープする（避けられるなら使わない）。

タイトル・本文は、元のコメントが英語でも日本語で書く（日本語でない観察は lessons-harvest の検査で止まる）。コード・識別子は
原文のままでよく、`` ` `` で囲む。

タイトルは仕組みの水準まで一般化して書く。同じ種類のミスが別のファイル・別のリポジトリ・別の形でも起きるように
読めること。今回指摘された具体的な形は `## Patterns` に 1 行で残す（固有名詞は外し、コードの形は残す）。

## 2. inbox に書く

ファイル名は ASCII の `<YYYY-MM-DD>-<category>-<evidence の sha1>.md` にして、ファイルを直接書く。
`basic-memory tool write-note` は使わない。ファイル名と permalink をタイトルから作るため、日本語のタイトルだと
ローマ字混じりの壊れた permalink になる。frontmatter の `permalink` は必ず自分で書く。無いと Basic Memory が索引のたびに
足し、YAML 全体を書き直して clone の作業ツリーを汚す（permalink があれば書き直さない）。

`evidence` は `'` を含み得るので、シェルの引用符に直接入れず、引用符なしの heredoc（`'EOF'`）で変数に取ってから hash する。
hash のコマンドは環境で違う（Linux は `sha1sum`、macOS は `shasum`）ので、どちらも無ければ止める。

```bash
evidence=$(cat <<'EOF'
<evidence>
EOF
)
if command -v sha1sum >/dev/null; then sha() { sha1sum; }
elif command -v shasum >/dev/null; then sha() { shasum -a 1; }
else echo "error: sha1sum も shasum も無い" >&2; exit 1; fi
hash=$(printf %s "$evidence" | sha | cut -c1-40)
dir=~/.local/share/agent-lessons/inbox/<source>
mkdir -p "$dir"
path="$dir/<YYYY-MM-DD>-<category>-$hash.md"
(set -C; cat > "$path" <<'EOF'
---
schema_version: 1 # lessons-harvest/scripts/lessonlib.py の SCHEMA_VERSION と同じ値
title: "<YYYY-MM-DD> <タイトル>"
type: lesson_observation
status: pending
date: <YYYY-MM-DD>
source: <received|given>
scope_key: <host>/<owner>/<repo>
category: <category>
evidence: "<URL か session: <YYYY-MM-DD> <要旨>>" # 引用符で囲む（session: の値は `: ` を含む）
globs: ["<glob>", ...] # glob は必ず引用符で囲む（`*` で始まると YAML のエイリアスとして読まれる）
permalink: agent-lessons/inbox/<source>/<YYYY-MM-DD>-<category>-<hash> # 上の $path から .md を除いたもの。<category> に大文字や _ があれば小文字と - にする
---
## Rule
<タイトルと同じ 1 文。必要なら 1〜2 行の補足>

## Patterns
- <指摘されたダメな形> → <直し方>

## Why
<なぜ書く時点で防げなかったか。確認しなかったこと・思い込んだこと>

## Check
<push 前に diff で探すもの（grep する語・コードの形）。「〜を確認したか」とは書かない>
EOF
) || { echo "error: $path を作れない。同じ evidence を二重に記録していないか確かめる" >&2; exit 1; }
```

`set -C`（noclobber）で、存在確認と作成を 1 回の操作にしている。別の端末・セッションが同じ evidence を同時に記録しても、
先に作られた観察を切り詰めない。

同じ `evidence` の観察が既にあれば書かない（`grep -rlF '<URL>' ~/.local/share/agent-lessons/{inbox,lessons,archived}`）。
`evidence` に `"` や `\` があるとファイルにはエスケープして保存されるので、生の値に加えて、エスケープした値でも検索する。

## 3. 同期する

```bash
agent-lessons-sync
```

sandbox では `docs/agent-lessons.md` の既存の前提どおり、ホストでのコード実行を許容できる信頼済み agent が共有 clone を使う。
共有 clone・`.git` が書き込み不可なら同期せず、その旨を報告する。
コマンドが無い sandbox でも未対応とは判断しない。
`SBX_HOST_AGENT_LESSONS_SYNC`、マウント済み dotfiles の `local/bin/agent-lessons-sync` の順で利用可能な実体を探し、そのパスで sandbox 内から実行する。
実体や依存ツールが不足する場合は `docs/agent-lessons.md` の「制約と注意」に従って導入状態と既存 sandbox の再作成の必要性を確認し、同期できなかった理由と必要な反映手順を報告する。
commit・pull・push・再インデックスまでを行う。secretlint で止まったら、該当箇所を書き直してから再実行する。
