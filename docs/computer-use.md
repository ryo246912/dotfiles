# macOS の Cua Driver と ego lite

Cua Driver は Mac のネイティブアプリを操作し、ego lite はブラウザ作業をタスクごとの Space で実行します。両方を使うと、ブラウザで自分が作業を続けながら、エージェントに別の Web タスクや Mac アプリの確認を任せられます。

## 導入

### Cua Driver

`config-mac/mise/config.mac.toml` の `[bootstrap.packages]` で [Homebrew の `cuadriver` cask](https://formulae.brew.sh/cask/cuadriver) を宣言しています。Mac で次を実行すると、他のパッケージと一緒に導入されます。

```bash
mise bootstrap packages apply
```

1. ローカルの Mac で `cua-driver permissions grant` を実行します。システム設定の「プライバシーとセキュリティ」で **CuaDriver** に「アクセシビリティ」と「画面とシステムオーディオ録音」を許可します。
2. `cua-driver doctor` で状態を確認し、`cua-driver call list_apps '{}'` でアプリ一覧を取得します。
3. Docker Sandbox のエージェントからは、`config/sbx/mcp.yml` の `cua-driver` を `sbx mcp` の gateway 経由で使います。MCP サーバはホストで動くため、Sandbox 内に Cua Driver は不要です。手順は [Docker Sandbox から Cua Driver を使う](docker-sandboxes.md#cua-driver)を参照してください。

このリポジトリはホストのエージェントに MCP を登録しません（[MCP の扱い](docker-sandboxes.md#mcp-の扱い)）。ホストの Claude Code や Codex で直接使う場合は、手元で個別に追加します。

```bash
claude mcp add --scope user --transport stdio cua-driver -- "$(command -v cua-driver)" mcp
codex -c "mcp_servers.cua-driver.command=\"$(command -v cua-driver)\"" -c 'mcp_servers.cua-driver.args=["mcp"]'
```

`codex -c` は CLI から起動したセッションだけに効きます。T3 Code・Orca・Conductor など GUI から起動する Codex で使う場合は、起動元が読む Codex の設定に次の TOML を手元で追加し、セッションを開き直します。`command` は `command -v cua-driver` の結果に置き換えます。

```toml
[mcp_servers.cua-driver]
command = "/opt/homebrew/bin/cua-driver"
args = ["mcp"]
```

この dotfiles では `~/.codex/config.toml` がリポジトリの `codex/config.toml` への symlink なので、追記先はこの tracked ファイルになります。この追加はコミットしません。`sbx-agent codex` の Sandbox は同じファイルをマウントして読むため、未コミットでも Sandbox の Codex が、Sandbox 内に無い `cua-driver` を起動しようとします。`sbx-agent codex` を使う間は、追加した節に `enabled = false` を足すか節を外し、Sandbox では [gateway 経由の手順](docker-sandboxes.md#cua-driver)を使います。

Cua Spaces で Driver をセットアップ済みの Mac は、そのアプリの **Cua Driver → Test now** で既存の接続を確認できます。設定手順は単体版向けです。 [Cua Driver](https://github.com/trycua/cua/tree/main/libs/cua-driver) · [Cua Spaces の設定](https://cua.ai/docs/cua-driver/guides/cua-spaces)

依頼例

> Cua Driver で、開いているテキストエディタの対象ウィンドウを指定して、アクセシビリティツリーから表示中のコントロール名を確認して。ウィンドウは前面に出さず、入力や保存はしないで。

Cua Driver はアプリが公開するアクセシビリティツリーを参照し、クリックや入力をウィンドウに送れます。連続する操作はバッチで実行できます。バックグラウンドで処理できる操作はアプリと入力方式によって異なります。 [macOS の操作仕様](https://github.com/trycua/cua/blob/main/libs/cua-driver/rust/Skills/cua-driver/MACOS.md)

#### Finder でダウンロードしたファイルを確認する

Mac 上で Finder の「ダウンロード」フォルダを開き、Cua Driver に対象ウィンドウを指定します。Finder が公開している UI 要素を参照し、表示中のファイル名の確認や項目の選択ができます。ファイルを開く、名前を変更する、移動する操作も、対応する UI と権限が揃えば依頼できます。Finder が別のアプリを開く操作や、システムの確認ダイアログでは、ウィンドウが前面に出たり手動確認が必要になったりします。 [macOS の操作仕様](https://github.com/trycua/cua/blob/main/libs/cua-driver/rust/Skills/cua-driver/MACOS.md)

> Cua Driver で Finder の「ダウンロード」ウィンドウを確認し、表示中の PDF の名前を教えて。ファイルは開かず、移動や削除もしないで。

ファイル名の一覧や移動だけなら、シェルから `~/Downloads` を直接扱うほうが簡単です。Cua Driver は、Finder にどう表示されるか、アプリの設定でどの項目が選択されているかなど、GUI の状態を確認したいときに役立ちます。

#### computer use との違い

computer use はエージェントがデスクトップを見て操作する機能の総称で、Cua Driver はそのための実装の一つです。たとえば Anthropic の API の Computer use tool では、ホスト側の実装がスクリーンショット、マウス、キーボードの操作を実行します。Cua Driver では対象のアプリとウィンドウを指定し、対応するボタンや入力欄をアクセシビリティ要素として操作できます。座標が変わっても要素を直接扱え、アプリと入力方式によっては、自分が別アプリを使っている間にバックグラウンドで実行できます。UI 要素が取得できないときは、Cua Driver でも画像や座標で操作できます。 [Cua Driver の仕組み](https://cua.ai/docs/cua-driver/concepts/how-cua-driver-works) · [Anthropic の Computer use tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool)

### ego lite

1. [公式ダウンロードページ](https://lite.ego.app/)から ego lite をインストールして起動します。初回画面で、必要なら Chrome のデータを取り込みます。ログイン状態の取り込みは初回の移行で、以降の更新はそれぞれのブラウザで管理されます。移行後に再ログインが必要なサイトもあります。
2. 初回セットアップを終えたら、エージェントと同じ環境で `command -v ego-browser` と `ego-browser skill` を実行します。CLI が見つからない場合は、起動元の PATH に `~/.local/bin` が含まれているか確認します。
3. Claude Code でスキルが表示されれば `/ego-browser`、Codex ではスキル一覧から `ego-browser` を選びます。スキル一覧に出ない場合も、シェルが使えるセッションでは `ego-browser skill` の出力に従うよう依頼できます。
4. Docker Sandbox のエージェントからは、`host-ego-browser` がホストの `ego-browser` を SSH 経由で実行します。手順は [Docker Sandbox から ego lite を使う](docker-sandboxes.md#ego-lite)を参照してください。

依頼例

> ego-browser を使って、このタスク用の新しい Space で example.com を開き、ページタイトルを教えて。

ページを構造化テキストの Snapshot として読み、移動・入力・クリック・待機を JavaScript でまとめて実行できます。複数ページで同じ確認を繰り返す作業に向いています。実行中の Space はブラウザから確認でき、必要なら引き継げます。 [ego lite 公式 README](https://github.com/citrolabs/ego-lite) · [macOS のセットアップ](https://github.com/citrolabs/ego-lite/blob/main/skills/ego-browser/references/install-macos.md)

#### 仕事用と個人用のプロフィールを選ぶ

ego lite は複数の Chrome プロフィールを取り込めます。対応バージョンでは、エージェントが `ego.listProfiles()` で候補を取得し、`ego.createTaskSpace(name, profileId)` で仕事用や個人用のプロフィールを指定して作業を始められます。省略時はアクティブな通常プロフィールか、最後に使った通常プロフィールが選ばれます。意図したプロフィールを使うには、一覧に出た `id` を明示します。同じプロフィールの Task Space は Cookie と HTTP キャッシュを共有します。別々のプロフィールは通常の Web ログインの使い分けに使えます。ブラウザ全体の CDP 操作も含めて認証情報を分離する必要がある場合は、別のブラウザ環境を使います。 [複数プロフィールの取り込み](https://github.com/citrolabs/ego-lite/issues/196) · [公式 API](https://github.com/citrolabs/ego-lite/wiki/Ego-Native-API-Reference#profiles) · [Cookie の共有範囲](https://github.com/citrolabs/ego-lite/blob/main/skills/ego-browser/references/clearing-state.md) · [CDP のプロフィール境界に関する報告](https://github.com/citrolabs/ego-lite/issues/319)

Chrome 自体は右上のプロフィールアイコンから手動で切り替えられます。Claude in Chrome は拡張機能が接続したプロフィールのログイン状態を使います。Claude Code からタスクごとにプロフィールを指定する手順は、Anthropic の公式ドキュメントでは確認できません。 [Chrome のプロフィール切り替え](https://support.google.com/chrome/answer/2364824?hl=ja) · [Claude Code の Chrome 連携](https://code.claude.com/docs/en/chrome)

### T3 Code・Orca・Conductor

ローカルの Mac 上で Claude Code または Codex を選びます。T3 Code はエージェントを実行するサーバー側、Orca は worktree のエージェントセッション側、Conductor は選択したハーネス側の設定と PATH を確認します。セッションを開き直し、Cua のアプリ一覧と ego のページタイトル取得を試します。リモートサーバーやコンテナ上のエージェントは、そのままでは手元の Mac の CLI や GUI にアクセスできません。Docker Sandbox からは、[Cua Driver](docker-sandboxes.md#cua-driver) と [ego lite](docker-sandboxes.md#ego-lite) をホスト経由で使えます。 [T3 Code](https://t3code.org/agents) · [Orca](https://orca.dev/docs/agents/claude-code) · [Conductor](https://www.conductor.build/docs/guides/providers)

## Claude in Chrome との使い分け

今開いているページで短いフォーム入力や調査を頼むなら、普段の Chrome に入れた Claude in Chrome が手軽です。ログイン済みの複数サイトで長めの作業を並行して任せたいときや、開発で使うエージェントを切り替えたいときは、ego lite の Space と CLI が役立ちます。

| 項目             | Claude in Chrome                                                    | ego lite                                                                           |
| ---------------- | ------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| 形態と準備       | Chrome 拡張。普段の Chrome に追加して使う                           | 独立した Chromium ブラウザ。初回セットアップ後は自分の日常ブラウザとしても使える   |
| 操作対象         | 開いているページや、Claude がセッション用に作る Chrome タブグループ | エージェント用の Task Space。自分のタブと作業用のタブを分けられる                  |
| 並行作業         | Claude の実行中も別のタブで作業できる                               | 複数の Task Space で作業を並行実行し、進行中の Space を確認・引き継ぎできる        |
| 対応エージェント | Claude のサイドパネル、Claude Code、Cowork との公式連携             | Claude Code、Cursor、Codex など。シェル実行ができるエージェントは CLI を利用できる |
| 操作方式         | Claude がページを読み、クリックや入力などの操作を進める             | Snapshot でページを読み、移動・入力・待機などを JavaScript にまとめて実行できる    |
| 料金             | Claude の対象有料プランが必要                                       | ブラウザ自体は無料。エージェントやモデルの料金は別                                 |
| ログイン状態     | 接続した Chrome プロフィールのログイン状態をそのまま使う            | 初回に Chrome の Cookie・拡張機能などを取り込み、その後は ego lite 側で管理する    |

ego lite の一括実行は、操作ごとのモデルとツールの往復を減らし、複雑な手順で実行時間やトークン消費を抑える設計です。公式の性能値はベンダーの測定で、タスクやモデルによって結果は変わります。Mac アプリも操作する場合は、ブラウザ作業に ego lite、アプリ操作に Cua Driver を使えます。 [ego lite 公式 README](https://github.com/citrolabs/ego-lite) · [Anthropic の利用案内](https://support.claude.com/en/articles/12012173-get-started-with-claude-in-chrome) · [対象プランと連携](https://support.claude.com/en/articles/12902405-claude-in-chrome-troubleshooting)

既存の Docker Sandboxes で Claude in Chrome を使う場合は、[Claude in Chrome の設定](docker-sandboxes.md#claude-in-chrome)を参照してください。 [Anthropic の Chrome 連携ドキュメント](https://code.claude.com/docs/en/chrome)
