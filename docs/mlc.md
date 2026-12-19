# Markdown のリンク検査

[mlc](https://github.com/becheran/mlc) を mise の `github:becheran/mlc` backend でバージョン固定して導入する。更新は既存の Renovate mise manager が追跡する。

```sh
mise install github:becheran/mlc
mise run lint:md-links
```

`lint:md-links` は実行ディレクトリ以下の Markdown を再帰的に調べ、ローカルファイルと外部 URL のリンク切れを検出する。gitignore 対象は除外する。dotfiles 配置後は他のプロジェクトでも同じ task を使えるが、プロジェクト側で `[task_config].includes` を指定するとグローバルの task が見つからなくなる。その場合は、プロジェクトの `mise.toml` に次の task を追加する。

```toml
[tasks."lint:md-links"]
description = "Check Markdown links with mlc"
dir = "{{cwd}}"
run = "mlc --gitignore --markup-types md"
```

追加の mlc 引数で対象や検査方法を指定できる。

```sh
mise run lint:md-links docs
mise run lint:md-links --offline
mise run lint:md-links --files README.md,docs/mlc.md
```

`--offline` は外部 URL を検査しない。通常実行はネットワークや外部サイトの認証・アクセス制限に依存するため、`lint:all`、Git hook、CI には含めず明示実行する。offline 検査も、既存の説明用リンクなどがエラーになるため、現時点では自動実行せず手動で行う。`lint:md` は引き続き Markdown の書式を検査する。

検出結果は実際のリンク切れと一時的な接続失敗・アクセス制限を切り分けて確認する。既存エラーを隠すための一括除外は設定していない。
