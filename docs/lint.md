# ShellCheck による検査

`mise run lint:shellcheck` は ShellCheck 0.12.0 で Git 管理下の `*.sh` を検査する。
`git ls-files -z` の NUL 区切りの出力を `xargs -0` で渡すため、空白・非 ASCII 文字・先頭の `#` を含むパスもそのまま検査する。

## 対象範囲

対象は拡張子が `.sh` のファイルだけ。shebang による探索は行わないため、
`local/bin/sbx-agent` や `config/sbx/scripts/crit` などの拡張子なしスクリプト、
`.bash`・`.zsh` は対象外。ShellCheck の初期導入では既存の `lint:shell` と同じ
ファイル範囲に限定し、拡張子なしスクリプトへの検査拡大は別途扱う。

## 実行経路

- リポジトリの `lint:all` に含まれる。
- リポジトリの pre-push と CI は `**/*.sh` の変更時に実行する。
  拡張子なしスクリプトだけの変更では ShellCheck は起動しない。
- グローバルの `mise run lint:shellcheck` は、現在のリポジトリを対象に手動実行する。
  グローバルの `lint:all` には含まれない。

書式確認の `lint:shell`（shfmt）は別タスクで、リポジトリの `lint:all` には含まれない。
その hook での強制は AI 用 sandbox に限定する。
