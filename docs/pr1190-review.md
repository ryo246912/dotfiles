# PR #1190 レビュー対応

対象: https://github.com/ryo246912/dotfiles/pull/1190

以下は 2026-12-08 の記録。lock 方式の最新状態は末尾の 2026-12-22 の追記を参照。

比較元 main: `ee531ed26813c16870112708b7c91edbccfb55cb`。取得時の PR head: `4399fef8cad77e60bc72aa67a5576299b7fb3591`。
レビュー本文・会話・インラインと返信を全ページ取得し、24スレッドの内側のコメントにも次ページがないことを確認した。

## 処置

出典欄の数値は PR 内の `discussion_r<ID>`。同じ指摘を再掲したレビュー本文も、対応先は同じ行である。

| 項目 | 種類・出典 ID                                                     | 指摘                                                                 | 取得時の状態           | 処置・根拠                                                                                                                         |
| ---- | ----------------------------------------------------------------- | -------------------------------------------------------------------- | ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| 1    | inline 3653597927                                                 | port 占有による永久 skip                                             | 解決済み               | 返信のみ。現行は CockroachDB への直接接続で proxy を使わない                                                                       |
| 2    | inline 3653602964                                                 | proxy listener 所有者                                                | 解決済み               | 返信のみ。proxy が現コードにない                                                                                                   |
| 3    | inline 3653608362                                                 | monotonic timer の Persistent                                        | 解決済み               | 確認のみ。Persistent 宣言はなく停止中の補填を約束しない                                                                            |
| 4    | inline 3653608366                                                 | ログ先の準備                                                         | 解決済み               | 修正した。両ドキュメントの apply 前に mkdir を記載                                                                                 |
| 5    | inline 3653608367                                                 | machine 名の条件                                                     | 解決済み               | 修正した。現行 zsh テンプレートと同じ HOST_ENV 条件へ統一                                                                          |
| 6    | inline 3653608370                                                 | proxy 一時ログ漏れ                                                   | 解決済み               | 確認のみ。proxy 一時ログ自体がない                                                                                                 |
| 7    | inline 3653608372                                                 | nc 未導入                                                            | 未解決、bot が最終発言 | 返信のみ。現行 task は nc を呼ばない                                                                                               |
| 8    | inline 3653618162                                                 | launchd の ~ 展開                                                    | 解決済み               | 確認のみ。ドキュメントは mise が展開すると説明                                                                                     |
| 9    | inline 3653618163                                                 | fresh setup のログ先                                                 | 未解決、bot が最終発言 | 修正した。docs/mise.md にも mkdir を apply 前に追加                                                                                |
| 10   | inline 3653620986                                                 | PID 再利用                                                           | 解決済み               | 確認のみ。PID と起動時刻を比較する                                                                                                 |
| 11   | inline 3653628714、返信 3653637602                                | proxy listener race                                                  | 未解決、作者が最終発言 | 返信のみ。旧実装の説明を置き換え、現行の直接接続を根拠に回答                                                                       |
| 12   | inline 3653628717                                                 | PID だけの生存確認                                                   | 解決済み               | 確認のみ。起動時刻も比較                                                                                                           |
| 13   | inline 3653628718                                                 | owner 記録前の取得レース                                             | 解決済み               | 確認のみ。完成した owner file を hardlink で公開                                                                                   |
| 14   | inline 3653647361                                                 | 長時間の live lock の回収                                            | 解決済み               | 修正した。24h でも生存 owner の lock は保持                                                                                        |
| 15   | inline 3654407670                                                 | lstart の秒精度                                                      | 解決済み               | 確認のみ。PID と lstart の一致で所有者を判断。経過時間のみでは live lock を回収しない方針を優先                                    |
| 16   | inline 3654407672                                                 | token のみの不完全 lock                                              | 解決済み               | 確認のみ。owner を一時ファイルへ完成させて公開                                                                                     |
| 17   | inline 3654412706                                                 | 空 directory lock                                                    | 解決済み               | 確認のみ。directory に owner を後書きする方式ではない                                                                              |
| 18   | inline 4179723627                                                 | owner 初期化途中の奪取                                               | 解決済み               | 確認のみ。hardlink で公開                                                                                                          |
| 19   | inline 4179744246                                                 | systemd service と timer の分離                                      | 解決済み               | 確認のみ。service と timer を別 entry に維持                                                                                       |
| 20   | inline 4179744249                                                 | stale 回収の並行実行                                                 | 解決済み               | 確認のみ。reclaim directory による直列化を維持                                                                                     |
| 21   | inline 4179744252                                                 | source deploy 前の service apply                                     | 解決済み               | 修正した。clean な ~/dotfiles からの apply を明記                                                                                  |
| 22   | inline 4179755502                                                 | mac overlay の TLS CA                                                | 解決済み               | 確認のみ。LaunchAgent と docs の例で MISE_ENV=mac                                                                                  |
| 23   | inline 4179755506                                                 | BSD find 非互換                                                      | 解決済み               | 確認のみ。GNU の maxdepth を使わない                                                                                               |
| 24   | inline 4179755510                                                 | XDG_STATE_HOME の既定値                                              | 解決済み               | 確認のみ。HOME/.local/state を記載                                                                                                 |
| 25   | (本文) CodeRabbit 会話 IC_kwDOI3FQOM8AAAABLyJwhw                  | acquisition/recovery/cleanup と manual writer、rollback の hardening | スレッドなし           | 修正した。live lock の期限回収を削除。hardlink 公開・回収直列化・owner 確認 cleanup は維持。manual writer の共通 lock 化は行わない |
| 26   | (本文) Cubic PRR_kwDOI3FQOM8AAAABHRMySA                           | ログ先の準備                                                         | スレッドなし           | 項目9と同じ修正                                                                                                                    |
| 27   | (本文) Cubic PRR_kwDOI3FQOM8AAAABHRNXSQ、PR 本文 Greptile summary | listener race の再掲                                                 | スレッドなし           | 項目11と同じ返信                                                                                                                   |
| 28   | (本文) その他のレビューサマリー                                   | actionable 件数、all addressed、rate limit、レビュー実行情報         | スレッドなし           | 確認のみ。独立した追加の具体的指摘なし                                                                                             |

## base との統合

main の Hammerspoon 削除を維持し、LaunchAgent 追加だけを残した。main の history-watch 用 user service を変更しない。
定期実行は interval/timer を必要とするため OS 別の bootstrap 設定を維持する。旧 mise daemon や Fly proxy は復活させない。

## 検証

- モック: 24h 超の live lock を保持して push しない、dead owner を回収、machine 名と引数・URL の引き渡し、push の失敗コード17の伝搬、通常完了・失敗時の cleanup、重複起動で push は1回。
- task の bash 構文、TOML parse、taplo、oxfmt、secretlint、git diff --check を確認。
- mise bootstrap dotfiles diff を worktree で実行。apply は実施しない。~/dotfiles に既存の未コミット変更があり、worktree からの配置は禁止されているため。
- Linux の systemd dry-run は終了コード0だが、この sandbox には user manager がなく生成・ロードの実証にはならない。macOS launchd の実機確認も未実施。
- 実セッションの index/push を実行せず、既存の sync.lock と稼働プロセスは保全。

## 教訓照合

| 読んだ教訓                           | 結果     | 対応                                       |
| ------------------------------------ | -------- | ------------------------------------------ |
| setup-prerequisite-coverage          | 該当あり | mkdir を apply 前に配置                    |
| env-variable-contract                | 該当あり | HOST_ENV 条件と MISE_ENV=mac を照合        |
| shell-failure-propagation            | 該当なし | mock の失敗コード伝搬を確認                |
| resource-identity-validation         | 該当なし | proxy/転送の再利用なし                     |
| tool-version-constraints             | 該当なし | 新しい schema や最低バージョンを追加しない |
| update-all-references-on-replacement | 該当あり | zsh テンプレートの参照を現在のパスへ更新   |

ログ先の前提と live lock 保持の観察を共有 agent-lessons inbox に記録。同期・index の重複起動は行わない。

## 2026-12-22 の追加指摘

比較元 main: `ec85c1b297af627a4c7062c1deb142519ae3c5f2`。取得時の PR head: `7c92eb17e5d66736bb72ba81ba820837eee4a28d`。

| 項目 | 種類・出典                                                                                                                  | 取得時の状態           | 処置・根拠                                                                                                                                           |
| ---- | --------------------------------------------------------------------------------------------------------------------------- | ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| 28   | [inline 4849548555](https://github.com/ryo246912/dotfiles/pull/1190#discussion_r4849548555)、CodeRabbit レビュー本文 item 1 | 未解決、bot が最終発言 | 修正した。service に `start = false` と `wanted_by = []` を指定し、docs/mise.md の設定例も同期。timer 定義は維持。                                   |
| 29   | [inline 4849548572](https://github.com/ryo246912/dotfiles/pull/1190#discussion_r4849548572)、CodeRabbit レビュー本文 item 2 | 未解決、bot が最終発言 | 修正した。TTL による回収を削除し、Python 標準の `fcntl.flock` を push 自身に継承。停止中も lock を保持し、終了時に OS が解放する。                   |
| 30   | [(本文) CodeRabbit レビュー item 3](https://github.com/ryo246912/dotfiles/pull/1190#pullrequestreview-6251682245)           | スレッドなし           | 修正した。通常取得も異常終了後の取得も同じ inode への OS lock を使用し、取得・解放時に file を削除しない。回収と通常取得を競合させる分岐自体を削除。 |

旧表の項目 10、12〜18、20、25 の PID・起動時刻・hardlink・reclaim に関する説明は、現在は上記の OS lock に置き換わった。手動の `push:remote` は従来どおり別経路である。

### 検証

- 実際の task 本文を bash で実行し、`agentsview` だけをモックに差し替えた。実セッションの index/push は実行していない。
- exec 後の lock 継承を確認。所有者を SIGSTOP し、mtime を古くした状態で 24 同時起動しても push は 1 件だけ。SIGCONT 後に正常終了。
- SIGKILL 後の次の起動が成功し、lock file の inode が変わらないことを確認。失敗コード 17 の伝搬と、その後の再取得も成功。
- 通常取得と終了を競合させる 90 起動で重複 push なし。引数・URL・明示 machine 名・host-env.map の fallback を確認。
- `bash -n`、TOML parse、taplo、oxfmt、secretlint を実行。リポジトリへテストファイルは追加していない。
- `mise bootstrap dotfiles diff` を確認。`~/dotfiles` は既存の keybindings.json の変更を含むため apply せず保全した。macOS と systemd user manager の実サービス起動は未検証。

### 教訓照合

上記 main と検証対象 head、および未コミット差分を照合した。

| 本文まで読んだ教訓                            | 結果     | 対応                                                                        |
| --------------------------------------------- | -------- | --------------------------------------------------------------------------- |
| bsd-gnu-command-portability                   | 該当なし | BSD/GNU の mtime 判定を削除。Python 標準の macOS/Linux 共通機構を使用。     |
| config-sync-across-files / doc-behavior-drift | 該当あり | timer 専用設定と lock 方式を設定例・説明へ反映。                            |
| connection-uri-and-secrets                    | 該当なし | URL は環境変数のまま継承し、argv・ログへ出さない。                          |
| shell-failure-propagation                     | 該当なし | exec で push の失敗コードをそのまま返す。                                   |
| update-all-references-on-replacement          | 該当あり | docs/agentsview.md の PID lock 説明を更新し、旧レビュー表の適用時点を明記。 |
| tool-invocation-semantics                     | 該当なし | mise の公式 reference で start/wanted_by の意味を確認。                     |

採用した 3 件の教訓を共有 agent-lessons inbox に記録した。
