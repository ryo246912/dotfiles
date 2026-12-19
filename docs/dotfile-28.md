# DOTFILE-28: 現行構成との統合

PR #807 は gitlinker.nvim の追加と、zunda-hooks・xdg-ninja・rtk の補助ガイドを提案していました。古いブランチへ main を取り込むにあたり、現在の実装と管理方針に合わせて整理しました。

## 既存実装を維持した箇所

- Neovim の permalink コピー・表示は main の `aec7a43bb` で追加済み、ビジュアル選択範囲は `6023b0557` で追加済みです。現在のソースは `config/nvim/lua/plugins/git.lua` です。
- `<leader>gy` の既存実装を維持し、重複する gitlinker.nvim の plugin spec は追加しません。GitLink 固有のコマンド・remote 指定を追加する変更でもありません。
- rtk は `config/mise/config.toml` と rulesync の hook で導入済みです。[既存ガイド](rtk.md)へ案内し、設定を直接書き換える旧案の初期化手順は削除しました。
- mise 移行後のディレクトリ構成を維持し、旧 `dot_config/` とルートの setup 文書を復活させません。

## 残したドキュメント

- [補助ツールガイド](tool-guides.md)に現在の permalink 操作、zunda-hooks・xdg-ninja の候補、rtk の導線をまとめます。
- zunda-hooks・xdg-ninja は元の PR でもガイドのみでした。導入設定は追加せず、upstream の手順と repo 管理の設定変更手順へ案内します。
- ガイドと本記録は `docs/` に置き、[セットアップ](setup.md)からガイドへリンクします。README のリンクは現行ルールに従い追加しません。

## 検証方針

- main と比較し、設定ファイルと README に意図しない差分がないことを確認します。
- Markdown の整形、文書内のローカルリンク、`git diff --check`、`mise bootstrap dotfiles diff` を確認します。
- 設定変更はなく、`~/dotfiles` に他者の未コミット変更があるため、配置を伴う apply は実施しません。
