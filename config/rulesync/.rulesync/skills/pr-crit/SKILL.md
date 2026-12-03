---
name: pr-crit
description: >-
  他人の GitHub PR を crit の UI でレビューする skill。PR へ checkout し、指摘候補（must/should/imo/nit/Q）を
  裏取りしたうえで crit のインラインコメントとして並べ、`crit pr` の UI でユーザーと壁打ちする。選ばれた指摘だけを
  通常は draft レビューとして投稿し、ユーザーの公開指示に `submit` があれば公開する。同じ stack の PR を複数渡すと、
  stack 全体の差分を 1 つの crit で開き、選んだ指摘をその行を足した PR へ振り分けて投稿する。「crit で PR をレビューしたい」
  「PR を crit で見て壁打ちしたい」と crit を使う指定があるときに使う。crit を使わない PR レビューは pr-reviewer-all-review、
  自分の PR に付いた指摘への対応は pr-fix を使う。
targets:
  - claudecode
  - codexcli
claudecode:
  argument-hint: "<PR番号またはURL...> [--submit]"
---

# pr-crit — crit の UI で PR をレビューし、draft を作るか公開する

レビュアーとして他人の PR を読み、**指摘候補を crit に並べる → UI で壁打ちする → ユーザーが選ぶ → draft を作るか公開する**
までを進める。pr-reviewer-all-review skill と同じ観点・書式で進め、壁打ちの場を crit の UI にしたもの。
ユーザーがレビューの公開指示に `submit` を使った場合（`submit` 単独や開始時の `--submit` も含む）は、投稿する No が決まり次第、追加の文面確認を挟まず公開する。通常は draft と本文例を作る。

全体の流れ:

1. PR の情報を集め、PR の head へ checkout する
2. コードを読み、指摘候補を洗い出して裏を取る
3. 動作確認レポートを作る
4. 指摘候補を crit のコメントとして並べ、表と一緒に出す
5. crit の UI でユーザーと壁打ちし、投稿する No を決めてもらう
6. 選ばれた No を draft にするか、明示指定があれば公開する

## 共通手順の読み込み

観点・書式・投稿方法は pr-reviewer-all-review skill と共通で、pr-reviewer-all-review の `references/` にある。rulesync で同じ skills
ディレクトリに配置されるので、`<この skill のディレクトリ>/../pr-reviewer-all-review/references/` を手順に入るときに読む。
以下ではこのディレクトリを `<refs>` と書く。

| 手順 | 読むファイル             | pr-crit で追加・変更すること           |
| ---- | ------------------------ | -------------------------------------- |
| 1    | `<refs>/pr-info.md`      | checkout と HEAD の確認（下記 1）      |
| 2, 4 | `<refs>/findings.md`     | 候補を crit のコメントにする（下記 4） |
| 3    | `<refs>/stages.md`       | 段階 5 のレポートを案内する（下記 3）  |
| 6    | `<refs>/draft-review.md` | crit のコメントから作る（下記 6）      |

[レビュアー向けの段階一覧](../pr-reviewer-all-review/references/stages.md) と [作者向けの段階一覧](../pr-author-all-review/references/stages.md) の共通列が「レビュアー」の全行を読み、段階 3 の実行確認に従う。統合レビューから呼び出された場合は、確定した実行内容と確認済みの一覧を引き継ぐ。スキルの選択を聞き直さず、共通段階の実施結果も引き継いで重複実行を避ける。

`crit` / `crit-cli` skill（APM で配布）の CLI の使い方も前提にする。

## PR stack をまとめてレビューする

同じ stack に入っている PR を複数渡された場合は、**stack 全体の差分を 1 つの crit で開いてレビューし、投稿時に各指摘を
その行を足した PR へ振り分ける**（stack モード）。PR ごとに crit を開き直さない。PR が 1 つだけなら、stack に入っていても
その PR だけをレビューする。各手順の stack モードでの違いは、それぞれの節の「stack モード」に書く。

差分の範囲と振り分けには `scripts/stack_review.py` を使う。

```bash
python3 <この skill のディレクトリ>/scripts/stack_review.py range --prs <PR...> > <scratchpad>/stack.json
```

出力の `range`（一番下の PR の merge-base..一番上の PR の head）が stack 全体の差分で、`prs` は下から上の順に並んだ各 PR の
`base`（merge-base）と `head` を持つ。PR が 1 本の stack につながらない（途中の PR が抜けている・分岐している）と失敗するので、
足りない PR を足すか、分けてレビューするかをユーザーに聞く。

## 1. PR の情報を集め、checkout する

`<refs>/pr-info.md` に従う。そのうえで、working tree に未コミットの変更があれば、checkout 前にユーザーへ確認する
（stash するか、別 worktree を使うか）。問題なければ checkout し、手元の HEAD が PR の head と一致することを確かめる。

```bash
git status --short
gh pr checkout <N>
git rev-parse HEAD   # headRefOid と一致すること
```

crit のコメントの行番号は**手元のファイルの行番号**なので、HEAD が head の SHA と一致していないと投稿時に行がずれる。

stack モード: `<refs>/pr-info.md` の情報は PR ごとに集め、PR 本文から各 PR が受け持つ範囲を表にする。checkout するのは
一番上の PR で、`git rev-parse HEAD` が `stack.json` の `head` と一致することを確かめる。

## 2. 指摘候補を洗い出し、裏を取る

`<refs>/findings.md` に従い、直接確認、利用可能な一般レビュー、変更内容に合う専門レビューを実行する。検証のためにファイルを読む・テストを実行するのはよいが、**コードは編集しない**
（ユーザーが明示的に頼んだ場合を除く）。

stack モード: `git diff <stack.json の range>` の stack 全体の差分をレビューする。PR の境界で途中まで作られた処理を、
後の PR で完成しているのに指摘しないよう、stack 全体で成り立つかを見る。各候補には、その行を足した PR（`git blame` で確かめる）を
控え、「本PRとの関係」はその PR に対して判定する。

## 3. 動作確認レポートを作る

[段階一覧の段階 5](../pr-reviewer-all-review/references/stages.md) に従い、実施済みなら結果を引き継ぎ、必要な場合だけ `pr-behavior-review` を実行する。候補提示時の案内も段階 5 の共通手順に従う。

## 4. 指摘候補を crit に並べ、表と一緒に出す

投稿書式の `<一言>` には一覧表の「指摘内容」を使う。

### crit を起動する

`run_in_background: true` で起動する（`crit` skill の Step 2 と同じく、Finish Review まで終了しない）。

```bash
crit pr <N>
```

`crit pr` は PR の merge-base..head を差分として開くので、表示は GitHub と一致する。起動ログの URL をユーザーへそのまま伝える。
stack モードでは `crit pr <N>` の代わりに `crit --range <stack.json の range>` で stack 全体の差分を開く。

devcontainer 内では `crit` ラッパーが `crit UI (host): http://localhost:<port>` も出力するので、ホストのブラウザ用にはそちらを伝える。
複数の review session があると CLI が失敗するので、その場合は `crit status` で ID を確認し、以降の `crit comment` /
`crit comments` に `--session <id>` を付ける。

### 指摘候補をコメントとして追加する

各候補を、対象コードの行に line comment として追加する。本文は `**以下、AIでの返信**` から始め、その次の行に `No.<n> [<区分>] <一言>` を書いて、
crit の UI と表を No で対応させる。stack モードでは `No.<n> [<区分>] #<PR> <一言>` と投稿先の PR も書き、表にも PR の列を足す。各候補の本文に `<refs>/findings.md` の推奨対応案を含める。複数行の本文は JSON をファイルに書いて `--json --file` で一括追加する。

```json
[
  {
    "file": "app/usecases/orders.py",
    "line": "120-128",
    "body": "**以下、AIでの返信**\nNo.1 [should] 更新処理がロックを取っていない\n\n**本PRとの関係**: △ 処理自体は既存だが、PR が足した整合性の保証が同時実行で崩れる\n\n**理由**: <起きる条件と結果>\n\n**推奨対応案**: 更新処理を既存のトランザクション内に置き、更新対象を取得するときに行ロックを取る。読み取りから書き込みまでを直列化し、更新の取りこぼしを防ぐ。\n\n**関連コード**: `app/models/order.py:45`"
  }
]
```

```bash
crit comment --json --file <comments.json> --author 'Claude Code'
```

- 対象が diff の外の行でも、ファイル上の行に付けてよい（投稿時に付け替える。`<refs>/draft-review.md` を参照）
- 行に付けられない指摘（PR 全体への意見など）は review-level comment（`file` も `line` も付けない）にする

### ターミナルにも表と詳細を出す

`<refs>/findings.md` の「出し方」に従う。crit の UI では対象行が見えているので、コメント本文にはコードを貼らなくてよい。

候補の提示前、ユーザーの選択を受け取った時点、投稿直前に、共通手順の「指摘の根拠と鮮度を確認する」に従う。

## 5. crit の UI で壁打ちし、投稿する No を決めてもらう

表を出したら、ユーザーにこう伝えて**止まる**。投稿する No が決まるまで、何も投稿しない。

> crit の UI で各指摘にリプライして、質問・反論・文面の相談をしてください。気になる行には新しいコメントも付けられます。
> 書き終えたら Finish Review を押してください。何往復でもできます。
> 壁打ちを終えるときは、コメントなしで Finish Review するか「投稿に進む」か `submit`と伝えてください。

### 壁打ちのやり方: Finish Review を往復する

壁打ちは **Finish Review の往復**で行う。1 回の Finish Review で、その時点の未 resolve のコメントとリプライがまとめて
この会話のエージェントに渡り、エージェントが各スレッドにリプライしてから次の Finish Review を待つ。これを何回でも繰り返せる。

`crit` が終了したら stdout（または `crit comments --json`）で未 resolve のコメントを読み、各スレッドに **reply で** 答える。

- 根拠となるコード・テスト・ドキュメントを実際に読んでから答える。推測なら推測と書く
- AI が書く返信の冒頭にも `**以下、AIでの返信**` を入れる
- 返信は `crit comment --reply-to <id> --author 'Claude Code' '<body>'`。複数あるときは `--json --file` でまとめる
- ユーザーが新しく付けたコメントは、内容で扱いを分ける
  - PR への指摘（作成者に伝えたいこと）→ 指摘候補として裏取りし（`<refs>/findings.md`）、採用する場合は No・区分・本 PR との関係と推奨対応案を同じスレッドに reply してから、候補を表に足す
  - エージェントへの質問（「ここは何をしている？」など）→ reply で答えるだけで、候補にはしない
  - どちらか判断できなければ、reply で「PR への指摘として候補に足しますか？」と聞く
- 壁打ちで指摘が誤りと分かったら、表から外したことを明言し、そのコメントにその旨を reply する
  （resolve はユーザーが UI で行う。`--resolve` はユーザーに頼まれたときだけ付ける）

### ラリーごとに候補の表を出し直す

候補は、最初に洗い出したもの（2）と、壁打ちで増えたもの（ユーザーの新しい指摘）を合わせたもの。
**1 往復ごとに**、reply を終えた時点の最新の表をターミナルに出し、表の下に前回からの変更を箇条書きにする
（追加した No、外した No とその理由、区分・本 PR との関係・指摘内容・推奨対応案を変えた No）。変更が無ければ「変更なし」と書く。
No は振り直さない（外した No は欠番にする）。crit 上の元のコメント本文は書き換えないので、最新の内容は表と変更点を正とする。推奨対応案を追加・更新した No は、その案も変更点に書く。

壁打ちを続ける場合は、表を出したら再度 `crit pr <N>`（stack モードでは `crit --range <range>`）をバックグラウンドで実行して次の Finish Review を待つ（2 回目以降は前のラウンドの
完了を crit に伝えてから待つので、ユーザーはブラウザでそのまま続けられる）。

### 壁打ちを終えて、投稿する No を決めてもらう

「投稿に進む」、明示的な submit 指示、またはコメントなしの Finish Review を受けたら壁打ちを終える。先に `--submit` などの公開指定を受けている場合は、No が選ばれた時点で壁打ちを終える。
投稿する No が未確定なら次を出して**止まり**、選んでもらう。

- 最終の表
- No ごとの投稿本文案（下の「resolve と投稿の関係」のとおり、スレッド全体を踏まえて書き直したもの。
  `<refs>/draft-review.md` のインラインコメントの書式で書く）

公開指定があれば、No の確定後に本文案の再提示や追加の OK を待たず 6 へ進む。開始時や壁打ち中の公開指定と種別も引き継ぎ、ユーザーが指定した文面の変更を反映する。通常の draft では、ユーザーが No を選び、本文案を確認したら 6 へ進む。本文の修正を頼まれたら直して出し直す。

### resolve と投稿の関係

投稿するかどうかは**ユーザーが指定した No で決まり、crit 上の resolve の有無とは関係ない**（`crit push` を使わないため）。
resolve は「このスレッドはもう話さない」という意味だけを持つ。resolve したコメントは次の Finish Review でエージェントに
渡らなくなるので、まだ相談したいスレッドは resolve しない。

投稿する本文は、**最初のコメントをそのまま使うのではなく、スレッド全体（リプライでの質問と回答）を踏まえた結論で書き直す**。

- 壁打ちで理由・起きる条件・直し方の案が変わったり補われたりしたら、それを反映する
- 区分や指摘内容が変わったら、表とあわせて直す
- 質問への回答で懸念が解消し、指摘ではなく確認事項になったなら区分を Q にするか、投稿しないことをユーザーに提案する
- 通常の draft では、書き直した本文を No ごとの投稿本文案として出し、ユーザーに確認してもらう

## 6. レビューを draft または公開として投稿する

`<refs>/draft-review.md` に従う。pr-crit では次の点を加える。

- `crit push` は使わない。`crit push` は event 付き（既定は COMMENT）でレビューを作るため投稿した時点で submit され、
  draft にできない。また resolve の有無に関係なく GitHub 上のスレッドへの reply まで投稿する
- `comments.json` は、選ばれた No の crit のコメントの `file`・`start_line`・`end_line`（`crit comments --json` で確認）から作る
- 本文は 5 の「resolve と投稿の関係」のとおり、スレッド全体を踏まえた結論で書く。壁打ちの経緯や crit 上の reply はそのまま載せない
- ユーザーが自分で書いたコメントをそのまま投稿したいと言った場合は、`**以下、AIでの返信**` を付けずにその本文を使う
- 投稿前に `git rev-parse HEAD` が PR の head と一致していることを確かめる。PR に新しい push があったら、
  `gh pr checkout <N>` で取り直し、行番号を数え直す
- 投稿後、crit 側のコメントは、ユーザーに確認したうえで投稿済みのものに AI 表記を付け、レビューの状態に応じて `投稿済み（draft）` または `投稿済み（公開）` と reply し、`--resolve` で閉じてよい

### stack モードで PR ごとに投稿する

crit のコメントの行は一番上の PR の head の行なので、そのままでは下の PR に付けられない。次の手順で PR ごとに分けて投稿する。

1. 選ばれた No の crit のコメントから、`[{"no": <No>, "path": <file>, "start_line": <start_line>, "end_line": <end_line>}]` を作る
2. 振り分ける

   ```bash
   python3 <この skill のディレクトリ>/scripts/stack_review.py map --stack <stack.json> --input <targets.json>
   ```

   - 範囲内の行を足した PR のうち、一番上の PR が `pr` になり、その PR の head での `path_in_pr`・`start_line_in_pr`・`line_in_pr` が付く
   - `pr` が null（stack で変わっていない行だけに付いた指摘など）なら `reason` を見て、指摘の内容に関係する PR を選び、
     その PR の diff の外の指摘として `<refs>/draft-review.md` の付け替えに従う。選んだ PR は表とあわせてユーザーに示す
   - 振り分け先が 2 で控えた PR と違えば、本文の「本PRとの関係」を振り分け先の PR で判定し直す

3. PR ごとに `comments.json` を作る。`commit_id` はその PR の head、行は `path_in_pr`・`start_line_in_pr`・`line_in_pr` を使う
   （`start_line_in_pr` が null なら `start_line` を省く）。本文中の「この PR」は振り分け先の PR を指すように書く
4. PR ごとに `post_draft_review.py` を `--dry-run` で通してから投稿する。指摘が 0 件の PR には投稿しない。
   公開指定があるときは、submit 本文も PR ごとにその PR の指摘と確認内容で書く
5. 投稿の報告には、PR ごとのレビューの URL と、No・区分・PR・ファイル:行の対応表を出す

投稿前に `stack_review.py range` を同じ PR で実行し直し、どれかの PR の `head` が変わっていたら、一番上の PR を
`gh pr checkout` で取り直し、行番号を数え直してから振り分ける。

## 後片付け

- 相手が修正を push した後に再レビューするなら、`gh pr checkout <N>` で取り直して `crit pr <N>` を開き直す。
  stack モードでは `stack_review.py range` から実行し直して `crit --range <range>` を開き直す
- 終わったら、ユーザーに確認したうえで元のブランチへ戻る（`git switch -`）

## してはいけないこと

- `crit push` や `submit_pending` は実行しない。公開は明示指定があるときに共通手順で行う
- 他人のブランチへの commit / push、他人のスレッドへの返信、ラベルや状態の変更をしない
- コードを編集しない（検証のための読み取り・テスト実行は可）
- 裏を取っていない候補を crit や表に載せない
