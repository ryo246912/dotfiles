# T3 CodeからMuseに依頼する

T3のCodex / Claude → Cohall Relay → Muse Worker → adapter / Watcher → Muse
という経路で依頼し、同じCohall taskの結果をT3へ持ち帰る。
Cohall 0.16.7、Node 24以上を使う。Grok BotアカウントやExecutorは不要。

## 使えるようになるまでの流れ

日常操作の入口は `mise run muse:cli` の1つ。引数なしなら操作メニューを開き、
T3のエージェントは `mise run muse:cli ask ...` などを直接実行する。
導入・ペアリングは通常1回なのでmiseタスクを作らず、以下の手順で行う。

| 順序 | 作業する場所    | 作業                               | 頻度・完了条件                                   |
| ---- | --------------- | ---------------------------------- | ------------------------------------------------ |
| 1    | MacとT3実行環境 | dotfiles配置・Cohall導入           | 初回。CLIとスキルが使える                        |
| 2    | Relayを置くMac  | Relay起動・Tailscale公開範囲の設定 | 設定は初回。Relayは利用中ずっと稼働              |
| 3    | Muse            | Tailscale接続・受信専用ペアリング  | 初回。Relayへ到達してWorkerが登録される          |
| 4    | Muse            | adapter・Watcherの作成と起動       | 構築は初回。利用中は稼働し、再起動時も復旧できる |
| 5    | T3実行環境      | Muse宛てに限定したclientペアリング | 環境ごとに初回。botsに完全な宛先が出る           |
| 6    | T3 → Muse       | 一意の文字列をechoする             | 初回・接続変更後。completedと返信一致を確認      |
| 7    | T3              | 「Museに調べてもらって」と依頼     | 日常。必要なサービス連携も依頼ごとに確認         |

ペアリングは資格情報の失効・端末の作り直し等でやり直すことがある。
**RelayとMuse側の受信処理の稼働は一度きりではない。** 現状のRelay起動は前景実行なので、
端末を閉じた後も使うにはMacの常駐化が必要。これはまだ未設定。
WatcherがMuseを起動できなければ、この構成でT3から依頼することはできない。

## 構成と権限

- RelayはMacホストでloopbackの8787を使用。Tailscale Serveの専用HTTPSポートから到達させる。
- T3側はclient-only、Muse側はworker-only。MuseからPCでコードを実行する権限は与えない。
- `muse:cli ask` は指定した質問だけ送る。workspace、context、添付ファイル、会話履歴は送らない。
- 認証は各環境のruntime stateとして保存しGitには入れない。
  T3 clientは `~/.config/cohall-muse/client.json`。別設定は `MUSE_COHALL_CONFIG` で指定する。
- T3のsandboxにはそのclient資格情報だけを渡す。Relayのowner-token、DB、鍵はマウントしない。
- Relayは依頼内容を読める。暗号化DBであってもエンドツーエンド暗号化ではない。

## T3 sandboxへの配置

`muse:cli` はコンテナ用の `config/devcontainer/tasks/muse.toml` を正本とし、
ホスト側の `config/mise/tasks/muse.toml` は同じファイルへのリンクにする。
sandboxでは既存の共有runtime設定が次回アタッチ時に `/mise/tasks` へ同期する。
新しいimageにはCohallも含む。既存imageはCohall 0.16.7を実行環境へ導入し、
`mise tasks ls` に `muse:cli` が出ることを確認してからペアリングする。

## Macに配置する

メインの `~/dotfiles` checkoutで実行する。worktreeからapplyしない。

```bash
mise bootstrap dotfiles diff
mise bootstrap dotfiles apply
mise --cd "$HOME" install npm:@akshar5/cohall
COHALL_RELAY_HOST=127.0.0.1 COHALL_RELAY_PORT=8787 cohall relay
```

最後のコマンドは前景起動で、終了・スリープすると中継が止まる。
Mac常駐化は未設定。既存Relayがある場合は新しく立てず、そのアドレスと管理端末を使う。
`cohall relay status` の storage が encrypted であることを確認し、表示される鍵ファイルは
DBバックアップと別の安全な場所へ保管する。秘密の内容はチャットに表示しない。

別の端末で `tailscale serve status` を確認する。
既存の公開設定を維持し、8443が空いていれば次を使う。

```bash
tailscale serve --bg --https=8443 http://127.0.0.1:8787
```

表示される `https://<Macのtailnet名>:8443` がRelayアドレス。
Funnelは使用しない。Tailscale policyはMuse専用タグからRelay端末のTCP 8443だけを許可する。
既存の広いACL / grantsが許可を追加していないか確認する。端末承認を使う場合は、
新規端末全体への影響を確認し、Museのタグを付けてから承認する。
MacとMuseの両方から到達性を確認するまで接続済みと扱わない。

## Muse側の設定

Relay管理端末の**自分の非共有ターミナル**で実行する。ペアリングコードをチャットへ貼らない。

```bash
cohall pair --worker-only --label muse
```

Museへ次のプロンプトを渡す。Relayの実アドレスは指定し、コードはMuseの安全な入力機能で渡す。
安全な入力機能がなければチャット入力で代替せず、接続を止める。

```text
Cohallの受信専用Workerとして接続してください。既存の接続は再利用してください。
公式仕様: https://github.com/AksharP5/cohall/blob/v0.16.7/docs/muse.md#send-work-to-muse
Node 24以上と @akshar5/cohall@0.16.7 を使ってください。
Tailscaleコネクターで、指定したRelayのHTTPSポートだけに接続できることを確認してください。
接続時のタグと広いACLの有無も確認してください。
専用の作業フォルダを作り、cohall join --relay <指定URL> --name muse-sandbox
--workspace <専用フォルダの絶対パス> --providers grok-bot --token-file <安全な入力から作ったprivate file>
でworker-onlyコードを使って登録してください。client権限は付けないでください。
秘密ファイルは所有者だけが読めるようにし、登録後に一時コードを消してください。

受信時にMuseを起動するWatcherがこの環境で使えるか、先に実証してください。
使えなければ受信未対応と報告してください。起動成功を仮定しないでください。
利用できる場合、loopback限定でBearer認証するadapterを作ってください。
POST /api/listAgents は {id,name,description} の配列、POST /api/sendPrompt は
{agentId,prompt,clientNonce} を受け、nonceと依頼を永続化してからaccepted:trueを返します。
POST /api/promptAcceptanceStatus は永続化済みnonceの受付状態を返してください。
重複nonceの再実行を防ぎ、再起動時は未完了依頼を復元してください。
Worker名とは異なるMuseのbot名を使ってください。
privateなgateway.jsonにport/tokenを保存し、cohall configure --grok-gateway <絶対パス>
で接続し、cohall deviceを1プロセスだけ起動してください。
Watcherも二重起動を防止し、届いた依頼のcohall replyコマンドで回答してから再待機してください。
HTTP/WebSocketのproxyが必要な場合だけ、現在の資格情報でローカルCONNECTトンネルを構成し、
loopbackはproxyから除外してください。資格情報は出力しないでください。
完了後、Worker ID、bot名、起動方法、再起動後の復旧結果のみを報告してください。
```

アダプターは上流にも同梱されていない。ここで生成・実行検証が必要で、
このdotfilesだけではMuseのWatcherを作成したことにはならない。

## T3側をペアリングする

MuseのWorker IDを受け取ったらRelayの非共有ターミナルで:

```bash
cohall pair --client-only --allow-device <Muse-worker-ID> --label t3-muse
```

T3が実際にコマンドを実行する環境で、コードを対話入力する:

```bash
umask 077
COHALL_CONFIG="${MUSE_COHALL_CONFIG:-$HOME/.config/cohall-muse/client.json}" \
  cohall join --relay https://<Relayのtailnet名>:8443 --client-only
mise --cd "$HOME" run muse:cli doctor
mise --cd "$HOME" run muse:cli bots
```

sandboxの場合もRelayへのネットワーク到達性が必要。接続できなければホスト経由の経路を確認し、
公開インターネットへRelayを開放して回避しない。
`join` を使用するので、Cohallが管理外のエージェント設定やskillを自動生成することはない。
スキル本体は skills リポジトリの `skills/muse/SKILL.md` で管理する。
`muse` を含むskillsのリリースを導入し、既存の `mise run skills:sync` でCodex・Claudeへ同期する。
Claudeでは `/muse`、Codexでは `$muse` と呼べる。必要なら新しいT3スレッドで読み込む。

sandboxのclient資格情報はsandbox内の `~/.config/cohall-muse/client.json` に保存する。
再作成でこのファイルを失った場合は、古いclientをRelay側の `cohall sessions` で確認・失効させ、
新しいsandboxでclient-onlyのペアリングをやり直す。旧資格情報が残っているかを確認してから判断する。

## 日常操作

```bash
mise run muse:cli                      # 操作メニュー
mise run muse:cli bots              # 宛先一覧
mise run muse:cli ask '@完全な宛先' --question='調査してほしい質問'
mise run muse:cli status <task-id>  # 回答・進捗
mise run muse:cli answer <task-id> --request-id=<question-id> --message="回答"
mise run muse:cli cancel <task-id>  # 中止
mise run muse:cli doctor            # 接続診断
```

`status` が `needs_input` なら、その応答の質問IDを `answer --request-id` に指定して回答し、同じtaskのstatusを再確認する。

引数定義はmiseの `usage` に集約し、必須チェック・ヘルプ・補完をmiseに任せる。
`mise run muse:cli --help` と `mise run muse:cli ask --help` で確認できる。
メニューの質問入力は1行。複数行の質問はCLIの引用した引数で渡す。
質問・回答は `--question="$question"` / `--message="$answer"` のように `=` で渡す。
`--help` や `-` も本文として扱い、Cohallには標準入力で渡す。
シェル文字列を生成するときは各引数をシェル用にエスケープし、入力をコードへ直接埋め込まない。
エージェントから実行するときは操作名を指定し、メニュー入力待ちを作らない。
プロジェクト側のmise設定で同名タスクがある場合は `mise --cd "$HOME" run muse:cli` で呼ぶ。

## 往復の確認と普段の使い方

`bots` に表示される**完全な宛先**をそのまま使う。

```bash
mise --cd "$HOME" run muse:cli ask '@完全なMuse宛先' --question='疎通確認です。muse-echo-20261228-a7f9 だけをそのまま返してください。'
mise --cd "$HOME" run muse:cli status <返されたtask-id>
```

15分後のUTC期限とrequest IDが自動で付く。CLI終了コードだけで成功を判定せず、
`status: completed` と返信の完全一致を確認する。タイムアウトや送信結果不明時は
同じtaskを確認し、`muse:cli ask` を再実行して二重依頼を作らない。
タスクIDを受け取れなかった場合、送信前に表示されたrequest IDとdeadline、元と完全に同じ宛先・質問を使う:

```bash
mise run muse:cli retry '@元の宛先' --question='元の質問' --request-id=<元のrequest-id> --deadline=<元のdeadline>
```

同じclient資格情報で実行する。Cohallのrequest IDによる重複排除を利用し、deadlineも延長しない。
元の値が不明、資格情報を交換済み、またはRelayが依頼を削除済みの場合は新しいIDで再送せず、
Muse側の実行状況を確認する。`retry` は元の内容を復元・保存する機能ではない。
キャンセルは `muse:cli cancel <task-id>`。Muse自身の作業停止も必要な場合がある。

往復成功後はT3で「Museに○○を調べてもらって」と依頼する。
Instagram連携の確認は別途「Museに自分の最新リールの再生数を確認して」と依頼して行う。
承認待ちはMuseの元チャット、進行しなければWatcher・adapter・Workerを確認する。

## 検証範囲

Cohall 0.16.7の導入とCLIオプションを確認済み。TOML・Bash構文、miseでのタスク検出と
引数転送、質問の引用文字・改行の保持、15分期限、不正引数の拒否、非TTYでのメニュー起動拒否、
スキルの形式を検証済み。送信処理はスタブによる確認で、Museとの通信試験ではない。
`mise bootstrap dotfiles diff` と配置予定の確認も実施済み。
現在のLinux環境からMacはunreachableで、Macのメインcheckoutでのapplyは未実行。
Macの常駐化、Tailscale policy、MuseのWatcher、ペアリング、実際のecho往復は
各環境へのアクセスが揃ってから確認する。セットアップ済みとは扱わない。

仕様: [Cohall Muse](https://github.com/AksharP5/cohall/blob/v0.16.7/docs/muse.md)、
[導入](https://github.com/AksharP5/cohall/blob/v0.16.7/docs/install.md)、
[アクセス制限](https://github.com/AksharP5/cohall/blob/v0.16.7/docs/security.md)。

タスク定義: [miseの引数・サブコマンド](https://mise.jdx.dev/tasks/task-arguments.html)。
