# TailRemote

TailRemote で Mac・Windows のデスクトップを Android・Mac・Windows から操作する。
外出先からの接続は既存の Tailscale を使い、接続先ホストが表示する URL をブラウザで開く。

## 対応環境

| 端末    | 操作する側（viewer）                                | 操作される側（host）         |
| ------- | --------------------------------------------------- | ---------------------------- |
| Android | Tailscale とブラウザ。TailRemote アプリは不要       | 非対応                       |
| Mac     | Tailscale とブラウザ。TailRemote の導入も任意で可能 | Apple Silicon、macOS 13 以降 |
| Windows | Tailscale とブラウザ                                | Windows 10 / 11、x64         |

Android の画面を Mac から操作する用途には使えない。
Intel Mac や Windows ARM を host として使う設定も含めていない。

## Mac への導入

`config-mac/mise/config.mac.toml` の `github:LewisOrton/tailremote` で公式 ZIP のバージョンを固定し、Renovate で更新を追跡する。
インストール後に署名と Gatekeeper の評価を確認し、`~/Applications/TailRemote.app` にリンクを作る。
CLI は mise 経由の `tailremote` を使う。
公式 Homebrew Cask の API は 404 のため GitHub backend を使う。

配置は worktree ではなく Mac の `~/dotfiles` checkout で行う。変更をその checkout に取り込んでから実行する。
`dotfiles apply` の post-dotfiles hook は GitHub CLI の認証確認と `mise install` も実行する。
未ログインの場合は `gh auth login --scopes project` を求められ、認証が完了しないと apply は失敗する。
事前に GitHub CLI の認証を済ませておく。

```sh
cd ~/dotfiles
mise bootstrap dotfiles diff
mise bootstrap dotfiles apply
mise install github:LewisOrton/tailremote
mise reshim
open "$HOME/Applications/TailRemote.app"
```

Apple Silicon 版の mise と、Mac 用の設定が読み込まれる通常のシェルで実行する（このリポジトリの Mac セットアップを済ませておく）。
既存の `~/Applications/TailRemote.app` が通常のファイルやディレクトリの場合は上書きせず失敗するため、先に移動する。

初回は TailRemote の画面から次を設定する。

1. **Screen Recording** と **Accessibility** の `Grant` から macOS の権限を許可する。OS から終了・再起動を求められたらアプリを開き直す。
2. Tailscale 接続後、TailRemote の URL が表示されることを確認する。
3. `tailremote status` で権限・ディスプレイ・URL を確認する。

```sh
tailremote --help
tailremote start
tailremote status
tailremote stop
```

`start` はホストの起動、`stop` は停止。普段は必要なときに起動する。
ログイン時の起動状態はアプリと macOS のログイン項目で確認する。
画面のない Mac で `Displays` が `0` の場合は仮想ディスプレイを作る。

```sh
tailremote display add --width 1920 --height 1080 --hidpi
```

更新は `~/dotfiles` で変更を取り込んで配置し、`mise install github:LewisOrton/tailremote` を実行する。
アプリを終了してから導入し、導入後に開き直す。バージョン管理は mise にそろえる。
Mac ではアプリ内の Update ボタンや `tailremote update` を使わない。
アプリのリンク先は mise のバージョン別ディレクトリなので、内蔵 updater で更新すると固定したバージョンの中身が書き換わる。

## Windows への導入

この dotfiles は Windows の配置には対応していないため、Windows では公式インストーラーで導入する。
Mac から Windows を操作する場合も Windows 側にこの設定が必要。

1. [Tailscale for Windows](https://tailscale.com/download/windows) を導入し、Mac と同じ tailnet に参加する。
2. [TailRemote の公式リリース](https://github.com/LewisOrton/tailremote/releases/latest) から `TailRemote-windows-x64-setup.exe` と対応する `.sha256` を同じフォルダにダウンロードする。
3. PowerShell で SHA256 と Authenticode 署名を確認する。ハッシュが不一致、署名が `Valid` でない、または署名者が想定する発行元でない場合は実行しない。
   [公式 v2.4.0 の導入案内](https://github.com/LewisOrton/tailremote/blob/v2.4.0/SKILL.md) の Windows 発行元は `Shanghai Resu Information Technology Co., Ltd.`。

   ```powershell
   Set-Location "$HOME\Downloads"
   $ErrorActionPreference = 'Stop'
   $installer = '.\TailRemote-windows-x64-setup.exe'
   $checksum = (Get-Content "$installer.sha256" -Raw).Trim()
   $expected = ($checksum -split '\s+')[0]
   if ($expected -notmatch '^[0-9a-fA-F]{64}$') { throw 'Invalid SHA256 file' }
   $actual = (Get-FileHash $installer -Algorithm SHA256).Hash
   if ($actual -ne $expected) { throw 'SHA256 mismatch; do not install' }
   $signature = Get-AuthenticodeSignature $installer
   if ($signature.Status -ne 'Valid') { throw 'Invalid signature; do not install' }
   $publisher = $signature.SignerCertificate.GetNameInfo(
     [System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false)
   if ($publisher -ne 'Shanghai Resu Information Technology Co., Ltd.') {
     throw 'Unexpected publisher; do not install'
   }
   $signature | Format-List Status, StatusMessage, SignerCertificate
   ```

   更新時に発行元が変わっても、確認を通すためだけに期待値を変更しない。公式のリリース案内で変更の根拠を確認してから導入を再開する。

4. インストーラーを実行し、必要な UAC 確認を行う。公式インストーラーがアプリ用の Windows Firewall ルールと CLI の PATH を設定する。
5. TailRemote を開いて URL を確認する。CLI は新しい PowerShell を開き直して使う。

   ```powershell
   tailremote --help
   tailremote start
   tailremote status
   ```

更新時も公式リリースのインストーラーとチェックサム・署名を確認して導入する。
ロック画面や UAC の操作が必要な場合だけ、アプリの **Remote Unlock** を有効にする。
再起動後のサインイン前にも Tailscale 経由で接続する場合は、管理者 PowerShell で次も設定する。

```powershell
tailscale set --unattended
```

これは Windows のサインイン前も Tailscale を接続状態にする設定。
Remote Unlock と組み合わせて、再起動後の接続を実機で確認する。

## Tailscale 経由で接続する

1. 操作する端末と操作される Mac / Windows を同じ tailnet に参加させる。
2. [Tailscale 管理画面の DNS](https://login.tailscale.com/admin/dns) で **MagicDNS** と **HTTPS Certificates** を有効にする。
3. 接続先の TailRemote を起動し、画面または `tailremote status` が示す URL を確認する。
4. 操作する端末で `https://<接続先の名前>.<tailnet名>.ts.net:7443` を開く。接続先の QR コードから開くこともできる。

Mac → Windows は Windows が表示する URL、Windows → Mac は Mac が表示する URL を使う。
操作する側だけなら TailRemote のインストールは不要。
TailRemote 自身が HTTPS を提供するため、T3 Code 用の `tailscale serve` やコンテナの port 公開は使わない。

### Android

1. [Tailscale for Android](https://tailscale.com/download/android) を導入し、同じ tailnet に接続する。
2. Chrome で接続先の URL を開くか、TailRemote の QR コードを読み取る。
3. viewer のタッチ操作・キーボードボタンを使う。頻繁に使う場合は Chrome のメニューからホーム画面に追加する。
4. モバイル回線で通信量を抑える場合は Stream を **Data Saver** にする。通常は **Maxxing** を使う。

外出先では Android の Tailscale 接続が必要。他の VPN アプリを使っている場合は、Android の VPN 接続先も確認する。
Android 向けネイティブアプリの案内もあるが、この手順はブラウザで利用できる構成にそろえている。

### Mac / Windows の viewer

Tailscale を接続してブラウザで URL を開く。
キーボードショートカットや表示がおかしい場合は、拡張機能のない専用プロファイルやゲストウィンドウで試す。

## 同じ LAN だけで使う場合

Tailscale を使わない場合は、アプリで **LAN / VPN（Direct Network）** を選び、表示された URL / QR コードを使う。
接続先の LAN IP や認証 token は端末固有なので dotfiles に保存しない。
操作する端末も同じ LAN または同じ VPN に接続する。LAN 用 URL は携帯回線から直接開けない。
token 付き URL は操作権限につながるため、共有ドキュメントやスクリーンショットに載せない。

## 接続できないとき

インストール時の署名・Gatekeeper 評価や既存アプリとの衝突で失敗した場合は、原因を解消してから Mac で再導入する。

```sh
mise install --force github:LewisOrton/tailremote
```

- **URL が開けない**: 両端の Tailscale 接続、接続先の起動、URL のホスト名を確認する。`localhost` は操作する側の端末を指すので使わない。
- **画面が映らない・入力できない**: `tailremote status` で権限とディスプレイを確認する。Mac は Screen Recording / Accessibility を確認する。
- **ページは開くが映像が接続中のまま**: 制限付きの Tailscale grants / ACL や host firewall では、viewer から host への `tcp:7443` と WebRTC 用の動的 UDP（`udp:*`）を確認する。ルールの対象は必要な viewer と host に絞る。
- **遅い**: `tailscale status` と `tailscale netcheck` で direct / relay を確認し、viewer の Stream を Data Saver にする。
- **Windows の再起動後だけ接続できない**: Remote Unlock と Tailscale の unattended 設定を確認する。

## 検証状況・参照

導入設定は v2.4.0 の公式 macOS ZIP の構造と SHA256 を確認して作成した。
作業環境は Linux のため、Mac での mise インストール・署名評価・dotfiles apply、Windows のインストール、Android を含む実際の画面操作は未検証。
OS の権限許可と Tailscale へのログインは各端末で行う。

- [公式 README・対応環境](https://github.com/LewisOrton/tailremote)
- [公式の導入・CLI・トラブルシュート手順](https://github.com/LewisOrton/tailremote/blob/main/SKILL.md)
- [Windows host の説明](https://github.com/LewisOrton/tailremote/blob/main/windows/README.md)
- [公式リリース](https://github.com/LewisOrton/tailremote/releases/latest)
