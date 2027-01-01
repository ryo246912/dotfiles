# memo

## モード

- インサートモード
- ビジュアルモード
- 矩形ビジュアルモード
- コマンドモード(コマンドラインモード)
  - `q:`などで開けるのは、コマンドラインウィンドウ

・map・noremapの違いは、再帰的なマッピングかどうかということです。
noremap系の方が挙動としては直感的だと思うので、基本的には、noremap系を使う

map系 noremap系 モード
map noremap ノーマルモード、ビジュアルモード
nmap nnoremap ノーマルモード
vmap vnoremap ビジュアルモード
imap inoremap インサートモード
cmap cnoremap コマンドラインモード
tmap tnoremap ターミナルモード

## キーバインド

- <leader>はコマンド割り当てに使うキー
  <Leader>キーを使った複数キー入力にコマンドを割り当てるなら機能が被らない
- Vim では :substitute コマンド（短縮形: :s）を用いて`:%s/(置換前)/(置換後)/g`で置換するのが基本(/検索後は`:%s//(置換後)/g`)
- % は置換範囲を表し、ファイル全体を置換する、という意味を持ちます (cf. :h :%)。
  % を書かない場合、カーソルのある行だけが置換対象となります。

## テキストオブジェクト

operator + (motion/textobject)

- operator
  - c : change
  - y : yank
  - v : visualモードで選択
  - <> : shift {left,right} (インデント上げ下げ)
  - ~ : switch case
- motion or テキストオブジェクト
  テキストオブジェクト
  - d : delete
  - word : 単語 例、ciw
  - sentence : !?スペースタタブで区切られる
  - block : （）などの括弧 例、cib
    以下の境界を指定するワードとともに使用することもある
  - i : in(境界を含めない)
    - ci{囲み} → <入力> 文字の範囲内の入力を削除して挿入モードへ
    - cgn → . : 選択文字を削除して挿入モードへ
  - a : (境界を含める)
  - s : surround
    - cs{前}{後} : 囲みを前→後に変更 例.cs’"
    - ys{textobject}{囲み} : 囲みを挿入(大体iwだと思う)例.ysiw"
      - 範囲選択→ S{囲み} : 選択部分を囲む
    - ds{囲み} : 囲みを削除

## 検索マッチをインタラクティブに置換する

VSCode の Ctrl+F 検索→マッチ箇所ごとに確認しながら置換、に相当するやり方。

### 方法1: `:s` の `c` フラグ(confirm)で1件ずつ確認

`:%s/(置換前)/(置換後)/gc` とすると、マッチ箇所ごとに以下のプロンプトが出て、都度選べる。

- `y` : 置換する
- `n` : 置換せず次へ
- `a` : 残り全部置換
- `q` / `<Esc>` : 中断
- `l` : この箇所を置換して終了
- `^E` / `^Y` : 画面を1行下/上へスクロール(位置確認用、カーソルは動かない)

### 方法2: `cgn` + `.` でインタラクティブに置換

1. `/pattern<CR>` で置換したい文字列を検索(カーソル位置から検索を開始し、直後のマッチに移動)
2. `cgn` で最初のマッチを選択した状態で削除して挿入モードに入る
3. 置換後の文字列を入力して `<Esc>`
4. 次のマッチも置換したい場合は `.` を押すだけで同じ置換を繰り返せる(不要な箇所はスキップして次のマッチまで `n` で移動してから `.` )

`cgn` はノーマルモードでの操作なので、`.` によるリピートが効くのが `:s///gc` との違い。

`cgn` は `c`(change) + `gn`(motion) の組み合わせ。

- `n` : 検索コマンド `/pattern<CR>` のあとに使う「次のマッチへ移動」コマンドの `n`(next)がそのまま流用されている
- `g` : vim では既存の動作を拡張・特殊化するときによく付く接頭辞(`gg`, `gv`, `gj`, `gu` など)。`gn` は「`n`(次のマッチへ移動)」を「ビジュアル選択する」動作に拡張したもの
- 逆方向(前のマッチ)を選択するのは `gN`
- `gn` 単体でもマッチを選択できる(`vgn` と同じ効果)。`ygn`(ヤンク)、`dgn`(削除)など `c` 以外の operator とも組み合わせ可能

## ヤンク履歴をインタラクティブに選択してペースト

標準の nvim だけでは「ヤンクした履歴」を何件もは保持していない(ヤンクは基本的に `"0` レジスタに1件だけ、`"1`〜`"9` は delete/change の履歴)。過去のヤンクを一覧からインタラクティブに選んでペーストしたい場合はプラグインを使うのが手軽。

### 標準機能でできる範囲

- `:reg` / `:registers` : 現在のレジスタの中身を一覧表示(確認用。選択してペーストはできない)
- `"0p` : 直前のヤンク(delete/change では上書きされない専用レジスタ)
- `"1p`〜`"9p` : 行単位の直近の delete/change 履歴
- `"-p` : 1行未満の小さな削除(`x`, 途中までの `dw` など)
- 挿入モード/コマンドラインモードで `<C-r>{register}` : レジスタの内容をその場に挿入(例 `<C-r>0`)

### fzf 的にインタラクティブに選ぶ

fzf のようなあいまい検索 UI でレジスタ一覧から選んでペースト、というプラグインは存在する。

- `telescope.nvim` : ビルトインの `registers` picker → `:Telescope registers` でレジスタ一覧をあいまい検索して選択・ペースト
- `fzf-lua` : 同様に `registers` picker → `:FzfLua registers`
- ただしどちらも対象は「レジスタ」止まりで、何回も前のヤンクまでは遡れない。ヤンクの全履歴を保持してインタラクティブに選びたい場合は
  - `gbprod/yanky.nvim` : ヤンク履歴を保持するプラグイン。telescope/Snacks.picker/vim.ui.select と連携してヒストリーから選択してペーストできる(fzf-lua と組み合わせるには `vim.ui.select` を fzf-lua に登録する必要がある)
  - `AckslD/nvim-neoclip.lua` : クリップボード(ヤンク)履歴管理プラグイン。telescope/fzf-lua の picker 経由でインタラクティブに選択・ペースト可能

このdotfilesでは `nvim-neoclip.lua` を導入済み(`config/nvim/lua/plugins/neoclip.lua`)。`<leader>y` で fzf-lua 経由のヤンク履歴ピッカーを開く。`<CR>`で`"`レジスタに設定し、直接ペーストする場合はfzf内で`<C-p>`を押す。

ヤンク・ペーストした範囲は一瞬ハイライトされる(nvim 0.13 の `vim.hl.hl_op` を `TextYankPost` / `TextPutPost` で呼ぶ。`config/nvim/lua/core/autocmds.lua`)。

## コメントアウトの toggle

`tpope/vim-commentary` を導入済み(`config/nvim/lua/plugins/editor.lua`)。`gc` operator でコメントアウトの toggle ができる(すでにコメントアウトされていれば解除される)。

- カーソル行だけを toggle : `gcc`
- 選択行(ビジュアルモード)を toggle : 範囲選択→ `gc`
- motion/テキストオブジェクトと組み合わせて toggle : 例. `gcap`(段落), `gc3j`(カーソル行+下3行)

## 画像の表示・貼り付け(Markdown)

`config/nvim/lua/plugins/markdown.lua` で `folke/snacks.nvim`(画像表示)と `HakonHarnes/img-clip.nvim`(クリップボード画像の貼り付け)を導入済み。

### 画像を表示する

- Markdown を開くと `![alt](path)` の画像が snacks.nvim で表示される
  - ghostty : バッファ内に inline 表示
  - wezterm など inline 非対応の端末 : カーソルを画像リンクに置いたときにフロートで表示(snacks が端末を判定して自動で切り替える)
- `<leader>ih` : カーソル位置の画像をフロートで表示(inline 表示中でも大きく見たいときに使う)
- 相対パスは編集中のファイル基準で解決される。見つからない場合は `assets/` `images/` `img/` などの定番ディレクトリも探索される
- PNG 以外(JPG / WebP など)の表示には ImageMagick(`magick`)が必要。mac は `config-mac/mise/config.mac.toml` の `brew:imagemagick` で導入される
- tmux 内で表示するには `allow-passthrough on` が必要(`config/tmux/tmux.conf` で設定済み)
- 表示されないときは `:checkhealth snacks` で端末・ImageMagick の対応状況を確認する

PDF は snacks.nvim ではなく image.nvim の簡易ビューア(`config/nvim/lua/plugins/image.lua`)で開く。

### クリップボードの画像を貼り付ける

1. スクリーンショットなどの画像をクリップボードにコピーする(mac なら `cmd+ctrl+shift+4` など)
2. Markdown を開いて、画像を入れたい行で `<leader>ip`(または `:PasteImage`)
3. ファイル名を聞かれるので入力して `<CR>`(空のまま `<CR>` で日時のファイル名になる)
4. 編集中のファイルと同じ階層の `assets/` に PNG で保存され、`![](assets/<ファイル名>.png)` が挿入される

- クリップボード上のファイルパスや画像 URL を貼り付けた場合も、画像としてコピー/ダウンロードしてリンクを挿入する
- 必要なコマンド : mac は `pngpaste`(`config-mac/mise/config.mac.toml` の `brew:pngpaste`)、Linux は `xclip`(X11)か `wl-clipboard`(Wayland)
- 動かないときは `:checkhealth img-clip` で依存コマンドを確認する

## LSP の表示(inlay hint / hover)と保存時の format

`config/nvim/lua/plugins/lsp.lua` と `config/nvim/lua/core/file_actions.lua` で設定している。

### inlay hint

引数名や推論された型などを、コードの横に薄い文字で表示する。デフォルトで有効。

- `<leader>xh`(`:InlayHintsToggle`) : 表示/非表示を切り替える(状態は保存されないので、再起動すると有効に戻る)
- Python は basedpyright を使う。pyright は inlay hint に未対応のため(Mason が basedpyright を自動インストールする)
  - basedpyright は `basedpyright.analysis` の設定を読むので、`python.analysis` の設定(`typeCheckingMode = "basic"` など)を同じ内容で渡している

### カーソル位置の hover(型・ドキュメント)

VSCode のように、シンボルの上でカーソルを止めると型やドキュメントを popup で表示する。デフォルトで有効。

- 表示までの待ち時間は `updatetime`(500ms、`config/nvim/lua/core/options.lua`)
- カーソルを動かすと閉じる。popup にフォーカスは移らないので、そのまま編集を続けられる
- ノーマルモードのときだけ表示する。情報が無い場所では何も表示しない
- `<leader>xk`(`:AutoHoverToggle`) : 有効/無効を切り替える
- popup の中を読みたい・スクロールしたいときは `K` で開く(こちらはフォーカスできる)

### 保存時の format(save hook)

`:w` で保存すると、ファイルタイプに応じた formatter が自動で実行される(gofmt / ruff / oxfmt / taplo / LSP format など)。

- `<leader>xs`(`:SaveHooksToggle`) : 保存時の format の有効/無効を切り替える
- `<leader>xf`(`:FormatBuffer`) : 現在のバッファを手動で format する
- CLI の formatter はファイルを書き換えた後にバッファを読み直す。読み直しで消える syntax ハイライトと LSP の接続(inlay hint・診断)は自動で復元している

## 行の由来・履歴を lazygit で見る

lazygit 0.68 の `--blame` / `--line-range` を使い、`<leader>gg` と同じフローティングの lazygit で表示する(`config/nvim/lua/plugins/git.lua`)。

- `<leader>gh`(ノーマル) : カーソル行を最後に変えたコミットを開き、diff のその行を選ぶ。diff で `-` 行や前後の行を選んで `<enter>` を押すとさらに前のコミットへ遡れる。`<alt+left>` / `<alt+right>` で遡った位置を行き来する
- `<leader>gh`(ビジュアル) : 選択した行を変えたコミットだけに絞って表示する(`git log -L` 相当)。絞り込みは lazygit の `Reset` で外す
- lazygit は `--listen` で nvim ごとのソケットを待ち受けており、起動中(引っ込めた状態を含む)ならそこへ依頼を送る。入力途中のコミットメッセージなどは残る。lazygit がポップアップを開いている間や処理中は依頼が断られ、理由が通知される。ソケットのパスが約 100 バイトを超える環境では待ち受けず、毎回 lazygit を起動し直す(起動中の lazygit の状態は残らない)
- 行番号は保存済みのファイルで数えるため、未保存の変更があるときは止める。ステージしていない変更の行は、その前の内容の由来を表示する

## help

tagsファイルがあると以下が使える

- :help <xxx> :helpを開く
- ,{[,]} : タグジャンプ

## 他

- autocmd(自動コマンド機能)
  - VimEnterやVimLeaveイベントを使用して、Vimのセッション開始時や終了時に特定のアクションを実行
    autocmd VimEnter _ NERDTree
    autocmd VimEnter _ source ~/.local/state/vim/Session.vim | Obsession ~/.local/state/vim/Session.vim

## Neovim の設定を再読み込みする

`config/nvim/` 以下の Lua 設定を変更した場合は、変更した内容に応じて次の方法で再読み込みする。

- 現在開いている Lua ファイルだけを再実行する: `:luafile %`
- `init.lua` を再実行する: `:source $MYVIMRC`
- プラグインの設定を再読み込みする: `:Lazy reload <プラグイン名>`

`require()` で読み込み済みの Lua モジュールはキャッシュされるため、`:source $MYVIMRC` だけでは `lua/core/` や `lua/plugins/` 以下の変更が反映されない場合がある。また、autocmd、キーマップ、プラグインの初期化処理によっては、同じ設定を再実行すると処理が重複する場合がある。

確実にすべての変更を反映するには、`:qa` で Neovim を終了してから再起動する。編集中のファイルがある場合は、先に `:wa` ですべて保存してから `:qa` を実行する。

## プラグインの版を管理する

プラグインの版は、`config/nvim/lua/plugins/*.lua` の各プラグイン定義に書いた `commit` / `tag` で固定し、Renovate の PR で更新する。`lazy-lock.json` はリポジトリで管理せず、state dir に置く。版の正本は spec で、lockfile は起動時の自動インストールと `:Lazy restore` が読むだけ。

- ブランチを追う: 名前の次の行に `commit = "<40 桁の SHA>", -- renovate: branch=<ブランチ>` を書く。Renovate がそのブランチの最新コミットに書き換える
- リリースを追う: 名前の次の行に `tag = "<タグ>",` を書く。Renovate が新しいタグに書き換える
- `v3.x` のように版の形をしたリリース用ブランチ(neo-tree.nvim など)は、`renovate: branch=` では追わずに `tag` で固定する。Renovate の git-refs はこの名前を版とみなし、最新タグのコミットと `branch=<タグ>` に書き換えてしまうため
- 他のプラグインの `dependencies` にだけ書くプラグインは、`lua/plugins/deps.lua` に `lazy = true` を付けて固定する。`dependencies` 側には名前だけを書く
- lazy.nvim 自身の版は `config/nvim/init.lua` の `lazy_tag` に書く。初回の clone と spec の `tag` の両方がこの値を使う
- どちらも書かないプラグインは、`:Lazy update` のたびにブランチの最新へ進み、マシンごとに版がずれる。意図して止めているもの(`nvim-treesitter` など)は、`-- renovate:` を付けずに `commit` を書き、理由をコメントに残す
- Renovate の PR をマージしたら、`mise bootstrap dotfiles apply` のあと Neovim を起動し直してから `:Lazy update` を実行して書かれたコミットに切り替え、終わったらもう一度起動し直す。`init.lua` の `lazy_tag` は起動中に読み直されず、読み込み済みのプラグインは更新後も古いコードのまま動くため、更新の前と後の両方で起動し直す

ブランチを追う更新は、Renovate がコミットの日時を取得できないため `minimumReleaseAge` を待たずに作られる。プラグインの更新は 1 つの PR にまとまる。

## プラグイン由来のエラーを調べて直す

起動時やコマンド実行時に `Error in VimEnter Autocommands` のようなエラーが出たら、まずスタックトレースを下から読み、どこが原因かを切り分ける。

- 自分の設定ファイル(例: `~/.config/nvim/lua/core/autocmds.lua:26`)は、エラーを起こした処理を呼び出した場所
- その上にあるプラグインのファイル(例: `.../lazy/<プラグイン名>/lua/...:65`)が、実際にエラーを出している場所
- `[C]: in function 'assert'` のように `assert` で落ちている場合は、プラグインが想定していない値(取得できないパスなど)を受け取ったことが多い

### 原因がプラグイン側か確認する

1. `:Lazy` を開き、対象プラグインのインストール済みのコミットを確認する(プラグインの行で `<CR>` を押すと詳細が出る)
2. スタックトレースのファイルと行番号を、手元のファイル(`~/.local/share/nvim/lazy/<プラグイン名>/`)で開いて確認する
3. 本家リポジトリの最新版で同じ箇所が変わっていないか確認する。`git log -S "<行の文字列>" -- <ファイル>` で、その行が追加・削除されたコミットを探せる
4. 最新版で直っていれば、手元のプラグインが古いだけと判断できる。issue や PR もあわせて検索する

### 直し方

- 更新して直る場合: 対象プラグインの Renovate の PR をマージする。急ぐときは、プラグイン定義の `commit` を本家の新しいコミットに書き換えて PR にする。どちらも上と同じく、apply のあと起動し直して `:Lazy update` を実行し、終わったらもう一度起動し直す
- 更新で壊れた場合: プラグイン定義の `commit` / `tag` のうち書いてある方を更新前の値に戻し、同じ手順で `:Lazy update <プラグイン名>` を実行する。Renovate の PR が原因なら、その PR を revert する
- 本家で直っていない場合: 自分の設定側で、エラーになる呼び出し方を避ける(引数やオプションを変える、対象のバッファを絞るなど)

### プラグインを更新・再インストールできないとき

`:Lazy update` で `You have local changes in ... Please remove them to update.` と出る場合は、プラグインのディレクトリ(`~/.local/share/nvim/lazy/<プラグイン名>/`)内のファイルが書き換わっていて、lazy.nvim が上書きを避けて更新を止めている。

1. 何が変わったかを確認する: `git -C ~/.local/share/nvim/lazy/<プラグイン名> status --short`(`??` は追加されたファイルで、`diff` には出ない)と `git -C ~/.local/share/nvim/lazy/<プラグイン名> diff --stat`
2. プラグイン本体を自分で直していないなら、中身は本家から取り直せばよい。Neovim をすべて終了してからディレクトリごと消し、起動して `:Lazy update <プラグイン名>` を実行する。起動時の自動インストールは state dir の lockfile に残る古いコミットを入れることがあり、`:Lazy install` はインストール済みとして何もしないため、`:Lazy update` で spec の `commit` / `tag` に合わせる

   ```sh
   rm -rf ~/.local/share/nvim/lazy/<プラグイン名>
   ```

- Lazy の画面で `x`(削除)→ `I`(インストール)でも入れ直せるが、更新処理が動いている最中だと削除しきれないことがある。clone 中に `BUG: ... initial ref transaction called with existing refs` のような git の内部エラーが出たら、clone 先に前の ref が残っている状態なので、上の手順で Neovim を閉じてから消し直す
- それでも同じエラーになる場合は、Neovim を通さずに `git clone` を直接試し、そこでも再現するなら git 自体を更新する

#### ローカル変更が入る原因と防ぎ方

自分で編集していないのに書き換わる場合は、ファイルを再帰的に整形するツールがプラグインのディレクトリまで処理していることが多い(変更されたのが `.json` / `.yml` / `.md` などの整形対象だけなら、ほぼこれ)。

- この dotfiles の `mise run fix:*` タスク(`config/mise/tasks/fix.toml`)は、実行したディレクトリ以下の `**/*.md` などをすべて整形する。`$HOME` など広いディレクトリでは実行しない
- Neovim の保存時の自動整形で、プラグインのファイルを開いて保存すると書き換わる。中身を読むだけなら保存しない

### 起動を止めないための保険

起動時の autocmd などでプラグインの関数を呼ぶ場合は、`pcall` で包んでおくと、プラグインの不具合で起動全体がエラーになるのを防げる。失敗したときは `vim.notify` で内容を通知しておくと、エラーに気づける。

```lua
local ok, err = pcall(function()
  require("neo-tree.command").execute({ source = "filesystem", action = "show" })
end)
if not ok then
  vim.notify("neo-tree の起動に失敗しました: " .. tostring(err), vim.log.levels.WARN)
end
```
