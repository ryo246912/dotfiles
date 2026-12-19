---
name: cloud-import-claude
description: claude.ai の会話エクスポートを Claude Code のローカルセッションに取り込む。conversations.json の取得・試験変換・履歴の再開・全件変換に使う。
targets:
  - claudecode
  - codexcli
codexcli:
  policy:
    allow_implicit_invocation: false
claudecode:
  argument-hint: "<conversations.json> <config_dir> <cwd> [--uuid UUID | --all]"
---

# claude.ai から Claude Code へ取り込む

取り込み先の `CLAUDE_CONFIG_DIR` と、普段のプロジェクトとは別の実在する cwd を決める。
エクスポート・生成物は会話全文を含むのでリポジトリ外に置き、本文や認証情報をログ・コミットに載せない。

## エクスポートを取得する

claude.ai の「設定 → プライバシー → データをエクスポート」を使い、メールのリンクをログイン済みブラウザで開く。
リンクは24時間で失効し、一度しか使えない場合がある。
`sessionKey` を curl や非公式 MCP に渡す方式は、ログインと同じ権限の値を扱うため使わない。
`conversations-000.zip` をリポジトリ外で展開し、`conversations.json` を使う。
元の ZIP は、Claude Code の形式変更や取り込み失敗に備えて残す。

## 1件を試験変換する

以下の `SKILL_DIR` は、今読んでいるこの `SKILL.md` のあるディレクトリの絶対パスに置き換える。
スクリプトは [scripts/convert.py](scripts/convert.py) に同梱しているため、dotfiles の checkout に依存せず実行できる。

```sh
python3 "$SKILL_DIR/scripts/convert.py" "$export_json" "$config_dir" "$import_cwd" --uuid "$conversation_uuid"
```

- 引数のパスが不明な場合は確認する。取り込み先のアカウントを推測しない。
- UUID を選ぶときは必要な会話の識別情報だけを確認し、全会話を会話コンテキストへ読み込まない。
- 変換は `content` の text ブロックだけを使い、添付・画像・ツール状態は復元しない。
- cwd のエンコードが200文字を超える場合は変換前に拒否する。短い取り込み専用ディレクトリを選ぶ。
  非 BMP 文字（絵文字など）を含む cwd も、Claude Code との保存先の不一致を避けるため変換前に拒否する。
- 既存の JSONL はスキップする。取り込み後に続けた会話があり得るので、再変換のために既存ファイルを削除しない。

## 再開を確認してから全件を変換する

```sh
cd "$import_cwd"
CLAUDE_CONFIG_DIR="$config_dir" claude --resume
```

一覧に出ること、履歴が見えること、続きの質問に答えることを確認する。
モデルへの送信には取り込んだ会話本文が含まれる。利用者が取り込みだけを求めた場合は、再開方法を渡し応答の生成は行わない。
認証が切れている場合は未確認と報告し、ログインの復旧後に確認する。未確認のまま全件へ進めない。
1件で問題がなければ同じ設定で実行する。

```sh
python3 "$SKILL_DIR/scripts/convert.py" "$export_json" "$config_dir" "$import_cwd" --all
```

作成数・スキップ数・失敗数・保存先・確認した Claude Code のバージョン・未確認事項を伝える。
会話ごとの失敗は位置と UUID を表示して残りを続行し、失敗があれば終了コード1を返す。失敗が残る間は全件完了と扱わない。
JSONL の `version` は動作実績のある `2.1.292` 固定で、公式にサポートされた取り込み方法ではない。
将来の更新で読めなくなったら、既存セッションを上書きせず、サンプルと一時ディレクトリで形式を確認する。

取得手順の根拠: [公式のエクスポート案内](https://support.claude.com/en/articles/9450526-export-your-claude-data)。
非公式の自動取得を避ける根拠: [消費者向け規約 第3節](https://www.anthropic.com/legal/consumer-terms)。
