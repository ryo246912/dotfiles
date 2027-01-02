# T3 CodeからMuseに依頼する

T3のCodex / Claude → Cohall Relay → Muse Worker → adapter / Watcher → Muse
という経路で依頼し、同じCohall taskの結果をT3へ持ち帰る。
Cohall 0.16.18、Node 24以上を使う。Grok BotアカウントやExecutorは不要。

## 使えるようになるまでの流れ

日常操作の入口は `mise run muse:cli` の1つ。Macで引数なしならホストのfzfで操作・対象sbxを順に選び、
T3のエージェントは `mise run muse:cli ask ...` などを直接実行する。
client登録は環境ごとに `muse:cli link` で行う。Relay側の導入・コード発行は以下の手順で行う。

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

Mac側の `muse:cli` は `t3:cli` と共通のsbx選択を使い、選択先で操作する。
sbx側の `muse:cli` はその環境で直接実行する。共通処理は
`config/sbx/tasks/muse-local.toml` の内部タスク `muse:run` に集約する。
sandboxでは既存の共有runtime設定が次回アタッチ時に `/mise/tasks` へ同期する。
Macの `muse:cli` から実行する場合は、選択先のマウント済みソースから
Muse内部タスクを先に同期するため、追加タスクを読み込むための再アタッチは不要。
Cohallはimageビルド時の同梱対象ではなく、sbx起動後の非同期導入対象。
fzfはMac側の操作・対象選択に使い、sbx内では使用しない。
Museの内部タスクにも使用バージョンを指定しているため、既存sbxのmise設定に
ツールの宣言がなくても、そのタスクでは指定バージョンを使う。
導入を待つか、sbx内で
`mise install npm:@akshar5/cohall@0.16.18` を実行し、
`mise tasks ls` に `muse:cli` が出ることを確認する。
登録前に、タスクと同じバージョンを指定して起動を確認する。

```bash
mise exec npm:@akshar5/cohall@0.16.18 -- cohall --version
```

`mise which` はタスク専用の `tools` 宣言を参照しないため、この確認には使わない。
タスク一覧への表示だけではツールの導入完了を意味しない。

## Macに配置する

メインの `~/dotfiles` checkoutで実行する。worktreeからapplyしない。

```bash
mise bootstrap dotfiles diff
mise bootstrap dotfiles apply
mise --cd "$HOME" install npm:@akshar5/cohall
mise run muse:relay start
```

Cohallを更新するときはRelayを先に上げる。

1. 起動中と同じ旧バージョンでRelayのバックアップを取る。新しいバージョンはRelayのDBを変えることがあるため。
   Relayは起動したままでよい。出力の `encrypted` が true か確認し、バックアップは鍵ファイルと別の安全な場所へ保管する。

   ```bash
   mise exec npm:@akshar5/cohall@<旧バージョン> -- cohall relay backup <バックアップ先>
   ```

2. 前景のRelayをCtrl-Cで止め、同じターミナルで `mise run muse:relay start` を実行して新しいバージョンを起動する。
3. Relayは前景で動き続けるため、別のターミナルで `mise run muse:relay status` を実行し、storage が encrypted のままか確認する。
4. sbxのclientとMuseのWorkerを上げる。既存のペアリングはそのまま使える。

手順は[Cohallの更新](https://github.com/AksharP5/cohall/blob/v0.16.18/docs/upgrade.md)を参照。

最後のコマンドはホストMacで前景起動する。起動中は依頼ごとに再実行する必要はない。
Ctrl-C・ターミナル終了・Macのスリープで中継が止まる。
`mise run` で `muse:relay` を選ぶか、`mise run muse:relay` を引数なしで実行すると、
fzfで `start / url / status` を選べる。Escで何も実行せず終了する。
`mise run muse:cli` の `relay` からも同じメニューを開く。
非対話実行ではサブコマンドを明示する。

```bash
mise run muse:relay status  # 保存状態と127.0.0.1:8787のhealthを確認
mise run muse:relay url     # Tailscale ServeのHTTPS URLを確認
```

`start` は既存Relayを停止・再起動しない。8787が使用中なら追加起動は失敗する。
`url` は既存設定の表示のみで、Tailscaleへの公開設定を変更しない。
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

### 管理画面で接続を限定する

この設定は、**端末の参加を承認すること**と、**参加後の接続先を制限すること**を分けて行う。
「Museだけが参加できる」という設定ではない。手動承認は新しい端末全体に適用され、
管理者が承認した端末が参加できる。参加後にどこへ接続できるかはACL / grantsで決まる。

- **手動承認**: Museがログインした直後に通信できないようにし、専用タグを付ける時間を確保する。
- **専用タグ**: Muse端末を個人ユーザーの端末と区別する。`tagOwners` はタグを付与できる管理者を定めるもので、通信の許可そのものではない。
- **送信元を `autogroup:member` に変更**: 個人ユーザー所有の端末に従来の全許可を残しつつ、タグ付きMuseをその対象から外す。
- **Muse専用ルール**: Museから開始できるtailnet内の接続を、RelayのMacのTCP 8443に限定する。
  Museに適用される別の許可がなければ、MacのSSHやファイル共有、NAS、他のtailnet端末へは接続できない。

許可は合算される。専用ルールを追加しても、Museに適用される全許可が別に残っていれば制限にならない。
既存の `grants`・`acls` とMuseに付いたタグ全体を確認する。
この設定で制限するのはMuseであり、別のクラウドAI端末がユーザー所有のままなら、
`autogroup:member` の全許可対象になり得る。その端末も個別にタグと必要な接続先を設定する。

サブネットルーターの経路承認と、接続先への通信許可も別の設定。
自宅LANへの経路があってもACL / grantsは適用されるが、MuseにLAN宛ての広い許可を与えないことを確認する。
将来の設定変更に備え、MuseからRelayの8443を許可し、SSH・NAS・自宅LAN宛ての不要な接続を
不許可とするポリシーテストを追加すると、意図しない許可の拡大を検出できる。

許可したRelayの8443自体にはMuseから到達できるため、Cohallの認証とworker-only権限も維持する。
ネットワークへの接続許可は、サービスの認証や操作権限の代わりにはならない。
この説明は以下の設定を満たす場合の範囲であり、現在の管理画面を自動検証するものではない。
公式の[AIエージェント向け設定例](https://tailscale.com/blog/ai-agents-tailscale-identity-tags-policy)と
[サブネットルーターの説明](https://tailscale.com/docs/features/subnet-routers)も参照する。

1. [Machines](https://console.tailscale.com/admin/machines)でRelayのMacのTailscale IPv4（100.x.x.x）を確認する。
2. [Settings → Device management](https://console.tailscale.com/admin/settings/device-management)で端末の手動承認を有効にする。以後追加する端末にも適用される。
3. [Access controls](https://console.tailscale.com/admin/acls) → Definitions → Tagsで `tag:muse-cohall-worker` を作り、ownerを `autogroup:admin` にする。
4. [Access controls](https://console.tailscale.com/admin/acls) → Policies → General access rulesで、MuseのタグからRelayのIPv4へ `tcp:8443` だけを許可する。
   `tcp:*` を残さない。`tag not found` なら先に手順3を完了する。
5. [Access controls](https://console.tailscale.com/admin/acls) → JSON editorで既存の `grants` と `acls` 全体を確認する。許可は合算されるため、
   専用ルールを追加しても既存の全許可は打ち消せない。
   個人ユーザー所有の端末の全許可を維持する場合、全許可のsrcを `*` から
   `autogroup:member` にするとタグ付き端末は対象外になる。
   既存のタグ付きサーバーには別途必要な許可を残す。ポリシー全体を例で置き換えない。
6. Museに参加手続きを開始してもらい、[Machines](https://console.tailscale.com/admin/machines)で対象端末のIPと名前を確認する。
   Actions → Edit ACL tagsで専用タグだけを付け、保存を確認してからApproveする。
7. MuseからRelayの `/api/health` がHTTP 200、`ok: true` と期待するversionを返すことを確認する。
   他ポートのタイムアウトだけでは制限の証明にならない。タグとポリシーの確認も必要。

`127.0.0.1:8787` はMac自身の待受アドレスで、Museへ渡すURLではない。
MuseにはTailscale ServeのHTTPS URLを渡す。adapterのポートはMuse VMのloopback限定にする。

## Muse側の設定

以下のプロンプトを段階ごとにMuseへ渡す。`<RelayのHTTPS URL>` は
`mise run muse:relay url` で確認したURLに置き換える。各段階の完了を確認してから次へ進み、
ペアリングコードは接続確認が済むまで発行・送付しない。設定済みの段階は確認して再利用する。

### 1. 受信処理を準備する

```text
Cohallの受信専用Workerになるための準備をしてください。
公式仕様: https://github.com/AksharP5/cohall/blob/v0.16.18/docs/muse.md#send-work-to-muse
Node 24以上と @akshar5/cohall@0.16.18 を使ってください。
既存の設定・プロセスがあれば確認して再利用し、再登録や二重起動はしないでください。
この段階ではTailscaleへの新規参加とCohall登録は行わず、準備完了後に止めてください。

受信時にMuseを起動するWatcherがこの環境で使えるか、先に実証してください。
使えなければ受信未対応と報告してください。起動成功を仮定しないでください。
利用できる場合、loopback限定でBearer認証するadapterを作ってください。
POST /api/listAgents は {id,name,description} の配列、POST /api/sendPrompt は
{agentId,prompt,clientNonce} を受け、nonceと依頼を永続化してからaccepted:trueを返します。
POST /api/promptAcceptanceStatus は永続化済みnonceの受付状態を返してください。
重複nonceの再実行を防ぎ、再起動時は未完了依頼を復元してください。
Worker名とは異なるMuseのbot名を使ってください。
privateなgateway.jsonにport/tokenを保存し、cohall configure --grok-gateway <絶対パス>
で接続する準備をしてください。cohall deviceの起動は登録後に行います。
Watcherも二重起動を防止し、届いた依頼のcohall replyコマンドで回答してから再待機してください。
HTTP/WebSocketのproxyが必要な場合だけ、現在の資格情報でローカルCONNECTトンネルを構成し、
loopbackはproxyから除外してください。資格情報は出力しないでください。
準備できた項目、検証結果、未完了の項目だけを報告してください。
```

アダプターは上流にも同梱されていない。ここで生成・実行検証が必要で、
このdotfilesだけではMuseのWatcherを作成したことにはならない。

### 2. Tailscaleへの参加手続きだけを開始する

前節の管理画面で端末手動承認とMuse専用の接続ルールを設定してから渡す。

```text
Tailscaleの端末手動承認を有効にし、Muse専用の接続ルールを設定しました。
Tailscaleへの参加手続きだけを再開し、ログイン用リンクを提示してください。
Cohallの登録はまだ進めないでください。端末承認は、こちらで専用タグ
tag:muse-cohall-workerを設定してから行います。
参加予定の端末名と、取得できればtailnet IPを報告し、承認を待って止めてください。
必要な接続先は <RelayのHTTPS URL> のホストとHTTPSポートだけです。
他端末への接続、受信ポート公開、サブネットルーティング、exit nodeは不要です。
既に参加済みなら新規参加せず、現在の接続状態を報告してください。
```

管理画面のMachinesで対象端末を確認し、専用タグを付けた後に承認する。

### 3. 承認後にRelayへの接続を確認する

```text
管理画面でMuse端末に専用タグを設定し、ポリシーを確認して端末を承認しました。
Tailscaleの接続状態と、<RelayのHTTPS URL>/api/health の応答を確認してください。
HTTPステータス、ok、versionを報告してください。Cohall登録はまだ進めず、ここで止めてください。
自端末のタグやポリシーを取得できない場合は未確認と報告してください。
接続成功や他ポートのタイムアウトだけで、他端末も含めた接続制限を断定しないでください。
```

### 4. コードを渡してworker-only登録する

接続確認後、Relayを起動したMacでターミナル.appやiTermを自分で開いて実行する。
画面共有・録画・AIへの出力転送をしていないターミナルを使う。特別な設定名ではない。
ペアリングコードをチャット本文へ貼らない。

```bash
cohall pair --worker-only --label muse
```

秘密入力機能が `cohall join --token-file` 用のファイルへ値を渡せるか確認する。
Vaultへ保存できてもCLIへ取り出せない場合、その用途には使えない。
ユーザーが添付として保存されることを了承した場合だけ、登録直前に発行した
`pairing_token` の値だけ（項目名・引用符なし）をプレーンテキストのファイルとして渡す。
添付を了承しない場合は登録を止める。期限切れなら新しいコードを発行する。
コードを安全な方法で渡す際に、次のプロンプトを添える。

```text
このコードで確認済みRelay <RelayのHTTPS URL> へworker-only登録してください。
既に登録済みの場合は再登録せず、その資格情報で接続を確認してください。
コードを回答やログに表示せず、所有者だけが読める一時ファイルとして扱ってください。
専用の作業フォルダを使い、cohall join --relay <RelayのHTTPS URL> --name muse-sandbox
--workspace <専用フォルダの絶対パス> --providers grok-bot --token-file <一時ファイルの絶対パス>
で登録してください。client権限は付けないでください。
登録後にVM内の一時ファイルを削除してください。登録失敗時も一時ファイルは削除し、
コードを含めず失敗理由を報告して止めてください。
準備済みのadapter・Watcherを確認し、cohall deviceを1プロセスだけ起動してください。
既に起動中なら再利用してください。再起動後も二重起動せず復旧できることを確認してください。
登録後はWorker ID・bot名・接続結果（Relay到達性、device online、client権限なし）だけ報告してください。
未確認・失敗の項目は接続結果に明記してください。
```

Mac側の一時ファイルも削除する。VM内の削除はサービス側の添付データの削除を保証しない。

## T3側をペアリングする

MuseのWorker IDを受け取ったら、RelayのMacで自分が開いたターミナルで:

```bash
export MUSE_WORKER_ID="<Muse-worker-ID>"
mise run muse:cli pair --allow-device="$MUSE_WORKER_ID" --label=t3-muse-sbx
```

`<Muse-worker-ID>` はMuseから受け取った実際のWorker IDに置き換える。
同じターミナルで別のT3環境用コードを発行するときも `--allow-device="$MUSE_WORKER_ID"` を使う。
`export` はそのターミナルのセッション内だけ有効なので、新しく開いたターミナルでは再設定する。
Worker IDは宛先の識別子であり、秘密の `pairing_token` とは別物。

**`pair` → `link` はT3の実行環境（ホスト／各sbx）ごとに基本的に初回だけ。**
登録後のclient資格情報は保存されるため、日常の依頼やターミナルの開き直しで再登録する必要はない。
別環境を追加するときは、その環境用の新しいコードを発行して登録する。
資格情報を失った・失効した場合は、下記の再登録手順を使う。Relayは利用中ずっと起動しておく必要がある。

`pair` はRelay管理Macでclient-onlyのコードを発行する操作。対象sbxは選択しない。
Worker IDを省略すると対話入力し、labelの既定値は `t3-muse-sbx`。
Relay管理用のCohall設定（既定設定または `COHALL_CONFIG`）を使用し、
client用の `MUSE_COHALL_CONFIG` へ切り替えない。発行コードをチャットへ貼らない。

続けて **Macのターミナル**で次を実行する。`t3:cli` と同じfzfでT3の対象sbxを選び、
Relay URL、上で発行した `pairing_token` の値を順に対話入力する。
コードは選択したsbx内のCohallへ渡され、client資格情報もそのsbxへ保存される。
登録コードをmiseの引数・環境変数・Git管理ファイルに書かない。

```bash
mise run muse:cli link
```

対象を固定する場合は、`t3:cli` と同様に**操作名の前**に `--sbx` を指定する。
`work3` は実際にT3を動かしているアカウントへ置き換える。

```bash
mise run muse:cli --sbx work3 link --relay=https://<Relayのtailnet名>:8443
mise run muse:cli --sbx work3 doctor
mise run muse:cli --sbx work3 bots
```

リポジトリ専用sbxは、そのリポジトリで `--repo --sbx work3` を指定する。
Mac自身のclientを使う場合は `--sbx host` を指定する。
sbx内から実行する場合は `mise run muse:cli link` でそのsbxを直接登録できる。
引数なしならホストのfzfで説明付きの操作一覧を表示し、その後に対象sbxを選ぶ。
選択後の質問・回答や登録コードの対話入力と実行だけを対象環境へ接続する。
操作名を指定した場合は操作選択を省略し、`--sbx` 指定時は対象選択を省略する。
`link` はclient-only固定で、既存のclient設定があれば上書きせず停止する。
既存設定がある場合はまず `doctor` で確認する。失効した資格情報を再登録する場合は
Relay側で旧clientを失効させ、既存設定を安全な場所へ退避してから実行する。
`MUSE_COHALL_CONFIG` を使う場合はlink後の操作にも同じ値を設定する。
Mac側の環境変数はsbxへ転送しない。sbx内の設定を変える場合はsbx内で指定する。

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

Macでは `mise run muse:cli` で操作・対象選択を開く。
以下はsbx内で操作名を指定して直接実行する例。Macから操作する場合は、
`mise run muse:cli --sbx work3 bots` のように同じ対象を指定する。
Macの対話ターミナルで対象指定を省略するとfzfで選ぶ。
非対話のエージェントが操作名を指定して実行した場合、対象省略時はMac自身を使う。
別のsbxを操作する場合、および `--repo` を使う場合は `--sbx` を明示する。

```bash
mise run muse:cli bots              # 宛先一覧
mise run muse:cli ask '@完全な宛先' --question='調査してほしい質問'
mise run muse:cli status <task-id>  # 回答・進捗
mise run muse:cli wait <task-id>    # 完了まで待って回答を受け取る（既定15分、--timeout=<秒>）
mise run muse:cli answer <task-id> --request-id=<question-id> --message="回答"
mise run muse:cli cancel <task-id>  # 中止
mise run muse:cli doctor            # 接続診断
```

`status` が `needs_input` なら、その応答の質問IDを `answer --request-id` に指定して回答し、同じtaskのstatusを再確認する。
`ask` は依頼を送ってすぐ戻る。回答を待つときは `wait` を使う。Ctrl-Cやタイムアウトで止まるのは待機だけで、
依頼は続く。同じ `wait` を再実行すれば再送せずに待ち直せる。`--timeout` は5〜86400秒。

引数定義はmiseの `usage` に集約し、必須チェック・ヘルプ・補完をmiseに任せる。
sbx内では `mise run muse:cli -- ask --help`、Macからは
`mise run muse:cli -- --sbx work3 ask --help` で操作の引数を確認できる。
Mac側の対象選択オプションは `mise run muse:cli -- --help` で確認する。
fzfはEsc/Ctrl-Cで何も実行せず終了する。メニューの質問・回答入力は1行。複数行の質問はCLIの引用した引数で渡す。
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

Cohall 0.16.18の導入とCLIオプションを確認済み。TOML・Bash構文、miseでのタスク検出と
引数転送、質問の引用文字・改行の保持、15分期限、不正引数の拒否、非TTYでのメニュー起動拒否、
スキルの形式を検証済み。送信処理はスタブによる確認で、Museとの通信試験ではない。
`mise bootstrap dotfiles diff` と配置予定の確認も実施済み。
実運用での確認結果はPR本文に記録する。Relayのhealth確認・Museのworker-only登録と、
T3 clientの登録・echo往復は別の確認項目として扱う。
`link` のclient-only固定、TTY必須、HTTPS URL、既存設定の保護、fzfの操作選択・キャンセルを確認済み。
登録コマンドの検証はスタブを使用し、実際のclient資格情報は発行しない。

仕様: [Cohall Muse](https://github.com/AksharP5/cohall/blob/v0.16.18/docs/muse.md)、
[導入](https://github.com/AksharP5/cohall/blob/v0.16.18/docs/install.md)、
[アクセス制限](https://github.com/AksharP5/cohall/blob/v0.16.18/docs/security.md)。

タスク定義: [miseの引数・サブコマンド](https://mise.jdx.dev/tasks/task-arguments.html)。
