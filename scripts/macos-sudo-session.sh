#!/bin/bash
# mise tasks 以外の install/bootstrap とも認証の寿命を共有するため、コマンドを包むスクリプトにする。
set -euo pipefail

[ "$#" -gt 0 ] || {
	echo "usage: $0 <command> [args...]" >&2; exit 2
}
[ "$(uname)" = Darwin ] || {
	echo "macOS 専用です" >&2; exit 1
}
if [ "${DOTFILES_SUDO_SESSION:-}" = 1 ]; then
	exec "$@"
fi
[ -t 0 ] || {
	echo "認証のため対話端末で実行してください" >&2; exit 1
}

sudo -v
# 子の mise も同じ端末で動かし、sudo の端末単位の認証を共有する。
export MISE_RAW=1 DOTFILES_SUDO_SESSION=1
session_pid=$$
(
	sleeper=
	trap 'if [ -n "$sleeper" ]; then kill "$sleeper" 2>/dev/null || true; wait "$sleeper" 2>/dev/null || true; fi; exit 0' TERM INT HUP
	while :; do
		sleep 30 &
		sleeper=$!
		wait "$sleeper"
		sleeper=
		kill -0 "$session_pid" 2>/dev/null || exit 0
		sudo -n -v || {
			echo "sudo 認証を維持できませんでした" >&2
			kill -USR1 "$session_pid"
			exit 1
		}
	done
) &
refresh_pid=$!
command_pid=
# mise やシェルが起動した子も、親が終了して孤児になる前に停止する。
# shellcheck disable=SC2329 # cleanup の trap から呼び出す。
stop_command() {
	local pid=$1 child
	for child in $(pgrep -P "$pid" || true); do
		stop_command "$child"
	done
	kill -TERM "$pid" 2>/dev/null || true
}
# shellcheck disable=SC2329 # EXIT trap から呼び出す。
cleanup() {
	trap '' USR1
	if [ -n "$command_pid" ]; then
		stop_command "$command_pid"
		wait "$command_pid" 2>/dev/null || true
	fi
	kill "$refresh_pid" 2>/dev/null || true
	wait "$refresh_pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
trap 'exit 1' USR1

# 非対話シェルの非同期コマンドにも端末の標準入力を明示して渡す。
"$@" <&0 &
command_pid=$!
status=0
wait "$command_pid" || status=$?
command_pid=
# 終了直前に更新プロセスが失敗した場合も成功にしない。
if ! kill -0 "$refresh_pid" 2>/dev/null; then
	wait "$refresh_pid" || status=$?
fi
exit "$status"
