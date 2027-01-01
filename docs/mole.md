# Mole（macOS の掃除・容量確認）

[Mole CLI](https://github.com/tw93/Mole) を Mac 用の
`config-mac/mise/config.mac.toml` の `[bootstrap.packages]` で管理する。
公式 Homebrew formula の `brew:mole` を使い、`mo` / `mole` コマンドを導入する。
別配布の GUI アプリや Linux 版はこの設定の対象に含めない。

## 導入・更新

Mac で次を実行する。`latest` で更新を受け取り、設定行のバージョンコメントは
既存の Renovate custom manager が追跡する。

```sh
mise bootstrap packages apply brew:mole
mo --version
mo --help

# 更新
mise bootstrap packages upgrade brew:mole
```

2026-12-12 に macOS 26.6.2 / Apple Silicon で上記の apply による 1.77.0 の導入と
`mo --version` / `mo --help` を確認した。実データの掃除は検証で実行していない。

## 使い方

```sh
mo                       # 対話メニュー
mo analyze               # 容量の大きい場所を調べる（削除操作もある）
mo status                # システム状態の表示
mo clean --dry-run       # キャッシュ・ログなどの削除候補を確認
mo purge --dry-run       # プロジェクトのビルド生成物の削除候補を確認
mo clean --whitelist     # 残したいキャッシュを設定
```

削除するときは dry-run の結果を確認してから同じコマンドの `--dry-run` を外す。
`mo clean --dry-run` は sudo の認証が残っていないとシステムキャッシュを候補に出さないが、
`mo clean` で管理者権限を許可するとシステムキャッシュも削除対象になる。
管理者権限で掃除する場合は、先に `sudo -v && mo clean --dry-run` で全体の候補を確認する。
`mo clean` はゴミ箱も既定で空にするため、残す場合は先に whitelist で Trash を保護する。
`clean` / `purge` は完全削除で、ゴミ箱へ移す操作ではない。
`mo` 自体を sudo で起動せず、必要な権限要求は Mole に任せる。
アプリ削除は `mo uninstall --dry-run`、最適化の確認は `mo optimize --dry-run` を使う。

## 既存の掃除コマンドとの使い分け

独自の裸の `prune` alias / function / task はない。次の既存コマンドは役割が残るため削除しない。
Mole のプロジェクト掃除のサブコマンドは `purge` であり、既存の `sandbox:prune` とは別物。

| コマンド                     | 対象・Mole との差                                                                                                                                                                                                                                                                                                                               |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `mise run sandbox:prune`     | 停止済み sbx VM、dangling image、任意の template image / build cache。既定は dry-run。cache mount を残す選択など sbx 専用の管理があり、`mo purge` では代替できない。詳細は [Docker Sandboxes](docker-sandboxes.md#ディスクを空けるimage-layer-の-prune) を参照。                                                                                |
| `mise run dev:cleanup-cache` | npm / pnpm / Go / Homebrew / Xcode などは `mo clean` と重複するが、未参照のツール版を消す `mise prune`、`brew autoremove`、Terraform plugin-cache、XDG cache 全削除なども含む独自の広範囲な掃除。完全な置き換えにはならないため維持する。dry-run はなく、一部は確認なしで削除するので、通常の掃除はまず `mo clean --dry-run` で対象を確認する。 |

Dockerfile の `mise prune --tools`、`git worktree prune`、`npm prune` のチートシート、
`find -prune` はそれぞれ別の処理・構文であり、Mole 導入による削除対象ではない。

機能と削除時の挙動は [公式 README](https://github.com/tw93/Mole#readme)、
開発キャッシュ処理は [導入版の実装](https://github.com/tw93/Mole/blob/V1.77.0/lib/clean/dev.sh)
を参照。
