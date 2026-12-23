# ezlo

[ezlo](https://github.com/denisidoro/ezlo) は navi の作者による、spec（`.ezlo`）駆動の zsh 補完と recipe launcher です。
navi と並行して使うため、チートシートは navi の cheat（`config/navi/cheats/*.cheat.md`）を正とし、ezlo の spec はそこから生成します。

## 構成

| ファイル                              | 役割                                                                                          |
| ------------------------------------- | --------------------------------------------------------------------------------------------- |
| `config/mise/config.toml`             | `github:denisidoro/ezlo` で導入する（macOS Intel 向けのバイナリは配布されていない）           |
| `config/ezlo/config.toml`             | generator の時間制限                                                                          |
| `config/ezlo/scripts/navi-to-ezlo.py` | navi の cheat を ezlo の spec に変換する（配置しない）                                        |
| `config/ezlo/specs/navi/*.ezlo`       | 変換した spec。dotfiles で `~/.config/ezlo/specs/navi` に配置され、ezlo が既定で読む          |
| `tasks/ezlo.toml`                     | `ezlo:sync`。変換して `config/ezlo/specs/navi` に書き出し、`ezlo check` する                  |
| `tasks/lint.toml`                     | `lint:ezlo`。生成済みの公開 spec が公開 cheat と一致するかを確かめる（pre-push と CI で実行） |
| `config/zsh/lazy/mise.zsh`            | `ezlo init zsh` とキー割り当て                                                                |
| `tasks/test.toml`                     | `test:ezlo`。生成済みの spec を `ezlo check` で検証する                                       |

cheat を編集したら、リポジトリで次を実行し、生成された spec も一緒にコミットします。

```sh
mise run ezlo:sync
mise bootstrap dotfiles apply
```

dotfiles は `config/ezlo/specs/navi` のファイルを 1 つずつ symlink するため、spec を追加・削除したときは `apply` で配置し直します（`~/dotfiles` の checkout で実行する）。

`*.secret.cheat` / `*.secret.cheat.md` から生成した `*.secret.ezlo` は、cheat と同じく `.gitignore` でコミットから外します。
そのため `ezlo:sync` は `apply` の前に自動では動かず、secret の cheat を変えたマシンで `ezlo:sync` と `apply` を実行して手動で同期します。
secret かどうかは拡張子を除いた名前が `.secret` で終わるかで決め、`a.secret.backup.cheat.md` のように途中にあるだけなら公開の cheat として扱います。
`lint:ezlo` は `--public-only` で秘密の cheat を読み取らず、公開 spec の一致だけを検査します。秘密の cheat の変換・検証は `ezlo:sync` で行います。
secret の spec だけが secret の変数を読み、コミットする spec は公開の cheat の変数だけで作ります。
出力の directory は `0700`、spec は `0600` で書き出します。
同期中の作業出力は `config/ezlo/specs/.ezlo-sync/` に置き、`.gitignore` と 3 つの `mise*.toml` の `exclude` で Git の収集と dotfiles の配置から外します。
入力の読み取りから同期をファイルロックで直列化し、`ezlo check` の成功後に directory を atomic に交換します。変換・検証・交換の失敗時は既存の出力を保持します。
交換には macOS の `renamex_np` / Linux の `renameat2` を使うため、作業領域と出力先を同じ directory の配下に置き、directory の交換に対応した filesystem を使います。
入力の編集は同期と重ねず、最後の編集が終わってから同期し、成功後に必要な再配置を行います。
強制終了で残った作業出力は次の同期で削除します。
手で書く spec は `config/ezlo/specs/` の `navi/` 以外の場所に置きます（`ezlo:sync` は `navi/` の中を作り直すため）。

## キー割り当て

| 操作                 | navi                                              | ezlo                                                                                  |
| -------------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------- |
| チートシートから選ぶ | `Ctrl-G`（Linux は `Alt-Shift-G`）                | `Ctrl-Q Ctrl-E`（Linux は `Alt-Shift-Q Alt-Shift-E`）                                 |
| 補完                 | なし                                              | 入力に合わせて dropdown が開き、`Tab` で確定する                                      |
| 履歴検索             | なし（`Ctrl-R` は fzf / atuin）                   | 無効化（`zstyle ':ezlo:keys' search ''`）                                             |
| その他               | `Ctrl-Q Ctrl-Q` などの独自 widget（`widget.zsh`） | `Alt-E` 設定、`Alt-H` コマンドの説明、`Ctrl-Space` そのディレクトリでよく使うコマンド |

ezlo の既定の `Ctrl-G` は navi が使い続けるため、picker は空いている `Ctrl-Q Ctrl-E` に移しています。
キーは `zstyle ':ezlo:keys' <名前> '<キー>'` で変えられます。`search` など空文字列を受け付けるキーは `''` で無効にできます。
`pick` と `search` は `config/zsh/lazy/mise.zsh` が初期化直前に設定し直すため、同ファイル内の `zstyle` を変更します（`pick` は macOS と Linux の分岐があります）。
`cancel` はこの方法に対応せず、Esc は独自 widget で ezlo の取消と vi の normal mode への切替を処理します。

## navi の cheat の変換

| navi                                                    | ezlo                                                                                                                                                                                                                           |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `% tags` と `# comment`                                 | `recipe "[tags] comment"`                                                                                                                                                                                                      |
| 同名の `.cheat` と `.cheat.md`                          | navi と同じく 1 つの spec にまとめる                                                                                                                                                                                           |
| 複数行の snippet                                        | 改行を ANSI-C 引用で表し、同じ zsh 内の `eval` で復元する。placeholder は評価前に `printf %q` で再引用し、引用内の改行・継続行・コマンドの区切りを保つ                                                                         |
| `<var-name>`                                            | `<var_name>`（ezlo は小文字・数字・`_` の名前しか認識しない。衝突する名前は連番で分ける）                                                                                                                                      |
| `"a<x>b"` など、引用符の中の `<x>`                      | `"a"<x>"b"`（ezlo が値をクォートするため、引用符を閉じて開き直す。`"${<x>[@]}"` はそのまま）                                                                                                                                   |
| `$ var: command`                                        | file ごとの `type <tags>__<var>`。command は navi と同じく zsh（`zsh -f`）で実行する                                                                                                                                           |
| `--column` / `--delimiter` / `--header-lines` / `--map` | generator の中で再現し、挿入する値と表示する行を別の列にする                                                                                                                                                                   |
| `--multi`                                               | `arg <var...>`（`Space` で複数選び、空白区切りで挿入する）。引用符の中でしか使わない変数は、navi が 1 つの文字列にまとめて渡すため、`arg <var>` の単一選択にする                                                               |
| generator の中の `<other>`                              | type の引数にする。snippet の本文に無い `<other>` は、本文の末尾の `# <other>` で ezlo に先に聞かせる                                                                                                                          |
| 本文へ書き込むべき静的な候補の変数                      | `_` で始まる断片の変数（`<_--stat>`）、引用符の外の複数語の候補（`--pickaxe-regex -S`）、隣の `<x>` と語を作る候補（`<opt><file>`）は、候補ごとに recipe を作る（ラベルに ` (--stat)` を足す）。候補が動的なものは再現できない |
| 単独の `<command>` / `<cmd>` / `<condition>`            | `${(Q)${(z)${:-<command>}}}` にし、入力した複数語のコマンドを語に分けて展開する                                                                                                                                                |
| 空行の候補（何も足さない選択肢）                        | 通常の変数では ezlo が空の候補を捨てるため候補にしない。generator だけが使う断片の変数は、空白 1 つの値を `(empty)` と表示して残す                                                                                             |
| `; ezlo:skip`（cheat 内の独自の行）                     | 次の `%` までの snippet を変換しない（navi は `;` 始まりの行を無視する）。psql のプロンプト、SQL、JavaScript など zsh で実行できないものに使う                                                                                 |

navi と挙動が違う点:

- 挿入する値に空白や記号があると、ezlo がシングルクォートで囲む。cheat 側のダブルクォートは上の変換で外すが、
  `sh -c "cd <dir>"` のように 1 つの引用の中で複数語に分けて使うものは、値に空白があると意図と変わる。
- コマンド名を引用して alias 展開を避ける cheat でも、その引用は変換時に外れる。ezlo が引用せず挿入する単純な名前（`vim` など）は、zsh の alias（`vim=nvim` など）で展開される。
- generator の中だけで使い、snippet の本文に無い変数は、上の `# <other>` の注釈で聞く。注釈はシェルのコメントなので実行には影響しない。
- `--preview`・`--query`・`--fzf-overrides` などの fzf 向けの指定と、`--expand` は再現しない。
- `@tag` による別タグの変数参照は再現しない。現在の cheat には使用がなく、共有する変数は同じ `% tags` に定義する。
- 静的候補を本文へ展開するときも `--headers` / `--header-lines` を適用する。`--column` / `--delimiter` / 任意の `--map` は同じ結果を保証できないため、静的展開では変換エラーにする（後述の `%q` map の除去は対応する）。
- 静的候補として読む `echo -e` は単一の引用リテラルに限り、引用符の外に別の引数やシェル構文があれば変換エラーにする。通常変数の pipeline は静的展開せず generator で実行する。`_` 始まりの動的な断片は変換エラーにする。
- `echo -e` の候補を本文へ展開するときに再現するエスケープは `\n` だけとし、`\t`・`\c`・二重バックスラッシュなどは変換エラーにする。
- `--delimiter` の `\s` `\S` `\d` `\w` は POSIX の文字クラスにする。それ以外の英字のエスケープ（`\t` など）は変換時にエラーにする。記号のエスケープ（`\.` や `\|` など）は `[.]` / `[|]` の文字クラスにし、awk の `-F` による二段階の解釈でも意味を保つ。文字クラス内のエスケープ、二重バックスラッシュ（`\\s+` など）、そのほか再現できないエスケープはエラーにする。
- `--delimiter` の閉じない文字クラスと `\^` は、awk で安全に再現できないため変換エラーにする。
- `--map 'printf "%q" "$(cat)"'` は、ezlo が値を自分で引用するため変換しない（残すと二重に escape される）。
- 空の候補を「全部」の意味で使う選択肢（`-H ''` のような引数）は、通常の変数では選べない。断片の変数だけ `(empty)` で残す。
- `<command>` / `<condition>` の展開は語に分けて引用を外すだけで、変数参照・コマンド置換や `&&`・パイプなどのシェル構文は再展開しない。条件には `1 -eq 2` や `-n "text"` のようなリテラルを使う。`-n "$var"` は `$var` 自体を非空文字列として調べるため、変数の検査には使えない。空の語も保持しないため `-n ""` の検査には使えない。再展開が必要な場合は、明示的に `zsh -c` を呼ぶコマンド形式の `if` を使う。
- 複数行 snippet のうち、cheat に変数定義がない placeholder は、ezlo のコマンド文法から型を推定できず自由入力になります。定義済みの変数は生成した `arg` の型を使います。
- generator の時間制限は 10 秒（`config/ezlo/config.toml`）。超えると候補が出ない。
- ezlo は 0.x で、spec の形式が変わることがある。バージョンを上げたら `mise run ezlo:sync`、`mise run lint:ezlo`、`mise run test:ezlo` を実行し、差分をコミットする。
  `test:ezlo` は CI では動かないため、手元で実行する。
- macOS Intel 向けのバイナリは配布されていないため対象外にしている（このリポジトリの他のツールも Apple Silicon を前提にしている）。

## zsh の設定

- `Tab` は `config/zsh/lazy/mise.zsh` が ezlo の初期化後に `source <(fzf --zsh)` で fzf の補完を読み込むと、`fzf-completion` に結び直される。
  fzf は結び直す前の割り当て（ezlo の `_ezlo_tab`）を覚えていて、`**` のトリガーが無いときはそちらに任せるため、
  通常の Tab は ezlo の dropdown のまま使える。fzf より先に ezlo を読み込んでいる前提なので、読み込み順を変えるときは確かめる。
- `Esc` は vi モード（`bindkey -v`）で normal mode に入るキーでもある。ezlo は `Esc` を自分の cancel に割り当てるため、
  `config/zsh/lazy/mise.zsh` で ezlo の UI（menu・説明・翻訳）が開いているときだけ ezlo に任せ、それ以外は normal mode に入るようにしている。

## navi と ezlo の使い分け

- navi: fzf の preview や細かい選択（`--fzf-overrides`）を使う cheat、パイプ用の snippet（`Ctrl-Q Ctrl-Q`）、snippet のコピー。
- ezlo: 同じ cheat を、入力中のコマンドの補完や `Alt-H` の説明と合わせて使うとき。navi の cheat に無いコマンドの引数も spec や zsh の補完から出る。
