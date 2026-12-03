# 段階 1: 材料を集め、候補を点数付けする

pr-code-structure-review skill の段階 1。軽いモデル（Haiku）で行う前提で、**考えるより集める**ことに徹する。解説は段階 2 が書くので、
ここでは書かない。

入力: `<この skill のディレクトリ>`（以下 `<skill>`）と `<作業ディレクトリ>`（以下 `<work>`）。`<work>/target.json` に対象がある。
コマンドは `target.json` の `repo_root`（以下 `<repo>`）で実行する。
ファイル探索では `find /` や `bfs /` などルートからの全体検索を使わず、`<repo>` 配下の `git ls-files`・`git grep` か `<skill>`・`<work>` の既知のパスを使う。依存インストールと I/O が競合して負荷を上げ、サンドボックスが応答しなくなるため。

出力（すべて `<work>` に置く）:

| ファイル          | 中身                                                                         |
| ----------------- | ---------------------------------------------------------------------------- |
| `shas.json`       | `{"base_sha": "...", "head_sha": "...", "dirty": false}`                     |
| `diff.patch`      | PR の差分（`kind: pr` のときだけ）                                           |
| `hunks.json`      | `split_hunks.py` の出力（`kind: pr` のときだけ）                             |
| `threads.json`    | PR のレビュースレッド（PR が分かるときだけ。無ければ `[]`）                  |
| `doc_hits.json`   | 文書の語と、それが出てくるコードの場所（文書へのレビューコメントのときだけ） |
| `candidates.json` | `score_hunks.py` の出力                                                      |
| `candidates.txt`  | 候補の一覧（1 候補 1 行）                                                    |

手順は `target.json` の `kind` で分ける。`kind` が `path`・`review-comment` のときは、`pr` があっても PR の差分は取らない
（`pr` はレビュースレッドを取るためだけに使う）。

前回の結果が混ざらないよう、先に `rm -rf <work>/mutations <work>/mutants <work>/candidates.* <work>/doc_hits.json <work>/threads.raw.json <work>/comments.json` で消す。

## 1. SHA を決める

- `kind: pr`: `git fetch origin <baseRefName>` と `git fetch origin pull/<N>/head` を**別々に**実行し、`base_sha` は
  `git merge-base origin/<baseRefName> FETCH_HEAD`、`head_sha` は `git rev-parse FETCH_HEAD`。`baseRefName` は
  `gh pr view <N> --json baseRefName,headRefOid` で取る
- `kind: path`・`review-comment`: `head_sha` は `git rev-parse HEAD`。`base_sha` は `origin/HEAD` との merge base（取れなければ null）。
  `git status --porcelain -- <対象のファイル>` に対象のファイルが出れば `dirty: true`（段階 2 は作業ツリーのコードを読む）。
  対象のファイルは `files` の各要素から `:120-160` のような範囲を除いたパスにする（範囲付きのまま渡すと pathspec が一致せず、
  変更済みでも clean になる）。リポジトリ全体の `git status` では判定しない。文書へのレビューコメントでは、3. で対象のファイルを
  選んだ後に判定する
- 決めた値を `shas.json` に書く。`kind: pr` の `dirty` は false。文書へのレビューコメントでは、3. で `dirty` を決めたら書き直す

  ```bash
  jq -n --arg base '<base_sha>' --arg head '<head_sha>' --argjson dirty <true|false> \
    '{base_sha: (if $base == "" or $base == "null" then null else $base end), head_sha: $head, dirty: $dirty}' > <work>/shas.json
  ```

## 2. レビュースレッドを取る

`target.json` の `pr` があれば、そのレビュースレッドを `threads.json` に書く。無ければ `[]` を書く。
スレッドは `--paginate` ですべてのページを取る。

```bash
gh api graphql --paginate --slurp -F owner=<owner> -F name=<name> -F number=<N> -f query='
query($owner:String!,$name:String!,$number:Int!,$endCursor:String){repository(owner:$owner,name:$name){
  pullRequest(number:$number){reviewThreads(first:100,after:$endCursor){pageInfo{hasNextPage endCursor}
    nodes{id path line startLine originalLine originalStartLine isResolved isOutdated
      comments(first:100){totalCount nodes{author{login} body url}}}}}}}' \
  | jq '[.[].data.repository.pullRequest.reviewThreads.nodes[]]' > <work>/threads.raw.json
```

`--paginate` が辿るのは外側の `reviewThreads` だけなので、コメントが 100 件を超えるスレッド
（`jq -r '.[] | select(.comments.totalCount > 100) | .id' <work>/threads.raw.json`）は、id ごとに全件を取り直して
`comments.nodes` を置き換える。

```bash
gh api graphql --paginate --slurp -F id=<スレッドの id> -f query='
query($id:ID!,$endCursor:String){node(id:$id){... on PullRequestReviewThread{
  comments(first:100,after:$endCursor){pageInfo{hasNextPage endCursor} nodes{author{login} body url}}}}}' \
  | jq '[.[].data.node.comments.nodes[]]' > <work>/comments.json
jq --arg id '<スレッドの id>' --slurpfile c <work>/comments.json \
  'map(if .id == $id then .comments.nodes = $c[0] else . end)' <work>/threads.raw.json > <work>/threads.tmp.json \
  && mv <work>/threads.tmp.json <work>/threads.raw.json
```

最後に `threads.json` の形にする。

```bash
jq '[.[] | {path, line: (.line // .originalLine), start_line: (.startLine // .originalStartLine),
  resolved: .isResolved, outdated: .isOutdated,
  comments: [.comments.nodes[] | {author: .author.login, body, url}]}]' <work>/threads.raw.json > <work>/threads.json
```

## 3. 候補を点数付けする

`kind: pr`:

```bash
git diff <base_sha> <head_sha> > <work>/diff.patch
python3 <skill>/scripts/split_hunks.py <work>/diff.patch --out <work>/hunks.json
python3 <skill>/scripts/score_hunks.py --repo <repo> --hunks <work>/hunks.json --threads <work>/threads.json \
  --rev-range <base_sha>..<head_sha> --out <work>/candidates.json --index > <work>/candidates.txt
```

`kind: path`、またはコードへのレビューコメント（`files` の各要素を `--file` に並べる。`dirty` でなければ `--rev <head_sha>` を付ける）:

```bash
python3 <skill>/scripts/score_hunks.py --repo <repo> --file <path[:範囲]> --threads <work>/threads.json \
  [--rev-range <base_sha>..<head_sha>] --out <work>/candidates.json --index > <work>/candidates.txt
```

`--rev-range` は `base_sha` があるときだけ付ける。

### 文書へのレビューコメント（`target.json` の `doc` があるとき）

1. `doc.text` と、文書の前後 20 行（`sed -n` で読む）から、コードの識別子を拾う。`` ` `` で囲まれた語、`CamelCase`・`snake_case`
   の語、`POST /auth/login` のような API の形。API の形は分解せずそのまま 1 語にする（`auth`・`login` のような短い一般語は拾わない）。
   日本語の一般語は拾わない
2. 識別子ごとに、文書以外のファイルから探す

   ```bash
   git grep -n -w -e '<識別子>' -- ':!*.md' ':!**/*.md' ':!**/*.lock' ':!**/generated/**' | head -50
   ```

3. 定義（`export const <識別子>`・`function <識別子>`・`class <識別子>` など）があるファイルと、ヒットの多いファイルを最大 5 件選び、
   `doc_hits.json` に `{"terms": [...], "files": [{"path": "...", "hits": [行番号...], "definition": 行番号|null}]}` で書く
4. 選んだファイルを `--file` に並べ、`--terms <識別子をカンマ区切り> --skip-generated` を付けて点数付けする

識別子が 1 つも見つからない、またはどのファイルにも出てこなければ、`candidates.json` を `{"candidates": []}` にし、
`candidates.txt` を空のファイルとして作る（`: > <work>/candidates.txt`）。探した語とコマンドを `doc_hits.json` に残す。

## 終わり方

最後に次の形で返す（候補は上位 10 件まで。`candidates.txt` の行をそのまま）。

```text
candidates=<数> threads=<数> head=<head_sha の先頭 10 文字> dirty=<true|false>
<candidates.txt の上位 10 行>
```
