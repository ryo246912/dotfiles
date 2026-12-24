#!/bin/bash
set -uo pipefail

# Docker Sandboxes 版の post-create / post-start 相当。
# sandbox 内で `sbx exec` から実行される（sbx には postCreateCommand が無いため、
# sbx-agent が sandbox へアタッチするたびに呼ぶ。全処理が冪等）。
#
# devcontainer の post-create.sh / post-start.sh のうち、sandbox 側で意味のある処理を行う。
# git 設定は sbx-agent が GIT_CONFIG_* で注入済みなのでここでは触らない。
#
# 失敗しても sandbox の起動は止めない（個々の処理を best-effort で進める）。

log_ok() { printf '✓ %s\n' "$1"; }
log_skip() { printf 'ℹ️ %s\n' "$1"; }
log_warn() { printf '⚠️ %s\n' "$1" >&2; }

scripts_dir="${HOME}/.config/devcontainer/scripts"

# image の Linux ツール設定は維持し、実行時の設定だけマウント済み dotfiles を参照する。
setup_shared_runtime() {
    local repo="${SBX_HOST_DOTFILES:-}" target="${HOME}/.config/devcontainer"
    local tasks="${MISE_CONFIG_DIR:-/mise}/tasks" file
    [ -n "$repo" ] && [ -d "$repo/config/devcontainer/tasks" ] || return 0
    if [ ! -L "$target" ] && [ -e "$target" ]; then
        if ! mv -T "$target" "$target.image"; then
            log_warn "image の設定を退避できないためホスト共有をスキップしました"
            return 1
        fi
    fi
    mkdir -p "$(dirname "$target")" || return 1
    ln -sfnT "$repo/config/devcontainer" "$target" || return 1

    # includes は /mise/tasks/*.toml。既存 image でも使えるよう参照先を差し替える。
    # 新しい task ファイルの追加・削除は次回アタッチ時に取り込む。
    mkdir -p "$tasks" || return 1
    for file in "$tasks"/*.toml; do
        [ -e "$file" ] || [ -L "$file" ] || continue
        local name="${file##*/}"
        if [ ! -f "$repo/config/devcontainer/tasks/$name" ] &&
            { [ "$name" != lessons.toml ] || [ ! -f "$repo/config/mise/tasks/lessons.toml" ]; }; then
            rm "$file" || return 1
        fi
    done
    for file in "$repo"/config/devcontainer/tasks/*.toml "$repo/config/mise/tasks/lessons.toml"; do
        [ -f "$file" ] || continue
        ln -sfn "$file" "$tasks/$(basename "$file")" || return 1
    done
    log_ok "実行時の設定・scripts・mise tasks はホストの dotfiles を参照します"
}

# ---------------------------------------------------------------------------
# ホストへの SSH 経路（通知 / host-tmux / plannotator tunnel が使う）
# ---------------------------------------------------------------------------
# devcontainer と同じ `mac-host` という SSH host 名で、ホストの sshd へ接続できるようにする。
# sandbox から見たホストは localhost ではなく host.docker.internal。
# 鍵は devcontainer 専用鍵（ホストの ~/.ssh/id_docker_devcontainer）をホストから read-only で
# マウントしているものを使う（個人鍵はマウントしない）。sbx はホストと同じ絶対パスに
# マウントするため、そのパスは SBX_HOST_SSH_KEY で渡される。
# 注意: 接続設定は ~/.config/ssh/config に書く。crit / host-tmux /
# ensure-plannotator-tunnel がこのパスを `ssh -F` で参照している。
setup_ssh_config() {
    local ssh_config="${HOME}/.config/ssh/config"
    local key="${SBX_HOST_SSH_KEY:-}"

    if [ -z "$key" ] || [ ! -f "$key" ]; then
        log_skip "ホスト通知用の SSH 鍵が無いため mac-host の設定をスキップしました（SBX_HOST_SSH_KEY=${key:-未設定}）"
        return 0
    fi

    # mount 元は read-only かつ権限が緩い場合があり ssh が鍵を拒否するため、コピーして 600 にする
    mkdir -p "${HOME}/.ssh"
    chmod 700 "${HOME}/.ssh"
    local local_key="${HOME}/.ssh/id_mac_host"
    if ! install -m 600 "$key" "$local_key" 2>/dev/null; then
        log_warn "SSH 鍵のコピーに失敗しました: $key"
        return 1
    fi
    mkdir -p "$(dirname "$ssh_config")"
    touch "$ssh_config"
    chmod 600 "$ssh_config"
    if grep -q '^Host mac-host$' "$ssh_config" 2>/dev/null; then
        log_skip "SSH config (mac-host) は既に存在します"
        return 0
    fi

    cat >>"$ssh_config" <<EOF
Host mac-host
    HostName host.docker.internal
    User ${HOST_USER:-$(id -un)}
    IdentityFile ${local_key}
    IdentitiesOnly yes
    StrictHostKeyChecking accept-new
EOF
    log_ok "SSH config を生成しました: ${ssh_config} (User: ${HOST_USER:-$(id -un)})"
}

# ---------------------------------------------------------------------------
# ローカル宛ての通信を sandbox のプロキシに通さない
# ---------------------------------------------------------------------------
# sbx は HTTP(S)_PROXY を sandbox のプロキシへ向け、/etc/sandbox-persistent.sh で export する。
# NO_PROXY に 0.0.0.0 が無いため、CRIT_HOST=0.0.0.0 で待ち受ける crit daemon へ client が
# 0.0.0.0:7842 で接続するとプロキシ経由になり、"Approval required…" が返って crit が止まる。
# plannotator など sandbox 内のローカルサーバーへの接続も同じ問題を踏みうるので、
# ループバック系をまとめて足す。bash（sbx 本体）と zsh（/etc/zsh/zshenv）の両方が source するため
# POSIX sh の構文で書き、多重に source されても重複しないよう未登録のものだけ足す。
setup_no_proxy() {
    local file=/etc/sandbox-persistent.sh
    local marker='# dotfiles: local no_proxy'

    if [ -r "$file" ] && grep -qF "$marker" "$file"; then
        log_skip "NO_PROXY のローカル除外は既に設定済みです"
        return 0
    fi
    if ! sudo -n true 2>/dev/null; then
        log_warn "パスワード無しの sudo が使えないため NO_PROXY を設定できませんでした"
        return 1
    fi
    if sudo tee -a "$file" >/dev/null <<'SH'; then
# dotfiles: local no_proxy
for __np_host in 0.0.0.0 localhost 127.0.0.1 ::1; do
    case ",${NO_PROXY:-}," in *",${__np_host},"*) ;; *) NO_PROXY="${NO_PROXY:+${NO_PROXY},}${__np_host}" ;; esac
    case ",${no_proxy:-}," in *",${__np_host},"*) ;; *) no_proxy="${no_proxy:+${no_proxy},}${__np_host}" ;; esac
done
unset __np_host
export NO_PROXY no_proxy
SH
        log_ok "NO_PROXY に 0.0.0.0 / localhost / 127.0.0.1 / ::1 を追加しました（${file}）"
        return 0
    fi
    log_warn "NO_PROXY の設定に失敗しました（${file}）"
    return 1
}

# ---------------------------------------------------------------------------
# lefthook-worktree-include
# ---------------------------------------------------------------------------
# sandbox 内の git worktree add でも .worktreeinclude のファイルをコピーする。
# image に COPY せず、マウント済みの dotfiles の実体を
# ~/.local/bin から参照させる（agent-lessons-context と同じ）。
# LEFTHOOK_BIN は /etc/sandbox-persistent.sh に書く。agent の Bash ツール（BASH_ENV）・zsh
# （/etc/zsh/zshenv）・t3-sandbox の起動シェルがここを読むため。image の ENV にしないのは、
# symlink が無い sandbox で LEFTHOOK_BIN がリンク切れになり、全リポジトリの hook が止まるため。
# 同じ理由で、存在チェックは書き込み時ではなく source のたびに行う。
setup_lefthook_worktree_include() {
    local host_wrapper="${SBX_HOST_LEFTHOOK_WORKTREE_INCLUDE:-}"
    local link="${HOME}/.local/bin/lefthook-worktree-include"
    local file=/etc/sandbox-persistent.sh
    local marker='# dotfiles: lefthook-worktree-include'

    if [ -z "$host_wrapper" ] || [ ! -x "$host_wrapper" ]; then
        log_skip "lefthook-worktree-include が渡されていないためスキップしました（SBX_HOST_LEFTHOOK_WORKTREE_INCLUDE=${host_wrapper:-未設定}）"
    elif [ -L "$link" ] && [ "$(readlink "$link")" = "$host_wrapper" ]; then
        log_skip "lefthook-worktree-include の symlink は既に存在します"
    elif [ -e "$link" ] && [ ! -L "$link" ]; then
        log_warn "既存の ${link} があるため lefthook-worktree-include の symlink を張りませんでした"
    elif mkdir -p "$(dirname "$link")" && ln -sfn "$host_wrapper" "$link"; then
        log_ok "lefthook-worktree-include を配置しました: ${link} -> ${host_wrapper}"
    else
        log_warn "lefthook-worktree-include の symlink に失敗しました"
    fi

    # symlink を張れなかった sandbox でも、source 時の存在チェックで LEFTHOOK_BIN は設定されない。
    # -L も見るのは、上で張らなかった既存の通常ファイルを LEFTHOOK_BIN に使わないため
    if [ -r "$file" ] && grep -qF "$marker" "$file"; then
        log_skip "LEFTHOOK_BIN の設定は既に ${file} にあります"
        return 0
    fi
    if ! sudo -n true 2>/dev/null; then
        log_warn "パスワード無しの sudo が使えないため LEFTHOOK_BIN を設定できませんでした"
        return 1
    fi
    if sudo tee -a "$file" >/dev/null <<'SH'; then
# dotfiles: lefthook-worktree-include
if [ -L "$HOME/.local/bin/lefthook-worktree-include" ] && [ -x "$HOME/.local/bin/lefthook-worktree-include" ]; then
    export LEFTHOOK_BIN="${LEFTHOOK_BIN-$HOME/.local/bin/lefthook-worktree-include}"
fi
SH
        log_ok "LEFTHOOK_BIN の設定を ${file} に追加しました"
        return 0
    fi
    log_warn "LEFTHOOK_BIN の設定に失敗しました（${file}）"
    return 1
}

# ---------------------------------------------------------------------------
# crit
# ---------------------------------------------------------------------------
# devcontainer では post-start.sh が `docker port` で host port を調べていたが、sandbox では
# ホスト側の sbx-agent が `sbx ports` で調べて SBX_CRIT_HOST_PORT として渡す。
setup_crit() {
    # 新しい sandbox は crit v0.25 以降の既定どおり XDG の保存先を使う。
    # 従来の ~/.crit.config.json がある sandbox は従来の保存先を使い続ける（docs/crit.md 参照）。
    local crit_config
    case "${XDG_CONFIG_HOME:-}" in
    /*) crit_config="${XDG_CONFIG_HOME}/crit/config.json" ;;
    *) crit_config="${HOME}/.config/crit/config.json" ;;
    esac
    # upstream と同じく、設定が未作成でも既存の state root があれば従来の設定先を選ぶ。
    if [ ! -e "$crit_config" ] && [ ! -L "$crit_config" ] &&
        { [ -e "${HOME}/.crit" ] || [ -e "${HOME}/.crit.config.json" ] || [ -L "${HOME}/.crit.config.json" ]; }; then
        crit_config="${HOME}/.crit.config.json"
    fi
    if [ -e "$crit_config" ] || [ -L "$crit_config" ]; then
        log_skip "${crit_config} は既に存在します"
    elif mkdir -p "$(dirname "$crit_config")" && (
        set -C
        cat >"$crit_config" <<'EOF'
{
  "no_open": true,
  "agent_cmd": "claude --dangerously-skip-permissions -p"
}
EOF
    )
    then
        log_ok "${crit_config} を生成しました"
    else
        log_warn "${crit_config} を生成できませんでした"
    fi

    if [[ "${SBX_CRIT_HOST_PORT:-}" =~ ^[0-9]+$ ]]; then
        printf '%s\n' "$SBX_CRIT_HOST_PORT" >"${HOME}/.crit-host-port"
        log_ok "crit の host port (${SBX_CRIT_HOST_PORT}) を ~/.crit-host-port に記録しました"
    else
        rm -f "${HOME}/.crit-host-port"
        log_skip "crit の有効な host port がないため記録をスキップしました"
    fi
}

# ---------------------------------------------------------------------------
# tsuzuri
# ---------------------------------------------------------------------------
# tsuzuri の閲覧アプリ（pr-tsuzuri skill）も crit と同じく、sbx-agent が調べた host port を記録する。
setup_tsuzuri() {
    if [[ "${SBX_TSUZURI_HOST_PORT:-}" =~ ^[0-9]+$ ]]; then
        printf '%s\n' "$SBX_TSUZURI_HOST_PORT" >"${HOME}/.tsuzuri-host-port"
        log_ok "tsuzuri の host port (${SBX_TSUZURI_HOST_PORT}) を ~/.tsuzuri-host-port に記録しました"
    else
        rm -f "${HOME}/.tsuzuri-host-port"
        log_skip "tsuzuri の有効な host port がないため記録をスキップしました"
    fi
}

# ---------------------------------------------------------------------------
# AI agent の設定
# ---------------------------------------------------------------------------
setup_agent_configs() {
    # ~/.claude.json はホストから read-only でマウントしたものをコピーして使う
    # （マウント先はホストと同じ絶対パスなので、その場所は SBX_HOST_CLAUDE_JSON で渡される）
    local claude_config_host="${SBX_HOST_CLAUDE_JSON:-}"
    if [ ! -f "${HOME}/.claude.json" ] && [ -n "$claude_config_host" ] && [ -f "$claude_config_host" ]; then
        if cp "$claude_config_host" "${HOME}/.claude.json"; then
            log_ok ".claude.json をコピーしました"
        else
            log_warn ".claude.json のコピーに失敗しました"
        fi
    else
        log_skip ".claude.json のコピーはスキップしました"
    fi

    # CLAUDE_CONFIG_DIR はホストのパスを指す（sbx-agent が --env で設定）。
    # そのディレクトリ配下の projects / settings.json などはホストと共有されるため、
    # devcontainer のような account2/work3 への symlink 共有は不要。
}

# ---------------------------------------------------------------------------
# nvim
# ---------------------------------------------------------------------------
# ホストの ~/.config/nvim はホストと同じ絶対パスにマウントされる（sandbox 内の $HOME とは別）。
# nvim は $XDG_CONFIG_HOME/nvim しか見ないため、symlink を張って同じ設定を読ませる。
# プラグイン本体は stdpath("data") = sandbox 内の ~/.local/share/nvim に入る。
setup_nvim() {
    local host_nvim="${SBX_HOST_NVIM_CONFIG:-}"
    local target="${XDG_CONFIG_HOME:-${HOME}/.config}/nvim"

    if [ -z "$host_nvim" ] || [ ! -d "$host_nvim" ]; then
        log_skip "nvim 設定が渡されていないためスキップしました（SBX_HOST_NVIM_CONFIG=${host_nvim:-未設定}）"
        return 0
    fi
    if [ -L "$target" ] && [ "$(readlink "$target")" = "$host_nvim" ]; then
        log_skip "nvim 設定の symlink は既に存在します"
        return 0
    fi
    if [ -e "$target" ] && [ ! -L "$target" ]; then
        log_warn "既存の ${target} があるため nvim 設定の symlink を張りませんでした"
        return 1
    fi

    mkdir -p "$(dirname "$target")"
    if ln -sfn "$host_nvim" "$target"; then
        log_ok "nvim 設定を共有しました: ${target} -> ${host_nvim}"
    else
        log_warn "nvim 設定の symlink に失敗しました"
    fi
}

# ---------------------------------------------------------------------------
# Codex のユーザー共通 skills
# ---------------------------------------------------------------------------
# ホストの .agents は同じ絶対パスに read-only でマウントされるが、sandbox の HOME は別。
# Codex が読む sandbox 側の ~/.agents/skills からホストの skills を参照させる。
setup_codex_skills() {
    local source="${SBX_HOST_CODEX_SKILLS:-}"
    local target="${HOME}/.agents/skills"
    if [ -z "$source" ] || [ ! -d "$source" ]; then
        log_skip "ホストの Codex skills が渡されていないためスキップしました"
    elif [ -L "$target" ] && [ "$(readlink "$target")" = "$source" ]; then
        log_skip "Codex skills の symlink は既に存在します"
    elif [ -e "$target" ] || [ -L "$target" ]; then
        log_warn "既存の ${target} を維持します。ホストの skills を使うには配置を確認してください"
    elif mkdir -p "$(dirname "$target")" && ln -s "$source" "$target"; then
        log_ok "Codex skills を共有しました: ${target} -> ${source}（新しい Codex セッションで反映）"
    else
        log_warn "Codex skills の symlink に失敗しました"
    fi
}

# ---------------------------------------------------------------------------
# agent-lessons
# ---------------------------------------------------------------------------
# ホストの ~/.local/share/agent-lessons は書き込み可でホストと同じ絶対パスにマウントされる。
# skill（lessons_query.py / lessons-record）と SessionStart hook（agent-lessons-context）は
# ~/.local/share/agent-lessons を固定で読み書きするため、ホストと同じ形に揃える。
#   - ~/.local/share/agent-lessons → ホストの clone への symlink
#   - ~/.local/bin/agent-lessons-context → dotfiles リポジトリの実体への symlink
#   - Basic Memory の project agent-lessons を登録して索引を作る
# Basic Memory の設定と索引（~/.basic-memory）は sandbox ごとに持つ。ホストの SQLite を
# VM 越しに共有すると lock が効かず壊れうるため、索引はアタッチのたびに作り直して追従する。
setup_agent_lessons() {
    local host_lessons="${SBX_HOST_AGENT_LESSONS:-}"
    local target="${HOME}/.local/share/agent-lessons"

    local source target_path
    for source in "${SBX_HOST_AGENT_LESSONS_SYNC:-}" "${SBX_HOST_SECRETLINT_CONFIG:-}"; do
        [ -f "$source" ] || continue
        case "$source" in
            */agent-lessons-sync) target_path="${HOME}/.local/bin/agent-lessons-sync" ;;
            *) target_path="${HOME}/.config/secretlint/secretlintrc.json" ;;
        esac
        if [ -L "$target_path" ] && [ "$(readlink "$target_path")" = "$source" ]; then
            log_skip "${target_path} は既に設定されています"
        elif [ -e "$target_path" ] || [ -L "$target_path" ]; then
            log_warn "既存の ${target_path} を維持します"
        elif mkdir -p "$(dirname "$target_path")" && ln -sfn "$source" "$target_path"; then
            log_ok "${target_path} -> ${source}"
        else
            log_warn "${target_path} の symlink に失敗しました"
        fi
    done

    if [ -z "$host_lessons" ] || [ ! -d "$host_lessons" ]; then
        log_skip "agent-lessons が渡されていないためスキップしました（SBX_HOST_AGENT_LESSONS=${host_lessons:-未設定}）"
        return 0
    fi
    if [ -L "$target" ] && [ "$(readlink "$target")" = "$host_lessons" ]; then
        log_skip "agent-lessons の symlink は既に存在します"
    elif [ -e "$target" ] && [ ! -L "$target" ]; then
        log_warn "既存の ${target} があるため agent-lessons の symlink を張りませんでした"
        return 1
    elif mkdir -p "$(dirname "$target")" && ln -sfn "$host_lessons" "$target"; then
        log_ok "agent-lessons を共有しました: ${target} -> ${host_lessons}"
    else
        log_warn "agent-lessons の symlink に失敗しました"
        return 1
    fi

    local host_context="${SBX_HOST_AGENT_LESSONS_CONTEXT:-}"
    local context_link="${HOME}/.local/bin/agent-lessons-context"
    if [ -z "$host_context" ] || [ ! -x "$host_context" ]; then
        log_skip "agent-lessons-context が渡されていないため SessionStart の注入は無効です"
    elif [ -L "$context_link" ] && [ "$(readlink "$context_link")" = "$host_context" ]; then
        log_skip "agent-lessons-context の symlink は既に存在します"
    elif [ -e "$context_link" ] && [ ! -L "$context_link" ]; then
        log_warn "既存の ${context_link} があるため agent-lessons-context の symlink を張りませんでした"
    elif mkdir -p "$(dirname "$context_link")" && ln -sfn "$host_context" "$context_link"; then
        log_ok "agent-lessons-context を配置しました: ${context_link} -> ${host_context}"
    else
        log_warn "agent-lessons-context の symlink に失敗しました"
    fi

    if ! command -v basic-memory >/dev/null 2>&1 || ! command -v jq >/dev/null 2>&1; then
        log_skip "basic-memory / jq は非同期導入後に登録します"
        return 0
    fi
    # sbx exec の入出力を引き継がず、登録と索引作成を別プロセスで進める。
    # sandbox ごとの flock で、再アタッチ時の同時実行を防ぐ。
    if ! command -v flock >/dev/null 2>&1 || ! command -v timeout >/dev/null 2>&1; then
        log_warn "flock / timeout が無いため Basic Memory の登録をスキップしました"
        return 0
    fi
    local state_dir="${HOME}/.local/state/agent-lessons"
    mkdir -p "$state_dir" || return 1
    nohup timeout -k 5 300 flock -n "${state_dir}/setup.lock" \
        bash "$0" --agent-lessons-index \
        </dev/null >>"${state_dir}/setup.log" 2>&1 &
    log_ok "Basic Memory の登録・索引作成をバックグラウンドで開始しました（実行中ならスキップ）。ログ: ${state_dir}/setup.log"
}

index_agent_lessons() {
    local host_lessons="${SBX_HOST_AGENT_LESSONS:-}"
    # 登録先はホストと同じ絶対パスにする（ホストの lessons:setup と同じ判定）
    log_ok "Basic Memory の project 登録を確認します"
    local registered
    registered=$(basic-memory tool project-list --json \
        | jq -r '[.projects[]? | select(.name == "agent-lessons") | .local_path // empty] | first // empty') || registered=""
    if [ -z "$registered" ]; then
        # 設定は lessons:setup と同じ（自動更新しない）
        basic-memory config set auto_update false || true
        if basic-memory project add agent-lessons "$host_lessons"; then
            log_ok "Basic Memory に project agent-lessons を登録しました"
        else
            log_warn "Basic Memory への project agent-lessons の登録に失敗しました"
            return 1
        fi
    elif [ "$(realpath "$registered")" != "$(realpath "$host_lessons")" ]; then
        log_warn "Basic Memory の agent-lessons が ${registered} を指しているため登録し直しませんでした"
        return 1
    fi
    log_ok "Basic Memory の agent-lessons の索引を更新します"
    if timeout -k 5 120 basic-memory reindex --search -p agent-lessons; then
        log_ok "Basic Memory の agent-lessons を索引し直しました"
    else
        log_warn "Basic Memory の agent-lessons の索引に失敗しました"
    fi
}

# バックグラウンド worker は他の初期化処理を再実行しない。
if [ "${1:-}" = --agent-lessons-setup ]; then
    setup_agent_lessons
    exit $?
fi
if [ "${1:-}" = --agent-lessons-index ]; then
    index_agent_lessons
    exit $?
fi

setup_shared_runtime || log_warn "ホスト設定の共有に失敗しました。上のエラーを解消して sbx-agent で再アタッチしてください"
CONTAINER_WORKSPACE="$PWD" mise -C /mise run --skip-tools sandbox:tools:install-async \
    || log_warn "非同期ツール導入を開始できませんでした。再アタッチで再試行します"
setup_nvim
setup_codex_skills
setup_agent_lessons
setup_lefthook_worktree_include
setup_no_proxy
setup_ssh_config
setup_crit
setup_tsuzuri
setup_agent_configs

# plannotator のホスト側トンネルは mac-host 経由。スクリプト自体は image に入っている。
if [ -x "${scripts_dir}/ensure-plannotator-tunnel" ]; then
    log_ok "plannotator / host-tmux のスクリプトは ${scripts_dir} にあります"
fi

exit 0
