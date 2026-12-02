# macOS の Cua Driver と ego lite

Cua Driver は Mac のネイティブアプリを操作し、ego lite はブラウザ作業をタスクごとの Space で実行します。両方を使うと、ブラウザで自分が作業を続けながら、エージェントに別の Web タスクや Mac アプリの確認を任せられます。

## 導入

dotfiles のチェックアウトで次を実行します。Cua Driver 単体版（macOS 14 以降）の CLI が見つからない場合は公式インストーラを実行します。ego lite の CLI がまだ使えない場合は、インストール済みのアプリか公式ダウンロードページを開きます。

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

### ego lite

1. 公式ページから ego lite をインストールして起動します。初回画面で、必要なら Chrome のデータを取り込みます。ログイン状態の取り込みは初回の移行で、以降の更新はそれぞれのブラウザで管理されます。移行後に再ログインが必要なサイトもあります。
2. 初回セットアップを終えたら、エージェントと同じ環境で `command -v ego-browser` と `ego-browser skill` を実行します。CLI が見つからない場合は、起動元の PATH に `~/.local/bin` が含まれているか確認します。
3. Claude Code でスキルが表示されれば `/ego-browser`、Codex ではスキル一覧から `ego-browser` を選びます。スキル一覧に出ない場合も、シェルが使えるセッションでは `ego-browser skill` の出力に従うよう依頼できます。

依頼例

> ego-browser を使って、このタスク用の新しい Space で example.com を開き、ページタイトルを教えて。

Space はタブと作業を分ける単位です。Space 間のログイン状態の分離は前提にしないでください。 [ego lite 公式 README](https://github.com/citrolabs/ego-lite) · [macOS のセットアップ](https://github.com/citrolabs/ego-lite/blob/main/skills/ego-browser/references/install-macos.md)

### T3 Code・Orca・Conductor

ローカルの Mac 上で Claude Code または Codex を選びます。T3 Code はエージェントを実行するサーバー側、Orca は worktree のエージェントセッション側、Conductor は選択したハーネス側の設定と PATH を確認します。セッションを開き直し、Cua のアプリ一覧と ego のページタイトル取得を試します。リモートサーバーやコンテナ上のエージェントは、そのままでは手元の Mac の CLI や GUI にアクセスできません。 [T3 Code](https://t3code.org/agents) · [Orca](https://orca.dev/docs/agents/claude-code) · [Conductor](https://www.conductor.build/docs/guides/providers)

## Claude in Chrome との使い分け

| やりたいこと                                         | 選ぶツール            | 理由                                                                                                                                                     |
| ---------------------------------------------------- | --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 複数の Web タスクを並行で実行する                    | ego lite              | タスクごとの Space にタブを分けて実行できる。Claude Code と Codex の両方から同じ CLI を使える                                                            |
| 普段の Chrome ですでにログイン済みのサイトを操作する | Claude in Chrome      | 拡張機能が今の Chrome プロフィールを使うので、初回のデータ移行が不要。Claude Code のセッションごとにタブグループを作り、作業中に別のタブへ切り替えられる |
| Web と Mac アプリをまたいで操作する                  | ego lite + Cua Driver | Web ページを Space に分けつつ、Mac アプリの UI コントロールにもアクセスできる                                                                            |

既存の Docker Sandboxes で Claude in Chrome を使う場合は、[Claude in Chrome の設定](docker-sandboxes.md#claude-in-chrome)を参照してください。 [Anthropic の Chrome 連携ドキュメント](https://code.claude.com/docs/en/chrome)
