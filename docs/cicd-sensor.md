# cicd-sensor

cicd-sensor は CI/CD ジョブのプロセス実行・ファイルアクセス・通信を Linux の eBPF で監視するツール。プレリリース段階で、agent、Manager、ローカル操作用の `cicd-sensorctl` から構成される。

この dotfiles は **`cicd-sensorctl` だけを PATH に追加**する。ルール検証・バンドル作成・取得済みデータのレポート生成ができ、sudo、Manager、サービス登録は不要。CI の監視を始めるには、対象リポジトリで下記の Action を別途有効にする。

確認した版: sensor / ctl **0.0.49**、Action **v0.0.41**（2026-12-13）。

## 導入・更新

通常の dotfiles セットアップ後は、mise が CLI を管理する。設定元は `config/mise/config.toml` の `[tools."github:cicd-sensor/cicd-sensor"]`。

```sh
# ~/dotfiles の checkout で実行する（worktree から apply しない）
cd ~/dotfiles
mise bootstrap dotfiles diff
mise bootstrap dotfiles apply
mise --cd "$HOME" install github:cicd-sensor/cicd-sensor
mise --cd "$HOME" exec github:cicd-sensor/cicd-sensor -- cicd-sensorctl --version
cicd-sensorctl --help
```

macOS / Linux の amd64 / arm64 向け公式 release archive を取得する。macOS は ctl 専用 archive、Linux は agent・Manager も同梱の archive だが、`filter_bins` により ctl だけを PATH に公開する。agent の起動・systemd 登録は行わない。実行時に Go や eBPF 対応 kernel は不要。

mise の GitHub backend は `version_prefix = "releases/v"` で `rules/v*` タグを除外する。Renovate は既存の mise manager が `version_prefix` を `extractVersion` に反映し、`releases/v0.0.49` の数値部分を追跡する。更新時は `version` を更新し、install、`--version`、ルール検証を再実行する。Action の版と agent の版は別管理なので、以下の例を採用したリポジトリでは Action の SHA・対応 agent 版も確認する。

出典: [release と配布ファイル](https://github.com/cicd-sensor/cicd-sensor/releases/tag/releases/v0.0.49)、[配布 manifest](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/.github/workflows/releases-sensor.yaml)、[mise GitHub backend](https://mise.jdx.dev/dev-tools/backends/github.html)。

## 初回設定とルール検証

CLI 単体には初期化や認証は不要。対象リポジトリで、まずルールをローカル検証する。次の例は `curl` の実行を検知するだけで、プロセスを停止しない。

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

正常なら終了コード 0。不正な YAML、CEL 条件、重複 ID などはエラーとして表示され、非 0 で終了する。検証はルールの構文などを確認するもので、実際にイベントへ一致するかは CI で確かめる。

Manager へ渡す場合など、複数ファイルを一つにまとめるには次を使う。単独ファイル内で `rule_sets` と `rule_modifiers` を混在させず、それぞれ別ファイルで作成してから bundle する。

```sh
cicd-sensorctl rule bundle --input-dir .cicd-sensor/rules --output-file /tmp/cicd-sensor-rules.yaml
cicd-sensorctl rule validate /tmp/cicd-sensor-rules.yaml
```

出典: [Rule development](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/rule-development.md)。

## GitHub Actions で監視を始める

以下は対象リポジトリに追加する例で、この dotfiles の CI には有効化していない。GitHub-hosted Ubuntu VM runner を使い、Action を **checkout より前の最初の step** に置く。Action は Contents API で対象 revision の `.cicd-sensor/` を読み込むので、事前に設定をコミットする。

初回は `.cicd-sensor/config.yaml` を次の内容にする。baseline を有効にしたまま `terminate` を `detect` として扱い、誤検知による停止を避けて観測する。

```yaml
monitor_mode: true
disable_baseline_rules: false
```

対象 workflow の job に組み込む最小例:

```yaml
permissions:
  contents: read

jobs:
  build:
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    steps:
      - name: Start runtime monitoring
        uses: cicd-sensor/cicd-sensor-action@2bc31a18949a77cd5f5bd452f24f00fbb507cdf6 # v0.0.41
      # ここに既存の checkout と build/test steps を続ける
      - name: Example workload
        run: curl --version
```

この例では Manager URL・token・追加の Secret は不要。`contents: read` は project-local 設定の取得用で、`id-token: write` は不要。Action が runner 上で sudo による agent 導入・サービス起動を行う。GitHub のコード・release 配布、Actions の artifact API へアクセスできる環境が必要。

監視 agent は Linux 専用。amd64 は kernel 5.15 以上、arm64 は 6.1 以上に加え、BTF（`/sys/kernel/btf/vmlinux`）と必要な fentry attach を備えた kernel が必要。macOS / Windows runner、`ubuntu-slim`、一般の権限なしコンテナではこの導入例を使わない。ローカル CLI の対応 OS と agent の要件は異なる。

出典: [GitHub-hosted runner](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/github-hosted.md)、[Action v0.0.41 manifest](https://github.com/cicd-sensor/cicd-sensor-action/blob/v0.0.41/action.yml)、[Action README](https://github.com/cicd-sensor/cicd-sensor-action/blob/v0.0.41/README.md)。

## 結果を読む

ジョブ終了時の Action の post step がレポートを作成する。Actions の run を開き、job summary と Artifacts を確認する。

- `cicd-sensor-report`: HTML の実行トレース。検知したルール ID、該当プロセスと親子関係、ファイルアクセス・通信を確認し、意図した build/test の操作かを調べる。
- `cicd-sensor-attestation`: runtime-trace の `predicate.json`。既定で生成されるが、**署名済み attestation ではない**。署名は downstream job などで別途行う。
- `cicd-sensor-debug`: `enable-debug: true` を一時的に設定すると追加される。Runtime Event Log、journal、raw `cicd-sensor-result-log.json` などが含まれ、ルールの一致や agent 障害の調査に使う。

CLI で raw `cicd-sensor-result-log.json` からレポートを再生成する例（ダウンロードした debug bundle 内の実際のパスを指定）:

```sh
cicd-sensorctl report html --output-file /tmp/cicd-sensor-report.html < cicd-sensor-result-log.json
cicd-sensorctl report stepsummary < cicd-sensor-result-log.json
cicd-sensorctl report attest --output-file /tmp/cicd-sensor-predicate.json < cicd-sensor-result-log.json
```

まず agent の起動失敗・データ欠落がないかを確認してから検知を評価する。アラートが無いことだけで安全とは判断しない。誤検知はルール条件や RuleModifier で絞り込み、baseline 全体の無効化を最初の対処にしない。監視内容を確認できたら、対象リポジトリの運用方針に従って `monitor_mode` の解除を検討する。

Action が開始した agent は post step で停止する。ジョブの強制キャンセルや VM 消失では最終ログ・artifact が残らない場合がある。既存の socket を通じて再利用した agent は停止しない。

レポートや debug bundle は実行内容・パス・通信先などを含むため、artifact の閲覧権限と保存期間を対象リポジトリで確認する。この例の保存先は GitHub Actions artifacts。Manager を指定しない限り、プロジェクト運営者の SaaS や第三者 Manager へログを送る設定はない。

出典: [Action の出力と終了処理](https://github.com/cicd-sensor/cicd-sensor-action/blob/v0.0.41/README.md)、[ctl のコマンド実装](https://github.com/cicd-sensor/cicd-sensor/tree/releases/v0.0.49/cmd/cicd-sensorctl)、[Baseline Rules](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/baseline-rules.md)。

## self-hosted / GitLab / Manager

self-hosted runner や GitLab Docker executor では、runner host への特権 agent・Docker proxy の導入と Manager の運用設計が必要。Kubernetes 対応は preview。これは dotfiles のローカル CLI 導入とは別作業になる。

Manager を指定すると、config とルールは Manager 側から取得され、リポジトリの `.cicd-sensor/` は使われない。保存先・認証・権限を先に決め、token は Secret で渡す。OIDC を使う場合だけ `id-token: write` と対応 Manager 側の許可設定が必要。`cicd-sensorctl token generate` の出力は秘密値なので Git に保存しない。

詳細: [公式 User Guide の導入経路](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/overview.md)、[machine runner 導入](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/self-hosted-install.md)、[Manager](https://github.com/cicd-sensor/cicd-sensor/blob/releases/v0.0.49/docs/user-guide/manager.md)。
