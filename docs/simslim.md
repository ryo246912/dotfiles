# SimSlim: Simulator のメモリ使用量を減らす

[simslim](https://github.com/MobAI-App/simslim) は、Simulator 内の Siri・検索・同期などのバックグラウンドサービスを停止する macOS 用 CLI。
複数台での開発・UI テスト向けで、Xcode や Simulator runtime のインストーラではない。
サービス停止でアプリの動作条件が変わるため、必要な機能を残して使う。

## 導入

`config-mac/mise/config.mac.toml` の `[tools]` で公式 GitHub Releases の CLI をバージョン固定して管理する。
Renovate の既存 mise manager の対象で、追加のタスクや常駐設定は不要。
今回の設定は Apple Silicon 用（v0.16.0 の配布 tarball は macOS arm64 のみ）。Intel Mac と Linux は対象外。
SwiftUI の SimSlim.app は含めない。GUI が必要なら公式 README の `make app` を参照する。

Mac の `~/dotfiles` checkout で変更を取り込んだ後に実行する。worktree から apply しない。
`git status --short --untracked-files=all` の出力が空であることを確認し、未コミット変更や未追跡ファイルがある場合は apply しない。

```sh
cd ~/dotfiles
mise bootstrap dotfiles diff
git status --short --untracked-files=all  # 出力が空であることを確認してから apply する
mise bootstrap dotfiles apply
mise install github:MobAI-App/simslim
mise exec -- simslim --help
```

公式の Homebrew 導入経路は `mobai-app/tap/simslim`。
`[bootstrap.packages]` での管理も検討したが、今回の Linux 環境では Mac 上の
`mise bootstrap packages apply brew:mobai-app/tap/simslim` を検証できていない。
未確認の tap を bootstrap 全体に加えず、既存と同じ GitHub backend を採用した。
Homebrew と mise の二重インストールは避ける。

## xcodes / Xcodes.app と併用する

役割が異なるため、実装上は併用できる。Mac 実機での組み合わせ動作は未検証。

| ツール                                               | 役割                                                                                                             |
| ---------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| [xcodes CLI](https://github.com/XcodesOrg/xcodes)    | 複数バージョンの Xcode の導入・選択。`xcodes runtimes` で runtime 一覧、`xcodes runtimes install` で導入もできる |
| [Xcodes.app](https://github.com/XcodesOrg/XcodesApp) | GUI で Xcode を導入・選択する別アプリ。アプリの導入だけで `xcodes` CLI が使えるとは限らない                      |
| simslim                                              | `xcrun simctl` を通じたデバイスの起動・停止、デバイスごとのサービス制御など                                      |

Xcode と対応 runtime を先に導入し、使う Xcode を xcodes の `select`、Xcodes.app、または `xcode-select` で選択する。
Command Line Tools 単体では不足する。利用前に次で選択先と利用可能な runtime / デバイスを確認する。

```sh
printenv DEVELOPER_DIR
xcode-select -p
xcrun --find simctl
xcrun simctl list runtimes
xcrun simctl list devices available
simslim list
```

`DEVELOPER_DIR` が未設定なら `printenv` は出力せず終了コード 1 になる。
設定されている場合はシステムの Xcode 選択より優先される。特定の Xcode に限定したいときは、実際のパスに置き換えて両方に同じ環境を渡す。

```sh
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer xcrun simctl list devices available
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer simslim list
```

この挙動は simslim が `xcrun` を子プロセスとして実行する実装と、Apple のコマンドラインツール選択仕様からの判断。
simslim 自体は Xcode の選択を切り替えず、サービス軽量化で共有の署名済み runtime を書き換えない。
runtime の導入・更新は Xcode / xcodes 側で行い、切り替え後は再度一覧を確認する。
新 runtime のデバイス、削除して作り直したデバイス、Erase All Content and Settings 後は stock 状態に戻るため、必要なら再度軽量化する。

## 使い方

以下の `UDID` は `simslim list` の対象デバイス ID に置き換える。最初は一覧とプロファイルの確認だけを行う。

```sh
simslim list
simslim profiles
simslim profiles store
```

対象を決めてから、テストに必要なサービスを残して軽量化する。`on` は対象を起動し、必要に応じて再起動するので、実行中のテストを終えてから使う。
次の例は Push・StoreKit のカテゴリと Universal Links のカテゴリを残す。

```sh
simslim on UDID --except store,web
simslim status UDID
simslim measure UDID
simslim doctor UDID --requires push,storekit,universal-links
```

`status` は管理対象の launchd label の状態で、実プロセス数ではない。起動中のメモリ使用量は `measure` で確認する。
検索・Files の Recents は `search`、iCloud 同期は `icloud`、写真関連は `photos` など、テスト対象に応じて `--except` を追加する。
通常状態に戻すには次を実行する（必要に応じて再起動する）。

```sh
simslim off UDID
```

永続化のバージョンゲートは iOS/tvOS 18.5、watchOS 11.5、visionOS 2.5 以降。
公式が最古の永続化確認済みとするのは iOS 18.5 で、他プラットフォームの下限は対応するリリース世代から設定されている。
古い runtime では `on` が拒否されるため、`simslim on UDID --no-reboot --except store,web` を使う。
その場合は起動セッションのみ有効で、再起動するたびに適用し直す。

`simslim watch` は、永続化に対応した runtime では停止中のデバイスにも設定を書き込む。
古い runtime では停止中に永続化できず、デバイスが起動するたびに起動セッションへ適用する。
この dotfiles では自動実行しない。
対象を限定した `on` から始める。

## 容量確認と注意点

ディスク容量の確認は読み取り専用コマンドを使う。

```sh
simslim size UDID
simslim disk-plan UDID
```

サービス軽量化とディスク削除は別機能。`disk-clean` は対象を停止してデータを削除し、`erase` はアプリ・データ・設定を消去、`delete` はデバイス自体を削除する。
これらを導入確認として実行しない。`off` は削除したデータの復元にはならない。
この変更では削除・クリーンアップ、Simulator のサービス変更、Mac への配置と実動作確認は行っていない。

## 根拠

- [v0.16.0 README（コマンド・制約・runtime とサービスの扱い）](https://github.com/MobAI-App/simslim/blob/v0.16.0/README.md)
- [v0.16.0 simctl.go（xcrun の呼び出し）](https://github.com/MobAI-App/simslim/blob/v0.16.0/simctl.go)
- [v0.16.0 Release（配布アセット）](https://github.com/MobAI-App/simslim/releases/tag/v0.16.0)
- [xcodes CLI の利用方法](https://github.com/XcodesOrg/xcodes#usage)
- [Apple: Configuring command-line tools settings](https://developer.apple.com/documentation/xcode/configuring-command-line-tools-settings)
