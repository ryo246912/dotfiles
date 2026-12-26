# Claude Features & Usage Guide (Q1 2026)

Anthropicが2026年第1四半期にリリースした120以上の機能のうち、特に重要な「Sティア」機能の設定方法と使い方をまとめます。

## 1. Auto Mode (自動実行モード)

Claudeがユーザーに代わって許可判断を行い、プロンプトによる中断を最小限にします。

- **設定方法:**
  ```bash
  claude --permission-mode auto
  ```
  起動引数は [公式 CLI リファレンス](https://code.claude.com/docs/en/cli-reference#cli-flags) を参照してください。
- **特徴:**
  - 許可判断に分類器を使い、ファイル編集やテスト実行を自動化します。
  - 危険な操作を必ず防げる保証はありません。実行対象と権限を事前に確認してください。
- **ユースケース:** 大規模なリファクタリングや、複数のファイルにまたがる修正など、従来なら数十回の許可クリックが必要だった作業。

### 実行前の権限確認

Claude Code では、リポジトリの [`claude/settings.json`](../claude/settings.json) の `permissions.deny` と、対象プロジェクトの `.claude/settings.json`・`.claude/settings.local.json`、組織の管理設定を確認します。秘密情報（`.env`、鍵、認証ファイルなど）へのアクセスと、許可済みのコマンド・MCP ツールの範囲を確認し、必要最小限にしてください。設定の適用範囲と優先順位は [公式の権限ガイド](https://code.claude.com/docs/en/permissions) を参照してください。

Cowork の共有フォルダやコネクタの権限は Cowork 側で別途確認します。Claude Code の設定だけで保護されるとは考えず、作業に必要なデータだけを共有してください。

## 2. Opus 4.6

2026年2月にリリースされた最新モデル。

- **特徴:**
  - タスクの持続時間（Task Horizon）が大幅に向上し、**最大14時間**一つのタスクを追跡可能。
  - 後述する `/loop` や Agent Teams の基盤となります。

## 3. Agent Teams (エージェント・チーム)

リードエージェントが最大10人の並列チームメイトにタスクを委譲し、共同作業を行います。

- **設定方法 (環境変数):**
  ```bash
  export CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1
  ```
- **永続化:** 上の `export` は現在のシェルとその子プロセスだけに有効です。継続して使う場合は、リポジトリの `claude/settings.json` にある既存の `env` オブジェクトへ次のキーを追加します（既存のキーは残します）。
  ```json
  {
    "env": {
      "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"
    }
  }
  ```
  配置済みの `~/.claude/settings.json` は直接編集しません。変更を `~/dotfiles` の checkout に反映してから、そこで `mise bootstrap dotfiles diff` を確認し、`mise bootstrap dotfiles apply` で配置します。新しく Claude Code を起動して有効化してください。公式の [Agent Teams 設定方法](https://code.claude.com/docs/en/agent-teams#enable-agent-teams) も参照してください。
- **特徴:**
  - 複数の課題（例：認証フローの修正、ダッシュボードのレイアウト変更、CSV出力の修正など）を同時に指示できます。
  - チームメイト同士が調整し合いながら並列でコードを書き、PRを作成します。
- **要件:** Opus 4.6 が必要（現在はリサーチプレビュー版）。

## 4. Cowork

コンピュータ上で永続的に実行され、アプリケーション、ファイル、画面にアクセスできる機能です。

- **初期設定:** Claude Desktop を更新してサインインし、メッセージ入力欄で Cowork を選んでタスクを開始します。ローカルフォルダを使う場合は対象を限定し、接続サービスも必要なものだけ有効化します。画面や利用条件はプランで異なるため、[公式の開始手順](https://support.claude.com/en/articles/13345190-get-started-with-claude-cowork) を確認してください。
- **使い方:**
  - 会議中などにバックグラウンドで作業を依頼できます。
  - 例：「SlackのDMを確認して要約して」「Driveにある売上チャートを最新化して」
- **メリット:** ユーザーが席を外している間に、Slackの要約や資料の更新などのルーチンワークを完了させます。

## 5. Connectors (コネクタ)

Gmail, Slack, Notion, Figma, Asana, Google Driveなど、50以上のツールとClaudeをワンクリックで連携させます。

- **初期設定:** 設定の Connectors から利用するサービスを選び、Connect または Install を押し、接続先アカウントで認証します。要求される読み取り・書き込み権限を確認し、対象の会話で必要なコネクタを有効にしてください。組織の事前許可が必要な場合もあります。[公式の接続手順](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities) を参照してください。
- **特徴:**
  - MCP (Model Context Protocol) をベースにしていますが、ユーザーはMCPを意識せずにトグルスイッチで設定可能。
  - **Figma連携の例:** デザインのモックアップからReactコンポーネントを生成し、コードの調整内容をFigma側に書き戻す双方向のループが可能。

## 6. /loop (ループ・コマンド)

セッション内でタスクを定期的に繰り返し実行します。

- **自動実行の範囲:** 開始前に対象リポジトリ・PR・remote・push 先の作業ブランチと許可する操作を指定します。main への直接 push、force push、マージ、PR のクローズ、Slack 投稿などは、それぞれ明示的に依頼した場合にだけ対象にしてください。まず単発で差分と投稿先を確認し、CI・レビューの所要時間や API 制限に合わせて間隔を決めます。5分は例であり、短い間隔での重複実行・push を避けてください。停止条件と終了時刻も指定します。
- **スキルの前提:** `/loop` の定期実行で呼べるのは、Claude が自動呼び出しできるスキルだけです。`disable-model-invocation: true`、`skillOverrides` の `user-invocable-only` / `off`、`Skill` の deny ルールで制限されているスキルは、名前を渡してもプレーンテキストとして扱われます。対象スキルのメタデータと実効設定を確認し、必要なスキルだけに自動呼び出しを許可してください。[公式の `/loop` の説明](https://code.claude.com/docs/en/scheduled-tasks#run-a-prompt-repeatedly-with-loop) を参照してください。
- **使用例（各スキルを別途導入し、自動呼び出しが可能で、操作範囲を確認した場合）:**
  ```bash
  /loop 5m /babysit        # 5分ごとにコードレビューに対応しPRをプッシュ
  /loop 30m /slack-feedback # 30分ごとにSlackフィードバック用にPRを作成
  /loop 1h /pr-pruner      # 1時間ごとに古いPRをクローズ
  ```
- **特徴:**
  - 反復タスクは、v2.1.330 以降で作成したものは最大30日間、それより前の版で作成したものは最大7日間です。実行にはセッションが動いている必要があります。[公式の有効期間](https://code.claude.com/docs/en/scheduled-tasks#when-a-recurring-task-expires) を参照してください。
  - 1セッションあたり最大50タスクをサポート。
  - 他のスラッシュコマンド（スキルなど）と組み合わせてワークフローを自動化できます。

---

## 始め方のアドバイス

1. **Auto Modeをオンにする:** 許可クリックの手間を省く。
2. **Coworkをセットアップする:** 会議中などの空き時間を活用する。
3. **単発で動作を確認してから `/loop` を使う:** 対象 PR、push 先、許可する操作、間隔、停止条件を決める。

参考記事: [I Tried All 120 Claude Releases So You Don't Have To](https://www.aibyaakash.com/p/claude-features-ranked-q1-2026)
