# Mozkey

[Mozkey](https://github.com/koyasi777/mozkey) は Mozc ベースの日本語入力メソッド。
`config-mac/mise/config.mac.toml` の `github:koyasi777/mozkey` で、macOS Universal の公式 PKG を取得する。
`postinstall` が macOS の `installer` を呼び、`/Library/Input Methods/Mozc.app` などへ配置する。
ビルドや専用 mise task は不要。バージョン更新は既存の Renovate mise manager が追跡する。
PKG は公開 SHA-256 を `checksum` に固定する。更新 PR では、新バージョンの公式リリースにある
macOS PKG の SHA-256 を確認し、バージョンと同じ PR で `checksum` も更新する。
チェックサムが一致しなければ PKG の導入前に失敗する。

## 導入・更新

dotfiles の配置は worktree から行わず、`~/dotfiles` で [Mac の初期設定](setup.md#初期設定) の配置手順に従う。
初回導入や更新には管理者権限が必要。`postinstall` は AppleScript の
`do shell script … with administrator privileges` で macOS の標準認証ダイアログを開く。
通常の `mise install` だけで、PKG の取得・検証から管理者権限での配置まで進む。
認証が求められたらダイアログで入力する。パスワードを設定ファイルへ保存する必要はない。

`sudo` の端末入力は mise の出力捕捉と相性があるため使わず、認証を macOS に任せる。
`--raw`・事前の `sudo -v`・`NOPASSWD` 設定・別の導入タスクは不要。
Mac に GUI ログインした状態で実行する。SSH のみの環境や CI での無人導入は対象外。
認証のキャンセルやインストーラーの失敗は mise にエラーとして返す。
初回セットアップで `MISE_ENV` が未設定なら `mac` を指定し、設定済みならその値を保持する。

Mozkey の導入失敗は、`post-dotfiles` / `pre-tools` から呼ぶ `scripts/bootstrap-tools-install.sh` も中断させる。
その実行では後続の `apm:sync` / `rulesync:sync` が実行されない。下記の復旧後、
中断した dotfiles apply または bootstrap を [Mac の初期設定](setup.md#初期設定) の手順で再実行する。

```sh
MISE_ENV="${MISE_ENV:-mac}" mise --cd "$HOME" install --force github:koyasi777/mozkey
```

認証や配置が失敗しても取得済み PKG が mise に残り、通常の `mise install` では再試行されない場合がある。
`--force` は PKG の導入を含む `postinstall` を再実行するために付ける。
更新前にはユーザー辞書・学習データ・重要な設定をバックアップする。
既存の Mozkey は通常は削除せず上書き更新する。インストーラーが既存の版や receipt を検査し、
ダウングレードや未対応の既存状態を拒否した場合は、そのエラーを確認して対応する。
Mozc と配置先・識別子を共有するため、mise の複数バージョン切替で入力メソッドを切り替えることはできない。

導入後は作業を保存してログアウト・再ログインし、システム設定 → キーボード → テキスト入力 → 編集で
「ひらがな（Mozkey）」を追加・選択する。既に登録されていれば再追加は不要。

v1.4.0 の PKG は未署名・未公証。Gatekeeper が遮断した場合は公式の手順に従って対象 PKG を確認・許可する。
mise のダウンロード検証は macOS の署名・公証を代替しない。

## 削除

`mise uninstall github:koyasi777/mozkey` は mise が保持する PKG を削除するだけで、
システムに配置された入力メソッドは削除しない。入力メソッドの削除には付属の
`/Applications/Mozc/UninstallMozc.app` を使う。設定からツールを外すだけでも入力メソッドは残る。

## 検証範囲と根拠

Linux の一時的な mise データ領域で、公式 PKG の取得・公開 SHA-256 との一致・保存先を確認済み。
認証処理の更新では、一時ディレクトリでシェル構文・PKG パスの引数渡し・失敗伝播を確認した。
macOS の AppleScript 実行・認証ダイアログ・管理者権限による配置・実際の日本語入力は未検証。

- [公式の導入手順](https://github.com/koyasi777/mozkey#macos-のインストールと初期設定)
- [v1.4.0 の配布物・署名状況・チェックサム](https://github.com/koyasi777/mozkey/releases/tag/v1.4.0)
- [導入前の既存環境検査](https://github.com/koyasi777/mozkey/blob/main/src/mac/preflight_mozkey_release.sh)
- [mise github backend](https://mise.jdx.dev/dev-tools/backends/github.html)
- [mise の tool postinstall](https://mise.jdx.dev/dev-tools/tool-options.html#tool-postinstall-commands)
- [AppleScript の管理者権限での実行](https://developer.apple.com/library/archive/documentation/AppleScript/Conceptual/AppleScriptLangGuide/reference/ASLR_cmds.html)
