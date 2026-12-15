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
# macOS 標準の Perl で端末の foreground group を保持する。controlling tty が無い場合は空。
terminal_pgid=$(/usr/bin/perl -MPOSIX -e 'my $pg = POSIX::tcgetpgrp(0); print $pg if defined($pg) && $pg > 0;')
# shellcheck disable=SC2329 # cleanup の trap からも呼び出す。
foreground_group() {
	[ -n "$terminal_pgid" ] || return 0
	/usr/bin/perl -MPOSIX -e '$SIG{TTOU} = "IGNORE"; exit(defined(POSIX::tcsetpgrp(0, $ARGV[0])) ? 0 : 1);' "$1"
}
# shellcheck disable=SC2329 # cleanup の trap から呼び出す。
stop_command() {
	local group=$1 deadline
	# 親が先に終了した場合も、同じ group に残る子孫を停止する。
	kill -TERM -- "-$group" 2>/dev/null || true
	deadline=$((SECONDS + 2))
	while kill -0 -- "-$group" 2>/dev/null && [ "$SECONDS" -lt "$deadline" ]; do
		sleep 0.1
	done
	kill -KILL -- "-$group" 2>/dev/null || true
}
# shellcheck disable=SC2329 # EXIT trap から呼び出す。
cleanup() {
	trap '' USR1
	if [ -n "$command_pid" ]; then
		stop_command "$command_pid"
		wait "$command_pid" 2>/dev/null || true
	fi
	foreground_group "$terminal_pgid" || echo "端末の foreground group を復元できませんでした" >&2
	kill "$refresh_pid" 2>/dev/null || true
	wait "$refresh_pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
trap 'exit 1' USR1

# job control でコマンドを専用 group にし、対話入力できるよう foreground を渡す。
set -m
"$@" <&0 &
command_pid=$!
set +m
if kill -0 -- "-$command_pid" 2>/dev/null; then
	if ! foreground_group "$command_pid" && kill -0 -- "-$command_pid" 2>/dev/null; then
		echo "コマンドへ端末の foreground group を渡せませんでした" >&2
		exit 1
	fi
	# foreground を渡す前に端末入力で SIGTTIN を受けた場合も再開する。
	kill -CONT -- "-$command_pid" 2>/dev/null || true
fi
status=0
wait "$command_pid" || status=$?
# 終了直前に更新プロセスが失敗した場合も成功にしない。
if ! kill -0 "$refresh_pid" 2>/dev/null; then
	wait "$refresh_pid" || status=$?
fi
exit "$status"
