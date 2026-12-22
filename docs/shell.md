# HOST_ENV の一時的な上書き

```sh
exec env -u ZDOTDIR -u MISE_ENV -u FNOX_PROFILE -u AGENTSVIEW_PG_MACHINE HOST_ENV=mac,work3 zsh -l
```

- `HOST_ENV=mac,work3` — 試したいロールを明示的に指定し、`host-env.map` の解決をスキップさせる
- `-u MISE_ENV` / `-u FNOX_PROFILE` — 現在のシェルから引き継いだ古い値を外す
- `-u AGENTSVIEW_PG_MACHINE` — 元のロールの値が残るので外す（一時シェルでは未設定になる）
- `-u ZDOTDIR` — 外さないと `~/.zshenv` 自体が読まれない（下記）

## `ZDOTDIR` を外す必要がある理由

`~/.zshenv` が export する `ZDOTDIR`（`${XDG_CONFIG_HOME:-$HOME/.config}/zsh`）を引き継ぐと、zsh は
`~/.zshenv` ではなく存在しない `$ZDOTDIR/.zshenv` を読むため、`HOST_ENV` などの解決・導出が走らない。

## `MISE_ENV`/`FNOX_PROFILE` を一緒にクリアする必要がある理由

`templates/zsh/.zshenv.tera` は、未設定の `HOST_ENV` を `config/zsh/host-env.map` から解決し、
未設定の `MISE_ENV` は `HOST_ENV` と同じ値に、`FNOX_PROFILE` は `HOST_ENV` に `work` を含む場合だけ `work` になります。既存の環境変数は上書きしません。
`HOST_ENV` だけを変えると古いロールが残るため、`env -u` で派生値も外します。

## 確認方法

冒頭のコマンドで起動したシェルで、ロールが切り替わったことを確認します。

```sh
echo "$HOST_ENV $MISE_ENV $FNOX_PROFILE"
```
