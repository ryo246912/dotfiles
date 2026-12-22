#!/usr/bin/env bash
set -euo pipefail

# local AgentsView databaseの操作をまとめたscript。container定義は compose.yaml、
# localをCockroachDBにしている理由は docs/agentsview.md にある。
#
# miseのtaskから呼ぶmode:
#   status [args]        engine version、machineごとのsession数、pushのwatermarkと
#                        watcherの状態（agentsview:cockroach:status）
#   push [args]          このmachineのsessionをlocalへpushする（agentsview:cockroach:push:local）
#   dump                 local CockroachDBをdata-only INSERTのdumpへ書き出す
#                        （agentsview:cockroach:dump:local）
#   serve [args]         pushし続けながらlocalからAgentsViewを配信する（agentsview:serve:cockroach）
#   restore [file]       dump（remote／local）の不足rowをlocalへmergeする
#                        （agentsview:cockroach:merge がremote dumpのあとに呼ぶ）
#   since                remote差分dumpの起点をmachineごとに出す（無ければ空。mergeが使う）
#
# 他に up（各modeが先頭で呼ぶ）・repair-sequences（restoreが呼ぶ）・down・sql があるが、
# taskは置いていない。必要なときにこのscriptを直接呼ぶ。
#
# macOS既定のbash 3.2でも動く範囲で書く（空arrayやwait -nを使わない）。

mode="${1:?up／down／sql／status／push／serve／dump／restore などのmodeを指定してください}"
shift

# dumpにはsession本文が入るので、作るfileとdirectoryは所有者だけが読めるようにする。
umask 077

# 解決順は cloudrun.sh と同じ。repository rootから実行した場合はsource treeを、
# それ以外はmise dotfiles apply済みの ~/.config/agentsview を使う。
config_dir="${AGENTSVIEW_CONFIG_DIR:-config/agentsview}"
if [ ! -f "${config_dir}/compose.yaml" ]; then
	config_dir="${XDG_CONFIG_HOME:-$HOME/.config}/agentsview"
fi
compose_file="${AGENTSVIEW_COMPOSE_FILE:-${config_dir}/compose.yaml}"
if [ ! -f "$compose_file" ]; then
	echo "compose.yaml が見つかりません: ${compose_file}" >&2
	exit 1
fi

schema="${AGENTSVIEW_PG_SCHEMA:-agentsview}"
database="${AGENTSVIEW_LOCAL_CRDB_DATABASE:-agentsview}"
db_user="${AGENTSVIEW_LOCAL_CRDB_USER:-root}"
host_port="${AGENTSVIEW_LOCAL_CRDB_PORT:-26257}"
backup_dir="${AGENTSVIEW_BACKUP_DIR:-${XDG_STATE_HOME:-${HOME}/.local/state}/agentsview}"

# composeが読む値。どのmodeから来ても同じcontainerを指すようにexportする。
export AGENTSVIEW_LOCAL_CRDB_DATABASE="$database"
export AGENTSVIEW_LOCAL_CRDB_PORT="$host_port"
export AGENTSVIEW_LOCAL_CRDB_HTTP_PORT="${AGENTSVIEW_LOCAL_CRDB_HTTP_PORT:-18080}"

mkdir -p "$backup_dir"

# hostから見たURL（composeがpublishしたport）と、container netnsから見たURL
# （container内のport）は別物である。agentsview CLIはhost側、psqlは
# container側を使う。ここを混同すると、portを既定から変えたときだけ壊れる。
host_url="postgres://${db_user}@127.0.0.1:${host_port}/${database}?sslmode=disable"
container_url="postgres://${db_user}@127.0.0.1:26257/${database}?sslmode=disable"

# 後片付けは1つのEXIT trapへ集める。個々の処理でtrapを張り替えると、
# import中に張り直したtrapが外側の後片付けを消してしまう。
temp_counts_before=""
temp_counts_after=""

remove_temp() {
	[ -n "$1" ] || return 0
	rm -f "$1"
}

compose() {
	docker compose -f "$compose_file" "$@"
}

on_exit() {
	remove_temp "$temp_counts_before"
	remove_temp "$temp_counts_after"
}
trap on_exit EXIT

# psqlのimage pinはcompose.yamlのpgtools serviceにある（renovateが更新
# する）。値の解決だけを借りて、起動は docker run で行う。`config --images pgtools`
# は依存service（network_mode先のcockroach）のimageも並べて返し、順序も保証され
# ないため、service名で引けるJSONから読む。
pgtools_image="${AGENTSVIEW_PGTOOLS_IMAGE:-}"
if [ -z "$pgtools_image" ]; then
	pgtools_image="$(compose --profile tools config --format json |
		python3 -c 'import json, sys; print(json.load(sys.stdin)["services"]["pgtools"]["image"])')"
fi
if [ -z "$pgtools_image" ]; then
	echo "pgtools imageを解決できません: ${compose_file}" >&2
	exit 1
fi

# CockroachDBのimageにpsqlが無いため、pgtools imageをcockroach containerの
# netnsで動かす。docker composeのrunは進捗をstdoutへ出しうるため、query結果を
# parseする用途では docker run を使う。
pgtools() {
	local cid
	cid="$(compose ps -q cockroach)"
	if [ -z "$cid" ]; then
		echo "local CockroachDBが起動していません。先に up を実行してください。" >&2
		return 1
	fi
	docker run --rm --interactive --network "container:${cid}" "$pgtools_image" "$@"
}

psql_local() {
	pgtools psql "$container_url" --set=ON_ERROR_STOP=1 "$@"
}

# 値をparseするquery用。header・整列・行数表示を外す。
query_local() {
	psql_local --no-align --tuples-only --quiet --field-separator='|' "$@"
}

# dumpとrestoreが使うfilter。dumpをCockroachDBへ流せるINSERT列へ変換する。
# 実行bitは付けず python3 で起動するので、source treeとapply後でpathは同じ。
# 使うmodeから呼ぶ。ここで必須にすると、filterが無いmachineでは
# status／push／serve まで動かなくなる。
filter=""
require_filter() {
	filter="${AGENTSVIEW_BATCH_INSERT_DUMP:-${config_dir}/scripts/batch-insert-dump.py}"
	if [ ! -f "$filter" ]; then
		echo "batch-insert-dump.py が見つかりません: ${filter}" >&2
		exit 1
	fi
}

# dump専用のhelperを解決する。dumpしか使わないので、ここで初めて要求する
# （helperが無いmachineでも status／restore は動かせるようにする）。
dump_sql=""
progress=""
require_dump_tools() {
	# dataをINSERT列へ書き出すSQL。pg_dumpはCockroachDBを扱えないので、行の組み立ては
	# serverに任せる。理由と仕組みは dump-inserts.sql のcommentと docs/agentsview.md にある。
	dump_sql="${AGENTSVIEW_DUMP_INSERTS_SQL:-${config_dir}/dump-inserts.sql}"
	if [ ! -f "$dump_sql" ]; then
		echo "dump-inserts.sql が見つかりません: ${dump_sql}" >&2
		exit 1
	fi

	# dumpの進捗をstderrへ出すhelper。
	progress="${AGENTSVIEW_DUMP_PROGRESS:-${config_dir}/scripts/dump-progress.py}"
	if [ ! -f "$progress" ]; then
		echo "dump-progress.py が見つかりません: ${progress}" >&2
		exit 1
	fi

	# psqlにcursorで結果を取らせる件数。これが無いと生成したINSERT文を全件client
	# memoryへ溜めるため、session本文を含む大きなtableでpsqlが落ちる。0にするとcursorを
	# 使わない（cursorを扱えないengineに当たったときの逃げ道）。
	fetch_rows="${AGENTSVIEW_DUMP_FETCH_ROWS:-1000}"
	case "$fetch_rows" in
	'' | *[!0-9]*)
		echo "AGENTSVIEW_DUMP_FETCH_ROWS は0以上の整数で指定してください: ${fetch_rows}" >&2
		exit 1
		;;
	esac
}

# local CockroachDBのschemaをINSERT列へ書き出す。生成SQLはremote側
# （agentsview:cockroach:dump:remote）と共通で、出力の形も同じである。
#
# dumpの中身は\gexecが実行したqueryの結果である。dump-inserts.sqlが組み立てるのは
# 「INSERT文を1行ずつ返すSELECT」なので、その結果行がそのままINSERT文になる。
# --echo-queriesは付けない（生成SQL自体がdumpへ混ざる）。
dump_inserts_local() {
	# localのdumpは常に全件。差分はremote向けなので、localは目の前にあり絞る意味が
	# ない（生成SQLは2つの起点が必ず定義されている前提なので、どちらも空で渡す）。
	psql_local --tuples-only --no-align --quiet --set=schema="$schema" \
		--set=since='' --set=machine_since='' --set=FETCH_COUNT="$fetch_rows" --file=- <"$dump_sql"
}

require_agentsview() {
	command -v agentsview >/dev/null && return 0
	echo "agentsviewが見つかりません。mise install を実行してください" >&2
	exit 1
}

ensure_up() {
	# --remove-orphansは、compose.yamlから消したservice（旧local PostgreSQL）の
	# containerを片付ける。残っているとcomposeが毎回warningを出す。
	if ! compose up -d --wait --remove-orphans cockroach; then
		# --waitはcontainerがexitしたことしか言わないので、原因はlogにしかない。
		echo "local CockroachDBが起動しませんでした。containerのlogは以下です:" >&2
		compose logs --no-color --tail=50 cockroach >&2 || true
		exit 1
	fi
	# COCKROACH_DATABASEはvolumeが空の初回起動時だけ効く。既存volumeやdatabase名を
	# 変えた場合に備え、起動ごとに存在を確認する（あれば何もしない）。
	compose exec -T cockroach cockroach sql --insecure \
		--execute="CREATE DATABASE IF NOT EXISTS \"${database}\"" >/dev/null
}

schema_exists() {
	local count
	count="$(query_local --command="SELECT count(*) FROM information_schema.schemata
    WHERE schema_name = '${schema}'" | tr -d '[:space:]')"
	[ "$count" = "1" ]
}

require_schema() {
	schema_exists && return 0
	echo "local CockroachDBに ${schema} schemaがありません: ${compose_file}" >&2
	echo "このmachineのsessionを収集するか、dumpをrestoreしてから再実行してください:" >&2
	echo "  mise run agentsview:cockroach:push:local" >&2
	echo "  mise run agentsview:cockroach:merge" >&2
	return 1
}

# 対象columnとsequenceの組から、前進だけさせるsetvalを1文組み立てる。GREATESTで
# 包むので、実dataより進んでいるsequenceは巻き戻さない。
setval_statement() {
	printf "SELECT setval('%s', GREATEST(
  (SELECT COALESCE(max(\"%s\"), 0) FROM \"%s\".\"%s\"),
  (SELECT last_value FROM %s), 1), true);\n" \
		"$3" "$2" "$schema" "$1" "$3"
}

# restore／importは明示idのINSERTを流すので、そのあとsequenceが実dataより遅れる。
# 放置すると次のINSERTがduplicate keyで落ちる。CockroachDBのSERIALはunique_rowid()が
# 既定でsequenceを持たないため、対象0件なら何もしない。
repair_sequences() {
	local statements rows table column column_default sequence
	statements=""

	# serial／bigserial: defaultが nextval('...') になっているcolumn。
	rows="$(query_local --command="SELECT table_name, column_name, column_default
    FROM information_schema.columns
    WHERE table_schema = '${schema}' AND column_default LIKE 'nextval(%'
    ORDER BY table_name, column_name")"
	while IFS='|' read -r table column column_default; do
		[ -n "$table" ] || continue
		sequence="$(printf '%s' "$column_default" | sed -n "s/^nextval('\([^']*\)'.*/\1/p")"
		if [ -z "$sequence" ]; then
			echo "sequence名を読み取れません: ${table}.${column} = ${column_default}" >&2
			return 1
		fi
		statements="${statements}$(setval_statement "$table" "$column" "$sequence")"$'\n'
	done <<EOF
${rows}
EOF

	# serial側のsequence名はcolumn defaultそのものなので実在が保証される。まとめて
	# 流し、失敗は本当の異常として扱う。
	if [ -n "$statements" ]; then
		printf '%s' "$statements" | psql_local --quiet --output=/dev/null
	fi

	# identity column（GENERATED ... AS IDENTITY）はdefaultがnextvalにならないため、
	# 上のqueryには出てこない。sequence名はpg_get_serial_sequenceから引く。列挙自体が
	# できない環境ではserial側の補正だけで終える（警告のみ）。
	if ! rows="$(query_local --command="SELECT table_name, column_name,
      COALESCE(pg_get_serial_sequence(
        quote_ident(table_schema) || '.' || quote_ident(table_name), column_name), '')
    FROM information_schema.columns
    WHERE table_schema = '${schema}' AND is_identity = 'YES'
    ORDER BY table_name, column_name")"; then
		echo "identity columnを列挙できませんでした。nextval defaultのcolumnだけ補正します。" >&2
		return 0
	fi

	# identity側は1件ずつ流す。resolveした名前が実sequenceに解決しない実装差が
	# ありうるため、1件の失敗でrestore全体を失敗扱いにしないためである（dataの
	# 取り込みは既にcommit済みで、やり直しても同じrowは入らない）。
	while IFS='|' read -r table column sequence; do
		[ -n "$table" ] || continue
		if [ -z "$sequence" ]; then
			echo "identity columnのsequenceを解決できません: ${table}.${column}" >&2
			echo "  このcolumnのsequenceは補正されない。idの衝突が出る場合は手で setval する。" >&2
			continue
		fi
		if ! setval_statement "$table" "$column" "$sequence" |
			psql_local --quiet --output=/dev/null; then
			echo "identity columnのsequenceを補正できません: ${table}.${column} -> ${sequence}" >&2
			echo "  取り込んだrowはcommit済み。idの衝突が出る場合は手で setval する。" >&2
		fi
	done <<EOF
${rows}
EOF
}

# identity列（GENERATED ALWAYS AS IDENTITY）へ明示idを入れるINSERTは、そのままでは
# `cannot insert into column` で止まる。SQL標準の OVERRIDING SYSTEM VALUE は
# CockroachDBが解釈しないため（`at or near "overriding": syntax error`）、取り込み前に
# 列をBY DEFAULTへ緩める。
#
# 緩めたまま戻さない。localは鏡であり、AgentsView自身のINSERTはidを指定しないので
# BY DEFAULTでも挙動は変わらない。remoteのschemaには触らない。
relax_identity_columns() {
	local rows table column relaxed
	relaxed=""
	# 列挙できない場合は中止する。「識別できないので緩めない」で進めると、明示idの
	# INSERTがchunkの途中で `cannot insert into column` に当たり、手前のchunkだけが
	# commit済みで残る。取り込み後の repair_sequences とは違い、ここはまだ1行も
	# 書いていないので、止めるほうが安い。
	if ! rows="$(query_local --command="SELECT table_name, column_name
    FROM information_schema.columns
    WHERE table_schema = '${schema}' AND is_identity = 'YES'
      AND COALESCE(identity_generation, '') <> 'BY DEFAULT'
    ORDER BY table_name, column_name")"; then
		echo "identity columnを列挙できません: ${schema}" >&2
		echo "  緩めるべき列が分からないため、1行も取り込まずに中止します。" >&2
		return 1
	fi
	[ -n "$rows" ] || return 0
	while IFS='|' read -r table column; do
		[ -n "$table" ] || continue
		if ! psql_local --quiet --output=/dev/null \
			--command="ALTER TABLE \"${schema}\".\"${table}\"
        ALTER COLUMN \"${column}\" SET GENERATED BY DEFAULT"; then
			echo "identity columnをBY DEFAULTへ変更できません: ${table}.${column}" >&2
			echo "  この列へ明示idを入れるINSERTはこのengineでは通らないため、" >&2
			echo "  1行も取り込まずに中止します。" >&2
			# 手前で緩めた列はBY DEFAULTのまま残る。戻さないのは、成功したrestoreが残す
			# 状態と同じであり（この関数は緩めたまま戻さない）、戻すにはいま失敗した
			# ALTERと同じ権限が要るためである。どこまで変えたかは明示する。
			[ -z "$relaxed" ] || echo "  BY DEFAULTのまま残る列: ${relaxed}" >&2
			return 1
		fi
		relaxed="${relaxed}${relaxed:+, }${schema}.${table}.${column}"
		echo "  ${schema}.${table}.${column}: identityをBY DEFAULTへ変更しました" >&2
	done <<EOF
${rows}
EOF
}

# remote差分dumpの起点をmachineごとにstdoutへ出す。形はdump-inserts.sqlが
# :machine_since としてVALUESへ埋める並びで、1行に収まる:
#   ('mac', '2026-09-06 12:00:00+00'), ('mini', '2026-08-25 09:00:00+00')
# 各machineの起点は、localが持っているそのmachineの最後のsession更新からoverlapだけ
# 戻した時刻である。戻すのは、machine間の時計ずれと、少し前に更新されたsessionが後から
# 現れるぶんを吸収するためである。schemaやsessionが無ければ何も出さない（呼び出し側は
# 全件dumpにする）。
#
# machineごとに出すのは、起点が1つだと取りこぼすからである。毎日pushしている自分の
# machineの更新が起点になるため、別machineの古いsessionは永久に送られない。並びに無い
# machine（localに1行も無いmachine）は起点を持たず、remote側で全件の対象になる。
#
# 同じmachineの、localの最後の更新より古いままのremote sessionは送られない。そこまで
# 取り直すには AGENTSVIEW_DUMP_SINCE=all を使う。
dump_since() {
	local overlap value
	overlap="${AGENTSVIEW_DUMP_SINCE_OVERLAP:-7 days}"
	# INTERVALのliteralへそのまま入れるので、英小文字・数字・空白だけに限る。
	case "$overlap" in
	'' | *[!a-z0-9\ ]*)
		echo "AGENTSVIEW_DUMP_SINCE_OVERLAP は '7 days' のような形式で指定してください: ${overlap}" >&2
		return 1
		;;
	esac
	# schemaもsessionsも無い（初回）、必要な列が無い、権限が無い、いずれの場合も
	# 何も出さずに戻る。呼び出し側はそれを全件dumpとして扱う。
	schema_exists || return 0
	# 上のcaseは文字種しか見ないので、`7 dayz` のようなINTERVALとして不正な値も通る。
	# それを下のqueryで初めて踏むと、失敗が「起点なし」＝毎回の全件dumpとして黙って
	# 埋もれる。設定の誤りは起点の計算と切り分けて、ここで止める（schema_existsを
	# 通っている＝DBへは届いているので、ここでの失敗はINTERVALの書き方の問題である）。
	if ! query_local --command="SELECT INTERVAL '${overlap}'" >/dev/null 2>&1; then
		echo "AGENTSVIEW_DUMP_SINCE_OVERLAP がINTERVALとして解釈できません: ${overlap}" >&2
		return 1
	fi
	# 並びはremoteへ送るSQLになるので、machine名はquote_literalに通したものだけを使う。
	# 名前に改行やtabが入っていると1行に収まらないため、そのmachineは並びから外す
	# （起点を持たないので全件の対象になる。取りこぼす側には倒れない）。
	value="$(query_local --command="SELECT COALESCE(string_agg(
      '(' || quote_literal(m.machine) || ', '
        || quote_literal((m.last_update - INTERVAL '${overlap}')::text) || ')', ', '), '')
    FROM (
      SELECT machine, max(updated_at) AS last_update
      FROM \"${schema}\".sessions
      WHERE machine IS NOT NULL
        AND strpos(machine, chr(10)) = 0
        AND strpos(machine, chr(13)) = 0
        AND strpos(machine, chr(9)) = 0
      GROUP BY machine
    ) m" 2>/dev/null)" || return 0
	value="$(printf '%s' "$value" | head -n 1 | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
	[ -n "$value" ] || return 0
	# この並びはSQLとしてremoteへ送られる。想定外の文字が混じっていないかは、psqlへ
	# 渡す直前（agentsview:cockroach:dump:remote）で最終確認する。
	printf '%s\n' "$value"
}

# 取り込み結果は「どのtableが何行増えたか」で確認したい。table一覧をschemaから
# 引き、count(*)は1 queryへまとめる（PostgreSQLのquery_to_xmlはCockroachDBに無い）。
row_counts() {
	local tables union table
	tables="$(query_local --command="SELECT table_name FROM information_schema.tables
    WHERE table_schema = '${schema}' AND table_type = 'BASE TABLE' ORDER BY table_name")"
	[ -n "$tables" ] || return 0
	union=""
	while IFS= read -r table; do
		[ -n "$table" ] || continue
		[ -z "$union" ] || union="${union} UNION ALL "
		union="${union}SELECT '${table}' AS t, count(*) AS c FROM \"${schema}\".\"${table}\""
	done <<EOF
${tables}
EOF
	query_local --field-separator=' ' --command="SELECT t, c FROM (${union}) AS counts ORDER BY t"
}

push_local() {
	require_agentsview
	ensure_up
	# AGENTSVIEW_PG_URLがremote向けにexportされていてもlocalへ向け直す。
	# --no-vectorsはremote pushと同じ理由（CockroachDBにpgvectorが無い）で常に付ける。
	AGENTSVIEW_PG_SCHEMA="$schema" AGENTSVIEW_PG_URL="$host_url" \
		agentsview replica pg push --no-vectors "$@"
}

# pidが$2秒以内に終了すれば0を返す。
wait_exit() {
	i=0
	while kill -0 "$1" 2>/dev/null; do
		[ "$i" -lt "$2" ] || return 1
		sleep 1
		i=$((i + 1))
	done
}

# pg push --watchはdata dirごとにflockを取り、2つ目は`already locked`で即exitする。
# flockはprocess終了で外れるので、このerrorは前回のwatcherがまだ生きていることを
# 意味する。起きる経路は2つある。
# - 前回のserveが終了処理中（SIGTERM後のpush完了待ちなど）。少し待てば消える。
# - 前回のserveの親だけが消えた。mise runはtaskを別process groupで起動するので、
#   ghost stop --forceなどでmiseだけがSIGKILLされると、このscriptのbashと
#   watcher／pg serveがPID 1の下に取り残される。
# 後者はbashへSIGTERMを送り、cleanup_serveにwatcherとpg serveを片付けさせる。
stop_stale_serve() {
	# 先頭の実行file名まで含めて照合し、文字列を含むだけのshellなどに当てない。
	pids="$(pgrep -f '^([^ ]*/)?agentsview (replica )?pg push --watch' || true)"
	for pid in $pids; do
		ppid="$(ps -o ppid= -p "$pid" 2>/dev/null | tr -d ' ')"
		[ -n "$ppid" ] || continue
		target="$pid"
		if [ "$ppid" != 1 ]; then
			grandparent="$(ps -o ppid= -p "$ppid" 2>/dev/null | tr -d ' ')"
			if [ "$grandparent" = 1 ] && ps -o args= -p "$ppid" 2>/dev/null | grep -q 'localdb\.sh serve'; then
				target="$ppid"
			else
				echo "agentsview replica pg push --watch（pid ${pid}）の終了を待っています..." >&2
				wait_exit "$pid" 15 && continue
				echo "agentsview replica pg push --watch が既に動いています（pid ${pid}, parent ${ppid}）。" >&2
				echo "別のagentsview:serve:cockroachを止めるか、不要なら kill ${ppid} してから再実行してください" >&2
				exit 1
			fi
		fi
		echo "取り残されたagentsview serve（pid ${target}）を停止します" >&2
		kill "$target" 2>/dev/null || true
		if ! wait_exit "$pid" 30; then
			echo "pid ${pid} が30秒以内に終了しなかったためSIGKILLします" >&2
			pkill -9 -P "$target" 2>/dev/null || true
			kill -9 "$target" "$pid" 2>/dev/null || true
		fi
	done
}

# dumpのINSERTをchunkごとのtransactionで流し、前後の行数差を報告する。
import_sql_file() {
	temp_counts_before="$(mktemp)"
	temp_counts_after="$(mktemp)"

	# 先に1度読み切って、markerと切り詰めを確認する。filterの出力を直接psqlへ繋ぐと、
	# 最後まで読んでから出るerror（markerが無い等）の時点で、既に手前のchunkが
	# commit済みになってしまう。読むだけなのでDBへは触らない。成功時の要約は
	# 取り込み時にも出るので、失敗したときだけ表示する。
	local check
	if ! check="$(python3 "$filter" <"$1" 2>&1 >/dev/null)"; then
		printf '%s\n' "$check" >&2
		return 1
	fi

	# dumpは identity列にも値を持つ。取り込めるようにschemaを緩める。緩めたままには
	# するので、受け付けないdumpでschemaを変えないよう、確認のあとに行う。
	relax_identity_columns || return 1

	row_counts >"$temp_counts_before"

	# CockroachDBは1 transactionで書ける量に上限があるため、filterがBEGIN/COMMITで
	# chunkへ割る。途中で失敗するとそこまでのchunkはcommit済みで残るが、INSERTは
	# すべてON CONFLICT DO NOTHINGなので、原因を直して同じfileを再実行できる。
	python3 "$filter" <"$1" | psql_local --quiet --output=/dev/null

	repair_sequences
	row_counts >"$temp_counts_after"

	awk -v schema="$schema" 'NR == FNR { before[$1] = $2; next }
    { printf "  %s.%s: %d -> %d (%+d rows)\n", schema, $1, before[$1], $2, $2 - before[$1] }' \
		"$temp_counts_before" "$temp_counts_after"
}

select_dump() {
	local path
	path="$1"
	if [ -z "$path" ]; then
		path="$({ find "$backup_dir" -maxdepth 1 -type f -name '*.sql' -print 2>/dev/null || true; } |
			sort -r |
			fzf --prompt='AgentsView dump> ' --height=40% --reverse || true)"
	fi
	if [ -z "$path" ]; then
		echo "No dump selected from: ${backup_dir}" >&2
		return 1
	fi
	if [ ! -f "$path" ]; then
		echo "Dump file not found: ${path}" >&2
		return 1
	fi
	printf '%s\n' "$path"
}

case "$mode" in
up)
	ensure_up
	;;
down)
	# profileつきserviceは明示しないと止まらない。volumeは残す。
	compose --profile tools down --remove-orphans "$@"
	;;
sql)
	ensure_up
	compose exec cockroach cockroach sql --insecure --database="$database" "$@"
	;;
status)
	ensure_up
	# remoteのengine versionと見比べられるようにlocal側も出す。
	psql_local --command="SELECT version() AS local_cockroachdb_version"
	require_schema
	psql_local --command="SELECT machine, count(*) AS sessions
      FROM \"${schema}\".sessions GROUP BY machine ORDER BY machine"
	# このmachineのpush watermarkと、serveが動かすwatcherの状態（最後の成功、
	# 失敗し続けている時刻とerror）。watcherはpushが失敗してもretryし続けて終了しない
	# ため、serveの監視loopでは気付けない。引数はそのまま渡すので、
	# `-- --max-stale 30m` で止まった／失敗し続けているwatcherを非0終了で検出できる。
	require_agentsview
	AGENTSVIEW_PG_SCHEMA="$schema" AGENTSVIEW_PG_URL="$host_url" \
		agentsview replica pg status "$@"
	;;
push)
	push_local "$@"
	;;
serve)
	stop_stale_serve
	push_local
	export AGENTSVIEW_PG_SCHEMA="$schema"
	export AGENTSVIEW_PG_URL="$host_url"

	# `replica pg serve --push-watch` で1 processにまとめないのは、--push-watchに
	# --no-vectors相当のflagが無いためである。vector phaseはconfig.tomlの
	# [vector] enabled／[pg] push_vectorsだけで決まり、pgvectorの無いCockroachDBへ
	# vectorを送らないことをこのscriptから保証できない。
	agentsview replica pg push --watch --no-vectors &
	watch_pid=$!

	agentsview replica pg serve "$@" &
	serve_pid=$!

	cleanup_serve() {
		kill "$watch_pid" "$serve_pid" 2>/dev/null || true
		wait "$watch_pid" 2>/dev/null || true
		wait "$serve_pid" 2>/dev/null || true
		on_exit
	}

	trap cleanup_serve EXIT
	trap 'exit 130' INT
	trap 'exit 143' TERM
	# terminal／tmux paneを閉じたときも子processを道連れにする。
	trap 'exit 129' HUP

	# watcherが落ちたままserveを続けると、sessionの収集が黙って止まる。どちらかが
	# 終了したらもう一方も停止し、終了statusを引き継ぐ。macOS既定のbash 3.2には
	# `wait -n` がないためpollで監視する。
	# 親（mise）が消えたら止まる。mise runはtaskを別process groupで起動するので、
	# ghost stop --force（SIGKILL）はmiseにしか届かず、ここで気付かないと
	# watcherとpg serveが動き続けて次の起動がlockで落ちる。
	parent_pid="$PPID"
	while :; do
		if [ "$(ps -o ppid= -p "$$" 2>/dev/null | tr -d ' ')" != "$parent_pid" ]; then
			echo "parent process ${parent_pid} exited; stopping serve" >&2
			exit 129
		fi
		if ! kill -0 "$watch_pid" 2>/dev/null; then
			watch_status=0
			wait "$watch_pid" || watch_status=$?
			echo "agentsview replica pg push --watch exited with status ${watch_status}; stopping serve" >&2
			kill "$serve_pid" 2>/dev/null || true
			wait "$serve_pid" 2>/dev/null || true
			exit "$watch_status"
		fi
		if ! kill -0 "$serve_pid" 2>/dev/null; then
			serve_status=0
			wait "$serve_pid" || serve_status=$?
			exit "$serve_status"
		fi
		sleep 1
	done
	;;
dump)
	require_filter
	require_dump_tools
	push_local
	require_schema
	dump_path="${backup_dir}/agentsview-local-$(date +%Y%m%d-%H%M%S)-$$.sql"
	# schema DDLは持ち出さない。CockroachDBのDDL／権限／sequenceをそのまま別の
	# databaseへ流せる保証はなく、schemaは常に現在のAgentsViewが作るためである。
	echo "local CockroachDBからdumpを書き出します: ${dump_path}" >&2
	if ! dump_inserts_local | python3 "$progress" "$dump_path"; then
		rm -f "$dump_path"
		exit 1
	fi
	# 壊れたdumpを残さないよう、statementとして読み切れることを確認する。
	if ! python3 "$filter" <"$dump_path" >/dev/null; then
		rm -f "$dump_path"
		exit 1
	fi
	echo "Local CockroachDB AgentsView backup: ${dump_path}"
	;;
restore)
	require_filter
	dump_path="$(select_dump "${1:-${AGENTSVIEW_RESTORE_DUMP:-}}")"
	# 取り込む前にschemaを現在のAgentsView versionへ揃え、このmachineですでに
	# 収集したsessionも保持する。
	push_local
	import_sql_file "$dump_path"
	echo "Merged missing rows from AgentsView dump: ${dump_path}"
	;;
repair-sequences)
	ensure_up
	require_schema
	repair_sequences
	;;
since)
	# mergeがremote dumpへ渡す起点。containerが落ちていると何も
	# 出せないので、ここでも起動しておく（このあとrestoreで使う）。
	# このmodeのstdoutは呼び出し元が値として読むので、composeの進捗を混ぜない。
	ensure_up >/dev/null
	dump_since
	;;
*)
	echo "不明なmode: ${mode}" >&2
	exit 1
	;;
esac
