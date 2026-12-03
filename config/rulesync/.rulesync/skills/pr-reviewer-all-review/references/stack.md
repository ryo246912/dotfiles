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
- 1 本の stack につながらない（途中の PR が抜けている・分岐している）、下の PR の head が上の PR に入っていない（rebase 前）、
  1 つの PR が複数の stack に入っている、のどれかで失敗する。エラーを示し、足りない PR を足すか、stack 番号で指定するか、分けてレビューするかを聞く

`range` は stack 全体の差分（`range`、一番下の PR の merge-base..一番上の PR の head）と、各 PR の `base`（merge-base）・`head` を出す。
各 SHA は fetch 済みなので、checkout しなくても `git diff` / `git show` / `git blame` で読める。

## 各段階での違い

stack モードでは、`pr-info.md`・`findings.md`・`draft-review.md`・`stages.md` と食い違う点はこの節と次の節を優先する。

- **PR の情報**（`pr-info.md`）: PR ごとに集め、PR 本文から各 PR が受け持つ範囲を表にする。行番号は一番上の PR の head（`stack.json` の `head`）で数える
- **指摘の洗い出し**（`findings.md`）: `git diff <range>` の stack 全体の差分を各レビューに渡す。指摘が stack 全体で成り立つかを見る。各候補には、その行を足した PR（`git blame <range> -- <path>` で確かめる）を表の「PR 番号」に書き、「本PRとの関係」はその PR に対して判定する
- **brief**: `stack_number` があれば `stack <stack_number>` を渡す。pr-brief は PR を 1 つしか受け取らず、stack に入った PR はその stack 全体を
  対象にするので、`stack_number` が null（PR を複数渡した、または `--no-stack`）なら一番上の PR だけを渡し、brief の対象がレビューの対象より
  広くなる場合はそのことをユーザーに伝える
- **behavior**: `range`（stack 全体の差分）と一番上の head の SHA を渡し、stack 全体を入れた状態で確かめてもらう。結果は、その振る舞いを変えた PR に結びつける
- **鮮度の確認**: `range` を同じ引数で実行し直し、どれかの PR の `head` が変わった、または PR が merge・close・追加されて `prs` が変わっていたら、
  新しい `stack.json` で候補・PR 番号・行番号を確かめ直し、変わった PR をユーザーに示す
- **投稿**（`draft-review.md`）: 下の手順で PR ごとに分けて投稿する

## PR ごとに投稿する

指摘の行は一番上の PR の head の行なので、そのままでは下の PR に付けられない。

1. 選ばれた No のうち行のある指摘から `[{"no": <No>, "path": <path>, "start_line": <開始行>, "end_line": <終了行>}]` を作る（行は一番上の head の行）。
   ファイルや行の無い指摘（レビュー全体へのコメント）は振り分けず、内容に関係する PR を選んでその PR の総評に入れる
2. 振り分ける

   ```bash
   python3 <skills>/scripts/stack_review.py map --range-file <stack.json> --input <targets.json>
   ```

   - 範囲内の行を足した PR のうち、一番上の PR が `pr` になり、その PR の head での `path_in_pr`・`start_line_in_pr`・`line_in_pr` が付く
   - 終了コードが 0 でなければ（`error` が付いた No がある）、投稿せずにエラーを示す。`git fetch` や `range` の実行し直しで直らなければ、その No を手で振り分けるかユーザーに聞く
   - `pr` が null（stack で変わっていない行だけに付いた指摘、振り分け先の head で同じ行が見つからない指摘など）なら `reason` を見て、指摘の内容に関係する PR を選び、その PR の diff の外の指摘として `draft-review.md` の付け替えに従う。選んだ PR は表とあわせてユーザーに示す
   - 振り分け先が表の PR 番号と違えば、表を直し、「本PRとの関係」を振り分け先の PR で判定し直す

3. PR ごとに `comments.json` を作る。`commit_id` はその PR の head、行は `path_in_pr`・`start_line_in_pr`・`line_in_pr` を使う（`start_line_in_pr` が null なら `start_line` を省く）。本文中の「この PR」は振り分け先の PR を指すように書く
4. すべての PR の `post_draft_review.py --dry-run` が通ってから、PR ごとに投稿する（途中の PR だけ投稿された状態を避けるため）。指摘が 0 件の PR には投稿しない。
   公開指定があるときは、submit の種別と本文を PR ごとに、その PR の指摘と確認内容で決める（`REQUEST_CHANGES` は必須の指摘がある PR だけにする）。
   途中で投稿に失敗したら、投稿済みの PR と残りの PR を示して止める。
   複数の PR の行にまたがる指摘は、下の PR の行が振り分け先の PR の diff の外になり、dry-run で弾かれることがある。
   その場合は範囲を振り分け先の PR が足した行に狭めて `map` からやり直すか、その PR の diff の外の指摘として扱う
5. 投稿の報告には、PR ごとのレビューの URL と、No・区分・PR・ファイル:行の対応表を出す
