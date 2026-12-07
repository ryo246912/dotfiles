# Pullfrog の無料枠エラーの再試行

`.github/workflows/pullfrog.yml` は、初回の agent step が失敗した場合、別の runner で最大 1 回再試行する。
ただし `retry` job の最初に、完了した `pullfrog` job のログを Actions API から取得し、
`scripts/pullfrog-retry.py` が安全な初回失敗として許可した場合だけ agent を起動する。

判定対象は実行中の run attempt の job だけで、ログ取得には `actions: read` を使う。
ログの取得失敗、job の特定失敗、判定拒否は job の失敗として残す。初回 job 自体の timeout や
checkout 失敗では `retry` job を起動しない。

許可するログ形式は [run 47524923237](https://github.com/ryo246912/dotfiles/actions/runs/47524923237)
で確認した最初の turn の `FreeUsageLimitError` / 429 の終了列。
正常な `version: X.Y.Z` 行が 1 件あることを確認するが、特定の CLI 版には固定しない。
固定した action も CLI を semver range で取得するため、版番号よりログの契約を判定根拠にする。

runner の checkout と action 入力、および `View full prompt` グループの表示内容は agent 実行前の入力として扱う。
その後の session 開始までには既知の起動行だけを許可し、session 開始から最終エラーまでは既知の行を順番に照合する。
最終エラー後も既知の runner cleanup 行・checkout 後始末コマンドだけを許可する。
モデルの応答、token usage、ツール実行、複数 turn、複数セッション、不明な実行行が前後にあれば再試行を拒否する。
これにより、投稿や push 後に失敗した agent をもう一度起動することを避ける。
ログ形式の変更やログ取得失敗も推測して再試行しない。
新規 PR の起動時に出る `using pre-created progress comment: <id> (issue)` は、既存コメントの使用を示す既知の起動行として許可する。
token exchange の再試行に伴う複数行の Node エラーは現在の許可形式に含めず、その後に初回 429 が出ても再試行を拒否する。
未知のエラー本文を包括的に許可して、副作用を示す行まで見逃すことを避けるための制約である。

CLI `0.1.167` の実際の 429 ログで許可を確認した。`0.1.168` などへの版行の置換は同形式の回帰テストであり、
`0.1.168` の実際の 429 ログを検証したものではない。短縮した実ログ fixture でも起動と cleanup の境界を検証する。

```sh
mise run test:pullfrog-retry
```

回帰テストは lint workflow でも実行する。実際の別 runner での再試行は、main に反映した後の
無料枠エラー発生時に確認する。lint job の制限は、ツール導入と後始末も含めて 5 分としている。
