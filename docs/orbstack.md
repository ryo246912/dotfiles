# OrbStack

macOS のコンテナ実行環境として OrbStack を導入する。`mise bootstrap dotfiles apply` で `[bootstrap.packages]` の `brew-cask:orbstack` が入り、`mise run orbstack:check` で amd64 イメージと docker.sock の bind mount を使う compose を起動できる状態かを確認できる。
導入（`mise bootstrap packages apply brew-cask:orbstack`）は Mac 実機で確認済み（mise 2026.12.8、OrbStack 2.2.5）。`orbstack:check` は Docker Desktop が動く Mac で「OrbStack を向いていない」を NG と判定し、amd64 の実行と docker.sock を ok と判定することを確認した。OrbStack.app を起動した後の挙動（Docker の切り替え、Rosetta）は未検証。次は「導入」の手順 1〜2 を Mac で実行する。

## 導入

1. dotfiles を適用する。orbstack の cask は app と completion だけを持ち、sudo は不要。非対話のバックグラウンド実行（`nohup ... </dev/null`）でも最後まで完了する。

   ```bash
   mise bootstrap dotfiles apply
   ```

2. OrbStack.app を一度起動して初期設定（Docker の有効化）を済ませ、確認タスクを実行する。

   ```bash
   mise run orbstack:check
   ```

### 前提

macOS 14 以降が必要（cask の要件）。この dotfiles の mac は Apple Silicon のみを対象にしている。

### Docker Desktop との併用と移行

導入だけなら Docker Desktop と共存できる。`docker` コマンドの link は `/usr/local/bin` にあり、Docker Desktop が作ったものが残る。OrbStack.app の初回起動で link が置き換わる場合があるため、起動する前に Docker Desktop のコンテナを使う作業（devcontainer など）が走っていないことを確認する。sbx は Docker Desktop を使わない。

既存のコンテナ・ボリューム・イメージは自動では引き継がれない。引き継ぐ場合は OrbStack の初回起動後に次を実行する。Docker Desktop を外す場合は、移行を確認してから `brew uninstall --cask docker-desktop` を実行する。

```bash
orbctl docker migrate
```

## compose プロジェクトを起動する前提

amd64 イメージや docker.sock の bind mount を使う compose プロジェクトを動かすときに、OrbStack で効いてくる前提は次のとおり。`mise run orbstack:check` が表の 1・2 行目を確認する。

| 前提                                 | OrbStack での扱い                                                                             |
| ------------------------------------ | --------------------------------------------------------------------------------------------- |
| `platform: linux/amd64`              | Rosetta で実行する。`orb config set rosetta true` が必要（既定の有効状態は未確認）            |
| `/var/run/docker.sock` の bind mount | OrbStack の docker context に向いていれば使える                                               |
| 外部ネットワーク（`external: true`） | 事前に `docker network create` が必要。作成する Makefile などを経由せず直接 up すると失敗する |
| ホストのポート                       | Docker Desktop と同じポートを使う。他のツールが使っていないことを確認する                     |

## Docker Desktop 前提の記述

`docs/docker-sandboxes.md` には、Docker Desktop の Memory limit やディスク上限を前提にした数値と手順が残っている。OrbStack ではこれらの設定画面が異なるため、読み替える。`tasks/sandbox.toml` のエラーメッセージは両方に対応する文面に変更済み。
