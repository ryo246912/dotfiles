# lefthook-worktree-include

`git worktree add` で作った worktree へ、メインの checkout にある `.worktreeinclude` のファイル
（`.env` や `lefthook-local.yml` など Git 管理外の設定）をコピーします。
実体は `local/bin/lefthook-worktree-include` で、lefthook が生成する hook から `LEFTHOOK_BIN` 経由で呼ばれます。

## 仕組み

- lefthook 2.x が生成する hook は、`LEFTHOOK_BIN` が設定されていればそれを実行する
- ラッパーは worktree 作成時の post-checkout（元 HEAD が 0 だけ、かつ linked worktree）でだけコピーし、
  その後は常に本物の lefthook を `exec` する
- コピーは本物の lefthook が設定を読む前に終わるため、コピーされた `lefthook-local.yml` の job も
  同じ post-checkout で実行される
- 既に存在するファイルは上書きしない

本物の lefthook は `LEFTHOOK_REAL_BIN` → `PATH` → `mise which lefthook`（`~/.local/bin/mise` も試す）
→ `<repo>/node_modules/.bin/lefthook` の順に探します。どれも無いと exit 127 で hook が失敗します。

## `.worktreeinclude` の書式

1 行 1 パターンで、メインの checkout からの相対 glob として展開します。ディレクトリを指定すると配下の
ファイルをすべてコピーします。gitignore の書式は完全には解釈しません。

- 空行と `#` で始まる行は無視する
- `!` で始まる否定と `**` は扱わない
- 先頭と末尾の `/` は取り除く

```gitignore
.env
lefthook-local.yml
config/local/
```

## 設定される環境

| 環境                   | 配置                                                                      | `LEFTHOOK_BIN` の設定                                           |
| ---------------------- | ------------------------------------------------------------------------- | --------------------------------------------------------------- |
| ホスト                 | `mise bootstrap dotfiles apply` で `~/.local/bin` に symlink              | `templates/zsh/.zshenv.tera`                                    |
| sandbox（`sbx-agent`） | `sandbox-post-create.sh` が dotfiles の実体へ `~/.local/bin` から symlink | `sandbox-post-create.sh` が `/etc/sandbox-persistent.sh` に追記 |
| devcontainer           | 未対応                                                                    | -                                                               |

どの環境でも、ファイルが実在するときだけ `LEFTHOOK_BIN` を設定します。`LEFTHOOK_BIN` が存在しない
ファイルを指すと、lefthook はフォールバックせずに全リポジトリの hook が失敗するためです。

sandbox では、`SBX_HOST_LEFTHOOK_WORKTREE_INCLUDE` を sandbox 作成時の env として渡します。
この変更より前に作った sandbox には渡っていないため、作り直すまで symlink は張られません。

## 注意点

- `LEFTHOOK_BIN` は lefthook を使う全リポジトリに効く。worktree 作成時以外は引数をそのまま渡すだけだが、
  `lefthook.yml` の `lefthook:`（hook から lefthook を呼ぶコマンドの指定）より優先されるため、その指定は
  使われなくなる。本物の lefthook は上の順序で探す
- 一時的に無効にするときは `LEFTHOOK_BIN=` を空にして実行する

## 採用しなかった方法

- `.git/hooks` を直接書き換える: `lefthook install` が既存の hook を `.old` にずらし、実行しなくなる
- `core.hooksPath`: `lefthook install` が exit 1 になり、`postinstall` / `prepare` の `lefthook install` が壊れる
- `LEFTHOOK_CONFIG`: チームの設定が丸ごと置き換わる
- `lefthook-local.yml` に job を書く: 作ったばかりの worktree にはこのファイル自体がまだ無い
- zsh の `git` ラッパー: 対話 zsh でしか効かない
