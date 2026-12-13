#!/bin/bash
set -e

# コンテナ再起動時には bind mount を張り直す必要がある。
if ! bash /home/vscode/.config/devcontainer/scripts/mount-container-only-dirs.sh "${PWD}"; then
	echo "⚠️ プロジェクト生成物の分離に失敗しましたが、残りの起動処理を続行します" >&2
fi

# SSH configを生成（~/.config/ssh/configに配置）
mkdir -p ~/.config/ssh
SSH_CONFIG=~/.config/ssh/config
touch "${SSH_CONFIG}"
if ! grep -q '^Host mac-host$' "${SSH_CONFIG}"; then
	cat >>"${SSH_CONFIG}" <<EOF
Host mac-host
    HostName host.docker.internal
    User ${HOST_USER}
    IdentityFile ~/.ssh/id_ed25519
    StrictHostKeyChecking accept-new
EOF
	echo "✓ SSH configを生成しました: ~/.config/ssh/config (User: ${HOST_USER})"
else
	echo "ℹ️ SSH config (mac-host) は既に存在します"
fi

# mise trust を実行
mise trust
echo "✓ mise trust を実行しました"

# crit (7842) と tsuzuri の閲覧アプリ (8770) の appPort は host port を Docker に自動採番させているため、
# 実際に割り当てられた port を mac-host 経由の `docker port` で調べ、
# ~/.crit-host-port と ~/.tsuzuri-host-port に記録する（devcontainer を複数同時起動しても
# ポート衝突が起きないようにするため。詳細は docs/crit.md 参照）。
# HOSTNAME はコンテナの short ID（Docker のデフォルトのホスト名）と一致する。
#
# SSH オプションについて:
# - BatchMode=yes: 鍵認証が使えない場合にパスワード入力待ちで固まらないようにする
# - StrictHostKeyChecking は指定しない: ~/.config/ssh/config の mac-host 側で
#   accept-new を設定済みのため、ここで no を指定すると host key の変更検知が無効化されてしまう
# - timeout でラップ: ConnectTimeout は接続確立までしかカバーしないため、接続後に
#   リモートコマンドが固まった場合に備える
SSH_OPTS=(-F ~/.config/ssh/config -o BatchMode=yes -o ConnectTimeout=2)

record_host_port() {
	local name="$1" port="$2" file="$3" host_port=""
	# docker port の取得はネットワークの一時的な不調で失敗することがあるため数回リトライする。
	# （再起動直後で docker port さえ引ければ port 番号自体は同一コンテナである限り変わらないため、
	# 一時的な失敗で記録を消して有効なキャッシュを失わないようにする）
	for _ in 1 2; do
		host_port=$(timeout 5 ssh "${SSH_OPTS[@]}" mac-host \
			"docker port '${HOSTNAME}' ${port}/tcp" 2>/dev/null | tail -n1 | sed -E 's/.*://') || true
		[ -n "$host_port" ] && break
		sleep 1
	done

	if [ -n "$host_port" ]; then
		echo "$host_port" >"$file"
		echo "✓ ${name} の host port (${host_port}) を ${file} に記録しました"
	else
		rm -f "$file"
		echo "ℹ️ ${name} の host port 取得をスキップしました（devcontainer 外、または mac-host に接続できない環境）"
	fi
}

record_host_port crit 7842 ~/.crit-host-port
record_host_port tsuzuri 8770 ~/.tsuzuri-host-port

# task 実行前の全ツール自動導入を避け、workspace の tool 定義は install 対象にしない。
CONTAINER_WORKSPACE="$PWD" mise -C /mise run --skip-tools container:tools:install-async ||
	echo "⚠️ 非同期ツール導入を開始できませんでした。再起動または再アタッチで再試行します" >&2
