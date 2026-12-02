# macOS の Cua Driver と ego lite

Cua Driver は Mac のネイティブアプリを操作し、ego lite はブラウザ作業をタスクごとの Space で実行します。両方を使うと、ブラウザで自分が作業を続けながら、エージェントに別の Web タスクや Mac アプリの確認を任せられます。

## 導入

dotfiles のチェックアウトで次を実行します。Cua Driver の CLI が見つからない場合は、mise で [Homebrew の `cuadriver` cask](https://formulae.brew.sh/cask/cuadriver) を適用します。ego lite の CLI がまだ使えない場合は、インストール済みのアプリか公式ダウンロードページを開きます。

```bash
mise bootstrap dotfiles diff
mise bootstrap dotfiles apply
mise run bootstrap:mac-computer-use
```

### Cua Driver

1. ローカルの Mac で `cua-driver permissions grant` を実行します。システム設定の「プライバシーとセキュリティ」で **CuaDriver** に「アクセシビリティ」と「画面とシステムオーディオ録音」を許可します。
2. `cua-driver doctor` で状態を確認し、`cua-driver call list_apps '{}'` でアプリ一覧を取得します。
3. Claude Code には MCP をユーザー単位で登録します。GUI から起動する場合も参照できるよう、CLI の絶対パスを渡します。

   ```bash
   claude mcp add --scope user --transport stdio cua-driver -- "$(command -v cua-driver)" mcp
   claude mcp get cua-driver
   ```

4. Codex CLI では、次のようにセッション単位で有効化できます。

   ```bash
   codex -c "mcp_servers.cua-driver.command=\"$(command -v cua-driver)\"" \
     -c 'mcp_servers.cua-driver.args=["mcp"]'
   ```

   GUI ハーネスの Codex セッションから使う場合は、起動元が読む設定に次の TOML を追加します。この dotfiles が管理する Codex の場合はリポジトリの `codex/config.toml` が編集元です。パスは `command -v cua-driver` の結果に置き換え、セッションを開き直します。

   ```toml
   [mcp_servers.cua-driver]
   command = "/absolute/path/to/cua-driver"
   args = ["mcp"]
   ```

Cua Spaces で Driver をセットアップ済みの Mac は、そのアプリの **Cua Driver → Test now** で既存の接続を確認できます。設定手順は単体版向けです。 [Cua Driver](https://github.com/trycua/cua/tree/main/libs/cua-driver) · [Cua Spaces の設定](https://cua.ai/docs/cua-driver/guides/cua-spaces)

依頼例

> Cua Driver で、開いているテキストエディタの対象ウィンドウを指定して、アクセシビリティツリーから表示中のコントロール名を確認して。ウィンドウは前面に出さず、入力や保存はしないで。

Cua Driver はアプリが公開するアクセシビリティツリーを参照し、クリックや入力をウィンドウに送れます。連続する操作はバッチで実行できます。バックグラウンドで処理できる操作はアプリと入力方式によって異なります。 [macOS の操作仕様](https://github.com/trycua/cua/blob/main/libs/cua-driver/rust/Skills/cua-driver/MACOS.md)

#### Finder でダウンロードしたファイルを確認する

Mac 上で Finder の「ダウンロード」フォルダを開き、Cua Driver に対象ウィンドウを指定します。Finder が公開している UI 要素を参照し、表示中のファイル名の確認や項目の選択ができます。ファイルを開く、名前を変更する、移動する操作も、対応する UI と権限が揃えば依頼できます。Finder が別のアプリを開く操作や、システムの確認ダイアログでは、ウィンドウが前面に出たり手動確認が必要になったりします。 [macOS の操作仕様](https://github.com/trycua/cua/blob/main/libs/cua-driver/rust/Skills/cua-driver/MACOS.md)

> Cua Driver で Finder の「ダウンロード」ウィンドウを確認し、表示中の PDF の名前を教えて。ファイルは開かず、移動や削除もしないで。

ファイル名の一覧や移動だけなら、シェルから `~/Downloads` を直接扱うほうが簡単です。Cua Driver は、Finder にどう表示されるか、アプリの設定でどの項目が選択されているかなど、GUI の状態を確認したいときに役立ちます。

#### computer use との違い

computer use はエージェントがデスクトップを見て操作する機能の総称で、Cua Driver はそのための実装の一つです。たとえば Anthropic の API の Computer use tool では、ホスト側の実装がスクリーンショット、マウス、キーボードの操作を実行します。Cua Driver では対象のアプリとウィンドウを指定し、対応するボタンや入力欄をアクセシビリティ要素として操作できます。座標が変わっても要素を直接扱え、対応する操作は自分が別アプリを使っている間にバックグラウンドで実行できます。UI 要素が取得できないときは、Cua Driver でも画像や座標で操作できます。 [Cua Driver の仕組み](https://cua.ai/docs/cua-driver/concepts/how-cua-driver-works) · [Anthropic の Computer use tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool)

### ego lite

1. 公式ページから ego lite をインストールして起動します。初回画面で、必要なら Chrome のデータを取り込みます。ログイン状態の取り込みは初回の移行で、以降の更新はそれぞれのブラウザで管理されます。移行後に再ログインが必要なサイトもあります。
2. 初回セットアップを終えたら、エージェントと同じ環境で `command -v ego-browser` と `ego-browser skill` を実行します。CLI が見つからない場合は、起動元の PATH に `~/.local/bin` が含まれているか確認します。
3. Claude Code でスキルが表示されれば `/ego-browser`、Codex ではスキル一覧から `ego-browser` を選びます。スキル一覧に出ない場合も、シェルが使えるセッションでは `ego-browser skill` の出力に従うよう依頼できます。

依頼例

> ego-browser を使って、このタスク用の新しい Space で example.com を開き、ページタイトルを教えて。

ページを構造化テキストの Snapshot として読み、移動・入力・クリック・待機を JavaScript でまとめて実行できます。複数ページで同じ確認を繰り返す作業に向いています。実行中の Space はブラウザから確認でき、必要なら引き継げます。 [ego lite 公式 README](https://github.com/citrolabs/ego-lite) · [macOS のセットアップ](https://github.com/citrolabs/ego-lite/blob/main/skills/ego-browser/references/install-macos.md)

#### 仕事用と個人用のプロフィールを選ぶ

ego lite は複数の Chrome プロフィールを取り込めます。対応バージョンでは、エージェントが `ego.listProfiles()` で候補を取得し、`ego.createTaskSpace(name, profileId)` で仕事用や個人用のプロフィールを指定して作業を始められます。指定を省略すると既定のプロフィールが使われます。同じプロフィールの Task Space は Cookie と HTTP キャッシュを共有するので、ログインを分けるには別々のプロフィールを選びます。 [複数プロフィールの取り込み](https://github.com/citrolabs/ego-lite/issues/196) · [公式 API](https://github.com/citrolabs/ego-lite/wiki/Ego-Native-API-Reference#profiles) · [Cookie の共有範囲](https://github.com/citrolabs/ego-lite/blob/main/skills/ego-browser/references/clearing-state.md)

Chrome 自体は右上のプロフィールアイコンから手動で切り替えられます。Claude in Chrome は拡張機能が接続したプロフィールのログイン状態を使います。Claude Code からタスクごとにプロフィールを指定する手順は、Anthropic の公式ドキュメントでは確認できません。 [Chrome のプロフィール切り替え](https://support.google.com/chrome/answer/2364824?hl=ja) · [Claude Code の Chrome 連携](https://code.claude.com/docs/en/chrome)

### T3 Code・Orca・Conductor

ローカルの Mac 上で Claude Code または Codex を選びます。T3 Code はエージェントを実行するサーバー側、Orca は worktree のエージェントセッション側、Conductor は選択したハーネス側の設定と PATH を確認します。セッションを開き直し、Cua のアプリ一覧と ego のページタイトル取得を試します。リモートサーバーやコンテナ上のエージェントは、そのままでは手元の Mac の CLI や GUI にアクセスできません。 [T3 Code](https://t3code.org/agents) · [Orca](https://orca.dev/docs/agents/claude-code) · [Conductor](https://www.conductor.build/docs/guides/providers)

## Claude in Chrome との使い分け

| やりたいこと                                         | 選ぶツール            | 理由                                                                                                                                                     |
| ---------------------------------------------------- | --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 複数の Web タスクを並行で実行する                    | ego lite              | タスクごとの Space にタブを分けて実行できる。Claude Code と Codex の両方から同じ CLI を使える                                                            |
| 普段の Chrome ですでにログイン済みのサイトを操作する | Claude in Chrome      | 拡張機能が今の Chrome プロフィールを使うので、初回のデータ移行が不要。Claude Code のセッションごとにタブグループを作り、作業中に別のタブへ切り替えられる |
| Web と Mac アプリをまたいで操作する                  | ego lite + Cua Driver | Web ページを Space に分けつつ、Mac アプリの UI コントロールにもアクセスできる                                                                            |

既存の Docker Sandboxes で Claude in Chrome を使う場合は、[Claude in Chrome の設定](docker-sandboxes.md#claude-in-chrome)を参照してください。 [Anthropic の Chrome 連携ドキュメント](https://code.claude.com/docs/en/chrome)
