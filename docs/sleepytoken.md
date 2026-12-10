# sleepytoken

[sleepytoken](https://github.com/erkamyaman/sleepytoken) は、メモや coding agent の過去の session から作業候補を探し、就寝中に agent を動かす CLI です。既にログインしている Claude Code・Codex などを使い、指定時刻か利用上限まで作業します。

## 導入

`config/mise/config.toml` の `github:erkamyaman/sleepytoken` でバージョンを固定し、公式 GitHub Releases のバイナリを導入します。更新は既存の Renovate の mise manager が追跡します。Homebrew や npm での重複導入は不要です。

この変更を取り込んだ `~/dotfiles` の checkout で実行します。worktree から apply しないでください。未コミット・未追跡の変更がある場合は apply を中止します。

```bash
cd ~/dotfiles || exit 1
mise bootstrap dotfiles diff || exit 1
dotfiles_status=$(git status --short --untracked-files=all) || exit 1
if [ -n "$dotfiles_status" ]; then
  printf '%s\n' "$dotfiles_status" '作業ツリーが汚れているため apply を中止します' >&2
  exit 1
fi
mise bootstrap dotfiles apply || exit 1
mise install github:erkamyaman/sleepytoken
sleepytoken --version
```

利用する agent は、それぞれの CLI でログインを済ませ、`PATH` から呼べる状態にしておきます。sleepytoken 自体の API key は不要です。サブスクリプションの残量を使う想定なので、agent 側の追加課金・従量課金設定も確認します。

## 最初に確認する

```bash
# 検出した agent と、取得できる範囲の残量・リセット時刻
sleepytoken status

# session・メモなどから抽出した作業候補（agent は起動しない）
sleepytoken ideas --limit 10

# 今夜の候補を確認する（agent は起動しない）
sleepytoken run --agents codex --until 07:30 --dry-run
```

既定では session、Markdown メモ、リポジトリの TODO、GitHub issue などを探索します。Mac では Bear・Apple Notes も対象です。`ideas` と `--dry-run` もこれらのソースを読み、連携先によっては `gh` 等で外部へアクセスします。`--dry-run` は出力先ディレクトリを作成するため、完全な読み取り専用ではありません。

候補の探索はローカルで行いますが、通常の実行時には短い抜粋が作業選定用の agent に渡ります。ソースの制限や agent ごとの無効化は、[公式の Config](https://github.com/erkamyaman/sleepytoken#config) を参照してください。設定を管理する場合もリポジトリ内のソースを追加し、`--config <ソースファイルのパス>` で指定するか、mise の `[dotfiles]` で `~/.sleepytoken/config.toml` への配置を宣言します。

## 夜間に実行する

```bash
# Codex だけで、ローカル時刻の次の 07:30 まで、最大 2 件
sleepytoken run --agents codex --until 07:30 --max-tasks 2

# Claude Code と Codex で 2 時間
sleepytoken run --agents claude,codex --for 2h

# 最初に取り組む内容を指定する
sleepytoken run "~/code/my-app のテスト改善案を調査して文書化する" --agents codex --for 1h

# 次回の実行に向けて作業をキューに積む
sleepytoken pin "小さな CLI のアイデアを調査する"
```

`--agents` を省くと検出した agent が参加します。最初は agent・時間・件数を絞って確認します。途中で止めるには `Ctrl+C` を使います。Mac では `caffeinate` でスリープを抑止するので、電源につなぎ、蓋を開けておきます。導入だけで自動実行されることはなく、実行する夜に `run` を呼びます。

## 翌朝に確認する

```bash
sleepytoken report
sleepytoken replay --seconds 20
```

既定の成果物は `~/sleepytoken/YYYY-MM-DD/` に保存されます。`REPORT.md` が全体の結果、各作業フォルダの `SPEC.md` が仕様、`NOTES.md` が途中経過、`DONE.md` が成果と試し方です。既存リポジトリの修正ではローカルの `sleepytoken/...` ブランチと worktree を作り、場所をレポートに記載します。内容を確認してから採用・push します。

公式には push・PR 作成・公開・メッセージ送信を禁止する指示が agent に渡されます。ただし agent ごとに権限制御が異なり、すべてを OS の sandbox で強制する仕組みではありません。自動でファイルを編集し checkpoint commit を作るため、アクセスを許すデータと実行対象は事前に確認してください。
