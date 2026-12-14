# 段階 2: 解説を書き、変異で確かめ、HTML を作る

pr-code-structure-review skill の段階 2。選ばれた候補ごとに 1 枚のカード（1 つの部品の節）を書き、`<work>/code-structure-review.json` にまとめて HTML を作る。

入力: `<この skill のディレクトリ>`（以下 `<skill>`）、`<作業ディレクトリ>`（以下 `<work>`）、出力先の接頭辞。`<work>` には
`target.json`（`selected` に選ばれた候補の id）、`shas.json`、`candidates.json`、`threads.json`、あれば `doc_hits.json` がある。
`target.json` の `ranged` が true なら、`candidates.json` の候補（範囲そのもの）をすべて対象にする。
コマンドは `target.json` の `repo_root`（以下 `<repo>`）で実行する。

`code-structure-review.json` の書式は `<skill>/scripts/render_code_structure_review.py` の冒頭にある。先に読む。

## 1. 読む

候補ごとに、範囲のコードと、それが呼ぶ・呼ばれる先（`git grep -n -w`）、テスト（同じ名前の `*.test.*`・`test_*.py`・`__tests__/`）を読む。
`shas.json` の `dirty` が false なら `git show <head_sha>:<path>` で読み、true なら作業ツリーを読む。

## 2. A か B か、両方かを決める

`candidates.json` の目印（`a`・`b`）は候補を拾うためだけのもの。判定には使わず、コードを読んで決める。

- **A（解説が要る）**: 書き方を変えると、ある条件で壊れる箇所。並行・順序（Promise の保持、`??=`、`finally` での状態の戻し、カウンタ、
  ロック、キュー）、interceptor・middleware・retry・timeout・キャッシュ、認証・トークン・Cookie・権限・ログ、PR のレビュースレッドが
  付いた行、Why not のコメントが付いた行など
- **B（込み入った・不要に見える）**: 分岐・ネスト・状態変数が多い、ファイルをまたいで追わないと分からない、書く順と動く順が違う、
  テストの無い分岐、同じ失敗への二重の守り、1 箇所でしか使わない抽象、ライブラリの機能の再実装、固定の待ち時間、例外の握りつぶし、
  `as`・`any`・`!` が多い、汎用の util の中の特定用途の分岐、長い Why のコメント、PR 内で同じ関数を何度も直している
- 両方に当たれば `kinds: ["A", "B"]` の 1 枚にする

## 3. 読み物として組み立てる

本文・表は [レポートの共通の書き方](../../ticket-catchup-review/references/report-writing.md) の A〜C に従う。追加の依頼は `code-structure-review.json` の該当項目に入れて HTML を作り直す。テーブル・API・設定値を指すときは「日本語名 [物理名]」で書き、`timeline` の ①②③… は `notes` と `explain` でも同じ番号で参照する。

HTML は上から読むだけで分かる順に並ぶ。コードは常に表示され、`explain`・`timeline`・`reasons`・`after` は「解説」の折りたたみに入る。
判定・経緯・代替案は「判定と経緯」の折りたたみに入る。

| 項目             | 書くこと                                                                                                                 |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `overview`       | 1〜2 文。「このファイルは N つの部品でできています。どれも〜への対策です。」のように、部品の数と共通の問題を言う         |
| `premise`        | 各部品を読む前に要る前提（なぜこの仕組み自体が要るか）。箇条書きで 3〜5 個                                               |
| カードの `title` | 「`名前`: 何をするか」。カードの並びは読む順（簡単なもの・エントリポイントから）にし、`id` の順に合わせなくてよい        |
| `lead`           | 見出しのすぐ下に常に出す 1〜2 文。込み入った部品なら「ここが一番分かりにくい部分です。2 つの問題に対処しています。」など |
| `parts`          | 1 つの部品が 2 つ以上の問題に対処しているときは、問題ごとに小節（N-a・N-b）に分け、それぞれにコードと解説を持たせる      |
| `code`           | その節で読むべき行だけ。離れた行は複数の範囲にする（間に「…」が入る）                                                    |
| `notes`          | 要の行の行末に出る短いコメント。時系列の番号を参照してよい（「すでに飛んでいる発行の完了を待つ（⑤を防ぐ）」）            |
| `explain`        | 何が起きるかを具体的に。「- 」で始めた要素は箇条書きになる                                                               |
| `timeline`       | 順序・並行の問題があるときだけ。対策が無いと何がどの順で起きて壊れるかを ①②③… で。壊れる行に「← 〜」を付ける             |
| `reasons`        | 表（書き方 / なぜ必要か / テスト）の行。`code` は書き方を短く、`why` は「それが無いと何が壊れるか」                      |
| `after`          | 表の後の補足（まとめ・別の部品との関係）                                                                                 |
| `flow`           | 部品が呼ばれる場所の木（`├─`・`└─` のテキスト）と、なぜそう分けているか（テストのしやすさ、責務）                        |

文章の書き方:

- です・ます調で、1 文を短くする。用語は最初に出たところで言い換える（「Cookie を発行し直す（再発行）」）
- 経緯は本文に溶かして書く。「件数で持つのは、ログアウトが 2 回重なると…ため（[レビューの指摘](URL)）」のように、
  その書き方の理由を述べる文の中で出典に触れる。出典の一覧は `history` に別に持つ
- 「〜を守る」「〜を担保する」のような抽象的な言い方より、壊れる状況を具体的に書く（「一度失敗した Promise を返し続け、二度と発行し直せなくなる」）

例（形だけ。中身は対象のコードから書く）:

```json
{
  "title": "トークンの取得",
  "target": { "kind": "path", "label": "src/token.ts" },
  "overview": "このファイルは 2 つの部品でできています。どれも「同じ処理が同時に走る」ことへの対策です。",
  "premise": {
    "title": "なぜ共有が要るか",
    "points": ["画面を開くと 3 つの API が同時に呼ばれる", "どれも先にトークンを取る"]
  },
  "cards": [
    {
      "id": "c1",
      "title": "`fetchToken`: 同時の取得を 1 回にまとめる",
      "kinds": ["A"],
      "location": { "path": "src/token.ts", "lines": [5, 14] },
      "notes": [{ "line": 8, "text": "取得中なら、同じ Promise を返す（②を防ぐ）" }],
      "explain": ["まとめない場合に起きることを見ます。"],
      "timeline": {
        "steps": ["A・B・C が同時に呼ぶ", "取得の API が 3 回飛ぶ ← レート制限に当たる"]
      },
      "reasons": [
        {
          "id": "r1",
          "lines": [8, 8],
          "code": "pending ??= load()",
          "why": "取得中の Promise を共有し、API を 1 回にする"
        }
      ],
      "verdict": "best",
      "verdict_reason": "…"
    }
  ],
  "flow": {
    "title": "全体の流れ",
    "tree": "client.ts\n└─ fetchToken",
    "notes": ["仕組みだけを単体テストできるように分けている"]
  }
}
```

`reasons` の `id` は `r1`・`r2`… で、`parts` を含めてカードの中で一意にする。各行に変異を 1 つずつ用意する（`references/verify.md`）。
変異は 1 枚につき 10 行までで、超えた分は未検証になる。変異の結果は書かない（スクリプトが読み込む）。**代替案**（`alternatives`）には、ありそうな別の書き方と、それを選ばない理由を書く。
理由に根拠が無ければ「推測」と書く。

## 4. B のカードを書く

**経緯**（`history`）はすべて出典を付ける。次の順に探し、見つかったものだけを書く。

```bash
git log -L <開始>,<終了>:<path> --format='%h %ad %s' --date=short <head_sha> | head -200   # 範囲の変遷
git blame -w -L <開始>,<終了> <head_sha> -- <path>                                       # 行ごとの最後の変更
gh pr list --search <commit の sha> --state all --json number,title,url                  # その commit を含む PR
gh pr view <N> --json title,body,url,closingIssuesReferences                             # PR の本文・紐づくチケット
git grep -n -i -e '<関数名や用語>' -- '.kiro/specs/**/requirements.md' '.kiro/specs/**/design.md'
```

- レビュースレッドは `threads.json`（対象の PR）か、見つかった PR の `gh api graphql`（`references/collect.md` の 2. と同じ問い合わせ）で読む。
  コメントの指摘を受けて書き方が変わったなら、その commit とコメントの URL を両方の出典にする。bot のコメントは本文の先頭が HTML で
  埋まり読み飛ばしやすいため、履歴の commit ごとに、その sha を本文に含む返信を機械的に探し、見つかったスレッドを `review` の出典にする

  ```bash
  jq -r --arg sha <commit の sha> '.[] | select(any(.comments[]; .body | contains($sha)))
    | "\(.path):\(.line) \(.comments[0].url)"' <work>/threads.json
  ```

- 外部の制約（ライブラリ・ブラウザ・API の仕様）は、根拠になる文書の URL か、`node_modules` 内の定義の場所を出典にする
- テストは、その書き方を守るテストの名前と場所を出典にする
- 各項目は `what`（何が起きたか）と `source`（出典）を持つ。`source.kind` は `commit`・`pr`・`review`・`ticket`・`spec`・`external`・`test` のどれか

**原因の分類**（`cause`）は 1 つ選び、`detail` と `followup` に次を書く。

| `category`         | 分類         | `detail` と `followup` に書くこと                  |
| ------------------ | ------------ | -------------------------------------------------- |
| `spec`             | 仕様の要請   | 要件の場所。仕様が変わった場合の簡単な書き方と影響 |
| `external`         | 外部の制約   | 出典と、今も有効か                                 |
| `legacy`           | 経緯の名残   | 元の理由と、今も必要か                             |
| `patchwork`        | 修正の上塗り | 根本原因と、まとめた直し方                         |
| `misunderstanding` | 実装の誤解   | 正しい理解と、素直な書き方                         |
| `unknown`          | 不明         | 探した場所・コマンドと、誰に聞けば分かるか         |

## 5. 判定する

| `verdict`    | 判定             | 必須の項目                                                                             |
| ------------ | ---------------- | -------------------------------------------------------------------------------------- |
| `best`       | 最善             | `verdict_reason`。代替案がどれも劣る根拠                                               |
| `reasonable` | 妥当             | `verdict_reason`。より良い書き方はあるが、変える価値が小さい根拠                       |
| `improvable` | 改善余地あり     | `rewrite.diff`（書き換えの下書き。unified diff）。テストが通るかを変異と同じく確かめる |
| `needs-spec` | 仕様の判断が要る | `spec_change`（どの要件を、どう変えると簡単になり、何に影響するか）。決めるのは人      |

- 根拠の無い記述は本文に「推測」と書く。判定は事実と根拠にとどめ、レビュー指摘の文面（「〜してください」など）は書かない
- `target.json` の `comment` があれば `question` に入れ、カードの説明をその質問に寄せる
- 変異が生き残った行には `survivor` を書く（`references/verify.md` の 4.）

## 6. 文書へのレビューコメント

`target.json` の `doc` があれば、カードの `doc` に `path`・`lines`・`text` を写し、`match` に文書の文がコードのどこ（行）に当たるかを書く。
文書とコードが食い違えば `mismatch` に事実だけを書く（どちらが正しいかは決めない）。`doc_hits.json` で実装が見つからなければ、
カードを作らず `unknowns` に探した語とコマンドを書く。

## 7. 変異で確かめる

`target.json` の `verify` が true なら、`<skill>/references/verify.md` を読み、その手順で各カードの変異を走らせる。false なら
`code-structure-review.json` の `verify` を `skipped` にし、走らせない。

## 8. HTML を作る

`code-structure-review.json` のその他の項目: `title`（何についての解説か。短く）、`repo`（`owner/name`）、`sha`（`shas.json` の `dirty` が false なら
`head_sha`、true なら書かない）、`repo_root`、`target`（`kind`・`label`・`url`・`comment`）、`skipped`（選ばれなかった候補の場所と、
目印・score）、`unknowns`。

`code-structure-review.json` を書き終えたら、`title` から `<タイトル>` を作り（SKILL.md の段階 0 の規則）、`<出力先の接頭辞><タイトル>.html` を
`<出力先>` にする。

```bash
python3 <skill>/scripts/render_code_structure_review.py --workdir <work> --out <出力先>
```

エラーが出たら `code-structure-review.json` を直して、出なくなるまで繰り返す。`title` を直したら `<出力先>` も作り直す。

### pr-brief から呼ばれたとき

HTML は作らず、`python3 <skill>/scripts/render_code_structure_review.py --workdir <work> --check` が通るまで直す。HTML は pr-brief が作る。

## 終わり方

最後に次の形で返す。

```text
<出力先の HTML のパス（pr-brief から呼ばれたときは code-structure-review.json のパス）>
<番号>. <カードのタイトル> [<判定>] 守られていない行: <数>
```
