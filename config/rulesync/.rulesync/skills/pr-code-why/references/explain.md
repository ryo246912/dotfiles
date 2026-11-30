# 段階 2: 解説を書き、変異で確かめ、HTML を作る

pr-code-why skill の段階 2。選ばれた候補ごとに 1 枚のカードを書き、`<work>/code-why.json` にまとめて HTML を作る。

入力: `<この skill のディレクトリ>`（以下 `<skill>`）、`<作業ディレクトリ>`（以下 `<work>`）、出力先の HTML。`<work>` には
`target.json`（`selected` に選ばれた候補の id）、`shas.json`、`candidates.json`、`threads.json`、あれば `doc_hits.json` がある。
`target.json` の `ranged` が true なら、`candidates.json` の候補（範囲そのもの）をすべて対象にする。
コマンドは `target.json` の `repo_root`（以下 `<repo>`）で実行する。

`code-why.json` の書式は `<skill>/scripts/render_code_why.py` の冒頭にある。先に読む。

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

## 3. A のカードを書く

1. **解決している問題**（`problem`）: 前提（`premise`。どの呼び出しが、どんな状況で重なる・失敗するか）と、放っておくと何が起きるか（`if_absent`）
2. **失敗の時系列**（`timeline`）: 順序の問題があるときだけ。①②③… の順に Mermaid の `sequenceDiagram` で書く。参加者は呼び出し元・
   共有の状態・外部（API など）。メッセージの先頭に ①② を付ける。順序の問題が無ければ省く
3. **行ごとの理由**（`reasons`）: 書き方ごとに 1 行。`code` はその書き方（短く）、`breaks` は「それが無いと何が壊れるか」。
   `id` は `r1`・`r2`…。各行に変異を 1 つずつ用意する（`references/verify.md`）。変異の結果は書かない（スクリプトが読み込む）
4. **代替案との比較**（`alternatives`）: ありそうな別の書き方と、それを選ばない理由。理由に根拠が無ければ「推測」と書く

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
- `source.kind` は `commit`・`pr`・`review`・`ticket`・`spec`・`external`・`test` のどれか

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
`code-why.json` の `verify` を `skipped` にし、走らせない。

## 8. HTML を作る

`code-why.json` のその他の項目: `title`（何についての解説か。短く）、`repo`（`owner/name`）、`sha`（`shas.json` の `dirty` が false なら
`head_sha`、true なら書かない）、`repo_root`、`target`（`kind`・`label`・`url`・`comment`）、`skipped`（選ばれなかった候補の場所と、
目印・score）、`unknowns`。

```bash
python3 <skill>/scripts/render_code_why.py --workdir <work> --out <出力先>
```

エラーが出たら `code-why.json` を直して、出なくなるまで繰り返す。出力先のファイル名の `<タイトル>` は `title` から作る
（SKILL.md の段階 0 の規則）。

### pr-brief から呼ばれたとき

HTML は作らず、`python3 <skill>/scripts/render_code_why.py --workdir <work> --check` が通るまで直す。HTML は pr-brief が作る。

## 終わり方

最後に次の形で返す。

```text
<出力先の HTML のパス（pr-brief から呼ばれたときは code-why.json のパス）>
<番号>. <カードのタイトル> [<判定>] 守られていない行: <数>
```
