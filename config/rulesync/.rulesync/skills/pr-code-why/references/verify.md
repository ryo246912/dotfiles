# 変異で各行の理由を確かめる

pr-code-why の段階 2 の一部。A のカードの書き方ごとの理由（`reasons`）が本当にテストで守られているかを、その行を壊したコピーにテストを走らせて確かめる。
B のカードで書き換え案（`rewrite`）を出したなら、その案でもテストが通るかを確かめる。

**作業ツリーのファイルは絶対に書き換えない。** 変異は `<skill>/scripts/mutate.py` が `<work>/mutants/<カードの id>/` に作る写しに入れる。
写しは対象モジュールとテストだけを実体でコピーし、`node_modules` などそれ以外は元の場所への symlink にする。

## 1. テストの走らせ方を決める

- `mutate.py` は作業ツリーのファイルを写すため、`<repo>` の `git rev-parse HEAD` が `shas.json` の `head_sha` と違う、または
  `git status --porcelain -- <対象のファイル>` に対象のファイルが出るときは走らせない（`dirty` で作業ツリーを解説するときを除く）。
  各行を未検証にし、`verify_note` に HEAD と `head_sha` の違いを書く。checkout を切り替えて合わせることもしない
- 対象のファイルを import しているテストを探す（`git grep -n -l -e '<ファイル名から拡張子を除いたもの>' -- '*test*'`）。
  見つからなければ、そのカードの各行は未検証にし、`verify_note` に「テストが無い」と探したコマンドを書く
- パッケージのテストの走らせ方を、近い `package.json` の `scripts.test`・`pyproject.toml`・`pytest.ini` から読む。対象のテストファイル
  だけを走らせるコマンドにする（例: `node_modules/.bin/tsx --test src/lib/__tests__/a.test.ts`、`node_modules/.bin/vitest run <file>`、
  `python -m pytest <file>`）。`npx` は使わず、パッケージの `node_modules/.bin/` を直接指す（取得のための通信を避けるため）
- `cwd` は `package.json` などがあるディレクトリ（リポジトリのルートからの相対パス）

## 2. 変異を決める

`reasons`（`parts` の中のものも含む）の各行に 1 つずつ、その書き方を取り除く変異を作る。1 枚につき最大 10 個。

| 書き方             | 変異の例                                                |
| ------------------ | ------------------------------------------------------- |
| 状態の更新・後始末 | その行を消す、`-= 1` を `= 0` にする                    |
| 条件               | 否定する、`> 0` を `>= 0` にする、`&&` を `\|\|` にする |
| 定数・回数         | 値を変える（`1` を `2` に、`true` を `false` に）       |
| 待ち・まとめ       | `await` を消す、`??=` を `=` にする                     |

カウンタ・件数で持つ状態は、行を消すより、真偽値に戻した書き方（`-= 1` を `= 0`、`+= 1` を `= 1`）にする。
「なぜ真偽値でなく数で持つか」を確かめられるのはこの変異だけで、行を消す変異では別の壊れ方で落ちるため。

`find` は `lines` の範囲で 1 回だけ現れる文字列にする。消す変異は `replace` を空文字にする。変異したコードが構文エラーになると、
テストは落ちるが理由を確かめたことにならないため、構文が壊れない形にする。

## 3. 走らせる

`<work>/mutations/<カードの id>.json` に spec を書く（書式は `<skill>/scripts/mutate.py` の冒頭）。`copy` には対象のファイルと、
走らせるテストファイルを入れる。`reason` には `reasons` の `id` を、書き換え案は `kind: "rewrite"` で入れる。

```bash
python3 <skill>/scripts/mutate.py --repo <repo> --sandbox <work>/mutants/<カードの id> \
  --spec <work>/mutations/<カードの id>.json --out <work>/mutations/<カードの id>.result.json
```

- 1 枚あたり既定 240 秒で打ち切る（残りは `not-run`）。テストが重ければ、変異を減らすか、走らせるテストを絞る
- `baseline` が通らなければ（変異前からテストが落ちる・走らない）、そのカードの各行は未検証になる。原因を `verify_note` に書く
- `error` は `find` の誤りなど。直して走らせ直す
- 終了コード 3（作業ツリーのファイルが変わった）は、ただちに止めて報告する

## 4. 生き残った変異を説明する

`status` が `survived`（テストが通った）の行には、`reasons` の `survivor` に次のどちらかを根拠付きで書く。

- `missing-test`（テストが足りない）: その書き方が必要な状況（前提）を示し、それを再現するテストが無いことを書く
- `unnecessary`（その書き方が不要）: その書き方が無くても壊れない理由を、コードの事実（呼び出し元・型・他の守り）で示す

どちらか決められなければ `missing-test` にし、`why` に決められない理由を書く。変異の結果（`killed`・`failed` の数など）は
`code-why.json` に書き写さない。`render_code_why.py` が `<work>/mutations/*.result.json` から読み込む。
