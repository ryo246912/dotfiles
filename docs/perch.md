# Perch

macOS または Linux のデスクトップで、dotfiles のコードと GitHub PR を Perch から閲覧する。

1. dotfiles のチェックアウトで `mise run perch:install` を実行する。Linux では GTK 3 と glibc 2.35 以降が必要。CLI は `~/.local/bin/perch` に配置される。
2. `gh auth status` で GitHub の認証を確認し、未認証なら `gh auth login` を実行する。Codex を使う場合は `codex login status` も確認する。
3. `mise bootstrap dotfiles diff '~/.perch/config.toml/repo'` で確認し、`mise bootstrap dotfiles apply '~/.perch/config.toml/repo'` で配置する。
4. Perch を起動し、サイドバーで dotfiles を開く。エージェントを使う場合は Settings で利用する CLI を選ぶ。

`mise bootstrap dotfiles apply` は再 apply 時も毎回、post-dotfiles hook で gh の導入・認証を行う。未認証なら `gh auth login` のプロンプトが出て、ログインしてトークンを取得できないと中断する。

dotfiles の既定の場所は `~/dotfiles`。別の場所にチェックアウトしている場合は、初回の配置時に `PERCH_DOTFILES_ROOT="$PWD"` を付ける。配置するのは `[[repo]]` が 1 件もないときの dotfiles の登録だけで、`config.toml` のほかの設定は Perch の Settings に任せる。登録済みの `root` は apply で上書きしない。Settings からも変更できないため、チェックアウトを移したときは `~/.perch/config.toml` を直接編集する。すでに `[[repo]]` がある場合は apply しても何も変わらないため、Settings → Repositories で dotfiles を追加する。認証情報は GitHub CLI で管理する。

Python は `ty`、TypeScript / JavaScript は `typescript-language-server` を使用する。対象ファイルを開いて Perch のインストール案内に従う。TypeScript / JavaScript のサーバー導入には `node` と `npm` が必要。Perch v0.11.0 が扱うほかの言語は Go、Rust、Java。

[Perch 公式リポジトリ](https://github.com/perch-code/perch) · [設定リファレンス](https://github.com/perch-code/perch/blob/main/docs/configuration.md)
