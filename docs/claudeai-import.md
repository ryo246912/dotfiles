# claude.ai の会話を Claude Code に取り込む

claude.ai のエクスポートを、Claude Code の `--resume` で開けるローカルセッションに変換する。
公式にサポートされた取り込み方法ではなく、JSONL の形式は動作実績のある `version: 2.1.292` に合わせている。
Claude Code の更新で読めなくなる可能性があるため、元の ZIP は手元に残し、まず1件だけ試す。

## エクスポートを取得する

claude.ai の「設定 → プライバシー → データをエクスポート」を実行し、メールのリンクをブラウザで開く。
[公式の案内](https://support.claude.com/en/articles/9450526-export-your-claude-data)によると、
ダウンロードにはログインが必要で、リンクは作成から24時間で失効し、一度の使用で失効することもある。

手元での試行では `curl` だけでは認証を通せなかった。
`sessionKey` Cookie を渡す方法はログインと同じ権限の値を扱うため採用せず、ブラウザで取得する。
ZIP・展開した JSON・生成した JSONL は会話全文を含むため、リポジトリの外に保管する。
Cookie をコマンドや設定に書き込む必要はない。

使用するファイルは `conversations-000.zip` 内の `conversations.json`。
手元で確認した形式は会話の配列で、各会話に `uuid`・`name`・`updated_at`・`chat_messages` があり、
各メッセージには `sender`（`human` または `assistant`）・`created_at`・`content` がある。
取り込む本文は `content` 内の `type == "text"` のブロックだけで、複数あれば改行でつなぐ。
添付・画像・ツールの実行状態などは再現せず、トップレベルの `text` へのフォールバックもしない。
元データを推測で補うことを避け、会話のテキストを再開する用途に絞るためである。

## 1件を試してから全件を取り込む

Python 3 と Claude Code を用意し、以下は dotfiles のリポジトリ直下から実行する。
エクスポートの実績がある場所を例にしているので、別の環境ではパスを読み替える。
ZIP は事前にリポジトリ外で展開しておく。

```sh
export_json="$HOME/Documents/obsidian/Test/claudeai-export/conversations.json"
import_cwd="$HOME/Documents/obsidian/Test/claudeai-import"
config_dir="$HOME/.claude-account2"
mkdir -p "$import_cwd"
```

普段のプロジェクトの履歴と混ざらないよう、取り込み専用の実在するディレクトリを使う。
`config_dir` には、取り込み先の Claude Code アカウントで普段使っている `CLAUDE_CONFIG_DIR` を指定する。
変換そのものには認証もネットワークアクセスも不要だが、会話を続けるにはそのアカウントの認証が必要になる。

まず、JSON 内の会話の `uuid` を1つ選び、`CONVERSATION_UUID` をその値に置き換える。

```sh
python3 config/rulesync/.rulesync/skills/cloud-import-claude/scripts/convert.py "$export_json" "$config_dir" "$import_cwd" \
  --uuid CONVERSATION_UUID

cd "$import_cwd"
CLAUDE_CONFIG_DIR="$config_dir" claude --resume
```

一覧に会話が出ること、履歴が見えること、続きの質問に答えることを確認してから終了する。
認証が切れている場合は認証を復旧してから確認し、確認前の全件変換は避ける。
確認後、dotfiles のリポジトリ直下に戻って全件を変換する。

```sh
cd ~/dotfiles
python3 config/rulesync/.rulesync/skills/cloud-import-claude/scripts/convert.py "$export_json" "$config_dir" "$import_cwd" --all
```

別の場所に checkout している場合は、`cd ~/dotfiles` をそのパスに読み替える。
使い方は `python3 config/rulesync/.rulesync/skills/cloud-import-claude/scripts/convert.py --help` でも確認できる。

## 保存先と再実行

1会話につき、次の1ファイルを作る。

```text
<CLAUDE_CONFIG_DIR>/projects/<cwd のエンコード>/<会話 uuid>.jsonl
```

cwd の英数字以外は、それぞれ `-` に置き換える。
エンコードが200文字を超える cwd は、保存先の不一致を避けるため変換前に拒否する。短い取り込み専用ディレクトリを選ぶ。
公開時は hardlink を使い、非対応のファイルシステムでは macOS/Linux の上書き禁止 atomic rename を使う。両方使えない場合は途中ファイルを公開せず失敗として報告する。
非 BMP 文字（絵文字など）を含む cwd も、Claude Code との保存先の不一致を避けるため変換前に拒否する。
例: `/Users/ryo./Documents/obsidian` → `-Users-ryo--Documents-obsidian`。
会話名は一覧用のタイトルに使い、ファイルの更新時刻は元の会話の `updated_at` に合わせる。

既存ファイルは上書きしない。試験変換した会話も `--all` ではスキップされるので、続けて使える。
`converted` は作成した会話数、`skipped` は既存ファイルまたは本文が空のため除外した会話数、`failed` は変換に失敗した会話数を示す。
会話ごとの失敗は位置と UUID を表示して残りを続行し、失敗があれば終了コード1を返す。
一時ファイルへの書き込みと時刻設定が成功してから公開するため、未完了の JSONL を完成済みとして残さない。
手元での実績は131件中126件を変換し、本文が空の5件を除外したもの。今回追加したコードの実データ検証結果ではない。

変換し直す必要がある場合は、対象 JSONL をリポジトリ外の別の場所に退避してから再実行する。
`--resume` 後のやり取りもそのファイルに保存され得るため、元のエクスポートから再生成すると追加分は復元できない。

## 採用しなかった方法と制約

claude.ai を直接読む非公式 MCP（`DestinyJazz/claude-web-history-mcp` など）は、
検討時に `sessionKey` を渡す方式だったため導入しなかった。
[Anthropic の消費者向け規約の第3節](https://www.anthropic.com/legal/consumer-terms)は、
API キー経由や明示的に許可された場合を除き、bot や script などによる自動アクセスを禁じている。
この手順では公式のエクスポートを取得し、手元のファイルだけを変換する。
公式資料の確認日: 2026-12-12。

この変換は Claude Code の内部保存形式への依存をなくせない。
添付などの復元、会話の分岐、元のモデルやトークン使用量の再現は対象外とし、
単純なメッセージの連鎖として保存する。モデル名 `claude-imported` と使用量0は変換用の値で、元の利用実績を表さない。

変換スクリプトは `cloud-import-claude` skill の `scripts/convert.py` に同梱する。
JSONL の処理を TOML に埋め込まず、配布先の skill だけで実行できるようにするためである。
ソースは `config/rulesync/.rulesync/skills/` に置き、通常の dotfiles apply と rulesync generate で配布する。
リポジトリ内のスクリプトは apply 前にも直接実行できる。

Claude Code では `/cloud-import-claude`、Codex では `$cloud-import-claude` で取り込み手順を呼び出せる。
Codex Cloud の履歴には別の `cloud-import-codex` skill を使う。
こちらは取得済みの会話本文をローカル app-server API で新しいスレッドに保存する方式で、
Cloud の実行環境やコード変更を復元するものではない。会話全文を取得できない場合は、その段階で止める。

## スクリプトを変更したときの確認

構文チェックは次で実行できる。

```sh
PYTHONPYCACHEPREFIX=/tmp/claudeai-import-pycache python3 -m py_compile config/rulesync/.rulesync/skills/cloud-import-claude/scripts/convert.py
```

変換を変更した場合は、サンプル JSON と一時ディレクトリで、1件変換・空の本文の除外・再実行時の上書き防止を確認する。

2026-12-12 の追加時にはこれらに加え、合成会話だけを入れた一時 `CLAUDE_CONFIG_DIR` と専用 cwd で、
Claude Code `2.1.340` の `--resume <UUID> --print` が取り込んだ履歴中の合言葉を答えることを確認した。
対話画面の一覧表示と実データの全件取り込みは、この確認には含めていない。
