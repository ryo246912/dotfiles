# LaunchDaemon

root で定期実行する処理を、mise の `[bootstrap.macos.launchd.daemons]` で macOS の LaunchDaemon として入れる。
入れるときは `mise bootstrap macos launchd-daemons apply` を実行する（sudo のパスワードを尋ねられる）。

- 定義は `config-mac/mise/config.mac.toml` に書く。mise が `/Library/LaunchDaemons/dev.mise.<名前>.plist`（root:wheel 0644）を書き、system ドメインに読み込む。
- root で動かす処理は plist の `args` に埋め込み、ホーム配下のスクリプトを呼ばない。ユーザー権限のプロセスがそのスクリプトを書き換えるだけで、root でコードを動かせてしまうため。
- mise は設定から消した LaunchDaemon を片付けない。消すときは各節のアンインストール手順に従う。

| 名前                    | 役割                                    |
| ----------------------- | --------------------------------------- |
| [mds-guard](#mds-guard) | Spotlight の `mds` が肥大化したら止める |

## mds-guard

Spotlight のメタデータサーバー（`mds`）の footprint が 200MB を超えたら止める LaunchDaemon。
[インストール](#インストール)を実行し、3 日ほど動かしたら[ログ](#ログの見方)に `warn: skip` が出ていないかを確かめる。

`mdutil -a -s` で索引作りを無効にしても、`mds` 本体のメモリが数 GB から十数 GB まで膨らむことがある。
SIP が有効だと `launchctl disable system/com.apple.metadata.mds` は効かず、`mds` を止めても launchd がすぐ再起動する。
そのため、膨らんだ時点で止めて、起動直後の状態（14MB ほど）に戻す。

### 構成

```text
launchd（system ドメイン、2 分ごと）
  └─ ① mds-guard ── ② footprint を測る ── しきい値超え ──▶ ③ kill -TERM ──▶ launchd が mds を再起動
                                                          └─ ④ ログに記録
```

| 番号 | 名称                        | ソース・場所                                                                                  |
| ---- | --------------------------- | --------------------------------------------------------------------------------------------- |
| ①    | LaunchDaemon（`mds-guard`） | `config-mac/mise/config.mac.toml` の `[bootstrap.macos.launchd.daemons.mds-guard]`            |
| ②    | footprint の測定            | `top -l 1 -stats pid,mem,command` の `MEM`                                                    |
| ③    | 止める処理                  | 同じ定義の `args` に埋め込んだ bash                                                           |
| ④    | ログ・kill の記録           | `/var/log/mds-guard.log`（1MB で `.1` に回す）、`/var/db/mds-guard/kills`（直近の kill 時刻） |

- ① の label は `dev.mise.mds-guard`、plist は `/Library/LaunchDaemons/dev.mise.mds-guard.plist`（root:wheel 0644）。
- ② は RSS ではなく `top` の `MEM`（phys_footprint）で測る。RSS は swap に追い出された分を含まず、14GB に膨らんでも小さく見えるため。

#### 監視する対象

| プロセス         | 既定   | 理由                                                                                                                       |
| ---------------- | ------ | -------------------------------------------------------------------------------------------------------------------------- |
| `mds`            | 対象   | 肥大化しているプロセス。                                                                                                   |
| `mds_stores`     | 対象   | `mds` の下で索引を扱う worker。索引作りを無効にしているので、200MB を超えるのは異常とみなす。                              |
| `corespotlightd` | 対象外 | ユーザーごとに動き、メール・メモなどアプリ内の検索を担う。肥大化は報告されておらず、止めるとアプリ内の検索に影響するため。 |

`MDS_GUARD_TARGETS` に空白区切りで並べると変えられる（16 文字以内のプロセス名）。

#### 暴走を防ぐ仕組み

直近 30 分（`MDS_GUARD_WINDOW_SEC`）の kill が 3 回（`MDS_GUARD_MAX_KILLS`）に達したら、kill せずに `warn: skip` をログに残す。
30 分より古い kill は数えないので、間隔が空けば kill を再開する。

### インストール

前提: `~/dotfiles` に本設定が入っている（`~/.config/mise/config.mac.toml` が `config-mac/mise/config.mac.toml` への symlink）。

```sh
mise bootstrap macos launchd-daemons apply --dry-run
mise bootstrap macos launchd-daemons apply
```

plist の書き込みと `launchctl` に root が要るので、mise が sudo のパスワードを尋ねる。`mise bootstrap`（フル実行）でも入る。

### 動作確認

1. 登録されたことを確かめる

   ```sh
   mise bootstrap macos launchd-daemons status
   sudo launchctl print system/dev.mise.mds-guard | grep -E 'state|run interval|last exit code'
   ```

2. kill せずに判定だけを試す（しきい値を 1MB に下げ、`dry-run:` の行が出ることを確かめる）

   ```sh
   sudo env MDS_GUARD_DRY_RUN=1 MDS_GUARD_THRESHOLD_MB=1 /bin/bash -c \
     "$(plutil -extract ProgramArguments.2 raw /Library/LaunchDaemons/dev.mise.mds-guard.plist)"
   tail /var/log/mds-guard.log
   ```

3. 今の footprint を見る

   ```sh
   top -l 1 -stats pid,mem,command | awk '$3 == "mds" || $3 == "mds_stores"'
   ```

### ログの見方

1 行に 1 件、kill・スキップ・エラーだけを残す。しきい値以下のときは何も書かない。

```text
2026-12-22T15:23:37+0900 kill pid=214 name=mds mem_mb=14336 threshold_mb=200
2026-12-22T15:25:37+0900 warn: skip pid=91234 name=mds mem_mb=230 threshold_mb=200 (already 3 kills in 1800s)
```

日ごとの kill とスキップの回数:

```sh
awk '$2 == "kill" || $2 == "warn:" { print substr($1, 1, 10), $2 }' /var/log/mds-guard.log.1 /var/log/mds-guard.log 2>/dev/null \
  | sort | uniq -c
```

kill した時点の footprint の分布（しきい値の見直しに使う）:

```sh
grep -h ' kill ' /var/log/mds-guard.log.1 /var/log/mds-guard.log 2>/dev/null \
  | sed -E 's/.*name=([^ ]+) mem_mb=([0-9]+).*/\1 \2/' | sort -k1,1 -k2,2n
```

### しきい値の調整

Spotlight を使わないなら、しきい値は 100〜200MB で十分。上げるのは `warn: skip` が出たときだけでよい。

- 索引作りを無効にしているので、`mds` を止めて失うのは検索の一時的なキャッシュだけ。再起動すると 14MB ほどに戻る。
- `kill` が 1 日に何回か出るだけなら、そのままでよい。
- `warn: skip` が出る → 再起動の直後からしきい値を超えていて、30 分に 3 回の上限に当たっている。その間は止められないので、300〜500MB に上げる。
- 50MB 未満にはしない。普段の動きでも頻繁に kill し、再起動のたびに CPU を使ってログも増える。

Spotlight を使う場合は、普段の `mds` も 200MB を超えることがある。`kill` が 1 日に 3 回以上出て、`mem_mb` が 200〜400MB にそろうなら、普段の大きさを止めているのでしきい値を上げる。

変えるときの手順:

1. `~/dotfiles/config-mac/mise/config.mac.toml` の `environment` を編集する

   ```toml
   environment = { MDS_GUARD_THRESHOLD_MB = "500", MDS_GUARD_TARGETS = "mds mds_stores" }
   ```

2. 再び apply する（sudo のパスワードを尋ねられる）

   ```sh
   mise bootstrap macos launchd-daemons apply
   ```

`MDS_GUARD_MAX_KILLS`・`MDS_GUARD_WINDOW_SEC` も同じ `environment` に足すと変えられる。値は正の整数だけを受け付け、それ以外はログに `error:` を残して何もしない。

### アンインストール

mise は設定から消した LaunchDaemon を片付けないので、手で消す。

1. `config-mac/mise/config.mac.toml` から `[bootstrap.macos.launchd.daemons.mds-guard]` を消す
2. 登録とファイルを消す

   ```sh
   sudo launchctl bootout system/dev.mise.mds-guard
   sudo rm /Library/LaunchDaemons/dev.mise.mds-guard.plist
   sudo rm -rf /var/db/mds-guard /var/log/mds-guard.log /var/log/mds-guard.log.1
   ```

設定を残したまま止めると、次の `mise bootstrap` で再び入る。

参考: SIP を無効にしないと `mds` を完全には止められないことは [Spotlight Indexing Running Wild](https://mjtsai.com/blog/2025/07/21/spotlight-indexing-running-wild/) に書かれている。
