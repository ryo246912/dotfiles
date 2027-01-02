# Scion

Scion は、複数の AI エージェントの実行環境と連携を管理するオープンソースのオーケストレーション基盤です。ハーネス、モデル、共有ワークスペースまたは個別の Git worktree を用途に応じて選択できます。

## このリポジトリでの導入

`config/mise/config.toml` の `github:GoogleCloudPlatform/scion` を `0.4.0` に固定しています。公式 GitHub Releases のバイナリを使うため、Go のソースビルドは不要です。更新は既存の Renovate mise manager の対象です。

配置とツール導入は、通常の checkout（`~/dotfiles`）で実行します。worktree から apply しないでください。

```bash
cd ~/dotfiles
mise bootstrap dotfiles diff
mise bootstrap dotfiles apply
mise install github:GoogleCloudPlatform/scion@0.4.0
scion version
```

CLI の導入だけではエージェントの実行環境は完成しません。コンテナランタイム、イメージ、利用するハーネスの認証などは、[公式の導入手順](https://googlecloudplatform.github.io/scion/)に従って準備してください。対応ランタイムや必要条件は選ぶ構成によって異なります。

## 最初の利用

v0.4.0 の [公式 Quick Start](https://github.com/GoogleCloudPlatform/scion/blob/v0.4.0/README.md#quick-start) では、Workstation サーバーのオンボーディング後にプロジェクトを初期化します。

```bash
scion server start
# ブラウザのオンボーディングを完了する
cd your-project
scion init
scion start my-agent "このエラーの修正を助けて"
```

追加のコマンドやオプションは `scion --help` と各サブコマンドの `--help` を参照してください。

## Git 管理

このリポジトリの `.gitignore` は `.scion/agents/` のみを除外します。エージェント用 worktree を除外し、`.scion/settings.json` などのプロジェクト設定は管理できるようにしています。`.scion/templates/` は既存の `*temp*` パターンから明示的に復帰させています。
