# Docker Sandboxes (sbx)

[Docker Sandboxes](https://www.docker.com/products/docker-sandboxes/) は、AI エージェントを
microVM の中で動かすための Docker 製ツールです。CLI は `sbx`。

このリポジトリでは **AI エージェントの実行環境を devcontainer から Docker Sandboxes へ移行**しています。
`multi-worktree dev` の既定バックエンドが sandbox になり、devcontainer は `--devcontainer` で使う
フォールバック経路として残しています。

ツールチェインとホスト連携は devcontainer と同じものを sandbox 側へ移植済みです。
項目ごとの再現状況は [devcontainer との機能対応表](#devcontainer-との機能対応表) を参照してください。

> [!IMPORTANT]
> 使い始める前に **1 回だけ** 次を実行してください。カスタム template を作らないと
> sandbox 内にツールチェイン（mise + lint 群 / nvim / crit / plannotator など）が入りません。
> 普段の開発フローは [ccmanager での開発の段取り](#ccmanager-での開発の段取り) を参照してください。
>
> ```bash
> mise run sandbox:sbx-settings    # 初回の sbx ホスト設定（setup とは独立）
> mise run sandbox:setup --yes     # skills / SSH 鍵 / Claude 認証（--yes で setup-token と sandbox 作成を y/n で確認する）
> mise run sandbox:build-template  # devcontainer と同じツール群入りの template をビルド
> mise run sandbox:mcp-add             # config/sbx/mcp*.yml の MCP をホストの sbx mcp へ登録
> ```

## mise タスク一覧

sandbox 関連の mise タスクです（定義は `tasks/sandbox.toml`）。
Claude の token 登録・初期設定・組織 ID 確認の Python 処理も、このファイルの各タスク内に定義しています。

| タスク                      | 用途                                                                                                                                                                                     | 使うタイミング                             |
| --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------ |
| `sandbox:sbx-settings`      | おすすめのホスト設定を反映してデーモン再起動                                                                                                                                             | 初回・設定を揃えるとき                     |
| `sandbox:setup`             | ホスト初期設定 + kit binding（`--yes` で Claude token の登録と sandbox の作成/再作成を y/n で確認する）。lefthook の `post-checkout` / `post-merge` から `--yes` なしで自動実行          | 初回（`--yes`）・自動                      |
| `sandbox:claude-setup`      | binding の追加（`--yes` で Claude token 登録と workspace の sandbox の作成/再作成を y/n で確認する）                                                                                     | Claude 設定だけ再実行するとき              |
| `sandbox:claude-token`      | 指定アカウントの setup-token を y/n 確認付きで生成・保存                                                                                                                                 | token 登録・更新のみ                       |
| `sandbox:claude-auth-check` | 初回取得した組織 ID の確認（保存済みなら再取得しない。`--refresh` で明示的に再取得）                                                                                                     | 認証先を確認するとき                       |
| `sandbox:secret-rm`         | 指定した sbx secret を削除（`--sandbox` で対象限定）                                                                                                                                     | 不要な secret を削除するとき               |
| `sandbox:build-template`    | devcontainer と同じツールチェイン入りの template を、fzf で選んだ agent ごとにビルドして sbx へ読み込む（`sbx-agent:<agent>`。claude を選択済み）                                        | 初回・ツール構成を変えたとき               |
| `sandbox:mcp-add`           | `config/sbx/mcp*.yml` の MCP をホストの gateway へ登録する（`sbx mcp add`。定義の変更も反映）                                                                                            | 初回・yml を変えたとき                     |
| `sandbox:mcp-load`          | 読み込み済み MCP を全て外してから、fzf で複数選択した登録済み MCP だけを起動中の sandbox へ読み込む（何も選ばなければ全て外すだけ）                                                      | 必要になったとき                           |
| `sandbox:network-allow`     | fzf で選んだ sandbox から `<host>:<port>` への通信を許可する（`sbx policy allow network --sandbox`。`https://` は取り除き、ポートが無ければ 443）                                        | 別マシンの T3 とリンクするときなど         |
| `sandbox:mcp-auth`          | 登録済み MCP の OAuth をホストでやり直す（`sbx mcp auth`。名前を省略すると fzf で複数選択）                                                                                              | トークンが切れたとき                       |
| `sandbox:recreate`          | sandbox を fzf で複数選択し、作成時と同じ `sbx-agent` の引数で作り直す（`--new --setup-only`。workspace 外のデータは消えるため実行前に確認する。`--yes` で省略、引数で名前も指定できる） | マウント・template・ホスト設定を変えたとき |
| `sandbox:template-rm`       | template を fzf で複数選択して削除する（引数で tag を指定することもできる）                                                                                                              | 随時                                       |
| `sandbox:disk`              | ディスク使用量の内訳を表示する（ホストの Docker / sbx の template / 各 sandbox）。読み取り専用                                                                                           | 容量が気になったとき                       |
| `sandbox:prune`             | ディスクを回収する。既定は dry-run で `--yes` で実行（`--template` / `--build-cache` / `--all` で対象を広げる）                                                                          | 容量が足りないとき                         |

## 既存 sandbox を更新・再作成する

ホスト側のスクリプトや bind mount 済みのファイルだけの変更なら、再アタッチで反映できる場合があります。
template 内のツール・初期化スクリプト、kit、作成時の mount 構成を更新する場合は、既存 sandbox を削除して再作成します。
単に停止・再開するだけでは新しい template は反映されません。

### 通常の sandbox

```bash
mise run sandbox:build-template claude # template の変更がある場合
mise run sandbox:recreate             # fzf で複数選択
mise run sandbox:recreate <sandbox-name> # 名前を指定する場合
```

再作成は保存済みの起動引数に `--new --setup-only` を追加して実行します。
通常の sandbox で作成時の記録がない場合、タスクは警告してスキップします。
元の起動コマンドを確認し、手動で `--new` を付けて一度作り直してください。
実行前に作業を終了し、sandbox 内だけにあるファイル、未 push のコミット、必要な認証情報の再設定手段を確認してください。
ホストに bind mount した workspace や永続化済みの会話ログは残りますが、sandbox 内だけのファイル、
追加インストールしたツール、内部 Docker データ、実行中のセッションは引き継がれません。

### T3 の sandbox

T3 の登録済み profile は自動検出されるため、通常の sandbox と同じコマンドを使います。

```bash
mise run sandbox:build-template claude # template の変更がある場合
mise run sandbox:recreate
```

T3 の profile、workspace、storage、公開ポートを保持し、稼働中の自動起動サービスを停止してから
再作成・ネットワーク設定・ポート復旧を行い、成功時にサービスを再開します。
停止中・未登録のサービスは勝手に起動しません。失敗時は通常の再作成処理にフォールバックせず、
profile を保持します。原因を解消して再実行し、必要なら `t3:cli` の `restart-server` で復旧してください。
旧形式の profile は対象外です。sandbox 内だけのデータは事前に退避してください。
profile 登録も削除したい場合は `t3:reset` と `t3:setup`（専用環境ではそれぞれ `-- --repo`）を使います。
単なる T3 の再起動なら `mise run t3:cli` の `restart-server` を使い、削除は不要です。
詳細は [T3 Code の運用手順](t3-code.md) を参照してください。

## devcontainer に対する利点

### 隔離境界が強い

devcontainer はコンテナなのでホストと kernel を共有します。sandbox は **microVM** で専用 kernel を
持つため、コンテナ脱出に相当する攻撃面が減ります。エージェントを `--dangerously-skip-permissions` /
`--yolo` で走らせる前提では、この差がそのまま安全余裕になります。

### ファイルシステムの露出が「渡したものだけ」になる

devcontainer の `mounts` は書けば何でも bind mount できるため、`../..` のような指定で
`$HOME` 全体が見えてしまう事故が起きます（実際に main ではその mount をやめています）。
sandbox は **workspace として明示的に渡したディレクトリしか見えません**。
`devcontainer.json` を読まないと露出範囲が分からない devcontainer と違い、
`sbx inspect` / `sbx ls` で現在の mount 範囲をそのまま確認できます。

### ネットワークが既定で制御される

devcontainer はホストのネットワークをそのまま使うため、エージェントの通信先を制限する手段が
ありません。sandbox は**全 HTTP/HTTPS がホスト側プロキシを通り**、network policy
（`open` / `balanced` / `locked down`）で許可先を制御できます。
`sbx policy log` で「何がブロックされたか」を後から追えるので、
エージェントが想定外のホストへ出ようとしたことに気付けます。

### 認証情報をエージェントに渡さずに使える

devcontainer は `GH_TOKEN` を `remoteEnv` で渡し、`~/.config/gh` を mount するため、
**エージェントが生トークンを読めます**。sandbox は `sbx secret` で OS キーチェーンに保存し、
GitHub の credential はホスト側プロキシが送信時に注入するため、エージェントは GitHub トークンを読めません。
CodeRabbit は sandbox 内でブラウザーログインを行い、CLI 標準の認証情報を保存します。
キーの環境変数は常時 export しませんが、保存された認証情報はエージェントからも参照できます。

```yaml
# sbxenv.yaml
secrets:
  github:
    command: gh auth token
```

コミット署名も同じ発想で、**SSH agent forwarding** を使います（v3 kit では利用宣言が必要です）。devcontainer では
専用の署名鍵を生成してコンテナに mount していましたが、sandbox ではホストの ssh-agent に
署名を依頼するだけなので**秘密鍵がゲストに渡りません**。

### 定義ファイルとビルドが不要

devcontainer は `devcontainer.json` の生成（`multi-worktree` が jq で合成）と Dockerfile の
ビルドが必要で、`mounts` を変えるたびに `initialize.sh` も直す必要がありました。
sandbox は CLI 引数と `[settings.sandbox]` だけで起動し、イメージビルドもありません。
宣言的に書きたい場合は `sbxenv.yaml`（後述）も選べます。

### docker daemon が最初から分離されている

devcontainer では docker-in-docker feature を有効化し、`${devcontainerId}` でスコープした
named volume を `/var/lib/docker` に当てて worktree 間の混線を防ぐ、という作り込みが必要でした。
sandbox は**最初から sandbox 専用の docker daemon** を持つため、この作り込み自体が不要です。

### 起動・破棄が軽い

`sbx run --rm` で使い捨てセッション、`sbx run -d` でバックグラウンド常駐、`sbx stop` で
インストール済みパッケージを保ったまま停止できます。`sbx prune` でまとめて掃除もできます。

ここで言う「軽い」は**手順**の話（定義ファイルもビルドも要らない）で、**消費資源は
devcontainer の方が有利**です。後述の「[リソース使用量](#リソース使用量devcontainer-との比較)」
を参照してください。

### 比較表

| 項目           | devcontainer                            | Docker Sandboxes (sbx)                                        |
| -------------- | --------------------------------------- | ------------------------------------------------------------- |
| 隔離境界       | コンテナ（ホストと kernel 共有）        | microVM（専用 kernel）                                        |
| 起動方法       | `devcontainer up` + `devcontainer exec` | `sbx env create` + `sbx run`                                  |
| ホスト連携     | `mounts` で任意のパスを bind mount      | workspace として渡したディレクトリのみ                        |
| マウント先パス | `devcontainer.json` の `target` で指定  | **ホストと同じ絶対パス**に固定                                |
| docker 利用    | docker-in-docker feature を有効化       | 標準で sandbox 専用 docker daemon を持つ                      |
| ポート公開     | `appPort` / `forwardPorts`              | `--publish` / `sbx ports`                                     |
| 通信制御       | 無し（ホストのネットワークに準拠）      | ホスト側プロキシで network policy を強制                      |
| 認証情報       | `~/.config/gh` などを read-only mount   | `sbx secret` で OS キーチェーンに保存し、プロキシが注入       |
| コミット署名   | 専用 SSH 鍵をコンテナに mount           | ssh-agent forwarding（秘密鍵はホストに残る）                  |
| ツールチェイン | Dockerfile + mise で固定・キャッシュ    | カスタム template（同じ `mise.toml` を使う）                  |
| 定義ファイル   | `config/devcontainer/devcontainer.json` | 不要（CLI 引数と `[settings.sandbox]`、任意で `sbxenv.yaml`） |
| リソース消費   | 1 つの VM を全コンテナで共有（有利）    | sandbox ごとに VM + 専用 daemon（下記「リソース使用量」参照） |

## 大きな前提の違い

1. **sandbox が見られるのは workspace として渡したディレクトリだけ。** `~/.claude/settings.json` の
   ようなユーザーレベル設定は、追加 workspace として渡さない限り sandbox 内から見えません。
2. **sandbox 内の `$HOME` はホストと別物。** 同じ絶対パスにマウントされるので、
   `~/.config/git/config` を渡しても git は自動では読みません。環境変数で明示する必要があります
   （`sbx-agent` が自動で行います）。
3. **workspace・ports・secrets・`sandboxOptions` は作成時にしか確定しない。**
   変更するには `sbx rm` して作り直します（`sbx mount` / `sbx umount` で後から足せる
   dynamic mount もありますが、`sbx-agent` は使っていません）。

## リソース使用量（devcontainer との比較）

**結論から言うと、リソース効率は devcontainer の方が有利です。** sbx はそれを隔離の対価として
払っています。Docker 公式の Architecture ページがそのまま書いています。

> Sandboxes trade higher resource overhead (a VM plus its own daemon) for complete isolation.
> — [Architecture](https://docs.docker.com/ai/sandboxes/architecture/)

差が出るのは **並列数** です。1 つだけ長時間動かすなら体感差は小さく、`multi-worktree` で
複数同時に動かすほど開きます。

### 構造の違い

| 観点             | devcontainer（Docker Desktop）                                 | sbx（ローカル sandbox）                                                              |
| ---------------- | -------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| 分離単位         | **1 つの Linux VM を全コンテナで共有**（kernel 共有）          | **sandbox ごとに microVM**（専用 kernel）                                            |
| メモリ既定       | Docker VM に対してホストの 50%（1 つ分）                       | **sandbox ごとに**ホストの 50%（512 MiB〜32 GiB、上限 `max(75%, 512 MiB)`）          |
| swap             | 1 GB（既定）                                                   | 設定項目が見当たらない（未確認）                                                     |
| CPU 既定         | Docker Desktop の CPU limit（1 つ分）                          | `--cpus` 未指定で**ホストの全 CPU**（Linux arm64 のみ 16 上限）                      |
| ディスク         | 1 つの disk image を共有し、**image layer も全コンテナで共有** | sandbox ごとに root 20 GB + docker data 10 GB。**layer は sandbox 間で共有されない** |
| アイドル時の回収 | Resource Saver が既定 5 分で VM を停止し **2 GB 以上**を返す   | **ローカルには idle 停止が無い**（`--ttl` / `--on-timeout` は cloud 限定）           |
| 復帰コスト       | VM 再起動 3〜10 秒                                             | `sbx stop` したものは `sbx run` で再開（VM の再作成は不要）                          |
| ホスト FS 経由   | virtiofs の bind mount                                         | virtiofs passthrough（ホスト側キャッシュが既定 ON）                                  |
| docker daemon    | 1 つ（docker-in-docker を足すとコンテナ内にもう 1 つ）         | **sandbox ごとに 1 つ**                                                              |

表のメモリ値は使用量ではなく上限です。複数 sandbox を起動する場合は `--memory`・`--cpus` を明示し、
実使用量を下の手順で測ってください。Linux arm64 の 16 CPU 制限は、並列起動時の
`VM did not connect within 15s` 対策として導入されています（[Release notes](https://docs.docker.com/ai/sandboxes/release-notes/)）。

### 数値の出所

| 数値                                                      | 出所                                                                                                                             |
| --------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| 「VM + 専用 daemon の分だけオーバーヘッドが高い」         | [Architecture](https://docs.docker.com/ai/sandboxes/architecture/)（公式明記）                                                   |
| 「sandbox 間で image / layer を共有しない」               | 同上（"Multiple sandboxes don't share images or layers."）                                                                       |
| sandbox ごとに専用 kernel                                 | [Isolation layers](https://docs.docker.com/ai/sandboxes/security/isolation/)                                                     |
| メモリ既定 50% / 512 MiB〜32 GiB / 上限 max(75%, 512 MiB) | `sbx create --help`（sbx 0.47.0 の実バイナリで確認）                                                                             |
| `cpus: 0` = 全 CPU、Linux arm64 は 16 上限                | [Environment files](https://docs.docker.com/ai/sandboxes/configuration/environment-files/)                                       |
| root 20 GB / docker data 10 GB（既定）                    | [Troubleshooting](https://docs.docker.com/ai/sandboxes/troubleshooting/)（`DOCKER_SANDBOXES_ROOT_SIZE` / `_DOCKER_SIZE` で変更） |
| Docker Desktop の Memory limit 既定 50% / swap 1 GB       | [Docker Desktop settings](https://docs.docker.com/desktop/settings-and-maintenance/settings/)                                    |
| Resource Saver で 2 GB 以上回収・既定 5 分・復帰 3〜10 秒 | [Resource Saver mode](https://docs.docker.com/desktop/use-desktop/resource-saver/)                                               |
| virtiofs キャッシュが既定 ON                              | [Architecture](https://docs.docker.com/ai/sandboxes/architecture/)                                                               |

### 分かっていないこと

sandbox ごとの実測オーバーヘッド、未使用メモリがホストへ返るか、ディスクが sparse かは未計測です。
別実装の microVM の測定値は sbx に当てはめられません。設定上限から消費量を推測せず、次の手順で確認します。

### 自分の環境で測る

```bash
# sandbox ごとに記録された CPU / memory の上限を見る
sbx ls --json

# TUI でライブのメモリ・CPU 使用量を見る（カードごとに表示される）
sbx

# devcontainer 側
docker stats                 # コンテナごとの CPU / メモリ
docker system df             # image / layer / volume の実使用量
```

Docker Desktop 側の総量は Settings > Resources（Memory limit / Disk usage limit）と
Settings > Resources > Advanced の Disk usage で見られます。

### このリポジトリでの実務的な指針

- **並列させるなら上限を明示する。** `sbx-agent` は `--cpus` / `--memory` をそのまま渡すので、
  `multi-worktree` で複数動かすときは既定（全 CPU・ホストの 50%）に任せず絞るのが無難です。
- **使い終わったら止める。** ローカル sandbox には idle 停止が無いので、`sbx stop` で止めるか
  `sbx run --rm` で使い捨てにします。溜まったものは `sbx prune`（停止済みを一括削除）や
  `sbx rm` で片付けます。ディスクは sandbox 単位で増えるので、ここが一番効きます。
  現状確認は `mise run sandbox:disk`、回収は `mise run sandbox:prune`
  （[ディスクを空ける](#ディスクを空けるimage-layer-の-prune)参照）。
- **負荷と worktree は自動で見張る。** 複数の sandbox で push・install が重なったときや、push が長引いたとき、
  host の swap が逼迫したとき、sandbox や T3 サーバーが固まったときに T3 の AI を起こす監視と、マージ・クローズ済み PR の worktree の毎時の片付けを
  [負荷監視と worktree の片付け](#負荷監視と-worktree-の片付け) で設定できます。
- **ディスクが厳しいなら devcontainer を使う。** `multi-worktree dev --devcontainer` で
  従来経路に戻せます。隔離より資源効率を優先する場面では素直にこちらです。
- **同じタスク内で Claude のセッションを増やすだけなら sandbox を増やさない。** sandbox の中で
  `←` / `/bg` / `claude agents` を使えば VM は 1 つのままです（この構成は未検証。
  [`docs/ai.md`](ai.md#sandbox-ごとに起動する場合との比較)）。

## セットアップ

Docker Desktop は不要です。`sbx` は mise で管理しています（mac 専用。microVM が
Apple Silicon / Windows 11 のみ対応のため）。

```bash
# config-mac/mise/config.mac.toml の [tools] に以下が入っている
#   "github:docker/sbx-releases" = { version = "0.55.0", platforms.macos-arm64 = { asset_pattern = "DockerSandboxes-darwin.tar.gz", bin_path = "bin" } }
mise install
sbx version
```

aqua registry には `sbx` が未登録のため、github backend で
[docker/sbx-releases](https://github.com/docker/sbx-releases) のリリース資産を直接取得しています。
バージョンは renovate が追従します。

### 0.55.0 への更新

dotfiles を反映後、ホストで以下を実行してください。

```bash
mise install github:docker/sbx-releases
sbx --version  # 0.55.0
sbx daemon restart
sbx settings set claude.chrome true
```

common / CodeRabbit / Claude subscription は v3 に移行済みです。
既存の v2 sandbox は必要なデータ・未 push のコミットを保存してから、template を再ビルドし、
普段のアカウント指定などを付けて `sbx-agent claude --new` で作り直してください。
ラッパーは作成済みマーカーで v3 を確認し、v2 sandbox の暗黙の再利用を拒否します。

```bash
mise run sandbox:sbx-settings        # おすすめ設定だけ反映（デーモン再起動を含む）
mise run sandbox:build-template  # 公開 v3 workload をベースに再ビルド
```

0.53.0 までの機能では、今の構成には次の設定が候補になります。`sandbox:sbx-settings` を明示的に実行して以下を反映します。
設定は CLI・デーモン再起動後も保存されるため、初回と設定を変更したいときだけ実行します。
`sandbox:setup` からは呼びません。

| 設定                                             | おすすめする用途                                                                                          |
| ------------------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| `sbx settings set claude.chrome true`            | 普段の Chrome を Claude から操作する。通常の OAuth ログインが必要                                         |
| `sbx settings set model.server.enabled false`    | ローカルモデルを使わない場合に、内蔵モデルサービスと runtime のダウンロードを止める。デーモン再起動が必要 |
| `sbx settings set clipboard.textCopy true`       | sandbox からホストへテキストをコピーする。0.51.0 から opt-in が必要                                       |
| `sbx settings set claude.remoteControl true`     | sandbox 内の Claude で `/remote-control` を使う場合                                                       |
| `sbx settings set telemetry.disabled true`       | CLI / デーモンの telemetry を無効にしたい場合。デーモン再起動が必要                                       |
| `sbx settings set env.rememberHostCommands true` | 信頼する環境定義のホストコマンドを初回承認後に記憶したい場合。コマンド変更時には再承認が必要              |

設定以外では、0.53.0 の `sbx df` / `sbx df --verbose` でローカルの容量内訳を確認できます。
画像貼り付け (`clipboard.imagePaste true`) も維持し、すべての設定後にデーモンを一度再起動します。
`sandbox:sbx-settings` は何度実行しても同じ値になります。上記は「0.53.0 で使える候補」であり、すべてが
0.53.0 で初めて追加された設定という意味ではありません。

> [!NOTE]
> Windows(WSL2) では `sbx` を導入していません。microVM は Windows ホスト側の
> Hypervisor Platform を使うため、WSL2 の中からは利用できません。

Docker ID でサインインします。

```bash
sbx login
```

初回実行時に既定の network policy を聞かれます。AI API・npm・pip・GitHub・レジストリが
許可される `Balanced` を選んでおくのが無難です。プロンプトを出さずに設定する場合:

```bash
sbx policy set-default balanced
```

GitHub トークンの取得元は `sbxenv.yaml` の `secrets.github` に定義しています。ホストの `gh` から解決され、
送信時にホスト側プロキシが注入するので、**生トークンはエージェントから読めません**。

sandbox には `~/.config/gh` をマウントしません。`gh` が OS のキーチェーンを使えない環境だと
`hosts.yml` にトークンが平文で保存され、read-only マウントでもエージェントから読めてしまうためです。
sandbox 内の `gh` と git の GitHub 認証はこの secret 経由で通ります。

```bash
sbx secret ls
```

secret と共通 network policy は環境ファイルと kit から sandbox 作成時に反映します。
skills の取り込み・通知用 SSH 鍵の生成は `sandbox:setup`、
画像貼り付けなどのホスト設定は独立した `sandbox:sbx-settings` で準備します。

```bash
mise run sandbox:setup
```

### コミット署名用の SSH 鍵を ssh-agent に登録する（Mac で一度だけ）

sandbox 内のコミットは、ホストの ssh-agent を forwarding して SSH 署名します
（[詳細](#ホストの-git-設定とコミット署名)）。`sbx-agent` は署名用の鍵を自動で読み込みます。
読み込みや sandbox 内での試験署名に失敗した場合は、復旧手順を表示して起動を中止します。
署名は自動で無効化しません。先に鍵を読み込む場合は、次を一度だけ実行してください。

```bash
ssh-add --apple-use-keychain ~/.ssh/id_ed25519
ssh-add -L   # 公開鍵が 1 行出れば OK
```

- 再起動で agent が空になっても、`sbx-agent` が起動時に署名用の鍵を自動で agent に読み込み直します
  （パスフレーズ無しの鍵はそのまま、パスフレーズ付きの鍵は `--apple-use-keychain` で Keychain に
  保存したパスフレーズを使います）。手で `ssh-add` し直す必要はありません。
- 署名に使うのは常に `~/.ssh/id_ed25519`（`SBX_AGENT_SIGNING_KEY` で変更可）です。agent に他の鍵が
  先に入っていても、GitHub に登録済みの同じ鍵で署名するので、再起動のたびに Unverified になって
  `gh ssh-key add` し直すことはありません。
- このあと `sbx-agent` を起動し直し、sandbox 内での試験署名が成功すれば agent が起動します。
- 署名を GitHub で **Verified** にするには、同じ公開鍵（`ssh-add -L` の出力）を
  GitHub の [SSH and GPG keys](https://github.com/settings/keys) に **Signing key** として
  登録してください。Authentication key とは別の枠なので、認証用に登録済みでも改めて追加が必要です。
  `gh` からなら次の通りです（登録するのは `.pub` の公開鍵で、秘密鍵は渡しません）。

```bash
# signing key の登録には admin:ssh_signing_key scope が要る（初回だけブラウザで認可）
gh auth refresh -h github.com -s admin:ssh_signing_key
gh ssh-key add ~/.ssh/id_ed25519.pub --type signing --title "sbx signing ($(hostname -s))"
gh ssh-key list   # TYPE が signing の行があれば OK
```

> [!NOTE]
> GitHub の secret は sandbox ごとに登録されます。取得元や kit の設定を変えた場合は
> `sbx-agent <agent> --new` で作り直してください。sbx のホスト設定は `sandbox:sbx-settings`、追加通信許可も kit に記載し、sandbox を再作成して反映します。

### ドキュメントサイトの許可

共通の許可ドメインは `config/sbx/kits/common/common.yaml` の
`com.docker.sandbox/network-policy@1` capability の `config.runtime.allow` に宣言しています。変更後は sandbox を作り直します。
追加許可は `config/sbx/kits/work3/common/common.yaml.example` を同じディレクトリの
`common.yaml` にコピーし、`config.runtime.allow` に記載します。実ファイルは gitignore 対象です。
`sbx-agent` が標準の `config/sbx/sbxenv.yaml` を使う場合、このファイルがあれば追加 kit として読み込みます。
work3 という名前は用途の区別で、適用先の sandbox を限定しません。
このファイルや親ディレクトリを sandbox に書き込み共有すると、その sandbox から後続の標準 sandbox の通信許可も変更できます。
`--writable-dotfiles` に限らず、`config/sbx/kits/work3/common` だけを共有する場合も同じです。
設定元を変更させない sandbox には、このファイルと親ディレクトリを read-only で共有してください。ホスト側の snapshot は設定元への書き込みを防ぎません。
信頼済み agent で利用し、API/MCP の credential・role は read-only または必要最小限の権限にします。接続先の許可だけでは API 操作は制限されません。
コピー・編集後は sandbox 内だけのデータ・未 push の作業・必要な認証情報を退避し、作業を終えてから再作成します。
作成引数が記録済みなら `mise run sandbox:recreate <sandbox-name>` を使います。記録がなければ元の `sbx-agent` の引数に `--new` を付けます。
`sbx-agent` はホスト側のコピーを `work3-network/work3-network.yaml` として読み込み、共通 kit の descriptor 名との衝突を避けます。
独自の `--env-file` を使う場合は、雛形を Git リポジトリ外のホスト管理ディレクトリに
`work3-network/work3-network.yaml` としてコピーし、その環境ファイルの `kits` に `work3-network` ディレクトリの絶対パスを明示してください。
独自 kit の配置先はこのリポジトリの gitignore では保護されません。sandbox には書き込み共有しないでください。
一時的な許可は `sbx policy allow network <host>`、特定の sandbox だけの許可は `mise run sandbox:network-allow`、未許可通信の確認は
`sbx policy approval ls` を使います。

## 基本操作

```bash
# ── ライフサイクル ─────────────────────────────────────────────
sbx create --name=my-sbx claude .    # 作成のみ（アタッチしない）
sbx run --name=my-sbx claude .       # 作成してアタッチ
sbx run --name=my-sbx                # 既存 sandbox に再アタッチ（agent は spec から解決）
sbx run --name=my-sbx --branch=fix-bug # branch mode（専用 worktree で作業させる）
sbx run --name=my-sbx -- --continue  # `--` 以降は agent へ pass-through
sbx run --rm claude                  # セッション終了時に sandbox を削除
sbx run -d --name=my-sbx claude .    # バックグラウンド常駐（ポート公開したまま使う）
sbx ls                               # 一覧
sbx inspect my-sbx                   # mount・リソース・ポートを確認
sbx stop my-sbx                      # 停止（インストール済みパッケージは保持）
sbx rm my-sbx                        # 削除（VM と .sbx/ 配下の worktree も消える）
sbx prune                            # 使っていない sandbox をまとめて削除

# ── シェル・デバッグ ───────────────────────────────────────────
sbx exec -it my-sbx bash             # sandbox 内でシェルを開く（ホスト側の端末から）
sbx exec my-sbx bash -c "cmd"        # 単発コマンド（-d / --detach は非対応）
sbx cp ./a.json my-sbx:/path/        # ファイル転送

# ── ポートフォワード ───────────────────────────────────────────
sbx ports my-sbx --publish 8080:8000
sbx ports my-sbx                     # 現在の公開ポート一覧
sbx ports my-sbx --unpublish 8080:8000

# ── network policy ─────────────────────────────────────────────
sbx policy ls
sbx policy log my-sbx                # 何がブロックされたかを確認
sbx policy allow network "*.npmjs.org,*.pypi.org"

# ── 認証情報 / skills / MCP ────────────────────────────────────
sbx skills import --force            # ホストの skills を共有 store へ取り込む（確認を飛ばす）
sbx mcp add <name> --url <url>       # MCP サーバを gateway 経由で共有

# ── TUI ────────────────────────────────────────────────────────
sbx                                  # ダッシュボード（c:作成 / Enter:アタッチ / x:シェル / r:削除）
```

追加 workspace は `sbx run <agent> <primary> <extra>...` の形で渡します。
`:ro` を付けると read-only になり、単一ファイルも指定できます。

```bash
sbx run --name=my-sbx claude ~/dev/app ~/dev/libs:ro ~/.config/git/config:ro
```

## このリポジトリでの使い方

### `sbx-agent` ラッパー

`local/bin/sbx-agent`（適用後: `~/.local/bin/sbx-agent`）が **sbx 呼び出しの単一実装**です。
ccmanager のプリセットと `multi-worktree dev` の両方がこれを経由します。

```bash
sbx-agent claude                              # カレントディレクトリを workspace に起動
sbx-agent codex -- resume --yolo              # agent に引数を pass-through
sbx-agent claude --config-dir ~/.claude-work3 --name-prefix w3
sbx-agent claude --branch=auto                # branch mode
sbx-agent claude --rm                         # セッション終了時に削除
sbx-agent claude --skills=off                 # 共有 skills を渡さない
sbx-agent claude --publish 7842:7842          # ポート公開
sbx-agent claude --mount ~/dev/libs:ro        # 追加 workspace
sbx-agent --help
```

やっていること:

1. sandbox 名を `<repo>-[<prefix>-]<branch>-<agent>` から生成する
   （hostname 相当なので英数字とハイフンに正規化し、63 文字に切り詰める）
2. 同名の sandbox が無ければ `sbx env create` で作成する。このとき
   `~/.aws/config:ro` /
   `~/.agents:ro` / `~/.config/nvim:ro` / `~/.ssh/known_hosts:ro` / `~/.claude.json:ro` /
   `~/.local/share/agent-lessons`（`.git` を含めて書き込み可）、`~/Documents/obsidian`（存在する場合、ホストと同じ絶対パスへ書き込み可）と agent の設定ディレクトリを追加 workspace として渡す（`devcontainer.json` の `mounts` に対応）。
   これにより sandbox 内でも `mise run lessons:sync` で同期できる（旧名 `agent-lessons-sync` も利用可）。設定共有は次回の `sbx-agent` アタッチ時に初期化するため、既存 sandbox もツールが導入済みなら再ビルド・再作成は不要。週次収集の pull / ブランチ作成 / commit / push もできる。
   再作成やホスト同期の前に共有 clone を確認し、未共有なら sandbox を消さず `lessons-record` の移行手順で `inbox/` を上書きせずホストへ移す。ホストの同期だけでは未共有の観察は取り込まれない。
   ホストの clone を直接共有するため、Git 設定や hooks の変更もホストへ反映される。
   `.git/hooks` や `.git/config`（`core.hooksPath` / `core.fsmonitor` / `core.sshCommand` など）の変更は、
   後続のホスト側 Git 操作（SessionStart の pull や `lessons:sync`）でコード実行につながる。
   この共有 clone はホストでのコード実行を許容できる信頼済み agent に限って使い、sandbox をホスト実行の信頼境界の内側として扱う。
   Git 設定は `~/.config/git` ディレクトリ全体を read-only で mount する。ファイル単位では
   checkout や設定再生成による inode の置換に追従できず、`Stale file handle` になるため。
   ホスト側のファイル変更は再起動なしで参照でき、`allowed_signers` や `config.*.secret` も共有される。
   symlink の参照先を読むため、dotfiles リポジトリの mount も維持する。
   `--no-config` はこれらの自動 mount と Git 設定注入を止めるが、明示的な `--mount` / `SBX_AGENT_MOUNTS` は残る。
   既存 sandbox の mount/env は変わらないため、共有をやめる場合は必要なデータを保存して `--new --no-config` で再作成する。
   マウントは作成時にしか付かないため、変更したマウント（個別 Git ファイルからディレクトリへの変更を含む）を既存の sandbox に反映するには
   `sbx-agent <agent> --new`（`multi-worktree dev ... --new`）で作り直す。
   作成時の呼び出しは `${XDG_STATE_HOME:-~/.local/state}/sbx-agent/<sandbox 名>.sh` に記録され、
   `mise run sandbox:recreate` で選んだ sandbox をまとめて同じ指定で作り直せる。記録を始める前に作った
   sandbox は記録が無いため、元のコマンドに `--new` を付けて一度だけ作り直す必要がある。
   `~/.config/gh` はトークンが平文で入りうるため渡さない（`sbx secret` 経由にする）
3. workspace が linked worktree なら、その common git dir（実体リポジトリの `.git`）も
   追加 workspace として渡す（[後述](#worktree-と-git-metadata-の-mount)）
4. devcontainer の `remoteEnv` 相当のうち、`AI_AGENT` / `TERM` は common kit が設定する。
   `HOST_USER` / `MISE_TRUSTED_CONFIG_PATHS` と agent の設定ディレクトリ
   （`CLAUDE_CONFIG_DIR` / `CODEX_HOME`）は `--env` で渡す
5. 同じく `--env` で `GIT_CONFIG_COUNT` / `GIT_CONFIG_KEY_n` / `GIT_CONFIG_VALUE_n` を渡し、
   ホストの git 設定とコミット署名を設定する（[後述](#ホストの-git-設定とコミット署名)）
6. `sbx run --name <name>` でアタッチする（位置引数で名前を渡す形は sbx 0.47 で deprecated）

agent ごとの設定ディレクトリの対応（`--config-dir` で上書き可）:

| agent   | 設定ディレクトリ | sandbox 内で参照させる環境変数 |
| ------- | ---------------- | ------------------------------ |
| claude  | `~/.claude`      | `CLAUDE_CONFIG_DIR`            |
| codex   | `~/.codex`       | `CODEX_HOME`                   |
| copilot | `~/.copilot`     | （マウントのみ）               |

`SBX_AGENT_MOUNTS` に `,` 区切りでパスを並べると、追加 workspace をまとめて指定できます
（`:` は read-only 指定の `:ro` と衝突するため区切り文字は `,`）。

### `multi-worktree dev`

`multi-worktree dev` の既定バックエンドが Docker Sandboxes です。
task root（全リポジトリの worktree をまとめた親ディレクトリ）が primary workspace になり、
`sbx-agent` に委譲します。

```bash
multi-worktree dev feat/add-auth                      # 既定 agent を sandbox で起動
multi-worktree dev feat/add-auth claude               # agent を指定
multi-worktree dev feat/add-auth codex -- --continue  # agent に引数を pass-through
multi-worktree dev feat/add-auth claude --branch=auto # branch mode
multi-worktree dev feat/add-auth --new                # sandbox を削除して作り直す
multi-worktree dev feat/add-auth --rm                 # 終了時に sandbox を削除
multi-worktree dev feat/add-auth --name=my-sbx        # sandbox 名を明示
multi-worktree dev feat/add-auth --devcontainer ccmanager  # devcontainer backend
```

設定は `~/.config/multi-worktree/config.toml` の `[settings.sandbox]` で行います。

```toml
[settings.sandbox]
# dev サブコマンドの既定バックエンド（"sbx" | "devcontainer"）
backend = "sbx"
# agent 名を省略したときに起動する agent
default_agent = "claude"
# sandbox 名の接頭辞（sandbox 名は <prefix>-<task>-<agent>）
name_prefix = "mw"
# 共有 skills store の扱い（off | readonly | readwrite）
skills = "readonly"
# sandbox template の OCI 参照（空なら sbx-agent の既定 = agent ごとの sbx-agent:<agent>）
# 設定すると全 agent で同じ template になるため、agent と FLAVOR が合わないと kit が適用されず、作成失敗またはログインを求められる
# template = "sbx-agent:claude"
# リソース上限
# cpus = "4"
# memory = "8g"
# 公開ポート（host:sandbox）
# publish_ports = ["7842:7842"]
# task root に加えてマウントする workspace（sbx-agent の既定分は書かなくてよい）
extra_workspaces = []
```

`backend = "devcontainer"` にすると従来どおり `devcontainer up` / `devcontainer exec` が既定になります。

### ccmanager

`config/ccmanager/config.json` の `commandPresets` に、通常 preset と 1:1 対応する
sandbox preset を用意しています。claude は account ごとに別 sandbox になります
（env は作成時に固定されるため、`--name-prefix` で branch 名の前に account の識別子
（`a1` / `a2` / `w3` / `w32`）を入れて名前を分けています）。

| preset id      | 起動内容                                                                                      |
| -------------- | --------------------------------------------------------------------------------------------- |
| `sbx`          | `sbx-agent claude --claude-account account1 --name-prefix a1`（`~/.claude`）                  |
| `sbx-account2` | `sbx-agent claude --config-dir ~/.claude-account2 --claude-account account2 --name-prefix a2` |
| `sbx-work3`    | `sbx-agent claude --config-dir ~/.claude-work3 --claude-account work3 --name-prefix w3`       |
| `sbx-work3-2`  | `sbx-agent claude --config-dir ~/.claude-work3-2 --claude-account work3-2 --name-prefix w32`  |
| `sbx-codex`    | `sbx-agent codex -- resume --yolo`                                                            |
| `sbx-copilot`  | `sbx-agent copilot -- --resume --yolo`                                                        |

実際の preset は上の表のコマンドを直接 `command` に書くのではなく、
`command: "zsh"` + `args: ["-c", "exec sbx-agent … -- \"$@\"", "sbx-agent"]` の形にしています。
理由は2つあり、どちらも省略できません。

- **PATH**: ccmanager は親プロセスの環境でそのまま `command` を exec するため、GUI から
  起動した ccmanager では `~/.local/bin` が PATH に無く `sbx-agent` が見つからない。
  `zsh` は `-c`（非ログイン・非対話）でも `~/.zshenv` を読むので、そこで組み立てている
  PATH（`~/.local/bin`・mise shims）がそのまま効く。
- **引数の転送**: ccmanager は起動時に入力した初期プロンプトを preset の `args` の後ろへ
  足す（`detectionStrategy` ごとに渡し方が違い、`claude`/`codex` は最終引数、
  `github-copilot` は `-i <prompt>`。pin している ccmanager 4.1.25 の
  `dist/utils/presetPrompt.js` の `preparePresetLaunch` で確認）。`zsh -c 'cmd' …` の
  第1引数は `$0` になるため、ダミーの `$0`（`"sbx-agent"`）を置いて以降を `"$@"` で
  受け、`--` の後ろに転送している。これが無いとプロンプトが `$0` に吸われて消える。
  なお `--teammate-mode in-process` の自動注入は `command` が `claude` そのものの
  ときだけなので（同 4.1.25 の `dist/utils/commandArgs.js` の `injectTeammateMode`）、
  `zsh` 経由のこれらの preset には付かない（`sh` 経由の既存 preset「Claude account2」
  「Claude Work3」も同様）。

### Claude サブスクを account ごとに固定する kit（実験的）

ccmanager の Claude Docker Sandbox preset は `--claude-account` を使います。
**設定ディレクトリと sandbox 名を分けるだけでは OAuth アカウントは分かれません。**
標準 Claude agent の `/login` はホスト側の共通認証を更新します。
このため専用の v3 workload kit [`config/sbx/kits/claude-subscription/claude-subscription.yaml`](../config/sbx/kits/claude-subscription/claude-subscription.yaml)
を使用し、sandbox 固有の secret を `Authorization: Bearer` として送ります。
API キーの登録インターフェースを使いますが、登録するのは `claude setup-token` の
サブスク用 token です。API キー課金への切り替えを意図したものではありません。

これは [公式 issue #144 の回避策](https://github.com/docker/sbx-releases/issues/144#issuecomment-6372651627)
に基づきます。報告された動作環境は sbx v0.45.1、global anthropic secret なしです。sbx 0.53.0 では scoped secret の優先により、共通 OAuth と併用します。
このリポジトリでは実 sbx による認証検証は未実施です。更新後の sbx での互換性や
サブスクの全機能を保証するものではありません。まず専用の検証 sandbox で確認してください。

#### 1. sandbox:setup でまとめて設定する

`--yes` を付けてホストの対話端末で実行します（Python 3、Claude CLI、yq が必要です）。

```bash
mise run sandbox:setup --yes
```

`--yes` を付けない場合は確認を出さず、1 の setup-token と 4・5 の sandbox 作成/再作成をすべてスキップします
（ホスト準備と 3 の binding だけを行う）。lefthook の `post-checkout` / `post-merge` は、dotfiles の apply に続けて
この `--yes` なしの `sandbox:setup` を実行します（macOS 以外、sbx を実行できない環境、`AI_AGENT` 設定時は skip）。

skills・SSH 鍵などのホスト準備に続けて、以下を順に処理します。

1. account1 → account2 → work3 → work3-2 の `claude setup-token` を実行し、token を保存する。
   実行直前にアカウントごとに y/n を確認し、`n` または Enter はスキップする。
   ブラウザでのログイン・アカウント選択は手動。
2. 共通の anthropic 認証は保持する。Sandbox 固有の setup-token を使うため、OAuth 用の共通認証と併用できる。
3. `~/.config/sbx/credentials.yaml` に `anthropic` / `apiKey` / `api.anthropic.com` の binding を追加する。
   既存の service・認証方式・domain を保持し、変更前に `.bak`（重複時は連番）へバックアップする。
   この設定により、通常は ccmanager 起動時の kit 承認が不要になる。
4. 対象 workspace とコマンドを表示し、account ごとに sandbox 作成/再作成の y/n を確認する。
   **既存 sandbox がある場合は削除するため、sandbox 内だけの必要なデータを保存し、関連セッションを終了してから `y` を選ぶ。**
   token 未登録の account はスキップする。Claude template がなければ、ビルドの y/n を確認する。
5. `sbx-agent --setup-only --new` で作成・初期化と初回の組織 ID 取得まで行う。
   Claude の TUI は開かず、次の account の確認へ進む。終了後は ccmanager の preset から起動する。

sandbox の準備は表示された workspace だけが対象です。他の repository の sandbox は変更しません。
Claude の設定だけ再実行する場合や、workspace を明示する場合は次を使います。

```bash
mise run sandbox:claude-setup --yes
mise run sandbox:claude-setup --yes --workspace /path/to/project
mise run sandbox:claude-setup --yes account1 --workspace /path/to/project
```

#### 2. token 登録だけをやり直す

token 更新だけなら sandbox の再作成は不要です。次のタスクで登録後、対象 Claude を終了して
ccmanager の preset から再起動すると sandbox 固有 secret を上書きします。

```bash
# 全 account を順に確認
mise run sandbox:claude-token
# account ごとの更新
mise run sandbox:claude-token account1
mise run sandbox:claude-token account2
mise run sandbox:claude-token work3
mise run sandbox:claude-token work3-2
```

| アカウント | 使用する設定         | 自動保存先                                            |
| ---------- | -------------------- | ----------------------------------------------------- |
| account1   | `~/.claude`          | `~/.local/state/sbx-agent-credentials/account1.token` |
| account2   | `~/.claude-account2` | `~/.local/state/sbx-agent-credentials/account2.token` |
| work3      | `~/.claude-work3`    | `~/.local/state/sbx-agent-credentials/work3.token`    |
| work3-2    | `~/.claude-work3-2`  | `~/.local/state/sbx-agent-credentials/work3-2.token`  |

成功時だけ token を権限 600 で保存します。失敗・中断・出力から一意に抽出できない場合は
既存ファイルを置き換えません。CLI の token 出力は端末にも表示されますが、ログファイルは作りません。
保存先は dotfiles 管理・sandbox mount・バックアップ・同期対象に含めないでください。
token はホスト上では平文ですが、sandbox 内には sentinel だけが渡ります。

#### 3. secret の削除と運用上の注意

binding の追加は `sandbox:setup` に含まれます。共通 OAuth 認証は保持します。不要な secret を手動で
削除する場合は次のタスクを使います。`--force` を付けない場合は sbx の確認に従います。

```bash
# 共通 anthropic 認証のみ削除（他の sandbox にも影響）
mise run sandbox:secret-rm anthropic
# 検証用 sandbox の認証だけ削除
mise run sandbox:secret-rm anthropic --sandbox subscription-account1-check
mise run sandbox:secret-rm anthropic --sandbox subscription-account2-check
mise run sandbox:secret-rm anthropic --sandbox subscription-work3-check
```

setup-token 用 sandbox 内で `/login` は使わず、通常の OAuth ログインは専用 preset で行ってください。
共通 OAuth の存在を理由にアカウント別 preset が停止することはありません。`sbx login` の Docker 認証切れや OS キーチェーンのロックは
ホストで解消してください。service・認証方式・domain を追加した場合は対応する binding の再設定が必要です。

専用 kit は親 image の `/home/agent/.claude/settings.json` の `apiKeyHelper` を削除し、
ホストの共有設定は編集しません。`--config-dir` の `settings.json` に認証を上書きする env や
`apiKeyHelper` があると停止します。プロジェクト設定や CLI 引数でも認証を上書きしないでください。
`--no-config` は併用できず、token 保存先を含むディレクトリを workspace / mount に指定すると停止します。

初回セットアップ後は、一度 ccmanager から起動して認証入力なしで会話できることを確認してください。

##### ホストの Claude と併用する場合

ホストで直接起動した Claude では、通常どおり `/login` を使えます。
避けるのは、この専用 kit を使う **sandbox 内**での `/login` です。

| 起動場所                             | `/login` の扱い                                                     |
| ------------------------------------ | ------------------------------------------------------------------- |
| ホストの Claude / account 別ラッパー | 使用可能。選択した設定先に対応する通常の Claude 認証を更新する      |
| 専用 kit の sandbox 内               | 使用しない。sbx の共通 anthropic 認証を再作成・更新する可能性がある |

ホストでは設定先を明示して起動します。起動後に `/login` を実行し、ブラウザでも対応するアカウントを選んでください。

```bash
# account1
CLAUDE_CONFIG_DIR="$HOME/.claude" claude
# account2
CLAUDE_CONFIG_DIR="$HOME/.claude-account2" claude
# work3
CLAUDE_CONFIG_DIR="$HOME/.claude-work3" claude
```

`claude-account2` などのラッパーが同じ `CLAUDE_CONFIG_DIR` を指定するなら、そのコマンドも使えます。
ホストでの `/login` は、保存済みの `account1.token` などや sbx の sandbox 固有 secret を自動更新しません。
sandbox 用 token を更新する場合は、別途対応するタスクを実行し、対象セッションを終了して preset から再起動します。

```bash
mise run sandbox:claude-token account1
mise run sandbox:claude-token account2
mise run sandbox:claude-token work3
```

ホストの通常ログインと sandbox 用 token は別管理です。ホストのログインに伴って共有設定のメール情報が
変わっても、sandbox の statusline は取得済み組織 ID から名前を判定するため、そのメールを認証先として表示しません。

#### 4. 実際の認証先と statusline の表示を確認する

この方式では `/status` や Claude への「アカウントを教えて」という質問から、プロキシが使う
メールアドレスを確定できません。`oauthAccount.emailAddress` はローカル設定に残る情報で、
`setup-token` と sandbox 専用 secret の更新には連動しません。

ラッパーは起動時に `SBX_CLAUDE_ACCOUNT` を渡します。statusline はこの環境で古いメールを
表示せず、初回の推論応答から取得した組織 ID を登録済みの対応表で名前に変換し、`account1 org: account1` のように表示します。
先頭は選択した preset、`org:` の後ろは取得した組織 ID に対応する account1 / account2 / work3 / work3-2 です。
例えば account1 の preset で account2 の組織が観測された場合は `account1 org: account2` となります。
未登録の組織 ID は `org: 不明` と表示し、preset 名から認証先を推測しません。
組織 ID が取れない場合は `account1 [sbx: 組織ID未取得]` と表示します。通常のホスト起動は従来の
メール表示のままです。反映には Claude を終了して preset から起動し直してください。

`sbx-agent` はアカウントごと・token ごとに初回だけ、sandbox 経由で `max_tokens=1` の
推論リクエストを１回送り、組織 ID を取得します。少量の利用枠を消費し、認証方式によっては課金されます。
本物の token や生成内容は出力しません。

結果はホストの `~/.local/state/sbx-agent-credentials/organizations/<account>.json` に保存します。
statusline は起動時に渡された保存値だけを読み、ネットワーク通信は行いません。
同じ token では別 sandbox・再起動でも再取得しません。token が変わった場合は古い ID を使わず、
新しい token の初回だけ取得します。取得失敗・ヘッダー未返却時も試行を記録し、自動再試行しません。
同時起動はアカウントごとのロックで二重取得を防ぎます。

ホストで保存値を確認するには次を実行します。すでに取得を試みた token では追加リクエストを送りません。

```bash
mise run sandbox:claude-auth-check dotfiles-a1-main-claude
mise run sandbox:claude-auth-check dotfiles-a2-main-claude
mise run sandbox:claude-auth-check dotfiles-w3-main-claude
```

モデル非対応や一時エラーを解消して、明示的に再取得する場合だけ `--refresh` を指定します。
この場合は追加で１回リクエストを送ります。実行後は Claude を終了して preset から再起動すると表示に反映されます。

```bash
mise run sandbox:claude-auth-check dotfiles-a1-main-claude --refresh
```

`HTTP: 200` は、その sandbox の通信経路で推論の認証が成功したことを示します。
`anthropic-organization-id` が返れば、利用予定の組織 ID と照合します。
未返却の場合や、複数アカウントが同じ組織の場合はこれだけで本人を区別できません。
メールアドレスや契約プランはこのコマンドから取得できません。
使用モデルにアクセスできない場合は `--refresh --model <利用可能なモデルID>` を付けてください。
この ID は初回の観測結果です。後から外部で sbx secret を変更した場合は追跡しないため、
認証設定はラッパー経由で更新してください。メールアドレスとの対応を手元で控えれば識別に使えますが、
同じ組織に所属するメールアドレス同士は区別できません。

個人の認証先を確実に合わせるには、`mise run sandbox:claude-token <account>` のブラウザ認証で
目的のアカウントを選び、その token を保存して再起動します。併せてアカウント側の利用記録を照合します。
`sbx secret ls` は保存先の確認であって、token が属する個人の確認ではありません。

`setup-token` は通常の `/login` と同等の全機能ではなく、managed settings の 401 や
`/usage` などの制約が報告されています。認証失敗時に `/login` で直そうとせず、
kit・binding・token・sbx バージョンを確認してください。

## ccmanager での開発の段取り

### 最初の 1 回だけ（ホスト側のセットアップ）

```bash
mise install                     # sbx を導入
sbx login                        # Docker ID でサインイン
mise run sandbox:sbx-settings    # 初回の sbx ホスト設定（setup とは独立）
mise run sandbox:setup --yes     # skills / 通知用 SSH 鍵 / Claude 認証（--yes で setup-token と sandbox 作成を y/n で確認する）
ssh-add --apple-use-keychain ~/.ssh/id_ed25519  # コミット署名用の鍵を ssh-agent / Keychain へ
gh auth refresh -h github.com -s admin:ssh_signing_key  # signing key 登録用の scope を追加
gh ssh-key add ~/.ssh/id_ed25519.pub --type signing --title "sbx signing ($(hostname -s))"  # GitHub に Signing key として登録
mise run sandbox:build-template  # devcontainer と同じツールチェイン入りの template
mise run sandbox:mcp-add             # config/sbx/mcp*.yml の MCP をホストの sbx mcp へ登録
```

> [!NOTE]
> `sandbox:setup` の `sbx skills import` は **`--force`** を付けています。付けないと skill ごとに
> `Overwrite "<skill>"? [y/N]` を聞かれ、skill の数だけ y + Enter を打つことになります
> （プロンプトは sbx 自身の行入力なので、1 文字で受け付けるようにはできません）。
> ホストの `~/.claude/skills` 等が正で共有 store はその派生物、かつ sandbox は store を既定で
> read-only でマウントする（`sbx-agent` の `--skills` 既定が `readonly`）ため、上書きして
> 揃えるのが期待する動作になります。1 つずつ確認したいときは `--force` 無しで、
> 何が入れ替わるか見るだけなら `sbx skills import --dry-run` を手で流してください。

Codex のユーザー共通 skills は、ホストの `~/.agents/skills` を read-only で渡し、
sandbox 内の `~/.agents/skills` から参照する。既存の sandbox 側ディレクトリは上書きしない。
既存 sandbox に変更を反映するには `mise run sandbox:build-template codex` で template を再ビルドし、
`sandbox:recreate` または `sbx-agent codex --new` で作り直してから、新しい Codex セッションを開始する。
初期化スクリプトは template に含まれるため、再アタッチだけでは更新されない。新規作成時の `--no-config` はホスト設定の自動 mount を止めるが、明示的な `--mount` / `SBX_AGENT_MOUNTS` と既存 sandbox の mount は変わらない。共有を解除するには必要なデータを保存し、対象を明示的な mount からも外して `--new --no-config` で再作成する。

> [!IMPORTANT]
> sbx は共有 store（`--skills=off` 以外）を sandbox 内の `/home/agent/.claude/skills` にマウントしますが、
> `sbx-agent claude` は `CLAUDE_CONFIG_DIR` をホストの設定ディレクトリ（既定 `~/.claude`）に
> 向けるため、**Claude Code が実際に読むのは `$CLAUDE_CONFIG_DIR/skills`（ホストの実体）**です。
> `--config-dir ~/.claude-account2` のように skills 等を `../.claude/skills` への symlink で
> 共有しているディレクトリを使う場合、`sbx-agent` はリンク先（`~/.claude/skills` など）も
> 同じパスへマウントします（対象は `claude-share-config --list-entries` が返す共有 entry のみ）。基本は**書き込み可**ですが、
> リンクを辿った先が dotfiles リポジトリ内のものは既定で read-only です。`settings.json` はファイルへの symlink で、
> sbx はこれを直接マウントできない（`workspace path exists but is not a directory` で作成に失敗する）ため、
> 代わりにリンク先のあるディレクトリ（`~/.claude`）を **read-only** で足して、symlink の連鎖ごと解決させます。
> そのため account2 / work3 の sandbox からはメインの `~/.claude`（会話履歴など）も読めます。
> statusline は `$CLAUDE_CONFIG_DIR/statusline.sh` が無ければ、隣の `.claude/statusline.sh` を使います。
> これが無いと sandbox 内でリンク切れになり、crit などの skill が見つかりません。マウントは作成時に決まるため、
> 既存の sandbox に反映するには `--new` で作り直してください。

> [!WARNING]
> `sbx-agent codex` では、`~/.codex/config.toml` の実体があるディレクトリ（dotfiles リポジトリの
> `codex/`）を**書き込み可で**重ねてマウントします。codex は「このディレクトリを信頼するか」の答えを
> `config.toml` に保存するため、read-only のままだと `failed to persist config.toml` で起動できません
> （一時ファイル + rename で書くのでファイル単体ではなくディレクトリが要ります）。
> ホストと同じく信頼設定は dotfiles 側に残りますが、sandbox 内の agent が `config.toml` /
> `hooks.json` を書き換えると、次にホストで codex を起動したときにその hooks や MCP の起動コマンドが
> 実行されます。sandbox の外に影響し得る経路なので、変更は `git diff codex/` で確認してください。

secret の取得元と共通 network policy は `sbxenv.yaml` と kit に宣言しています。
`sandbox:setup` は SSH 鍵・skills・Claude の binding をまとめて準備するタスクです（`--yes` で setup-token と sandbox の作成/再作成を y/n で確認する）。

ホストの sshd 側（`authorized_keys` 登録・リモートログイン・通知の表示許可）は
devcontainer と共通なので、[docs/devcontainer.md](./devcontainer.md) を一度だけ済ませてください。

sandbox で使う MCP は `config/sbx/mcp*.yml` から `mise run sandbox:mcp-add` で登録します。
`sbx-agent` は既定では読み込まないので、使うものだけ指定するか後から足します（[MCP の扱い](#mcp-の扱い)）。

### タスクごと

```bash
# 1. worktree を一括作成（全リポジトリに同じブランチの worktree ＋ task 設定を作る）
multi-worktree create feat/add-auth

# 2. task root へ移動
multi-worktree cd feat/add-auth

# 3. ccmanager を起動して preset を選ぶ
ccmc
```

ccmanager の preset 一覧で `Claude account1 (Docker Sandbox)` などの sandbox preset を選ぶと、
`sbx-agent` が次を自動でやってから agent にアタッチします。

1. sandbox 名を `<repo>-[<prefix>-]<branch>-<agent>` から決める（claude の preset は `a1` / `a2` / `w3` / `w32` が prefix。既にあれば再利用）
2. 環境定義と kit を読み、sandbox ごとの secret と network policy を用意する
3. ツールチェイン入り template を環境ファイルへ指定して `sbx env create`
   - ホストの git / aws / nvim 設定（read-only）・agent-lessons と agent 設定ディレクトリをマウント
     （gh のトークンファイルは渡さず `sbx secret` 経由にする）
   - 各 worktree の common git dir をマウント
   - git 設定・コミット署名を runtime overlay、`AI_AGENT` などを common kit で設定
   - crit / plannotator のポートを公開（host port は自動採番）
   - `--static-mcp` で登録済み MCP を読み込む（既定は読み込まない）
4. sandbox 内で初期化（nvim / agent-lessons の symlink と Basic Memory の登録 / `mac-host` SSH config / crit）
5. `sbx run` でアタッチ

`multi-worktree dev` から直接起動することもできます。

```bash
multi-worktree dev feat/add-auth              # 既定 agent
multi-worktree dev feat/add-auth codex        # agent 指定
multi-worktree dev feat/add-auth --rm         # 終了時に sandbox を削除
multi-worktree dev feat/add-auth --devcontainer ccmanager  # devcontainer backend
```

### セッション中

| やりたいこと                      | コマンド（ホスト側の別端末から）                  |
| --------------------------------- | ------------------------------------------------- |
| sandbox 内でシェルを開く          | `sbx exec -it <sandbox> zsh`                      |
| lint を回す                       | `sbx exec <sandbox> bash -lc 'mise run lint:all'` |
| 公開ポートを確認（crit の UI 等） | `sbx ports <sandbox>`                             |
| 通信がブロックされた原因を見る    | `sbx policy log <sandbox>`                        |
| 一覧・リソースを見る              | `sbx` （TUI）/ `sbx ls` / `sbx inspect <sandbox>` |

### 片付け

```bash
multi-worktree remove feat/add-auth   # worktree を一括削除
sbx rm <sandbox-name>                 # sandbox（VM・インストール済みパッケージ・生成物）を削除
sbx prune                             # 使っていない sandbox をまとめて削除
```

`sbx stop` はインストール済みパッケージを保ったまま止めるだけなので、
翌日また同じタスクを続けるなら `stop` のままにしておくと起動が速くなります。

### ディスクを空ける（image layer の prune）

まずどこを食っているか見ます。ディスクは **ホストの Docker**（template をビルドする側）と
**sbx の image store / sandbox 本体** の 2 箇所に分かれて増えます。

```bash
mise run sandbox:disk
```

回収は `sandbox:prune` です。**既定は dry-run**（何が消えるか出すだけ）で、`--yes` を付けて
初めて実行します。

```bash
mise run sandbox:prune                          # 何が消えるか出すだけ
mise run sandbox:prune --yes                    # 停止済み sandbox + ホストの dangling image
mise run sandbox:prune --yes --template         # + ホストの template image
mise run sandbox:prune --yes --build-cache      # + build cache（cache mount は残す）
mise run sandbox:prune --yes --build-cache-all  # + build cache（cache mount も消す）
mise run sandbox:prune --yes --all              # --template + --build-cache
```

dry-run では消える候補を実際に列挙します（`sbx prune --dry-run`・`docker image ls`・
`docker buildx du`）。実行時にどれかの削除が失敗した場合は、残りを続けたうえで
**最後に非ゼロで終了**します。

素のコマンドは次の 6 つです。何がどこを空けるかが段ごとに違うので、効果とコストを
分けて把握しておくと選びやすくなります。

| コマンド                                                | 空く場所                                 | コスト                                                                                                    |
| ------------------------------------------------------- | ---------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `sbx prune`                                             | 停止済み sandbox（VM ごと）              | なし。**動いている sandbox は対象外**なので習慣的に打てる（`--dry-run` で事前確認、`--force` で確認省略） |
| `sbx template rm <tag>`                                 | sbx 側の template image                  | その template からの `sbx create` ができなくなる（`mise run sandbox:build-template` で作り直す）          |
| `docker image prune`                                    | ホストの dangling layer                  | なし（タグの付いていない層だけ）                                                                          |
| `docker image rm sbx-agent:<agent>`                     | ホストの template image（数 GB）         | 次回ビルドで layer cache が効かなくなる。**mise の再ダウンロードは起きない**（下記）                      |
| `docker builder prune --filter "type!=exec.cachemount"` | ホストの build cache（cache mount 以外） | なし。**mise の cache mount を残す**ので次回も再ダウンロードは起きない                                    |
| `docker builder prune`                                  | ホストの build cache（全部）             | **次回の `sandbox:build-template` が初回と同じフルインストールになる**（下記）                            |

> [!NOTE]
> `docker image rm sbx-agent:<agent>` と `docker builder prune` の違いが効きます。
> `Dockerfile.sandbox` は mise のインストール済みツールを
> `RUN --mount=type=cache,id=sandbox-mise-cache` で持っており、これは **image ではなく
> BuildKit の build cache 側**にあります。つまり image を消しても再ダウンロードは起きず、
> 素の `docker builder prune` を打つと全ツールを取り直すことになります。
>
> それを避けるのが `--filter "type!=exec.cachemount"` です。buildx の filter には `type` が
> あり、cache mount は `exec.cachemount` に当たります（buildx の docs がこの filter を
> そのまま例示しています）。`sandbox:prune --build-cache` はこの filter 付きで、
> `--build-cache-all` が filter 無しの全消しです。
> 容量だけ抑えたいなら `docker builder prune --max-used-space 10GB` のように上限を
> 決める手もあります（全消しではなくキャップ）。
>
> なお docker 29 系では `docker builder prune` は `docker buildx prune` そのもので、
> その `-a`/`--all` は「全未使用 cache」ではなく **internal/frontend image を含める**
> という意味なので、cache mount を残す目的には使えません。

> [!TIP]
> ホストの `sbx-agent:<agent>` は、`sbx template load` した時点で **sbx 側の image store に
> コピー済み**です。`sandbox:build-template` は load 後にホスト側を消しますが、手でビルドした
> ものや旧名の `sbx-agent:local` が残っていれば `--template` で落とせます（sandbox は動き続けます）。

sandbox の中で作った image を空けたいときは、sandbox 内で普通に `docker` を打ちます
（sandbox ごとに専用の docker daemon を持っているため、ホストには影響しません）。

```bash
sbx exec <sandbox-name> docker system prune -af
```

## ファイルシステムとパスの関係

### 編集は双方向・即時にホストへ反映される

既定の **direct mode** は container の bind mount と同じ理解で合っています。
filesystem passthrough でホストのディレクトリを直接見せているので、
sandbox 内の編集は**コピーや同期を介さず即座にホストへ反映**されます（逆方向も同じ）。
エージェントが編集している最中にホスト側のエディタで開けば、そのまま変更が見えます。

反映されないのは次の 3 つです。

| 場所                                | 実体                                                       |
| ----------------------------------- | ---------------------------------------------------------- |
| workspace として渡していないパス    | sandbox からそもそも見えない                               |
| sandbox 内の `$HOME` や `/` 配下    | VM 内だけに存在し、`sbx rm` で消える                       |
| clone mode（`--clone`）の作業ツリー | VM 内の別クローン。fetch / push するまでホストに出てこない |

### パスはホストと同じ絶対パスになる

ここが devcontainer との一番大きな違いです。

|            | devcontainer                                                           | Docker Sandboxes                               |
| ---------- | ---------------------------------------------------------------------- | ---------------------------------------------- |
| マウント先 | `devcontainer.json` の `target` で任意に指定（`/workspaces/...` など） | **ホストと同じ絶対パスに固定**（変更できない） |
| `$HOME`    | `/home/vscode`                                                         | `/home/agent`                                  |

devcontainer では `target` でパスが変わるため、linked worktree の `.git` file や common git dir 側の
`worktrees/<name>/gitdir` が**絶対パス**で相手を指していることが問題になり、
「workspace と common git dir をホストと同じ絶対パスに mount する」という工夫が必要でした
（[docs/devcontainer.md](./devcontainer.md) の「workspace と Git metadata の mount 範囲」）。

sandbox では**その工夫が標準動作**です。パスがずれないので、

- エラーメッセージやスタックトレースのパスがホストでそのまま開ける
- `.git` file の `gitdir:` も、common git dir 側の `gitdir` も、両方同じパスで解決する
- `direnv` / `mise` の信頼パスや設定ファイル内の絶対パスもそのまま通る

ただし **`$HOME` は別物**なので、`~/.config/...` や `~/.claude` を前提にしているものは
そのままでは解決しません。`sbx-agent` はここを 2 通りで埋めています。

| 対象                       | 方法                                                                                  |
| -------------------------- | ------------------------------------------------------------------------------------- |
| git 設定                   | `GIT_CONFIG_COUNT` / `KEY` / `VALUE` でホストのパスを直接指定                         |
| agent 設定（claude/codex） | `CLAUDE_CONFIG_DIR` / `CODEX_HOME` にホストのパスを設定                               |
| nvim                       | `~/.config/nvim` → ホストのパスへ symlink（nvim は XDG パスしか見ないため）           |
| agent-lessons              | `~/.local/share/agent-lessons` → ホストのパスへ symlink（skill が固定パスで読むため） |
| agent-lessons-context      | `~/.local/bin/agent-lessons-context` → dotfiles の実体へ symlink（hook が呼ぶため）   |

### git 操作で残る注意点は 1 つだけ

パスが一致するので devcontainer で必要だった考慮はほぼ消えますが、
**linked worktree の common git dir を追加 workspace として渡す**必要は残ります
（task root だけ渡すと `.git` pointer file の指す先が見えない）。
`sbx-agent` と `multi-worktree dev` が自動で渡します。詳細は
[worktree と Git metadata の mount](#worktree-と-git-metadata-の-mount) を参照してください。

### ホスト設定は symlink なので dotfiles リポジトリも渡す

mise の `[dotfiles]` は `~/.config` / `~/.claude` / `~/.codex` を **`symlink-each`** で配置します
（`mise.toml` の `[dotfiles."~/.config"]` を参照）。つまり `~/.config/nvim/init.lua` などは
実ファイルではなく **dotfiles リポジトリを指す symlink** です。

sbx はホストと同じ絶対パスにマウントするため、`~/.config/nvim` だけを渡すと
sandbox 内では symlink のリンク先（リポジトリのパス）が存在せず、**全部リンク切れ**になります。

そこで `sbx-agent` は 既定で **dotfiles リポジトリ自体も read-only で追加 workspace に渡します**。

`--writable-dotfiles` は検出した dotfiles checkout を読み書き可能でマウントします。T3 の共有 SBX で使います。
この指定では、ホストが参照する設定・スクリプトや、次回の sandbox 作成で使う標準の `sbxenv.yaml` と kit のコピー元も編集できます。
標準設定の snapshot は今回の作成で参照するファイルをホスト側の state に置きます。
共有範囲には Git の設定とフックも含まれ、その変更により後続のホスト側 Git 操作でコードが実行されることがあります。ホストでのコード実行を許容できる信頼済みエージェントで使ってください。
パスがホストと同じなので、これだけで `~/.config` 配下の symlink がそのまま解決します。

リポジトリの場所は次の順で解決します。

1. 配置済み symlink のリンク先から逆算する。見るのは次の 3 つのパスだけで、
   この順に試して最初に見つかったものを使う
   （symlink でない・リンク先が有効なリポジトリでない場合は次へ進む）
   1. `~/.config/zsh/main.zsh`
   2. `~/.config/git/gitignore`
   3. `~/.claude/settings.json`
2. `DOTFILES_DIR`（既定以外の場所に clone している場合に export する運用）
3. `~/dotfiles`（既定の clone 先）

**1 を最優先にしている**のは、これが「実際にリンク先になっているツリー」を直接示すため
確実だからです。3 つとも有効なリポジトリを示さなかった場合に 2 → 3 の順で
フォールバックします（dotfiles 未適用で symlink が 1 つも無い場合など）。`mise.toml` と `.git` があるだけでは同じ構成の別プロジェクトを
誤認するため、`mise.toml` に `[dotfiles]` の宣言があることも確認します。

どれも外れた場合は warning を出して続行します（ホスト設定が読めない状態になるため、
`DOTFILES_DIR` を export してください）。

追加マウントを省略するのは **workspace がリポジトリ root そのものだったときだけ**です。
サブディレクトリ（`~/dotfiles/config/devcontainer` など）を workspace にした場合は
root が sandbox から見えないため、`~/.config` 配下の symlink を解決するには
リポジトリの追加マウントが必要になります。

> [!NOTE]
> 同じ理由で、Docker の build context も「配置先」ではなく**リポジトリ側**を使います。
> BuildKit はコンテキストの外を指す symlink を辿らないため、`~/.config/devcontainer` を
> context にすると `COPY mise.toml` が `"/mise.toml": not found` で失敗します。
> `mise run sandbox:build-template` はリポジトリの `config/devcontainer` を context にし、
> devcontainer 側は `initialize.sh` が symlink を解決したコピーを作ってそれを context にします
> （[docs/devcontainer.md](./devcontainer.md#symlink-で配置されたホスト設定の扱い) 参照）。

## clone mode（`--clone`）とは

`--clone` を付けると、**sandbox が VM 内に自分用の git clone を作ってそこで作業する**モードになります。

|                             | direct mode（既定）            | clone mode（`--clone`）                       |
| --------------------------- | ------------------------------ | --------------------------------------------- |
| エージェントが編集するもの  | ホストの working tree そのもの | VM 内の別クローン                             |
| ホストへの反映              | 即時                           | fetch / push するまで出てこない               |
| ホスト側リポジトリ          | 読み書き                       | `/run/sandbox/source` に read-only でマウント |
| 生成物（`node_modules` 等） | **ホストに書かれる**           | VM 内だけ                                     |
| 切り替え                    | —                              | 作成時に固定（後から変更するには作り直し）    |

レビュー前に何も手元へ入れたくないときや、同じリポジトリで複数エージェントを並列に走らせたいときに
向いています。ブランチは作成時にホストが checkout している ref に追従するだけで、自動では作られません。

### multi-worktree では使えない

`sbx` は **main worktree 以外から `--clone` を拒否します**。
clone mode はホストのリポジトリを read-only で bind mount してそこから clone しますが、
linked worktree の `.git` は「ファイル」で、中身は common git dir を指す `gitdir:` という
ポインタです。read-only マウントされた worktree ディレクトリだけでは
このポインタの先（実体リポジトリの `.git`）に到達できず、clone 元として使えません。

公式ドキュメントも「clone mode is rejected from inside a Git worktree other than the main one」
と明記しており、`multi-worktree` の task root は linked worktree の集まりなので対象外です。

そのため生成物の置き場所を分ける目的には clone mode を使えず、
次の運用にしています。

## 生成物（`node_modules` 等）の扱い

sandbox では `node_modules` / `.venv` / `target` などの生成物を**分離しません**。
sandbox 内で `npm install` 等をすると、ホストの workspace（worktree）にそのまま Linux 版が書かれます。

devcontainer では `mount-container-only-dirs.sh` でコンテナローカル領域へ bind mount して隠していますが、
sbx の agent は microVM の中でさらにコンテナとして動いており、`sudo` しても root は
`CAP_SYS_ADMIN` を持ちません（`/proc/self/status` の `CapBnd` が Docker 既定の `a80425fb`）。
共有フォルダ上に限らず `/tmp` 同士の `mount --bind` も `permission denied` になるため、
mount による分離は使えません。

代わりにディレクトリ単位で持ち主を分けます。生成物は `.gitignore` 済みなので、
checkout 間で混ざることはありません。

| ディレクトリ                              | 生成物の持ち主 | 用途                                                     |
| ----------------------------------------- | -------------- | -------------------------------------------------------- |
| worktree（`multi-worktree` / ccmanager）  | sandbox        | エージェントの実装・テスト（Linux 版の `node_modules`）  |
| main のチェックアウト（例: `~/dotfiles`） | ホスト         | 動作確認。ブランチを checkout してホストで install・実行 |

- worktree でホストから install やテストをしない（ネイティブモジュールが Linux 版 / macOS 版で
  入れ替わって片方で壊れる）。
- ホストで動作確認したいときは、main のチェックアウトで対象ブランチを checkout してから行う。

## worktree と Git metadata の mount

`multi-worktree` の task root には各リポジトリの **linked worktree** が並びます。linked worktree の
`.git` は file であり、実体リポジトリの common git dir（`<repo>/.git`）を**絶対パス**で参照します。
task root だけを workspace として渡すと、sandbox 内から common git dir が見えず git が壊れます
（公式ドキュメントも
[Host worktree](https://docs.docker.com/ai/sandboxes/workflows/git/) の制限として
「`.git` pointer file を解決できず git が使えない」と明記しています）。

sbx はホストと同じ絶対パスに workspace をマウントするため、common git dir を追加 workspace として
渡せばホスト・sandbox のどちらでも同じパスで git が解決できます。`multi-worktree dev` と `sbx-agent` は
`git rev-parse --path-format=absolute --git-common-dir` でこれを解決して自動で渡します。
devcontainer 側の mount 範囲と同じ考え方で、詳細は
[docs/devcontainer.md](./devcontainer.md) の「workspace と Git metadata の mount 範囲」を参照してください。

- 実体リポジトリの working tree や兄弟ディレクトリは渡さないので、sandbox からは見えません
- relative-paths 形式の worktree（`git worktree add --relative-paths` /
  `worktree.useRelativePaths`）は絶対パス mount では解決できないため、warn を出してスキップします
- `--clone`（clone mode）は **main 以外の worktree からは使えません**。sbx 側が
  「read-only bind mount が worktree の `.git` pointer file を解決できない」として拒否するため、
  multi-worktree の task root では利用できません

## ホストの git 設定とコミット署名

sandbox 内の `$HOME` はホストとは別物なので、`~/.config/git/config` を mount しただけでは
git に読まれません。`sbx-agent` は `GIT_CONFIG_COUNT` / `GIT_CONFIG_KEY_n` / `GIT_CONFIG_VALUE_n`
で以下を注入します（`pushInsteadOf` 以外は devcontainer の `post-create.sh` と同じ内容。
devcontainer は SSH で GitHub に出られるため `pushInsteadOf` の打ち消しは不要）。

| 設定                                    | 目的                                                         |
| --------------------------------------- | ------------------------------------------------------------ |
| `include.path`                          | ホストの `~/.config/git/config`（`user.name` 等）を取り込む  |
| `core.excludesfile`                     | ホストのグローバル gitignore を使う                          |
| `core.attributesfile`                   | ホストのグローバル gitattributes（mergiraf の適用先）を使う  |
| `credential.https://github.com.helper`  | `!gh auth git-credential` で gh の認証を使う                 |
| `url.https://github.com/.insteadOf`     | SSH 形式の remote を HTTPS に書き換える                      |
| `url.https://github.com/.pushInsteadOf` | ホスト設定の push を SSH に寄せる `pushInsteadOf` を打ち消す |
| `gc.worktreePruneExpire`                | 見えていない worktree を git gc が消さないようにする         |

コミット署名は **SSH agent forwarding** を使います。
v3 kit ではホストの `ssh.agentForwardingEnabled=true` に加え、kit に次の利用宣言が必要です。
共通 kit（`config/sbx/kits/common/common.yaml`）で宣言しています。

```yaml
capabilities:
  - type: com.docker.sandbox/ssh-agent@1
    config:
      phase: runtime
```

宣言がないと、ホストに鍵があっても sandbox の `SSH_AUTH_SOCK` と転送ソケットが作られません。
これは [Docker sbx issue #835](https://github.com/docker/sbx-releases/issues/835) でも報告されています。
この修正を反映するには、作業と sandbox 内だけにあるデータを保存してから、修正版の kit で
sandbox を再作成してください。daemon の再起動だけでは kit の宣言は追加されません。

ホストのパスは sandbox 内に存在しないため、鍵ファイルではなく forwarded agent の公開鍵を
`key::<pubkey>` 形式で `user.signingkey` に設定します。

```
gpg.format      = ssh
user.signingkey = key::<~/.ssh/id_ed25519.pub の鍵>
commit.gpgsign  = true
```

署名に使う鍵は `~/.ssh/id_ed25519`（`SBX_AGENT_SIGNING_KEY` で変更可）に固定しています。
`ssh-add -L` の先頭の鍵を使うと、再起動後に agent へ鍵が入る順番が変わったとき（他の SSH 接続で
別の鍵が先に登録された等）に GitHub 未登録の鍵で署名して Unverified になるためです。

署名用の鍵を ssh-agent に登録できない場合は起動を中止します。署名は自動で無効化しません。
指定した鍵の `.pub` が無い場合も停止し、agent の先頭の鍵には切り替えません。
アタッチごとに sandbox 内で agent ユーザーによる試験署名を実行し、成功した
`SSH_AUTH_SOCK` と現在の Git 設定を `sbx run --env` で渡します。
ホスト側の鍵確認だけでは、sandbox 側の relay socket の不在を検出できないためです。

macOS の ssh-agent は再起動のたびに空になり、`~/.ssh/config` の `AddKeysToAgent yes` も
「SSH で鍵を使った時点」でしか登録しません。ホストの git が GPG 署名・HTTPS push だと
SSH 鍵を使う機会が無いため、空のままになりがちです。そこで `sbx-agent` は署名用の鍵が agent に
無いとき、自分で `ssh-add` して読み込みます。パスフレーズ無しの鍵はそのまま読み込めます
（Keychain には何も保存されないので、`--apple-load-keychain` だけでは再起動のたびに空のままでした）。
パスフレーズ付きの鍵は、Keychain に保存済みなら非対話で、未保存なら一度だけ端末でパスフレーズを
聞いて Keychain に保存します。先に手で済ませておく場合は次を実行してください。

```bash
ssh-add --apple-use-keychain ~/.ssh/id_ed25519
ssh-add -L   # 公開鍵が表示されれば OK
```

署名を GitHub で Verified にするには、同じ公開鍵を GitHub に **Signing key** として登録しておく
必要があります（Authentication key とは別枠）。

`ssh-add -L` が `Could not open a connection to your authentication agent` になる場合は
`SSH_AUTH_SOCK` が古い（tmux の古いセッションなど）ので、新しいシェルから実行してください。

### `Couldn't get agent socket` の復旧

PC ごとに forwarding 設定と daemon が保持する socket が異なることがあります。
ホスト側で次を確認してください。

```bash
sbx settings get ssh.agentForwardingEnabled  # true が必要
ssh-add -l                                  # 署名鍵が読み込まれていること
```

forwarding が false なら `sbx settings set ssh.agentForwardingEnabled true` を実行します。
`ssh.agentSocketPath` を設定している場合は、そのパスが現在も有効か確認してください。
設定を変更した場合は `sbx daemon restart` が必要です（他の稼働中 sandbox への影響も確認）。
その後、作業を保存し、ホストで有効な `SSH_AUTH_SOCK` を持つ同じシェルから再接続します。

```bash
sbx stop <sandbox-name>
sbx-agent <agent> --name <sandbox-name>
```

`--new` や sandbox の削除は不要です。ステージ済み変更を保持したまま復旧します。
sandbox 内では `test -S "$SSH_AUTH_SOCK"` と `ssh-add -l` の両方が成功することを確認します。

### 署名の検証（`allowed_signers`）

SSH 署名を `git log --show-signature` などで検証するには `gpg.ssh.allowedSignersFile` が必要です
（無いと `gpg.ssh.allowedSignersFile needs to be configured` になります）。sandbox で作った commit は
SSH 署名なので、ホストで検証するときも同じです。

`sbx-agent` は署名を有効にするとき、次をまとめて行います。

1. ホストの `~/.config/git/allowed_signers` に `<user.email> namespaces="git" <署名用の公開鍵>` を
   冪等に追記する（email は workspace で有効な `user.email`。work 用の `includeIf` も反映される）
2. そのファイルを同じ絶対パスで read-only マウントし、sandbox の `gpg.ssh.allowedSignersFile` に指定する

ホストの `~/.config/git/config`（`templates/git/config.tera`）も同じファイルを
`gpg.ssh.allowedSignersFile` に指定しているので、sandbox の commit をホストでも検証できます。
マウントは作成時に固定されるため、既存の sandbox には `sbx-agent --new` で反映してください。

## ツールチェイン（カスタム template）

### なぜホストのツールが使えないのか

sandbox は **Linux の microVM** です。devcontainer が Linux コンテナだったのと同じで、
**中のツールは Linux バイナリでないと動きません**。ホスト（macOS）に mise で入れたツールは
Darwin/arm64 バイナリなので、仮に `~/.local/share/mise` をマウントしても実行できません。
つまり **devcontainer と同じく、sandbox 用に Linux 版を別途インストールする必要があります**。

workspace としてマウントしたディレクトリは「ファイルが見える」だけで、ホストの PATH や
インストール済みツールは一切引き継がれません。sandbox 内から見えるツールは

1. base image（`docker/sandbox-templates:<variant>`）が持っているもの
2. kit / カスタム template で足したもの
3. エージェントがセッション中に `apt`/`npm` 等で入れたもの（`sbx rm` で消える）

のいずれかです。

### このリポジトリの template

`config/devcontainer/Dockerfile.sandbox` が、**devcontainer と同じ `mise.toml`** を使って
sandbox 用の image をビルドします。**agent ごとに、中身は同じで base image だけが違う template**
（既定では `sbx-agent:claude` / `sbx-agent:codex`。`sbx-agent:copilot` は指定時のみ。下記）を作り、`sbx-agent` が
agent に合ったものを自動で選びます。ccmanager などから agent を切り替える側は何も意識しません。

| agent   | template            | base image（FLAVOR）           |
| ------- | ------------------- | ------------------------------ |
| claude  | `sbx-agent:claude`  | `docker.io/sbx/claude:latest`  |
| codex   | `sbx-agent:codex`   | `docker.io/sbx/codex:latest`   |
| copilot | `sbx-agent:copilot` | `docker.io/sbx/copilot:latest` |

1 つの template を全 agent で使い回せないのは、sbx が template の base（FLAVOR）を記録し、
`sbx create <agent>` がその agent 用の kit（認証の注入・network policy など）を当てるためです。
FLAVOR と agent が合わないと `failed to apply kit to sandbox` で作成に失敗するか、kit が当たらず
agent がログインを求めます（agent を含まない `shell-docker` でも同じ。実機で確認）。
使わない agent はディスクを食うだけなので、作る agent は実行時に fzf で選びます（claude を選択済み。
Tab で切り替え、Enter で確定）。引数か `SBX_TEMPLATE_AGENTS` で指定すると fzf は出ません。
fzf が無い・端末でないときは claude だけを作ります。

```bash
mise run sandbox:build-template                # fzf で選ぶ
mise run sandbox:build-template codex copilot  # 指定した agent だけ
SBX_TEMPLATE_AGENTS="claude codex" mise run sandbox:build-template
```

ビルドしていない agent の preset（ccmanager の codex など）を選んだ場合、その場でビルドはされず
環境の作成が失敗します。`sbx-agent` が `mise run sandbox:build-template <agent>` の手順を表示するので、
ビルドしてから選び直してください（`--no-template` を付ければツールチェイン無しで起動はできます）。

やっていること:

0. build context は **dotfiles リポジトリの `config/devcontainer/`**（配置先の
   `~/.config/devcontainer` ではない）。配置先が実体ファイルでない場合、BuildKit は
   コンテキスト外を指す symlink を辿らず `COPY` が "not found" で失敗するため
1. `FROM docker.io/sbx/${VARIANT}:latest`（上の表。非 root の `agent` ユーザーを含む公開 v3 workload）。
   Docker 起動のラベルは公開 workload から継承します。旧 `-docker` タグは使用しません。
   Docker の利用可否は選択した公開イメージに依存するため、作成後に `docker info` で確認してください
2. mise を `/usr/local/bin` に入れ、`config/devcontainer/mise.toml` を `/mise/config.toml` へ COPY
3. `sandbox:tools:install-image` で devcontainer と同じ8ツール（Claude Code、Codex、gh、jq、Python、Node.js、T3、CodeRabbit） を入れる
   （対象一覧とログは [devcontainer のツール導入](./devcontainer.md#ツールの導入タイミングとビルドキャッシュ) 参照）。
   BuildKit の cache mount で差分ビルドし、利用可能な場合は `GH_TOKEN` を build secret で渡す。
   未認証の場合はトークン無しで続行するため、GitHub API のレート制限を受けることがある。
   残りは `sbx-agent` の起動・再アタッチ時に、同じ全ツール定義から非同期導入する
4. `tasks/` / `lint/` / `scripts/` / `lefthook-local.yml` を **devcontainer と同じ
   `~/.config/devcontainer` 配下**（sandbox 内では `/home/agent/.config/devcontainer`）へ COPY。
   こうすると tasks が参照する `${XDG_CONFIG_HOME:-$HOME/.config}/devcontainer/lint/...` が
   パスの書き換え無しでそのまま解決します
5. `scripts/` を PATH の先頭に置き、`crit` ラッパーが mise shim より先に来るようにする
6. ビルドした image を `docker image save` → `sbx template load` で sbx の image store へ入れる
   （sbx の Docker daemon はホストの image store を共有しないため、tar 経由で渡す必要があります）。
   load 後はホスト側の image を消します（agent の数だけ数 GB ずつ増えるため。mise の
   インストール済みツールは cache mount に残るので、次回のビルドも差分だけで済みます）

**Claude Code / Codex は image に、Copilot は非同期で導入します**。バージョンはすべて
`config/devcontainer/mise.toml` で管理します。base image 自体の agent は継承されますが、
mise の shim が base image の `~/.local/bin` より前にあるため、導入後は mise 側が使われます。
特定のツールを外したいときは `--build-arg DISABLE_TOOLS=<tool>,...` で除外できます。
この除外は image 内に保持され、起動後の非同期導入でも適用されます。

非同期導入の前に `/mise/cache` の書き込めない項目を確認し、既存 image に残る root 所有の
キャッシュを `sudo -n chown` で実行ユーザーへ戻します。修復に失敗した場合はログに残し、
導入を中断します。新しい image では cache mount 外の初期化後にも所有権を戻します。

Mergiraf の取得先 `codeberg.org` は共通 kit で許可しています。既存 sandbox で
`Approval required for codeberg.org:443` が出る場合は、ホストで
`sbx policy allow network codeberg.org` を実行してから、sandbox 内で
`mise -C /mise run --skip-tools sandbox:tools:install-async` を実行すると再試行できます。

`sbx-agent` は **agent に合わせて `sbx-agent:<agent>` を template として渡します**。別名を使う場合は
`--template` か `SBX_AGENT_TEMPLATE`（全 agent に同じ template が効くので FLAVOR に注意）、
`--no-template` で sbx の既定 template に戻せます
（優先順位は `--no-template` > `--template` > `SBX_AGENT_TEMPLATE` > 既定）。

template を渡すときは **`--pull missing` を付けます**。`sbx create` の `--pull` は
**既定が `always`** なので（`sbx create --help`。sbx 0.47.0 で確認）、付けないと
`sbx-agent:claude` のようなローカルにしか無い template をレジストリから引こうとします。
`never` ではなく `missing` なのは、`SBX_AGENT_TEMPLATE` にレジストリ上の参照を指定した場合に
取得できなくなるのを避けるためです（ローカルに有れば引きません）。

`Dockerfile.sandbox` や `config/devcontainer/mise.toml` のツール・mise 設定を変えたら **template を再ビルドし、sandbox を作り直す**必要があります。

通常の `sbx-agent` は、マウント済みのホスト dotfiles を使い、`~/.config/devcontainer` を
`config/devcontainer` への symlink に切り替えます。image のコピーは `.config/devcontainer.image` に退避します。
`scripts/`、`lint/`、`lefthook-local.yml` など既存ファイルの変更は、そのまま sandbox に届きます。
`tasks/*.toml` と `config/mise/tasks/lessons.toml` も `/mise/tasks` からホストのソースを参照するため、
タスク本体の編集に再ビルド・再作成は不要です。タスクファイルの追加・削除は次回のアタッチ時に反映します。
`mise run lessons:sync` の本体も mise task に集約し、ホスト・sandbox で同じ定義を使います。

共有するのは配置済み symlink が指すホストの dotfiles checkout です。PR の worktree を編集しただけでは
ホストの checkout は変わりません。共有への初回切り替えはホストのソースを更新してから `sbx-agent` で再アタッチします。
既存 sandbox にその checkout がマウントされていない場合は、ホストで
`sbx mount <sandbox名> ~/dotfiles:ro` を実行してから再アタッチしてください（checkout が別の場所ならその絶対パスを使います）。
設定共有を無効にして作成した sandbox（`--no-config` や dotfiles が見つからない場合）は、image 内のコピーを使います。
これは sbx の実行時設定の共有で、ツールのインストール先 `/mise/data` や `/mise/config.toml` はホストと共有しません。

## ホスト連携（mac-host への SSH 経路）

devcontainer と同じ `mac-host` という SSH host 名でホストの sshd へ接続します。
通知・`host-tmux`・plannotator の reverse tunnel・crit の再レビュー通知はすべてこの経路を使います。

devcontainer との違いは 2 点です。

1. **ホストは `localhost` ではなく `host.docker.internal`。** sandbox の `localhost` は VM 自身を指します。
2. **network policy で明示的に許可が必要。** sandbox プロキシは `host.docker.internal` を
   `localhost` に書き換えて転送するため、許可ルールは `localhost:<port>` の形で書きます。

`localhost:22` は `kits/common/common.yaml` が sandbox 作成時に許可します。

鍵は devcontainer と同じ専用鍵（`~/.ssh/id_docker_devcontainer`）を read-only でマウントします。
個人鍵は渡しません（コミット署名は別途 ssh-agent forwarding を使います）。
鍵の生成とホストの `authorized_keys` への登録、リモートログインの有効化は devcontainer と
共通の手順です（[docs/devcontainer.md](./devcontainer.md) 参照）。`mise run sandbox:setup` が
`initialize.sh` を流用して鍵を用意します。

### sbx から Yab を使う

ホストの Yab を操作するため、**sbx 内への公式 CLI のインストールは不要**です。
ホストでは Yab の **Settings → Developers** で CLI をインストールし、
**Let agents use Yab** を有効にしてください。ホストの `yab status --json` と
`yab guide setup` で状態・設定方法を確認できます。Yab のエージェントへタスクを委譲する場合は、
Yab 側の AI plan の接続も必要です。`exec` / MCP で直接操作する場合は別の AI run を起動しません。

sbx からは次の 2 経路を使えます。

- **CLI**: template の PATH 上の `yab` ラッパーが `mac-host` への SSH で
  ホストの `~/.local/bin/yab` を実行します。上記の SSH 鍵・リモートログインと
  `localhost:22` の許可が必要です。`--no-host-bridge` で作成した環境では利用できません。
- **MCP**: `config/sbx/mcp.yml` の `yab-browser` はホストの
  `/Applications/yab.app/Contents/MacOS/yab mcp` を stdio で起動します。
  `mise run sandbox:mcp-add` で登録し、`mise run sandbox:mcp-load` で対象 sandbox に読み込みます。
  このタスクは既存の MCP を全て unload して選択したものだけを load し直すため、
  `yab-browser` と使い続ける MCP を全て選択してください。
  作成時には `sbx-agent <agent> --static-mcp yab-browser` でも指定できます。CLI の SSH 経路とは独立しています。

CLI ラッパーも公式 CLI と同じ `yab` 名で使え、`yab mcp` の stdio も SSH 経由で通ります。
`yab exec -f FILE.js` や添付・ダウンロード先などの**パスはホスト側で解釈**されるので、
sandbox にしかない JS は `yab exec - < FILE.js` で渡してください。
ホストで実行されるため、`--access full` はホストのファイル・ターミナルへのアクセスになります。
サインイン・承認が必要な場合はホストの Yab で対応します。

このラッパーは通常、ホスト共有の `config/devcontainer/scripts/` から利用します。
既存の sbx は、ホストの dotfiles checkout がマウント済みなら、ソース更新後に `sbx-agent` で再アタッチすると共有へ切り替わります。
未マウントなら、先にホストで `sbx mount <sandbox名> ~/dotfiles:ro` を実行してください（別の checkout はその絶対パスを使います）。
ツールチェイン導入済みの sandbox なら、ラッパーの追加・更新に template 再ビルドや sandbox 再作成は不要です。
Yab はホストのローカル socket を利用するので、socket の mount や Yab 用の TCP ポート公開・追加の network allow は不要です。
調査時の Yab CLI は 0.51.0 です。Yab の setup が配置する `yab-browser` skill を共有 skills store 経由で
sbx にも渡すには、ホストで `sbx skills import` を実行し、上記と同じ退避をしてから sandbox を再作成してください。
`--skills=off` で作成した sandbox は共有 store を mount しません。`sandbox:recreate` は元の作成指定を再利用するため、
元の起動指定を `--skills=readonly` などに変更して作成し直してください。

### 初期化の流れ

`sbx-agent` が sandbox 作成後と再アタッチ時に
`sbx exec` で `scripts/sandbox-post-create.sh` を実行します
（`sbx exec -d` は 0.45.0 で非対応になったので前景で実行します）。

| 処理                          | 内容                                                                                         |
| ----------------------------- | -------------------------------------------------------------------------------------------- |
| `~/.config/ssh/config` の生成 | `mac-host` → `host.docker.internal`。鍵は 600 でコピーしてから使う                           |
| `~/.crit.config.json` の生成  | `no_open` / `agent_cmd`（devcontainer と同じ内容）                                           |
| `~/.crit-host-port` の記録    | `SBX_CRIT_HOST_PORT` が数字なら記録し、空や `-` なら古い記録を削除する                       |
| `~/.tsuzuri-host-port` の記録 | `SBX_TSUZURI_HOST_PORT` を同じ扱いで記録する（pr-tsuzuri skill が使う）                      |
| NO_PROXY にローカル宛てを追加 | `/etc/sandbox-persistent.sh` に `0.0.0.0` / `localhost` / `127.0.0.1` / `::1` を足す（下記） |
| `~/.claude.json` のコピー     | ホストの `~/.claude.json` をマウント元からコピー                                             |

> [!NOTE]
> sbx は `HTTP(S)_PROXY` を sandbox のプロキシに向けますが、既定の `NO_PROXY` には `0.0.0.0` が
> 入っていません。crit は `CRIT_HOST=0.0.0.0` で待ち受け、client も `0.0.0.0:7842` へ接続するため、
> そのままだと接続がプロキシ経由になって `Approval required…` が返り、crit が起動に失敗します。
> plannotator など sandbox 内のローカルサーバーへの接続も同じ問題を踏みうるので、初期化スクリプトが
> `/etc/sandbox-persistent.sh` にループバック系をまとめて足します（bash / zsh の両方が読む）。
> `crit` ラッパーと `plannotator-browser` も実行時に同じ値を足すので、二重に効きます。
> 通常はホスト共有のスクリプトを使うため、ホストのソース更新後に `sbx-agent` で再アタッチすれば反映されます。

> [!NOTE]
> `gh stack`（[github/gh-stack](https://github.com/github/gh-stack)）は、devcontainer と sandbox では
> `gh actions-lock` とともに **非同期導入後にローカル extension として登録します**
> （`sandbox:tools:install` の `gh extension install .`）。導入が終わるまでは使えません。
> gh 2.102 以降、`stack` は「公式 extension を入れてください」と表示して exit 1 するだけの
> 組み込みコマンドで、extension が入っていればそちらが優先されます（同名の alias は
> `already a gh command or extension` で作れません）。
>
> - バージョンは `config/devcontainer/mise.toml` で固定し、Renovate が追従します。
>   extension は mise の shim を参照します。host では `gh-stack` / `gh-actions-lock` を直接実行します。
> - 入り先は `~/.local/share/gh/extensions` で `~/.config/gh` とは別です。devcontainer で
>   `~/.config/gh` を read-only mount していても、sandbox で mount していなくても導入後のものが見えます。
> - 更新は他のツールと同じく template の再ビルド（`mise run sandbox:build-template` → `sbx-agent --new`、
>   devcontainer は rebuild）です。

crit（7842）、plannotator（19433）、tsuzuri の閲覧アプリ（8770）の **host port は既定で sbx が IPv4 ループバックに自動採番します**。
新規作成時は環境定義の `ports` で `host` を省略します。作成後と再アタッチ時は `sbx ports <sandbox>` を確認し、
数字の host port がないものを `sbx ports <sandbox> --publish <sandbox-port>` で再公開します。
crit の割り当てが反映されるまで短時間再試行し、crit と tsuzuri の取得できた数字を sandbox に渡します。
取得できない場合はホストで `sbx ports <sandbox>` を確認してください。

既存 sandbox の port 記録は、更新したホスト側の `sbx-agent` で再アタッチすると更新されます。
`sandbox-post-create.sh` と `crit` ラッパーも通常はホストのソースを参照し、更新に template の再ビルドは不要です。

ホスト連携が不要な場合は `sbx-agent claude --no-host-bridge` のように agent 名を指定して無効化できます。

## devcontainer との機能対応表

凡例: ✅ 再現済み / ⚠️ 部分的・要設定 / ❌ 未実現

### initializeCommand（`initialize.sh`）

| devcontainer でやっていたこと    | sandbox                                                                                                                                                                       |
| -------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| mount source の事前作成          | ✅ `mise run sandbox:setup` が同じ `initialize.sh` を流用する                                                                                                                 |
| 通知用 SSH 鍵の生成              | ✅ 同上（`~/.ssh/id_docker_devcontainer` を read-only でマウントして使う）                                                                                                    |
| 署名用 SSH 鍵の生成・`.pub` 同期 | ⚠️ sandbox の署名には不要（ssh-agent forwarding を使う）。ただし `sandbox:setup` が流用する `initialize.sh` は devcontainer 用の署名鍵も生成し、GitHub への登録手順を表示する |

### Dockerfile / features

| devcontainer でやっていたこと                                    | sandbox                                                                                                                         |
| ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| docker-in-docker feature                                         | ✅ 標準で sandbox 専用 docker daemon を持つ                                                                                     |
| DinD データを `${devcontainerId}` スコープの named volume に分離 | ✅ 不要。sandbox ごとに独立（`sbx rm` で消える）                                                                                |
| mise + 各種ツール（lint 群 / 言語処理系 / crit / plannotator）   | ✅ `Dockerfile.sandbox` が同じ `mise.toml` で入れる                                                                             |
| mise cache mount によるリビルド高速化                            | ✅ 同じ BuildKit cache mount 方式                                                                                               |
| `crit` ラッパーを mise shim より前の PATH に置く                 | ✅ `ENV PATH=~/.config/devcontainer/scripts:/mise/data/shims:$PATH`                                                             |
| `tasks/` / `lint/` を `~/.config/devcontainer` 配下に置く        | ✅ 通常はホストのソースを参照（設定共有なしでは image の COPY）                                                                 |
| claude / codex / copilot の CLI                                  | ✅ mise で入れる（base image には claude しか無いため。バージョンは `config/devcontainer/mise.toml`）                           |
| nvim（設定をホストと共有）                                       | ✅ `aqua:neovim/neovim` を同じ `mise.toml` に追加し、`~/.config/nvim` を `:ro` で渡して symlink（lockfile は state dir に置く） |
| 公開 workload の Linux + zsh を既定シェルに                      | ✅ `usermod --shell /usr/bin/zsh agent`。`/etc/zsh/zshenv` から `/etc/sandbox-persistent.sh` も読む                             |

### mounts

| devcontainer の mount                                          | sandbox                                                                                                                                       |
| -------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `~/.config/git/config`                                         | ✅ `~/.config/git:ro` のディレクトリ mount 経由で、`include.path` で取り込む                                                                  |
| `~/.config/git/gitignore`                                      | ✅ `~/.config/git:ro` のディレクトリ mount 経由で、`core.excludesfile` に設定                                                                 |
| `~/.config/git/attributes`                                     | ✅ `~/.config/git:ro` のディレクトリ mount 経由で、`core.attributesfile` に設定                                                               |
| `~/.config/gh`                                                 | ⚠️ **マウントしない**（`hosts.yml` にトークンが平文で入りうるため）。`sbxenv.yaml` の `secrets.github`（`gh auth token`）でプロキシが注入する |
| `~/.aws/config`                                                | ✅ `:ro`                                                                                                                                      |
| `~/.agents`                                                    | ✅ `:ro`                                                                                                                                      |
| `~/.ssh/known_hosts`                                           | ✅ `:ro`                                                                                                                                      |
| 通知用 SSH 鍵                                                  | ✅ `:ro`（sandbox 内で 600 にコピーして使う）                                                                                                 |
| `~/.claude.json`                                               | ✅ `:ro` で渡し、post-create でコピー                                                                                                         |
| `~/.claude` / `~/.codex` / `~/.copilot`                        | ✅ agent ごとに rw で渡す                                                                                                                     |
| `~/.claude-account2` / `~/.claude-work3` / `~/.claude-work3-2` | ✅ `--config-dir` で切り替え（preset ごとに別 sandbox）                                                                                       |
| workspace をホストと同じ絶対パスに mount                       | ✅ sbx の標準動作                                                                                                                             |
| common git dir（実体リポジトリの `.git`）                      | ✅ 追加 workspace として自動で渡す                                                                                                            |
| `~/.config/devcontainer`（設定ツリー）                         | ✅ マウント済みホスト dotfiles への symlink（image の COPY は初期値）                                                                         |
| `~/.config/mise`                                               | ⚠️ 既定では渡していない（`extra_workspaces` で追加可）                                                                                        |
| `~/.coderabbit`                                                | マウントしない。sandbox 内でブラウザーログインし、ホストの認証情報は共有しない                                                                |
| `~/.claude/settings.json` だけ read-only                       | ❌ ディレクトリ全体を rw で渡している                                                                                                         |

### remoteEnv / ポート

| devcontainer                                                                                                    | sandbox                                                                 |
| --------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| `AI_AGENT` / `TERM`                                                                                             | ✅ `kits/common/common.yaml` の `args.*.env`                            |
| `HOST_USER` / `MISE_TRUSTED_CONFIG_PATHS`                                                                       | ✅ `--env` で渡す                                                       |
| `CRIT_HOST` / `CRIT_PORT` / `CRIT_ALLOW_UNAUTHENTICATED_NETWORK` / `CRIT_NO_UPDATE_CHECK`                       | ✅ `--env` で渡す                                                       |
| `PLANNOTATOR_REMOTE` / `PLANNOTATOR_PORT` / `PLANNOTATOR_BROWSER` / `PLANNOTATOR_UPDATE_CHECK` / `NO_ANON_PING` | ✅ `--env` で渡す                                                       |
| `GH_TOKEN`（build secret + remoteEnv）                                                                          | ✅ `sbxenv.yaml` の `secrets.github`（`gh auth token`）で代替           |
| `appPort: 127.0.0.1::7842`（host port 自動採番 + `~/.crit-host-port` 記録）                                     | ✅ `host` 省略で自動採番し、再アタッチ時は必要に応じて `--publish 7842` |

### postCreateCommand（`post-create.sh`）

| devcontainer でやっていたこと                                                                     | sandbox                                                                                 |
| ------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `include.path` / `core.excludesfile` / credential helper / `insteadOf` / `gc.worktreePruneExpire` | ✅ `GIT_CONFIG_*` で注入                                                                |
| 各リポジトリへの `lefthook-local.yml` 配置と `lefthook install`                                   | ❌ sbx では自動配置・インストールしない                                                 |
| `~/.claude.json` のコピー                                                                         | ✅ 同上                                                                                 |
| `~/.crit.config.json` の生成                                                                      | ✅ 同上                                                                                 |
| コミット署名（専用鍵 + `allowed_signers`）                                                        | ✅ ssh-agent forwarding で署名し、ホストの `allowed_signers` をマウントして検証もできる |
| `~/.claude-account2` / `-work3` への symlink 共有                                                 | ⚠️ 不要。`CLAUDE_CONFIG_DIR` がホストのディレクトリを直接指すため共有される             |
| `mount-container-only-dirs.sh`（`node_modules` / `.venv` / `target` の分離）                      | ❌ 使わない（mount できないため。worktree は sandbox 用と割り切る）                     |

### postStartCommand（`post-start.sh`）

| devcontainer でやっていたこと    | sandbox                                                                        |
| -------------------------------- | ------------------------------------------------------------------------------ |
| `mise trust`                     | ✅ 不要。`MISE_TRUSTED_CONFIG_PATHS=/mise:<workspace>` で代替                  |
| `mac-host` への SSH config 生成  | ✅ `sandbox-post-create.sh` で生成                                             |
| crit の host port 取得・記録     | ✅ 公開後に `sbx ports` を再確認し、数字の port を `SBX_CRIT_HOST_PORT` で渡す |
| crit の host port をホストへ通知 | ⚠️ 記録はするが mac-host への通知は省略（`sbx ports` で確認できるため）        |

### コンテナ内でできていたこと

| できていたこと                                       | sandbox                                                                                   |
| ---------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| `docker compose` で DB 等を建てる                    | ✅ sandbox 専用 docker daemon で可能                                                      |
| `mise run lint:*` / `fix:*`                          | ✅ template に mise + tasks + lint 設定が入っている                                       |
| lefthook の pre-commit lint 一式                     | ❌ sbx では自動インストールしない                                                         |
| 共有 skills（`~/.claude/skills`）                    | ✅ `sbx skills import` + `--skills=readonly`                                              |
| ホスト macOS への通知（SSH → `macos-notify-cli`）    | ✅ `mac-host` 経由（`localhost:22` は `kits/common` が許可）                              |
| `host-tmux`（ホスト tmux pane の参照）               | ✅ 同じスクリプトが PATH にあり、`mac-host` 経由で動く                                    |
| `yab`（ホスト Yab の操作）                           | ✅ 同じ SSH ラッパーが PATH にあり、`mac-host` 経由で動く（[詳細](#sbx-から-yab-を使う)） |
| crit のレビュー UI                                   | ✅ crit 本体 + ラッパー + ポート公開 + host port 記録が揃っている                         |
| plannotator の SSH reverse tunnel                    | ✅ `PLANNOTATOR_*` と `ensure-plannotator-tunnel` が揃っている                            |
| MCP（ホストで認証済みのものを使う）                  | ✅ `sbx mcp` + `--static-mcp`（[詳細](#mcp-の扱い)）                                      |
| 生成物（`node_modules` / `.venv`）をホストに書かない | ❌ worktree に書かれる（[運用で分ける](#生成物node_modules-等の扱い)）                    |

### 残っている差分

| 項目                                   | 状況                                                                             |
| -------------------------------------- | -------------------------------------------------------------------------------- |
| `~/.claude/settings.json` の read-only | devcontainer は settings.json だけ ro で重ね mount していたが、sandbox は全体 rw |
| `~/.config/mise`                       | 既定では渡していない（必要なら `extra_workspaces`）                              |

### まとめ

ツールチェイン・ホスト連携・MCP の対応状況は上表のとおりです。
主な差分は生成物の分離、`~/.claude/settings.json` の read-only 化、
`~/.config/mise` を既定では共有せず必要時に `extra_workspaces` へ追加すること、
および sbx で lefthook を自動配置・インストールしないことです。
隔離・認証情報・コミット署名については devcontainer より安全な作りになっています。

## MCP の扱い

sandbox では **MCP サーバへの接続をホスト側（`sbx mcp` の gateway）に寄せます**。
sandbox 内の Claude Code は自身の MCP 設定にある stdio サーバを読まず、ホストに登録したサーバを
gateway 経由で使います（Codex には同じ制限を入れていません。下記）。

| 経路                                                  | MCP サーバが動く場所 | sandbox での扱い                                                  |
| ----------------------------------------------------- | -------------------- | ----------------------------------------------------------------- |
| `sbx mcp add --url`（リモート）                       | リモート             | ✅ 使う。gateway がホストから接続する（認証情報はホストに留まる） |
| `sbx mcp add --command`（stdio）                      | **ホスト**           | ✅ 使う。agent は gateway 経由でのみ接続する                      |
| エージェント自身の MCP 設定（`~/.claude.json` / APM） | sandbox 内の VM      | ❌ 読み込ませない（下記）                                         |

### エージェント自身の MCP 設定を止める

sandbox は `~/.claude` や `~/.claude.json` をホストと共有するため、そのままだとホスト向けに
`claude mcp add` したサーバ（`npx mcp-remote https://mcp.notion.com/mcp` など）が sandbox 内でも
起動し、network policy でブロックされたり、OAuth の認可が VM 内で完結せずに失敗したりします。

そこで template（`Dockerfile.sandbox`）に Claude Code の managed settings の drop-in
（`/etc/claude-code/managed-settings.d/50-mcp.json`、中身は `config/devcontainer/claude/mcp-policy.sandbox.json`）
を置いています。

```json
{
  "allowManagedMcpServersOnly": true,
  "allowedMcpServers": [{ "serverUrl": "*://*/*" }]
}
```

- 許可リストに `serverUrl` しか無いため、**stdio サーバ（`npx` / `uvx` で起動するもの）はすべて読み込まれません**。
  gateway は URL で登録されるので影響を受けません。
- remote（HTTP / SSE）サーバは許可リストで許可されますが、宛先は network policy で別途止まります。
- managed settings なので `~/.claude/settings.json` などの共有設定では上書きできず、ホスト側の
  `~/.claude.json` も書き換えません（ホストでは今まで通り全サーバが使えます）。
- この制限は Claude Code だけです。Codex などは自身の設定（`~/.codex/config.toml` など）に MCP サーバが
  あれば sandbox 内でも起動します（このリポジトリでは APM から MCP を登録しないので、手で追加しない限り空です）。
- 反映には template の再ビルド（`mise run sandbox:build-template`）と sandbox の作り直しが必要です。
  sandbox 内で `claude mcp list` を実行し、gateway 以外が出ないことを確認してください。

### 登録するサーバの管理

MCP サーバの定義とバージョンは `config/sbx/mcp.yml` で管理します。書式は APM の
`apm.yml` の `dependencies.mcp` と同じで、すべて self-defined（`registry: false`、起動方法を自分で書く形式）で書きます。
ホストの agent には登録しません（`apm install` は `--only apm`。[docs/apm.md](./apm.md#mcp-サーバ)）。

```yaml
dependencies:
  mcp:
    - name: notion
      registry: false
      transport: http
      url: https://mcp.notion.com/mcp
    - name: chrome-devtools
      registry: false
      transport: stdio
      command: npx
      args:
        [
          "-y",
          "chrome-devtools-mcp@1.17.0",
          "--browser-url=http://localhost:9222",
          "--idle-timeout=30m",
        ]
```

- stdio サーバはパッケージを `args` の `<package>@<version>` で固定します。Renovate が `npx` は npm、
  `uvx` は PyPI の新しいバージョンで更新します（`command` の直後に `args` を書いたものが対象）。
- work3 / private など特定の環境だけで使うサーバは `config/sbx/mcp.<name>.yml` に書きます。
  gitignore 済みなのでコミットされず、Renovate の更新対象にもなりません。雛形は `mcp.work2.yml.example` / `mcp.work3.yml.example` / `mcp.private.yml.example` です。
  同じ name を複数のファイルに書いた場合は、先に読んだ方（`mcp.yml`）を使います。
- 個人のmoomoo口座は `mcp.private.yml.example` を `mcp.private.yml` として保存します。公式HTTP MCPへ `trade:read` のみを要求し、OAuthのログイン・同意は本人が行います。認証情報はファイルに記載しません。登録後も自動でsandboxに読み込まれないため、`--static-mcp moomoo-mcp` または `sbx mcp load moomoo-mcp --sandbox <名前>` を指定します。読み取り専用でも残高・保有・注文履歴へアクセスできるため、信頼できる agent/task の sandbox にだけ読み込み、信頼できないコードや指示を扱う task には読み込まないでください。
  `sbx mcp ls` では既存登録のURLを確認できません。接続先・許可済みスコープが不明な同名登録は読み込まず、本人確認のうえ `sbx mcp rm moomoo-mcp` で削除して雛形から再登録し、OAuth同意画面でも `trade:read` のみを確認します。`sandbox:mcp-add` は、定義記録なしの同名HTTP登録を引き継ぐ場合は記録だけを作り、実登録を更新しません。その後も同じ雛形で再実行するだけでは更新されません。一方、記録済み定義と雛形が異なる場合は削除・再登録します。`sandbox:mcp-auth` は再認証であり、接続先の登録定義を更新しません。

```bash
mise run sandbox:mcp-add     # mcp*.yml を sbx mcp に反映する（OAuth は初回だけブラウザで認可）
```

トークンが切れたら `mise run sandbox:mcp-auth` で認可をやり直します（gateway に登録した MCP は sandbox 内の `/mcp` では mcp-gateway 1 つにまとまり、サーバごとに再認証できません）。
名前を省略すると fzf で選べます。`sandbox:mcp-add` で登録した stdio のサーバ（mcp-remote の datadog など）は対象外で、案内だけ出します。
OAuth を使わない remote サーバ（deepwiki など）や、`sandbox:mcp-add` を通さずに登録した stdio のサーバを選ぶと、失敗として表示します。

`sandbox:mcp-add` は `registry: false` のエントリを次のように `sbx mcp add` の引数へ変換します。

| mcp.yml                         | sbx mcp add                                            |
| ------------------------------- | ------------------------------------------------------ |
| `transport: http` / `sse` + url | `--url <url>`（`headers` は `--header 'Name: value'`） |
| `transport: stdio` + command    | `--command <command> --args <args を , で連結>`        |
| stdio の `env`                  | `--command env --args K=V,...,<command>,<args>` で包む |
| `sbx_options`（独自キー）       | `sbx mcp add` の末尾にそのまま追加（`--dir` など）     |

- registry 参照（`io.github.xxx/yyy` 形式）は解決後のコマンドが manifest に無いため登録しません。
- remote サーバの URL にクエリ（`?toolsets=...` など）を付けると、`sbx mcp add --url` の OAuth 検出が
  「protected resource metadata resource ... does not match requested resource」で失敗します（サーバが返す
  resource はクエリ無しの URL のため）。クエリが必要なサーバは `npx -y mcp-remote@<version> <URL>` を
  stdio として登録し、OAuth は mcp-remote に任せます（クエリ中の `,` は `%2C` にエンコード）。
  例は `mcp.work3.yml.example` の datadog です。
- `sbx_options` は APM の書式に無い独自キーで、`sbx mcp add` 固有のオプションを渡すのに使います。
  例：相対パスの `--project` を使う stdio サーバに `--dir <作業ディレクトリ>`、ホストの
  `127.0.0.1` で動くサーバ（Figma デスクトップなど）に `--skip-ssrf-check`（gateway はホストから接続するため
  ループバックはホストを指しますが、sbx の SSRF チェックで拒否されます）。`sbx mcp add` はシェルを通さないため、
  値の先頭の `~` は `mise run sandbox:mcp-add` が `$HOME` に展開します（`--dir ~/dotfiles` など）。
- `sbx mcp add` の `--args` は `,` 区切りなので、`,` を含む引数・env はエラーにします。
- 登録した定義を `~/.local/state/sbx-mcp/<name>` に記録し、バージョンなどが変わったサーバだけ
  `sbx mcp rm` → `sbx mcp add` で登録し直します。remote サーバも定義（URL / headers）が変わると登録し直すため、
  OAuth の認可をやり直すことがあります。
- この仕組みより前に登録済みだった remote サーバは、登録し直すと認可もやり直しになるため、
  今の定義を記録するだけにします（実際に登録されている URL は確かめられないので、違う場合は
  `sbx mcp rm <name>` してから再実行します）。
- `mcp*.yml` から消したサーバは自動では消しません（OAuth トークンも消えるため）。
  `sandbox:mcp-add` が「mcp*.yml に無い登録」として表示するので、不要なら `sbx mcp rm <name>` します。
- `headers` に書いた `${VAR}` はそのまま sbx に渡り、sbx の secret（`sbx secret set`）として解決されます。
- `context7` は `env` の `CONTEXT7_EXPERIMENTAL=1` で実験的な tool も出します。依存の更新を追うときは
  `get-upgrade-guide`（2 つの版の間の破壊的変更・非推奨・設定変更を release notes とソースから集める）と
  `diff-code`（2 つの git tag の間で、公開 API の変更やファイル差分を出す）を使い、ライブラリの実装を確かめるときは
  `grep-code` / `glob-code` / `read-code` / `find-symbol` で公開 GitHub repo のソースを clone せずに読みます。
  通常の `resolve-library-id` / `query-docs` にこれら 6 tool と `submit-docs-feedback` が加わり、合計 9 tool になります。
  `submit-docs-feedback` はライブラリ ID・評価・コメント・任意の検索文や問題分類を Context7 へ送信します。
  フィードバック送信を依頼されたときだけ使い、秘密情報・個人情報・非公開コードを含めません。
  このフラグは実験機能全体を有効にするため、更新時は `tools/list` で公開 tool を再確認します。使わない作業では `context7` を読み込みません。

### sandbox への読み込み

`sbx-agent` は既定では MCP を**読み込みません**。使うものだけ `--static-mcp` で指定するか、
起動済みの sandbox に後から足します。

```bash
sbx-agent claude                                 # MCP なし
sbx-agent claude --static-mcp notion             # notion だけ
export SBX_AGENT_STATIC_MCP=deepwiki,context7    # 既定で読み込むものを決める
```

起動時に読み込まなかった MCP は、`mise run sandbox:mcp-load` で後から足せます。
実行すると、まず fzf で読み込む MCP を選び、その後 sandbox の MCP を全て外し（`sbx mcp unload`。sbx 0.48.0 以降）、選んだものだけを読み込み直します。
MCP の選択で何も選ばずに終了（Esc）すると、全て外すだけです。sandbox の選択で Esc を押した場合は処理を中止し、MCP は変更しません。unload 専用のタスクはありません。登録（`sbx mcp add`）は残ります。
sandbox と登録済みの MCP を fzf で選びます（MCP は Tab で複数選択。sandbox は引数でも指定可）。

```bash
mise run sandbox:mcp-load              # sandbox も fzf で選ぶ
mise run sandbox:mcp-load my-sandbox   # sandbox を指定して MCP だけ選ぶ（MCP 選択で Esc すると全て unload）
```

multi-worktree からは `[settings.sandbox].static_mcp` でも指定できます。

### 読み込みとコンテキスト

登録（`sbx mcp add`）しただけで `load` していない MCP は、agent のコンテキストを使いません。

- `sbx mcp add`（`mise run sandbox:mcp-add`）はホストの gateway に登録するだけで、どの sandbox にも割り当てません。
- sandbox から見えるのは `--static-mcp` / `sbx mcp load`（`mise run sandbox:mcp-load`）で読み込んだサーバだけです。
  `sbx-agent` も起動時に指定されたサーバを 1 つずつ `sbx mcp load ... --sandbox` しています。
  読み込んでいないサーバはツール一覧に出ないため、ツール定義のトークンも使いません。
- sandbox 内の Claude Code は template の managed settings（[上記](#エージェント自身の-mcp-設定を止める)）で
  自身の stdio MCP を起動しません。ただし共有の `~/.claude.json` にある remote（HTTP / SSE）サーバは許可リストで許可されるため、
  network policy で宛先が許可されていれば、gateway で `load` していなくてもツールが見えることがあります。

一度 `load` したサーバのツールは、その sandbox の agent から見えるようになります
（Claude Code は MCP ツールが多いと定義を後から読む tool search に切り替えるため、全量がそのまま載るとは限りません）。
既定で全サーバを読み込まないのはこのためで、必要なものだけ指定するか後から足します。

`unload` したサーバのツール定義は、次のターン以降コンテキストから外れます
（gateway がツール一覧の変更を `notifications/tools/list_changed` で通知し、Claude Code が一覧を取り直す前提）。
ただし次のものは残ります。

- それまでの会話履歴にあるツール呼び出しと結果。外すには `/clear` で新しく始めるか `/compact` で要約する。
- tool search で一度読み込んだツール定義（履歴の一部のため、そのセッション中は残る）。
- 共有の `~/.claude.json` にある remote サーバのツール（gateway を通らないため `unload` の対象外）。

通知が届かず古い一覧が残った場合（ツール名は見えるが呼ぶと失敗する）は、
sandbox 内で `/mcp` から再接続するか agent を起動し直します。

確かめるときは sandbox 内で `claude mcp list` と `/context` を実行し、
どのサーバ・ツールがどれだけトークンを使っているかを `load` / `unload` の前後で比べます。

### トレードオフ

`--command` で登録した stdio サーバは**ホストで動きます**。ホストの認証をそのまま使える
代わりに、MCP サーバ自体は sandbox の隔離の外にあります（ホストのファイル・ネットワーク・
認証情報に触れます）。信頼できるサーバだけを登録してください。
エージェントは gateway にしか繋がらないので、**生の認証情報は読めません**。

### devcontainer

devcontainer ではコンテナ内から MCP に接続しません。image（`Dockerfile`）に
`allowedMcpServers: []` の managed settings（`config/devcontainer/claude/mcp-policy.devcontainer.json`）を
置いているため、共有している `~/.claude.json` のサーバも読み込まれません。

## 管理ツール（CLI / TUI）

`sbx` 自身が TUI を持っています。これが唯一の専用マネージャで、現時点で lazydocker 相当の
サードパーティ製 sandbox マネージャは見つかりません。

```bash
sbx          # TUI ダッシュボード（カードで一覧 + CPU/メモリをライブ表示 + network パネル）
```

tmux からは `prefix + C-d` のツール選択（`config/tmux/tmux.conf`）に `sbx` を入れてあるので、
`lazygit`/`ghui` と同じように overlay session で開けます。

| キー    | 動作                                         |
| ------- | -------------------------------------------- |
| `c`     | 新規作成                                     |
| `s`     | 選択中の sandbox を start / stop             |
| `Enter` | agent セッションへアタッチ（`sbx run` 相当） |
| `x`     | sandbox 内でシェルを開く（`sbx exec` 相当）  |
| `r`     | 削除                                         |
| `Tab`   | Sandboxes パネルと Network パネルを切り替え  |

**lazydocker / `docker ps` では sandbox は見えません。** sandbox は microVM であって
ホストの docker daemon 上のコンテナではなく、各 sandbox が自分の docker daemon を持つためです。
`sbx` の image store もホストの image store とは別です。

- sandbox **そのもの**の管理 → `sbx` TUI、`sbx ls` / `inspect` / `stop` / `rm` / `prune`
- sandbox **の中**のコンテナ管理 → `sbx exec -it <name> docker ps` のように中から操作する。
  `lazydocker` を template に足せば `sbx exec -it <name> lazydocker` で中の daemon を見られます
- このリポジトリの運用レイヤ → `ccmanager`（セッション切り替え）と
  `multi-worktree list` / `dev`（タスク単位の起動）

## sbx の宣言的な設定と拡張機能

環境ファイル方式と、Claude subscription 用 kit を利用できます。

### `sbxenv.yaml`（宣言的な環境定義）

`devcontainer.json` に最も近い仕組みで、workspace・追加 workspace・`env`・ports・secrets・
MCP・kits・リソース上限・ホスト側 lifecycle コマンド（`initialize` / `postCreate` / `preRemove`）を
1 ファイルで宣言できます。`~/.sbxenv.yaml` にユーザー既定を置き、
`workspace: ${{ env.projectDir }}` でプロジェクトごとに使い回すこともできます。

```yaml
schemaVersion: "1"
name: web-app
agent: claude
workspace: ./web-app
additionalWorkspaces:
  - path: ./shared-libs
    readOnly: true
env:
  AI_AGENT: "1"
secrets:
  github:
    command: gh auth token
ports:
  - sandbox: 7842
sandboxOptions:
  memory: 8g
  skills: readonly
```

`sbx-agent` は `~/.config/sbx/sbxenv.yaml` を読み、`sbx env create` で作成します。
`--env-file` は別の環境定義に切り替える場合だけ指定します。
worktree・agent・template・mount・環境変数・port・リソース制限は runtime overlay として
合成し、アタッチ時には port と設定分離の復旧処理を実行します。

```bash
mise install github:docker/sbx-releases
sbx version  # 0.53.0 以上
sbx-agent claude --claude-account account1 --env-plan
sbx-agent claude --claude-account account1 --new
```

既存の sandbox は kit 構成を自動で差し替えません。必要なデータを保存して、最初に
`--new` で作り直してください。移行を確認できない sandbox の再利用は拒否します。
以前 CodeRabbit の custom secret を登録した場合は、ホストで `sbx secret rm` を実行し、
該当する CodeRabbit custom secret だけを選んで削除してから移行します。
ホストに保存済みの secret はこの変更で自動削除しません。
`--env-plan` は secret を登録せず、`--new` を付けても作成・削除しません。

### Claude in Chrome

この連携には **sbx 0.53.0 以上**が必要です。`sbx --version` で確認してください。
`setting "claude.chrome" is not defined` と表示される場合は、sbx を更新し、
`sbx daemon restart` でデーモンも再起動してから設定してください。

setup-token 用と通常の OAuth 用の Sandbox は併用できます。
普段は既存の `Claude account1 (Docker Sandbox)` などを使い、Chrome が必要なときだけ
ccmanager の **Claude OAuth(Docker Sandbox)** を選んでください。
この preset は `CLAUDE_CODE_ENABLE_CFC=1` を指定し、
`--claude-oauth --name-prefix oauth` で起動します。
setup-token の account1 / account2 / work3 とは別名の Sandbox を使います。
共通の `sbxenv.yaml` では Chrome を有効にせず、OAuth preset だけで明示的に有効化します。

環境変数を指定するのは、この OAuth preset の通常起動と fallback 起動だけです。
`sbx-agent` 自体には Chrome を有効にする既定値を設けず、明示された値だけを sandbox へ転送します。
これにより、Claude Code で左矢印キー（←）を押してバックグラウンドへ移行したときも、
派生セッションの起動時に Chrome 連携を有効化できます。
ホストと共有する `.claude.json` の read-write マウントや書き換えは行いません。

直接起動する場合は、Chrome が必要なときだけ同じ変数を指定してください。
`--chrome` や環境変数を指定しない直接起動には、この preset の有効化設定は追加されません。
セッション単位で明示的に無効化する場合は `--no-chrome` を使います。
環境変数の `1` は `/chrome` の「Enabled by default」より優先されます。
既存 sandbox や起動済み daemon / worker の環境が更新されるとは限らないため、
変更後は新規作成する OAuth sandbox で確認してください。
`claude daemon stop` はバックグラウンドセッションも終了するため、作業中に実行しないでください。

ホストでは初回に `mise run sandbox:sbx-settings`（または次の設定）を実行します。

```bash
sbx settings set claude.chrome true
```

OAuth preset の Claude で初回に `/login` を実行し、普段の Chrome 拡張と同じアカウントで
ログインしてください。その後 `/chrome` で接続を確認します。
OAuth 用の `--claude-oauth` は、ホストの `~/.claude/projects` だけを読み書き可能で共有します。account1 の会話ログも sandbox から読み書きできます。
設定・認証ファイル（`~/.claude/settings.json` や `.claude.json`）は自動共有せず、
Sandbox 内の標準設定ディレクトリを使います。Git・ツール・共有 skills の設定は維持します。
statusline は account の横に起動時の認証方式を表示します（例: `account1 setup-token` / `sbx OAuth`）。
OAuth preset は statusline だけを CLI 設定として追加し、ホストの認証ファイルをコピーしません。
表示は起動モードを示し、トークンを読んだり API でログイン先を検証したりはしません。
通常の OAuth ログインは sbx のホスト共通認証なので、他の通常 OAuth Sandbox と共有されます。
OAuth Sandbox ごとに別アカウントへ分離する仕組みではありません。

アカウント別 preset は引き続き Sandbox 固有の setup-token を使います。
sbx 0.53.0 の scoped secret は共通認証より優先されるため、共通 OAuth を削除する必要はありません。
API キーや setup-token だけでは公式 Chrome 連携は使えず、`--chrome` でも解除できません。
setup-token 用 Sandbox の中で `/login` を実行して認証方式を変更せず、OAuth preset を使ってください。

手動での起動は次のとおりです。

```bash
CLAUDE_CODE_ENABLE_CFC=1 sbx-agent claude --claude-oauth --name-prefix oauth
```

`--claude-oauth` は `--claude-account` / `--config-dir` と併用できません。
既存 Sandbox と認証方式が異なる場合は起動を拒否します。別名を選ぶか、必要なデータを保存して
`--new` で再作成してください。v3 移行後の template をビルド済みなら追加の再ビルドは不要です。
旧 template の場合は先に `mise run sandbox:build-template` を実行してください。

詳細は [Docker の Claude in Chrome 設定](https://docs.docker.com/ai/sandboxes/agents/claude-code/#claude-in-chrome) と
[Claude Code の Chrome 連携](https://code.claude.com/docs/en/chrome) を参照してください。

### 設定の管理場所

| 設定                                         | 管理場所・処理                                            |
| -------------------------------------------- | --------------------------------------------------------- |
| 共通環境変数、許可ドメイン、SSH 通信先       | `kits/common/common.yaml`                                 |
| 手元の追加許可ドメイン                       | `kits/work3/common/common.yaml`（標準環境で自動読み込み） |
| CodeRabbit の認証・通信先                    | `kits/coderabbit/coderabbit.yaml`                         |
| Antigravity CLI の通信先                     | `kits/antigravity/antigravity.yaml`                       |
| Claude subscription の Bearer 認証と設定調整 | `kits/claude-subscription/claude-subscription.yaml`       |
| GitHub の取得元                              | `sbxenv.yaml` の `secrets.github`                         |
| CodeRabbit のブラウザーログイン              | `sandbox:coderabbit-login`                                |
| アカウント・worktree・mount・Git 設定・port  | `sbx-agent` の runtime overlay                            |
| CLI の導入とバージョン                       | Dockerfile → mise。kit で別途インストールしない           |
| clipboard など sbx ホスト設定                | ホストの `sandbox:sbx-settings`                           |
| skills import・SSH 鍵の準備                  | ホストの `sandbox:setup`                                  |

GitHub は `gh auth token` で取得します。
CodeRabbit は private / work3 とも、`sbx-agent` で新規作成した sandbox の初期化後に
`sandbox:coderabbit-login` でブラウザーログインします。CLI は image に同期導入します。
失敗しても sandbox の作成はエラーにしません。
API key / fnox profile は使わず、認証情報は CLI が各 sandbox 内に保存します。
Claude の `--claude-account` は検証済みの専用 token を scoped secret に登録し、
subscription kit を overlay に追加します。アカウントの検証・組織 ID の取得処理は維持しています。
`--new` / `--rm` は `sbx env rm` で scoped secret も削除します。

ccmanager の `(Docker Sandbox)` preset はすべてこの方式を使います。
Claude の設定ディレクトリとアカウント指定、Codex / Copilot の resume / fallback、
初期プロンプトの転送は維持しています。重複する env 専用 preset は廃止しました。

標準の `sbxenv.yaml` と kit は、起動時にホストの
`${XDG_STATE_HOME:-~/.local/state}/sbx-agent/environments/<name>/config/` へコピーして利用します。
mise の symlink が dotfiles を指していても、dotfiles 自身を workspace にできます。
相対 kit 参照と Claude subscription kit も、この snapshot 内で解決します。
descriptor 名は `<kit名>.yaml` に揃え、v3 frontend の配置先が kit 間で衝突しないようにしています。

runtime overlay は同じ `<name>/` の `runtime.yaml` に保存します。
`sbx env create` / `plan` / `rm` には同じパスを同じ順序で渡し、snapshot と overlay は次回の呼び出しで更新します。
更新中の設定を別の呼び出しが読まないよう、`prepare.lock` ディレクトリで同じ sandbox 名の処理を排他します。
ロックがある場合は終了するため、先の処理が終わってから再実行してください。
`--rm` では `sbx run` から戻った後、終了コードにかかわらず sandbox の削除を試み、その処理中もロックを保持します。
ただし `sbx-agent` 自体が HUP/INT/TERM で終了した場合、trap は sandbox の削除を行わずロックを解放するため、sandbox が残ることがあります。
通常終了・エラー・HUP/INT/TERM の後片付けが回収するのは一時 snapshot とロックです。
`created` マーカーは通常の再接続では保持し、`--new` / `--rm` の sandbox 削除成功後に削除します。再作成に成功すると新しいマーカーを書き込みます。
認証退避ファイルは復元成功後に削除し、復元に至る前の中断や復元失敗時には保持します。
SIGKILL やホスト停止でロックが残った場合は、同じ sandbox の `sbx-agent` が動いていないことを確認して空の `prepare.lock` を削除してください。
この state ディレクトリと、
独自の `--env-file` は sandbox が書き込める mount の外に置いてください。
state まで共有している場合は、`XDG_STATE_HOME` を共有領域の外に変更してください。
エラーには、該当するファイルまたは state のパスと mount を表示します。
fnox の実行ファイル・設定・provider の依存先も書き込み可能な共有領域の外に配置します。

`sbx-agent` は作成時に既定で `sbx env create --force` を使い、plan を非対話で承認します。
ホスト権限で実行されるコマンドも承認されるため、信頼できる環境定義だけを使用してください。
確認したい場合は `--env-confirm`、変更内容だけを見たい場合は `--env-plan` を使います。
`sandbox:sbx-settings` は `env.rememberHostCommands` を有効にし、対話的に承認したホストコマンドを記憶します。`--force` による承認はその回限りです。
`sbx env` は引き続き experimental です。

0.50.1 は起動不具合の修正、0.50.0 は kit の host mount、永続 volume の保持、
host command / credential の保護を含みます。詳細は
[0.50.0](https://github.com/docker/sbx-releases/releases/tag/v0.50.0) と
[0.50.1](https://github.com/docker/sbx-releases/releases/tag/v0.50.1) を参照してください。

### kits（v3）

OCI パッケージで「workload（ベース環境とコマンド）＋ mixin（ツール・設定・認証・network 許可・
エージェント向け指示）」を合成する仕組み。devcontainer の Dockerfile + features に相当します。
common / CodeRabbit は v3 mixin として network-policy capability を宣言します。
共通環境変数は create-phase の `args.*.env` で渡します。
Claude subscription は独立した v3 workload とし、公開 Claude イメージをベースに、
scoped Bearer 認証・初期設定・MCP gateway 登録・共有 skills の discovery を宣言します。
通常の Claude は公開 workload の OAuth を使い、アカウント別起動は従来どおり setup-token を使います。
ツール類の導入は Dockerfile と mise が担当し、`--template` によるローカル template の選択は維持します。
v3 は全 workload / mixin を v3 で揃える必要があり、v2 と混在できません。

コミット署名を自動設定する
[`git-ssh-sign`](https://github.com/docker/sbx-kits-contrib/tree/main/git-ssh-sign)
のような community kit もあります（`sbx settings set kit.allowedSources` で許可が必要）。

#### 既存設定を kit に移す候補

| 対象                                         | 移行の向き不向き     | 理由                                                                                                         |
| -------------------------------------------- | -------------------- | ------------------------------------------------------------------------------------------------------------ |
| `AI_AGENT`・`TERM` など固定の環境変数        | 移行済み             | `kits/common/common.yaml` の `args.*.env` で共通化している                                                   |
| sandbox 内の固定設定・symlink 作成           | 候補                 | install / startup 処理にまとめられる。ただし mount 完了後に必要な処理や再接続時の再実行条件を検証する        |
| 固定ツールセット                             | 配布単位としては候補 | kit で image を選べるが、mise の導入・キャッシュを使う重いビルドは template に残す方が起動時の負担が少ない   |
| 固定の network 許可                          | 移行済み             | `kits/common/common.yaml` の `network-policy@1` capability。kit の更新は sandbox 再作成（`--new`）で反映する |
| Git 設定・コミット署名                       | 一部候補             | 固定の Git 設定は共通化できるが、workspace ごとのメール・ホストの署名鍵選択は引き続きラッパーで判断する      |
| account 別 token の読み取り・登録            | ホストに残す         | sandbox 内の setup に本物の token を渡さず、ホストの secret store に登録するため                             |
| sandbox 名・worktree・ホストの絶対パス mount | ラッパーに残す       | 起動する repository・branch・account・ホスト環境ごとに値が変わるため                                         |
| SSH 経路・crit / plannotator の採番ポート    | ラッパー中心で維持   | 作成後に決まるホスト port の取得や、再接続ごとの設定が必要                                                   |

次に進めるなら、まず固定の環境変数を共通の mixin kit へまとめる小さい変更が候補です。
今回は認証分離の変更に限定し、これらは移していません。kit の承認は service/domain の変更時に必要で、
`sbx env` の host command を含む plan の承認とは別の仕組みです。

### その他

| 機能                       | 概要                                                                       |
| -------------------------- | -------------------------------------------------------------------------- |
| `sbx mcp`                  | MCP サーバを一度登録して gateway 経由で各 sandbox / agent から使い回す     |
| `sbx template save/load`   | sandbox のコンテナ FS を template 化して再利用（手で入れたツールを固定化） |
| `sbx mount` / `sbx umount` | 作成後に workspace を追加・削除する dynamic mount（再起動後も復元される）  |
| `sbx run --model`          | ローカル / 任意の OpenAI・Anthropic 互換エンドポイントのモデルを使う       |
| `sbx --cloud`              | Docker 管理のクラウド上で sandbox を動かす（要サブスクリプション）         |
| `sbx run --clone`          | sandbox 内の専用 clone で作業させる（main worktree からのみ利用可）        |
| `sbx diagnose`             | 環境診断（`mkfs.erofs` のブロックサイズ等まで見る）                        |

## 負荷監視と worktree の片付け

sandbox（sbx）と host の負荷、sandbox と T3 サーバーのハングを launchd が 5 分ごとに調べ、異常があれば T3 Code の webhook で AI を起こす。
あわせて、T3 の予約タスクが毎時 sandbox の中で、マージ・クローズ済みの PR の worktree を片付ける。
PC ごとに [T3 での予約タスクの登録](#2-t3-に予約タスクを登録する) と [webhook URL の配置](#3-webhook-url-を置く) が要る。

### 構成

```text
launchd（5 分ごと）
  └─ ① sbx-load-monitor ── 異常あり ──▶ ② T3 の webhook タスク「sbx・host 負荷の交通整理」
                                           └─ push を止める・ハングを復旧する・止める候補を報告する
T3 の予約タスク（毎時）
  └─ ③「sandbox 片付け（毎時）」── sbx exec ──▶ ④ cleanup-merged-worktrees <repo>
```

| 番号 | 名称                                            | ソース                                  | 動く場所        |
| ---- | ----------------------------------------------- | --------------------------------------- | --------------- |
| ①    | 負荷監視（`sbx-load-monitor`）                  | `local/bin/sbx-load-monitor`            | host（launchd） |
| ②    | 交通整理の指示文                                | `t3/scheduled-tasks/sbx-load-triage.md` | T3 Code         |
| ③    | 片付けの指示文                                  | `t3/scheduled-tasks/sandbox-cleanup.md` | T3 Code         |
| ④    | worktree の片付け（`cleanup-merged-worktrees`） | `local/bin/cleanup-merged-worktrees`    | sandbox の中    |

- ① の LaunchAgent は `config-mac/mise/config.mac.toml` の `[bootstrap.macos.launchd.agents.sbx-load-monitor]`
  で宣言する。label は `dev.mise.sbx-load-monitor`。
- ② と ③ は T3 Code の予約タスクで、dotfiles からは登録できない。PC ごとに指示文を貼って登録する。

#### ① 負荷監視が検知するもの

| 種類                 | 条件                                                                                                       |
| -------------------- | ---------------------------------------------------------------------------------------------------------- |
| `contention`         | push（lefthook の pre-push）・install が sandbox をまたいで 2 本以上同時に動く                             |
| `hang`               | push・install・test・typecheck・build の処理が 30 分以上続く                                               |
| `stall`              | 15 分以上続く処理が、子プロセスを含めて直近 5 分で CPU をほぼ使っていない                                  |
| `overload`           | sandbox に重い処理があり、host の 1 分平均 load がコア数 × 2 を超える                                      |
| `host-load`          | ほかの検知が無いときに、5 分平均 load がコア数 × 2 を超える                                                |
| `host-swap`          | swap 90% 以上（ほかの検知と同時でも出す）                                                                  |
| `host-mem`           | 空きメモリ 15% 未満（ほかの検知と同時でも出す）                                                            |
| `slow-push`          | push（`git push` と lefthook の pre-push）が 10 分以上続く                                                 |
| `sbx-hang`           | `sbx ls` で running の sandbox で、`sbx exec` が 30 秒で返らない                                           |
| `t3-down`            | running の sandbox の T3 サーバー（`127.0.0.1:<port>->3773`）が 10 秒で応答しない                          |
| `t3-service-missing` | `~/Library/LaunchAgents/local.t3-sandbox.<名前>.plist` があるのに、launchd にその label が登録されていない |
| `sbx-daemon-hang`    | `sbx ls` 自体が 30 秒で返らない（ほかの判定をせずに送る）                                                  |

- webhook には `{signature, summary}` を POST する。summary の 2 行目以降は検知 1 件ごとに `[<種類>] <内容>` の形。直前に送ったものと同じ signature は 30 分間送らない（覚えるのは直前の 1 件だけ）。
- 状態を取得できなかった sandbox は判定から外し、実行ログに `取得失敗=<名前>(<理由>)` と残す。理由は `timeout`・`exit <終了コード>`・`出力形式が不正` のいずれか。
- `t3-down` は HTTP のエラー応答（4xx・5xx）も応答なしとして扱う。
- `-n` を付けると webhook を叩かず、判定結果を表示する（`~/.local/bin/sbx-load-monitor -n`）。
- ファイルの置き場所

  | 用途                      | パス                                     |
  | ------------------------- | ---------------------------------------- |
  | webhook URL（mode 600）   | `~/.config/sbx-load-monitor/webhook_url` |
  | 実行ログ・前回の CPU 時間 | `~/.local/state/sbx-load-monitor/`       |
  | launchd の出力            | `~/Library/Logs/sbx-load-monitor.log`    |

- ① は uv の script で、依存（psutil）は script の先頭に書いてある。初回の起動で uv が Python と依存を入れる。
- launchd には shell の環境が無い。`MISE_ENV` が無いと mise の shim が `sbx` を解決できず、`sbx ls` が空になる。
  そのため LaunchAgent は `/bin/zsh -c` で起動し、`~/.zshenv` が `config/zsh/host-env.map` から導く `MISE_ENV` と PATH（`uv` を含む）を使う。
  `sbx` が見つからないときは `monitor.log` に記録して終わる。

#### ② 交通整理が許可なく行う操作

② の AI は、次の操作だけをユーザーに確かめずに行う。それ以外のプロセスは止めず、止める候補とコマンド案を報告する。
sandbox の停止・再起動（`sbx stop` など）は対処の案に挙げない。

| 対象                                                            | 操作                                                                                                                                                                                                                                                                                                                                       |
| --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 重なった push（同じ sandbox の中も含む）                        | 最初の 1 本を残し、残りの `git push`・pre-push とそれが起動したテスト・lint を止める。push したスレッドに `LEFTHOOK=0` での push し直しと、そのあと CI の同じジョブの確認を頼む。スレッドが見つからない・送れないときは、元の remote とブランチを控えられた場合だけ sandbox の中で自分で `LEFTHOOK=0 git push` する（force push はしない） |
| 10 分以上続く push（`slow-push`）                               | 重なりの有無にかかわらず、上と同じように止めて `LEFTHOOK=0` で push し直させる                                                                                                                                                                                                                                                             |
| 重なった pnpm install / uv sync / docker build                  | 止めずに、後から始めたスレッドに待機を頼む                                                                                                                                                                                                                                                                                                 |
| host で 2 時間以上動いている `next-server`                      | `kill`、残れば `kill -9`。sandbox の中の dev server は止めない                                                                                                                                                                                                                                                                             |
| sandbox のハング（`sbx-hang`・`t3-down`・`t3-service-missing`） | 下の手順で復旧する                                                                                                                                                                                                                                                                                                                         |

ハングの復旧手順:

1. `sbx exec`・T3 への `curl`・`launchctl list local.t3-sandbox.<名前>` をやり直し、通れば何もしない
2. `sbx exec` が返らないときだけ、`ps -axo pid,etime,args | grep '[d]ocker-docklet'` の各 PID に `lsof -p <PID> | grep -F 't3-sandbox/<名前>'` を実行し、その sandbox を開いている docklet を 1 本に絞って TERM する。10 秒で止まらなければ KILL し、`timeout 30 sbx ls` で `stopped` になったことを確かめる（返らなければそれ以上止めずに報告する）。絞れなければ止めずに報告する
3. T3 サーバーを起動し直す。共有 sandbox は `mise -C ~ run t3:cli -- --sbx <account> restart-server`、リポジトリ専用 sandbox は launchd の plist の `--repository` にあるリポジトリで `mise run t3:cli -- --repo --sbx <account> restart-server` を使う。account は sandbox 名の prefix（`a1`→`account1` など）から決める
4. 15 秒ほど待ち、T3 が 200 を返し、launchd に登録されたことを確かめる。だめなら `${XDG_STATE_HOME:-$HOME/.local/state}/t3-sandbox/logs/<名前>.log` の末尾を添えて報告する

`sbx-daemon-hang` は、sbx デーモンや VM を止めずに状況を報告するだけにする。
交通整理のタスクを登録した T3 自身が固まると、webhook を受けられず復旧できない。タスクは監視対象の sandbox とは別の T3（host の T3 など）に登録する。

#### ④ worktree の片付けの条件

`<repo>/.claude/worktrees/` の worktree のうち、次をすべて満たすものを `git clean` と `git worktree remove` で消す。
`.gitignore` 対象のファイル（依存・`.env` など）も一緒に消えるので、worktree にしか無いファイルを置かない。

- 未コミット・追跡外の変更がない（`.gitignore` 対象の依存は除く）
- ブランチに対応する PR が MERGED か CLOSED（`tmp/pr-<番号>-fix` は PR <番号> とみなす）
- HEAD がその PR の最終 head か、origin の既定ブランチに含まれる
- 直近 6 時間に更新されていない

GitHub の repo と既定ブランチは `origin` の URL から `gh repo view` で引く。
`tmp/*` と `worktree-*` のブランチは worktree と一緒に消す。
sandbox の `/` の空きが 5G 未満なら、repo 外のキャッシュ（uv・npm・pnpm）も消す。
`-n` を付けると削除せず判定だけを表示する。
④ も依存の無い uv の script なので、sandbox に `uv` が要る。

### PC ごとの設定

前提: `sbx` を使う Mac で、`config/zsh/host-env.map` にその PC の行がある（[setup](setup.md)）。

#### 1. LaunchAgent を入れる

```sh
mise bootstrap macos launchd-agents apply --dry-run
mise bootstrap macos launchd-agents apply
```

`mise bootstrap`（フル実行）でも入る。webhook URL を置くまでは、起動しても何もせずに終わる。

#### 2. T3 に予約タスクを登録する

T3 Code の予約タスク（スレッドから頼むなら `schedule_task`）で、次の 2 つを登録する。
どちらも、結果を受け取るスレッドに紐づけ、`freshSession` を有効にする。

| タスク名                 | 指示文                                  | スケジュール                                                                                    |
| ------------------------ | --------------------------------------- | ----------------------------------------------------------------------------------------------- |
| sbx・host 負荷の交通整理 | `t3/scheduled-tasks/sbx-load-triage.md` | webhook。coalesceKey `{{body.signature}}`、coalesceWindowSeconds 1800、maxDeliveryAgeMinutes 10 |
| sandbox 片付け（毎時）   | `t3/scheduled-tasks/sandbox-cleanup.md` | interval 3600000（1 時間）                                                                      |

`sandbox-cleanup.md` は貼る前に次を置き換える。

- `<dotfiles>`: sandbox から見える dotfiles のパス（例: `/Users/<user>/dotfiles`。`sbx ls` の WORKSPACE に入っていること）
- 表の `<repo>` と `<sandbox>`: 片付ける repo と、それを担当する sandbox を 1 行ずつ。1 つの repo を複数の sandbox で片付けない

#### 3. webhook URL を置く

1. 2 で登録した「sbx・host 負荷の交通整理」の webhook URL を控える
2. URL をファイルに保存する

   ```sh
   mkdir -p ~/.config/sbx-load-monitor
   (umask 077 && pbpaste > ~/.config/sbx-load-monitor/webhook_url)
   chmod 600 ~/.config/sbx-load-monitor/webhook_url
   ```

3. `~/.local/bin/sbx-load-monitor -n` で判定が出ることを確かめる

## 制限・注意点

- workspace・ports・secrets・`sandboxOptions` は **sandbox 作成時にしか確定しない**。
  変えたいときは `sbx rm` して作り直す（`sbx mount` を使えば mount だけは後から足せる）。
- `sbx exec -d` / `--detach` は **非対応**（0.45.0 で即エラーになった）。
  作成後に sandbox 内で何かを設定したい場合は前景の `sbx exec` を使うか、
  `--env` / `/etc/sandbox-persistent.sh` を使う。
- workspace の外を指すシンボリックリンクは追えない。設定ファイルは実体を渡すかコピーする。
- グローバル secret は sandbox 作成時に注入される。実行中の sandbox には後から反映されない。
- 公開ポートは stop/restart で消えるため、再起動後に `sbx ports` を打ち直す。
- `sbx run` が既存 sandbox に再アタッチする場合、`--publish` は無視される。
- sandbox 内のサービスは `127.0.0.1` ではなく `0.0.0.0` に bind させる（でないと公開ポートに届かない）。
- ラップトップをスリープさせると sandbox の時刻がずれて TLS やトークンが失敗することがある。
  `sbx stop` → `sbx run` で復旧する。
- カスタム template のビルドにはホスト側の Docker daemon が必要（sandbox 内ではビルドできない）。
- `--skills=readwrite` の sandbox は他の sandbox が読む skills を書き換えられる。
  信頼境界を分けたい場合は `--skills=off`。
- 生成物（`node_modules` / `.venv` / `target`）は worktree に書かれる。worktree は sandbox、main の
  チェックアウトはホストと持ち主を分けて運用する（[詳細](#生成物node_modules-等の扱い)）。
- `config/devcontainer/mise.toml` のツール・mise 設定や Dockerfile など image の内容を変えたら、
  `mise run sandbox:build-template` で template を作り直す。通常の scripts / tasks / lint の編集はホスト共有から反映される。

## トラブルシューティング

| 症状                                                             | 対処                                                                                                                                                                                                    |
| ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| パッケージが取得できない                                         | `sbx policy log` でブロック先を確認し `sbx policy allow network <host>` で許可                                                                                                                          |
| `You are not authenticated`                                      | `sbx login` で再認証                                                                                                                                                                                    |
| モデル API に到達できない                                        | `sbx policy allow network api.anthropic.com`。secret 登録後なら sandbox を再作成                                                                                                                        |
| ポートフォワードが効かない                                       | サービスが `0.0.0.0` に bind しているか確認し、`sbx ports` をホスト端末で実行                                                                                                                           |
| agent がホストの設定を読まない                                   | 設定ディレクトリを追加 workspace に渡し、`CLAUDE_CONFIG_DIR` 等を `--env` で明示                                                                                                                        |
| コミットが署名されない                                           | `ssh-add -L` で鍵が見えるか確認。`~/.ssh/id_ed25519.pub` があるか、別の鍵なら `SBX_AGENT_SIGNING_KEY` を設定。パスフレーズ付きなら macOS で `ssh-add --apple-use-keychain ~/.ssh/id_ed25519` を一度実行 |
| sandbox 内で git が使えない                                      | linked worktree の common git dir が渡っているか確認（relative-paths 形式は非対応）                                                                                                                     |
| 時刻ずれでトークンが失敗する                                     | `sbx stop` → `sbx run` で再起動                                                                                                                                                                         |
| crit / plannotator が `Approval required…` で起動しない          | `NO_PROXY` に `0.0.0.0` が無い。template を作り直して `sbx-agent --new`（暫定なら `NO_PROXY="$NO_PROXY,0.0.0.0" crit ...`）                                                                             |
| lint / crit が sandbox に無い                                    | `mise run sandbox:build-template` でビルドし `sbx-agent --new` で作り直す                                                                                                                               |
| ホストへの通知が飛ばない                                         | `kits/common` の許可が未反映なら `--new` で作り直す。ホスト側のリモートログイン / `authorized_keys` も確認                                                                                              |
| 初期化スクリプトが見つからない                                   | カスタム template を使っていない。`mise run sandbox:build-template` を実行                                                                                                                              |
| `PATH` に mise の shim が無い / lint・nvim・crit が無い          | `--no-template` を付けていないか確認。付けていなければ template のビルド漏れ                                                                                                                            |
| `sbx create` が image 系のエラーで失敗する                       | template が未ビルド。下記参照                                                                                                                                                                           |
| `error: cannot run delta`                                        | ホストの gitconfig が pager に delta を指定しているため。`GIT_PAGER=cat` で無効化済み（下記）                                                                                                           |
| template のビルドが `exporting to image` で `input/output error` | Docker Desktop のディスク不足。下記参照                                                                                                                                                                 |

### `sbx create` が template を見つけられずに失敗する

`--pull missing` で渡しているため、`sbx-agent:<agent>` がローカルの image store に無いと
作成できません。`sbx-agent` は失敗時に確認手順を出します。

```console
[ERROR] sandbox の作成に失敗しました
[ERROR]   template (sbx-agent:claude) が原因かもしれません。確認するには:
[ERROR]     sbx template ls
[ERROR]   未ビルドなら: mise run sandbox:build-template claude
[ERROR]   template 無しで起動するには --no-template を付けてください
```

- `sbx template ls` に出ていないなら `mise run sandbox:build-template` を実行します。
- `error: not signed in to Docker` が出る場合は template ではなく `sbx login` の問題です
  （`sbx template ls` は未ログインだと exit 1 になります）。
- ツールチェイン無しでも急いで起動したいときは `--no-template` を付けます
  （mise / lint 群 / nvim / crit は入りません）。

### ホスト設定が参照するコマンドが sandbox に無い（`cannot run delta` 等）

`sbx-agent` はホストの gitconfig を `include.path` で取り込みます。その中には
**ホストにしか無いコマンドを指す設定**が含まれます。

```ini
[pager]
  diff = delta
  log = delta
[interactive]
  diffFilter = delta --color-only
```

`delta` は sandbox のツールチェインに入っていないため、放置すると
`git log` / `diff` / `show` が `error: cannot run delta` で失敗します。
エージェント環境では pager 自体が不要なので `sbx-agent` が無効化します。

| 上書き方法              | `pager.<cmd>` に勝てるか         |
| ----------------------- | -------------------------------- |
| `PAGER=cat`             | ❌                               |
| `core.pager=cat`        | ❌                               |
| **`GIT_PAGER=cat`**     | ✅                               |
| `pager.log=cat`（個別） | ✅（ただし項目ごとに列挙が必要） |

`pager.<cmd>` は `core.pager` や `PAGER` より強いため、それらでは上書きできません。
`GIT_PAGER` なら上書きでき、ホスト側が `pager.blame` 等を増やしても追従不要なので、
`sbx-agent` は `--env GIT_PAGER=cat` を渡します。
`interactive.diffFilter`（`git add -p` 等で使う）は env では上書きできないため、
`GIT_CONFIG_*` 側で `cat` に差し替えます。

> [!NOTE]
> `GIT_CONFIG_GLOBAL=/dev/null` では回避できません。`sbx-agent` の git 設定は
> `GIT_CONFIG_COUNT` / `GIT_CONFIG_KEY_n` / `GIT_CONFIG_VALUE_n` の**環境変数**で
> 注入しており、`GIT_CONFIG_GLOBAL` とは独立に適用されるためです。

delta のある表示を sandbox でも使いたい場合は、`config/devcontainer/mise.toml` に
`"aqua:dandavison/delta"` を追加して template を作り直し、上記の無効化を外してください。

#### `credential.helper` も同じ問題を持つ

同じ理由で、ホストの `credential.helper = osxkeychain`（macOS 用）は Linux の
sandbox には存在しません。

ここで注意が必要なのは、**URL 限定の helper は generic な helper を置き換えるのではなく、
リストに追加される**という点です。つまり `credential.https://github.com.helper` に
`!gh auth git-credential` を設定しても、github.com 向けの解決では
`osxkeychain` → `gh` の順に試され、**毎回エラーが出てから** `gh` にたどり着きます。

```console
$ git credential fill   # generic osxkeychain + URL 限定 gh
git: 'credential-osxkeychain' is not a git command. See 'git --help'.
...
```

そこで、URL 限定の helper に**空文字を先に入れてリストをリセット**してから `gh` を足します。

```bash
add_git_config 'credential.https://github.com.helper' ''
add_git_config 'credential.https://github.com.helper' '!gh auth git-credential'
```

devcontainer 側（`post-create.sh`）は `git config` で同じ状態を作ります。

```bash
git config --global --replace-all credential.https://github.com.helper ""
git config --global --add credential.https://github.com.helper '!gh auth git-credential'
```

> [!NOTE]
> `GIT_CONFIG_VALUE_n` が欠けても git は fatal にならないため、空の値が環境変数として
> 渡らない環境でも現状より悪化はしません（リセットが効かずエラーが出るだけ）。

**GitHub 以外の HTTPS git host**（社内 GitLab 等）については、リセットの対象が
github.com 限定なので `osxkeychain` の解決に失敗したままです。必要になったら
generic な `credential.helper` 側もリセットしてください。

### template のビルドが `exporting to image` で失敗する

全ステップが成功したあと、最後の `exporting to image` だけが

```
ERROR: failed to build: failed to solve: failed to extract layer sha256:...:
write /var/lib/desktop-containerd/daemon/.../snapshots/566/fs/mise/data/installs/...:
input/output error
```

で失敗する場合、**Dockerfile の問題ではなく Docker Desktop のディスク不足**です。
`/var/lib/desktop-containerd` は Docker Desktop の VM 内なので、仮想ディスクが上限に
達すると `ENOSPC` ではなく `input/output error` として現れることがあります。

この template はツールチェイン一式（`core:go` / `node` / `python` / `bun` ＋ lint 群）が
入るため数 GB になります。対処は次の順で。

1. `docker system df` で使用量を確認する
2. `docker image prune -a` / `docker container prune` で空ける
3. Docker Desktop の Settings > Resources > **Disk usage limit** を増やす
4. それでも直らなければ仮想ディスクの破損を疑う（Troubleshoot > Clean / Purge data）

> [!WARNING]
> `docker builder prune` でも空きますが、`Dockerfile.sandbox` が使っている
> **mise のインストール済みツールの cache mount も消えます**。
> 次回のビルドは初回と同じフルインストール（数百秒）になります。

`docker image save` が書く tar も数 GB になるため、`$TMPDIR`（macOS では
`/var/folders/...`）側にも同等の空きが必要です。足りない場合は `TMPDIR` を
空きのあるパスに向けて実行してください。

## CodeRabbit CLI のブラウザーログイン

private / work3 とも同じブラウザーログインを使います。API key、fnox の profile、
独自の認証ファイルは不要です。`sbx-agent` は新規作成した sandbox の初期化後に、
対象名を指定して `mise run sandbox:coderabbit-login` を自動実行します（`--setup-only` も対象）。
CLI は image に同期導入するため、非同期導入の完了を待つ必要はありません。
ログインに失敗しても警告を表示して続行し、sandbox の作成はエラーにしません。
既存 sandbox への再接続時には自動実行しません。手動で再実行できます。

CodeRabbit の callback は sandbox の localhost で待ち受けます。
ホストのブラウザーから届くように、sbx の SSH 転送で同じポート番号をつなぎます。
`sbx ports` は loopback だけで待ち受けるサービスには届かないため、ここでは使いません。

ホストのターミナルで次を実行します。

```bash
mise run sandbox:coderabbit-login
```

1. `fzf` で対象の sandbox を選択する（停止中のものも選択可能）。
2. task が `sbx setup ssh` を実行し、SSH 接続で CLI の `auth login --agent --no-browser` を起動する。
3. CLI のログイン URL に含まれる `redirect_uri` から callback ポートを取得し、
   同じ SSH 接続へ loopback の転送を追加する。
4. 転送が成功してからホストのブラウザーを開く。個人用または会社用のアカウントで認証する。
5. CLI の認証成功通知を受け取ったら、SSH の出力終了を待たずに接続と転送を閉じる。
   ブラウザーの keep-alive 接続が残っても、ログイン完了後に待機し続けない。
   エラー・Ctrl-C 時も接続と転送を閉じる。

ログイン待機は既定で 90 秒までです。callback が届かない場合はタイムアウトして警告を表示し、
`sbx-agent` は sandbox の利用へ進みます。手動実行では
`mise run sandbox:coderabbit-login -- --timeout 600` のように待機時間を変更できます。
`sbx-agent` からの自動実行では既定値を使います。

ポート指定、別ターミナルでの転送、`sandbox:coderabbit-forward` の実行は不要です。
SSH 接続の制御用ソケットは一時ディレクトリに置き、終了時に削除します。認証情報は扱いません。
ホスト側で callback ポートが使用中の場合はブラウザーを開かずにエラーを表示します。
ブラウザーの自動起動だけが失敗した場合は、今回の URL を表示して手動で開けるようにします。

対象を明示する場合や EU アカウントの場合は、以下のように指定できます。

```bash
mise run sandbox:coderabbit-login dotfiles-a1-main-claude
mise run sandbox:coderabbit-login -- --region eu
```

### 認証状態を確認

```bash
sbx exec -u agent dotfiles-a1-main-claude coderabbit auth status
```

認証後の review hook / 手動操作は
保存済みログインで `coderabbit review --committed` を実行します。
`CODERABBIT_API_KEY` / `CODERABBIT_REGION` が unset でも正常です。

認証情報は sandbox 内の CLI の保存先にあり、ホストの `~/.coderabbit` や macOS Keychain は共有しません。
sandbox ごとにログインするため、個人用と会社用を分けられます。sandbox を削除すると認証情報も失われ、
再作成後はログインが必要です。認証情報を含む sandbox の template 保存は避けてください。
過去に Bitwarden に登録した CodeRabbit API key は自動では削除しません。

Free プランでも CLI は利用できますが、レビュー回数などに制限があります。
ブラウザー認証の検証は `auth status` で行い、レビューを動かす確認は別途実行します。
CLI の失敗時は hook が理由を stderr に出し、push / PR 作成は続行します。
失敗した HEAD はレビュー済みとして記録しません。

参考: [CodeRabbit auth login](https://docs.coderabbit.ai/cli/reference#auth-login)、
[sbx SSH port forwarding](https://docs.docker.com/ai/sandboxes/integrations/#port-forwarding)、
[CodeRabbit の料金・制限](https://docs.coderabbit.ai/management/plans)。

## Antigravity CLI

Antigravity CLI（`agy`）は Copilot などと同じく、起動後に非同期で導入します。
バージョンは `config/devcontainer/mise.toml` で管理し、通信先の `antigravity.google` /
`antigravity.goog` は `kits/antigravity/antigravity.yaml` で許可します。
モデル API（`*.googleapis.com`）は Balanced preset で許可されています。

ホストの `agy` は macOS のキーチェーンに認証情報を保存するため、sandbox には引き継げません。
T3 の sandbox では `mise run t3:cli` の **login → Antigravity** でログインできます（[docs/t3-code.md](t3-code.md)）。
それ以外の sandbox では、sandbox 内で次を実行し、表示された URL をホストのブラウザーで開いて、認可コードを貼り付けます。

```bash
agy login --no-browser
agy login --status
```

template と kit は sandbox の作成時に読み込まれます。既存の sandbox で使う場合は、
[sandbox を作り直す手順](#通常の-sandbox) に従い、`mise run sandbox:build-template <agent>` で template を作り直してから
`mise run sandbox:recreate <sandbox-name>` で作り直します。

## Claude sandbox の会話ログ

認証方式にかかわらず、選択したホストアカウントの `projects` を
sandbox の `/home/agent/.claude/projects` へ読み書き可能でマウントします。
保存先は `--config-dir` 指定を優先し、省略時は次の対応です。

| 起動時の選択          | ホスト側の保存先              |
| --------------------- | ----------------------------- |
| 既定・account1・OAuth | `~/.claude/projects`          |
| account2              | `~/.claude-account2/projects` |
| work3                 | `~/.claude-work3/projects`    |
| work3-2               | `~/.claude-work3-2/projects`  |

その他のアカウント ID は `--config-dir` を指定してください。
OAuth は従来どおり `--config-dir` と併用できず、`~/.claude/projects` を使います。
`CLAUDE_CONFIG_DIR` は sandbox 内で設定されます。ホスト側の同名環境変数は入力として使わないため、保存先は `--config-dir` または `--claude-account` で選択してください。
設定ディレクトリを共有する経路では、その中の `projects` を使い、追加 target マウントは作りません。
OAuth / `--no-config` では `/home/agent/.claude/projects` への追加マウントで永続化します。
追加マウントが明示的な read-only マウントと競合する場合はエラーで停止します。
`--no-config` でも会話ログの永続化は有効です。
既存の `projects` が symlink の場合は従来の共有先を使うため、アカウント間で同じ保存先になることがあります。

既存 sandbox は内部の会話ログと作業ファイルを退避してから、同じ起動引数に `--new` を付けて再作成します。
`mise run sandbox:recreate <sandbox名>` は `${XDG_STATE_HOME:-~/.local/state}/sbx-agent/<sandbox名>.sh` に作成時の呼び出し記録がある場合だけ使えます。記録がない場合は警告してスキップされるため、元のコマンドを一度 `--new` 付きで実行してください。

再作成時には、Claude テンプレート内の Codex のログインと、Codex テンプレート内の Claude のログインを、それぞれ同じ sandbox 名に引き継ぎます。対象は sandbox 内にファイルとして保存された認証です。退避ファイルはホスト側の `${XDG_STATE_HOME:-~/.local/state}/sbx-agent/environments/<sandbox名>/` に権限 `600` で一時保存し、復元後に削除します。作成に失敗し sandbox が存在しなければ、同じ名前で再実行すると退避ファイルから復元します。退避ファイルと sandbox が両方残った場合は自動復元を中止します。両方の認証と sandbox 内の必要なデータを安全に保存してから、退避ファイルを元の場所に残したまま既存 sandbox を削除し、同じ名前で再実行すると退避ファイルから復元できます。既存 sandbox の認証を使う場合は退避ファイルを安全な場所に移してから再接続し、必要に応じて副エージェントにログインし直してください。移動するだけでは退避した認証は復元されません。
`--new` は既存 sandbox を削除します。会話ログと作業ファイルを退避する前には実行しないでください。
退避ログは既存ファイルと衝突しないことを確認して移します。
再作成後は `/resume` または `claude --resume <セッションID>` で確認します。
会話ログだけでは sandbox 内の worktree や未コミット変更は復元されません。

マウントには [Docker の additionalWorkspaces](https://docs.docker.com/ai/sandboxes/configuration/environment-files/#additionalworkspaces) の `target` を使用します。

## 参考

- [Docker Sandboxes（製品ページ）](https://www.docker.com/products/docker-sandboxes/)
- [Docker Sandboxes ドキュメント](https://docs.docker.com/ai/sandboxes/)
- [リリースノート](https://docs.docker.com/ai/sandboxes/release-notes/) / [docker/sbx-releases](https://github.com/docker/sbx-releases)
- [sbx CLI リファレンス](https://docs.docker.com/reference/cli/sbx/)
- [環境ファイル（`sbxenv.yaml`）](https://docs.docker.com/ai/sandboxes/configuration/environment-files/)
- [kits（カスタマイズ）](https://docs.docker.com/ai/sandboxes/customize/)
- [docs/multi-worktree.md](multi-worktree.md) - multi-worktree との統合
- [docs/devcontainer.md](devcontainer.md) - 旧バックエンド（devcontainer）の仕組み
