# T3 Code — 普段はアプリだけで操作する

T3 と実行に必要な Node.js は image に同期導入します。起動時に非同期導入の完了を待つ必要はありません。

初回だけターミナルでアカウントと接続を設定する。以降は T3 Code アプリから
新規セッション・再開・実装・差分確認・コミット・PR 作成まで操作する。

- **T3 環境ごとに常駐 sbx を一つ**用意し、その中で T3 サーバーとエージェントを動かす。
- **worktree はスレッドのワークスペース設定に応じて** T3 が作成する。同じ T3 環境のセッションは sbx を共有する。
- デスクトップもスマホも同じサーバーに接続するので、同じセッションと履歴を見られる。
- 日常の操作でターミナルの常駐は必要ない。

## 全体構成

既定では、選択した `oauth`、`account1`、`account2`、`work3`、`work3-2` の各アカウントに、共有 SBX と T3 サーバーを一つずつ用意する。
共有 SBX はホストの `~/Programming` と、`sbx-agent` が検出した dotfiles（通常は `~/dotfiles`）を読み書き可能でマウントする。
T3 アプリから接続済みの環境で **Add Project** を選び、SBX 内で見えているホストの Git リポジトリを指定する。
後から `~/Programming` 配下に作ったリポジトリも同じ環境から見える。マウント追加やペアリングのやり直しは不要。

`~/Programming` 配下の既存ファイルや Git の管理ファイルも、共有 SBX を使う各アカウントのエージェントから読み書きできる。
アカウントの認証と T3 履歴は別々だが、同じチェックアウトを複数のエージェントが使えば変更が競合し得る。
同時作業では、対象プロジェクトの変更を T3 の worktree で分けられる。
共有 SBX は同じホストの dotfiles checkout を参照するため、そこを直接編集すると他のスレッド・アカウントとホストに反映される。
共有マウントには `.git` も含まれ、Git の設定やフックの変更は後続のホスト側 Git 操作に影響し得るため、信頼できるエージェントで使う。

既存のリポジトリ別環境は `--repo` で引き続き操作できる。共有環境には初回だけ別途ペアリングする。
同じ共有環境を再起動すると、公開ポートとホストに保存した T3 データを再利用する。
公開ポートは専用環境と同じアカウント別の枠から割り当てる。
`oauth` は 3800–3809、`account1` は 3810–3819、`account2` は 3820–3829、`work3` は 3830–3839、`work3-2` は 3840–3849。

以下は `oauth` と `work3` を選んだ場合の構成例。ポートは割り当ての一例。

```text
T3 Code アプリ
  │ PC はローカル公開ポート、スマホは T3 Connect または明示的に追加した Tailscale HTTPS 経路
  └─ Mac（ホスト）
      ├─ 127.0.0.1:3800 → programming-oauth-t3
      │                     └─ T3 サーバー :3773（OAuth の認証・履歴）
      ├─ 127.0.0.1:3830 → programming-w3-t3
      │                     └─ T3 サーバー :3773（work3 の認証・履歴）
      └─ 上の両 SBX に読み書き可能でマウント
          ├─ ~/Programming/  → リポジトリ A・B・後から追加した C
          └─ ~/dotfiles/     → 同じホスト側 checkout（通常の配置先）
```

`--repo` で作る専用環境には、対象の Git リポジトリをマウントし、別の T3 サーバーと公開ポートを割り当てる。

### 各部品の役割

| 部品                    | 数                 | 役割                                                                                                                                                                            |
| ----------------------- | ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| sbx（sandbox）          | T3 環境ごとに 1    | 隔離された実行環境。network policy は sandbox ごとに設定できる。ただしホストの共通設定や書き込み可能な `agent-lessons` も mount されるため、信頼できる agent だけを動かす前提。 |
| T3 サーバー             | sbx ごとに 1       | thread・履歴・認証を持ち、エージェントを起動する。ホストの自動起動（launchd / systemd）が維持する。                                                                             |
| thread（セッション）    | 好きなだけ         | 1 つの作業の単位。選んだチェックアウトまたは worktree でエージェントが動く。                                                                                                    |
| worktree                | 必要な thread ごと | thread の変更を隔離する Git の作業ツリー。新しいワークツリーを選ぶと T3 が作成する。                                                                                            |
| T3 アプリ（PC・スマホ） | 何台でも           | サーバーへの画面。接続先は同じなので、どの端末から見ても同じ状態になる。                                                                                                        |

### よくある疑問

- **sandbox の中で worktree を切るのか**: 新しいワークツリーを選んだ場合は、T3 サーバーが sandbox 内で作成する。
  subscription の初期値は worktree、OAuth の初期値は現在のチェックアウト。
  worktree は sandbox のストレージの `t3/worktrees` に作られ、T3 サーバーはここを mise の信頼済みパスに加えて起動する。
  コピーした `mise.local.toml` も trust prompt なしで読まれる。稼働中のサーバーへは
  `mise run t3:cli -- --sbx <account> restart-server`（例: `--sbx work3`）で反映する。
  リポジトリ別の環境は、対象リポジトリで `mise run t3:cli -- --repo --sbx <account> restart-server` を実行する。
  sandbox の作り直しは不要。
- **セッションごとに sandbox が増えるのか**: 同じ T3 環境で始めたセッションは 1 つの sandbox を共有する。
  同じアカウントでも、リポジトリ別の環境を追加した場合は専用の sandbox ができる。
- **スマホでは何が見えるのか**: スマホから接続したサーバー（接続先の sandbox）の thread とその履歴。
  リポジトリ別の環境をそれぞれアプリに追加できる。
- **別のアカウントの sandbox のエージェントも同じ画面で見られるのか**: アプリに各環境を追加すれば切り替えて見られる。
  セッションと履歴はサーバーごとに保存される。
- **ターミナルや ccmanager で動かしたエージェントは見えるのか**: 見えない。T3 に表示されるのは、
  T3 自身が起動した thread だけ。スマホで見たい作業は、T3 アプリから新規セッションとして始める。

### スマホからの接続経路

| 経路                             | 条件                                                                                               | 備考                                                                                        |
| -------------------------------- | -------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| T3 Connect                       | sbx 0.55.0-rc4 以降、T3 の接続先への TCP 443、`feature.udp-egress` の有効化、QUIC・UDP 7844 の許可 | スマホ側に VPN は不要。出先でも使える。通信内容は T3・Cloudflare に見られうる。             |
| Tailscale（明示的な HTTPS 経路） | Mac とスマホの Tailscale、MagicDNS・HTTPS 証明書                                                   | 通信は端末間で暗号化される。機密を含む作業や、T3 Connect が使えないときはこちら。手順は後述 |

図と表の Tailscale は、後述の手順で HTTPS Address を明示的に追加する経路を指す。
T3 Connect が自動選択する LAN / Tailscale 上の HTTP 直接接続は含まない（「T3 Connect の安全性」を参照）。
どちらもサーバーは同じで、経路だけが違う。接続の準備は「スマホ・別の PC のアプリから接続する」と
「Tailscale で接続する場合」、通信内容の見え方は「T3 Connect の安全性」を参照する。

## 初回導入

Docker Sandboxes の `sbx` が利用できる PC が必要。通常の Docker Engine だけでは足りない。
ホストの Python 3.9 以上、mise、Git、T3 Code デスクトップアプリも必要。
`npm:t3` はホストと sandbox の mise 設定（`config/mise/config.toml`・`config/sbx/mise.toml`）で nightly の具体的なバージョンに固定する。Renovate の `followTag: "nightly"` で nightly タグを追跡し、ホストと sandbox を同じ PR で更新する。nightly は頻繁に更新されるため、T3 CLI とアプリの Cask に限り、通常の公開後 3 日の待機を適用しない。
初回実行時に公式の実行ファイルを取得し、SHA256SUMS で確認する。

```bash
cd /path/to/dotfiles
mise bootstrap dotfiles apply
mise install
mise run sandbox:setup
mise run sandbox:build-template claude
```

クリップボードや Claude の Chrome 連携などのホスト設定も有効にする場合は、
別途 `mise run sandbox:sbx-settings` を実行する。このタスクは sbx デーモンを再起動する。

template は T3 追加後に再ビルドする。セットアップでは選択したアカウントごとに共有 sandbox を作る。同名の sandbox がある場合は再利用する。
既存 sandbox の mount は setup では更新されない。構成が違う場合は必要なデータを保存し、
対象 sandbox を停止・削除してから setup で作り直す（自動削除はしない）。
T3 アプリは [公式ダウンロード](https://t3.codes/download) から導入する。
macOS のアプリも mise の `[bootstrap.packages]` で管理する。
[nightly 用 Cask](https://formulae.brew.sh/cask/t3-code@nightly) を使い、`mise bootstrap packages apply brew-cask:t3-code@nightly` で導入する。アプリ名は **T3 Code (Nightly)**。
既存アプリの更新では、作業を保存して Nightly アプリを終了し、Mac のホームで `mise bootstrap packages upgrade brew-cask:t3-code@nightly` を実行する。
`apply` は導入済みの `latest` Cask を更新しない。更新後はアプリの About と `/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' '/Applications/T3 Code (Nightly).app/Contents/Info.plist'` で版を確認する。
更新を取り込んで配置した後、ホストでは `mise install npm:t3` と `mise exec npm:t3 -- t3 --version` を実行し、固定した nightly の版になったことを確認する。
`t3 --version` も初回は実行ファイルを取得する。この Linux 検証環境では取得が応答待ちになり、版確認が完了しなかった。応答がない場合は Ctrl-C で中断して取得先への接続を調べ、CLI の版確認は未完了として扱う（アプリの About はアプリ自身の版だけを示す）。
sandbox の mise 設定は template の `/mise/config.toml` に組み込まれるため、既存 sandbox で `mise install` するだけでは更新されない。
T3 の sandbox は、T3 内で Codex・Copilot を使う場合も `sbx-agent claude` で作るため、`mise run sandbox:build-template claude` で `sbx-agent:claude` を更新する。
nightly `0.1.18-nightly.20261225.6761` 以降は、Copilot も **Settings → Providers** の **Sign in**・**Change account**・**Sign out** でサインインを管理できる。
スマホなど別の端末からはデバイスコードで承認する。`gh` のログインを使っている間は **Sign out** は出ない。
sandbox のようにシステムのキーチェーンがない Linux では、T3 が確認したうえで Copilot がログインを
`~/.copilot/config.json`（`COPILOT_HOME` を指定した場合はその下）に暗号化せずに保存する。
この方法で保存したログインは **Sign out** で消せないため、サインアウトするときはそのファイルから削除する。この構成での実行は未確認。
[GitHub Copilot](https://github.com/pingdotgg/t3code/blob/v0.1.18-nightly.20261225.6774/docs/user/providers-copilot.md#sign-in-and-out) ·
[PR #65087](https://github.com/pingdotgg/t3code/pull/65087)
再作成前に、ホスト側の `${XDG_STATE_HOME:-$HOME/.local/state}/sbx-agent/<sandbox-name>.sh` をエディターで開き、作成時の環境変数を確認する。
T3 専用の再作成処理はこの記録を再生せず、profile と現在のシェル環境から作り直す。
`SBX_AGENT_MOUNTS`・`SBX_AGENT_TEMPLATE`・`SBX_AGENT_STATIC_MCP`・`SBX_AGENT_SIGNING_KEY` は、記録の値を同じシェルへ `export` で復元し、元が未設定なら `unset` する。
例えば追加 mount は `export SBX_AGENT_MOUNTS='/absolute/path/to/extra,/absolute/path/to/other'` の形で元の値を設定する。記録全体を直接実行するとサービス連携を通らないため、値の確認にだけ使う。
記録がなければ元の指定を確認してから進め、現在の値で同じ構成になるとは扱わない。
`SBX_AGENT_TEMPLATE` で独自 template を指定していた場合、`sandbox:build-template` タスクは既定名しか扱わず、その独自 template は更新できない。独自 template の管理元の手順で、新しい mise 設定を含む image を build → save → `sbx template load <tar>` して同じ参照を更新し、`sbx template ls` で確認する。管理元の更新方法が不明な場合は再作成を進めず、既定名のビルドだけで更新できたとは扱わない。
既存 sandbox へ反映する場合は、実行中の作業を終え、sandbox 内だけにある必要なデータを退避してから、
「[既存 sandbox を更新・再作成する](docker-sandboxes.md#既存-sandbox-を更新再作成する)」の `mise run sandbox:recreate <sandbox-name>` で対象 sandbox を再作成する。
この手順は T3 の profile に保存された workspace・storage・公開ポート・サービス設定を保持する。profile 外の環境変数は上記の復元が必要になる。
再作成後は `mise run t3:cli -- --sbx work3 -- --version`（`work3` は対象アカウントに置き換える。専用環境では対象リポジトリで `--repo` も指定）で固定した nightly の版になったことを確認する。旧版なら、再作成が選んだ template を確認し、目的の版になるまで更新完了としない。
setup は同名の既存 sandbox を再利用するため、再ビルド後の setup だけでは更新されない。
アプリとサーバーの互換性エラーが出る場合は、両方を対応する nightly へ更新する。

## 最初にアカウントを選ぶ

初回だけ、次を実行する。ホストに `~/Programming` と dotfiles の checkout が必要。

```bash
mise run t3:setup
```

`account1`・`account2`・`work3`・`work3-2`・`oauth`・`host` の選択メニューが出る。`oauth` と `host` 以外は既存の Claude サブスク用
アカウント名で、`oauth` は通常の sbx OAuth を使うプロファイル。`host` は sandbox を使わずホストで T3 を動かす
（「ホストで直接 T3 を動かす」を参照）。T3 Connect のログインは別途設定する。
`fzf` で Tab / Shift-Tab を使って複数選択し、Enter で確定する。
Ctrl-A で全選択、Ctrl-D で選択解除、Esc で設定を変更せず中止できる。
`fzf` が未導入なら `mise install aqua:junegunn/fzf` で導入する。
開始前に表示される Workspace は、共有環境なら `~/Programming`、`--repo` で作る専用環境なら対象リポジトリのルートになる。

subscription プロファイルは `sbx-agent --claude-account` と subscription kit を使い、
Claude の認証先をその sandbox に固定する。token が未登録の場合は停止する。

```bash
mise run sandbox:claude-token account2
# メニューを使わず指定する場合
mise run t3:setup -- --sbx account2
# 複数アカウントをまとめて準備する場合
mise run t3:setup -- --sbx account1 account2 work3
```

`sandbox:setup` が行う認証 binding も必要。詳細は [Docker Sandboxes](docker-sandboxes.md) を参照。
アカウント選択は Claude の認証方式を決める。Codex のログイン手順は後述。

setup は sandbox を準備し、subscription プロファイルの新規スレッドは worktree、
OAuth プロファイルは現在のチェックアウトを初期値にする。既存の T3 設定は上書きしない。macOS では LaunchAgent、Linux では systemd user
service を登録して T3 をバックグラウンドで起動する。同じ設定で setup を再実行しても、
実行中のサービスを再起動しない。
複数選択時もアカウントごとに別の sbx・ポート・データを使うので同時起動できる。
CPU・メモリの使用量は増えるため、必要なアカウントだけ選ぶ。`--port` の指定は単一選択時だけ利用できる。
選択した全アカウントの token と profile を確認してから準備を始める。
途中で起動処理が失敗した場合、それまでに完了したアカウントの設定は保持する。

### リポジトリ別の T3 環境を作る

T3 Code アプリに接続したいリポジトリのルートで次を実行する。
以下は `yyy` の例。

```sh
cd /path/to/yyy
mise run t3:setup -- --repo
mise run t3:cli -- --repo
```

セットアップでは fzf でアカウントを選び、CLI では **pair → 同じアカウント** を選ぶ。
サブディレクトリからの実行でも Git が検出したルートを使う。別の場所からセットアップする場合は、
`--workspace /path/to/repo` で対象を指定できる。専用環境のペアリングも対象リポジトリ内で `--repo` を指定する。

セットアップは Git のルートパスとアカウントを使い、sandbox、設定・履歴、ホストの自動起動を
個別に作る。sandbox 名には CCManager の preset と同じ `a1`、`a2`、`w3`、`w32`、`oauth` が入る。

| 選択するアカウント | sandbox 名の例                  |
| ------------------ | ------------------------------- |
| account1           | `xxx-a1-<パスのハッシュ>-t3`    |
| account2           | `xxx-a2-<パスのハッシュ>-t3`    |
| work3              | `yyy-w3-<パスのハッシュ>-t3`    |
| work3-2            | `yyy-w32-<パスのハッシュ>-t3`   |
| oauth              | `yyy-oauth-<パスのハッシュ>-t3` |

リポジトリ名は Git ルートの末尾の名前を小文字にし、英数字以外をハイフンに置き換える。
同名のリポジトリを別の場所に clone した場合も別環境になる。
初回はアカウントごとに次の枠から空きポートを自動で割り当てる。

| アカウント | ホストの公開ポート |
| ---------- | ------------------ |
| oauth      | 3800–3809          |
| account1   | 3810–3819          |
| account2   | 3820–3829          |
| work3      | 3830–3839          |
| work3-2    | 3840–3849          |

`--port` で初回のポートを指定する場合も、そのアカウントの枠を使う。
枠が埋まっている場合はセットアップ時にエラーを表示する。
セットアップ済みの環境は、枠外であっても登録済みポートを再利用する。
前回のセットアップが途中で止まり、sandbox に公開ポートだけ設定済みの場合も、そのポートを再利用する。
リポジトリ別環境のアプリ接続にはローカルの `pair`、T3 Connect、または Tailscale を使う。
同じ T3 Connect アカウントで登録できるのは、全リポジトリの環境を合計して標準で 3 環境まで。
PC のローカル `pair` はこの枠を使わない。

T3 を使わずにリポジトリで Claude を直接開く場合は
`sbx-agent claude --claude-oauth --name-prefix oauth` を使える。
通常の `sbx-agent` はリポジトリ名・ブランチ名で sandbox 名を組み立てる。

以前のバージョンでホームディレクトリを Git リポジトリとして参照するエラーが出る場合は、
タスク定義を更新するまで `--workspace "$PWD"` を付けると、シェルで選んだプロジェクトを明示できる。

### ホストで直接 T3 を動かす

sandbox を使わず、ホストの Claude Code / Codex で T3 を動かす環境も同じタスクで作れる。

```bash
mise run t3:setup -- --sbx host
mise run t3:cli -- --sbx host pair
```

1. setup は `t3 serve --host 127.0.0.1 --port 3790 ~/Programming` を自動起動（macOS は LaunchAgent、Linux は systemd user service）に登録する。
2. `pair` で表示された Address（`http://127.0.0.1:3790`）と Token を、PC の T3 Code アプリの Add environment に入力する。
3. スマホや別のマシンから使う場合は `tailscale` または `connect` を選ぶ。sandbox と同じく `link` / `links` / `sessions` / `server-status` / `restart-server` も使える。

sandbox との違い:

- データは `${XDG_DATA_HOME:-$HOME/.local/share}/t3-sandbox/programming-host-t3/t3/` に分ける。
  デスクトップアプリの Local environment は `~/.t3` とポート 3773 を使うため、同じデータを共有させない。
- ポートは 3790 固定で、sandbox（3800〜3849）と Threebot（3600〜3699）の範囲と重ならない。
- エージェントはホストの権限で動き、sandbox のファイル・ネットワークの制限が無い。
  `~/Programming` 以外のファイルや認証情報にも届くため、信頼できる作業だけに使う。
- Claude / Codex の認証はホストの既定の設定ディレクトリを使う。`login`・`codex-login`・`antigravity-login`・`ports` は sandbox 専用。
- `--repo` との併用はできない。作業ディレクトリは `~/Programming` だけ。

sandbox の T3 からホストの T3 に作業を頼むには、sandbox からホストへリンクしてから（「sandbox 同士でリンクする」の `<移動先>` に `host` を指定）、
`host` skill を使う。sandbox ではできない PR ブランチの checkout や `mise bootstrap dotfiles apply` を、ホストのスレッドで行わせる。
リンクのラベルは通常マシン名で、profile 名の `programming-host-t3` とは限らない。同じマシンの別 T3 サーバーも同名になり得る。
skill が示すリンク一覧からホストを選ぶ。接続先の `environmentId` をこの会話で明示済みなら、そのリンクを使う。
サービスのラベル設定を変えたり、既存リンクを作り直したりする必要はない。
ホストのエージェントは sandbox の制限なしで動くため、リンクのアクセス範囲は approval-required にして、ホストでのコマンドを確認してから許可するとよい。

```text
/host ~/Programming/<repo> で PR のブランチを checkout して動作確認して
/host --wait ~/Programming/<repo> で git status --short を実行して結果を教えて   # 完了を待って結果を要約
/host -w README のリンク切れを直して PR を作って                                 # ホストの新しい worktree で作業
```

## OAuth 用の Sandbox と MCP

ホストで、使いたい remote MCP を専用の名前で登録し、ブラウザで目的のアカウントを選んで認可する。
既存の MCP 登録を指定すると、その登録の認可を再利用する。認可先を分ける場合は別名で登録する。

```bash
sbx mcp add notion-t3-oauth --url https://mcp.notion.com/mcp
sbx mcp auth notion-t3-oauth
cd /path/to/project
mise run t3:setup
# oauth を選択して Sandbox を作成
mise run sandbox:mcp-load
# セットアップで表示された Sandbox 名と、その Sandbox で使う MCP を選択
mise run t3:cli
```

**login → Claude → oauth** を選ぶと専用 Sandbox の Claude が開く。
必要に応じて `/login` を実行し、`/mcp` でツールを確認する。続いて **pair → oauth** で T3 アプリを接続する。
Claude OAuth は既存の ccmanager OAuth プリセットと同じ sbx のホスト共通認証を使う。
T3 の `oauth` プロファイルでは起動時に Claude in Chrome を有効にする。
ホストで `sbx settings set claude.chrome true` を設定し、Chrome 拡張には Claude の `/login` と同じアカウントでログインする。
起動済みの T3 サーバーには **restart-server → oauth** で反映し、新規 Claude スレッドで確認する。
MCP 側の OAuth はそれぞれの MCP 登録で管理する。T3 に接続したら、新規スレッドのツール一覧でも確認する。
トークンが切れたら、ホストで `mise run sandbox:mcp-auth`（名前を省略すると fzf で選ぶ）を実行して認可をやり直す。
gateway に登録した MCP は Sandbox 内の `/mcp` では mcp-gateway 1 つにまとまり、サーバごとに再認証できない。
再認可後もツールが失敗するときは、Sandbox 内の `/mcp` から mcp-gateway を再接続するか、`mise run sandbox:mcp-load` で読み直す。
`sandbox:mcp-add` で登録した stdio のサーバ（mcp-remote 経由の datadog など）は対象外。

`sandbox:mcp-load` は選んだ MCP で割り当てを置き換える。引き続き使う MCP も Tab で選ぶ。
引数を省略すると Sandbox も fzf で選べる。手動で登録した名前が
`sandbox:mcp-add` で未定義と表示されても、`sbx mcp rm` すると登録と OAuth 認可が消える。
T3 アプリ内では必要なスレッドだけ入力欄で **新しいワークツリー** を選べる。

## 同じ Sandbox で Codex も使う

Claude 用イメージにも mise で Codex CLI が入る。Codex は同じ Sandbox 内で個別に認証できる。
次の操作は対象 Sandbox に Codex の OpenAI 接続先を許可し、デバイス認証を開始する。
表示された URL をホストのブラウザで開く。ChatGPT 側でデバイスコード認証を許可する必要がある場合は先に有効にする。

```bash
mise run t3:cli
```

**login → Codex → 対象 Sandbox** を選ぶ。subscription の Sandbox でも同じ操作ができる。
ログイン後、対象の T3 環境を選び、**Settings → Providers → Codex** で有効化・更新する。
CLI の場所を指定する場合は `/mise/data/shims/codex` を使う。
新規スレッドのモデル選択で Claude と Codex を切り替える。
この手順で追加するのは Codex 本体の認証。Codex から同じ MCP を使うには、
Codex 側で別途 MCP を設定する。Claude workload の MCP 自動登録は Claude に適用される。

## 同じ Sandbox で Antigravity CLI にログインする

ホストの Antigravity CLI（`agy`）の認証は macOS のキーチェーンにあり、Sandbox には引き継げない。
次の操作で、対象 Sandbox に Antigravity の接続先を許可し、Sandbox 内で `agy login --no-browser` を開始する。

```bash
mise run t3:cli
```

**login → Antigravity → 対象 Sandbox** を選ぶ。
表示された URL をホストのブラウザで開いて Google アカウントで認可し、表示された認可コードをターミナルに貼り付ける。
template に agy が入っていない既存の Sandbox では、ログインの前に `config/sbx/mise.toml` と同じ版を mise で導入する。

## デスクトップアプリを最初に接続する

1. ホストの T3 Code アプリを開く。
2. Settings → Environments で **Local environment をオフ**にし、アプリをリモート操作用にする。
3. 初回だけ `mise run t3:cli` を実行し、fzf で **pair** → 設定済みの Sandbox を選ぶ。
4. 出力の **Address** と **Token** を Add environment に入力するか、**App link** を開く。
   PC から到達できる `http://127.0.0.1:3774` などの URL に変換して表示する。
5. 必要なら表示名を `account2` などに変更し、Providers で Claude の認証状態を確認する。
6. 初回にプロジェクトが未登録なら、コマンドパレットの **Add project** → **Local folder** から
   共有環境では `~/Programming` 配下の Git リポジトリか dotfiles の checkout、専用環境では setup で指定した Git リポジトリを追加する。

サービス起動直後に pair が「サーバーがない」と返す場合は、起動完了後に再実行する。
ペアリングは端末ごとに一度だけでよい。URL / コードは認証情報なのでコミット・共有しない。
複数アカウントを使う場合は、それぞれ一度 setup と接続を行う。
**以降のアカウント切替はアプリの接続先環境を選ぶだけ**。

`mise run t3:cli` は **操作 → 対象 Sandbox** の順で選ぶ。既定の対象は設定済みの共有環境。専用環境にはリポジトリ内で `--repo` を指定する。
**login** を選ぶと途中で **Claude / Codex / Antigravity** の選択が入り、その操作に対応した Sandbox が表示される。
スクリプトなどから直接実行する場合は `mise run t3:cli -- --sbx work3 pair` も使える。

| fzf のコマンド | 操作                                                            |
| -------------- | --------------------------------------------------------------- |
| pair           | PC のアプリ接続用 Address / Token / URL を発行                  |
| login          | Claude / Codex / Antigravity を選んでログイン                   |
| connect        | T3 Connect の初回認証（スマホ接続用）                           |
| tailscale      | Tailscale 経由でスマホ接続用の Address / Token を発行           |
| link           | 別マシンの Address / Token でリンク（スレッドを移す前に使う）   |
| links          | リンク済みの環境と応答状況                                      |
| sessions       | 接続を許可した端末の一覧                                        |
| ports          | sandbox の公開ポートを表示                                      |
| server-status  | ホスト側 T3 サービスの状態                                      |
| restart-server | ホストサービスと対象 sbx を停止し、自動起動定義を更新して再起動 |
| version / help | T3 のバージョン / ヘルプ                                        |

`restart-server` は、ホストサービスの停止 → 対象アカウントの sandbox の停止 →
サービスの再登録・起動の順に行う。ホストの `sbx exec` 接続だけでなく、sandbox 内の T3 プロセスも終了させる。
同じアカウント内の実行中の作業は中断するため、終了してから選ぶ。
保存済みのコード・履歴・認証情報は保持し、sandbox 自体は削除しない。
nightly `0.1.19-nightly.20261228.6911` 以降は、Settings の **Continue threads after server updates** がオンなら、
再起動で中断した `/compact` をやり直し、その後ろにキューで待っていたメッセージも順に送る（Stop で止めたものは止めたまま）。
以前は **Resume** を押すまで待ったままだった（[PR #67005](https://github.com/pingdotgg/t3code/pull/67005)）。
nightly `0.1.19-nightly.20261229.6965` 以降は、再起動前に Claude が読み終えたメッセージを再起動後にもう一度送らない（[PR #68166](https://github.com/pingdotgg/t3code/pull/68166)）。
nightly `0.1.19-nightly.20261229.6978` 以降は、再起動（provider を問わない）や ACP エージェントの終了で失われたバックグラウンド作業（待機中の Monitor やコマンド）を次のターンでエージェントに知らせる。
以前は通知されず、その作業を待つスレッドが止まったままになることがあった（[PR #68336](https://github.com/pingdotgg/t3code/pull/68336)）。
nightly `0.1.19-nightly.20261230.7032` 以降は、子スレッドへの追加依頼（follow-up）の後に別の追加依頼が走っていても、
エージェントのプロセス終了で喪失が報告されたバックグラウンド作業を、それを始めた追加依頼に結び付けて再実行の完了まで待つ（始めた追加依頼が分からない作業は、従来どおり最新の追加依頼に結び付ける）。
以前は途中の返答で閉じてしまい、親スレッドに最終結果が届かないことがあった（[PR #69221](https://github.com/pingdotgg/t3code/pull/69221)）。
nightly `0.1.19-nightly.20261231.7058` 以降は、使用量の上限に当たった子スレッドが Starting のまま何日も止まったり、settle 済みの親の後で再開したりしない。リセットまで 5 分を超える場合は上限とリセット時刻を親へ伝え、子の結果は親が settle 中・再試行待ちの間もキューに残す（[PR #69051](https://github.com/pingdotgg/t3code/pull/69051)）。
nightly `0.1.19-nightly.20261231.7071` 以降は、Claude へ送った直後に再起動で切れ、Claude が保存する前だったメッセージを添付ごと送り直す（`UserPromptSubmit` hook が遅いほど起きやすかった。[PR #69518](https://github.com/pingdotgg/t3code/pull/69518)）。ワークフローのエージェントのステップも、setup 中やキュー待ちの間の再起動で失われない（[PR #65120](https://github.com/pingdotgg/t3code/pull/65120)）。スヌーズ中のスレッドは、スヌーズ後にバックグラウンド作業がユーザーの操作待ちになるとサーバー側でも起き、`t3_thread_list`・`t3_thread_read` もスヌーズ解除として返す（[PR #69619](https://github.com/pingdotgg/t3code/pull/69619)）。
nightly `0.1.19-nightly.20261231.7098` 以降は、スヌーズ中に作業していたスレッドで、アプリを終了している間にスヌーズが明けた場合も、Settings の **Continue threads after server updates** がオンなら次の起動でそのターンを続ける（オフならターンは取り消されたまま。[PR #70257](https://github.com/pingdotgg/t3code/pull/70257)）。エージェントが `schedule_task` で作るタスクと、base を指定せずに立てるスレッドは Settings の **New worktrees start from remote** に従い、オフならローカルの既定ブランチから始める（作成済みのタスクは保存時の設定のまま。[PR #70139](https://github.com/pingdotgg/t3code/pull/70139) · [PR #70227](https://github.com/pingdotgg/t3code/pull/70227)）。タイムゾーンが変わった後の再起動で、毎日のワークフローを二重に実行しない（[PR #70178](https://github.com/pingdotgg/t3code/pull/70178)）。
nightly `0.1.19-nightly.20270101.7137` 以降は、リモートも `main`・`master` も無くローカルブランチが 1 つだけのリポジトリで、`schedule_task` がそのブランチを開始ブランチとして保存する（以前は存在しない `main` を保存し、実行時に checkout 中のブランチから始まった。[PR #70615](https://github.com/pingdotgg/t3code/pull/70615)）。`0.1.19-nightly.20270101.7146` 以降は、既定のモデルを保存していなくても、`t3 thread start`（`t3_thread_launch`）・ワークフローのエージェントのステップ・スレッド外からの `schedule_task` がサインイン済み provider の既定モデルで始まる（以前は `modelSelection` を渡すよう求めて拒否した。保存した既定モデルがあればそちらを使う。[PR #71024](https://github.com/pingdotgg/t3code/pull/71024)）。
`--no-autostart` で設定したアカウントでは、自動起動を勝手に登録せずエラーにする。
自動起動が必要なら `t3:setup` を `--no-autostart` なしで再実行する。

`link` は T3 Connect を使わず、Tailscale だけで別マシンの T3 とリンクする。
リンク先のマシンで **tailscale** を選び、表示された Address と Token をリンク元のマシンの **link** に入力する。
期限内の既存リンクがある場合、新しい Token やアクセス範囲を入力しても既存リンクは変更されない。
アクセス範囲を変更する場合は、T3 Code の Linked environments で既存リンクを解除してから **link** をやり直す。
**links** で状態とアクセス範囲を確認する。
Token は 10 分で切れ、1 回しか使えないため保存しない。リンクが 30 日使われずに切れたら、同じ手順でリンクし直す。
Linked environments は 0.1.16 から常に有効で、Labs での有効化は不要。相手が 0.1.15 以前だとリンクを拒否されるので、先に両方を 0.1.16 以上へ上げる。
許可する範囲は既定の候補を `full-access` にしている。`full-access` 未満でも、選んだ権限の範囲内で `Continue on another machine` によりスレッドを移せる。
`link` は Address のホストとポートを `sbx policy allow network` で許可してからリンクする。
別マシンの sandbox へ MagicDNS の HTTPS Address で応答することは実機で確認した（後段の「sandbox 同士でリンクする」を参照）。
この確認は個別の接続構成での結果であり、任意の sandbox で許可追加だけで名前解決・接続できることを保証するものではない。
nightly `0.1.19-nightly.20261227.6859` 以降は、`10.x`・`172.16-31.x`・`192.168.x` の IP を直接書いた `http://` Address でもリンクできる。ホスト名や公開 IP への `http://` は引き続き拒否され、loopback と Tailscale の扱いは変わらない。
ただし Token と通信が LAN 上を平文で流れるため、この dotfiles では引き続き Tailscale の HTTPS Address を使う。
HTTPS・Tailscale・T3 Connect の Address も提示されている場合は LAN の平文 HTTP にフォールバックせず、これらの経路で結んだ既存リンクを解除しない限り LAN の HTTP で上書きもされない。
sandbox の T3 サーバーはプロキシ経由で通信する。LAN の HTTP Address での接続とプロキシ除外設定は未検証のため、この dotfiles の sandbox では使わず、Tailscale の HTTPS Address を使う。
リンク後にスレッドを移す手順と制約は「スレッドを別のマシンへ移す（v0.1.14 以降）」を参照。

## 普段の操作

1. T3 Code アプリを開き、作業するアカウントの環境を選ぶ。
2. プロジェクトを選び、新規スレッドを作る。実装時の作業先が **New worktree** か確認する。
3. アプリから依頼し、実装・確認・コミット・PR 作成を行う。
4. 再開はアプリの既存スレッドを選ぶ。

T3 サーバーも provider も terminal も sbx 内で動く。ホストの Local environment を
再びオンにした場合、その環境での作業はこの構成を経由しない。
プロジェクト単位で local を指定すると worktree の既定値よりそちらが優先される。
新規作成した空のプロジェクトの最初のスレッドなど、T3 が元フォルダを使う例外もあるため、
実装前に作業先表示を確認する。worktree 作成には開始コミットが必要。

追加プロジェクトはアプリの Add Project で clone できる。T3 データ領域内の projects など、
sandbox に渡したディレクトリへ保存する。ホストの任意の別ディレクトリは見えない。
nightly `0.1.19-nightly.20261228.6939` 以降は、GitHub などでコピーした `git clone <URL>` や `gh repo clone <owner>/<repo>` の
コマンドをそのまま Add project に貼り付けても clone できる
（[PR #67569](https://github.com/pingdotgg/t3code/pull/67569) · [PR #67682](https://github.com/pingdotgg/t3code/pull/67682)）。
nightly `0.1.19-nightly.20261229.6965` 以降は、GitHub の検索・ファイル検索ページなどの URL を貼り付けてもそのリポジトリを clone する（[PR #68010](https://github.com/pingdotgg/t3code/pull/68010)）。
nightly `0.1.19-nightly.20261229.6978` 以降は、`gh repo clone <URL>` の形や、ファイル作成・アップロード・削除ページの URL も受け付ける
（[PR #68360](https://github.com/pingdotgg/t3code/pull/68360) · [PR #68278](https://github.com/pingdotgg/t3code/pull/68278)）。
nightly `0.1.19-nightly.20261229.6992` 以降は、Create a fork・Insights・custom properties・attestations ページの URL も受け付ける（[PR #68422](https://github.com/pingdotgg/t3code/pull/68422) · [PR #68457](https://github.com/pingdotgg/t3code/pull/68457)）。
nightly `0.1.19-nightly.20261231.7058` 以降は `git://` の clone コマンド（`git://` は暗号化も認証もしないため、通常は HTTPS か SSH の URL を使う）や GitHub の package・merge queue ページ、`0.1.19-nightly.20261231.7071` 以降は rules・contributors ページ、`0.1.19-nightly.20261231.7085` 以降は Codeberg のファイル・ダウンロード・フィードの URL も受け付ける（[PR #69501](https://github.com/pingdotgg/t3code/pull/69501) · [PR #69295](https://github.com/pingdotgg/t3code/pull/69295) · [PR #69581](https://github.com/pingdotgg/t3code/pull/69581) · [PR #69769](https://github.com/pingdotgg/t3code/pull/69769)）。

### 設定を全環境へそろえる（nightly 20261224 以降）

ホスト・共有環境・専用環境など複数の環境をつないでいると、環境ごとに設定値がずれることがある。
nightly `0.1.18-nightly.20261224.6717` 以降は、Settings で値の横のレイヤーメニューを開くと
環境ごとの値が並び、各値の **Apply to all** でその値を接続中のすべての環境（プロジェクト選択中はすべての checkout）へ書き込める。

- モデルは、そのモデルを持つ環境にだけ保存される。持たない環境は元の値のままで、トーストに名前が出る。
- `0.1.18-nightly.20261224.6733` 以降は、Settings → Sharing & access のスイッチ（Require approval・Managed tunnel・
  Preview tunnel・Agent activity・Hold webhooks）も、表示中の範囲の更新可能な環境をまとめて切り替える。
  オフライン、ポリシーによるロック、対応版未満、権限不足の環境は更新されない。保存に失敗した環境は通知に表示され、
  **Try again** で失敗した環境だけ再試行できる。オフラインなどで対象外だった環境は、接続や権限などの条件を整えてから設定し直す。
  環境ごとに値が違うときはスイッチがオフで「Mixed」と表示され、i ボタンで環境ごとの値を確認できる。
- `0.1.18-nightly.20261223.6701` 以降は、各環境の端末アクセスを 1 か所で一覧でき、なくした端末をまとめて失効できる。

エージェントの `t3_environment_preferences_update` は従来どおり 1 環境ずつ書き込む。この構成での実行は未確認。
[PR #63539](https://github.com/pingdotgg/t3code/pull/63539) ·
[PR #64400](https://github.com/pingdotgg/t3code/pull/64400)

### PR 作成時の push フックの承認

T3 Code v0.1.13 以降、**Full access** 未満（Plan モードを含む）のスレッドで T3 の PR 作成ツールが
ブランチを push するとき、その push で `pre-push` などのローカルの Git フックが実行される場合は、
push の前に毎回承認を求める。フックが実行されない push では承認を求めない。
このリポジトリや lefthook の global 設定を入れたリポジトリでは、lefthook の `pre-push` が対象になる。

- 承認カードにはブランチ名と実行されるフックが表示される。**Approve** で push とフックを実行し、
  **Decline** / **Cancel** では push しない。「常に許可」はない。
- 承認カードを出せない provider では、フックを実行せずに push する。pre-push の lint が
  走らないため、必要ならエージェントに `mise run lint:all` などを実行させる。
- エージェントがシェルで `git push` や `gh pr create` を直接実行する場合は、この承認ではなく
  provider のコマンド承認に従う。

[Git push hooks below Full access](https://github.com/pingdotgg/t3code/blob/v0.1.13/docs/user/permission-modes.md#git-push-hooks-below-full-access) ·
[変更 PR #42535](https://github.com/pingdotgg/t3code/pull/42535)

### 差分を見て行を指定し、エージェントに依頼する

T3 Code v0.1.11 の画面では、スレッドの差分と PR の差分でコメントの送り先が異なる。
**同じスレッドのエージェントに直してほしいときは、そのスレッドの差分で `Comment` を押し、チャットから送信する。**

1. 作業中のスレッドで、変更ファイル一覧やタイムラインの **Open diff** を開く。
   差分上部で **Changes**（ブランチの変更）、**Uncommitted**（未コミットの変更）、
   **Latest turn**（直近のターン）、または **Turn**（指定ターン）を選ぶ。
2. 対象ファイルを開き、行番号脇の **＋** を押す。複数行なら行番号欄をドラッグして範囲を選び、その範囲にコメントを付ける。
   左右分割では左が変更前、右が変更後。今あるコードを直してほしい場合は変更後側の行を選ぶ。
3. 「この範囲のエラー処理を共通化して」などの依頼を書き、**Comment** を押す。
   ファイル名・行範囲・コメントがスレッドのチャット入力欄に追加される。
   入力欄で内容を確認して **送信** すると、選択中のスレッドのエージェントに届く。
   この環境では、スレッドが使っている sandbox 内の checkout または worktree が作業先になる。
   [差分の範囲選択](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/web/src/components/DiffPanel.tsx#L889-L923) ·
   [行コメントの追加処理](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/web/src/components/diffs/AnnotatableCodeView.tsx#L211-L282)

PR の **Code** タブで行コメントを書いた場合は、ボタンのラベルで送り先を確認する。

- **Add to review** は PR レビューの下書きに追加する。**Review → Submit review** で GitHub などの PR に投稿される。
  両方のボタンがある場合、行コメント欄の **⌘/Ctrl+Enter** はメインの **Add to review** と同じ動作。
- **Add to agent** は選んだ行と依頼をエージェント用の入力欄に渡す。横にチャットが開いていればその入力欄に追加され、
  なければエージェント用のスレッドを開く。入力欄を確認して送信する。
  [PR 差分のボタン](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/web/src/components/pullRequest/PullRequestCodeTab.tsx#L1357-L1395) ·
  [エージェントへの受け渡し](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/web/src/components/pullRequest/PullRequestDetailPanel.tsx#L978-L1006)

### 会話を引き継いで Fork する

元スレッドで、引き継ぎたい完了済みのエージェント回答にマウスを乗せる。
回答末尾のコピーアイコンの隣にある枝分かれアイコン **Fork from this response** を押すと、
その回答までの会話を引き継いだ別スレッドが開く。プロバイダーの対応状況によってはボタンが表示されない。
Fork は元の作業先を共有するため、ファイル変更も隔離したい場合は、元の変更をコミットして
そのコミットから **New worktree** で新規スレッドを作り、会話の要点を渡す。
[Fork ボタン](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/web/src/components/chat/TimelineAssistantRows.tsx#L235-L258) ·
[作業先の扱い](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/server/src/orchestration-v2/Orchestrator.ts#L5951-L5968)

### 使用量を CLI で確認する（nightly 0.1.18 以降）

nightly `0.1.18-nightly.20261219.6478` 以降は、Usage ページを開かずに残り枠・トークン数・推定コストを JSON で読める。
読み取り専用で、プロバイダーの再取得やリセットクレジットの消費は行わない。
コマンドは T3 サーバーが動いているマシンで実行する必要があるため、sandbox の T3 には `mise run t3:cli` から渡す。

```sh
mise run t3:cli -- --sbx work3 usage limits
mise run t3:cli -- --sbx work3 usage tokens
mise run t3:cli -- --sbx work3 usage cost --since 2026-12-01 --until 2026-12-19
```

- nightly `0.1.18-nightly.20261224.6746` 以降は GitHub Copilot が SDK 経由の組み込み provider になり、
  Usage に Copilot のトークン数と API 費用の履歴も出る。
- `limits` はキャッシュ済みの残り枠を読み、同じアカウントは 1 回だけ数える。取得に失敗したものは `notices` に出る。
- `tokens`・`cost` はモデル別の日次合計。日付は UTC で、`--since`・`--until` は両端を含み、省略時は当日。
- `cost` は API 料金で換算した推定値。`cacheSavingsUsd` は `cacheSavingsStatus` を確認してから使う。
- 接続中のリモート環境の合算は含まれない。環境ごとに `--sbx` を変えて実行する（ホストの T3 は `--sbx host`）。

この構成での実行は未確認。
[公式ドキュメント（usage.md）](https://github.com/pingdotgg/t3code/blob/v0.1.18-nightly.20261219.6491/docs/user/usage.md#read-usage-from-the-cli) ·
[PR #13920](https://github.com/pingdotgg/t3code/pull/13920)

### テレメトリーを無効にする

dotfiles の zsh 設定と sandbox の起動スクリプトは、
`T3CODE_TELEMETRY_ENABLED=false` と `T3CODE_OTEL_SDK_DISABLED=true` を設定する。
ローカル版は新しい zsh から起動する。デスクトップ版は完全に終了し、両変数が渡る環境から起動し直す。
macOS で Dock や Finder から起動する場合は、そのログインセッションで次を実行してから起動する。

```sh
launchctl setenv T3CODE_TELEMETRY_ENABLED false
launchctl setenv T3CODE_OTEL_SDK_DISABLED true
```

稼働済みの sandbox では、作業を終えてから `mise run t3:cli -- --sbx <account> restart-server`（例: `--sbx work3`）で設定を反映する。
リポジトリ別の環境は、対象リポジトリで `mise run t3:cli -- --repo --sbx <account> restart-server` を実行する。

スマホから接続した場合も、操作イベントを `ingest.t3.codes` に送るのは接続先の T3 サーバー。
PC の hosts で遮断している場合は、sandbox 内からの通信にも効いているかを確認する。
スマホは接続時に端末 ID と、ログイン済みなら T3 Connect アカウント ID のハッシュを接続先に渡す。
これは接続先をアカウントや端末に紐づけて集計するための情報で、サーバー側の外部送信を無効にしても接続時に渡される。
サーバーからの利用統計の送信を止めるためにアカウント削除は不要。削除で過去の利用統計も消えるかは未確認。
[接続時のハッシュ](https://github.com/pingdotgg/t3code/blob/84a0c051/packages/client-runtime/src/authorization/remote.ts#L45-L62) ·
[サーバー側の無効化](https://github.com/pingdotgg/t3code/blob/84a0c051/apps/server/src/telemetry/AnalyticsService.ts#L130-L145)

### テーマとキーバインドを dotfiles で配る

`mise.toml` の `[dotfiles]` で、`~/.t3/userdata` に次の 2 ファイルを配る。
sandbox の T3 サーバーは別の userdata を使うため対象外。

| 配置先                                       | ソース                                    | mode    |
| -------------------------------------------- | ----------------------------------------- | ------- |
| `~/.t3/userdata/keybindings.json`            | `t3/userdata/keybindings.json`            | symlink |
| `~/.t3/userdata/themes/compact-sidebar.json` | `t3/userdata/themes/compact-sidebar.json` | copy    |

- キーバインドは symlink。T3 は保存時にリンク先の実体を同じディレクトリの一時ファイルから置き換えるため、
  アプリで変えた内容がそのまま dotfiles の作業ツリーに入る。dotfiles 側を直接編集した場合は、T3 は
  `~/.t3/userdata` の変更しか監視しないため、反映されなければ T3 を再起動する。
- テーマは copy。T3 はテーマファイルを `O_NOFOLLOW` で開くため、symlink は読み込まれない。
  アプリや `t3_theme_set` でテーマを変えたら、`mise bootstrap dotfiles add ~/.t3/userdata/themes/compact-sidebar.json`
  でソースへ書き戻す。copy の配置先は既存ファイルと内容が違っても `--force` なしで上書きされるため、
  書き戻さずに `apply` するとアプリでの変更が消える。`apply` の前に `mise bootstrap dotfiles diff` で差分を確かめる。
  lefthook の `post-checkout`（ブランチ切り替え・worktree 作成）と `post-merge`（`git pull`）も自動で `apply` するため、
  これらの git 操作の前にも `add` で書き戻す（`AI_AGENT` を設定した環境では自動の `apply` は skip される）。
  `config/mise/config.toml` で track しているため、手動の `apply` は上書き直前の内容を history に残し、
  消えたときは `mise bootstrap dotfiles rollback ~/.t3/userdata/themes/compact-sidebar.json` で戻せる。
  自動の `apply` は `MISE_HISTORY_ENABLED=0` で checkpoint を作らないので、戻せるのは常駐の history-watch が
  アプリでの変更を保存していた場合だけになる。

すでにアプリで `keybindings.json` を作った端末では、初回の `apply` が既存ファイルとの競合で止まる。
dotfiles 側の内容で置き換えてよいことを確かめてから、対象を絞って `--force` を付ける。

```sh
mise bootstrap dotfiles apply --force ~/.t3/userdata/keybindings.json
```

`compact-sidebar` は T3 Code 標準の配色（ライトとダーク）に、サイドバーのスレッド行を 2 行に詰める CSS を足したテーマ。
1 行目にステータスとタイトル、2 行目にホスト名・ブランチ・差分を出し、プロジェクトはアイコンだけにする。
CSS は T3 Code 0.1.13 のサイドバーの DOM 構造に依存するため、更新後に崩れたら見直す。

### 1 つのスレッドから PR ごとに子スレッドへ任せる（delegate_task）

複数の PR をレビューするとき、PR ごとに新規スレッドを作る代わりに、1 つのスレッドを司令塔にして
PR ごとの作業を子スレッドへ任せられる。エージェントが T3 の MCP ツール `delegate_task` を呼ぶと、
子スレッドが作られる。子スレッドは親の会話履歴を持たず、`task` に書いた依頼文だけを受け取って始まる。
差分の読み込みや専門レビューは子のコンテキストで行われ、親には子の最終結果の要約だけが戻る。
このため、PR が増えても親のコンテキストは重くなりにくい。
nightly `0.1.19-nightly.20261227.6859` 以降は、Claude・Codex のように結果の受信確認に対応する provider では、
親が結果を読む前に T3 サーバーが再起動しても、未受信の子の結果を再送する。
Pi・OpenCode・ACP では送信直後から最初の応答までの短い間に再起動すると、結果を失う場合が残る。
受信済みの記録を保存する前の再起動では、結果が重複して届くこともある。
nightly `0.1.19-nightly.20270101.7124` 以降は、`target.projectId` に同じマシンの別プロジェクトを指定して子を作れる（以前はリンクしたマシンのプロジェクトだけで、同じマシンの別プロジェクトは拒否され、`t3_thread_launch` の独立したスレッドにするしかなかった）。子はそのプロジェクトのフォルダか、そのプロジェクトの既定ブランチから作った worktree で動き（親のコミットは引き継がない）、親の子のまま質問・取り消し・結果が親に届く。親を別のプロジェクトへ移しても、この子は元のプロジェクトに残る。**親を削除するか親のプロジェクトを削除すると、別プロジェクトで動く子も削除され、実行中の作業も止まる**（削除の確認ダイアログの件数には出ない。[PR #70330](https://github.com/pingdotgg/t3code/pull/70330) · [subagents.md](https://github.com/pingdotgg/t3code/blob/v0.1.19-nightly.20270101.7146/docs/user/subagents.md)）。`0.1.19-nightly.20270101.7111` 以降は、スレッドを別のプロジェクトへ移すと、同じプロジェクト内のサイドチャットとサブエージェント（その下の子も含む）も一緒に移る。ただし、サイドチャットやサブエージェントが作業中・チェックポイントの保存中・バックグラウンド作業の実行中のときや、専用の worktree を持つサブエージェントがいるときは、何も変えずに移動全体を拒否し、エラーに原因のスレッド名を出す（[PR #70440](https://github.com/pingdotgg/t3code/pull/70440)）。

```text
司令塔スレッド
 ├─ 子スレッド: #2001 のレビュー（専用 worktree）
 ├─ 子スレッド: #2002 のレビュー（専用 worktree）
 └─ 子スレッド: #2003 のレビュー（専用 worktree）
```

自作の `delegate` skill を使うと、skill 名と PR 番号を並べるだけで PR ごとに子スレッドへ任せられる。
子は PR ごとの worktree で指定した skill を実行し、親には PR ごとの状態・結果・次の操作と子スレッドのリンクだけが戻る。
オプションは書いた順のまま子の skill に渡す。
skill 名の代わりにやってほしいことを文で書くと、1 つの子スレッドがその依頼に対応する。
この場合、子は親と同じ checkout・ブランチで作業するため、子の完了まで親の checkout は触らない。
先頭に `-w` / `--worktree` を付けると、親のコミットから作った別の worktree で作業する。
Claude Code では `user-invocable-only` にしているため、`/delegate` と打ったときだけ動き、Claude が自動では使わない。
Codex では `$delegate` で呼ぶ。Codex は依頼内容から skill を自動で選ぶこともある。

```text
/delegate pr-author-all-review 2001 2002
/delegate pr-reviewer-all-review 2010 2011 -br
/delegate @opus pr-brief 2020        # 子のモデルを指定する
/delegate flag-admin-bulk-add-users の分岐を削除してコミットして
/delegate --worktree README のリンク切れを直して PR を作って
/delegate -w docker sandbox のイメージに pnpm を入れて
```

skill を使わずに、チャットで頼んでもよい。たとえば次のように頼む。

```text
#2001 #2002 #2003 を delegate_task で PR ごとの子スレッドに任せて。
各子は isolation: worktree で /pr-reviewer-all-review <PR> -nb を実行し、指摘候補の表を出したら止まる。
私には PR ごとに must/should の件数、一番重い指摘 1 行、子スレッドのリンクだけ返して。
```

主な引数は次のとおり。エージェントが依頼文から決めるため、手で指定する必要はない。

| 引数        | 意味                                                                                                                                                                            |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `task`      | 子への依頼文。親の履歴は渡らないので、PR 番号・使うスキル・止める位置・返してほしい形式をここに書く。秘密情報は書かない                                                         |
| `isolation` | `shared`（既定）は親と同じ checkout、`worktree` は親のコミットから新しい worktree を作る。PR ごとに checkout する作業は `worktree` にする。親の未コミットの変更は引き継がれない |
| `mode`      | `async`（既定）は子を起動してすぐ親に戻り、完了時に親が起こされる。`wait` は結果を待つが、最大 45 秒で、子が質問や承認で止まると待ちを抜ける                                    |
| `target`    | 子の provider・モデル・オプション。省略すると親と同じ。別モデルにしたいときはプロンプトで `@opus` のように指定する                                                              |
| `title`     | 子スレッドの表示名。`#2001 review` のように PR が分かる名前にする                                                                                                               |

子スレッドの扱いは次のとおり。

- 会話中の子のカード、またはスレッドの **Agents** から子のタイムラインを開ける。
  デスクトップと Web では右パネルのタブで開き、`Cmd`/`Ctrl` クリックでメイン表示になる。
- 子スレッドには自分の入力欄がある。`pr-reviewer-all-review` の指摘候補の選択や壁打ちは、子スレッドを開いてそこで答える。
  子の承認要求は子スレッドに出て、親にも表示される。
- 子の権限モードは親を超えない。
- 親で **Stop** を押すと子も止まる。親をアーカイブする前に、子の完了を待つか取り消す。
  nightly `0.1.18-nightly.20261225.6761` 以降は、`t3_thread_interrupt` を `stop` なしで呼んでターンだけ中断した場合、
  作業中の子は止まらず動き続ける（[PR #64737](https://github.com/pingdotgg/t3code/pull/64737)）。子も止めるときは **Stop** を使う。
- 子は T3 の PR 監視（`watch_pull_request`）を使えない。`pr-author-all-review` や `pr-fix` のように `gh` で CI や再レビューを確認しながら待つ skill は、子でもそのまま動く。
  T3 の監視で起こしてほしい場合は、親か通常のスレッドで行う。

Claude の `Agent` や Codex の `spawn_agent` など、provider 自体のサブエージェントでも作業は分けられる。
ただし、これらは途中でユーザーに質問できず、最終レポートを 1 本返すだけになる。
候補の選択を待つ `pr-reviewer-all-review` には向かないため、`delegate_task` を使う。
nightly `0.1.19-nightly.20270101.7146` 以降は、T3 が Claude・Codex に渡す指示で、`run_in_background: false` の `Agent` は終わるまで自分の作業が止まると明記し、子の実行中に自分も作業を続けるときは `Agent` ではなく `delegate_task` を使うよう案内する（[PR #70813](https://github.com/pingdotgg/t3code/pull/70813)）。
`t3_thread_launch` / `create_threads` は独立したトップレベルのスレッドを作るだけで、結果は親に戻らない。
Codex が `spawn_agent` のサブエージェントを動かしたまま返信を終えると、スレッドに Waiting の行が残る。
nightly `0.1.18-nightly.20261225.6774` 以降は、その行の **Stop** でサブエージェントと実行中のコマンドが止まる
（[PR #64782](https://github.com/pingdotgg/t3code/pull/64782)）。

並列で動かすときの注意。

- 実環境での動作確認（behavior）を同時に走らせると、localhost のポートや DB が衝突する。
  並列のレビューは `-nb` で動作確認を外し、動作確認は後から 1 件ずつ行う。
- 終わった子スレッドは settle かアーカイブにしてサイドバーを片付ける。worktree の後始末は
  [アーカイブ・スレッド削除時の worktree](#アーカイブスレッド削除時の-worktree) を参照。
- マージ時の自動 settle が有効なら、PR がマージ・close されたスレッドはそのターンの終わりに settle される。nightly `0.1.18-nightly.20261224.6746` 以降は、
  作業や質問が残っているときに `t3_thread_organize` の `unsettle` で開いたままにするよう、
  マージ・close の通知と `pull_request_merge` の結果がエージェントに指示する。
  `gh pr merge` でマージした場合や、エージェントがマージを知らない場合はこの指示が出ない。
  「マージしてから、デプロイ前に確認して」のような依頼は `pull_request_merge` でマージさせる
  （[PR #64594](https://github.com/pingdotgg/t3code/pull/64594)）。
  nightly `0.1.19-nightly.20270101.7146` 以降は、監視中の PR がマージ・close として保存されると数秒でスレッドが起きる（以前は最大 2 分ほど次の確認を待った）。キューにメッセージがある状態で auto-settle しても PR の監視は外れない（[PR #70629](https://github.com/pingdotgg/t3code/pull/70629) · [PR #70816](https://github.com/pingdotgg/t3code/pull/70816)）。`0.1.19-nightly.20270101.7137` 以降は、監視を始めた直後の 1 秒以内のコメントも取りこぼさない（[PR #70828](https://github.com/pingdotgg/t3code/pull/70828)）。

[Subagents and delegation](https://github.com/pingdotgg/t3code/blob/v0.1.13/docs/user/subagents.md) ·
[delegate_task の定義](https://github.com/pingdotgg/t3code/blob/v0.1.13/apps/server/src/mcp/toolkits/orchestrator/tools.ts#L89-L101)

このスレッドから任せた子スレッドの一覧は `delegate-list` skill で出せる。
`/delegate` や `delegate_task` で作った子を新しい順に、日付・依頼（子スレッドのリンク）・状態・PR のリンクの表で示す。
merged の PR も PR 列に出る。既定は直近 7 日に作った子で、`-d <日数>`・`--since`・`--until` で範囲を変えられる。
範囲は子の作成日時（`createdAt`）で判定し、更新日時が範囲内でも作成が範囲外の子は出さない。
日時は実行環境によらず日本時間（JST）で扱い、引数の日付・表の日付列・範囲の表示はすべて JST になる。
Agent ツールなどが自動で作ったサブエージェントのスレッドは、`-a` / `--all` を付けたときだけ含める。通常の fork は含めず、表示するサブエージェントにも同じ作成日時の範囲を適用する。親の子スレッドが期間外でも、関係を確認できた期間内のサブエージェントは表示する。
T3 の一覧には親で絞る引数がないため、範囲の下限より古いスレッドまで来るか、子の無いページが続いたら走査を打ち切る。打ち切り時は未確認の範囲と親が未取得のサブエージェント候補があることを示し、会話内に保持したカーソルと取得済み情報から「続けて」で再開する。会話の状態が失われていれば再開できないと伝える。取得した全ページを再比較し、更新を検出したら先頭から 1 回再走査する。更新が続く場合は取りこぼしの可能性を明記し、一致した場合も取得時点の一覧として扱う。
`delegate` と同じく、Claude Code では `/delegate-list`、Codex では `$delegate-list` で呼ぶ。

```text
/delegate-list                                   # 直近 7 日
/delegate-list -d 30                             # 直近 30 日
/delegate-list --since 2026-12-10 --until 2026-12-15   # 12-10 0:00〜12-15 24:00（JST）に作った子
/delegate-list -a                                # 自動のサブエージェントも含める
```

`delegate-list` は `t3_thread_list` の既定（アーカイブ済みを含まない）で一覧を取るため、アーカイブした子は表に出ない。
実行先の T3 サーバー（リンク先の環境も含む）が nightly `0.1.18-nightly.20261221.6559` 以降なら、
エージェントが `t3_thread_list` に `archived: true` を渡して
アーカイブ済みのスレッドも探せる（行に `archivedAt` が付く）。アーカイブした子スレッドを探すときは、
チャットで「アーカイブ済みのスレッドから探して」と頼む。`t3_thread_search` はアーカイブ済みを検索しない。
デスクトップアプリだけでなく、実行先のサーバーの版も確認する。`archived` に未対応のサーバーは、
`Unknown argument "archived"` として呼び出しを拒否する。この場合は実行先を対応版に更新する。
`archived` を外して呼び直すとアーカイブ済みは含まれないため、アーカイブ検索の代わりにはならない。
[変更 PR #61511](https://github.com/pingdotgg/t3code/pull/61511)

### アーカイブ・スレッド削除時の worktree

T3 Code v0.1.11 の実装では、**アーカイブしただけでは worktree は消えない**。
初期設定では worktree の自動削除は無効で、アーカイブから何日後に消えるという既定の期限はない。
ストレージ設定で自動クリーンアップを有効にすると、最終活動からの日数、作業完了（settled）からの日数、
PR のマージ、アーカイブ済みまたは完了済みで基準ブランチに未統合のコミットがないことなど、
設定した条件を満たした worktree が次のクリーンアップで削除候補になる。
条件はプロジェクト単位で上書きできる。
[設定の既定値](https://github.com/pingdotgg/t3code/blob/v0.1.11/packages/contracts/src/settings.ts#L1334-L1344) ·
[日数と状態の判定](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/server/src/storageCleanup.ts#L1275-L1315) ·
[Git の判定](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/server/src/storageCleanup.ts#L1563-L1595)

アーカイブ操作自体はクリーンアップを起動しない。サーバー起動時と以後おおむね 1 時間おきに実行され、
関連設定の変更やストレージ設定からの手動実行でも起動できる。
[クリーンアップの起動条件](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/server/src/storageCleanup.ts#L1949-L2021)

nightly `0.1.18-nightly.20261225.6761` 以降は、条件を満たしたのにローカル変更があるため残す worktree
（**Keep worktrees with local changes**）からも、再インストール・再ビルドで戻せるものだけを消して容量を空ける。
対象は Git が無視している `node_modules` と、`CACHEDIR.TAG` の付いたフォルダ（Cargo の `target` など）。
未コミットの変更・未追跡のファイル・`.env` などのほかの無視ファイルは残る。**Any local files** を選んだ場合は `node_modules` だけを消す。
空く量が 50 MB 未満なら消さないため、pnpm のストアとハードリンクを共有する `node_modules` はほぼ残る。
消した後にスレッドへ戻っても setup スクリプトは再実行されず、スレッドに通知が出るので、必要なら依存を入れ直す。
`0.1.18-nightly.20261225.6774` 以降は、ディスクが満杯でも worktree を削除できる。
[PR #64547](https://github.com/pingdotgg/t3code/pull/64547) ·
[PR #65276](https://github.com/pingdotgg/t3code/pull/65276)

Git の操作が途中で止まっている worktree は、条件を満たしても消さない。従来の rebase・merge・bisect に加え、
nightly `0.1.19-nightly.20261226.6833` 以降は cherry-pick・revert（`sequencer` に残る複数コミットの cherry-pick・revert を含む）と、
サブモジュール内で止まっている rebase・merge・cherry-pick・revert・bisect も対象になる。
サブモジュールで `git rebase --autostash` が止まると、未コミットの編集は autostash にしか残らないため、
旧版ではクリーンアップでその編集を失うことがあった。reftable を使うリポジトリで 1 コミットだけの cherry-pick・revert が
止まっている場合も、`CHERRY_PICK_HEAD`・`REVERT_HEAD` の ref を調べて保護する。この構成での実行は未確認。
[PR #65736](https://github.com/pingdotgg/t3code/pull/65736)

nightly `0.1.19-nightly.20270101.7137` 以降は、worktree を削除できなかったとき、Settings → Storage・スレッド削除後の通知・ログに `Permission denied` などの理由が出る（以前は `failed to delete '<path>'` だけだった）。コンテナが別ユーザーで作ったファイルなど権限が原因のことが多いため、理由を見て該当ファイルの所有者・権限を直してから再実行する（[PR #70601](https://github.com/pingdotgg/t3code/pull/70601)）。

**スレッドを削除したとき**は、削除時の自動クリーンアップ設定によって変わる。

- **オフ（初期設定）**。専用の worktree で、UI が確認ダイアログを出せて削除権限もある場合は、
  worktree も削除するか聞かれる。同意するとスレッドの削除成功直後に worktree の強制削除を試みる。
  未コミットの変更も失われ得る。確認で断った場合や worktree の削除に失敗した場合は、スレッドだけが消える。
  [確認とスレッド削除](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/web/src/hooks/useThreadActions.ts#L530-L636) ·
  [worktree の削除](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/web/src/hooks/useThreadActions.ts#L674-L728)
- **オン**。確認ダイアログを経ず、スレッド削除イベントを受けてバックグラウンドでクリーンアップをキューに入れる。
  定期実行を待たずに処理されるが、削除完了は非同期。稼働中のセッション、開いているターミナル、
  他のスレッドとの共有、保護対象のローカル変更などの条件によって worktree が残ることもある。
  [削除イベントの処理](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/server/src/storageCleanup.ts#L1998-L2021) ·
  [保護条件](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/server/src/storageCleanup.ts#L1275-L1294) ·
  [ローカル変更の確認](https://github.com/pingdotgg/t3code/blob/v0.1.11/apps/server/src/storageCleanup.ts#L1630-L1660)

## スマホ・別の PC のアプリから接続する（初回のみ）

T3 Connect に sandbox の環境を登録すると、デスクトップ・iOS・Android の T3 Code アプリや
https://app.t3.codes から同じセッションを開ける。T3 Connect のログインは、sandbox に固定した
Claude の `account1` / `account2` / `work3` とは別のもの。

スマホ・別の PC からの経路は、T3 Connect と Tailscale の 2 つ。
機密を含む作業は「Tailscale で接続する場合」を使う（比較は「スマホからの接続経路」を参照）。

### ホストで T3 Connect に登録する

1. `mise run t3:cli` を実行し、**connect** → 公開する Sandbox（例: **work3**） を選ぶ。
   その sandbox に必要な通信先を許可してから、sandbox 内で `t3 connect link --headless` が実行される。
2. relay client の導入確認が出たら **`y` を入力して Enter** を押す。
   Enter だけでは既定の `N` になる。表示バージョンは T3 が指定するものを使う。

   ```text
   The T3 relay client is required for T3 Connect.
   Download and install version 2026.10.4? › (y/N)
   ```

   relay client は T3 Connect の通信用ツールで、選択した sandbox 内に取得・導入される。
   ホストへの別途インストール操作は必要ない。

3. 続いて表示される **認証 URL** をブラウザーで開き、T3 Connect にログインする。
   ターミナルのコードと画面のコードが一致することを確認して承認する。
4. ターミナルへ戻り、**`✓ Authorized`** と表示されて処理が完了するまで待つ。
5. 認証が正常終了し、選んだ環境の自動起動定義（macOS の LaunchAgent ファイルまたは Linux の systemd unit ファイル）がある場合は、Sandbox と T3 サーバーを自動で再起動する。
   実行中の作業は認証前に終了しておく。自動起動定義がなく手動で起動している場合は、認証後に実行中のサーバーを止めてから、共有環境は `t3-sandbox run <account> --shared`、専用環境は `t3-sandbox run <account> --repository /path/to/repo` で起動する。

既に PC のアプリへ pair で接続済みなら、対象環境の Settings → Sharing & access から
**T3 Connect** を有効化して本人認証する方法も使える。

### T3 Connect を sbx 内で使うためのバージョン

sbx 内でも T3 Connect を利用する構成を目指す。Tailscale は必須ではなく、
T3 Connect の経路が使えない場合の代替手段。
スマホから T3 Connect を使う際は、スマホ側に Tailscale / VPN は必要ない。

sbx 0.53 / 0.54 系の DNS プロキシでは SRV / TXT を解決できず、
cloudflared が接続先を発見できない問題が報告されている。
[公式 issue #791](https://github.com/docker/sbx-releases/issues/791) では、
[0.55.0-rc4 に修正を収録したとの回答](https://github.com/docker/sbx-releases/issues/791#issuecomment-7008656990)
がある。公開 Linux バイナリでも、0.54.0 にはなかった DNS プロキシの
`ResolveSRV` / `ResolveTXT` 処理が 0.55.0-rc4 に含まれることを確認した。
ただし、この作業環境では macOS の既存 sandbox からの実接続は検証できていない。

macOS の mise 設定は **正式版 0.55.0** に固定する。
このバージョンには [CVE-2026-136998 の修正](https://docs.docker.com/security/security-announcements/#docker-sandboxes-0550-security-update-cve-2026-136998) も含まれる。

更新は実行中の全 sandbox の作業を保存・終了してから行う。
sbx のデーモンはホストで共有され、再起動の影響は T3 のアカウントだけに限られない。

```sh
cd /path/to/dotfiles
mise bootstrap dotfiles apply
mise install github:docker/sbx-releases
sbx version
sbx daemon restart
sbx diagnose
```

`sbx version` が 0.55.0 を示し、`sbx diagnose` で CLI とデーモンの
バージョンが一致することを確認する。インストールだけでは、旧デーモンが
動いたままの可能性がある。別のインストール先の sbx を使っている場合は
`command -v sbx` も確認する。

続いて `mise run t3:cli` で**restart-server** → 設定済みの Sandbox を選び、
各アカウントの `connect status` を確認する。work3 の例:

```sh
mise run t3:cli -- --sbx work3 connect status
```

接続可能になったらスマホの T3 Code アプリで同じ T3 Connect アカウントにログインし、
環境を開く。バージョン更新だけを理由に sandbox を削除・再作成しない。
SRV エラーが残る場合はデーモンのバージョンと最新のトンネルログ、
DNS 解決後に別のエラーへ進んだ場合は UDP 7844 の許可と `feature.udp-egress` を確認する。
DNS 修正の収録と、実際のトンネル接続成功は分けて確認する。
証明書検証の無効化や全通信許可で代用しない。

### sbx から接続するためのネットワーク設定

T3 用の task は `sbx policy allow network --sandbox t3-work3 ...` のように、
対象の sandbox に限定して次の許可を設定する。
setup・サービス起動・CLI の connect 実行時に適用するため、既存 sandbox にも反映される。

| 用途                            | 接続先                                                    | 通信          |
| ------------------------------- | --------------------------------------------------------- | ------------- |
| T3 Connect の認証・登録・リレー | `clerk.t3.codes` / `relay.t3.codes` / `app.t3.codes`      | TCP 443       |
| T3 Connect の公開アドレス       | `*.t3coderelay.com`                                       | TCP 443       |
| Cloudflare Tunnel の接続先 SNI  | `_v2-origintunneld._tcp.argotunnel.com`                   | TCP 7844      |
| Cloudflare Tunnel               | `region1.v2.argotunnel.com` / `region2.v2.argotunnel.com` | TCP・UDP 7844 |

`*.t3coderelay.com` は `connect status` が自分の公開アドレスを確認するために必要で、
許可が無いと、トンネルが外から 200 で通っていても sbx のプロキシが 403 を返し、
`NOT reachable`（HTTP 403）と表示される。

T3 の起動時には `TUNNEL_TRANSPORT_PROTOCOL=quic` を設定し、UDP 7844 で接続する。
UDP は sbx の実験機能で、既定では無効のため、ホストで一度だけ有効にする。
これは sbx 全体の設定で、sandbox 単位ではない。

```sh
sbx settings set feature.udp-egress true
```

その他の sandbox の共通 policy は変更しない。

sandbox の許可に加え、Mac から外部への TCP 443・UDP 7844 が利用できる必要がある。
回線・ルーター・VPN・ファイアウォールが遮断している通信は、sbx の許可では解消できない。
`sbx policy log t3-work3` の `BLOCKED REQUESTS` は sandbox の拒否、
`ALLOWED REQUESTS` の `<dial failed>` は許可後の接続失敗を示す。
過去の拒否行は残るため、`LAST SEEN` も確認する。
SNI の許可は DNS 問い合わせの許可とは異なり、SRV 応答の問題を修復するものではない。

#### 経緯: HTTP/2 では接続できず、QUIC を使う理由

実機（sbx v0.53.0）で、sandbox の DNS プロキシが SRV / TXT 問い合わせに NOTIMP（rcode 4）を返し、
A レコードのみ解決することを確認した。cloudflared は edge の検出に
`_v2-origintunneld._tcp.argotunnel.com`（SRV）と `cfd-features.argotunnel.com`（TXT）を使うため、
`server misbehaving` で失敗する。`@1.1.1.1` への直接の DNS（53 番）も、UDP は拒否・TCP は EOF だった。

cloudflared は失敗後に `1.1.1.1:853`（SNI は `cloudflare-dns.com`）への DNS-over-TLS へ
フォールバックするが、透過プロキシのログでは接続先が `cloudflare-dns.com:853` として扱われ、
`<dial failed>` が繰り返される。ホストでは `1.1.1.1:853` に TCP 接続できる一方、
`cloudflare-dns.com` が解決する Web 用 IP の 853 はタイムアウトする。
そのため、透過プロキシがホスト名で接続し直している可能性が高い（接続先の再解決自体は未確認）。
`1.1.1.1:853` を sandbox 限定で許可しても、ハンドシェイクは成功しなかった。

SRV/TXT の修正と固定バージョンは「T3 Connect を sbx 内で使うためのバージョン」に記載している。
v0.55.0-rc4 では SRV / TXT は応答するようになり、cloudflared は edge IP（`198.41.192.x`）を取得できた。
ただし HTTP/2（TCP 7844）では、TLS ハンドシェイクが `EOF` で失敗する。

- 同じ edge IP に対し、sandbox 内から SNI だけを変えて比べると、
  `region1.v2.argotunnel.com` は成功し、`h2.cftunnel.com` / `cftunnel.com` は即 EOF になった。
  ホストからは `h2.cftunnel.com` でも成功する。
- ポリシーログでは、許可済みの `h2.cftunnel.com:7844` / `probe.cftunnel.com:7844` が
  透過プロキシで `<dial failed>` になる。この 2 つは名前自体は存在する（`dig` は NOERROR）が A レコードが無い。
- 透過プロキシが宛先 IP ではなく SNI のホスト名で接続し直している可能性が高い（内部の動作は未確認）。
  そのため A レコードの無い名前は接続できないと見られる。`1.1.1.1:853` や `probe.cftunnel.com:7844` の許可を足しても変わらない。

QUIC は SNI に `cftunnel.com` 系を使わないため、この問題を避けられる。
`feature.udp-egress` を有効にし、UDP 7844 を許可した `t3-work3` で、
4 本のトンネル接続が QUIC で登録され、`connect status` が接続済みになることを確認した
（スマホの実機での確認は別）。

タスク更新後は `mise run t3:cli -- --sbx work3 restart-server` で起動設定を反映する。
この操作は対象 sandbox の実行中の作業を中断するため、先に終了する。
続いて `mise run t3:cli -- --sbx work3 connect status` で接続状態を確認し、
接続できない場合は次のトンネルログを確認する。
アカウントが異なる場合はコマンドとパスの `work3` を置き換える。

```sh
tail -n 50 "${XDG_DATA_HOME:-$HOME/.local/share}/t3-sandbox/work3/t3/userdata/logs/relay-client.ndjson"
```

### 接続先のアプリで同じ環境を開く

1. 接続する端末に [公式 T3 Code アプリ](https://t3.codes/download) を導入する。
   スマホは公式サイトから案内される App Store / Google Play のアプリを使う。
   ブラウザーなら https://app.t3.codes を開く。
2. アプリの **T3 Connect** から、ホストの認証で使ったものと **同じアカウント** にログインする。
3. 環境一覧から、登録した sandbox の環境を選ぶ。複数アカウントを登録している場合は、
   作業したいアカウントの環境を選ぶ。
4. プロジェクト・既存スレッドを開くと、PC と同じセッションを閲覧・操作できる。
   以降はアプリで環境を選ぶだけでよく、毎回の `connect` や `pair` は不要。

新規デバイス承認を有効にしている場合は、既に接続済みの PC の
Settings → Sharing & access で新しい端末のコードを確認して承認する。
PC・sandbox・T3 サーバーは起動した状態を維持する。
T3 Connect の標準上限は 3 環境。同じ T3 Connect アカウントでは、全リポジトリの環境を合わせて
モバイルから使う環境を 3 つまで選ぶ。PC のローカル接続は T3 Connect の枠を使わない。

nightly `0.1.19-nightly.20270101.7111` 以降は、PC（Web・デスクトップ）で T3 Code を操作している間、終わったターンのスマホ通知を最大 2 分遅らせ、その間にどの端末かでスレッドを読めば通知しない。承認・質問・失敗はすぐ通知し、PC を使っていないときも従来どおりすぐ通知する。完了もすぐ通知したい場合は、PC の **Settings → General → Notifications**（スマホでは **Settings → Notifications**）の **Hold phone alerts while you're at your computer** をオフにする。サーバー側の設定で、接続している環境のうちエージェントの動作状況を公開している（**Publish agent activity** をオンにした）環境に効く。それ以外の環境と古いサーバーでは、このスイッチは表示されない（[PR #70434](https://github.com/pingdotgg/t3code/pull/70434) · [remote-access.md](https://github.com/pingdotgg/t3code/blob/v0.1.19-nightly.20270101.7146/docs/user/remote-access.md)）。

T3 Connect で急につながらなくなったら、sandbox やネットワーク設定を疑う前に https://status.t3.codes で
T3 Connect 側の障害が出ていないか確認する（nightly `0.1.19-nightly.20261228.6911` で案内が入った）。
Slack やフィードリーダー向けのフィードもある
（[PR #67424](https://github.com/pingdotgg/t3code/pull/67424) · [PR #67667](https://github.com/pingdotgg/t3code/pull/67667)）。
nightly `0.1.19-nightly.20261230.7005` 以降は、T3 Connect のリレーが応答しない間、ホストが同じ確認をしたうえで次のログインを最大 1 日まで自分で発行するため、
T3 Connect でサインインした端末の LAN・Tailscale の直接経路は障害中も切れにくくなった（以前は 1 時間以内に切れた）。
ホスト自身のトンネルがつながっていて、端末が同じサインインのまま有効な場合に限る。
ホストがリレーに届く（一部の端末だけの障害）、ホストのトンネルが落ちている・インターネットに出られない、障害が 1 日を超える場合は従来どおり 1 時間以内に切れる。
例外として、マシンの削除でトンネルの削除が失敗したままリレーが落ちると、1 日以内に承認された端末は最大 1 日アクセスが残る。
端末とホストの両方をこのバージョン以降にし、その後に一度通常の T3 Connect サインインをすると有効になる。
リレーの経路しか使えない端末は従来どおりつながらない（[PR #67352](https://github.com/pingdotgg/t3code/pull/67352)）。
nightly `0.1.19-nightly.20261231.7071` 以降は、T3 Connect の Cloudflare への TCP 7844 の確認が失敗すると、タイムアウトか接続拒否かなど実際のエラーコードを Settings とモバイルの警告に出す（以前は拒否されても timeout と表示された。[PR #69577](https://github.com/pingdotgg/t3code/pull/69577)）。

### Tailscale で接続する場合

`tailscale serve` で公開した HTTPS Address をアプリへ明示的に追加し、T3 Connect を使わず接続する経路。
T3 Connect が自動選択する HTTP 直接接続とは別の設定である。通信は Tailscale の暗号化経路で端末間を結ぶので、T3 や Cloudflare の中継を通らず、
sbx の DNS 制限（SRV / TXT）も受けない。機密を含む作業や、T3 Connect が使えない場合（sbx が 0.55.0-rc4 未満、
`feature.udp-egress` が無効など）はこちらを使う。通信内容の見え方は「T3 Connect の安全性」を参照する。
T3 Connect の登録は不要で、T3 Connect の接続枠（標準で 3 環境）も使わない。

前提（初回のみ）:

- Mac とスマホに Tailscale を導入し、同じ tailnet にログインする。
  Mac への導入は private ホストで `mise bootstrap` の `post-packages` hook が行う（`tailscale-app`）。
  `mise bootstrap packages apply brew-cask:tailscale-app` は、pkg インストーラの sudo 要求で
  実機では中断したため使わない。
- 管理画面（https://login.tailscale.com/admin/dns）で MagicDNS と HTTPS Certificates を有効にする。
- Mac は起動したままにする（スリープ中は接続できない）。スマホは Tailscale の VPN をオンにする。
- 実行前に、Mac の Tailscale アプリを接続（Connect）しておく。停止中は
  `Tailscale が接続されていません（状態: Stopped）` と表示して中断する。

手順（work3 の共有環境の例。環境が異なる場合は `--sbx` を置き換える。`--sbx` を省略すると fzf で選べる。
リポジトリ別の専用環境は、対象リポジトリ内で `--repo` を付ける）:

```sh
mise run t3:cli -- --sbx work3 tailscale
```

`tailscale` は次の処理を行う。

1. ホストで `tailscale serve --bg --https=<公開ポート> http://127.0.0.1:<公開ポート>` を実行し、sandbox の公開ポートを tailnet の HTTPS に出す。
   HTTPS ポートには、環境ごとに重複しないホストの公開ポート（`ports` で確認できる値）をそのまま使う。
   この設定は永続し、場所を変えても tailnet のアドレスは変わらない。
2. この Mac の MagicDNS 名（`tailscale status --json` の `Self.DNSName`。末尾の `.` は除く）から、接続先の URL を作る。
3. スマホ用の pairing token（有効期限 10 分、ラベル `phone`）を発行する。

表示された `https://<MagicDNS名>:<公開ポート>` と Token を、スマホの T3 Code アプリの Add environment に入力する。
`127.0.0.1` はスマホでは PC を指さない。Token は一度使うと無効で、10 分で期限が切れる。
ブラウザーで Pair URL を開くと Token を使い切るため、アプリに直接入力する。

注意:

- この `serve` は、同じ tailnet の端末すべてから到達できる。スマホだけに公開する設定ではない。
  pairing token とは別に、必要なら tailnet の ACL で接続元を絞る。
- 公開ポートを HTTPS ポートに使えるかは、Tailscale のバージョンで異なる可能性がある。
  `tailscale serve` が失敗した場合は、`tailscale serve --help` で使えるポートを確認し、
  443 / 8443 / 10000 など使えるポートで `tailscale serve --bg --https=<ポート> http://127.0.0.1:<公開ポート>` を手動実行する。
  その後、`mise run t3:cli -- --sbx work3 auth pairing create --ttl 10m --label phone --base-url https://<MagicDNS名>:<ポート>` で
  token を発行する。
- このコマンドは、旧実装（アカウントごとの固定ポート 443 / 8443 / 10000）を、共有環境・専用環境のどちらでも
  使えるよう、環境ごとに一意な公開ポートを使う形に作り直したもの。
  別マシンの sandbox 向けには MagicDNS の HTTPS Address の応答を実機で確認した（後段参照）。
  一方、ここで説明するスマホ向けの一連の操作については、コマンドの呼び出しと Tailscale 停止中の失敗を実機で確認した範囲に留まる。
  **スマホ接続用の `serve` 設定と pairing token 発行の一連の操作は、実機では未検証**
  （Tailscale と sbx を模したスタブでの動作確認のみ）。

接続後は、通常はアプリの環境選択だけで使える。Token の再発行が要るのは、期限切れ、端末の追加、
30 日使わずに再ペアリングが必要になったとき（ペアリング済みの端末のセッションは 30 日で切れる。「T3 Connect の安全性」を参照）。
sandbox を停止・再起動した後に接続できなくなった場合は、`ports` で公開ポートを確認し、`tailscale` をもう一度実行する。
この経路だけを止める場合は、対応するポートを指定して `tailscale serve --https=<公開ポート> off` を実行する。

#### 別の PC（machine B）のアプリで同じセッションを開く

T3 サーバーと sandbox が動く Mac を machine A、セッションを開く PC を machine B とする。
B のアプリは A のサーバーに接続するクライアントになり、スレッド・worktree・エージェントは A で動き続ける。
A の環境で見えるのは、A の T3 が起動したスレッドだけ。
B のアプリで **Local environment** を有効にしている場合は、B 自身の環境とスレッドも見える。

前提:

- 上の「前提」を A で満たし、B も同じ tailnet に Tailscale でログインして接続しておく。
- B に [公式 T3 Code アプリ](https://t3.codes/download) を導入する。B では sbx や T3 サーバーを用意しなくてよい。
- A はスリープさせない。A の sandbox と T3 サーバーも起動したままにする。

手順:

1. A で `mise run t3:cli -- --sbx work3 tailscale` を実行する（他のアカウントは `--sbx` を置き換え、専用環境は対象リポジトリ内で `--repo` を付ける）。
   スマホ向けの案内が表示されるが、出力された Address と Token は B のアプリでも使える。
2. 10 分以内に、B の T3 Code アプリで Settings → Environments → **Add environment** を開き、
   表示された `https://<MagicDNS名>:<公開ポート>` と Token を入力する。
   B 自身の環境を使わない場合は、B で **Local environment** をオフにしてよい。
3. 追加した環境を選び、プロジェクトとスレッドを開く。A と同じ履歴を閲覧・操作できる。
4. 共有環境と専用環境、複数のアカウントを B から開く場合は、環境ごとに 1〜3 を行う。

注意:

- `pair` が表示する `http://127.0.0.1:<公開ポート>` は A 自身を指すので、B では使えない。B では `tailscale` の出力を使う。
- `tailscale` が発行する Token のラベルは、B 向けでも `phone` になる。
- ペアリングは、接続先の環境ごとに B で一度行う。以降は B のアプリで環境を選ぶだけで、30 日使わずにセッションが切れたら 1 からやり直す。
- A で動いているスレッドを B から操作する方法で、スレッドは B に移らない。B へ移す場合は「スレッドを別のマシンへ移す（v0.1.14 以降）」を参照する。

## 別ホストのセッションを引き継ぐ

別ホストのスレッドを続ける方法は 2 つある。元のホストで動かしたまま別の端末から接続して操作するか、
v0.1.14 以降の Continue on another machine でスレッドを別のマシンへ移す。
以下は T3 Code 公式リポジトリ（`pingdotgg/t3code`）の `docs/user/`
に基づく。接続方法・Linked environments・スレッドの移動は `remote-access.md`、会話の取り込みは `welcome-page.md`、
portable handoff は `portable-handoffs.md`、データの退避は `thread-migration.md` を参照している。
バージョンにより項目名が異なる可能性がある。

### 1. 元のホストへ接続して続ける（基本）

どのクライアントからも、サーバー上の同じスレッドが見える。
スレッドが動くホストを接続先に登録すれば、別のマシン・ブラウザー・スマホから続きを打てる。

| 方法          | 手順                                                                                                    |
| ------------- | ------------------------------------------------------------------------------------------------------- |
| T3 Connect    | ホストの Settings → Sharing & access で有効化する。CLI のみのホストは `t3 up`。同じアカウントでログイン |
| SSH           | デスクトップアプリの Settings → Environments → Add environment → SSH に `user@host` を入れる            |
| LAN/Tailscale | ホストで `t3 serve --lan` を実行し、`t3 pair` でペアリングする                                          |

元のホストは起動したままにする。この dotfiles の sandbox 構成での手順は
「スマホ・別の PC のアプリから接続する」を参照。

### 2. 別ホストの Claude Code / Codex CLI の会話を取り込む

T3 Code の外で `claude` / `codex` を直接使っていた会話は、取り込める。

1. 上の方法で、そのホストを environment として登録する
2. Settings → Projects → Import projects and their threads を開き、その environment を選ぶ
   （公式の `welcome-page.md` にある手順。初回起動の Welcome ページでも取り込める。
   アプリのバージョンによって画面が異なる場合は、Welcome ページ側の Projects のインポートを使う）
   （Pi の会話も取り込む場合は、先に Add more agents で Pi を有効にする。既定では対象外）
3. Claude Code / Codex / Pi の会話が T3 Code のスレッドとして取り込まれ、続きを打てる
   （取り込まれるのは直近 30 日に活動した会話だけ。それより古い会話は、選んでも取り込まれない）

取り込んだスレッドも、そのホスト上で動く。

取り込みはベストエフォートで、全文の移行ではない（公式の `docs/user/welcome-page.md`）。

- 保持されるのは、最初のユーザープロンプトと、直近の可視メッセージ（最初のプロンプトと合わせて最大 200 件）
- ツールの実行記録と添付ファイルは省略される
- 壊れたセッション、空のセッション、サイズの大きいセッション（4 GiB 超のファイル、
  保持するテキストとメタデータが 32 MiB 超、レコード 100,000 件超）は取り込まれない
- 1 回の取り込みは、プロジェクトごとに最大 100 会話・4 GiB まで。続きは Welcome ページの Review all から行う

重要なコンテキスト（ツールの結果や添付で渡した情報）が欠けたまま続きを打つことになるため、
続ける前に、スレッドの内容を確認して、必要な前提を書き足す。
取り込んだスレッドが、元のプロバイダーのセッションを再開するのか、
会話ログから新しく始めるのかは、ドキュメントに記載が無く未確認。

### 3. スレッドを別のマシンへ移す（v0.1.14 以降）

v0.1.14（2026-12-05）で、スレッドを会話とコードごと別のマシンへ移す **Continue on another machine** が入った。
移した後は移動先の新しい worktree で続き、元のホストのスレッドは読み取り専用になる。
この dotfiles の `npm:t3` は 0.1.14 以降に固定しているため、そのまま使える。
この sandbox 構成で実際に移動を試してはいない。
以下の基本手順と制約は、公式の [v0.1.14 の remote-access.md](https://github.com/pingdotgg/t3code/blob/v0.1.14/docs/user/remote-access.md#continue-a-thread-on-another-machine) に基づく。

前提として、移動元と移動先を Linked environments でリンクする。

1. 両方のマシンを 0.1.16 以上にする。0.1.16 から Linked environments は常に有効で、Labs のトグルは無い。
   0.1.15 以前は Settings → Labs → **Linked environments**（`userdata/settings.json` の `"linkedEnvironmentsEnabled": true`）をオンにしないとリンクを拒否する。
   無効にしたいときは、管理ポリシーの `limits.linkedEnvironments: false` を使う（既存リンクも止まる。旧設定 `linkedEnvironmentsEnabled` を `false` に固定したポリシーも同じ意味で効く）。
2. 移動元で Settings → Environments → Linked environments → **Link** を選ぶ。
   CLI では `t3 environment link <address> --pairing-code <code> --access <mode>`。
   この sandbox 構成では、`mise run t3:cli` の **link** で同じリンクを行える（「デスクトップアプリを最初に接続する」の `link` の説明を参照）。
3. リンクは一方向なので、逆向きにも移すなら **Also link … back** にチェックする。リンクは連鎖せず（A → B と B → C があっても A から C へは届かない）、30 日使わないと期限切れになる。
   不要なリンクは Settings → Sharing & access か **Forget** で解除する。
4. アクセスは必要な権限に合わせて選ぶ。エージェントの権限は、リンクのアクセス権と自身のスレッドの権限を超えない。
   Full access 未満では、自分が開始したスレッドだけを変更でき、プロジェクトの setup script は実行しない。
   Full access 未満でも移動できるが、移動先ではリンクの権限内に制限される。
   nightly `0.1.19-nightly.20261231.7071` 以降は、既存リンクより広い権限をエージェントが `t3_environment_link` で求めると、既存リンクをそのまま返さず承認カードを出し、承認するとリンクを張り直す。Full access 未満で張り直すと、旧リンクで始めたスレッドへの送信・中断はできなくなる（[PR #58152](https://github.com/pingdotgg/t3code/pull/58152)）。

移し方:

- スレッドのメニューかコマンドパレット（モバイルは長押しメニュー）で **Continue on another machine** を選び、移動先を選ぶ。
  スレッドは idle である必要がある。
- エージェントに「このスレッドを VPS に移して」と頼んでもよい。エージェントは確認カードを出すだけで、
  ユーザーが移動先を選んで **Move** を押すと、エージェントの返答が終わってから移る。それまでにメッセージを送ると取り消される。
- 移動先にリンクが無くても、アプリが移動先に接続済みならカードの **Link and move** でリンクと移動を同時に行える。
- 移動先にプロジェクトが無ければ **Add project and move** で clone してから移る。

移るもの・移らないもの:

- 会話（長い場合は直近のメッセージ）、未 push のコミット、未コミットの編集、新規ファイルが移る。50 MB を超える場合は先に push を求められる。
- `.env` など ignore されたファイルは移らない。
- v0.1.14 では、Git LFS のファイルやサブモジュールを含むリポジトリは移せない（その後の変更は下記）。
- 移動先のブランチに移動元に無いコミットがあると拒否され、どちらのマシンも変わらない。
- Full access 未満のリンクで移したスレッドは、移動先にも接続したアプリから移すか、移動先で **Make it a normal thread** を選ぶと制限が外れる。
- Claude Code / Codex のセッション自体が移るのかはドキュメントに記載が無い。
  会話は取り込んだ履歴として渡るため、移動先では新しいセッションで再開すると考えられるが未確認。
  重要な前提は移動後のメッセージで書き直して渡す。

v0.1.14 より後の変更（公式 main の [remote-access.md、コミット 1c2056c](https://github.com/pingdotgg/t3code/blob/1c2056c2e16238570ed01827b522ff7d8e714424/docs/user/remote-access.md#continue-a-thread-on-another-machine) と、nightly の [v0.1.17-nightly.20261218.6431 の remote-access.md](https://github.com/pingdotgg/t3code/blob/v0.1.17-nightly.20261218.6431/docs/user/remote-access.md#continue-a-thread-on-another-machine)・[managed-policy.md](https://github.com/pingdotgg/t3code/blob/v0.1.17-nightly.20261218.6431/docs/user/managed-policy.md#other-capabilities) で確認。`0.1.18-nightly.20261219.6491` でも両文書は変わっていない。実機でのリンク作成・スレッド移動は未確認）:

- サブモジュールのあるリポジトリも移動でき、移動先の worktree 設定に従ってリモートから checkout される。
  サブモジュール内の変更は先に commit・push する。移動先の設定が **Skip** で、サブモジュール内の未コミット変更や
  親リポジトリの未コミットの gitlink 変更があると移動を拒否される。親の gitlink 変更を commit するか、移動先の設定を変更する。
  移動後にサブモジュールで Git 操作を行う場合は、先に移動先で `git submodule init -- <path>` を実行する。
- Git LFS のファイルやサブエージェントのブランチがあるスレッドも、両方のマシンを更新すれば移せる。LFS ファイルの rename・copy・削除は先に stage し、新規・変更した LFS の内容は先に commit・push する。サブモジュール内の LFS ファイルは移せない。
- **No project** のスレッドは、移動先の **No project** 配下の新しいフォルダへ、ファイルごと移せる（nightly `0.1.17-nightly.20261218.6412` 以降。両方のマシンを更新しておく）。
  フォルダは 10,000 項目以内・転送 50 MiB 以内。`.gitignore` 対象・`.env` 系・`node_modules` は移らない。
  リンク・特殊ファイル・入れ子の Git リポジトリ・コロンやバックスラッシュを含む名前があると止まり、元のスレッドはそのまま使える。
- **No project** 以外では、Git リポジトリでないフォルダや、コミットが無いフォルダのスレッドは移動を拒否される。
- 移動したスレッドへ送る scheduled task は元のマシンに残り、次の実行で無効になるため、移動先で作り直す。
- nightly `0.1.17-nightly.20261218.6399` 以降は、マシン負荷の警告から、待機中の重いスレッドを直接別のマシンへ移せる。
- nightly `0.1.18-nightly.20261219.6478` 以降は、移動時に未送信のメッセージ（composer の下書き）が移動先へ引き継がれる（[リリースノート](https://github.com/pingdotgg/t3code/releases/tag/v0.1.18-nightly.20261219.6478)）。
- nightly `0.1.19-nightly.20261228.6939` 以降は、メッセージに付けたレビューコメント・ターミナルの抜粋・ページの注釈も移動先に残り、
  移動先のエージェントにも渡る。両方のマシンを更新しておく（移動先が古いと、これらは渡らずにスレッドだけが移る）。
  対応版同士でも、転送量の上限に収まらないコンテキストは省かれ、メッセージ本文だけが移るため、重要な注釈は移動後に確認する。
  画像・ファイルの添付は従来どおり移らない（[PR #67681](https://github.com/pingdotgg/t3code/pull/67681)）。

この sandbox 構成では、T3 サーバーが sandbox 内で動き、Tailscale は sandbox の公開ポートを tailnet に出しているだけ。
リンクの `<address>` には、`tailscale` が表示する `https://<MagicDNS名>:<公開ポート>` を使う。
別マシンの sandbox へのリンクは、この Address で応答することを実機で確認した。

#### sandbox 同士でリンクする

同じホストの sandbox 同士でも、別マシンと同じ手順でリンクする。
`http://172.17.0.3:3773` のような sandbox 内部の http アドレスは、リンクの認証情報が暗号化されずに流れるため T3 に拒否される。

1. 移動先の sandbox の Address と Token を発行する。

   ```bash
   mise run t3:cli -- --sbx <移動先の sandbox> tailscale
   ```

2. 移動元の sandbox から Address への通信を許可する。sandbox は fzf で選び、Address は `https://` 付きのまま貼ってよい。

   ```bash
   mise run sandbox:network-allow
   ```

3. 移動元の sandbox でリンクする。`mise run t3:cli` で **link** を選び、移動元の sandbox を選んで、1 の Address と Token を入力する。
4. 逆向きにも移す場合は、移動元と移動先を入れ替えて 1〜3 を行う。リンクは一方向で、sandbox ごとに作る。

ホストの T3（`--sbx host`）とリンクする場合も同じ手順で、`<移動先>` に `host` を指定できる。
ホストの T3 が移動元のときは sandbox のネットワーク制限が無いため、2 は不要。

MagicDNS 名は `<マシン名>.<tailnet 名>.ts.net` で、マシン名か tailnet 名を変えない限り変わらない。
sandbox の公開ポートも環境ごとに固定なので、よく使う宛先は `config/sbx/kits/private/common/common.yaml`（work ホストは `config/sbx/kits/work3/common/common.yaml`）の `config.runtime.allow` に `"<MagicDNS名>:<公開ポート>"` の形で書いておける。雛形は同じディレクトリの `common.yaml.example`。変更後は sandbox を再作成する。再作成の前に、sandbox 内だけのデータ・未 push の作業・必要な認証情報を退避し、作業を終えておく。
標準環境では `sbx-agent` がこのファイルを追加 kit として読み込み、sandbox の作成・再作成時に反映する。特定の sandbox だけに許可するなら `sandbox:network-allow` を使う。

その他の方法:

- **Linked environments でリンク先を読む**: リンク先のスレッドや委譲したタスクのリンクを開くと、右パネルで読み取り専用で追える。
  操作するときは Connect to interact で直接ペアリングする
- **新しいスレッドで引き継ぐ**: 移したい先で新しいスレッドを作り、要点のまとめを貼る。
  プロバイダー切替時にも使われる portable handoff は履歴の一部しか渡さず、
  上限は既定 16k トークン（`T3CODE_CONTEXT_HANDOFF_TOKEN_CAP` で変更可）。
  重要な制約は書き直して渡す
- **データ丸ごとの退避**: 公式はサーバーを止めて `~/.t3/userdata` を退避する方法を案内している。
  この dotfiles の sandbox 構成では、保存先が異なり、
  `${XDG_DATA_HOME:-$HOME/.local/share}/t3-sandbox/<sandbox-name>/t3/userdata` になる
  （「自動起動と保存先」を参照）。スレッド 1 本だけを移す用途には向かない

## T3 Connect の安全性

T3 Connect は、ルーターのポート開放なしでホストと他の端末をつなぐ仕組み。
公式ドキュメントの `remote-access.md` で確認できた範囲を整理する。

### 確認できたこと

- 既定では、**同じ T3 Connect アカウントにログインした端末は、どれでも接続できる**
- 新しい端末の承認を必須にできる。ホストの Settings → Sharing & access で
  **Require approval for new devices** を有効にする。新端末が出す短いコード（10 分有効）を、
  接続済みの端末、または `t3 auth connect-device approve <code>` で承認する
- 端末の失効は Settings → Sharing & access、または `t3 auth connect-device revoke <code>` で行う
- ペアリング済みの端末は使っている間ログインが続き、30 日使わないと再ペアリングが必要になる
- `--scope`（例: `orchestration:read` / `filesystem:write` / `terminal:operate`）で、
  ペアリングやセッションの権限を絞れる。ただし、T3 Connect のログインや端末承認にも効くかは未確認で、
  同じアカウントの端末が既定で接続できる点は変わらない
- 解除は、アカウントメニューの T3 Connect → Deregister、または CLI ホストで
  `t3 connect unlink` / `t3 connect logout`
- 「ペアリング URL とコードはパスワードと同じに扱い、ログやスクリーンショットに貼らない」という注意がある
- T3 Connect 自体に beta / experimental の表示は無い（Linked environments も 0.1.16 から常に有効になり、公式ドキュメントから beta の表記が無くなった）

### リレーの構造と通信内容の見え方

公式リポジトリの `docs/internals/06_t3-connect.md`、`docs/user/faq.md`、`docs/user/telemetry.md`、
`SECURITY.md` に基づく。

**ドキュメントに書かれていること**

- 通常の HTTP / WebSocket の通信は、クライアントからホストの tunnel ホスト名へ直接流れ、
  リレー（Worker）はデータ経路に入らない。通信は Cloudflare Tunnel（ホスト側の `cloudflared`）経由。
  リレーは認証情報の発行と tunnel の割り当てを仲介する
- 例外として、自動化の webhook はリレーを経由する。オフライン保持を有効にすると、
  生のリクエストがリレーの Durable Object に保存される
- リレーは環境のセッショントークンを見ない。認証は DPoP で束縛した認証情報と、
  リレーと環境の相互認証で行う
- リレーが保持するのは、環境のリンク情報、tunnel の割り当て、承認済み端末の鍵指紋など。
  ID 管理は Clerk。webhook のオフライン保持を有効にした場合は、保持中の webhook も含む
- テレメトリは `ingest.t3.codes` へ、ハッシュ化した ID とともに送られる。
  内容はプロバイダー・モデル・トークン数・所要時間などで、プロンプト・応答・ファイル内容・認証情報は含まれない。
  リレーの接続診断（所要時間・リクエストパス・環境/スレッド ID・エラー種別）は Axiom に送られる
- Settings → Sharing & access の「Publish agent activity」を有効にすると、
  プロジェクト/スレッドのタイトル、モデル名、ターンの状態がモバイル通知のためにリレーへ送られる
- `SECURITY.md` は、リレーを mint 要求の「信頼するブローカー」とし、
  リレーの署名鍵が侵害されると、リンク済みの環境向けに認証情報を発行されると明記している
- プロンプトとコードは、ホストから選んだ AI プロバイダーへ直接送られる（FAQ）

**ドキュメントに書かれていないこと**

- アプリケーション層のエンドツーエンド暗号化（E2EE）の記載は見つからなかった。
  セッション鍵や E2EE のハンドシェイクの説明が無く、書かれているのは DPoP と相互認証だけ
- ログの保持期間、アカウント削除の扱い。プライバシーポリシー（`t3.codes/privacy`）は、
  この環境から到達できず読めていない

**メンテナーの公式な発言（E2EE は見送り）**

[pingdotgg/t3code#32098](https://github.com/pingdotgg/t3code/issues/32098)
（T3 Connect はクラウドのアカウントだけでリンク済みマシンを操作できる、という指摘。2026-11-14 にクローズ）で、
メンテナーの juliusmarminge が
[コメント](https://github.com/pingdotgg/t3code/issues/32098#issuecomment-6869049926)
に次のように書いている。

> Full end-to-end encryption with mutual pairing would be a bigger change, and we've left it out for now.

- E2EE は「今は見送った」と明言されている。理由は「変更が大きい」という点だけで、時期の見通しは書かれていない
- 対応として、端末承認（PR #36419）が追加された。既定は無効で、T3 Connect のセットアップ時に案内される。
  無効のままだと、クラウドが新しい端末を登録できる
- このスレッドでは、T3 が会話内容を読めるかには触れていない。tunnel や Workers Routes の話も出ていない

**推測（ドキュメントに記載なし）**

Cloudflare Tunnel は TLS を Cloudflare のエッジで終端する。上記の E2EE が無いなら、
Cloudflare は HTTP / WebSocket の平文（プロンプトや出力を含む）を技術的に読める。
リレー自体はデータ経路に入らないとされるが、Cloudflare 側の可視性は T3 のドキュメントでは扱われていない。

tunnel の作成元は書かれていない。リレーが割り当てを管理する構成なので、
T3 のアカウントで発行・運用している可能性が高い。その場合、T3 側が Workers Routes などで
エッジの通信内容を取得することは、E2EE が無い限り技術的に妨げられない。
これは構造からの推測で、実際に取得していることを示す証拠は見つかっていない。

**未検証の情報（他の人からの情報で、一次情報を確認していない）**

- 競合の Orca / Paseo / Happier は、デバイス間の通信が暗号化され、運営者でも会話内容を見られないという話
- bb は暗号化しないが、プライバシーポリシーで E2EE をしないことと、データを保持しないことを明言しているという話
- T3 Connect にはその種の明言が無いため、会話データを保管している可能性を否定できないという話

第三者による監査（セキュリティ認証など）の有無は確認できていない。

### 判断の目安

- T3 Connect の通信内容は、T3 と中継する Cloudflare に見られうるものとして扱う
  （E2EE が無く、見送りが明言されているため。実際に見ているかは未確認）
- プロンプト、コード、出力に機密を含む作業は、T3 Connect を使わない
  （Tailscale や SSH など、通信内容を第三者に見せない暗号化された経路を使う。
  Tailscale は中継サーバーを経由することもあるが、通信は端末間で暗号化される）
- 上の「確認できたこと」の端末承認・失効・権限の絞り込みは、アカウント乗っ取り対策であり、
  通信内容の秘匿性は変えない

### この構成での注意

T3 Connect に登録した環境からは、エージェントがそのホスト（この構成では sandbox）で
コマンド実行・ファイル操作できる。アカウントが乗っ取られると、接続できる端末が増える。

- T3 Connect のアカウントに 2 段階認証を設定する
- **Require approval for new devices** を有効にする。
  無効のまま端末を失効しても、同じアカウントで再接続できると考えられる（推測）ため、失効だけに頼らない
- 承認を有効にする前に接続した端末は、有効にした後も信頼済みのまま残る
  （#32098 のメンテナー発言）。有効にしたら、一覧で信頼済みの端末を確認し、不明な端末は失効させる
- 使わない端末は失効させ、使わなくなった環境は Deregister する。
  外したマシンの T3 Connect 経路は、各端末が次にアカウントの一覧を読んだときに捨てられる。
  外したマシンは再起動しても自分を登録し直さず、既存リンクの更新だけを行う（外したマシンは「削除済み」になる）。
  戻すときは `t3 connect link`（この構成では `mise run t3:cli` の **connect**）でリンクし直す
  （[PR #66790](https://github.com/pingdotgg/t3code/pull/66790)）
- `t3 connect --for <メールアドレス>` による「マシンの追加要求」は、アドレスを知っていれば誰でも送れる。
  リレー側でも、同一ネットワークから同じ宛先への未承認要求の繰り返しを 24 時間単位で制限する。
  拒否・キャンセルしてもその枠は戻らず、別ネットワークからの要求は別扱いになる。
  この制限はリレー側への展開で有効になり、次のデスクトップ通知の停止とは別の仕組み。
  nightly `0.1.18-nightly.20261221.6574` 以降のデスクトップアプリは、追加要求を T3 Connect の通知で知らせる。
  **Review** で確認コードを表示し、自分が実行したコマンドに出たコードと一致するときだけ **Add machine** を押す。
  通知を閉じる・**Not now**・拒否のいずれかで、その端末ではそのアカウントの追加要求の通知が 24 時間止まる
  （要求自体は T3 Connect の一覧に残る）。通知が不要なら
  **Settings → General → Notifications → T3 Connect join requests** をオフにする。
  [公式ドキュメント](https://github.com/pingdotgg/t3code/blob/v0.1.18-nightly.20261222.6600/docs/user/remote-access.md) ·
  [変更 PR #61647](https://github.com/pingdotgg/t3code/pull/61647)
- nightly `0.1.18-nightly.20261222.6614` 以降、T3 Connect を有効にしたホストは、待ち受けアドレスを指定していなければ
  LAN と Tailscale のアドレスでも同じポートを開き、サインイン済みのデスクトップ・モバイルアプリがそこへ直接つなぐ。
  この直接経路は平文の HTTP で、DPoP が守るのは認証情報だけで通信内容は守らない。
  `t3-sandbox` は sandbox では `t3 serve --host 0.0.0.0`、ホスト直接では `--host 127.0.0.1` と
  `--host` を明示して起動するため、この追加の待ち受けは開かない（`--host` か `T3CODE_HOST` の指定で無効になる）。
  デスクトップアプリや `t3 up` のサービスで T3 Connect を有効にする場合は対象になるので、
  信頼できないネットワークでは次のとおり直接経路を閉じる。
  - デスクトップアプリ: **Settings → Sharing & access → Network access** をオフにして再起動する。
    デスクトップアプリは継承した `T3CODE_HOST` をサーバーへ渡さず、この設定で待ち受けアドレスを決めるため、
    環境変数では閉じられない
  - `t3 up` のサービス: `service.env` に `T3CODE_HOST=127.0.0.1` を書き、`t3 service restart` で反映して
    T3 Connect だけに絞る。編集だけでは、再起動まで既存の直接待ち受けが残る
  - 出典: [公式ドキュメント](https://github.com/pingdotgg/t3code/blob/v0.1.18-nightly.20261222.6640/docs/user/background-service.md#local-network-access) ·
    [デスクトップアプリの Network access](https://github.com/pingdotgg/t3code/blob/v0.1.19-nightly.20261231.7085/docs/user/remote-access.md) ·
    [変更 PR #62720](https://github.com/pingdotgg/t3code/pull/62720)
- 公開するのは、権限を絞った sandbox（この構成では work3 など）の環境だけにする。
  認証情報を多く持つホスト本体は公開しない
- 不安がある場合は T3 Connect を使わず、Tailscale や SSH で接続する

## 自動起動と保存先

| 項目                        | 保存先（既定）                                                   |
| --------------------------- | ---------------------------------------------------------------- |
| ホスト側 profile            | `~/.local/state/t3-sandbox/profiles/<sandbox-name>.json`         |
| 履歴・設定・worktree・clone | `~/.local/share/t3-sandbox/<sandbox-name>/t3/`                   |
| macOS サービス              | `~/Library/LaunchAgents/local.t3-sandbox.<sandbox-name>.plist`   |
| macOS ログ                  | `~/.local/state/t3-sandbox/logs/<sandbox-name>.log`              |
| Linux サービス              | `~/.config/systemd/user/local.t3-sandbox.<sandbox-name>.service` |

データ領域はそのアカウントの sandbox に追加 mount し、ホスト用 profile は mount の外に置く。
XDG_DATA_HOME / XDG_STATE_HOME / XDG_CONFIG_HOME の指定にも対応。
同じ環境に別 workspace / port を指定して setup を再実行した場合は、既存設定を変更せず停止する。
別アカウントを追加しても既存アカウントの T3 とデータを変更しない。
データはホストに永続化されるが、sandbox の削除・再作成は動いている作業を終了し、
追加の provider ログインが必要になることもある。認証情報を template に焼き込まない。

macOS は GUI ログイン後に起動する。Docker Sandboxes 自体も起動しておく。
サービスの異常終了時は再試行するが、PC の電源オフ・スリープ中は接続できない。
Linux は対応環境に sbx を別途導入し、systemd user service を利用する必要がある。
このリポジトリの sbx 導入設定は macOS 用。WSL2 ではこの microVM 構成は利用できない。
Linux でログアウト後も維持する場合は、管理者の方針に従って lingering を設定する。

診断・保守時だけターミナルを使う:

```bash
mise run t3:cli -- --sbx account2 ports
mise run t3:cli -- --sbx account2 server-status
```

サービスを止める際は実行中の作業を確認する。
sandbox を停止するだけだとサービスが再試行する。
sandbox を削除した場合はサービス経由で再作成せず、共有環境なら `mise run t3:setup -- --sbx work3`、
専用環境なら対象リポジトリ内で `mise run t3:setup -- --repo --sbx work3` を実行し、
再作成時の plan を手動で確認・承認する。サービスからの無条件な自動承認は行わない。

### 設定済み sandbox を削除する

共有環境は `mise run t3:reset`、専用環境は対象リポジトリで `mise run t3:reset -- --repo` を実行し、fzf でアカウントを選んで削除を確認する。
自動起動サービスを解除し、sandbox を停止してから削除する。ホスト側の登録も削除し、公開ポートを解放する。
実行中の作業は中断されるため、sandbox 内だけにある必要なファイルは先に保存する。
ホストに保存された T3 の設定と履歴は残る。
また使う場合は共有環境なら `mise run t3:setup`、専用環境なら `mise run t3:setup -- --repo` で作成する。
削除の途中でエラーが出たら、原因を解消して同じ reset コマンドを再実行する。

### macOS で旧 sandbox の自動起動を解除する

旧 `t3-account1`、`t3-account2`、`t3-work3`、`t3-oauth` は、LaunchAgent の `KeepAlive` により、sandbox を削除しても再作成されることがある。
対象の環境で作業を終えてから、Mac のターミナルで自動起動を無効にし、登録中のジョブを取り除く。
以下は `account1` と `work3` の例。対象に応じてループ内のアカウント一覧を変更する。

```sh
for account in account1 work3; do
  service="gui/$(id -u)/local.t3-sandbox.$account"
  launchctl disable "$service" || continue
  if launchctl print "$service" >/dev/null 2>&1; then
    launchctl bootout "$service" || continue
  fi
done
```

自動起動を解除できたアカウントごとに、`sbx ls` で `t3-<account>` が残っているか確認する。
必要なファイルを保存したら、同じアカウント名を入れて `sbx stop t3-<account>` と `sbx rm t3-<account>` を実行する。
この自動起動解除は旧サービスのラベルだけを対象とする。T3 のホスト側データは
`${XDG_DATA_HOME:-$HOME/.local/share}/t3-sandbox/` 以下に残る。

## 検証と実機確認

mise タスクは初回設定の `t3:setup`、接続・診断用の `t3:cli`、sandbox 削除用の `t3:reset`。
ポート確認・サービス状態・再起動も `t3:cli` のメニューから実行できる。
処理本体は `local/bin/t3-sandbox` の Python スクリプトに置き、
自動起動サービスは mise でツール環境を読み込んでから、このスクリプトを直接呼び出す。

以前のタスク定義から更新する場合は、dotfiles の checkout root へ移動して配置する。

```sh
cd /path/to/dotfiles
mise bootstrap dotfiles apply
```

続いて `mise run t3:cli` で**restart-server** → 設定済みの Sandbox を選ぶ。
設定済みのプロファイルごとに一度実行する。
これで既存サービスの呼び出し先も更新される。実行中の作業は先に終了する。
この作業環境には `sbx` と `/dev/kvm` がないため、**microVM、LaunchAgent / systemd の実起動、
実際の Claude 認証とスマホ接続は未確認**。
実機ではアプリで作った複数スレッドが別 worktree・同一アカウントの sbx を使うこと、
アカウント切替、PC 再ログイン後の再接続を確認する。

参考: [公式 README](https://github.com/pingdotgg/t3code)、
[リモートアクセス](https://github.com/pingdotgg/t3code/blob/main/docs/user/remote-access.md)、
[worktree 設定](https://github.com/pingdotgg/t3code/blob/main/docs/user/project-settings.md)。

## Threebot

[Threebot](https://github.com/swk-tools/threebot) は、T3 Code の長寿命スレッドを「話しかけられる Bot」にするアプリ。
Bot は T3 スレッドとして、メモリは Threebot のデータ（Markdown）として保存される。Bot のスレッドは T3 Code からいつでも開ける。
AI の契約は T3 Code が使っているものをそのまま使う。

### どこで動くか

Threebot 本体（gateway）は**ホストで動かす**。sbx の中では動かさない。
Bot の頭脳（エージェント）は T3 サーバーが動かすので、この構成では sbx の中になる。

```text
ホスト（Mac）
  ├─ T3 Code アプリ ───────────────┐
  ├─ ホストのブラウザ               │
  │     └─ http://127.0.0.1:3600    │  sbx ごとのポート（oauth の例）
  ├─ Threebot gateway（sbx ごとの launchd / systemd の常駐サービス）
  │     ├─ ~/.threebot/sbx/<sandbox 名>/（設定・Bot のフォルダ・メモリ・Vault）
  │     └─ 127.0.0.1:3800 ──────────┤  公開ポート（oauth の例）
  └─ sbx                            │
        └─ T3 サーバー :3773 ◀──────┘
              └─ Bot のスレッド（エージェントがここで動く）
```

- **Threebot の画面**: ホストのブラウザで開く。スマホは `127.0.0.1` を開けないので、Remote access（Tailscale / Cloudflare）のリンクを使う。T3 Code アプリとは別の画面で、同じ T3 サーバーを見ている。
- **gateway と T3 サーバー**: gateway が `--t3-url`（ホストの公開ポート）経由で T3 サーバーにつなぐ。
- **Bot のスレッド**: 通常の T3 スレッドなので、T3 Code アプリのサイドバーにも出る。文脈は、T3 Code でセッションを切ったときと同じ扱い。
- **Bot のフォルダ**: ホストの `~/.threebot/sbx/<sandbox 名>/bots` にあるが、エージェントは sbx 内で動くため、同じパスを sbx に mount する必要がある（下の「この構成での注意」）。

ここまでは公式 doc と実装から読み取った構成で、実機では未確認。

### 導入

Node.js 22.18 以上が必要。`config/mise/config.toml` の `core:node` と `github:swk-tools/threebot` で本体の導入を管理する。macOS / Linux が対象。配布元は [swk-tools/threebot](https://github.com/swk-tools/threebot)（旧 `n1stal/threebot`）。Renovate が通常の GitHub release として固定バージョンを追跡する。

設定を通常の dotfiles 手順で配置した後、ホームから以下を実行する。

```bash
cd ~
mise install core:node github:swk-tools/threebot
mise exec -- threebot --version
mise exec -- threebot --help
```

リリースの `threebot-<version>.tar.gz` は実行バイナリではなく、ビルド済み Web UI と `server/` のソース・lockfile を含む。mise が展開し、ツール単位の `postinstall` で `npm ci --omit=dev` を実行して `bin/threebot` を CLI へリンクする。`depends` は導入順を指定するだけなので、上のコマンドでは Node も明示して先に導入する。インストール時に `threebot up` やサービス登録は行わず、追加の mise task も作らない。

公式インストーラーで導入済みの場合は `type -a threebot` を確認する。`~/.local/bin/threebot` の旧ランチャーが優先されていたら、内容が公式インストーラー生成のものか確認して別名に退避し、新しいターミナルで `command -v threebot` が mise の導入先を指すことを確かめる。`~/.threebot` の Bot・設定・認証情報は削除しない。既存のサービスは古い実行パスを保持するので、下の「mise 管理版の更新」と同様に再登録する。

mise 管理版は `threebot update`、Settings → Updates からの自己更新を使わず、固定バージョンを更新する。既存の `t3bot:update` task は公式インストーラー版の `~/.local/bin/threebot` を直接実行するため、このランチャーを残している場合だけ使える。mise 管理版には使わない。

#### mise 管理版の更新

Renovate などで `config/mise/config.toml` の版を更新して配置し、ホームで `mise install core:node github:swk-tools/threebot` を実行する。作業中の Bot が終わってから、登録済みの sbx ごとに次を実行する（`oauth` は対象名に置き換える）。

```bash
mise run t3bot:service -- stop --sbx oauth
mise run t3bot:up -- --sbx oauth
```

`up` は既存のデータを使い、新しい CLI の実行パスでサービスを再登録する。単なる `restart` では保存された旧パスが変わらない。sbx を使わず公式の単一サービスで動かす場合は `threebot service uninstall` の後に `threebot up` で再登録する。旧版のサービスを再登録し終わるまで `mise prune` で古い実行ファイルを消さない。

今回の Linux 環境では隔離ディレクトリで mise の実導入、依存導入、`threebot --help`・`--version`（0.1.55）を確認した。macOS 実機、T3 への接続、サービスの実再登録は未検証。

導入後の操作は、`config/mise/tasks/t3.toml` の mise タスクから行う。

| タスク                               | 中身                                                                                                                                                                                                                                         |
| ------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `mise run t3bot:up -- <引数>`        | sbx ごとの Threebot の初回設定とサービスの起動。`--sbx <アカウント>` か fzf で sbx を選ぶ。`--tailscale` も渡せる                                                                                                                            |
| `mise run t3bot:update`              | 公式インストーラー版専用の `~/.local/bin/threebot update`。新しいリリースへ更新し、登録済みの sbx ごとの Threebot を再起動する（`--check` では再起動しない）                                                                                 |
| `mise run t3bot:service -- <操作>`   | sbx ごとの Threebot のサービス。`status`（`--sbx` が無ければ全 sbx）・`start`・`stop`・`restart`・`uninstall`。操作を省くと fzf で選ぶ（端末でなければ `status`）。`--all` で登録済みすべて。`stop` は登録を残すので次回ログイン時に起動する |
| `mise run t3bot:tailscale -- <操作>` | sbx ごとの Threebot の `threebot tailscale`。`on`（既定）・`off`・`status`                                                                                                                                                                   |

Threebot 0.1.56 からは、読み取り専用の診断 `threebot doctor` が使える。sbx ごとの Threebot は `THREEBOT_HOME` を
付けて実行すると、その sbx の `.env`（`PORT`・`T3_URL`）を読み、gateway の応答、T3 への接続、Node の版、ディスク、
外部公開の状態（パスワード無しで公開していないか）を確かめる。

```bash
THREEBOT_HOME=~/.threebot/sbx/oauth mise exec -- threebot doctor          # oauth は対象の sbx 名
THREEBOT_HOME=~/.threebot/sbx/oauth mise exec -- threebot doctor --json   # スクリプトから見るとき
```

`t3-sandbox` は sbx ごとの名前（`local.t3-sandbox.threebot.<sandbox 名>`）でサービスを登録する。
`doctor` の「Background service」は既定名 `threebot.service` の unit ファイルだけを確認し、sbx 用サービスの状態は表示しない。
既定名の unit ファイルが無い場合は未登録と表示される。
サービスの状態は `mise run t3bot:service -- status` で確かめる。

### 使い方

1. T3 Code を起動し、プロバイダーにサインインしておく。
2. この構成（sbx 内の T3）では、先に下の「この構成での注意」の **Bot のデータの mount** を済ませる。
3. `mise run t3bot:up` を実行し、fzf で接続する sbx（`t3:setup` で登録したもの）を選ぶ。共有 sandbox なら `mise run t3bot:up -- --sbx oauth` のように指定してもよい。
   選んだ sbx 専用の Threebot（データ・ポート・サービスを sbx ごとに分ける）を設定し、トークンが無ければその sbx の T3 で発行して、バックグラウンドサービス（macOS は launchd、Linux は systemd）を起動する。表示されたアドレス（`oauth` なら <http://127.0.0.1:3600>）を開く。
   別の sbx でも `t3bot:up` を実行すると、その sbx 用の Threebot が別のポートで並んで動く。ポートの決め方は下の「この構成での注意」を参照。
   sandbox が1つも登録されていなければ、選ばずにそのまま `threebot up`（ホストの T3 `127.0.0.1:3773`、データは `~/.threebot`）を実行する。sbx の T3 に繋ぐなら、先に `t3:setup` で sandbox を登録する。
4. そのアドレスを開き、最初の Bot を作る（下の「Bot の作り方」）。Bot はスレッドとして T3 Code のサイドバーにも出る。
5. スマホは **Settings → Remote access** から Tailscale（自分の端末だけの `ts.net` リンク）か Cloudflare（パスワード設定後に公開リンク）を選ぶ。
   Tailscale はコマンドでも設定できる（下の「スマホから開く（Tailscale）」）。

mise 管理版の更新は上の「mise 管理版の更新」を参照する。公式インストーラー版は `mise run t3bot:update`（Settings → Updates からも可）。その他のコマンドは `threebot help` で確認する。

### スマホから開く（Tailscale）

前提は「Tailscale で接続する場合」と同じ（Mac とスマホを同じ tailnet にログインし、MagicDNS と HTTPS Certificates を有効にし、Mac の Tailscale を接続しておく）。

1. Mac で `mise run t3bot:tailscale` を実行し、fzf で sbx を選ぶ（`-- on --sbx oauth` でも指定できる）。Threebot は `PORT + 1`（`oauth` なら 3601）に tailnet 用の listener を開き、`tailscale serve --bg --https=<ポート>` で 443・8443・8444・8445・9443 のうち空いている最初のポートに出す。
   `Threebot on your tailnet: https://<MagicDNS名>:<ポート> (only <ログイン名>)` と表示し、サービスを再起動する。
2. スマホの Tailscale の VPN をオンにし、表示された URL をブラウザーで開く。入れるのは、Mac と同じ Tailscale ユーザーでログインした端末だけ。
3. ホーム画面に追加すると、アプリ（PWA）として使える。通知も HTTPS が前提なので、この経路で受け取れる。

URL は `mise run t3bot:tailscale -- status` で再表示できる。やめるときは `mise run t3bot:tailscale -- off`（Threebot が作った route だけを消す）。
`t3:cli` の `tailscale`（T3 Code アプリ用の環境の追加）とは別の route で、HTTPS ポートが重なると Threebot は次の空きポートを使う。

### Bot の作り方

**Create New Bot** で作る。入力は次のとおり。

- **一行の役割**（任意）: Bot の名前札になる。例: 「PR レビュー係」「調べもの担当」。
- **Add more detail**: Bot が何をするか、何をしないか、どう話すかを自分の言葉で書く。ここは Details › Instructions に保存され、新しいセッションの開始時に読まれる。後からいつでも編集できる（`/clear` で今のチャットにも反映）。

Bot は一つの仕事に絞ると使いやすい。仕事ごとに Bot を分け、迷う判断は Bot に任せず「確認する」と書いておく。例:

| 作る Bot        | 役割に書く例 | 詳細に書くこと                                                                                                            |
| --------------- | ------------ | ------------------------------------------------------------------------------------------------------------------------- |
| Renovate 追従係 | ツール更新係 | 下の「Renovate 追従係」の指示文を貼る。**Routine** で毎日動かす                                                           |
| 調べもの担当    | 技術リサーチ | 結論を先に、出典の URL を付ける、推測と事実を分ける、日本語で簡潔に                                                       |
| 毎朝のまとめ役  | 朝のブリーフ | 昨日の変更とやり残しを短くまとめる。**Routine**（「平日の朝 8 時に」のように頼む）で定期実行する                          |
| 設定メンテ係    | dotfiles 係  | このリポジトリの `CLAUDE.md` のルールに従う、配置済みファイルは直接編集せずリポジトリ内のソースを直す、変更は先に提案する |

#### Renovate 追従係

主要ツールの Renovate PR が出たら、リリースノートを読んで新機能や設定を HTML のレポートにまとめ、Renovate PR を base にした追従 PR で、このリポジトリに入れると良い設定や非推奨への対応を入れる Bot。
Threebot に Webhook のような起動の仕組みは見つかっていないため、PR の作成には反応できない。Routine で定期的に open PR を確認する。

Renovate のブランチには commit しない。Renovate は自分以外の commit があるブランチを更新しなくなるため、変更は Renovate のブランチから切った追従ブランチで行う。
Renovate が base を force-push・rebase したら、Bot は追従ブランチを載せ替える（指示文の 8）。追従 PR は gh stack に登録しない。stack だと main のルールをバイパスできず、マージできないため。

**準備**（sbx 内のエージェントが使うもの。どれも実機では未確認）

1. sbx 内で `gh auth status` が通ることを確認する。PR の作成と push に使う。
2. Bot の作業フォルダ `~/.threebot/sbx/<sandbox 名>/bots/<slug>` は Git リポジトリではない。作業用の clone は Bot に作らせる（指示文の 1）。ホストの `~/dotfiles` は配置に使う checkout なので、Bot には触らせない。
3. Bot を作り、**Add more detail** に次の指示文を貼る。対象を増やすときは、指示文の「対象」に足す。
4. Bot のチャットで「毎日 9 時に Renovate PR を確認して」と頼み、Routine を作らせる。最初の数回は Routine を待たず、チャットで「今すぐ確認して」と頼み、追従 PR の質を見る。

```text
## What this Bot does
あなたは ryo246912/dotfiles の Renovate 追従係です。日本語で書きます。

対象: open の Renovate PR のうち、次の依存を更新するもの
- jdx/mise
- dyoshikawa/rulesync
- docker/sbx-releases
- t3
- jdx/mise-action
- pnpm
- jdx/fnox
- openai/codex
- anthropics/claude-code
- astral-sh/ruff
- atuin
- crit
- plannotator
- ccmanager
- tmux
- kenn-io/agentsview
- apm
- basic-memory

手順:
1. 作業フォルダの repos/dotfiles に clone が無ければ `gh repo clone ryo246912/dotfiles repos/dotfiles` で作る。あれば `git -C repos/dotfiles fetch origin && git -C repos/dotfiles switch main && git -C repos/dotfiles pull --ff-only origin main` で main を最新にする（作業フォルダ自体は Git リポジトリではないので、git は `-C repos/dotfiles` を付けて実行する）。
2. `gh pr list --repo ryo246912/dotfiles --author app/renovate --state open --json number,title,body,url` で対象 PR を探す。
3. メモリの「確認済み」に同じ PR 番号とバージョンがあれば飛ばす。
4. PR 本文の Release Notes を読む。本文が切り詰められている（"truncated"）ときは、`gh release list --repo <owner>/<repo> --limit 50` でタグを並べ、現在のバージョンから新しいバージョンまでのタグを選び、それぞれ `gh release view <tag> --repo <owner>/<repo>` で読む（`gh release view` は1つのタグしか返さない）。
5. repos/dotfiles の該当する設定とドキュメントを読み、次を探す。新しく追加された新機能や設定をまとめて HTML でレポートする。
   - 破壊的変更や非推奨で、このリポジトリが影響を受ける箇所
   - このリポジトリの使い方で役に立つ新しい設定・オプション・コマンド
   - 新しい機能で置き換えられる、自前の回避策やスクリプト
6. 見つかったら Renovate PR を base にした PR を作り、リポジトリの CLAUDE.md と docs/ のルールに従って、新規機能やおすすめの設定追加や非推奨の設定の変更を行う。新規機能のレポートは Markdown で PR 本文に全文載せる（HTML は library/ に保存するだけで、添付しない）。何も無ければ PR を作らず、メモリにだけ残す。
7. PR 番号、バージョン、追従 PR の URL をメモリの「確認済み」に書く。
8. 追従 PR を base に追従させる。実行のたびに、open の追従 PR ごとに `git merge-base --is-ancestor origin/<Renovateブランチ> origin/<追従ブランチ>` で確認し、Renovate が base を force-push・rebase していたら、追従ブランチだけを `git rebase --onto origin/<Renovateブランチ> <旧baseのhead> <追従ブランチ>` で載せ替えて `git push --force-with-lease` する。競合したら解消し、解消できなければ報告する。Renovate PR が新しいバージョンに上がっていたら、手順 4〜6 で追加分も確認する。GitHub の PR stack（gh stack）には登録しない（stack だと main のルールでバイパスできず ryo がマージできないため）。

## What this Bot doesn't do
- Renovate のブランチへの commit、PR のマージ・close、ホストの ~/dotfiles への変更と `mise bootstrap dotfiles apply`
```

Bot は作業の中で学んだことを自分のメモリに書き、`memory/` 以下の Markdown として残す。Memory タブで読み書きできる。
定期実行したい仕事は Routine（T3 の scheduled task）にする。お金や本人確認のように自分で決めるべきことは、Bot が止まって聞いてくれる。
Bot 同士の連携や Vault（ログイン情報）、Projects ボード（beta、既定はオフ）は、必要になってから
[公式の README](https://github.com/swk-tools/threebot#whats-in-it) を見て設定する。

Threebot は既定で `127.0.0.1` だけを待ち受け、サインインはない。外へ公開する場合は上記の Remote access か、
[self-hosting](https://github.com/swk-tools/threebot/blob/main/docs/self-hosting.md) の手順に従う。

### この構成での注意

- Threebot は T3 Code と**同じマシン**で動かす前提で、既定の接続先は `127.0.0.1:3773`、既定のポートは `3780`（tailnet 用に `3781`）。
  この構成の T3 サーバーは sbx 内にあり、ホストには `3800–3839` で公開されるため、既定のままでは接続できない。
- **sbx ごとの Threebot**: `mise run t3bot:up` は、選んだ sbx 専用の Threebot を立ち上げる。sbx ごとにデータ・ポート・サービスを分けるため、複数の sbx の Threebot を同時に動かせる。

  | 項目               | 値                                                                                          |
  | ------------------ | ------------------------------------------------------------------------------------------- |
  | データ             | `~/.threebot/sbx/<sandbox 名>`（`THREEBOT_HOME`。`.env`・`t3-token`・`bots/`・Vault・ログ） |
  | ポート             | `3600 + 2 ×（sbx の公開ポート − 3800）`。tailnet 用に次の番号も使う                         |
  | サービス           | macOS は `local.t3-sandbox.threebot.<sandbox 名>`（launchd）、Linux は同名の systemd unit   |
  | 接続先（`T3_URL`） | その sbx の公開ポート（`http://127.0.0.1:<公開ポート>`）                                    |

  例: `oauth`（`3800`）は `3600`、`account1`（`3810`）は `3620`、`work3`（`3839`）は `3678`、`work3-2`（`3849`）は `3698`（tailnet 用は `3699`）。ポートは `3600–3699` に収まり、ホストの T3（`3773`）や Threebot の既定（`3780`・`3781`）とも重ならない。
  上流の `threebot up` が登録するサービスは名前が固定で、2 つ目の登録が 1 つ目を上書きする。そのため `t3bot:up` は `threebot up --no-service` で設定だけを書き、サービスは `t3-sandbox` が sbx ごとの名前で登録する。サービスは `threebot serve` を `THREEBOT_HOME` 付きで動かす。
  `up` は毎回サービスを登録し直して再起動するので、Linux でも設定の変更がそのまま反映される。
  `--t3-url` を付けた場合と、sandbox が1つも登録されていない場合は、従来どおり既定の `~/.threebot` で `threebot up` を実行する。
  sbx 以外の T3 につなぐときは `mise run t3bot:up -- --t3-url http://127.0.0.1:3773` のように指定する（中身は `threebot up --t3-url <URL>`）。値は `~/.threebot/.env` の `T3_URL` に保存され、以降の `up` で変わるのは `--t3-url` と `--port` を指定したときだけ。環境変数 `T3_URL` を後から設定しても既存の `.env` は変わらない。
  `--sbx` は sandbox 用の引数なので、sandbox が未登録でも上流の `threebot` には渡さず、`t3:setup` を先に実行するよう案内して止まる。

- **トークン**: `t3bot:up` は `~/.threebot/sbx/<sandbox 名>/t3-token` が無ければ、その sbx の T3 で `auth session issue --ttl 365d --label threebot --token-only` を実行して発行する（最後の行だけを保存する）。
  `threebot up` 自身はホストの `~/.t3` で発行するが、sbx の T3 は自分専用の署名鍵で検証するため、そのトークンは通らない。
  発行し直すときは、その `t3-token` を消してから `t3bot:up` を実行する。発行に失敗した場合は止まり、サービスは登録しない。
- **Bot のデータ**: Bot のメモリと指示ファイルは `~/.threebot/sbx/<sandbox 名>/bots`（`BOTS_ROOT`）に作られる。
  sbx 内の T3 がそのパスを作業ディレクトリに使うため、`BOTS_ROOT` を sbx 内の**同じ絶対パス**で mount する。
  `t3:setup` は、新しく作る sandbox に、その sandbox 用の `bots/` だけを同じ絶対パスで書き込み可能 mount する（ディレクトリは無ければ作る）。
  mount を付けたくない sandbox は `--no-threebot-bots` を指定する。
  設定は profile に保存されるため、sandbox の再作成でも mount が維持される。`SBX_AGENT_MOUNTS` を手で組み立てる必要は無い。

  ```sh
  mise run t3:setup -- --sbx oauth
  ```

  専用環境（`--repo`）の Bot なら、対象リポジトリ内で `mise run t3:setup -- --repo --sbx oauth` にし、`t3bot:up` の fzf でその sandbox を選ぶ（`--sbx` が指すのは共有 sandbox だけ）。実機では未確認。
  mount は sandbox ごとに別のディレクトリなので、他の sandbox の Bot のデータは見えない。
  未設定のまま Bot を使うと、`ls: cannot access '/Users/<ユーザー>/.threebot/sbx/...'` のようなエラーになる。

  mount は sandbox の作成時にしか付けられない。profile の `threebot_bots` の値で扱いが分かれる。

  | profile の `threebot_bots`      | 扱い                                                                       |
  | ------------------------------- | -------------------------------------------------------------------------- |
  | `true`                          | 付いている。再作成は不要                                                   |
  | 未記録（旧 sandbox）            | `mise run sandbox:recreate` で作り直すと mount が付き、`true` が保存される |
  | `false`（`--no-threebot-bots`） | 作り直しても付かない                                                       |

  `sandbox:recreate` は実行中のセッションを終了し、sandbox 内だけにあるファイルを消す。workspace とホスト側の T3 のデータは残る。実行中の作業を終えてから行う。

  `--no-threebot-bots` で作ったが `threebot_bots` が記録されていない sandbox は、旧 sandbox と区別できず、`recreate` で mount が付く。付けたくなければ、削除してから `--no-threebot-bots` 付きで作り直す。

  `false` の sandbox に付けるときは、次の順で行う。

  1. 必要なデータを保存する。
  2. 上の「設定済み sandbox を削除する」の手順で削除する。
  3. `t3:setup` で作り直す。`--threebot-bots` は `t3:setup` のオプションで、`recreate` には渡せない。共有 sandbox は `mise run t3:setup -- --sbx oauth --threebot-bots`、専用環境は対象リポジトリ内で `mise run t3:setup -- --repo --sbx oauth --threebot-bots`。
  4. sandbox 内で `ls ~/.threebot/sbx/<sandbox 名>/bots` が見えることを確かめる。`recreate` した場合も同じ確認をする。

  `~/.threebot/sbx/<sandbox 名>` 全体は mount しない。同じ場所の `.vault-key` と `t3-token` が sandbox から読めてしまう。
  `t3:reset` で sandbox を削除すると、その sandbox の Threebot のサービスも削除する。データは残る。

- **以前の `~/.threebot` からの移行**: sbx ごとに分ける前に `~/.threebot` で動かしていた Threebot は自動では移さない。続けて使う Bot があれば、次の手順で移す（実機では未確認）。
  1. `threebot service uninstall` で既定のサービス（`3780`）を止める。
  2. `mkdir -p ~/.threebot/sbx/<sandbox 名>` を作り、`~/.threebot` の `bots/`、`vault.enc`、`.vault-key`、`.bot-mcp-token` をそこへ移す。`.env` と `t3-token` は移さない（`t3bot:up` が作り直す）。
  3. 上の「Bot のデータ」の手順で、その sandbox を作り直す（mount 先が変わったため。`--no-threebot-bots` は付けない）。
  4. `mise run t3bot:up -- --sbx <アカウント>` を実行する。

  Bot は `.bot/bot.json` の `projectId` で T3 のプロジェクトと結び付くため、移した後も同じ T3 のプロジェクトと会話に繋がる。
  ただし Threebot は T3 のプロジェクトの名前とアイコンしか更新せず、プロジェクトのフォルダは古い `~/.threebot/bots/<slug>` のまま残る。古いパスは sandbox に mount されないため、そのままでは Bot が自分のメモリを読めない。
  T3 でプロジェクトのフォルダを新しいパスに変えられない場合は、`.bot/bot.json` の `projectId` と `mainThreadId` を `null` にして `t3bot:service -- restart` する。Threebot が新しいパスでプロジェクトとメインスレッドを作り直す。メモリと指示ファイルは残るが、以前の会話はその新しいスレッドに引き継がれない。

- **Bot のデータを残す・復旧する**: Bot の記憶は Threebot と T3 の 2 か所に分かれる。片方だけを戻すと、Bot が会話やプロジェクトを見失う。

  | 保存先                                                         | 中身                                                                                                                                                                               |
  | -------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `~/.threebot/sbx/<sandbox 名>/bots/<slug>`                     | Bot ごとのフォルダ。`memory/MEMORY.md`（メモリ）、`memory/log.md`（作業記録）、`AGENTS.md`（人格・指示）、`library/`、`.bot/bot.json`（名前と、T3 の `projectId`・`mainThreadId`） |
  | `~/.threebot/sbx/<sandbox 名>/bots/.botapp`                    | アプリのデータ。`threebot.db`（SQLite）、`settings.json`、`shared-memory.md`（Bot 共通のメモリ）、`access.json`、`session-secret`、`push.json`、`rooms.json`、`projects.json` など |
  | `~/.threebot/sbx/<sandbox 名>`                                 | `vault.enc` と `.vault-key`（Vault。2 つ揃わないと復号できない）、`.bot-mcp-token`、`.env`、`t3-token`、`logs/`                                                                    |
  | `${XDG_DATA_HOME:-~/.local/share}/t3-sandbox/<sandbox 名>/t3/` | sbx の T3 のデータ。Bot のプロジェクト、会話（メインスレッド）、Routine（T3 の定期実行）はこちらにある                                                                             |

  残すときは、Threebot と T3 のサービスを止めてから、上の 2 つのディレクトリ（`~/.threebot/sbx/<sandbox 名>` と `${XDG_DATA_HOME:-~/.local/share}/t3-sandbox/<sandbox 名>/t3/`）をまとめて複製する。`threebot.db` は WAL モードの SQLite なので、動いている間に複製すると書き込み途中の状態になることがある。T3 も同じ理由で、sandbox まで止めてから複製する。

  ```sh
  # --sbx は共有 sandbox しか指せないので、専用 sandbox も選べる fzf で対象を選ぶ
  mise run t3bot:service -- stop
  # T3 の自動起動も止める。止めないと sandbox が再起動される
  case "$(uname)" in
    Darwin) launchctl bootout "gui/$(id -u)/local.t3-sandbox.<sandbox 名>" ;;
    Linux) systemctl --user stop local.t3-sandbox.<sandbox 名> ;;
  esac
  sbx stop <sandbox 名>
  data="${XDG_DATA_HOME:-$HOME/.local/share}"
  # Vault の鍵や token を含むので、本人だけが読める 0600 にする。umask は既存のファイルに効かないため chmod も行う
  archive=~/threebot-<sandbox 名>-$(date +%Y%m%d).tgz
  (umask 077; tar -czf "$archive" -C / \
    "${HOME#/}/.threebot/sbx/<sandbox 名>" "${data#/}/t3-sandbox/<sandbox 名>/t3")
  chmod 600 "$archive"
  case "$(uname)" in
    Darwin) launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/local.t3-sandbox.<sandbox 名>.plist ;;
    Linux) systemctl --user start local.t3-sandbox.<sandbox 名> ;;
  esac
  mise run t3bot:service -- start
  ```

  `.vault-key` と `session-secret` は秘密情報なので、バックアップの置き場所にも注意する。Bot 単位で残すだけなら `bots/<slug>` だけでもよい。

  復旧するときは、同じ sandbox 名・同じ絶対パスに戻す。T3 のプロジェクトは Bot のフォルダを絶対パスで持ち、`bot.json` は T3 の `projectId` と `mainThreadId` を持つため、どちらかのパスや sandbox 名が変わると繋がらない（移すときは上の「以前の `~/.threebot` からの移行」と同じ扱いになる）。
  1. Threebot のサービスと sandbox を止める（上と同じ）。
  2. 2 つのディレクトリを元のパスに展開する（`tar -xzf <バックアップ> -C /`。絶対パスから先頭の `/` を除いて固めてある）。
  3. 上のバックアップ手順の後半と同じく、OS に合わせて T3 のサービスを再開し（`launchctl bootstrap` か `systemctl --user start`）、`http://127.0.0.1:<sbx の公開ポート>` が開くことを確かめる。
  4. sandbox を mount 付きで作ってあることを確かめてから、`mise run t3bot:up` を実行し、fzf で対象の sandbox を選ぶ。

  T3 のデータが失われ、Threebot 側だけ残った場合も、Bot のメモリと指示ファイルは残る。Threebot は `projectId` が T3 に見つからない Bot に、新しいプロジェクトとメインスレッドを作り直す。以前の会話と Routine は戻らないので、Routine は作り直す。
  `t3:reset` は Threebot のサービスだけを消し、`~/.threebot/sbx/<sandbox 名>` は残す。ホスト側の T3 のデータも残る（「設定済み sandbox を削除する」）。
  `bots/` は sandbox に書き込み可能で mount されるため、Bot のエージェントが誤ってメモリを消すこともある。メモリは Markdown のファイルなので、`bots/` を Git や定期的なバックアップで履歴を残しておくと、ファイル単位で戻せる。
  バックアップと復旧の手順は、上流の実装（`server/main-bot.mts`・`server/provisioner.mts`・`server/gateway.mts`）から組み立てたもので、実機では未確認。

- **Bot の MCP**: Bot のツール（Vault と Projects）の接続先は既定で `http://127.0.0.1:<Threebot のポート>/mcp/bot`（`BOT_MCP_URL`）。sbx 内ではこれが sbx 自身を指すので、そのままでは gateway に届かない。
  sbx からホストへは `host.docker.internal` で届き、network policy で `localhost:<Threebot のポート>` を許可する必要がある（[Docker Sandboxes](docker-sandboxes.md) の「ホスト連携」）。
  この経路を使うなら `~/.threebot/sbx/<sandbox 名>/.env` に `BOT_MCP_URL=http://host.docker.internal:<Threebot のポート>/mcp/bot` を設定する。
  ただし gateway は非 loopback からの呼び出しを拒否する実装なので、この経路で通るかは未確認。通らない場合、Bot のチャット・メモリ・Routine は使えるが、Vault と Projects のツールは使えない。
- T3 Code 0.1.6 以降が必要。T3 の API 変更で壊れることがあるため、T3 を更新したら Threebot も更新する。
- 実機（`threebot` の導入、`mise run t3bot:up`、sbx 側 T3 への接続、sbx ごとのサービス登録）は、この作業環境では未確認。上流の `threebot` の実装（`server/cli.mts`・`server/service.mts`）と、偽の `threebot` / `sbx` / `systemctl` での実行で確認した。

## Fleet Canvas（macOS のカスタムフロントエンド）

[Fleet](https://github.com/Lxvi101/t3-fleet) は T3 のサイドバーに、複数マシンのエージェント・スレッド・リソースを見渡すキャンバスを追加する。現行の `main` は macOS デスクトップ用で、旧 standalone dashboard は `legacy` ブランチに分かれている。`install.sh` は現行版の導入コマンドではない。

[upstream の画面例](https://github.com/Lxvi101/t3-fleet/blob/b605bd8c20dc08b4b9f5d8bbc6fc6f30010687cc/docs/canvas.png)（README 掲載、デモデータ）。マシンを起点に各スレッドのカードを線でつなぎ、実行中・入力待ちや親子関係を表示する。

### 前提と導入

- 署名済みの **T3 Code (Nightly)** macOS アプリと、**View → Use Custom Frontend…** メニューが必要。upstream の動作確認対象は Beta の T3 **0.1.16**。このリポジトリで使う Nightly との互換性は未検証。
- 既存の T3 デスクトップに接続済みのマシンを使う。リモート側は macOS 以外でもよく、sandbox の接続は本書の `t3:setup` / `t3:cli` の手順で先に済ませる。
- ビルドは T3 アプリ内の Electron runtime を使う。Node・Bun の追加導入、MCP 登録、サーバー起動、専用ポートの公開は不要。sandbox image へ Fleet を導入しない。

`config-mac/mise/config.mac.toml` の `http:t3-fleet` でソースの取得とビルドを管理する。`postinstall` は T3 Code (Nightly) アプリがある場合に、そのパスを `T3_APP` として upstream の `build.sh` に渡す。初期セットアップでアプリがまだ無い場合はソースの取得だけで完了し、ビルドをスキップした旨を表示する。ビルドには**署名済み T3 Code macOS アプリが必要**で、署名が不正、互換性チェックが通らない場合は mise のインストールも失敗する。

`mise install` はアプリがあれば取得直後にビルドも実行するため、実行前に固定 commit の [`build.sh`](https://github.com/Lxvi101/t3-fleet/blob/b605bd8c20dc08b4b9f5d8bbc6fc6f30010687cc/build.sh) を確認する。ビルドはホームの `~/.t3/frontends/t3-fleet` を更新する。dotfiles の配置と同様、配置を伴う実行は worktree から行わず、通常の配置を `~/dotfiles` checkout で済ませた後、Mac のホームから実行する。

```bash
cd ~
mise install http:t3-fleet
```

この設定の既定のアプリ位置は `/Applications/T3 Code (Nightly).app`。別の位置なら `T3_APP="/absolute/path/to/T3 Code (Nightly).app" mise install http:t3-fleet` を実行する。以前の設定で同じ commit のソースを取得済みの場合や、アプリ未導入でビルドをスキップした場合は、アプリ導入後に `mise install --force http:t3-fleet` で再導入して `postinstall` を実行する。別のアプリ位置を使う場合は `T3_APP="/absolute/path/to/T3 Code (Nightly).app" mise install --force http:t3-fleet` と指定する。

ビルドに失敗した場合は、署名や互換性などの原因を解消してから `mise install --force http:t3-fleet` で再試行する。古い mise では `postinstall` の失敗後もインストール済み状態が残ることがあり、通常の `mise install` ではビルドが再実行されない。別のアプリ位置を使う場合は、再試行にも `T3_APP="/absolute/path/to/T3 Code (Nightly).app" mise install --force http:t3-fleet` を指定する。

ビルドは署名検証・upstream のテスト・生成 JavaScript の構文確認を行い、`~/.t3/frontends/t3-fleet` を生成する。署名済みアプリ本体は変更しない。

### 初回の選択と確認

1. T3 の未送信の下書きを保存する。
2. T3 の **View → Use Custom Frontend…** を選ぶ。フォルダー選択で **⌘⇧G** を押し、`~/.t3/frontends/t3-fleet` を選ぶ。
3. 内容を信頼できる場合に **Trust and Use** を選ぶ。カスタムフロントエンドには T3 デスクトップと同じ権限が渡る。
4. サイドバー下部の **Fleet** を開く。接続済みマシンとスレッドが表示されることを確認する。古い表示なら下書きを保存して **⌘⇧R** で再読み込みする。

### 代表的な操作

| 操作                             | 用途                                         |
| -------------------------------- | -------------------------------------------- |
| Live / 24h / 7d、マシン選択、`/` | 進行中・最近のスレッドを絞り込む             |
| Needs input、スレッドのカード    | 質問・承認待ちを探し、該当スレッドを開く     |
| ドラッグ、ピン、Projects         | スレッドを配置し、プロジェクト単位で整理する |
| `F` / `0`、ピンチ、`+` / `−`     | 全体表示 / 実寸、ズーム                      |
| 端末・ブランチのアイコン         | 最近の操作や Git 変更を表示する              |
| ブラウザー・スマホのボタン       | T3 にあるセッションを閲覧専用で表示する      |
| Note                             | ローカルのメモ・チェックリスト・画像を置く   |
| Usage / Machines                 | 使用量・残り枠、CPU・RAM を確認する          |

地球アイコンのプレビューには、この Mac から到達できる loopback URL を指定する。サイトによっては埋め込めない。

キャンバスはデスクトップ profile の local storage（`fleet.canvas.v1`）に保存され、他端末へは同期しない。再ビルドでは保持されるが、アプリの storage を消すと失われることがある。メモは Fleet からエージェントへ送信されない。認証情報・接続 secret・生成された T3 client はこのリポジトリへ追加しない。

### 更新と復旧

Fleet のソースは commit 固定。更新するときは upstream の変更を確認して、リポジトリの `config-mac/mise/config.mac.toml` の `http:t3-fleet.version` を対象の commit SHA に書き換える。設定を通常の dotfiles 手順で配置した後、Mac のホームで次を実行する。別のアプリ位置を使う場合は、初回と同じ `T3_APP` を以下の `mise install` にも指定する。mise の取得ディレクトリ内で `git pull` は行わない。

```bash
cd ~
mise install http:t3-fleet
```

**T3 アプリ更新後も再ビルドが必要**。同じ Fleet の版が既に導入済みなら通常の `mise install` では `postinstall` が再実行されないため、ホームから次を実行する。

```bash
cd ~
cd "$(mise where http:t3-fleet)"
T3_APP="/Applications/T3 Code (Nightly).app" ./build.sh
```

別のアプリ位置を使う場合は、上の `T3_APP="/Applications/T3 Code (Nightly).app" ./build.sh` を `T3_APP="/absolute/path/to/T3 Code (Nightly).app" ./build.sh` に置き換える。`T3_APP` は初回のコマンドから引き継がれないため、再導入・再ビルドのたびに指定する。

ビルド用の mise task は定義しない。upstream の自動 updater は版別のソースパスを LaunchAgent に保存するため、この構成では登録せず手動で再ビルドする。

不具合時は **View → Restore Bundled Frontend** で標準表示へ戻す。Fleet は T3 内部 API に依存するため、ビルド成功だけでは実画面の互換性まで保証できない。

今回の検証環境は Linux で macOS アプリが無いため、ソース取得・upstream の 17 テスト・掲載したシェル構文を確認した。postinstall は一時ディレクトリの代替 build.sh で実行パスと失敗の伝搬を確認した。署名検証を含む実ビルド、Trust and Use、接続済みマシンの実画面操作は **未検証**。

仕様の根拠: [upstream README（固定 commit）](https://github.com/Lxvi101/t3-fleet/blob/b605bd8c20dc08b4b9f5d8bbc6fc6f30010687cc/README.md)、[build.sh](https://github.com/Lxvi101/t3-fleet/blob/b605bd8c20dc08b4b9f5d8bbc6fc6f30010687cc/build.sh)、[rebuild.sh](https://github.com/Lxvi101/t3-fleet/blob/b605bd8c20dc08b4b9f5d8bbc6fc6f30010687cc/rebuild.sh)、[updater](https://github.com/Lxvi101/t3-fleet/blob/b605bd8c20dc08b4b9f5d8bbc6fc6f30010687cc/install-updater.sh)。
