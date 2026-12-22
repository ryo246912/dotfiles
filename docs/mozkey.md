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
初回導入や更新には管理者権限が必要。
Mozkey の `postinstall` が PKG 配置前に `sudo -v` で認証を準備し、`sudo installer` を実行する。
同じ対話端末では Homebrew や他ツールの sudo と認証キャッシュを共有するため、
認証が有効な間は、複数ツールを導入してもパスワード入力は最初の1回だけでよい。
`sudo -v` は有効な認証の期限も更新する。期限切れの場合は次の導入前に再認証する。
認証をキャンセルした場合はインストーラーを実行しない。
共通の `preinstall` による事前認証は行わないため、Mozkey が導入済みの場合や
管理者権限が不要な他ツールだけを導入する場合には、sudo 認証を求めない。
通常の `mise install` だけで、PKG の取得・検証から配置まで進む。
`sudo` の入力と認証画面の出力は `/dev/tty` へ接続し、mise の出力捕捉に依存させない。

`mise bootstrap` では `pre-packages` hook が Homebrew 本体を準備し、
`post-packages` が特殊な cask を実 Homebrew から導入する。
`pre-packages` では一律の事前認証を行わず、Homebrew や cask の処理が必要に応じて認証する。
同じ対話端末の有効な sudo キャッシュを再利用し、brew 自体は通常ユーザーで実行する。
セッション維持用の常駐処理・専用ラッパー・`NOPASSWD` 設定・パスワード保存は使わない。

```sh
export MISE_ENV="${MISE_ENV:-mac}"
mise install
mise bootstrap
```

ログイン項目は `[bootstrap.settings.macos.login_items]` で macOS defaults と一緒に設定する。
`mise install` はツール導入のみで、brew 系や macOS 設定には `mise bootstrap` を使う。
標準の端末単位の sudo キャッシュを前提とする。独自の sudo ポリシーでは認証回数が異なる。
Rosetta の同意やアプリ独自の確認は、sudo 認証とは別途必要になる。

### 認証の有効時間を30分にする

有効時間は mise ではなく sudo が管理する。Mac で `id -un` の結果を確認し、
`sudo visudo` で末尾に次の行を追加する。`YOUR_USERNAME` は実際のユーザー名へ置き換える。
この設定変更には一度管理者認証が必要で、リポジトリから自動適用はしない。

```sudoers
Defaults:YOUR_USERNAME timestamp_timeout=30
```

設定の構文は `sudo visudo -c` で確認する。以後、このユーザーの認証は30分間再利用できる。
`sudo -v` や sudo コマンドの実行で認証時刻が更新される。何も実行せず30分経過した場合や、
`sudo -k` で認証を破棄した場合は次回入力が必要になる。
この設定は Mozkey 専用ではなく、そのユーザーの他の sudo コマンドにも適用される。
元に戻す場合は `sudo visudo` で追加行を削除する。

### 端末がない場合と再試行

対話端末がない場合、Mozkey の配置は macOS の標準認証ダイアログを使うため、
GUI ログインした Mac が必要。
端末がある場合の認証や配置失敗は、GUI で再試行せず mise にエラーとして返す。
SSH のみの GUI 認証・CI での無人導入は対象外。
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
認証処理の更新では、Linux の一時ディレクトリで hook を認証スタブと組み合わせて直接実行し、
hook のシェル構文・認証キャッシュの再利用・
期限切れ時の配置直前の再認証・PKG パスの引数渡し・失敗伝播を確認した。
導入済みの bootstrap hook が sudo を呼ばないこともスタブで確認した。
管理者権限が不要な他ツールだけを導入する場合に sudo 認証が求められないことは、
実際の `mise install` では未検証。Linux の一時環境ではローカルプラグインの認識に失敗し、
導入処理まで確認できなかった。
macOS の sudo 認証共有・有効時間変更・AppleScript 実行・実配置・実際の日本語入力は未検証。

- [公式の導入手順](https://github.com/koyasi777/mozkey#macos-のインストールと初期設定)
- [v1.4.0 の配布物・署名状況・チェックサム](https://github.com/koyasi777/mozkey/releases/tag/v1.4.0)
- [導入前の既存環境検査](https://github.com/koyasi777/mozkey/blob/main/src/mac/preflight_mozkey_release.sh)
- [mise github backend](https://mise.jdx.dev/dev-tools/backends/github.html)
- [mise の tool postinstall](https://mise.jdx.dev/dev-tools/tool-options.html#tool-postinstall-commands)
- [AppleScript の管理者権限での実行](https://developer.apple.com/library/archive/documentation/AppleScript/Conceptual/AppleScriptLangGuide/reference/ASLR_cmds.html)
- [sudo の認証キャッシュ設定](https://github.com/sudo-project/sudo/blob/main/docs/sudoers.man.in)
