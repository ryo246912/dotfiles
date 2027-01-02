# キーバインドをemacs風にする
# bindkey -e
# キーバインドをvi風にする
bindkey -v

# shift + Tabで逆Tab方向に移動
bindkey '^[[Z' reverse-menu-complete

# option(alt) + ←→で単語毎のカーソル移動
bindkey "^[[1;3C" forward-word
bindkey -M vicmd "^[[1;3C" forward-word
bindkey "^[[1;3D" backward-word
bindkey -M vicmd "^[[1;3D" backward-word

# Ghostty（macOS）の Option + ←→ は Esc+b / Esc+f を送る
bindkey -M viins '^[b' backward-word
bindkey -M vicmd '^[b' backward-word
bindkey -M viins '^[f' forward-word
bindkey -M vicmd '^[f' forward-word

# option(alt) + shift + ←で単語毎の削除
bindkey "^[[1;4D" backward-kill-word

# Option + Backspace（DEL / BS）で直前の単語を削除
bindkey -M viins '^[^?' backward-kill-word
bindkey -M viins '^[^H' backward-kill-word

# Delete / Home / End（通常モード・application cursor mode・tmux）
bindkey -M viins '^[[3~' delete-char
bindkey -M viins '^[[H' beginning-of-line
bindkey -M viins '^[OH' beginning-of-line
bindkey -M viins '^[[1~' beginning-of-line
bindkey -M viins '^[[F' end-of-line
bindkey -M viins '^[OF' end-of-line
bindkey -M viins '^[[4~' end-of-line

# OS 共通で viins に Ctrl キーによる行編集を設定
bindkey -M viins '^A'  beginning-of-line
bindkey -M viins '^B'  backward-char
bindkey -M viins '^E'  end-of-line
bindkey -M viins '^F'  forward-char
bindkey -M viins '^H'  backward-delete-char
bindkey -M viins '^K'  kill-line
bindkey -M viins '^N'  history-search-forward
bindkey -M viins '^P'  history-search-backward
bindkey -M viins '^U'  backward-kill-line
bindkey -M viins '^Xv' quoted-insert
bindkey -M viins '^W'  backward-kill-word

if [ "$(uname)" != "Darwin" ]; then
  # viinsのkeymapにemacsのコマンドを設定(shift + alt-modifier)
  bindkey -M viins '^[A'  beginning-of-line
  bindkey -M viins '^[B'  backward-char
  bindkey -M viins '^[E'  end-of-line
  bindkey -M viins '^[F'  forward-char
  bindkey -M viins '^[H'  backward-delete-char
  bindkey -M viins '^[K'  kill-line
  bindkey -M viins '^[N'  history-search-forward
  bindkey -M viins '^[P'  history-search-backward
  bindkey -M viins '^[U'  backward-kill-line
  bindkey -M viins '^[Xv' quoted-insert
  bindkey -M viins '^[W'  backward-kill-word
fi
