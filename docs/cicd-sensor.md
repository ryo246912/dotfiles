# cicd-sensor

**CI の結果を見る:** GitHub Actions の `lint` run を開き、job summary と `cicd-sensor-report` artifact を確認する。

cicd-sensor は、CI ジョブのプロセス・ファイルアクセス・通信を監視する eBPF センサー。ローカルの `cicd-sensorctl` は、ルール検証と取得済みログのレポート生成に使う。

## このリポジトリで有効な設定

- **監視対象:** `.github/workflows/lint.yaml` の lint ジョブ。Action を checkout 前に起動する。
- **実行環境:** `ubuntu-24.04` の VM。`ubuntu-slim` は eBPF 非対応のため使わない。導入と終了処理を含め、timeout は 5 分。
- **検知だけで開始:** `.cicd-sensor/config.yaml` の `monitor_mode: true` で、停止ルールも検知として扱う。baseline は有効。agent 起動エラーなどはジョブ失敗になり得る。
- **保存先:** GitHub Actions artifacts。Manager・外部 SaaS の登録や追加 Secret は不要。

本番デプロイと Pullfrog は今回の監視対象に含めていない。ローカル CLI を入れただけでは、Mac や他の CI ジョブの監視は始まらない。

## 結果を確認する

1. Actions の `lint` run を開き、センサーの起動失敗・データ欠落がないか確認する。
2. job summary と `cicd-sensor-report` の HTML で、検知ルール ID とプロセスの親子関係を確認する。
3. 意図した操作かをファイルアクセス・通信先と照合する。誤検知は条件や RuleModifier で絞る。

`cicd-sensor-attestation` の `predicate.json` は実行記録で、署名済み attestation ではない。署名する場合は downstream job を別途用意する。アラートが無いことだけで安全とは判断しない。

詳細なイベントが必要なときだけ Action に `enable-debug: true` を追加する。`cicd-sensor-debug` artifact に Runtime Event Log、journal、`cicd-sensor-result-log.json` などが入る。収集内容と artifact の閲覧権限・保存期間を確認し、調査後は debug を戻す。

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

Renovate の既存 mise manager が `version_prefix = "releases/v"` を読み、sensor release を追跡する（`rules/v*` は除外）。Action の SHA は GitHub Actions manager が別に追跡する。更新後は `--version` と次のルール検証を実行する。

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

- [release・配布ファイル](https://github.com/cicd-sensor/cicd-sensor/releases/tag/releases/v0.0.49) / [mise GitHub backend](https://mise.jdx.dev/dev-tools/backends/github.html)
- [GitHub-hosted runner・kernel 要件](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/github-hosted.md) / [Action manifest・権限](https://github.com/cicd-sensor/cicd-sensor-action/blob/v0.0.41/action.yml)
- [Action の出力・終了処理](https://github.com/cicd-sensor/cicd-sensor-action/blob/v0.0.41/README.md) / [Baseline Rules](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/baseline-rules.md)
- [ルール検証・bundle](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/rule-development.md) / [ctl のコマンド実装](https://github.com/cicd-sensor/cicd-sensor/tree/releases/v0.0.49/cmd/cicd-sensorctl)
- [self-hosted・GitLab の導入経路](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/overview.md) / [Manager](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/manager.md)
