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
			echo "sudo 認証を維持できませんでした" >&2; exit 1
		}
	done
) &
refresh_pid=$!
cleanup() {
	kill "$refresh_pid" 2>/dev/null || true
	wait "$refresh_pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

"$@"
