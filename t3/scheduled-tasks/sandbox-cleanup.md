host で `sbx ls` を実行し、起動中の sandbox を一覧にする。各 sandbox に対して、`sbx exec <名前> -- bash -lc '<コマンド>' </dev/null`（実際の書式は `sbx --help` で確認する）で次を実行し、完了を待って出力を読む。

- 下の表の repo ごとに、担当の sandbox だけで `<dotfiles>/local/bin/cleanup-merged-worktrees <repo>` を実行する。worktree の片付けは repo ごとに 1 か所だけで行う。

  | repo     | 担当の sandbox |
  | -------- | -------------- |
  | `<repo>` | `<sandbox>`    |

- それ以外の sandbox では、その sandbox の / の空きを `df -h /` で見る。5G 未満のときだけ、repo 外のキャッシュを `uv cache clean --cache-dir "$HOME/.cache/uv"`、`npm cache clean --force --cache "$HOME/.npm"`、`pnpm cache delete '*' --config.cache-dir="$HOME/.cache/pnpm"` で消す（`rm` は使わない）。
- 停止中の sandbox は起動しない。スキップして報告する。
- スクリプト以外の方法で worktree を消さない。git worktree prune / gc / repair、rm、repo 直下での git clean は使わない。
- 失敗した場合は、原因を報告するだけにする。回避や手動での削除はしない。
- 結果は日本語で短く報告する: sandbox ごとに、片付けた worktree、FAIL、/ の空き。最後に host の空き。
