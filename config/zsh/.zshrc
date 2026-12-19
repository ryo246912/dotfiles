# cSpell:disable

# Disable T3 Code analytics and OpenTelemetry.
export T3CODE_TELEMETRY_ENABLED=false
export T3CODE_OTEL_SDK_DISABLED=true

# launch tmux when start zsh
should_auto_attach_tmux=0

case "${TERM:-}" in
  ghostty|xterm-ghostty)
    should_auto_attach_tmux=1
    ;;
  *)
    case "${TERM_PROGRAM:-}" in
      ghostty|Ghostty)
        should_auto_attach_tmux=1
        ;;
    esac
    ;;
esac

if [ "$should_auto_attach_tmux" -eq 1 ] && command -v tmux &> /dev/null && [ -z "$TMUX" ]; then
  tmux attach || tmux
fi

for file in $XDG_CONFIG_HOME/zsh/*.zsh; do
  [[ "$file" == *lazy.zsh ]] && continue
  # work.zsh は HOST_ENV に work が含まれる場合のみ読み込む
  if [[ "$file" == *work.zsh ]]; then
    [[ "${HOST_ENV:-}" == *work* ]] || continue
  fi
  source "$file"
done

### sheldon (zsh プラグインマネージャ) ###
# プラグインは config/sheldon/plugins.toml で管理し、romkatv/zsh-defer により
# zinit の turbo mode 相当の遅延ロードを行う。sheldon 本体は mise で導入する。

# macOS 限定プラグイン（zsh-auto-notify 等）を有効化する profile
if [ "$(uname)" = "Darwin" ]; then
  export SHELDON_PROFILE="macos"
fi

if command -v sheldon >/dev/null 2>&1; then
  # `sheldon source` の出力をキャッシュして起動を高速化する
  # 設定や lock が更新されたら再生成する（sheldon lock --update にも追従する）。
  # Sheldon 0.8.5 の resolve_paths と同じ優先順位。空文字も「指定済み」と扱う。
  _sheldon_conf_dir="${XDG_CONFIG_HOME-$HOME/.config}"
  _sheldon_conf_dir="${_sheldon_conf_dir:+${_sheldon_conf_dir}/}sheldon"
  _sheldon_conf_dir="${SHELDON_CONFIG_DIR-$_sheldon_conf_dir}"
  _sheldon_conf="${SHELDON_CONFIG_FILE-${_sheldon_conf_dir:+${_sheldon_conf_dir}/}plugins.toml}"
  if (( ! ${+SHELDON_CONFIG_DIR} && ${+SHELDON_CONFIG_FILE} )); then
    _sheldon_conf_dir="${_sheldon_conf:h}"
  fi
  _sheldon_data="${XDG_DATA_HOME-$HOME/.local/share}"
  _sheldon_data="${_sheldon_data:+${_sheldon_data}/}sheldon"
  _sheldon_data="${SHELDON_DATA_DIR-$_sheldon_data}"
  _sheldon_lock="${_sheldon_data:+${_sheldon_data}/}plugins${SHELDON_PROFILE:+.${SHELDON_PROFILE}}.lock"
  # 相対パスは起動ディレクトリも含めて識別する。区切りは NUL にして特殊文字を保つ。
  # config・data・profile の切り替えで別の生成結果を再利用しない。
  _sheldon_key=$(printf '%s\0' "${_sheldon_conf:a}" "${_sheldon_conf_dir:a}" "${_sheldon_data:a}" "${SHELDON_PROFILE-}" | command shasum -a 256)
  _sheldon_cache="${XDG_CACHE_HOME}/sheldon/plugins.${_sheldon_key%% *}.zsh"
  if [[ ! -r "$_sheldon_cache" || "$_sheldon_conf" -nt "$_sheldon_cache" || "$_sheldon_lock" -nt "$_sheldon_cache" ]]; then
    # 並行起動でも他のシェルの一時ファイルを上書きしない。
    if command mkdir -p "${_sheldon_cache:h}" && _sheldon_tmp=$(command mktemp "${_sheldon_cache}.XXXXXX"); then
      if sheldon source > "$_sheldon_tmp"; then
        command mv "$_sheldon_tmp" "$_sheldon_cache"
      else
        print -u2 -- "sheldon: source の生成に失敗しました。既存キャッシュがあれば使用します。"
      fi
      command rm -f "$_sheldon_tmp"
    fi
  fi
  [[ -r "$_sheldon_cache" ]] && source "$_sheldon_cache"
  unset _sheldon_conf _sheldon_conf_dir _sheldon_data _sheldon_key _sheldon_cache _sheldon_lock _sheldon_tmp
fi

# lazy.zshを遅延読み込み（zinit の null プラグイン + atinit 相当）。
# zsh-defer が読み込めていれば遅延ロード、無ければ同期で読み込む。
if (( $+functions[zsh-defer] )); then
  zsh-defer source "${HOME}/.config/zsh/lazy.zsh"
else
  source "${HOME}/.config/zsh/lazy.zsh"
fi
