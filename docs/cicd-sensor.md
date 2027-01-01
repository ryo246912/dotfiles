# cicd-sensor

**監視結果を見る:** GitHub Actions の対象 workflow の run を開き、job summary と「ワークフローごとの保存先」に示した artifact を確認する。

cicd-sensor は、CI ジョブのプロセス・ファイルアクセス・通信を監視する eBPF センサー。ローカルの `cicd-sensorctl` は、ルール検証と取得済みログのレポート生成に使う。

## このリポジトリで有効な設定

- **監視対象:** lint、deploy-atuin、Pullfrog の通常実行・retry。Action を checkout 前に起動する。
- **実行環境:** 全ジョブで `ubuntu-24.04` の VM。timeout は lint 5 分、deploy-atuin 10 分、Pullfrog 各30分。
- **検知だけで開始:** `.cicd-sensor/config.yaml` の `monitor_mode: true` で、停止ルールも検知として扱う。baseline は有効。agent 起動エラーなどはジョブ失敗になり得る。
- **保存先:** GitHub Actions artifacts。Manager・外部 SaaS の登録や追加 Secret は不要。

ローカル CLI を入れただけでは、Mac の監視は始まらない。CI は workflow に追加した Action が監視する。

## 結果を確認する

1. Actions の対象 workflow の run を開き、センサーの起動失敗・データ欠落がないか確認する。
2. job summary と report の HTML ファイル `cicd-sensor-report.html` で、検知ルール ID とプロセスの親子関係を確認する。Pullfrog の retry は下の手順で debug ログから HTML を生成する。
3. 意図した操作かをファイルアクセス・通信先と照合する。誤検知は条件や RuleModifier で絞る。

`cicd-sensor-attestation` の `predicate.json` は実行記録で、署名済み attestation ではない。署名する場合は downstream job を別途用意する。アラートが無いことだけで安全とは判断しない。

詳細なイベントが必要なときは、下の「debug を一時的に増やす」を参照する。`cicd-sensor-debug` artifact に Runtime Event Log、journal、`cicd-sensor-result-log.json` などが入る。収集内容と artifact の閲覧権限・保存期間を確認し、一時的に追加した debug 設定は調査後に戻す。retry の debug は通常の保存先なので維持する。

### artifact をダウンロードする

Actions の run 画面の Artifacts からダウンロードできる。CLI を使う場合は、対象リポジトリの checkout で run の ID を選ぶ。

```sh
# --workflow は調べる workflow のファイル名へ置き換える
gh run list --workflow lint.yaml --limit 5
# <RUN_ID> を上で確認した数値へ置き換える
gh run download <RUN_ID> --name cicd-sensor-attestation --dir /tmp/cicd-sensor-attestation
```

上は ZIP 形式の attestation を取得する例。Action 内の HTML artifact 名は `cicd-sensor-report`、ファイル名は `cicd-sensor-report.html`。v0.0.41 は HTML を非圧縮でアップロードし、実行結果の Artifacts に `cicd-sensor-report.html` と表示される場合がある。現在の `gh run download` はこの非圧縮 artifact で ZIP 展開エラーになるため、HTML は Actions 画面から開く。debug を有効にした run は、`--name cicd-sensor-debug` を指定して別ディレクトリへ取得する。raw ログは下の CLI 例で読み直せる。

### アラートが出たら

1. **実行元を特定する。** 検知ルール ID、対象 step、プロセスの親子関係、通信先を確認する。依存取得や認証で想定した操作かを判断する。
2. **不審なら次の実行を止める。** 対象の自動実行を一時停止し、影響した credential を失効・再発行する。調査用 artifact は期限切れ前にアクセスを制限した場所へ保存する。
3. **正常な操作なら例外を狭くする。** 対象のルール・プロセス・条件を絞った RuleModifier を検証する。baseline 全体を無効化しない。

調査を終えたら `enable-debug` を戻し、正常な run のレポートと比較する。`monitor_mode` を解除すると `terminate` ルールが実際に処理を止めるため、別 PR で対象ジョブへの影響を確認する。

## ローカル CLI はいつ使う？

**CI に push せずルールのミスを見つけたいとき**と、**取得したログを手元で読み直したいとき**に使う。初期化・認証・sudo は不要で、実行時に Go や eBPF 対応 kernel も不要。

### 導入・更新

通常の dotfiles セットアップで導入する。個別に反映するときは `~/dotfiles` の checkout で実行する。worktree から apply しない。

```sh
cd ~/dotfiles
mise bootstrap dotfiles diff
mise bootstrap dotfiles apply
mise --cd "$HOME" install github:cicd-sensor/cicd-sensor
mise --cd "$HOME" exec github:cicd-sensor/cicd-sensor -- cicd-sensorctl --version
```

設定元は `config/mise/config.toml`。macOS / Linux の amd64 / arm64 向け archive を取得し、`cicd-sensorctl` だけを PATH に公開する。Linux archive に同梱の agent・Manager は起動しない。

Renovate の既存 mise manager が `version_prefix = "releases/v"` を読み、sensor release を追跡する（`rules/v*` は除外）。Action の SHA と固定した runner の OS 世代は GitHub Actions manager が別に追跡する。更新後は `--version` と次のルール検証を実行する。

### ルールを検証する

独自ルールが必要になったら、対象リポジトリに次を作る。この dotfiles は baseline だけで監視を始めるため、作成は任意。

```sh
mkdir -p .cicd-sensor/rules
cat > .cicd-sensor/rules/process.yaml <<'YAML'
rule_sets:
  - ruleset_id: local/process
    rules:
      - rule_id: curl_exec
        event_type: process_exec
        condition: process.exec_path.endsWith("/curl")
        action: detect
YAML
cicd-sensorctl rule validate .cicd-sensor/rules/
```

成功は終了コード 0。不正な YAML・CEL 条件・重複 ID は非 0。構文検証なので、実際にイベントへ一致するかは CI で確認する。

Manager 用などに一つのファイルへまとめる場合:

```sh
cicd-sensorctl rule bundle --input-dir .cicd-sensor/rules --output-file /tmp/cicd-sensor-rules.yaml
cicd-sensorctl rule validate /tmp/cicd-sensor-rules.yaml
```

`rule_sets` と `rule_modifiers` は別ファイルで作成してから bundle する。

### 取得済みログからレポートを作る

debug artifact を展開したディレクトリで実行する。

```sh
cicd-sensorctl report html --output-file /tmp/cicd-sensor-report.html < cicd-sensor-result-log.json
cicd-sensorctl report stepsummary < cicd-sensor-result-log.json
cicd-sensorctl report attest --output-file /tmp/cicd-sensor-predicate.json < cicd-sensor-result-log.json
```

## ワークフローごとの保存先

lint・deploy-atuin・Pullfrog では、checkout 前にセンサーを起動する。Pullfrog の通常実行と retry は同じ run に属するため、保存する artifact の種類を分けて名前の衝突を避けている。

| workflow / job           | 保存する artifact                      | 確認する内容                                                 |
| ------------------------ | -------------------------------------- | ------------------------------------------------------------ |
| lint / 共通 lint         | HTML report、`cicd-sensor-attestation` | lint ツール・依存取得・通信                                  |
| lint / repository-checks | `cicd-sensor-debug`                    | dotfiles 固有のディレクトリ・権限・生成物検査                |
| deploy-atuin             | HTML report、`cicd-sensor-attestation` | `FLY_API_TOKEN` を使う deploy 前後の実行内容・通信           |
| Pullfrog / pullfrog      | HTML report、`cicd-sensor-attestation` | AI agent と API credential 周辺の挙動                        |
| actions-lock-check       | なし                                   | 共通ワークフローによる lockfile 検査（センサー監視の対象外） |
| Pullfrog / retry         | `cicd-sensor-debug`                    | 再試行した agent の raw ログ・Runtime Event Log・journal     |

`actions-lock-check` は `ryo246912/workflow` の再利用ワークフローを呼び出す。lockfile 検査の共通ワークフローにはセンサーを導入しておらず、呼び出し側のジョブへ step を追加することもできないため、ランタイム監視の対象外としている。

共通 lint・Pullfrog は `ryo246912/workflow` の再利用ワークフローを呼び出す。dotfiles 固有の検査は `repository-checks` に残し、共通 lint と artifact 名が衝突しないよう raw log を保存する。

`repository-checks` と retry の HTML と attestation は自動アップロードせず、debug artifact の `cicd-sensor-result-log.json` から「取得済みログからレポートを作る」の手順で再生成する。job summary と agent の健全性確認・停止処理は、retry でも実行される。

通常実行でセンサー自体が失敗した場合は debug artifact が作られることがある。その場合はジョブが失敗し、既存の retry 条件によって再試行は起動しない。センサーの失敗を無視して再試行するよう変更する場合は、artifact の衝突対策も見直す。

### debug を一時的に増やす

lint と deploy-atuin は、調査が必要な run だけ Action に `enable-debug: true` を指定する。Pullfrog の通常実行でも debug を有効にすると retry と名前が重なるため、この構成のまま両方の debug upload を有効にしない。

Action v0.0.41 は artifact 名を変更する input を持たない。複数ジョブへ追加するときは、同じ run の中で同じ artifact 名を使わない設計にする。別 workflow の lint と deploy-atuin は別 run なので衝突しない。

## 別の CI ジョブへ追加する

1. Linux VM runner と `contents: read` を使う。
2. このリポジトリの `.cicd-sensor/config.yaml` を対象リポジトリにもコミットする。
3. checkout より前の最初の step に、次を追加する。

```yaml
- name: Monitor CI runtime
  uses: cicd-sensor/cicd-sensor-action@2bc31a18949a77cd5f5bd452f24f00fbb507cdf6 # v0.0.41
```

Action は Contents API から対象 revision の設定を読む。runner 上で sudo による agent 導入・サービス起動を行い、post step で停止する。既存 socket から再利用した agent は停止しない。GitHub の API・release 配布・artifact API への通信が必要。強制キャンセルや VM 消失では最終ログが残らない場合がある。

agent は amd64 で kernel 5.15 以上、arm64 で 6.1 以上に加え、BTF と必要な fentry attach を要求する。macOS / Windows runner、`ubuntu-slim`、一般の権限なしコンテナには導入しない。

self-hosted / GitLab は runner host の特権 agent・Docker proxy と Manager の設計が別途必要。Manager を指定するとリポジトリの設定・ルールは使われず、Manager 側から取得する。token は Secret に保存する。OIDC を使う場合だけ `id-token: write` と Manager 側の許可設定が必要。

## 公式資料

確認した版: ctl / sensor **0.0.49**、Action **v0.0.41**。プレリリース段階のため、更新時は対応版と入力の変更を確認する。

- [GitHub-hosted runner・kernel 要件](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/github-hosted.md) / [Action manifest・権限](https://github.com/cicd-sensor/cicd-sensor-action/blob/v0.0.41/action.yml)
- [Action の出力・終了処理](https://github.com/cicd-sensor/cicd-sensor-action/blob/v0.0.41/README.md) / [artifact upload 実装](https://github.com/cicd-sensor/cicd-sensor-action/blob/v0.0.41/src/post.js)
- [release・配布ファイル](https://github.com/cicd-sensor/cicd-sensor/releases/tag/releases/v0.0.49) / [ルール検証・bundle](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/rule-development.md) / [ctl のコマンド実装](https://github.com/cicd-sensor/cicd-sensor/tree/releases/v0.0.49/cmd/cicd-sensorctl)
- [self-hosted・GitLab の導入経路](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/overview.md) / [Manager](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/manager.md)
