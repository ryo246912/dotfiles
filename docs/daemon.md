# LaunchDaemon

root で定期実行する処理を、mise の `[bootstrap.macos.launchd.daemons]` で macOS の LaunchDaemon として入れる。
入れるときは `mise bootstrap macos launchd-daemons apply` を実行する（sudo のパスワードを尋ねられる）。

- 定義は `config-mac/mise/config.mac.toml` に書く。mise が `/Library/LaunchDaemons/dev.mise.<名前>.plist`（root:wheel 0644）を書き、system ドメインに読み込む。
- root で動かす処理は plist の `args` に埋め込み、ホーム配下のスクリプトを呼ばない。ユーザー権限のプロセスがそのスクリプトを書き換えるだけで、root でコードを動かせてしまうため。
- mise は `args` などの値を Tera テンプレートとして描画する。埋め込むスクリプトには `{#`・`{{`・`{%` を書かない（`${#配列[@]}` も `{#` を含む）。
- mise は設定から消した LaunchDaemon を片付けない。消すときは各節のアンインストール手順に従う。

| 名前                    | 役割                                                       |
| ----------------------- | ---------------------------------------------------------- |
| [mem-guard](#mem-guard) | メモリが膨らみ続けるプロセスを、しきい値を超えたら止め直す |

## mem-guard

決めておいたプロセスの footprint が、プロセスごとのしきい値を超えたら止める LaunchDaemon。止めたあとは、そのまま launchd・macOS の再起動に任せるか、アプリとして起動し直す。
[インストール](#インストール)を実行し、3 日ほど動かしたら[ログ](#ログの見方)に `warn: skip` が出ていないかを確かめる。

### 監視する対象

| プロセス（実行ファイル名） | 実行ユーザー         | しきい値 | 止めたあと                                                 | 膨らむ理由                                                |
| -------------------------- | -------------------- | -------- | ---------------------------------------------------------- | --------------------------------------------------------- |
| `mds`                      | root                 | 200MB    | `kill`（launchd が再起動する）                             | [Spotlight の mds](#spotlight-のメタデータサーバー-mds)   |
| `mds_stores`               | root                 | 200MB    | `kill`（launchd が再起動する）                             | 同上                                                      |
| `CursorUIViewService`      | ログイン中のユーザー | 1GB      | `kill`（macOS が必要なときに起動する）                     | [入力モードの表示](#入力モードの表示-cursoruiviewservice) |
| `Thaw`                     | ログイン中のユーザー | 1GB      | `restart:Thaw`（終了させてから `open -a Thaw` で起動する） | [メニューバー管理の Thaw](#メニューバー管理の-thaw-thaw)  |

止めたあとの起動は対象ごとに違う。`mds` と `CursorUIViewService` は OS が起動し直すので止めるだけでよいが、Thaw は普通のアプリなので、止めたら mem-guard が起動し直す。

#### Spotlight のメタデータサーバー `mds`

`mdutil -a -s` で索引作りを無効にしても、`mds` 本体のメモリが数 GB から十数 GB まで膨らむことがある。
SIP が有効だと `launchctl disable system/com.apple.metadata.mds` は効かず、`mds` を止めても launchd がすぐ再起動する。
そのため、膨らんだ時点で止めて、起動直後の状態（14MB ほど）に戻す。

- `mds_stores` は `mds` の下で索引を扱う worker。索引作りを無効にしているので、200MB を超えるのは異常とみなす。
- `corespotlightd` は対象にしない。ユーザーごとに動き、メール・メモなどアプリ内の検索を担う。肥大化は報告されておらず、止めるとアプリ内の検索に影響するため。

参考: SIP を無効にしないと `mds` を完全には止められないことは [Spotlight Indexing Running Wild](https://mjtsai.com/blog/2025/07/21/spotlight-indexing-running-wild/) に書かれている。

#### 入力モードの表示 `CursorUIViewService`

テキストカーソルの横に入力モード（英数・かな）を出す macOS のサービス。Caps Lock・入力ソースの切り替え・スリープ復帰のたびに見えないウインドウを残して膨らみ、21 日で 2.6GB になった。
この表示を止める設定（`redesigned_text_cursor` の無効化）にすれば膨らまないが、入力モードの表示も消える。表示を残したいので、膨らんだら止める。止めても、次にカーソルを表示するときに macOS が起動し直す。

参考: [CursorUIViewService の不具合と回避策](https://pasqualepillitteri.it/en/news/10733/cursoruiviewservice-mac-typing-lag-fix)、[Apple Developer Forums の報告](https://developer.apple.com/forums/thread/759802)

#### メニューバー管理の Thaw `Thaw`

メニューバーのアイコンを隠すアプリ（`/Applications/Thaw.app`、bundle id `com.stonerl.Thaw`）。Thaw 2.1.0 が 21 日で footprint 5.3GB（RSS は 118MB）になった。修正が入った Thaw 3 は macOS 27 が要るので、それまでは膨らんだら起動し直す。

参考: [Thaw のリリース](https://github.com/thaw-app/Thaw/releases)

### 構成

```text
launchd（system ドメイン、2 分ごと）
  └─ ① mem-guard ── ② footprint を測る ── しきい値超え ─┬─▶ ③ kill -TERM ──▶ launchd・macOS が起動し直す
                                                         ├─▶ ④ 終了させて起動し直す（restart）
                                                         └─▶ ⑤ ログ・kill の記録
```

| 番号 | 名称                        | ソース・場所                                                                                                     |
| ---- | --------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| ①    | LaunchDaemon（`mem-guard`） | `config-mac/mise/config.mac.toml` の `[bootstrap.macos.launchd.daemons.mem-guard]`                               |
| ②    | footprint の測定            | `top -l 1 -stats pid,mem` の `MEM` と、`ps -axo pid=,uid=,comm=` の実行ファイル名・所有者                        |
| ③    | 止める処理（`kill`）        | 同じ定義の `args` に埋め込んだ bash                                                                              |
| ④    | 起動し直す処理（`restart`） | 同上。`launchctl asuser` でログイン中のユーザーとして `osascript` と `open -a` を動かす                          |
| ⑤    | ログ・kill の記録           | `/var/log/mem-guard.log`（1MB で `.1` に回す）、`/var/db/mem-guard/<プロセス名>.<uid>.kills`（直近の kill 時刻） |

- ① の label は `dev.mise.mem-guard`、plist は `/Library/LaunchDaemons/dev.mise.mem-guard.plist`（root:wheel 0644）。対象の一覧も同じ plist の `EnvironmentVariables` に入るので、root が読む設定はすべて root しか書けない場所にある。
- ② は RSS ではなく `top` の `MEM`（phys_footprint）で測る。RSS は swap に追い出された分を含まず、Thaw のように 5.3GB に膨らんでも 118MB に見えるため。
- ② のプロセス名は `top` ではなく `ps` の実行ファイルのパスから取る。`top` の `COMMAND` は 16 文字で切れ、`CursorUIViewService` が `CursorUIViewServ` になるため。
- ② は名前に加えて所有者の uid も照合する。実行ユーザーが `console` の対象は、`/dev/console` の所有者（ログイン中のユーザー）のプロセスだけを止める。ログイン画面のときは対象から外す。

#### ユーザーのプロセスも 1 つの LaunchDaemon で見る理由

ユーザーのプロセス用に LaunchAgent を別に入れる案もあるが、採らない。

- LaunchAgent にすると、同じ処理を 2 つの定義に埋め込むことになり、片方だけ直すずれが起きる。ホーム配下のスクリプトを共有すれば 1 つで済むが、そのスクリプトを root の LaunchDaemon も読むことになり、ユーザー権限で root のコードを書き換えられる。
- root ならユーザーのプロセスも止められ、`launchctl asuser` でログイン中のユーザーのアプリも起動し直せる。
- 対象の一覧・ログ・kill の記録が 1 か所にまとまる。

#### 起動し直す流れ（④）

1. ログイン中のユーザーとして `osascript` でアプリに終了を頼む（10 秒で打ち切る）
2. 最大 10 秒、プロセスが終わるのを待つ
3. 終わらず、同じ PID がまだ同じ実行ファイル名・uid のプロセスなら `kill -TERM` で止める。5 秒たっても終わらなければ起動し直さず、ログに `warn: still running after TERM` と `error: failed` を残す
4. ログイン中のユーザーとして `open -a <アプリ名>` で起動する

`osascript` からアプリへの終了の依頼には、macOS の「オートメーション」の許可が要ることがある。LaunchDaemon から動かしたときに許可を尋ねる画面が出るか、許可が無いと失敗するかは未確認。失敗しても 3 で止めてから起動するので、起動し直す動きは変わらない。失敗したときはログに `warn: quit failed` が残る。
`kill -TERM` で止めると、アプリは保存していない内容を保存せずに終わる。文書を持つアプリを `restart` の対象にしない。

#### 暴走を防ぐ仕組み

対象ごとに、直近 30 分（`MEM_GUARD_WINDOW_SEC`）の kill が 3 回（`MEM_GUARD_MAX_KILLS`）に達したら、kill せずに `warn: skip` をログに残す。止められずに `error: failed` になった回も数えるので、止められない対象に同じ処理を繰り返さない。
30 分より古い kill は数えないので、間隔が空けば kill を再開する。ある対象が上限に達しても、ほかの対象は止め続ける。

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
   sudo launchctl print system/dev.mise.mem-guard | grep -E 'state|run interval|last exit code'
   ```

2. 止めずに判定だけを試す（しきい値を 1MB に下げ、kill の記録は試し用のディレクトリを使う。動いている対象ごとに `dry-run:` の行が出ることを確かめる）

   ```sh
   sudo env MEM_GUARD_DRY_RUN=1 MEM_GUARD_STATE_DIR=/var/db/mem-guard/test \
     MEM_GUARD_TARGETS="$(printf '%s\n' 'mds root 1 kill' 'CursorUIViewService console 1 kill' 'Thaw console 1 restart:Thaw')" \
     /bin/bash -c "$(plutil -extract ProgramArguments.2 raw /Library/LaunchDaemons/dev.mise.mem-guard.plist)"
   tail /var/log/mem-guard.log
   sudo rm -rf /var/db/mem-guard/test
   ```

3. Thaw を起動し直せることを試す（しきい値を 1MB に下げて 1 回だけ動かす。Thaw が一度終わり、最大約 25 秒で起動し直す）

   ```sh
   sudo env MEM_GUARD_TARGETS='Thaw console 1 restart:Thaw' MEM_GUARD_STATE_DIR=/var/db/mem-guard/test \
     /bin/bash -c "$(plutil -extract ProgramArguments.2 raw /Library/LaunchDaemons/dev.mise.mem-guard.plist)"
   tail -n 3 /var/log/mem-guard.log
   pgrep -lx Thaw
   sudo rm -rf /var/db/mem-guard/test
   ```

4. 今の footprint を見る

   ```sh
   top -l 1 -stats pid,mem,command | awk '$3 ~ /^(mds|mds_stores|CursorUIViewServ|Thaw)$/'
   ```

### ログの見方

1 行に 1 件、kill・スキップ・エラーだけを残す（`MEM_GUARD_DRY_RUN=1` のときは kill の代わりに `dry-run:` の行を残す）。しきい値以下のときは何も書かない。`restart` で起動し直したときも `kill` の行になり、`action=` で見分ける。

```text
2026-12-22T15:23:37+0900 kill name=mds pid=214 uid=0 mem_mb=14336 threshold_mb=200 action=kill
2026-12-22T15:25:37+0900 kill name=Thaw pid=83372 uid=501 mem_mb=5427 threshold_mb=1024 action=restart:Thaw
2026-12-22T15:27:37+0900 warn: skip name=mds pid=91234 uid=0 mem_mb=230 threshold_mb=200 action=kill (already 3 kills in 1800s)
```

日・対象ごとの kill とスキップの回数:

```sh
cat /var/log/mem-guard.log.1 /var/log/mem-guard.log 2>/dev/null \
  | awk '$2 == "kill" || $2 == "warn:" { for (i = 3; i <= NF; i++) if ($i ~ /^name=/) print substr($1, 1, 10), substr($i, 6), $2 }' \
  | sort | uniq -c
```

kill した時点の footprint の分布（しきい値の見直しに使う）:

```sh
cat /var/log/mem-guard.log.1 /var/log/mem-guard.log 2>/dev/null \
  | awk '$2 == "kill" { print $3, $6 }' | sed -E 's/name=([^ ]+) mem_mb=([0-9]+)/\1 \2/' | sort -k1,1 -k2,2n
```

### しきい値の調整

しきい値は対象ごとに決める。どの対象も、上げるのは `warn: skip` が出たときだけでよい。

- `kill` が 1 日に何回か出るだけなら、そのままでよい。
- `warn: skip` が出る → 起動し直した直後からしきい値を超えていて、30 分に 3 回の上限に当たっている。その間は止められないので、しきい値を上げる。

| 対象                  | 目安                                                                                                                                                                         |
| --------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `mds`・`mds_stores`   | Spotlight を使わないなら 100〜200MB。`warn: skip` が出たら 300〜500MB。50MB 未満にはしない（普段の動きでも頻繁に止め、起動し直すたびに CPU を使う）。                        |
| `mds`・`mds_stores`   | Spotlight を使うなら、普段でも 200MB を超えることがある。`kill` が 1 日に 3 回以上出て、`mem_mb` が 200〜400MB にそろうなら、普段の大きさを止めているのでしきい値を上げる。  |
| `CursorUIViewService` | 1GB。普段は数十 MB なので、1GB を超えたら膨らんでいるとみなせる。止めても入力モードの表示が消え、次にカーソルを出すときに戻るだけなので、気になるなら 512MB まで下げてよい。 |
| `Thaw`                | 1GB。止めるとメニューバーのアイコンが並び直すので、起動し直す回数を減らしたいなら 2GB に上げる。                                                                             |

変えるときの手順:

1. `~/dotfiles/config-mac/mise/config.mac.toml` の `MEM_GUARD_TARGETS` を編集する。1 行に 1 対象を、`<実行ファイル名> <実行ユーザー> <しきい値MB> <止めたあと>` の順に空白で区切って書く

   ```toml
   [bootstrap.macos.launchd.daemons.mem-guard.environment]
   MEM_GUARD_TARGETS = """
   mds                 root    500  kill
   mds_stores          root    500  kill
   CursorUIViewService console 1024 kill
   Thaw                console 2048 restart:Thaw
   """
   ```

2. 再び apply する（sudo のパスワードを尋ねられる）

   ```sh
   mise bootstrap macos launchd-daemons apply
   ```

各欄に書けるもの:

| 欄             | 書けるもの                                                                                                     |
| -------------- | -------------------------------------------------------------------------------------------------------------- |
| 実行ファイル名 | `ps -axo comm=` のパスの最後の部分。英数字と `_.-` だけ（空白を含む名前は扱わない）                            |
| 実行ユーザー   | `root`、または `console`（ログイン中のユーザー）                                                               |
| しきい値MB     | 正の整数                                                                                                       |
| 止めたあと     | `kill`、または `restart:<アプリ名>`（実行ユーザーが `console` のときだけ。アプリ名は英数字と空白・`_.-` だけ） |

`#` で始まる行と空行は読み飛ばす。`MEM_GUARD_MAX_KILLS`・`MEM_GUARD_WINDOW_SEC` も同じ `environment` に足すと変えられる（正の整数）。実行ファイル名と実行ユーザーが同じ行は 1 つだけ書ける。書き方を間違えた行や重複した行が 1 つでもあると、ログに `error:` を残して何も止めない。

### アンインストール

mise は設定から消した LaunchDaemon を片付けないので、手で消す。

1. `config-mac/mise/config.mac.toml` から `[bootstrap.macos.launchd.daemons.mem-guard]` と `[bootstrap.macos.launchd.daemons.mem-guard.environment]` を消す
2. 登録とファイルを消す

   ```sh
   sudo launchctl bootout system/dev.mise.mem-guard
   sudo rm /Library/LaunchDaemons/dev.mise.mem-guard.plist
   sudo rm -rf /var/db/mem-guard /var/log/mem-guard.log /var/log/mem-guard.log.1
   ```

設定を残したまま止めると、次の `mise bootstrap` で再び入る。
