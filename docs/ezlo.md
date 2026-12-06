# ezlo

[ezlo](https://github.com/denisidoro/ezlo) は navi の作者による、spec（`.ezlo`）駆動の zsh 補完と recipe launcher です。
navi と並行して使うため、チートシートは navi の cheat（`config/navi/cheats/*.cheat.md`）を正とし、ezlo の spec はそこから生成します。

## 構成

| ファイル                                 | 役割                                                                                  |
| ---------------------------------------- | ------------------------------------------------------------------------------------- |
| `config/mise/config.toml`                | `github:denisidoro/ezlo` で導入する（macOS Intel 向けのバイナリは配布されていない）   |
| `config/ezlo/config.toml`                | generator の時間制限                                                                  |
| `config/ezlo/scripts/navi-to-ezlo.py`    | navi の cheat を ezlo の spec に変換する（配置しない）                                |
| `config/ezlo/specs/navi/*.ezlo`          | 変換した spec。dotfiles で `~/.config/ezlo/specs/navi` に配置され、ezlo が既定で読む  |
| `tasks/ezlo.toml`                        | `ezlo:sync`。変換して `config/ezlo/specs/navi` に書き出し、`ezlo check` する          |
| `tasks/lint.toml`                        | `lint:ezlo`。生成済みの spec が cheat と一致するかを確かめる（pre-push と CI で実行） |
| `config/zsh/lazy/mise.zsh`               | `ezlo init zsh` とキー割り当て                                                        |
| `config/ezlo/tests/navi-to-ezlo_test.py` | 変換の regression（`mise run test:ezlo`）。配置しない                                 |

cheat を編集したら、リポジトリで次を実行し、生成された spec も一緒にコミットします。

```sh
mise run ezlo:sync
```

`*.secret.cheat.md` から生成した `*.secret.ezlo` は、cheat と同じく `.gitignore` でコミットから外します。
手で書く spec は `config/ezlo/specs/` の `navi/` 以外の場所に置きます（`ezlo:sync` は `navi/` の中を作り直すため）。

## キー割り当て

| 操作                 | navi                                              | ezlo                                                                                  |
| -------------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------- |
| チートシートから選ぶ | `Ctrl-G`（Linux は `Alt-Shift-G`）                | `Ctrl-Q Ctrl-E`（Linux は `Alt-Shift-Q Alt-Shift-E`）                                 |
| 補完                 | なし                                              | 入力に合わせて dropdown が開き、`Tab` で確定する                                      |
| 履歴検索             | なし（`Ctrl-R` は fzf / atuin）                   | 無効化（`zstyle ':ezlo:keys' search ''`）                                             |
| その他               | `Ctrl-Q Ctrl-Q` などの独自 widget（`widget.zsh`） | `Alt-E` 設定、`Alt-H` コマンドの説明、`Ctrl-Space` そのディレクトリでよく使うコマンド |

ezlo の既定の `Ctrl-G` は navi が使い続けるため、picker は空いている `Ctrl-Q Ctrl-E` に移しています。
キーは `zstyle ':ezlo:keys' <名前> '<キー>'` で変えられ、`''` で無効になります。

## navi の cheat の変換

| navi                                                    | ezlo                                                                                 |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| `% tags` と `# comment`                                 | `recipe "[tags] comment"`                                                            |
| 複数行の snippet                                        | `widget.zsh` の navi widget と同じく 1 行にまとめる                                  |
| `<var-name>`                                            | `<var_name>`（ezlo は小文字・数字・`_` の名前しか認識しない）                        |
| `$ var: command`                                        | file ごとの `type <tags>__<var>`。command は navi と同じく zsh（`zsh -f`）で実行する |
| `--column` / `--delimiter` / `--header-lines` / `--map` | generator の中で再現し、挿入する値と表示する行を別の列にする                         |
| `--multi`                                               | `arg <var...>`（`Space` で複数選び、空白区切りで挿入する）                           |
| generator の中の `<other>`                              | type の引数にする（`<other>` を先に選んでから候補を出す）                            |
| 空行の候補（何も足さない選択肢）                        | ezlo は値が空の候補を捨てるため、空白 1 文字の候補（表示は `(empty)`）にする         |

navi と挙動が違う点:

- 挿入する値に空白や記号があると、ezlo がシングルクォートで囲む。`"<prefix><message>"` のように cheat 側で
  ダブルクォートしていると `"'memo: 'm"` のように二重に囲まれるため、確定前に直す。
- generator の中だけで使い、snippet の本文に無い変数は ezlo では聞かれず空になる。
- `--preview`・`--query`・`--fzf-overrides` などの fzf 向けの指定と、`--expand` は再現しない。
- generator の時間制限は 10 秒（`config/ezlo/config.toml`）。超えると候補が出ない。
- ezlo は 0.x で、spec の形式が変わることがある。バージョンを上げたら `mise run test:ezlo` と `mise run ezlo:sync` を実行し、差分をコミットする。

## navi と ezlo の使い分け

- navi: fzf の preview や細かい選択（`--fzf-overrides`）を使う cheat、パイプ用の snippet（`Ctrl-Q Ctrl-Q`）、snippet のコピー。
- ezlo: 同じ cheat を、入力中のコマンドの補完や `Alt-H` の説明と合わせて使うとき。navi の cheat に無いコマンドの引数も spec や zsh の補完から出る。
