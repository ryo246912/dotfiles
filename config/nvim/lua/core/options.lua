-- 真の色（24bit）を有効化（DSR問い合わせ不要にしてnvim起動時の遅延を防ぐ）
vim.opt.termguicolors = true

-- バックアップファイルを作らない
vim.opt.backup = false
-- スワップファイルを作らない
vim.opt.swapfile = false
-- CursorHold (LSP の auto hover など) が発火するまでの待ち時間 (デフォルト4000msは長すぎる)
vim.opt.updatetime = 500
-- マウス操作の有効化
vim.opt.mouse = "a"
-- コマンドラインの履歴上限を10000件にする
vim.opt.history = 10000
-- 表示中の pane だけを保存し、非表示の旧い buffer は次回起動時に復元しない。
-- 従来どおり全 buffer を復元したい場合は init.lua の読み込み前に false/0/"0"/"off" を設定する。
vim.g.session_visible_only = not vim.tbl_contains({ false, 0, "0", "off" }, vim.g.session_visible_only)
local sessionoptions = { "blank", "curdir", "folds", "help", "tabpages", "winsize", "terminal" }
if not vim.g.session_visible_only then
  table.insert(sessionoptions, "buffers")
end
vim.opt.sessionoptions = sessionoptions

-- vim-markdown (vim-polyglot) のデフォルトキーマップを無効化
vim.g.vim_markdown_no_default_key_mappings = 1

-- ファイラー(netrw)
-- ファイルタイプの自動検出、ファイルタイプ用の プラグインとインデント設定 を自動読み込み
vim.cmd("filetype plugin indent on")
-- ファイルツリーの表示形式、1にするとls -laのような表示になります
vim.g.netrw_liststyle = 1
-- ヘッダを非表示にする
vim.g.netrw_banner = 0
-- サイズを(K,M,G)で表示する
vim.g.netrw_sizestyle = "H"
-- 日付フォーマットを yyyy/mm/dd(曜日) hh:mm:ss で表示する
vim.g.netrw_timefmt = "%Y/%m/%d(%a) %H:%M:%S"
-- プレビューウィンドウを垂直分割で表示する
vim.g.netrw_preview = 1
-- Enterで、垂直分割表示
vim.g.netrw_browse_split = 2

-- エディタ表示関係
-- カーソルラインをハイライト
vim.opt.cursorline = true
vim.opt.cursorcolumn = true
-- 行番号を表示
vim.opt.number = true
-- 相対行番号の表示
-- vim.opt.relativenumber = false
-- シンタックスハイライト有効
vim.opt.syntax = "on"
-- カーソル位置表示
vim.opt.ruler = true
-- ステータスを常時表示
vim.opt.laststatus = 2
-- 入力したコマンドが右下に表示
vim.opt.showcmd = true

-- ステータスラインの右側に文字数カウント（カーソル位置/全体）を表示
_G.MyCharCount = function()
  local wc = vim.fn.wordcount()
  local cursor_pos = (wc.cursor_chars or wc.chars) + 1
  return cursor_pos .. "/" .. wc.chars .. " chars"
end

vim.opt.statusline = "%f %h%m%r%=%{v:lua.MyCharCount()} %-14.(%l,%c%V%) %P"
-- タイトルを表示
vim.opt.title = true

-- 検索関連
-- 検索ハイライトを有効
vim.opt.hlsearch = true
-- 検索時に大文字小文字を区別しない
vim.opt.ignorecase = true
-- 検索時に大文字が含まれたら大文字検索を無視しない
vim.opt.smartcase = true
-- インクリメンタルサーチ
vim.opt.incsearch = true

-- 入力関連
-- タブ文字の表示幅
vim.opt.tabstop = 2
-- 自動インデントのスペース幅
vim.opt.shiftwidth = 2
-- 改行時に同じレベルにインデントする
vim.opt.autoindent = true
-- 改行時に入力された行の末尾に合わせて次の行のインデントを増減する
vim.opt.smartindent = true
-- 対応する括弧を表示
vim.opt.showmatch = true
-- tabの代わり指定のspace数を入力
vim.opt.expandtab = true
-- カーソルを行頭、行末で止まらないようにする
vim.opt.whichwrap = "b,s,h,l,<,>,[,]"
-- BSで削除できるものを指定 (indent:行頭の空白, eol:改行, start:挿入モード開始位置より手前の文字)
vim.opt.backspace = "indent,eol,start"

-- コマンドラインモードで<Tab>キーによるファイル名補完を有効にする
vim.opt.wildmenu = true

-- デフォルトを垂直分割にする
vim.opt.diffopt = "vertical"

-- カーソル形状の変更
vim.opt.guicursor = "n-v-c:block,i-ci-ve:ver25,r-cr:hor20,o:hor50"

-- タブラインを常時表示し、各タブにタブローカルCWDのフォルダ名を表示
vim.opt.showtabline = 2
-- タブを閉じたら、その直前に表示していたタブへ戻る
vim.opt.tabclose = "uselast"

_G.MyTabline = function()
  local s = ""
  local current = vim.fn.tabpagenr()
  for i = 1, vim.fn.tabpagenr("$") do
    -- getcwd(-1, tabnr): tcdで設定したタブローカルCWD、未設定ならグローバルCWD
    local cwd = vim.fn.getcwd(-1, i)
    local dirname = vim.fn.fnamemodify(cwd, ":t")
    if dirname == "" then dirname = cwd end
    if i == current then
      s = s .. "%#TabLineSel#"
    else
      s = s .. "%#TabLine#"
    end
    s = s .. " " .. i .. ":" .. dirname .. " "
  end
  return s .. "%#TabLineFill#"
end

vim.opt.tabline = "%!v:lua.MyTabline()"
