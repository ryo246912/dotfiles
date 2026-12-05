# 補助ツールガイド

DOTFILE-28 で挙がったツールと、現在の dotfiles で利用できる機能をまとめます。

## Git の permalink

現在の実装は `config/nvim/lua/plugins/git.lua` にあります。GitHub の `origin` remote があるリポジトリの保存済みファイルで利用できます。

| 操作                                | キーマップ   | モード     |
| ----------------------------------- | ------------ | ---------- |
| 現在行の permalink をコピー         | `<leader>gy` | 通常       |
| 選択範囲の permalink をコピー       | `<leader>gy` | ビジュアル |
| 現在行の permalink をブラウザで開く | `<leader>go` | 通常       |
| 現在行を既定ブランチで開く          | `<leader>gO` | 通常       |

コピーと permalink 表示には現在の HEAD の SHA を使用します。未 push のコミットは、先に remote へ push してください。既定ブランチで開く操作はコミット固定の permalink ではありません。

[gitlinker.nvim](https://github.com/linrongbin16/gitlinker.nvim) の追加は、既存の permalink 操作とキーマップが重複するため見送っています。`GitLink` / `GitLink!` コマンドや `<leader>gY` は登録していません。旧案の `blame`・`remote=upstream` などの GitLink 固有の利用例も、現在の設定では使えません。

## zunda-hooks

[zunda-hooks](https://github.com/hawkymisc/zunda-hooks) は、Claude Code の hook から VOICEVOX を使って音声通知するための候補です。この dotfiles には導入設定を追加していません。

導入を検討する場合は、upstream README の依存ツール、VOICEVOX、音声キャッシュ生成、hook 設定の手順を確認してください。このリポジトリで hook を管理する場合は、配置先の `~/.claude/settings.json` を直接変更せず、[rulesync の管理手順](rulesync.md)に従ってソースを変更します。

## xdg-ninja

[xdg-ninja](https://github.com/b3nj5m1n/xdg-ninja) は、ホームディレクトリ内の設定を XDG Base Directory へ移せるか調べるための候補です。この dotfiles には導入設定を追加していません。

導入と利用方法は upstream README を参照してください。診断結果に従って設定を移す際も、配置済みファイルを直接編集せず、このリポジトリのソースと mise の配置設定を変更します。

## rtk

rtk は `config/mise/config.toml` と rulesync 管理の Claude Code hook で導入済みです。導入、出力圧縮、効果の確認、設定ファイルについては [rtk のガイド](rtk.md)を参照してください。

`rtk init -g` は配置済みの設定を直接書き換えるため実行しません。Codex も含めた hook の管理方法は [rulesync のガイド](rulesync.md)を参照してください。
