---
name: pr-tsuzuri
description: >-
  PR の本文や、PR・手元のファイルの日本語の文章を tsuzuri の「人の文を読む」手順でレビューし、文ごとの推定した意図・指摘を
  tsuzuri の閲覧アプリで開く skill。
  「PR の本文を tsuzuri でレビューして」「このドキュメントの文章を tsuzuri で見て」ときに使う。
  文章を新しく書く・直すときは tsuzuri skill を使う。
targets:
  - claudecode
  - codexcli
claudecode:
  argument-hint: "<PR番号またはURL> [<PR内のファイルパス>...] | <ファイルパス>... | serve [<文書の名前>.tsuzuri]"
---

# pr-tsuzuri — PR の本文やファイルの文章を tsuzuri でレビューする

書き上がった文章を **一文ずつ読み、推定した意図と指摘を tsuzuri の記録に残す → 閲覧アプリで開く → 指摘を渡す** までを進める。
文章は直さない。

## 1. 対象を決める

引数から、レビューする文章を決める。

| 引数                               | 対象                                                                                             |
| ---------------------------------- | ------------------------------------------------------------------------------------------------ |
| PR 番号または URL だけ             | PR の本文                                                                                        |
| PR 番号または URL と、ファイルパス | PR の head にあるそのファイル（`gh api repos/<owner>/<repo>/contents/<path>?ref=<head の SHA>`） |
| ファイルパスだけ                   | 手元のそのファイル                                                                               |
| `serve [<文書の名前>.tsuzuri]`     | レビューせず、閲覧アプリだけを起動する（下記 3）                                                 |

PR は `gh pr view <PR> --json number,title,body,headRefOid,url` で取得する。本文が空なら、そう伝えて終える。

対象は、作業フォルダ `${XDG_DATA_HOME:-$HOME/.local/share}/pr-tsuzuri/<名前>/` へ書き出してから読む。
`<名前>` は、PR なら `<owner>-<repo>-<PR番号>`、手元のファイルならファイル名から付ける。
PR の本文は `body.md`、ファイルは元のファイル名で置く。
手元のファイルも作業フォルダへ写し、tsuzuri の記録をレビュー対象のリポジトリに作らない。
同じ名前の作業フォルダに前の記録があれば、`<名前>-2` のように別の名前にして、前の記録を残す。

## 2. tsuzuri で読む

tsuzuri skill（APM で配布）を読み込み、その「3. 人の文を読む」に従って、書き出したファイルごとに読む。
コマンドは作業フォルダで、`TSUZURI_NO_GITIGNORE=1` を付けて実行する。
作業フォルダの外にある `.gitignore` を書き換えないため。

- PR の本文では、タイトルと変更内容（`gh pr diff <PR> --name-only` など）を、要件を推定する材料にする
- Markdown のコードブロック・表・コマンドは、tsuzuri skill の「見出し・コード・箱を書く」に従って文と分ける
- 文章は直さない。改善の案は `review` に残し、反映は求められたときに tsuzuri skill の「2. 直す」で行う

## 3. 閲覧アプリを開く

レビューした記録フォルダ（複数なら省く）を渡し、次を実行する。記録フォルダを省くと、ライブラリ（これまでの記録の一覧）から始まる。

```bash
python3 <この skill のディレクトリ>/scripts/serve.py [<文書の名前>.tsuzuri] [--port <port>]
```

- アプリはセッションから切り離して起動し、コマンドはすぐ戻る。`run_in_background` で待たない
- 初回は APM の lockfile で固定した commit の tsuzuri を取得する。lockfile が見つからないと止まるので、
  `mise bootstrap dotfiles apply` を案内する
- `--port` を省くと 8770 から空いている port を使う
- devcontainer / sbx では、公開済みの 8770 から閲覧アプリへ中継する。公開できる port は1つなので、
  前に起動した閲覧アプリは止めてから起動し直す
- 起動に失敗したときは、出力の log を読んで原因を伝える

## 4. 結果を伝える

次を伝える。

- 出力の `tsuzuri:` の URL（コンテナ内では、mac に割り当てられた port の URL が出る）と、止めるときの `kill <pid>...`
- 記録フォルダの場所と、推定した要件
- 指摘と改善の案を、重要なものから。どの文への指摘かが分かるよう、元の文を引用する
- `check` の結果

閲覧アプリでコメントを付けたら、「tsuzuri のコメントを読んで直して」と tsuzuri skill に依頼できることも伝える。
PR へのコメントは、ユーザーに求められたときだけ投稿する。
