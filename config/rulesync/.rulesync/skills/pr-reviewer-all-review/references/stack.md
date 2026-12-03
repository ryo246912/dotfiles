# PR stack をまとめてレビューする

pr-reviewer-all-review / pr-crit skill の共通手順。

stack に入っている PR は、PR ごとに分けず**stack 全体の差分を 1 つのレビューとして読み、投稿時に各指摘をその行を足した PR へ
振り分ける**（stack モード）。PR の境界で途中まで作られた処理を、後の PR で完成しているのに指摘しないため。

## 対象を決める

最初に、渡された PR か stack 番号で次を実行する。`<skills>` は pr-reviewer-all-review skill のディレクトリ。

```bash
python3 <skills>/scripts/stack_review.py range --prs <PR...> > <scratchpad>/stack.json   # PR を渡されたとき
python3 <skills>/scripts/stack_review.py range --stack <stack 番号> > <scratchpad>/stack.json
```

| 渡されたもの               | 対象                                                         |
| -------------------------- | ------------------------------------------------------------ |
| PR 1 つ                    | その PR を含む stack の、merge・close されていない PR すべて |
| PR 1 つと `--no-stack`     | その PR だけ（`range` にも `--no-stack` を付ける）           |
| PR 複数                    | 渡された PR だけ。1 本の stack につながる必要がある          |
| `stack <番号>`、`stack #7` | その stack の、merge・close されていない PR すべて           |

- 出力の `is_stack` が false なら、PR 1 つの通常のレビューとして進める
- `is_stack` が true なら stack モードで進める。対象の PR（`prs`、下から上の順）と、除いた PR（`excluded`）をユーザーに示す
- 1 本の stack につながらない（途中の PR が抜けている・分岐している）と失敗するので、足りない PR を足すか、分けてレビューするかを聞く

`range` は stack 全体の差分（`range`、一番下の PR の merge-base..一番上の PR の head）と、各 PR の `base`（merge-base）・`head` を出す。
各 SHA は fetch 済みなので、checkout しなくても `git diff` / `git show` / `git blame` で読める。

## 各段階での違い

- **PR の情報**（`pr-info.md`）: PR ごとに集め、PR 本文から各 PR が受け持つ範囲を表にする。行番号は一番上の PR の head（`stack.json` の `head`）で数える
- **指摘の洗い出し**（`findings.md`）: `git diff <range>` の stack 全体の差分を各レビューに渡す。指摘が stack 全体で成り立つかを見る。各候補には、その行を足した PR（`git blame <range> -- <path>` で確かめる）を表の「PR 番号」に書き、「本PRとの関係」はその PR に対して判定する
- **鮮度の確認**: `range` を同じ引数で実行し直し、どれかの PR の `head` が変わっていたら、新しい差分で候補と行番号を確かめ直す
- **投稿**（`draft-review.md`）: 下の手順で PR ごとに分けて投稿する

## PR ごとに投稿する

指摘の行は一番上の PR の head の行なので、そのままでは下の PR に付けられない。

1. 選ばれた No から `[{"no": <No>, "path": <path>, "start_line": <開始行>, "end_line": <終了行>}]` を作る（行は一番上の head の行）
2. 振り分ける

   ```bash
   python3 <skills>/scripts/stack_review.py map --range-file <stack.json> --input <targets.json>
   ```

   - 範囲内の行を足した PR のうち、一番上の PR が `pr` になり、その PR の head での `path_in_pr`・`start_line_in_pr`・`line_in_pr` が付く
   - `pr` が null（stack で変わっていない行だけに付いた指摘など）なら `reason` を見て、指摘の内容に関係する PR を選び、その PR の diff の外の指摘として `draft-review.md` の付け替えに従う。選んだ PR は表とあわせてユーザーに示す
   - 振り分け先が表の PR 番号と違えば、表を直し、「本PRとの関係」を振り分け先の PR で判定し直す

3. PR ごとに `comments.json` を作る。`commit_id` はその PR の head、行は `path_in_pr`・`start_line_in_pr`・`line_in_pr` を使う（`start_line_in_pr` が null なら `start_line` を省く）。本文中の「この PR」は振り分け先の PR を指すように書く
4. PR ごとに `post_draft_review.py` を `--dry-run` で通してから投稿する。指摘が 0 件の PR には投稿しない。公開指定があるときは、submit 本文も PR ごとに、その PR の指摘と確認内容で書く
5. 投稿の報告には、PR ごとのレビューの URL と、No・区分・PR・ファイル:行の対応表を出す
