# sbx・host の負荷監視と worktree の片付け

sandbox（sbx）と host の負荷を launchd が 5 分ごとに調べ、律速の処理があれば T3 Code の webhook で AI を起こす。
あわせて、T3 の予約タスクが毎時 sandbox の中で、マージ済みの worktree を片付ける。
PC ごとに [T3 での予約タスクの登録](#2-t3-に予約タスクを登録する) と [webhook URL の配置](#3-webhook-url-を置く) が要る。

## 構成

```text
launchd（5 分ごと）
  └─ ① sbx-load-monitor ── 異常あり ──▶ ② T3 の webhook タスク「sbx・host 負荷の交通整理」
                                           └─ スレッドに待機を頼む・止める候補を報告する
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

### ① 負荷監視が検知するもの

| 種類         | 条件                                                                           |
| ------------ | ------------------------------------------------------------------------------ |
| `contention` | push（lefthook の pre-push）・install が sandbox をまたいで 2 本以上同時に動く |
| `hang`       | push・install・test・typecheck・build の処理が 30 分以上続く                   |
| `stall`      | 15 分以上続く処理が、直近 5 分で CPU をほぼ使っていない                        |
| `overload`   | sandbox に重い処理があり、host の 1 分平均 load がコア数 × 2 を超える          |
| `host-load`  | ほかの検知が無いときに、5 分平均 load がコア数 × 2 を超える                    |
| `host-swap`  | swap 90% 以上（ほかの検知と同時でも出す）                                      |
| `host-mem`   | 空きメモリ 15% 未満（ほかの検知と同時でも出す）                                |

- webhook には `{signature, summary}` を POST する。直前に送ったものと同じ signature は 30 分間送らない（覚えるのは直前の 1 件だけ）。
- `-n` を付けると webhook を叩かず、判定結果を表示する（`~/.local/bin/sbx-load-monitor -n`）。
- ファイルの置き場所

  | 用途                      | パス                                     |
  | ------------------------- | ---------------------------------------- |
  | webhook URL（mode 600）   | `~/.config/sbx-load-monitor/webhook_url` |
  | 実行ログ・前回の CPU 時間 | `~/.local/state/sbx-load-monitor/`       |
  | launchd の出力            | `~/Library/Logs/sbx-load-monitor.log`    |

- launchd には shell の環境が無い。`MISE_ENV` が無いと mise の shim が `sbx` を解決できず、`sbx ls` が空になる。
  そのため LaunchAgent は `/bin/zsh -c` で起動し、`~/.zshenv` が `config/zsh/host-env.map` から導く `MISE_ENV` と PATH を使う。
  `sbx` が見つからないときは `monitor.log` に記録して終わる。

### ④ worktree の片付けの条件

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

## PC ごとの設定

前提: `sbx` を使う Mac で、`config/zsh/host-env.map` にその PC の行がある（[setup](setup.md)）。

### 1. LaunchAgent を入れる

```sh
mise bootstrap macos launchd-agents apply --dry-run
mise bootstrap macos launchd-agents apply
```

`mise bootstrap`（フル実行）でも入る。webhook URL を置くまでは、起動しても何もせずに終わる。

### 2. T3 に予約タスクを登録する

T3 Code の予約タスク（スレッドから頼むなら `schedule_task`）で、次の 2 つを登録する。
どちらも、結果を受け取るスレッドに紐づけ、`freshSession` を有効にする。

| タスク名                 | 指示文                                  | スケジュール                                                                                    |
| ------------------------ | --------------------------------------- | ----------------------------------------------------------------------------------------------- |
| sbx・host 負荷の交通整理 | `t3/scheduled-tasks/sbx-load-triage.md` | webhook。coalesceKey `{{body.signature}}`、coalesceWindowSeconds 1800、maxDeliveryAgeMinutes 10 |
| sandbox 片付け（毎時）   | `t3/scheduled-tasks/sandbox-cleanup.md` | interval 3600000（1 時間）                                                                      |

`sandbox-cleanup.md` は貼る前に次を置き換える。

- `<dotfiles>`: sandbox から見える dotfiles のパス（例: `/Users/<user>/dotfiles`。`sbx ls` の WORKSPACE に入っていること）
- 表の `<repo>` と `<sandbox>`: 片付ける repo と、それを担当する sandbox を 1 行ずつ。1 つの repo を複数の sandbox で片付けない

### 3. webhook URL を置く

1. 2 で登録した「sbx・host 負荷の交通整理」の webhook URL を控える
2. URL をファイルに保存する

   ```sh
   mkdir -p ~/.config/sbx-load-monitor
   (umask 077 && pbpaste > ~/.config/sbx-load-monitor/webhook_url)
   chmod 600 ~/.config/sbx-load-monitor/webhook_url
   ```

3. `~/.local/bin/sbx-load-monitor -n` で判定が出ることを確かめる
