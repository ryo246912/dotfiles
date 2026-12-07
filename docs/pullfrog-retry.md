# Pullfrog の無料枠エラーの再試行

`.github/workflows/pullfrog.yml` は、初回の agent step が失敗した場合、別の runner で最大 1 回再試行する。
ただし `retry` job の最初に、完了した `pullfrog` job のログを Actions API から取得し、
`scripts/pullfrog-retry.py` が安全な初回失敗として許可した場合だけ agent を起動する。

判定対象は実行中の run attempt の job だけで、ログ取得には `actions: read` を使う。
ログの取得失敗、job の特定失敗、判定拒否は job の失敗として残す。初回 job 自体の timeout や
checkout 失敗では `retry` job を起動しない。

許可するログ形式は [run 47524923237](https://github.com/ryo246912/dotfiles/actions/runs/47524923237)
で確認した Pullfrog CLI `0.1.167` の最初の turn の `FreeUsageLimitError` / 429。
セッション開始から最終エラーまでの既知の行を順番に照合し、モデルの応答、token usage、
ツール実行、複数 turn、複数セッション、不明な行があれば再試行を拒否する。
これにより、投稿や push 後に失敗した agent をもう一度起動することを避ける。

固定した action も CLI を semver range で取得するため、CLI の版が変わった場合は再試行を拒否する。
新しい版を許可する際は、agent の応答・ツール呼び出しがログに出る契約と実際の失敗ログを再確認し、
判定と回帰テストを同時に更新する。ログを取得できない場合も推測して再試行しない。

```sh
mise run test:pullfrog-retry
```

回帰テストは lint workflow でも実行する。実際の別 runner での再試行は、main に反映した後の
無料枠エラー発生時に確認する。lint job の制限は、ツール導入と後始末も含めて 5 分としている。
