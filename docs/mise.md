# mise bootstrap

`mise bootstrap` は mise の宣言的マシンセットアップ機能。`[bootstrap.*]` に書いた設定と
実際のマシンの状態を比較し、差分だけを収束させる。**何度実行しても安全**で、**設定ファイルの差分だけが適用される**。

参考: [Bootstrap | mise-en-place](https://mise.jdx.dev/bootstrap.html)、
[brew | mise-en-place](https://mise.jdx.dev/bootstrap/packages/brew.html)、
[macOS defaults | mise-en-place](https://mise.jdx.dev/bootstrap/macos-defaults.html)

## `mise bootstrap` のフェーズ

`mise bootstrap`（フル実行）は以下を順に処理する。

1. `[bootstrap.plugins]` — plugin インストール
2. `[bootstrap.packages]` — システムパッケージ（brew/brew-cask/apt 等）
3. `[bootstrap.repos]` — リポジトリの clone/更新
4. `[dotfiles]` — dotfile 配置
5. `[bootstrap.mise_shell_activate]` — シェル activation
6. `[bootstrap.settings.macos.defaults]`（および friendly section の `[bootstrap.settings.macos.finder]`・`login_items` 等）— macOS defaults とログイン項目
7. `[bootstrap.macos.launchd.agents]`・`[bootstrap.macos.launchd.daemons]` — macOS LaunchAgent・LaunchDaemon（LaunchDaemon は sudo が要る）
8. `[bootstrap.linux.systemd.units]` — Linux systemd user unit
9. `[bootstrap.user]` — ログインシェル（`chsh`）
10. `[tools]` — mise 管理ツール（`mise install` 相当）
11. plugin パッケージマネージャの適用
12. カスタム bootstrap task
13. `[bootstrap.hooks.final]` — 最終フック

上記に加えて、`packages`/`repos`/`dotfiles`/`defaults`/`user`/`tools` の各フェーズには
`[bootstrap.hooks.pre-*]`/`[bootstrap.hooks.post-*]`（例: `pre-packages`、`post-defaults`）
という前後フックもある。

### Homebrew 関連ツールの導入手順

- `[bootstrap.packages]` の `brew:`/`brew-cask:`（`config.mac.toml` の大半）は **実 Homebrew が
  一切不要**。mise 自体さえ入っていれば `mise bootstrap
  packages apply` だけで導入できる。実 Homebrew の有無・導入順序に依存しない。
- 実 Homebrew を使う既存の例外パッケージは `config.mac.toml` の bootstrap hook で導入する。
  `pre-packages` が Homebrew 本体を準備し、`post-packages` が例外 cask を導入する。
  ```sh
  mise bootstrap
  ```
  `mise bootstrap packages apply` はこれらの hook を実行しない。既存の例外を標準の
  `[bootstrap.packages]` へ移す際は、対象 Mac の mise で導入を確認する。
- cask の無い App Store 専用アプリ（work3 の WireGuard など）は `mas:<App Store ID>` で導入する。
  mas CLI は `[tools]` の `aqua:mas-cli/mas` で入るが、bootstrap は packages フェーズを tools
  フェーズより先に実行するため、新しい Mac の初回は `mas:` が skipped になる。初回の後に次を行う。
  1. App Store.app で Apple アカウントにサインインする
  2. Spotlight の索引を無効にしている場合は、範囲を絞って有効にする。mas は Spotlight で
     導入済みのアプリを探すため、索引が無効だと mise が `mas list found no apps` で止まる。
     Spotlight の除外はコマンドで設定する公式の手段がないため、システム設定で行う。
     1. 「システム設定」→「Spotlight」→「検索のプライバシー」に `/Users`・`/opt/homebrew`・
        `/Library` を追加する。`/Applications` や内蔵ディスク全体が登録済みなら削除する。
        除外した場所のファイルは Spotlight で検索できなくなる。ホームに検索したいフォルダが
        あれば、`/Users` ではなく、それ以外のフォルダを個別に追加する
     2. `sudo mdutil -i on /System/Volumes/Data` で索引を有効にする
     3. App Store アプリが `/Applications` にあれば、数分待って `mas list` に出ることを確認する
  3. そのアカウントでアプリを入手したことがなければ、無料アプリは `mas get <App Store ID>` で
     入手し、有料アプリは App Store.app で購入する（mise が使う `mas install` は入手済みの
     アプリしか入れない）
  4. `mise bootstrap` をもう一度実行する

### コマンド

#### CLI から formula/cask を直接導入する

ワンショットで導入するだけなら `apply`、設定にも残して導入するなら `use` を使う。

```sh
# 導入するだけ（mise.toml には書き込まない）
mise bootstrap packages apply <manager>:<package>

# [bootstrap.packages] に追加して導入する
mise bootstrap packages use <manager>:<package>
```

`status`/`apply`/`upgrade`/`prune` は既に読み込まれている `[bootstrap.packages]` に対して
動くが、`use`/`import` は設定ファイルへの**書き込み**コマンドで、
`--path`（または `-g`）を指定しない限り**カレントディレクトリのローカル `mise.toml`**に書く
（デプロイ先 `~/.config/mise/config.mac.toml` にも、まして dotfiles リポジトリ側の source
（`~/dotfiles/config-mac/mise/config.mac.toml`）にも自動では書かれない）。このリポジトリは
「常に dotfiles リポジトリ（`~/dotfiles`）側の source を編集し、`[dotfiles]` で配る」
ルールなので、`use`/`import` を使うときは `~/dotfiles` で
`--path config-mac/mise/config.mac.toml` を明示するか、素直に
`~/dotfiles/config-mac/mise/config.mac.toml` を直接編集する方が確実。

#### 共通設定のエントリを特定の PC だけで外す

共通の設定（`config.mac.toml` など）が宣言したパッケージを、ある PC だけで入れたくない場合は、
その PC の `~/.config/mise/config.local.toml`（repo に置かない実ファイル。global の `config.toml` より
優先される）で同じキーに `skip = true` を書く（mise 2026.12.16 以降）。`state = "absent"` と違って何もアンインストールせず、
その PC の apply・status の対象から外れるだけになる。packages のほか files・directories・repos・
services・launchd agent/daemon などのエントリにも使える。

```toml
# ~/.config/mise/config.local.toml
[bootstrap.packages]
"brew-cask:dbeaver-community" = { skip = true }
```

```sh
# 状態確認（read-only。何も変更しない）
mise bootstrap packages status
mise bootstrap packages status --missing   # 未同期なら exit 1（CI/hook 向け）

# 実際に導入する
mise bootstrap packages apply
mise bootstrap packages apply --dry-run     # 何が実行されるかだけ確認
mise bootstrap packages apply --yes         # 確認プロンプトなし

# config に新しいパッケージを1個追加してすぐ導入（dotfiles リポジトリを明示）
cd ~/dotfiles
mise bootstrap packages use brew-cask:slack --path config-mac/mise/config.mac.toml
mise bootstrap dotfiles diff && mise bootstrap dotfiles apply

# 更新
mise bootstrap packages upgrade

# 設定にない・削除された formula を掃除（cask は未対応。後述）
mise bootstrap packages prune --dry-run
```

zabrze abbr（`config/zabrze/mise.toml`）: `mba` = apply、`mbu` = use、`mbs` = status。

macOS defaults:

```sh
mise bootstrap macos defaults status
mise bootstrap macos defaults apply
mise bootstrap macos defaults apply --dry-run
```

### `[bootstrap.settings.macos.*]` の書き方

mise 2026.11.8 で macOS の設定テーブルは `[bootstrap.macos.*]` から
`[bootstrap.settings.macos.*]` へ移った（旧表記は 2027.5.0 から警告対象）。
新表記は 2026.11.8 より古い mise では無視される（`min_version.soft` 未満なので警告が出る）。`ensure-mise-version` が soft まで self-update するので旧表記は残さない。
`[bootstrap.macos.launchd.agents]` だけは移動していない。

`[bootstrap.settings.macos.dock]` / `[bootstrap.settings.macos.finder]` /
`[bootstrap.settings.macos.keyboard]` / `[bootstrap.settings.macos.trackpad]` は
主要な設定を分かりやすいキー名で書ける friendly section。
それ以外は `[bootstrap.settings.macos.defaults]` にドメイン単位の raw key-value を書く
（値の TOML 型がそのまま `defaults write` の型に対応し、array / table も再帰的に変換される）。

```toml
[bootstrap.settings.macos.finder]
show_all_files = true
show_pathbar = true

[bootstrap.settings.macos.keyboard]
key_repeat = 2
initial_key_repeat = 15

[bootstrap.settings.macos.defaults]
"com.apple.finder" = { AppleShowAllExtensions = true, QuitMenuItem = true }
"NSGlobalDomain" = { "com.apple.swipescrolldirection" = false }
```

`defaults -currentHost` 相当のホスト固有設定は、
`[[bootstrap.settings.macos.defaults_entries]]` に `host = "current"` を指定する。
メニューバーの余白は `config/mise/config.toml`（配置先:
`~/.config/mise/config.toml`）で次のように管理している。

```toml
[[bootstrap.settings.macos.defaults_entries]]
domain = "NSGlobalDomain"
host = "current"
key = "NSStatusItemSelectionPadding"
value = 6

[[bootstrap.settings.macos.defaults_entries]]
domain = "NSGlobalDomain"
host = "current"
key = "NSStatusItemSpacing"
value = 10
```

これらも `mise bootstrap macos defaults apply` で適用する。
ログイン項目（システム設定の「一般 → ログイン項目と機能拡張 → ログイン時に開く」）は
`config.mac.toml` の `[bootstrap.settings.macos.login_items]` で宣言し、macOS defaults と一緒に適用する。

```toml
[bootstrap.settings.macos.login_items]
apps = ["/Applications/Docker.app"]
```

- 宣言に無いログイン項目は消さない（`exclusive = true` を付けると宣言外を削除する。アプリが自分で登録するものも消えるため付けない）。
- 存在しないアプリは登録に失敗する。Docker.app は `post-packages` hook で入るため full bootstrap では問題ないが、
  `mise bootstrap macos defaults apply` を単独で実行するときは先に docker-desktop を導入する。
- 状態は `mise bootstrap macos defaults status` で確認する。MDM の「管理対象のログイン項目」に入ったアプリは
  一覧に出ず、status では missing と表示される（起動はする）。

**制約**（このリポジトリで実際に踏んだもの）:

- array / table の値は設定全体を置き換える（要素単位でマージしない）。辞書の 1 キーだけを変えるときは、
  `[[bootstrap.settings.macos.defaults_entries]]` の `path` で辞書内のキーを指定する。
- `[bootstrap.macos.launchd.agents]` は実行ファイル起動用の LaunchAgent 定義で、
  `.app` バンドルを「ログイン項目」として登録するものではない。`.app` は上記の `login_items` で登録する。

## 既に brew で導入済みの状態からのマイグレーション手順

元々は `brew install` /
`brew install --cask` で直接インストールしていた。`[bootstrap.packages]` に移した後、
**同じマシンに既にインストール済みのものをどう扱うか** の手順。

### 前提: なぜ多くの場合そのまま動くか

mise の `brew:`/`brew-cask:` バックエンドは、Apple Silicon では実 Homebrew と**同じ正規
prefix**（`/opt/homebrew`）を直接読み書きする。mise が pour した formula も実 brew の
`INSTALL_RECEIPT.json` 互換の receipt を書くため、`brew list`/`brew upgrade` からも
mise 管理の formula に見える。逆に、**実 brew で先に入れていたものも mise 側から見える**
（同じ Cellar/prefix を見ているだけなので、再インストールなしにそのまま「導入済み」と
認識される）。

つまり **formula は基本的にアンインストール不要**。ただし `openssl@3`/`ca-certificates` の
ような共有依存を real brew が既に掴んでいる場合は `cannot link` で失敗することがある
（「brew で個別導入済みのパッケージと衝突する場合」参照）。cask は import/prune が未実装な
ため少し手順が異なる（後述）。

### brew で個別導入済みのパッケージと衝突する場合

すでに `brew install` で直接導入済みの環境（旧来のセットアップから移行してきた環境や、
`[bootstrap.packages]` に無い formula の依存として過去に入っていた場合など）だと、mise が
管理していないファイルがそのパスに既に存在するためリンクに失敗する。

```text
mise ERROR cannot link xz: these files already exist and were not
 created by mise or brew:
  /opt/homebrew/bin/unxz
  ...
Remove or rename them, then re-run `mise bootstrap packages apply`
```

対応手順（以下は `xz` を例にしているだけで、実際は衝突したパッケージ名に読み替える）:

1. エラーメッセージ冒頭に出ているパッケージ名（上記例では `xz`）を確認する
2. そのパッケージに依存している他の formula がいないか確認する
   ```sh
   brew uses --installed xz
   ```
3. 出力を見てアンインストール可否を判断する
   - 空（誰も依存していない）→ そのままアンインストールして問題ない
     ```sh
     brew uninstall xz
     ```
   - 何か出力される（例: `ffmpeg`）→ その formula を real brew に残す必要があるか確認する
     - 残す必要が無い／その formula ごと mise 管理に移行してよいなら、依存元も対象も
       まとめて指定してアンインストールする（`--ignore-dependencies` は依存チェックを
       スキップして対象だけを消すフラグで、依存元は自動では消えない。依存元を残したまま
       これを使うと依存元が壊れるので、依存元も一緒に指定すること）
       ```sh
       brew uninstall ffmpeg xz
       ```
     - 残す必要がある（real brew 側で使い続けたい）なら、この formula は mise 化を見送り
       `[bootstrap.packages]` から外すか、下記「real brew から mise bootstrap への本格移行」の
       手順で依存元ごと退避するかを検討する
4. アンインストールした場合は再度 bootstrap を実行する（mise 管理下でクリーンに再導入・リンクされる）
   ```sh
   mise bootstrap packages apply
   ```
5. 別のパッケージで同様のエラーが出た場合は 1〜4 を繰り返す

### real brew から mise bootstrap への本格移行（共有依存の衝突対応）

mise brew も real brew も同じ `/opt/homebrew` prefix を使う。`config.mac.toml` の
`[bootstrap.packages]` に列挙した formula を real brew 側でも個別に入れっぱなしにしていると、
`openssl@3` / `ca-certificates` / `json-c` のような共有依存を real brew が掴んだままになり、
mise 側がリンクできず前述の `cannot link` エラーになる。real brew 中心の環境から mise bootstrap
管理へ本格的に切り替える場合は、以下の手順で real brew 側から該当 formula と共有依存を退避させて
から bootstrap を実行する。

#### Phase 1. ブロッカー・移行対象を real brew から抜く

```sh
# ブロッカーになりがちな formula と、mise(brew:) に持たせる formula（＝ config.mac.toml の
# [bootstrap.packages] と同じ顔ぶれ）をまとめて real brew から外す
brew uninstall cocoapods ttyd git gnupg tig colordiff tree ffmpeg goaccess ugrep \
  coreutils findutils gnu-sed grep blueutil pinentry-mac silicon

# 孤立した共有依存を一掃（openssl@3 / ca-certificates / json-c / gettext / glib / cairo など）
brew autoremove
```

`brew uninstall` で `... is required by <X>` と出たら、`<X>` が「まだ real brew に残す何か」
なのでメモしておく（後続の判定に使う）。

#### Phase 2. 受け入れテスト

```sh
brew list --formula    # real brew に残った formula 一覧
```

後始末（★ここを飛ばすと bootstrap で再度 `cannot link` になる）:

```sh
# 古い openssl@3 の残骸を消す（autoremove は最新版しか消さない）
brew uninstall --force openssl@3
brew cleanup

# 残った設定ファイルを消す（これが最重要）
rm -rf /opt/homebrew/etc/openssl@3 /opt/homebrew/etc/ca-certificates
```

`/opt/homebrew/etc/ca-certificates/cert.pem` や `openssl@3/*` の設定ファイルが残っていると、
mise brew が自前の `ca-certificates` / `openssl@3` を導入して `cert.pem` を link しようとした際に
「file exists」で再び `cannot link` になる（本移行手順で最初に踏みやすいエラー再発ポイント）。

#### Phase 3. mise brew で入れ直す

```sh
mise bootstrap packages apply --yes
mise install
```

#### 注意点（共有 prefix ゆえの制約）

mise brew も real brew も同じ `/opt/homebrew` prefix を使うため、Phase 2 でブロッカーを抜けても、
その後 real brew 側で `brew upgrade` / `brew doctor` / `brew cleanup` を走らせると、mise が張った
リンクを「見知らぬリンク」とみなして触ってしまう可能性がある。real brew は cask（GUI アプリ）用途
に限定して使い、`brew cleanup` は慎重に実行すること。

### cask（brew-cask:）

**`mise bootstrap packages import` は cask に対応していない**
（"Cask import/prune is not implemented" — cask のアンインストール手順が app/pkg
アーティファクトに対して安全に実装できるまでの間、formula のみ対応）。手動で
`[bootstrap.packages]` に追記する。

```sh
# インストール済み cask の一覧とバージョンを確認（書き出しの元ネタ）
brew list --cask --versions
```

1. 上記の出力を見ながら `config-mac/mise/config.mac.toml`（dotfiles リポジトリの source）に
   `"brew-cask:<token>" = "latest"` を追記し、`mise bootstrap dotfiles apply` でデプロイする。
2. **read-only** で確認する（何も変更しない）:
   ```sh
   mise bootstrap packages status
   ```
   すでに導入済みの cask が `installed`/`satisfied` として認識されれば **アンインストール不要**
   （mise が同じ `<prefix>/Caskroom` を直接見て認識している）。
3. `--dry-run` で実際の挙動を確認する:
   ```sh
   mise bootstrap packages apply --dry-run
   ```
4. 結果による判断:
   - **satisfied** → 何もしなくてよい。
   - **missing 扱いだが単に再インストールしようとしている** → app-bundle 系の cask
     （`.app` を `/Applications` に展開するだけのもの）は、公式の同じアーティファクトを
     上書き展開するだけなので、基本的にアンインストール不要でそのまま `apply` してよい。
     macOS の権限許可（Accessibility 等）は bundle ID / コード署名に紐づくため、
     再インストールしても通常は保持される。アプリの設定・データは
     `~/Library/Application Support` 等にあり、`/Applications` の再展開では消えない。
   - **conflict エラー**（mise が「自分が作ったものではない」として拒否する） →
     該当の cask だけ個別に対応する:
     ```sh
     brew uninstall --cask <name>   # --zap は付けない（設定ファイルまで消えることがある）
     mise bootstrap packages apply
     ```
     全部まとめてアンインストールする必要はない。conflict が出たものだけでよい。

実行時に遭遇しうる代表的なメッセージ:

- `ERROR brew-cask:<name>: Homebrew metadata exists, but no installed Caskroom version was found` →
  mise 2026.8.14 が追加した Homebrew 管理 cask の健全性チェックで、
  `<prefix>/Caskroom/<name>/.metadata` は存在するが、同じディレクトリにバージョン
  ディレクトリが1つもない場合に出る。`/Applications/<Name>.app` の有無はこの判定条件に
  含まれないため、このメッセージだけから「アプリが Caskroom を消した」とは判断できない。
  まず削除せずに実体を確認する:

  ```sh
  caskroom="$(brew --prefix)/Caskroom/ghostty"
  find "$caskroom" -maxdepth 2 -print
  ls -ld /Applications/Ghostty.app
  brew list --cask --versions ghostty
  ```

  修復して mise 管理へ揃えるには、いったん Homebrew の管理情報を復元して
  通常 uninstall した後、mise から再導入する。`--zap` は設定も削除するため使わない:

  ```sh
  brew install --cask --force ghostty
  brew uninstall --cask ghostty
  MISE_ENV=mac mise bootstrap packages apply brew-cask:ghostty
  ```

  参考: [mise #12346](https://github.com/jdx/mise/pull/12346),
  [Homebrew の Ghostty 1.3.1 更新](https://github.com/Homebrew/homebrew-cask/commit/2fbbe9b9838c50e6a7640b4f7cfb892479f5303b)

- `WARN brew-cask:<name>: multiple Caskroom versions found; reinstall to reconcile` →
  mise の**警告**（apply 自体は続行される）。`brew cleanup <name>` や
  `brew reinstall --cask <name>` を試しても消えないことがあり（実機で確認済み）、
  そのとき `ls -la <prefix>/Caskroom/<name>/` / `.../.metadata/` を見ても実際には
  バージョンディレクトリが1つしか無いことがある（= ディスク上は正常）。つまり mise 側の
  cask バージョン検出ロジックが誤検知している false positive の可能性が高い。ユーザー側で
  直せる問題ではなさそうなので、実害が無い限り（apply が止まらない限り）無視して構わない。
- `ERROR brew-cask:<name>: unsupported artifact type <type>` →
  その cask の定義が mise の brew-cask バックエンド未対応の artifact 種別
  （[Supported artifacts](https://mise.jdx.dev/bootstrap/packages/brew-cask.html#supported-artifacts) にない型）を
  使っている場合の**エラー**。これは他の cask の警告と違い `mise bootstrap packages apply` 全体を中断させる。
  該当パッケージは `[bootstrap.packages]` から外し、`[bootstrap.hooks.post-packages]`
  （`config-mac/mise/config.mac.toml`）で `brew install --cask <name>` する例外パッケージとして扱う。
  `command_wrapper`（firefox・inkscape・yab）と `auto_updates`（firefox・keycastr など）は
  現在の mise で扱えるため `[bootstrap.packages]` に置いている。
  hook に残している例外とその理由は `config-mac/mise/config.mac.toml` のコメント参照。
- パスワードプロンプトで**止まって見える**（エラーは出ない） →
  cask のインストーラが `pkg`（Apple 標準の installer 形式）で、システムレベルの
  コンポーネント導入に sudo を要求する場合（karabiner-elements など）、mise が sudo の
  パスワードを聞く。端末で入力すれば進み、端末の無い実行では待たずに失敗する。
  private ホストの google-drive・tailscale-app は mise の brew-cask では実機で中断したため、
  `[bootstrap.hooks.post-packages]` で実 Homebrew から入れている（`HOST_ENV` で判定）。
  DMG の利用許諾（omnidisksweeper など）は mise 2026.9.12 以降は自動で処理され、止まらない。
- `ERROR brew-cask: app artifact '<Name>.app' was not found` →
  ダウンロード/展開した中に期待する `.app` が見つからない場合の**エラー**（根本原因未確認）。
  これも `mise bootstrap packages apply` 全体を中断させる。他の unsupported artifact type
  と同様に `[bootstrap.packages]` から外し `[bootstrap.hooks.post-packages]` 側の例外
  パッケージとして扱う（本リポジトリでは以前 raycast がこれに該当した。実 brew では問題なく
  インストールできることを確認済み。現在の raycast は導入対象外）。
- `ERROR failed to fetch Homebrew cask '<tap>/<name>' directly. ... HTTP status client
  error (404 Not Found)` → サードパーティ tap が Homebrew API メタデータ
  （`api/cask/<token>.json`）を公開していない場合のエラー。詳細は次項
  「サードパーティ tap の注意」参照（本リポジトリでは opencode-bar がこれに該当する）。

### サードパーティ tap の注意

`brew:`/`brew-cask:` でサードパーティ tap（例: `owner/tap/formula`）を使うには、その tap が
Homebrew API メタデータ（`api/formula/<name>.json` / `api/cask/<token>.json`）を実際に
公開している必要がある（`brew tap-new` が生成する GitHub Actions で自動生成されるのが典型）。
古い/小規模な tap では未対応なことがあり、その場合 `mise bootstrap packages apply` は
インストールできずに失敗する。

ただし mise 2026.10 時点では、API メタデータが無くても `[bootstrap.brew.taps]` に tap を
宣言しておけば tap 内の `Formula/*.rb`・`Casks/*.rb` を直接読んで導入できるケースがある。
`thock`（`kamillobinski/thock`。formula から cask に移行済み）は
API メタデータ（`api/...json`）が 404 だが、`mise bootstrap packages apply` で
新規導入できることを実機で確認したため `[bootstrap.packages]` に置いている。
`opencode-bar`（`opgginc/tap`）も `api/cask/opencode-bar.json` は 404 だが、こちらは
tap を宣言しても `mise bootstrap packages apply` が `api/cask/opencode-bar.json` の取得失敗で
止まり、tap 内の `Casks/*.rb` の直接読み込みにフォールバックしなかったため
`post-packages` hook 側に残した（API 404 だけが理由ではない。mise 更新時に再検証する）。
`post-packages` hook 側では `brew tap` を先に打たず `brew install owner/tap/<name>` の完全修飾名で
インストールしている（Homebrew の tap trust: `brew tap` 後の短縮名インストールは
未信頼 tap で失敗しうるが、完全修飾名はその項目単体を暗黙に信任するため安全）。
**`mise bootstrap packages apply` の失敗はそのまま `mise bootstrap` 全体を止める**ため、
未確認の tap を安易に `[bootstrap.packages]` に入れると、bootstrap 全体を壊すリスクが
ある。追加する場合は先に `mise bootstrap packages apply --dry-run` で個別に検証してから。

# chezmoi から mise dotfiles への移行

## 結論と実際の移行結果

2026-09-08（mise 2026.9.2）に、dotfiles の配置を chezmoi から mise の `[dotfiles]` へ移行しました。
契機は [mise 作者の記事](https://jdx.dev/posts/2026-09-07-dotfiles-that-save-themselves/)です。
現在の設定と操作は[次章](#mise-dotfiles-基本的な使い方)を参照してください。

移行で変わった点:

| 対象                   | 現在の扱い                                                                                                                |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| 配置元                 | `~/dotfiles` を clone し、checkout のルートで `mise bootstrap` を実行                                                     |
| 配置定義               | `mise.toml`・OS 別の `mise.<ENV>.toml` の `[dotfiles]`。`config/`・`local/` などをそのまま配布                            |
| 実行属性・権限         | `copy`・`template` は source の権限を引き継ぐ。source 側で `chmod` や `git update-index --chmod=+x` を使う                |
| 除外・OS 分岐          | 明示したファイルだけを配布。ディレクトリ配布の `exclude` と OS 別設定で振り分ける                                         |
| テンプレート           | Go template から Tera へ変更。`exec()` は失敗すると停止するため、失敗を許容するコマンドだけ `\|\| true` で保護            |
| Windows アプリへの配置 | `$HOME` 外は `[dotfiles]` の対象外。`bootstrap:dotfiles:sync-mac`・`bootstrap:dotfiles:sync-windows` の対話式タスクで処理 |
| `~/.zshenv`            | `[dotfiles]` で直接配置。専用のリンク作成スクリプトは不要                                                                 |

bootstrap と Git hook の制約:

1. **設定の配置と bootstrap は別プロセスで実行する。** 新しく配置した global config を同じプロセスでは読み直さないため、
   [セットアップ](setup.md)のとおり先に `mise bootstrap dotfiles apply` を実行する。
2. **hook は `mise bootstrap` の明示実行時だけ動く。** `mise install` 単体では gh 認証などを行わない。
   `pre-tools` と `post-dotfiles` は `scripts/bootstrap-tools-install.sh` で gh 認証後に global・repo の順でツールを導入する。
   単独実行は `mise run bootstrap:tools:install`。
3. **`pre-tools` の install と native tools フェーズの install は重複する。** token はどちらのプロセスも
   global config の `github.credential_command`（`gh auth token`）で取れるが、global scope を repo 直下より先に
   install する順序（global の lockfile に entry を入れるため）を保つために hook 側の install を残している。
   2回目は導入済みツールの確認だけになる。macOS ではスクリプトが `ulimit -Sn 10240` に引き上げ、
   npm backend の `Too many open files` を防ぐ。手動 install 時も必要に応じて引き上げる。
4. **自動・手動 apply タスクは operation checkpoint を無効化する。** `MISE_HISTORY_ENABLED=0` により、
   大量ファイルの走査と history-watch の lock 待ちを避ける。`save`・history-watch・full bootstrap・素の `dotfiles apply` は
   history を維持する。APM/rulesync の `post-dotfiles` 同期は実行する。
5. **global task は `mise --cd "$HOME" run ...` で呼ぶ。** project 側の `task_config.includes` は global の includes を継承しない。
   `post-dotfiles`・`post-tools` の APM/rulesync 同期もこの形で呼ぶ。タスク内からの呼び出しは実行コンテキストを引き継ぐ。

`post-merge` の自動 apply は更新されたツールも導入します（`AI_AGENT` 設定時は job を skip）。
`post-checkout` は `DOTFILES_SKIP_TOOLS_INSTALL=1` で install だけを省きます。
mise の self-update は bootstrap hook ではなく `lefthook.yml` の `post-merge` で行います。

chezmoi 用 abbreviation（`config/zabrze/chezmoi.toml`）と `lazychezmoi` は残しています。
lazygit・tmux/zsh・nvim から使う既存の操作に mise の直接の代替がないため、`aqua:twpayne/chezmoi` も維持します。
mise 版の lazychezmoi 相当を作るか、汎用 git TUI で代替するかは未決定です。

# mise dotfiles 基本的な使い方

`mise bootstrap dotfiles`（`[dotfiles]`）の実践的な使い方。以下は実際に mise 2026.9.2
バイナリで動作確認済み。旧 `mise dotfiles`（サブコマンドなし版）は deprecated
（2028.2.0 で削除予定）なので、必ず `mise bootstrap dotfiles` を使うこと。

## mise 自体の必要バージョン（`min_version`）

`mise.toml` と `config/mise/config.toml` の `min_version` は `{ soft, hard }` の表形式で書く。

```toml
min_version = { soft = "2026.9.16", hard = "2026.9.16" }
```

| 手元の mise             | mise の挙動                                              | dotfiles 側の動き                                                                                                    |
| ----------------------- | -------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `soft` 以上             | 何も出さない                                             | 何もしない                                                                                                           |
| `hard` 以上 `soft` 未満 | `mise version X is recommended` の WARN を出して続行する | lefthook の `ensure-mise-version`（`post-merge`/`post-checkout`）が `soft` まで self-update する                     |
| `hard` 未満             | `mise version X is required` のエラーで止まる            | lefthook は `mise exec` 経由で起動するため hook ごと失敗する。手動で self-update する（[setup.md](./setup.md) 参照） |

- `soft` は推奨バージョン。Renovate が jdx/mise のリリースに合わせて上げる。`scripts/ai-session-setup.sh`
  が新しく入れる mise もこのバージョンになる。
- `hard` はその設定ファイルを読める最古のバージョンに留め、設定で新しい機能を使うときだけ手で上げる。
  mise は未知のキーを黙って無視するため、古い mise で読めても機能が効いているとは限らない。
  上げるときは使う機能が入ったバージョンを mise の CHANGELOG で確かめる。
  - `mise.toml`: 2026.9.16（`mise.lock` の `lockfile_version = 3` を読める最古のバージョン。2026.9.15 は
    `unsupported lockfile version 3` で lockfile を読めない）。
  - `config/mise/config.toml`: 2026.9.12（この値は global config 群すべてに効く。`config.mac.toml` の
    独自 tap の cask は、2026.9.10 の tap formula/cask 評価の修正と 2026.9.12 の third-party cask の
    `staged_path` 対応を前提にする。current-host の macOS defaults（2026.9.5）など、ほかの機能はこれより古いバージョンで入っている）。
- Renovate の regex は `min_version = { soft = "..."` の形にだけ一致し、`hard` は一致範囲に入らない。
  `hard` を先に書くと一致せず、`soft` も更新されなくなるので、必ず `soft` を先に書く（regex を `hard` まで
  広げないのは、`soft` と `hard` が同じ値のとき一致範囲内の `hard` も置換されるため）。

## 設定の書き方

`[dotfiles]` はターゲットパス（`~/` 始まりか絶対パス）をキーにした宣言的な TOML。

```toml
[dotfiles]
"~/.zshrc" = { source = "config/zsh/.zshrc", mode = "copy" }
"~/.config/starship.toml" = { source = "config/starship.toml", mode = "copy" }
"~/.zshenv" = { source = "templates/zsh/.zshenv.tera", mode = "template" }
```

`source` は相対パスの場合、**その `[dotfiles]` を定義している設定ファイル自身のディレクトリ**
から解決される（`dotfiles.root` を設定しなくても動く。設定すればさらに source を
まとめられる）。カレントディレクトリではない点に注意。

## 4つの配置モード

| モード         | 動作                                                                                               |
| -------------- | -------------------------------------------------------------------------------------------------- |
| `symlink`      | source へのシンボリックリンクを作成（デフォルト）。ディレクトリ全体も可                            |
| `symlink-each` | ディレクトリ内の各ファイルを個別に symlink（対象ディレクトリの他ファイルは触らない）               |
| `copy`         | source の内容をコピー。**パーミッションビット（実行属性・0600 等）も source からそのまま引き継ぐ** |
| `template`     | Tera テンプレートとしてレンダリング                                                                |

実行可能スクリプトは、**source ファイル自体に `chmod` しておけば `copy`/`template` が
そのまま反映する**（これは実機で `chmod 755`/`chmod 600` した source を copy させて
確認済み）。ただし Git が記録するのは実行属性だけで、`0600` などの読み取り権限は保持しない
（checkout 後の権限は umask で決まる）。秘密の値を埋め込むテンプレートなど、所有者だけに読ませたい配置先には
`permissions = "0600"` を指定する。

```toml
[dotfiles]
"~/.local/share/vicinae/snippets/snippets.json" = { source = "templates/vicinae/snippets.json.tera", mode = "template", permissions = "0600" }
```

### ディレクトリ単位で宣言する（ブランケットコピー）

`target` はファイルだけでなく**ディレクトリ**も指定でき、`copy`/`symlink` は
ディレクトリを渡すと中身ごと再帰的に配置する。
`"~/.local" = { source = "local", mode = "symlink-each" }` のように宣言すると、
**source ディレクトリに物理的に存在するファイルは何であれ、TOML に書いていなくても
全部配置される**。一部だけ除外したい場合は、ディレクトリを walk する
`copy`/`symlink-each` エントリの `exclude`（glob の配列）を使う（chezmoi の
`.chezmoiignore` 相当。`~/.config` の symlink-each エントリで使用中。`mise.toml` の
`min_version.hard`（2026.9.16）より古い 2026.9.2 でも同じ仕様の `exclude` があることを mise の該当タグの docs で確認済み）。`/` を含まない
パターンは任意のパス要素に、含むパターンは source root 基準でマッチする。先頭 `/` で
root に固定する書き方は mise 2026.9.15 以降でしか効かないため使わない。

本リポジトリではこれを逆手に取り、以下の方針でリポジトリのディレクトリ構成そのものを
「ブランケットコピーしてよい形」に揃えた（`~/.local`・`~/.apm`・`~/.aws`・`~/.claude`・
`~/.codex` は同じディレクトリ構成のまま symlink-each で、`~/.config` は track と `exclude`
付きの symlink-each の併用で配置している。詳細は後述の「target → source の逆方向ワークフロー」
参照）:

- **配ってよいファイルだけを置く専用ディレクトリを決め**、`mise.toml`（共通）から
  `"~/.local" = { source = "local", mode = "symlink-each" }`（`~/.apm` 等も同じ）
  のように1行でまとめて配る。
  これで `[dotfiles]` は194行→11行（当時の `~/.config` 込みの数字）まで縮んだ。
- **テンプレート**（Tera）が要るファイルは配布元ディレクトリの外、`templates/` に隔離する
  （配布元ディレクトリ配下に置いたままだと、ブランケット copy が未レンダリングの
  `.tera` をそのまま巻き込んでコピーしてしまう不具合を実機で確認したため。`mode` が
  違うファイルは同じディレクトリに同居させられない）。
- **OS 限定で copy のまま配りたいファイル**は別ツリー（本リポジトリでは
  `config-mac/`・`config-linux/`）に隔離し、`mise.mac.toml`/`mise.linux.toml` 側から
  個別に `mode = "copy"` で宣言する。**共通ブランケット側と同じキーを OS 側で
  再宣言してはいけない**——「共通ブランケットのマージ」ではなく完全な**上書き**になり、
  共通側が一切配置されなくなる（同じキーが複数の merge される config ファイルに
  出てきたときの挙動として実機で確認済み。詳細は下記コラム参照）。ただし
  「同一キー = 上書き」に抵触するのはあくまで**全く同じキー**を再宣言した場合の話で、
  **より具体的な別キーなら、共通ブランケットの target ディレクトリと物理的に
  重なっていても、両方の `mode = "copy"` エントリの出力が破壊的な削除なしにそのまま
  共存する**ことを実機で確認済み。そのため OS 限定ファイルは 1 ファイルずつではなく、
  ディレクトリ単位でまとめて宣言してよい。今後そのディレクトリにファイルを追加しても
  `[dotfiles]` 側の追記が不要になる。
  本リポジトリでは mise 自体の tool/config pin（`config-mac/mise`）と
  vicinae を `mise.mac.toml`、autohotkey を `mise.linux.toml` で宣言している。
  （一時期は track mode の `~/.config` へ pre-dotfiles hook で「無いものだけ」seed する
  運用にしていたが、`config/` の更新が既存ファイルへ反映されないため、`config/` の
  各ファイルへ symlink-each でリンクを張る双方向の構成に変えた。）
- **絶対に配りたくないファイル**（旧 chezmoi の `.chezmoiignore` で丸ごと除外していた
  もの。例: `vscode`/`dbeaver`/`rclone`/`karabiner-ts`/`raycast`/
  `rectangle`/`vimium`）は `unmanaged/` に置く（`[dotfiles]` が配布しない、という
  用途を名前で表している）。`raycast`/`rectangle` はアプリ自体の Import 機能で
  手動反映する想定（`.rayconfig` はバイナリで diff できないため。docs/raycast.md
  参照）。`unmanaged/` のものは track mode の対象にもならない（track は `config/`・
  `config-mac/`・`config-linux/` に存在する名前だけを include する。後述）。

> **同一キーの merge は上書き、別キーは並存する（実機で確認済みの挙動）**
>
> ある config ファイルに `"~/.foo" = {...}` を書き、別の merge される config ファイルに
> **同じキー** `"~/.foo" = {...}` を書くと、後者だけが有効になり前者は消える
> （片方が勝つ、足し算にならない）。一方、`"~/.foo" = {...}`（ブランケット）と
> `"~/.foo/bar" = {..., mode="template"}`（specific、別キー）を**同じファイル**に
> 書いた場合はどちらも適用される（ブランケットが丸ごとコピーした後、specific な
> キーが該当ファイルだけレンダリングし直す）。ただし前述のとおり、ブランケット側の
> source に `.tera` の生ファイルが物理的に存在していれば、それも未レンダリングのまま
> 一緒にコピーされてしまう点は変わらない。だからテンプレートは物理的に隔離するのが
> 結局いちばん安全（この規則は copy 同士に限らず、track と copy が入れ子になる場合にも
> 同様に成り立つ。前節参照）。

このパターンが使えるのはリポジトリの物理レイアウトを「配ってよいものと配ってはいけない
ものが同じディレクトリに混在しない」ように整理できるときに限る。既存の chezmoi リポジトリを
移行する場合、最初から完全に整理された状態にはならないことが多いので、
「まずは1ファイルずつ個別宣言 → 均質なディレクトリだけ集約 → 最終的に例外を
物理的に追い出してブランケット化」の順で段階的に進めるのが安全（このリポジトリも
実際にその3段階を踏んだ）。

## テンプレート（Tera）

Go template（chezmoi）とは別のエンジンなので構文の書き直しが要る。

```tera
{% if os() == "macos" %}
  helper = osxkeychain
{% else %}
  helper = manager
{% endif %}
```

主な関数:

- `os()` → `"macos"` / `"linux"` / `"windows"`、`arch()`、`os_family()`
- `env.HOME` / `get_env(name="X", default="Y")` — 環境変数
- `exec(command="...")` — シェルアウトして標準出力を文字列として埋め込む。
  **`set -e` 相当で動くため、失敗しうるコマンドは必ず `|| true` 等でガードする**
  （例: `exec(command="command -v brew 2>/dev/null || true")`。ガードを忘れると
  `mise bootstrap dotfiles status`/`diff`/`apply` が軒並み `failed to render template`
  で失敗する）
- `path is file` / `is dir` / `is exists` — パス存在判定
- `exec()` は `status`/`diff`/`apply` では実行されるが、`--dry-run` では実行されず
  `(if changed)` 扱いになる（副作用のあるコマンドを `exec()` に書かないこと）

## OS 限定のファイル

chezmoi の `.chezmoiignore` OS 条件分岐に相当する「このファイルは特定 OS でだけ配る」
は、`[dotfiles]` エントリの中では表現できない（同一キーへの複数エントリや `os`
フィールドは whole-file エントリでは未対応 — `variants` フィールドは `mode = "track"`
専用）。代わりに mise ネイティブの `mise.<ENV>.toml` オーバーレイ（`MISE_ENV` に応じて
自動マージされる設定ファイル）に振り分ける。本リポジトリでは:

```sh
mise.toml        # 共通（全 OS で配る）
mise.mac.toml     # MISE_ENV に "mac" を含むときだけ追加で読まれる
mise.linux.toml   # MISE_ENV に "linux" を含むとき、または Linux 上で追加で読まれる
```

`.miserc.toml` の `auto_env = true` で、OS 名（`linux` / `macos`）に対応する設定ファイルを追加で読んでいる。
`MISE_ENV` 自体や `{{ mise_env }}` に OS 名が追加されるわけではない。
mise 2026.12.0 から、`MISE_ENV` に `linux` を含まない Linux（devcontainer・sbx・`HOST_ENV` 反映前の
ホスト）では `mise.linux.toml` について「2027.6.0 から自動で読み込む」警告が mise の実行のたびに出るため、
既定になる挙動を先に有効にした。macOS の OS 名は `macos` なので `mise.mac.toml` は今まで通り `MISE_ENV=mac`
で読まれる。project の `auto_env = true` は global の `config.linux.toml` なども読み込ませる。
mise 2026.12.16 からは distro 系統（`/etc/os-release` から判定。Ubuntu・Debian は `debian`）と WSL の
`config.debian.toml`・`config.arch.toml`・`config.fedora.toml`・`config.alpine.toml`・`config.suse.toml`・
`config.wsl.toml`（と同名の `mise.<名前>.toml`・lockfile）も読む。優先度は
`unix` < `linux` < distro < `wsl` < `linux-x64` の順。devcontainer・sbx は Debian 系なので、
Debian 系の Linux だけ・WSL だけに効かせたい設定はこれらのファイルに置ける（本リポジトリには今は無い）。
これらの名前は auto_env の予約名なので、別の用途の設定ファイルに付けない。
`config.mac.toml` やロール別の設定は引き続き `MISE_ENV` で選ぶ。

実際に読み込まれた設定ファイル・ツール・タスク・lockfile は `mise status`（2026.12.11 以降。read-only）で
まとめて確認できる。trust されていない設定は読まずに skip と表示するので、`MISE_ENV` や trust の
食い違いの切り分けに使う。

同一ファイル内で OS ごとに**内容の一部だけ**変えたい場合（1ファイルは常に配るが
中身が違う）は、この振り分けではなく Tera テンプレートの `{% if os() == ... %}` を使う。

## よく使うコマンド

```sh
# 現在の状態を確認（read-only。テンプレートは実際にレンダリングして差分検知する）
mise bootstrap dotfiles status
mise bootstrap dotfiles status --missing   # 未同期なら exit 1（CI 向け）

# 差分を表示
mise bootstrap dotfiles diff

# 適用（デフォルトは衝突を拒否する。--force で強制上書き。2026.12.16 以降、--force で置き換えた
# 既存のファイル・ディレクトリは state ディレクトリの dotfiles-backups/<時刻>/ へ退避される）
mise bootstrap dotfiles apply
mise bootstrap dotfiles apply --dry-run
mise bootstrap dotfiles apply --force --yes

# 特定 target だけ適用
mise bootstrap dotfiles apply "~/.zshrc"

# 管理対象を外す（target のファイルは残したまま [dotfiles] エントリだけ削除する場合は
# 手動で設定を編集。target のファイル自体を消して未管理に戻す場合）
mise bootstrap dotfiles unapply "~/.zshrc"
```

`mise bootstrap`（`[dotfiles]` 単体でなく bootstrap 全体）を実行すると、
`packages → ... → repos → dotfiles → shell-activate → ... → tools → ...` の
1フェーズとして自動的に `mise bootstrap dotfiles apply` 相当が実行される
（`pre-dotfiles`/`post-dotfiles` フックで前後に処理を挟める）。

## 「target → source」の逆方向ワークフロー（track/save/history）

`[dotfiles]` の whole-file エントリ（symlink/copy/template）は「source を編集して
apply で配る」chezmoi と同じ片方向モデルだが、mise にはこれとは別に **配置済みファイルを
直接編集し、その変更を自動で記録する**運用（`mode = "track"`）もある。ブログ記事の
"self-saving" の核心はこちら。本リポジトリでは `~/.config` のうち `config/`・`config-mac/`・
`config-linux/` 直下に存在する名前と同名のもの（apm/claude/codex/local は主に tool 管理で
history の恩恵が薄いため対象外）に採用した。名前だけで選ぶため、`hunk/extensions` や
他 OS 専用のディレクトリのように symlink-each の exclude・OS 別 overlay で配っていないものも、
`~/.config` 側に実在すれば track される。

### 実機で判明した制約

- **track エントリは global config（`~/.config/mise/config.toml` 等）でしか有効にならない。**
  project config（このリポジトリの `mise.toml`）に書くと
  `tracking is enrolled from the global configuration only, ignoring entry`
  という warning とともに無視される（実機確認済み）。本リポジトリでは
  `config/mise/config.toml`（`~/.config/mise/config.toml` へ deploy される git source）と、
  apply 時に生成する `~/.config/mise/conf.d/history-track.toml`（global config の conf.d も
  global 扱いになることを実機確認済み）に track を書くことで、通常の `[dotfiles]` copy と
  同じ「git で編集 → deploy」の流儀を保ったまま track を宣言している。
- **`~/.config` 丸ごとの track（`"~/.config" = { mode = "track" }`）はやめた。**
  repo 管理外のアプリの状態・キャッシュ等まで含めて `~/.config` 全体を walk・snapshot
  するため、history-watch が数十秒 operation lock を握り、`mise bootstrap packages use`
  のような history を使う操作が既定の30秒待ちの後
  `another history operation is running` で頻繁に失敗していた
  （待ち時間は `config/mise/config.toml` の `history.lock_wait = "2m"` で延ばしている）。現在は
  `templates/mise/history-track.toml.tera` が apply 時に `config/`・`config-mac/`・
  `config-linux/` 直下を列挙し、ディレクトリは `"~/.config"` entry の
  `include = ["<name>/**", ...]`、直下のファイル（`.czrc`）は個別の track entry として
  生成する。repo にディレクトリを足しても、配置のために実行する apply で再生成される
  ため track 設定を手で書き換える必要は無い。
  - include のパターンがすべて `/` を含む場合だけ、mise は該当ディレクトリだけを walk
    する（`mise bootstrap dotfiles paths --json` の `searched_partially: true`）。
    `.czrc` のような `/` を含まないパターンを1つでも混ぜると `~/.config` 全体を walk
    するようになるため（実機確認済み）、直下のファイルは include に入れない。
  - include はグロブの `{a,b}` 展開に対応せず、`[dotfiles]` の値は Tera テンプレートとして
    描画されない（いずれも実機確認済み）。そのため global config 自体ではなく、
    template mode で生成する conf.d のファイルで列挙している。
  - 同じキー `"~/.config"` を `config/mise/config.toml` 側にも書くと片方で上書きされる
    ため、そちらには書かないこと。
- **track には source からの配置が無い。** 追跡対象が存在しない場合は
  「存在するようになったら追跡する」だけで待機し、内容を生成してはくれない
  （`mise bootstrap dotfiles track` を実行しても同様）。history-watch は 2026.12.18 から
  存在しない追跡対象を 1 分ごとに確かめるため、作成時のファイルイベントを取りこぼしても約 1 分で保存される。本リポジトリでは
  `"~/.config"` を track に加えて `{ source = "config", mode = "symlink-each" }` でも
  宣言し（`mise.toml`、OS 別 exclude は `mise.mac.toml`/`mise.linux.toml`）、
  `~/.config` 配下に `config/` の各ファイルへのシンボリックリンクを張っている。
  実体は repo 側にあるため、`~/.config` 側の編集も repo の作業ツリーに直接反映される
  （双方向）。以前は pre-dotfiles hook で「無いものだけ」を一度きり seed していたが、
  `config/` 側の更新が既存ファイルへ反映されないため廃止した。
  - 既存の実ファイルをリンクへ置き換えるには `mise bootstrap dotfiles apply --force` が
    必要（初回移行時。`--force` 前に `diff -ru ~/dotfiles/config ~/.config` 等で
    `~/.config` 側だけにある編集を repo へ取り込んでおくこと）。target 引数で
    `"~/.config"` と指定すればこのエントリだけに force を閉じられる（後述の `~/.local` の
    項参照。まとめて `apply --force --yes "~/.config" "~/.local" "~/.aws"` と書いてもよい）。
  - 保存時に「一時ファイルへ書いて rename」するアプリは、リンクを実ファイルで
    置き換えてしまう。その場合は repo との同期が切れ、次の apply が conflict になるため、
    差分を repo へ取り込んでから `--force` で張り直す。
  - mise の history は symlink をリンクとして記録する（中身は記録しない）ため、
    リンク化したファイルの変更履歴は repo の git で追う。
- **`~/.local` も同じ理由で `copy` → `symlink-each` に変えた**（`local/bin` のスクリプトを
  `~/.local/bin` 側で直接直してもそのまま repo の作業ツリーへ入る）。既存環境には copy 時代の
  実ファイルが `~/.local/bin` に残っているため、**移行時に一度だけ force が必要**:

  ```sh
  # 1) ~/.local 側だけにある編集が無いか確認する（管理外の share/state は除外）
  diff -ru "$PWD/local" "$HOME/.local" | grep -v '^Only in .*/\.local[/:]'
  # 2) このエントリだけを対象に置き換える
  mise bootstrap dotfiles apply --force --yes "~/.local"
  ```

  `~/.config` も一緒に移行するなら target を並べる
  （`apply --force --yes "~/.config" "~/.local" "~/.aws"`）。その場合は `MISE_ENV` が解決済みである
  ことを確かめること（通常は `~/.zshenv` が `HOST_ENV` から導出する）。未設定のまま
  `~/.config` を force すると `mise.mac.toml`/`mise.linux.toml` の OS 別 exclude が読まれず、
  他 OS 向けのファイルまでリンクしてしまう。新規マシンの初回適用のように `HOST_ENV` が
  まだ無い段階では `MISE_ENV=mac`（または `linux`）を明示する（docs/setup.md 参照）。

  target 引数を付けると force の影響をそのエントリに閉じられるので、他エントリの
  ライブ編集を巻き込まない。target は前方一致ではなく、「宣言したキーそのもの、または
  解決後の絶対パス」と照合される。mise 2026.12.19 からは `copy`・`symlink-each` の
  グループやディレクトリエントリの中のファイル・ディレクトリも指定でき、その path だけが
  `apply`・`diff`・`status` の対象になる（例: `mise bootstrap dotfiles apply ~/.config/agentsview`。
  [#17567](https://github.com/jdx/mise/pull/17567)・[#17585](https://github.com/jdx/mise/pull/17585)）。
  2026.12.18 以前はこの指定が `no dotfiles matched target filter` で失敗する。
  また 2026.12.19 から、複数の target のうち 1 つでも一致しなければコマンド全体が失敗し、
  `apply` は何も書かない（以前は一致しない target を黙って無視していた）。
  移行では `~/.local` 配下をまとめて置き換えるため、個別ファイルではなく `"~/.local"` と書く。
  `mise bootstrap` を1コマンドで流す場合、同じ役割のフラグ名は `--force-dotfiles` に
  なる（`apply` サブコマンドは `-f`/`--force`、トップレベルの `mise bootstrap` は
  `--force-dotfiles`）。移行が済めば実ファイルは残らないので、以降の apply に force は
  不要。

- **track 対象木の中に、より具体的なキーの copy entry を入れ子にしても安全に共存する。**
  `"~/.config" = track` と `"~/.config/mise" = copy` を同時に宣言した場合、
  `~/.config/mise` 配下は copy 側が排他的に管理し、それ以外の `~/.config` 配下は
  track 側が管理する（実機確認済み。現在は `~/.config/mise` も `~/.config` の
  symlink-each に含めている）。**同じ target path を track と copy の
  両方でカバーすると、copy 側の再適用が track 側のライブ編集を上書きする**
  （実機で確認済み。上書きされた編集は `mise bootstrap dotfiles rollback <path>` で
  復元できる）。
- **`status`/`diff`/`apply` は track エントリに対してはほぼ no-op**（state は常に
  `applied` ではなく `tracked` になる）。差分レビューは `bootstrap:dotfiles:diff`
  （`tasks/bootstrap.toml`）ではなく次項の `history diff` を使うこと。

### 使い方

```sh
# ローカルのhistory状況を確認する（追跡entry数・checkpoint数・直近checkpointの内容・
# 自動保存serviceが動いているか・origin接続先の有無、をまとめて表示する）
mise bootstrap dotfiles status

# 変更を今すぐチェックポイントとして保存する（mise run bootstrap:dotfiles:history-save）
mise bootstrap dotfiles save

# 変更履歴を辿る（mise run bootstrap:dotfiles:history-log）
mise bootstrap dotfiles history

# working tree と最新 checkpoint の差分（行単位、mise run bootstrap:dotfiles:history-diff で delta へ pipe）
mise bootstrap dotfiles history diff --patch

# 2つの checkpoint 間の差分
mise bootstrap dotfiles history diff 11 12 --patch

# 巻き戻す
mise bootstrap dotfiles rollback ~/.config/some/file
mise bootstrap dotfiles undo
```

自動保存（変更のたびに自動でチェックポイントを取る）は
`[bootstrap.services.mise-history] builtin = "history-watch"`（`mise.toml` 参照）で
宣言済みで、`mise bootstrap` の一部として自動的に有効化を試みる
（内部的には `mise bootstrap services apply` 相当。systemd user manager が無い環境
（一部のコンテナ等）では skip されるだけで bootstrap 全体は失敗しない）。
有効化されていない状態では `mise bootstrap dotfiles save` を手動実行するまで
記録されない。
history watcher だけを有効化し直すときは、他の bootstrap 項目に触れずに
`mise bootstrap services apply mise-history` で適用できる（2026.12.10 以降。
`[bootstrap.services]` に無い名前を渡すと何も変更せずに失敗する）。

### 複数マシン間での history 同期（origin）

checkpoint の実体はデフォルトでは各マシンのローカルにしか無い。複数マシンで
共有したい場合は、このリポジトリ（`ryo246912/dotfiles`）とは**別の**専用 git
リポジトリを用意し、各マシンで一度だけ接続する。接続先は `mise bootstrap dotfiles
origin set`（`--remove` で解除）でのみ設定でき、config ファイルに直接書く手段は無い
（`origin --help` 参照）。書き込み先も `[history.origin]` として machine-local に
なり、git 管理される `mise.toml`/`config/mise/config.toml` 側には残らないため、
マシンごとに実行が必要。

history 同期専用の **private** リポジトリ `ryo246912/dotfiles-history` を使う:

```sh
mise bootstrap dotfiles origin set https://github.com/ryo246912/dotfiles-history.git
```

未接続の場合は `mise bootstrap dotfiles status` の末尾に
`Setup repository: none` と表示される。

`config/mise/config.toml` の `[history]` で `git_name = "{hostname}"`・`git_email = "mise@{hostname}"`
を設定し、history のコミットの作者をマシンのホスト名にしている（既定は全マシン共通の
`mise <mise@localhost>`）。GitHub のコミット一覧でどのマシンの変更か分かる。既存のコミットは変わらない。

**privateリポジトリで問題ないか:** 公式ドキュメントが明記している:

> "Use a private repository: synchronization sends earlier checkpoints too,
> so temporary edits can become part of the shared history."

つまり private リポジトリが前提の推奨構成であり、それ自体は追加の暗号化を必須と
していない。ただし「過去の checkpoint も丸ごと送られる」ため、一時的にせよ
secretを書いてcommitしてしまった履歴がある場合、後で消しても history 経由で
残り続ける点に注意（本リポジトリの track 対象 — `~/.config`、ghostty/
git/mise の各 config、`~/.zshenv`、`apm.yml`/
`apm.lock.yaml`、`claude/settings.json`、`codex/config.toml`/`hooks.json` —
はいずれもsecretを直接書く想定のファイルではないため、通常はこの懸念に当たらない）。
`dotfiles-history` リポジトリ自体を**private** のまま運用し、他人に共同管理者
権限を与えないこと。
secretを含むファイルを新たに track する場合は、`encrypt = true` +
`[history.encryption].recipients` を最初の checkpoint から設定すること
（後から暗号化しても、それ以前の平文履歴は残る）。

## GitHub トークン（`github.credential_command`）

`aqua:` と `github:` の backend は GitHub API を使うため、token なしでは rate limit で install が途中から失敗する。
global config（`config/mise/config.toml`・`config/devcontainer/mise.toml`）の
`github.credential_command = "gh auth token"` で、mise が必要なときに gh から token を取る。
以前の `GITHUB_TOKEN=$(gh auth token) mise install` のように手で渡す必要はない。

- mise は `GITHUB_TOKEN` などの環境変数を先に見て、無いときだけこのコマンドを実行する。
  失敗したり何も出力しなかったりしたときは次の取得方法へ進むだけで、install 自体は止めない。
- 既定で有効な `github.gh_cli_tokens` は gh の `hosts.yml` しか読まない。gh が token を
  OS の keyring（macOS の Keychain など）に保存している環境では `hosts.yml` に token が無く、
  `gh auth token` を経由しないと取れない。
- `credential_command` は global_only の設定なので、repo 直下の `mise.toml` には書けない。
  `~/.config/mise/config.toml` が配置される前（`dotfiles apply` 前）の mise には効かない。

| 環境                              | gh と認証の経路                                                            | mise が token を得る方法                                                                                                                    |
| --------------------------------- | -------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| macOS ホスト                      | mise で入れた gh（`aqua:cli/cli`）。token は Keychain                      | `credential_command`。`scripts/bootstrap-tools-install.sh` は gh が未ログインなら `gh auth login` を促し、それでも token が無ければ中断する |
| Linux ホスト                      | 同上。keyring が無ければ token は `hosts.yml`                              | `credential_command`（`gh_cli_tokens` でも取れる）                                                                                          |
| devcontainer（実行時）            | `remoteEnv` の `GH_TOKEN` と mount した `~/.config/gh`                     | `credential_command`（`gh auth token` が `GH_TOKEN` を返す）                                                                                |
| devcontainer / sbx（image build） | gh は未ログイン                                                            | build secret から `GITHUB_TOKEN` を export する（`Dockerfile`・`Dockerfile.sandbox`）。環境変数が優先されるので gh は呼ばれない             |
| sbx（実行時）                     | `~/.config/gh` は mount しない。token はホスト側プロキシが送信時に注入する | `gh auth token` は失敗し、mise は次の方法へ進む（API リクエストにはプロキシが token を付ける）                                              |

zizmor（`lint:action`）や Renovate の dry-run（navi cheat）は mise を通さず token を読むので、
`GH_TOKEN=$(gh auth token)` などを今もそのまま渡している。

## provenance の再検証（`paranoid = ["provenance"]`）

global の `config/mise/config.toml` と devcontainer の `mise.toml` で `paranoid = ["provenance"]` を有効にしている。
paranoid の 4 カテゴリのうち provenance だけを選び、次の挙動になる。

- `locked_verify_provenance` が有効になり、install のたびに backend の provenance 検証（SLSA・Cosign・Minisign・
  GitHub attestations）をやり直す。`mise.lock` に記録した結果を使い回さない。導入済みの tool は再検証しない。
- mise-versions が「attestation なし」と答えた artifact は GitHub に確認してから検証を省く（artifact ごとに
  GitHub API を 1 回使う。token は `github.credential_command` で取る）。
- `npm:` は `npm.provenance` の値に関係なく Sigstore 検証を続け、aube 以外の package manager や checksum だけで
  固定した archive など、検証できない install は失敗する。provenance の無い package は、`mise.lock` が
  provenance の repository を固定していない限りそのまま入る。

`config`（project config の内容 hash で trust）・`env_files`・`plugins` は入れていない。`config` は編集のたびに
`mise trust` が要り、linked worktree への trust 共有も無効になるため。

2026-12 に linux-arm64 の隔離環境で global・project の tool（aqua 64・github 33・npm 19・pypi 6 ほか）を
provenance 付きで入れ直し、provenance が原因の失敗は無かった（失敗は linux-arm64 の asset が無いものと、
sandbox から codeberg へ届かない mergiraf だけ）。provenance で install が止まったら、まず `MISE_PARANOID=0` で
同じ install が通るかを確かめ、通るなら upstream の attestation の欠落として扱う。

## ハマりどころ

- Python の CLI は `pypi:` で書く。`pipx:` は同じ backend の別名だが、mise は `pypi:x` と `pipx:x` を
  別の tool として扱う（install 先も lockfile の entry も別）。名前を変えると次の `mise install` で入れ直しになり、
  古い `pipx-*` の install は `mise prune` で消える。`extras`・`package_name`・`uvx_args`・`git+https://` の source は
  `pypi:` でも同じく効く。Renovate の mise manager が `pypi:` を読むのは 44.107.0 以降なので、
  手元の `npm:renovate` をそれより古い版に戻すと dry-run で `pypi:` の tool が更新対象から外れる。
- `add`/`edit` はデフォルトで**グローバル設定**（`~/.config/mise/config.toml`）に書く。
  このリポジトリのように「常に dotfiles リポジトリ側の source を編集する」運用では、
  `--local`（または `--path <file>`）を必ず指定すること。指定を忘れると
  意図せずグローバル設定に直接エントリが追加される。
- `template` モードの `status`/`diff`/`apply` はテンプレートを実際にレンダリングする
  （`exec()` も実行される）。CI で secret に依存するテンプレートを検証する場合は、
  対象を `TARGET` 引数で絞るか、必要な環境変数だけ渡すこと。
- `mise bootstrap dotfiles apply` を単体で呼ぶ場合、hook の中で使う変数
  （`$MISE_PROJECT_ROOT` 等）はフック内では未設定になる。フック・タスク内で
  リポジトリの場所を参照したい場合は `$(pwd)` で解決するか、常にリポジトリ直下から
  実行する運用にする（本リポジトリの `[bootstrap.hooks.*]` はこの前提で書いている）。
- `mise` は呼び出すたびに mise本体の新versionが出ていないかを
  `https://mise.jdx.dev/releases.tsv` へ毎回問い合わせる（`mise WARN mise version
  X.Y.Z available` の表示元）。`mise bootstrap`・`mise --cd "$HOME" run ...`
  いずれも「何かする前にまずこれが走る」ため、network が遅い/不調な環境では
  **`mise bootstrap: pre-dotfiles hooks` のような最初の出力が出る前から**何十秒も
  固まったように見える（実機確認済み: `mise --version` だけでも sandbox 環境で
  4.5秒かかった）。`disable_update_warning = true`（`mise.toml`・
  `config/mise/config.toml` 両方で設定済み）でこの問い合わせ自体を止められる
  （同条件で0.08秒まで短縮）。`mise.toml` 側に置いているのは、`config/mise/config.toml`
  がまだ配置されていない最初の `mise bootstrap` 実行時にも効かせるため。
- `mise --cd <dir> run <task>` は、呼び出し時点で `<dir>` の config（グローバル
  config ならその `[tools]` 全件）を毎回新規に解決しようとする。pin済みversionが
  lockfileに無い/古い場合はnetwork越しのversion解決が走り、tool数が多いと
  1回の呼び出しに数十秒〜数分かかることがある（実機・sandbox両方で確認済み。
  sandboxでは`[tools]`が100件超のglobal configに対して3分14秒かかった）。
  実際に使うtoolが決まっている軽量taskを呼ぶだけなら `MISE_LOCKED=1`
  （`--locked` 相当）を付け、lockfile済みのversionへ解決を限定してnetwork解決を
  skipする（同条件で0.3秒まで短縮できた。本リポジトリの `post-dotfiles`/
  `post-tools` フックが `apm:sync`/`rulesync:sync` を呼ぶ際も付けている）。
  lockfileに無いtoolについては
  `mise WARN Failed to resolve tool version list for ...: not in the lockfile`
  という警告が出る。taskが使わないtool（apm:sync/rulesync:syncなら、global
  configにある他の100件超）の警告は無視してよいが、**taskが実際に使うtool
  （この場合は apm/rulesync や task 内で使う python3 など）の警告は無視しないこと**。
  lockfileに無いtoolはshimから解決できず、
  `mise ERROR No version is set for shim: apm` のように task が失敗する
  （mise は installs 配下のパスを PATH から除くので、PATH を足しても回避できない）。
  `mise install` は既存の lockfile を更新するだけで作らないため、hook は install の前に
  空の `~/.config/mise/mise.lock` を置き、install で base の `config.toml` の tool を lock させる
  （初回は数分かかるが、2回目以降は既存の entry を使う）。`MISE_ENV` の overlay（`config.mac.toml` など）の
  tool は `mise.<env>.lock` に振り分けられ、このファイルが無いので lock されない。hook の同期に使う
  apm・rulesync・python3 は base にあるので、overlay を lock しなくても同期は通る。
  rulesync のように repo の `mise.toml` と global の両方が宣言する tool は、repo 直下の `mise install` だと
  project 側として入り、global の lockfile に entry が入らない。しかも先に入った後は
  `mise --cd "$HOME" install` が "already installed" で lock を書かないので、hook は global scope の install を
  repo 直下の install より先に行う。以前に repo 直下で入って entry が欠けたままの環境は install の順序では
  直らないので、hook は install の後に同期で使う apm・rulesync・python だけを `mise --cd "$HOME" lock --global <tool>`
  で lock する（entry があれば 1 秒未満、欠けていても数秒で終わる）。hook 外で `apm:sync` / `rulesync:sync` を
  `MISE_LOCKED=1` 付きで直接実行して失敗したとき（Renovate で上げた直後など）は、`MISE_LOCKED` 無しで一度
  `mise --cd "$HOME" install` して global の lockfile を更新してから実行すること（lockfile 自体が無ければ先に空の
  `~/.config/mise/mise.lock` を置く）。既に repo 直下で入れてしまい entry が入らない場合は
  `mise --cd "$HOME" lock --global <tool>` で lock する（引数なしの `--global` は全 tool を解決して数十秒かかり、
  `mise.<env>.lock` も作る）。
  hookでは、使わないtoolの未登録警告がnestedな`mise run`の回数だけ繰り返されるため、
  `MISE_LOG_LEVEL=error`も設定してmise自身のWARNだけを抑制している。この設定は
  `apm install`やrulesync taskがstderrへ出す警告・エラーには影響しない。
- repo 直下の `mise.lock` は `mise run lint:mise-lock`（`mise lock --check --quiet >/dev/null`）で `mise.toml` と
  ずれていないかを確かめる。`lint:all` と pre-push（`mise.toml`・`mise.lock`・`.mise/locks/` を
  変えたときだけ）で走る。offline・read-only で、`mise install --locked` が拒否する状態
  （lock に無い version、URL/checksum の欠けた platform entry、壊れた依存グラフ）を検出する。
  ずれていたら `mise lock` で更新する。global の `~/.config/mise/mise.lock` は repo 管理外なので対象外。

## mise にない機能: chezmoi `modify_`（既存内容への部分マージ）

mise の `[dotfiles]` は `symlink`/`copy`/`template`/`track`/`block`/`line` の
各 mode を持つが、chezmoi の `modify_`（**target の既存内容を stdin で受け取り、
任意の変換結果を書き出す**）に相当する mode は無い。`template` は常に
source からの生成結果で target を上書きするだけで、既存 target を読んでマージする
機能ではない（`track` は内容を一切変更せず履歴保存のみ）。

この制約により、「アプリが自分で書き換える設定ファイルの一部キーだけを共有する」
（例: ghui の `config.json` に `editorCommand` だけ注入し、ユーザーのテーマ設定は
保持する）という chezmoi `modify_` の用途は mise へ1:1移植できない。本リポジトリでは
この種のユースケースを持ち込まない方針とし、ghui の `editorCommand` 連携は
この移行では見送った（必要なら `~/.config/ghui/config.json` を手動で編集する）。
