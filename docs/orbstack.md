# OrbStack

macOS のコンテナ実行環境として OrbStack を導入する。`[bootstrap.packages]` の `brew-cask:orbstack` で導入し、`mise run orbstack:check` で amd64 イメージと docker.sock の bind mount を使う compose を起動できる状態かを確認できる。

## 導入

1. 設定を配置する。`dotfiles apply` は設定ファイルを配置するだけで、cask は入らない。

   ```bash
   mise bootstrap dotfiles apply
   ```

2. OrbStack を導入する。sudo は不要で、非対話のバックグラウンド実行（`nohup ... </dev/null`）でも最後まで完了する。cask は `auto_updates` を宣言し、`binary` として `orb` / `orbctl` などを Homebrew prefix の `bin`（Apple Silicon では `/opt/homebrew/bin`）に link する。

   ```bash
   mise bootstrap packages apply brew-cask:orbstack
   ```

3. Docker Desktop のコンテナ（devcontainer など）を `docker stop` などで停止する。OrbStack.app の初回起動で `docker` コマンドの link が置き換わる可能性があるため、起動前に止める。
4. OrbStack.app を一度起動して初期設定（Docker の有効化）を済ませ、確認タスクを実行する。

   ```bash
   mise run orbstack:check
   ```

### 前提

macOS 14 以降が必要（cask の要件）。Rosetta に関する記述は Apple Silicon の Mac を前提にしている。

### Docker Desktop との併用と移行

導入だけなら Docker Desktop と共存できる。`docker` コマンドの link は `/usr/local/bin` にあり、Docker Desktop が作ったものが残る。OrbStack.app の初回起動で link が置き換わる場合がある（導入手順 3）。sbx は Docker Desktop を使わない。

既存のコンテナ・ボリューム・イメージは自動では引き継がれない。引き継ぐ場合は OrbStack の初回起動後に次を実行する。Docker Desktop を外す場合は、移行を確認してから `brew uninstall --cask docker-desktop` を実行する。

```bash
orbctl docker migrate
```

## compose プロジェクトを起動する前提

amd64 イメージや docker.sock の bind mount を使う compose プロジェクトを動かすときに、OrbStack で効いてくる前提は次のとおり。`mise run orbstack:check` は表の 1 行目を「amd64 コンテナを実行できるか」まで、2 行目を「`/var/run/docker.sock` が OrbStack を指しているか」まで確認する。Rosetta の有効状態と速度は確認しない。

| 前提                                 | OrbStack での扱い                                                                             |
| ------------------------------------ | --------------------------------------------------------------------------------------------- |
| `platform: linux/amd64`              | Rosetta が有効なら Rosetta で実行する。`orb config set rosetta true` の要否と既定値は未確認   |
| `/var/run/docker.sock` の bind mount | OrbStack の docker context に向いていれば使える                                               |
| 外部ネットワーク（`external: true`） | 事前に `docker network create` が必要。作成する Makefile などを経由せず直接 up すると失敗する |
| ホストのポート                       | OrbStack に切り替えた後も同じポートを使う。併用中は衝突するため、Docker Desktop を停止する    |

## Docker Desktop 前提の記述

`docs/docker-sandboxes.md` には、Docker Desktop の Memory limit やディスク上限を前提にした数値と手順が残っている。OrbStack ではこれらの設定画面が異なるため、読み替える。`tasks/sandbox.toml` のエラーメッセージは両方に対応する文面に変更済み。
