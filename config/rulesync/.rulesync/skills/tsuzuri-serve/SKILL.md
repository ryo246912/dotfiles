---
name: tsuzuri-serve
description: >-
  tsuzuri で執筆した文章の閲覧アプリ（文ごとの執筆意図・修正履歴の表示とコメント）を起動し、ホストのブラウザで開ける URL を
  出す skill。
  「tsuzuri の閲覧アプリを開いて」「tsuzuri で書いた文章をブラウザで見たい」ときに使う。
  文章の執筆・推敲そのものは tsuzuri skill を使う。
targets:
  - claudecode
  - codexcli
claudecode:
  argument-hint: "[<文書の名前>.tsuzuri] [--port <port>]"
---

# tsuzuri-serve — tsuzuri の閲覧アプリを起動する

## 起動する

引数の記録フォルダ（`<文書の名前>.tsuzuri`）と `--port` をそのまま渡し、次を実行する。記録フォルダを省くとライブラリ
（これまで tsuzuri で書いた文章の一覧）から始まる。

```bash
python3 <この skill のディレクトリ>/scripts/serve.py [<文書の名前>.tsuzuri] [--port <port>]
```

- アプリはセッションから切り離して起動し、コマンドはすぐ戻る。`run_in_background` で待たない
- 初回は APM の lockfile で固定した commit の tsuzuri を取得する。lockfile が見つからないと止まるので、
  `mise bootstrap dotfiles apply` を案内する
- `--port` を省くと 8770 から空いている port を使う
- devcontainer / sbx では、公開済みの 8770 から閲覧アプリへ中継する。公開できる port は1つなので、
  前に起動した閲覧アプリは止めてから起動し直す

## 結果を伝える

出力の `tsuzuri:` の URL をユーザーに示し、ブラウザで開いてもらう（コンテナ内では、mac に割り当てられた port の URL が出る）。
閲覧アプリでコメントを付けたら、「tsuzuri のコメントを読んで直して」と tsuzuri skill に依頼できることも伝える。

止めるときは、出力の `kill <pid>...` を実行する。起動に失敗したときは、出力の log を読んで原因を伝える。
