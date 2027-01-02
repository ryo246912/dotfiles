eval "$(mise activate zsh)"

# `mise activate zsh` が生成したshell/deactivate対応functionを保持し、その外側で
# install/lock後のlockfile同期を行う。直接`command mise`を呼ぶとactivate固有処理が失われる。
functions[_mise_activated]="$functions[mise]"
mise() {
    # activateが生成したfunctionへ全引数をそのまま渡し、shell/deactivateを含む
    # mise本来の挙動を維持する。成功後は毎回lockfileの差分だけを確認することで、
    # 増減するglobal optionやinstall aliasを独自に解析せず保守できるようにする。
    _mise_activated "$@"
    local exit_status=$?
    (( exit_status == 0 )) && _sync_mise_dotfile_locks
    return $exit_status
}

# 補完ファイル生成用のディレクトリ
MISE_COMPLETIONS_DIR="$HOME/.cache/mise/completions"
mkdir -p "$MISE_COMPLETIONS_DIR"

# 補完ファイル生成とロードの関数
__generate_and_load_completion() {
    local tool="$1"
    local completion_file="$MISE_COMPLETIONS_DIR/_${tool}"

    case "$tool" in
        "atuin")
            [ ! -f "$completion_file" ] && atuin gen-completions --shell zsh > "$completion_file" 2>/dev/null
            fpath=("$MISE_COMPLETIONS_DIR" $fpath)
            ;;
        "aws-vault")
            curl -fs https://raw.githubusercontent.com/byteness/aws-vault/master/contrib/completions/zsh/aws-vault.zsh > "$completion_file" 2>/dev/null
            fpath=("$MISE_COMPLETIONS_DIR" $fpath)
            ;;
        "gh")
            [ ! -f "$completion_file" ] && gh completion -s zsh > "$completion_file" 2>/dev/null
            fpath=("$MISE_COMPLETIONS_DIR" $fpath)
            ;;
        "wt")
            [ ! -f "$completion_file" ] && wt completion zsh > "$completion_file" 2>/dev/null
            fpath=("$MISE_COMPLETIONS_DIR" $fpath)
            ;;
        "gwq")
            [ ! -f "$completion_file" ] && gwq completion zsh > "$completion_file" 2>/dev/null
            fpath=("$MISE_COMPLETIONS_DIR" $fpath)
            ;;
        "mise")
            # 補完 script の中身は mise の版で変わる（以前は usage CLI の complete-word を呼び、
            # 今は mise 自身の __complete_word__ を呼ぶ）。mise 本体が更新されたら作り直す。
            # `mise` は上で function に置き換えているため、実体の path は $commands から引く。
            if [[ ! -s "$completion_file" || "${commands[mise]}" -nt "$completion_file" ]]; then
                local completion_tmp
                if completion_tmp=$(command mktemp "${completion_file}.XXXXXX") &&
                    mise completion zsh > "$completion_tmp" 2>/dev/null &&
                    [[ -s "$completion_tmp" ]] &&
                    command mv -f -- "$completion_tmp" "$completion_file"; then
                    :
                else
                    [[ -n "$completion_tmp" ]] && command rm -f -- "$completion_tmp"
                fi
            fi
            fpath=("$MISE_COMPLETIONS_DIR" $fpath)
            ;;
        "docker")
            if [[ ! -s "$completion_file" ]]; then
                # 旧い空 stub は共有 fpath に残っていてもシステム補完を隠さないよう除く。
                [[ -f "$completion_file" ]] && command rm -f -- "$completion_file"
                local completion_tmp
                completion_tmp=$(command mktemp "${completion_file}.XXXXXX") || return 1
                if docker completion zsh > "$completion_tmp" 2>/dev/null && [[ -s "$completion_tmp" ]]; then
                    command mv -f -- "$completion_tmp" "$completion_file" || {
                        command rm -f -- "$completion_tmp"
                        return 1
                    }
                else
                    command rm -f -- "$completion_tmp"
                    return 1
                fi
            fi
            fpath=("$MISE_COMPLETIONS_DIR" $fpath)
            # compinit は main.zsh で実行済みなので、初回生成時も登録する。
            autoload -Uz _docker
            compdef _docker docker
            ;;
        "ov")
            [ ! -s "$completion_file" ] && ov --completion zsh > "$completion_file" 2>/dev/null
            fpath=("$MISE_COMPLETIONS_DIR" $fpath)
            ;;
        "taws")
            taws completion zsh > "$completion_file" 2>/dev/null
            fpath=("$MISE_COMPLETIONS_DIR" $fpath)
            ;;
    esac
}

# atuin
if command -v atuin >/dev/null 2>&1; then
    # 18.13.0 以降は既定で ? が Atuin AI にbindされるため無効化する
    eval "$(atuin init zsh --disable-up-arrow --disable-ctrl-r --disable-ai)"
    export ATUIN_CONFIG_DIR="$HOME/.config/atuin"
    __generate_and_load_completion "atuin"
    # daemon は config.toml の daemon.autostart で必要時に自動起動される
fi

# aws-vault
if command -v aws-vault >/dev/null 2>&1; then
    __generate_and_load_completion "aws-vault"
fi

# aqua
if command -v aqua >/dev/null 2>&1; then
    export AQUA_GLOBAL_CONFIG="$HOME/.config/aqua/aqua.yaml"
fi

# bat
if command -v bat >/dev/null 2>&1; then
    export BAT_THEME="Monokai Extended"
    __generate_and_load_completion "bat"
fi

# delta
if command -v delta >/dev/null 2>&1; then
    compdef _gnu_generic delta
fi

# docker
if command -v docker >/dev/null 2>&1; then
    __generate_and_load_completion "docker"
fi

# ezlo
if command -v ezlo >/dev/null 2>&1; then
    # Ctrl-G は navi（widget.zsh）、Ctrl-R は fzf / atuin に残し、ezlo の recipe picker は空いているキーに置く
    zstyle ':ezlo:keys' search ''
    if [ "$(uname)" = "Darwin" ]; then
        zstyle ':ezlo:keys' pick '^Q^E'
    else
        zstyle ':ezlo:keys' pick '^[Q^[E'
    fi
    eval "$(ezlo init zsh)"
    # ezlo は viins の Esc を _ezlo_esc に置き換え、menu を閉じる以外は何もしない。
    # `zstyle ':ezlo:keys' cancel ''` では空のキーを bind できず Esc が効かなくなるため、
    # ezlo の UI が開いているときだけ _ezlo_esc に任せ、それ以外は vi の normal mode に入る
    _ezlo_esc_or_vicmd() {
        if [[ -n $_ezlo_tr_state ]] || (( ${#_ezlo_explain_lines} || _ezlo_menu_visible )); then
            zle _ezlo_esc
        else
            zle vi-cmd-mode
        fi
    }
    zle -N _ezlo_esc_or_vicmd
    bindkey -M viins '^[' _ezlo_esc_or_vicmd
fi

# fnox
if command -v fnox >/dev/null 2>&1; then
    # BWS_ACCESS_TOKEN は bws provider 自体が要求する bootstrap 値なので、fnox activate より前に
    # 手動で export する。fnox set --global --provider age BWS_ACCESS_TOKEN で未設定のうちは
    # `fnox get` が失敗するだけで、shell 起動自体は落とさない。
    if [ -z "${BWS_ACCESS_TOKEN:-}" ]; then
        BWS_ACCESS_TOKEN="$(fnox get BWS_ACCESS_TOKEN 2>/dev/null)"
        [ -n "$BWS_ACCESS_TOKEN" ] && export BWS_ACCESS_TOKEN
    fi
    eval "$(fnox activate zsh)"
fi

# fzf
if command -v fzf >/dev/null 2>&1; then
    # キーバインド・補完（zinit 時代の key-bindings.zsh / completion.zsh 相当）
    source <(fzf --zsh)
    export FZF_DEFAULT_COMMAND='find "$PWD" -type d \( -path "$PWD/.*" -o -path "*/.claude/worktrees" \) -prune -o -not -name ".*" -type f -name "*" -print'
    export FZF_DEFAULT_OPTS='-m --height 40% --layout=reverse --border --bind ctrl-k:kill-line,alt-right:forward-word,alt-left:backward-word'
    if [ "$(uname)" != "Darwin" ]; then
        bindkey "^[R" fzf-history-widget # alt + shift + r
    fi
fi

# GitHub CLI
if command -v gh >/dev/null 2>&1; then
    __generate_and_load_completion "gh"
fi

# worktrunk
if command -v wt >/dev/null 2>&1; then
    eval "$(wt config shell init zsh)"
    __generate_and_load_completion "wt"
fi

# gwq
if command -v gwq >/dev/null 2>&1; then
    __generate_and_load_completion "gwq"
    source "$MISE_COMPLETIONS_DIR/_gwq"
fi

# mise
if command -v mise >/dev/null 2>&1; then
    __generate_and_load_completion "mise"
fi

# ov
if command -v ov >/dev/null 2>&1; then
    __generate_and_load_completion "ov"
    source "$MISE_COMPLETIONS_DIR/_ov"
fi

# taws
if command -v taws >/dev/null 2>&1; then
    __generate_and_load_completion "taws"
fi

# zabrze
if command -v zabrze >/dev/null 2>&1; then
    eval "$(zabrze init --bind-keys)"
fi

# zoxide
if command -v zoxide >/dev/null 2>&1; then
    mkdir -p "$HOME/.local/state/zoxide" 2>/dev/null
    export _ZO_DATA_DIR="$HOME/.local/state/zoxide"
    eval "$(zoxide init zsh --cmd j)"
fi
