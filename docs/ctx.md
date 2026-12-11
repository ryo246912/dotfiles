# ctx 導入メモ

[ctx](https://github.com/ctxrs/ctx) は、ローカルに保存されている過去の AI coding agent セッション履歴を Tantivy の検索 index に取り込み、現在の agent から高速に検索するための CLI です。

## セットアップ

mise で dotfiles を反映した後、ctx CLI と APM 管理の skills をインストールします。

```bash
mise bootstrap dotfiles apply
mise install github:ctxrs/ctx
mise --cd "$HOME" run apm:install
```

`mise run apm:install` は `apm install -g` で生成された `~/.apm/apm.lock.yaml` を mise dotfiles source directory の `apm/apm.lock.yaml` へコピーします。`~/.apm/apm.lock.yaml` は repo 側への symlink ですが、apm は lockfile を一時ファイルからの rename で書き出すため symlink が実ファイルに置き換わります。そのためコピー後に symlink を張り直しています。lockfile どおりに再現インストールする npm ci 相当の task は `mise run apm:ci` です。lockfile だけを反映したい場合は次の task を使います。

```bash
mise --cd "$HOME" run apm:sync-lock
```

初回は ctx のローカル index を作成します。

```bash
ctx setup
```

状態確認は次のコマンドを使います。

```bash
ctx status
ctx sources
```

## よく使うコマンド

自然文で過去セッションを検索します。

```bash
ctx search "failed migration"
```

特定ファイルに関係する過去セッションを探します。

```bash
ctx search --file path/to/file
```

複数キーワードで検索します。

```bash
ctx search --term "failed migration" --term rollback
```

検索結果の event / session ID から詳細を確認します。

```bash
ctx show event <ctx-event-id> --window 3
ctx show session <ctx-session-id>
```

最近の session を新しい順に一覧します。

```bash
ctx sessions --since 2d --no-subagents
ctx sessions --provider codex --workspace dotfiles --limit 20
```

集計や加工をしたいときは、`ctx list events` を JSON / JSONL で出力して `jq` で処理します（ctx 1.0 で `ctx sql` は廃止されました）。

```bash
ctx list events --provider claude --since 2026-11-01T00:00:00Z --until 2026-11-02T00:00:00Z --content none --format jsonl
```

過去の作業が絡むコードは、どの session で書かれたかを `ctx blame` で辿れます。

```bash
ctx blame file path/to/file --lines 10:40
ctx blame commit <sha>
```

ctx 自身のドキュメントも CLI から参照できます。

```bash
ctx docs search "upgrade"
ctx docs show cli-reference
```

## index と archive の管理

常駐 daemon のファイル監視が重い環境では、監視をやめて一定間隔で更新する scheduled モードに切り替えられます（ctx 2.6.0）。既定の間隔は 10 分です。

```bash
ctx index mode scheduled --interval-minutes 30
ctx index mode   # 現在のモードと間隔を確認
```

古い archive snapshot が溜まったときは、まず削除対象を確認してから回収します（ctx 2.6.0）。

```bash
ctx archive prune          # 削除対象のプレビュー
ctx archive prune --apply  # 実際に回収
```

## 注意点

- ctx はローカル履歴を扱います。検索結果や `ctx show` の出力を外部へ共有する前に、パス・秘密情報・個人情報が含まれていないか確認してください。
- mise で入れた binary は ctx から見て unmanaged install です。`ctx upgrade` と自動 upgrade は効かない（実効値が `off`）ため、version は mise と Renovate で管理し、設定ファイルを更新します。
- ctx の公式手順にある `ctx integrations install skill` は実行しません。bundled の `ctx` skill は APM で配布しており（`apm/apm.yml`）、ctx に管理させると二重管理になるためです。
- `ctx setup` は既定で常駐 daemon を起動します。mise で古い version の binary を削除する（`mise uninstall` / `mise prune`）前に、その version の ctx で `ctx daemon disable --prepare-uninstall --format=json` を実行して daemon を止めます（[Package Managers And Unmanaged Installs](https://github.com/ctxrs/ctx/blob/main/docs/unmanaged-installs.md)）。
