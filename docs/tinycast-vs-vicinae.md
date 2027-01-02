# Tinycast と Vicinae の比較（移行判断用）

結論: Tinycast も設定を Git 管理できるが、ファイルに入る範囲と使い始めの手間は Vicinae のほうが小さい。macOS だけで使い、iCloud 同期・Window Management・Notes が欲しいなら移す価値がある。Linux・Windows でも同じ設定を使う、Script Commands や導入済み extension を使い続けるなら Vicinae のままにする。次にやること: 下の「試す手順」で実機に入れ、使っている extension が動くかを確認する。

調査日は 2026-12-26。Raycast を含む全体の比較表は [`docs/raycast.md`](raycast.md) にある。この文書は、Vicinae から Tinycast へ移るかを決めるために、設定の Git 管理・機能・成熟度を比べる。

## 結論の早見表

| 観点                   | Tinycast                                                                     | Vicinae（現行）                                                     | 有利な方                     |
| ---------------------- | ---------------------------------------------------------------------------- | ------------------------------------------------------------------- | ---------------------------- |
| 設定ファイルの扱い     | `~/.config/tinycast/settings.json`。opt-in。symlink は追従して維持される     | `~/.config/vicinae/settings.json`。常に有効。`imports` で分割できる | Vicinae（開始操作が不要）    |
| ファイルに入る範囲     | 設定・ショートカット・alias・ウィンドウ管理・snippets/notes の保存先フォルダ | 設定・keybind・theme・provider/extension の preference              | Vicinae                      |
| ファイルに入らないもの | custom commands・MCP・AI 接続・権限に関わる ON/OFF（アプリ側のみ）           | password preference・履歴・cache・shortcuts/snippets（別 JSON）     | 同等                         |
| コメント・手書き整形   | 不可（アプリが書き戻すため JSON のみ）。読み込み時は手書き整形を保つ         | 本体に書き戻されるとコメントは消える。`imports` 先なら保てる        | Vicinae                      |
| 動作 OS                | macOS 26 以降・Apple silicon（Intel は旧版）                                 | macOS / Linux / Windows                                             | Vicinae（複数 OS 共通）      |
| 実装                   | SwiftUI + AppKit。依存なし。公式は RAM 100 MB 未満                           | Qt/C++                                                              | Tinycast（macOS ネイティブ） |
| Raycast extension      | 独自 shim。実機で view command 147 個中 114 個が描画（32/37 extension）      | Raycast 互換レイヤー + 独自 store                                   | 要個別確認                   |
| 公開時期・勢い         | 2026-06 開始。最新 v0.23.0（2026-12-23）。GitHub star は約 1.1 万            | 最新 v0.31.2（2026-12-16）。GitHub star は約 1.1 万                 | 同等                         |
| ライセンス             | AGPL-3.0                                                                     | GPL-3.0                                                             | 同等                         |

## Tinycast にあって Vicinae にないもの

- 同期: iCloud Sync（CloudKit）。Vicinae にクラウド同期はない
- Notes（Markdown メモ）、Calendar 連携、Widgets（天気・予定・CPU など）、MCP、Apple Shortcuts 連携
- Window Management（Rectangle 風 39 コマンド + layouts + rooms）。いま `rectangle` cask も入れているので、置き換えられる可能性がある
- Raycast の `.rayconfig`（v2.x）の直接 import
- macOS 向けの作り込み。Vicinae の macOS 向け未解決 issue には「`close_on_focus_loss` が無視される」「Calendar 連携がない」「マイク権限が拒否される」などがあり、この dotfiles の `close_on_focus_loss: false` も効いていない可能性がある

## Vicinae にあって Tinycast にないもの

- Raycast Script Commands 互換（Tinycast は custom shell command のみ）
- dmenu 形式のメニュー作成、font browser、volume controller
- Linux / Windows でも同じ設定を使えること（この dotfiles は Linux・WSL も扱う）
- 今の dotfiles 資産: shortcuts / snippets のテンプレート（`templates/vicinae/`）、導入済み extension（miniflux・raindrop・port-manager など）の設定

## このリポジトリで移行するときの論点

1. **shortcuts / snippets**: Vicinae は `.json.tera` から生成している。Tinycast の snippets は Markdown ファイルで、`snippets.folder`（設定ファイルのキー）に dotfiles 配下のフォルダを指定すれば Git 管理できる。ただし custom commands と quicklinks は設定ファイルに内容が入らないため、Tinycast 側のバックアップ（`.tinycast`）に頼ることになる。**未検証**: 秘密値の差し込み（現行の `vicinae.secret.yaml` 相当）が snippets のフォルダでもできるか
2. **extension**: 使っている extension が Tinycast でも描画できるかは個別に確認する。公式の動作確認は 32/37 で、完全互換ではない
3. **設定の開始手順**: 新しい Mac で Tinycast を入れたら、**Settings → Backup → Settings File** を手でオンにする必要がある。オンにしたときに既存ファイルがあると Import / Replace を聞かれるので、Import を選ぶ
4. **起動 shortcut**: 現行の Vicinae と同じ `option+space` を、この dotfiles の `config-mac/tinycast/settings.json` に入れてある。両方を同時に起動すると競合するので、試すときはどちらかを止める

## この dotfiles の Tinycast 構成

- `config-mac/tinycast/settings.json`: 起動 shortcut と言語だけの最小の設定。他のキーは、アプリがファイルを書き出したあとで追加していく
- `mise.mac.toml`: `~/.config/tinycast` へ `symlink-each` で配置
- `config-mac/mise/config.mac.toml`: `brew-cask:tinycast`
- `.oxfmtrc.json`: アプリが書き換えるため整形の対象から外す（Vicinae と同じ扱い）

## 試す手順

1. 実機（macOS 26・Apple silicon）で `~/dotfiles` の checkout を使い、`mise bootstrap packages apply brew-cask:tinycast` を実行する
2. `mise bootstrap dotfiles apply` で `~/.config/tinycast/settings.json` を配置する
3. Vicinae を終了し、Tinycast を起動して **Settings → Backup → Settings File** をオンにし、Import を選ぶ
4. `~/.config/tinycast/settings.json` は `~/dotfiles/config-mac/tinycast/settings.json` への symlink なので、アプリの書き出しはソースを直接書き換える。`git -C ~/dotfiles diff config-mac/tinycast/settings.json` で差分を確認し、残すキーだけをコミットして、不要な差分は `git checkout` で戻す

## 参考資料

- [Tinycast: settings.json](https://github.com/abue-ammar/tinycast/blob/main/docs/features/settings-file.md)
- [Tinycast: Raycast extension の対応範囲](https://github.com/abue-ammar/tinycast/blob/main/website/content/docs/extensions/compatibility.md)
- [Tinycast: iCloud Sync](https://github.com/abue-ammar/tinycast/blob/main/docs/features/icloud-sync.md)
- [Vicinae repository](https://github.com/vicinaehq/vicinae)
- [Vicinae: macOS 関連 issue](https://github.com/vicinaehq/vicinae/issues?q=is%3Aissue+is%3Aopen+macOS)
