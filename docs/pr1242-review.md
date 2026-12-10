# PR #1242 の再検証

対象 head: `1eb09e392e55d6a66df8d81eba387b263d957eef`。
取り込んだ base: `ee531ed26813c16870112708b7c91edbccfb55cb`。

main は現在も zinit を使っているため、sheldon への移行を維持する。
chezmoi から mise bootstrap への移行後の `config/` に設定を配置し、旧 `dot_config/` を復活させない。
新しいツールの宣言は `config/mise/config.toml` に置く。

| 項目                                         | 出典                                                                                 | 処置                       | 根拠                                                                                  |
| -------------------------------------------- | ------------------------------------------------------------------------------------ | -------------------------- | ------------------------------------------------------------------------------------- |
| defer 関数が無い場合にプラグインが読まれない | [3709276704](https://github.com/ryo246912/dotfiles/pull/1242#discussion_r3709276704) | 修正済みの実装を維持・検証 | 生成された source を defer 関数なしで実行し、autosuggestions と autopair の定義を確認 |
| profile 変更時に古いキャッシュを使う         | [3709276705](https://github.com/ryo246912/dotfiles/pull/1242#discussion_r3709276705) | 修正済みの実装を維持・検証 | default と macos のキャッシュおよび生成回数を検証                                     |
| cubic レビュー本文                           | PR のレビュー一覧                                                                    | 指摘なし                   | 全報告項目の対応済みという本文と上記2件を照合                                         |
| CodeRabbit 会話本文                          | PR の会話一覧                                                                        | レビュー未完了             | rate limit の通知であり、コード指摘は含まれない                                       |

キャッシュの一時ファイルは並行起動ごとに分け、生成失敗時は既存キャッシュを保持する。
`sheldon lock --update` の結果にも追従するよう profile ごとの lock 更新日時を検査する。
Docker 補完は compinit の後に初回生成されるため、生成直後に compdef で登録する。
Renovate は rev の隣の branch 注記を読み、master と main を別々に追跡する。

## 検証

- sheldon 0.8.5 を導入し、全7プラグインの固定 tag/rev を実際に取得。default と macos の source 生成が成功。
- 隔離 HOME の対話 zsh で、遅延読込後に autosuggestions、autopair、syntax highlighting の設定を確認。
- defer 関数なしの同期読込、sheldon 未導入、profile 切替、キャッシュ再利用、lock 更新、部分出力後の生成失敗を確認。
- Renovate regex が全7依存を一度ずつ抽出し、rev 依存の branch がそれぞれ正しいことを確認。
- zsh 構文、TOML・JSON・Markdown・YAML の形式、rulesync 生成物、対象 workflow の jactionlint を確認。
- `mise bootstrap dotfiles diff` を実行。ホスト checkout に既存編集があるため apply は保留。

## 教訓照合

| 教訓                                                            | 結果・対応                                                                                                     |
| --------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| background-process-and-temp-names                               | 該当あり。一時ファイルを mktemp で分離                                                                         |
| config-sync-across-files / update-all-references-on-replacement | 該当あり。設定、Renovate、taplo の参照を config/ に統一                                                        |
| declare-ci-tool-dependencies / tool-version-constraints         | sheldon 0.8.5 を mise に宣言し、同じ版で実行                                                                   |
| docs-match-implementation / tool-invocation-semantics           | cheat sheet と lock 更新時のキャッシュ再生成を一致させる                                                       |
| optional-tool-fallback / shell-failure-propagation              | 同期フォールバックと生成失敗の通知・既存キャッシュ保持を確認                                                   |
| replace-files-only-after-safe-write                             | 生成成功後に同一ディレクトリの一時ファイルを rename                                                            |
| lockfile-and-versioning                                         | sheldon は global 設定への追加。root mise.lock のローカルツール宣言には追加しない。プラグインは tag/rev で固定 |

2件のレビューを重複確認後に共有 agent-lessons の inbox へ記録した。
`agent-lessons-sync` は実行したが共有 `.git/sync.lock` が使用中のため停止した。既存ロックは保持している。
