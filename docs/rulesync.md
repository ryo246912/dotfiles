# rulesync

ルール・自作 skill・hook を変えるときは、下表のソースを編集します。生成物を直接編集すると、次の生成で上書きされます。

1. リポジトリ内のソースを編集します。
2. `~/dotfiles` の checkout で `mise bootstrap dotfiles diff` を確認し、`mise bootstrap dotfiles apply` を実行します。
3. `mise --cd "$HOME" run rulesync:generate` で両スコープを生成し、各 CLI を再起動します。

worktree では apply・グローバル生成を実行しないでください。配置を伴わない検証には `mise run lint:rulesync` を使います。
[rulesync](https://github.com/dyoshikawa/rulesync) は、共通のソースからエージェントごとの設定を生成する CLI です。

## 2つのスコープ

| スコープ         | 設定ファイル                       | ソース (`.rulesync` 相当)      | 生成先                                                                                                 | 用途                                                                                                                                                         |
| ---------------- | ---------------------------------- | ------------------------------ | ------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| プロジェクト単位 | `rulesync.jsonc`（リポジトリ直下） | `.rulesync/`（リポジトリ直下） | リポジトリ直下（`outputRoots: ["."]`）                                                                 | **このリポジトリ自身**の `CLAUDE.md` / `AGENTS.md` と、dotfiles 専用 skill（例: `pr-verify-dotfiles`）を生成する自己参照的な設定                             |
| グローバル       | `config/rulesync/rulesync.jsonc`   | `config/rulesync/.rulesync/`   | `~/.claude/`, `~/.codex/`, `~/.agents/`, `~/.copilot/` など（`global: true` により実ホームへ書き込み） | どのプロジェクトでも使える skill / rule / hooks の配布（MCP は agent に配布せず、sandbox 用に `config/sbx/mcp.yml` で管理。`docs/docker-sandboxes.md` 参照） |

- プロジェクト単位の設定が生成するのは、あなたが今読んでいる **`CLAUDE.md` と `AGENTS.md`**です。
  ソースは `.rulesync/rules/CLAUDE.md` で、ここを編集して `rulesync generate` すると `CLAUDE.md` / `AGENTS.md` に反映されます。
  `CLAUDE.md` / `AGENTS.md` を直接編集しても次の `generate` で上書きされるので注意してください。
- グローバル設定は mise の `[dotfiles]` で `~/.config/rulesync/` 配下に配布されます。
  - `config/rulesync/rulesync.jsonc` → `~/.config/rulesync/rulesync.jsonc`
  - `config/rulesync/.rulesync/` → `~/.config/rulesync/.rulesync/`
    （mise の `[dotfiles]` は copy モードのため、リポジトリ管理外のファイルが
    `~/.config/rulesync/.rulesync/` に残っていても削除はされない）
  - `rulesync.jsonc` の `"global": true` により、`~/.config/rulesync` から実行しても出力は
    カレントディレクトリではなく実際の `$HOME` 配下（`~/.claude/skills/...` 等）に書き込まれる
  - ここには共通ルール（`config/rulesync/.rulesync/rules/COMMON.md`）、hooks
    （`config/rulesync/.rulesync/hooks.json`）、permissions
    （`config/rulesync/.rulesync/permissions.jsonc`）が入っている

> [!NOTE]
> サードパーティ由来の**外部スキル**（独自カスタマイズを含まないもの）は rulesync ではなく
> APM で管理します。vendor せず `apm/apm.yml` の `dependencies.apm` に upstream 依存として
> （コミット SHA pin 付きで）宣言し、`apm install -g` で `~/.claude/skills/` 等へ配布します。
> 詳細は `docs/apm.md` を参照。

tsumiki は例外的に、APM が取得した plugin package の `commands/` を
`mise run apm:sync-commands` で `~/.config/rulesync/.rulesync/commands/` へ同期します。APM は
command namespace と Codex commands に対応しないためです。Claude Code向けには各ファイルを
`tsumiki-<name>.md`へ変換し、`/tsumiki-<name>`として利用できるようにします。Codex向けには、rulesync v56.0.0以降がcommandを
`~/.agents/skills/tsumiki-<name>/`のskillとして生成するため、`$tsumiki-<name>`として利用できます。この skill は
`disable-model-invocation: true`と`agents/openai.yaml`の`policy.allow_implicit_invocation: false`を持ち、Codexが自動では選ばず
ユーザーが呼び出したときだけ使います。Codexで廃止されたcustom prompt（`/prompts:...`）には依存しません。同期対象はmise task内のPython `command_sources`で宣言し、他の外部packageも
module path・namespace・APMが生成したnamespaceなしcommandの削除先を追加して配布できます。sourceの同期と生成は
`mise run apm:install` がまとめて実行します。

## `rulesync init` で生成されるファイルの扱い

このリポジトリでは **rulesync のソースは git 管理し、rulesync の出力先は原則 git 管理しません**。
ただし、プロジェクト単位の `CLAUDE.md` と `AGENTS.md` は、初回 clone やクラウド環境で
生成前から指示を参照できるよう、実ファイルを Git 管理します。ソースは `.rulesync/rules/CLAUDE.md` です。
変更後はリポジトリ直下で `rulesync generate` を実行してください。
`mise run lint:rulesync` は `rulesync generate --strict --check --diff --delete` で、書き込まずに生成物（`CLAUDE.md`・`AGENTS.md`・
`.claude/settings.json`・`.codex/hooks.json`・`.claude/skills/`・`.agents/skills/`）を比較し、不足・差分・余分なファイルがあれば unified diff を表示して失敗します
（`--diff` は rulesync v55.0.0 以降）。
`--strict`（rulesync v53.1.0 以降）は、`rulesync.jsonc` で指定した target が指定した feature を生成できずに skip したとき終了コード 1 にします。
rulesync v54.0.0 以降は、既定の target・feature は「指定した」に数えず、出力先（`outputRoots`）の無い target も失敗にします。
続けてプロジェクト単位（リポジトリ直下）とグローバル（`config/rulesync/`）の両方で `rulesync doctor --strict` を実行し、
設定の問題（`$schema` の欠落、Codex が切り詰める大きさの `AGENTS.md` など）を warning 以上で失敗させます。
CI でも毎回実行するため、ソース・設定・生成物の更新漏れを検知できます。

| 種類                               | 例                                                                              | git 管理 | 理由                                                                                                                              |
| ---------------------------------- | ------------------------------------------------------------------------------- | -------- | --------------------------------------------------------------------------------------------------------------------------------- |
| プロジェクト単位の rulesync 設定   | `rulesync.jsonc`                                                                | する     | generate の入力であり、リポジトリ固有の target / output 設定だから                                                                |
| プロジェクト単位の rulesync source | `.rulesync/rules/CLAUDE.md`, `.rulesync/hooks.json`                             | する     | 生成物のソースだから                                                                                                              |
| プロジェクト単位の生成物           | `CLAUDE.md`, `AGENTS.md`                                                        | する     | 初回 clone とクラウド環境で生成前から参照するため                                                                                 |
| プロジェクト単位の skill 生成物    | `.claude/skills/`, `.agents/skills/`                                            | する     | 初回 clone とクラウド環境で生成前から dotfiles 専用 skill を使うため                                                              |
| プロジェクト単位の hooks 生成物    | `.claude/settings.json`, `.codex/hooks.json`                                    | する     | 新しい clone やクラウド環境では rulesync を実行する前に AI のセッションが始まり、生成物がないと SessionStart フックが動かないから |
| グローバル配布用の rulesync 設定   | `config/rulesync/rulesync.jsonc`                                                | する     | `[dotfiles]` で `~/.config/rulesync/rulesync.jsonc` へ配布する入力だから                                                          |
| グローバル配布用の rulesync source | `config/rulesync/.rulesync/rules/COMMON.md`, hooks, permissions                 | する     | `[dotfiles]` で `~/.config/rulesync/.rulesync/` へ配布するソースだから                                                            |
| グローバル生成物                   | `~/.claude/`, `~/.codex/`, `~/.agents/`, `~/.copilot/` 配下へ生成されるファイル | しない   | `rulesync generate` で実ホームへ再生成される出力だから                                                                            |
| hooks の所有記録                   | 各 hooks ファイルと同じディレクトリの `.rulesync-hooks-lock.json`               | しない   | 配布先で生成・更新される管理用の記録だから                                                                                        |

### 初回 clone と `rulesync init` の関係

このリポジトリでは `rulesync init` は不要です。Git 管理された `rulesync.jsonc` と `.rulesync/` があれば初期化済みで、初期化の判定に別の DB や状態ファイルは使いません。
hooks の生成時には各 hooks ファイルと同じディレクトリに `.rulesync-hooks-lock.json` が作られます。この所有記録は Git 管理しません。用途は後述の [hooks と permissions](#hooks-と-permissionsグローバル) を参照してください。
`rulesync generate` は `.rulesync/rules/CLAUDE.md` を読み、別パスの `CLAUDE.md`・`AGENTS.md` へ出力します。

`rulesync init` は新規プロジェクト用です。別リポジトリの手書きルールを移行する場合は、`rulesync import` を使うか、
`.rulesync/rules/` へ手で移してから生成します。その場合の生成物は `.gitignore` に入れます。

グローバルのソースは `config/rulesync/.rulesync/` です。配置先の `~/.config/rulesync/.rulesync/` で作ったファイルは
Git 管理されないため、必要な内容をリポジトリ側へ移してください。

## hooks と permissions（グローバル）

`~/.claude` と `~/.codex` は repo の `claude/`・`codex/` への symlink-each（`mise.toml` 参照）なので、
グローバル generate が書き込む `~/.claude/settings.json`・`~/.codex/hooks.json`・`~/.codex/config.toml` は
そのまま repo の `claude/settings.json`・`codex/hooks.json`・`codex/config.toml` になる。これらの
`hooks` / `permissions` 部分は rulesync の出力なので、直接編集せず source 側を編集して generate すること
（それ以外のキー、例えば `claude/settings.json` の `env` や `statusLine` は手で編集してよい）。

rulesync v43.13.0 以降、これらを更新する generate では `"~/.claude/settings.json" is a symbolic link to ...;
files rulesync writes through it land there` のような warning が出るが、repo へ書き込む想定どおりの動作なので無視してよい。
一方、checkout が `$HOME` の外にあり symlink の参照先が `$HOME` の外になる場合、rulesync は
`Refusing to write ... through a symbolic link` として書き込みを拒否し、rulesync v55.0.0 以降は `generate`（`--check` を含む）が
終了コード 1 で失敗する（v54 以前は `All files are up to date` と出て成功扱いだった）。その場合は `~/dotfiles` など `$HOME` 配下の checkout から apply する。

### hooks（`config/rulesync/.rulesync/hooks.json`）

CodeRabbit CLI のローカルレビューは Claude Code・Codex CLI・Copilot CLI の
`preToolUse` に登録しています。共通の実体は
`config/sbx/scripts/coderabbit-review.py`（配置先は
`~/.config/sbx/scripts/coderabbit-review.py`）です。
Claude / Codex の `tool_input` と Copilot の `toolArgs`（オブジェクトまたは JSON 文字列）から
コマンドを安全に分割して `git push`・`gh pr create` を判定します。
単独のコマンドと、リテラルの `cd <path> &&` に続くコマンドを扱い、対象リポジトリで実行します。
push 後の echo / printf / tail とリダイレクトにも対応します。
commit と push の連結、その他の状態を変更する複合コマンド、展開を含むコマンドは分割を促して止めます。
`git -C <path> push` と、別ブランチ・コミットを送信元にした push / PR の `--head` に対応します。
送信元が実行ディレクトリの HEAD と異なる場合は、一時的な detached worktree でそのコミットをレビューします。
現在のブランチや未コミットの編集は変更しません。レビュー後は一時 worktree を削除します。
複数 ref、削除 push、ローカルで解決できない送信元、`-C` 以外の git グローバルオプションは拒否します。

```bash
# 現在の HEAD と異なるローカルブランチから、別名のリモートブランチへ送る
git push origin other-branch:refs/heads/destination
# ローカルで解決できるコミット SHA も送信元にできる（abc1234 は実際の SHA に置換）
git push origin abc1234:refs/heads/destination
# 別 worktree の HEAD を送る。cd と push だけを1回の呼び出しで実行する
cd /path/to/other-worktree && git push origin HEAD:refs/heads/destination
# -C でも同じ worktree を指定できる
git -C /path/to/other-worktree push origin HEAD:refs/heads/destination
gh pr create --head other-branch
```

`<source>:<destination>` の source は現在の HEAD や destination と一致する必要はありません。
レビュー対象は destination 側のコミットではなく、source を解決したローカルコミットです。
レビュー結果で一度停止した場合は、結果を確認・対応したうえで同じコマンドを再実行します。
レビュー後に一度停止し、結果を確認してから同じコマンドを再実行する動作は従来どおりです。

sandbox 内のフックは template に COPY されます。古いフックが HEAD 以外を拒否する場合、
ホストでの checkout / dotfiles apply だけでは更新されません。
`mise run sandbox:build-template <agent>` で template を更新し、必要な sandbox 内データを退避してから、
対象プロジェクトで `sbx-agent <agent> --new` により sandbox を再作成してください。

レビュー対象は `--committed` のコミット済み変更だけで、未コミットの編集は含みません。
`.coderabbit.yaml` と CLI がある場合に送信元の HEAD ごとに一度レビューし、結果を agent に返して
その実行を止めます。CLI 不在・レビュー準備や実行の失敗時は、理由を通知してレビューをスキップし、操作を続行します。
スキップしたコミットはレビュー済みとして記録しません。
レビュー記録は Git の共通ディレクトリ内に送信元 ref ごとに保存し、別ブランチのレビューと混同しません。
2回目以降は前回レビューした HEAD からの差分だけを `--base-commit` でレビューします。
前回の HEAD が祖先でない（rebase / force push）ときは全体をレビューします。
変更量・経過時間によるレビューの間引きは行いません。正常にレビュー済みの同一コミットのみ再実行を省略します。
Copilot CLI は `bash` matcher を使用し、結果を stdout の deny JSON で agent に返します。
Claude / Codex は stderr と終了コード 2 で止めます。
認証は private / work3 ともブラウザーログインで保存した CLI の認証情報を使います。
hook は API key の環境変数やファイルを読みません。
ログイン手順は [Docker Sandboxes](docker-sandboxes.md#coderabbit-cli-のブラウザーログイン) を参照してください。
通信先が追加で必要な場合は kit の network policy に許可してください。
変更後は `mise run rulesync:generate` を実行し、各 CLI を再起動してください。

`config/sbx/scripts/root-search-guard.py`（配置先は `~/.config/sbx/scripts/root-search-guard.py`）も
Claude Code・Codex CLI・Copilot CLI の `preToolUse` に登録しています。`find /`・`bfs /`・`fd ... /` のような
ルートからのファイル全体検索を実行前に拒否し、`git ls-files` などで範囲を絞って探すよう理由を返します。
`sudo`・`timeout`・`xargs` などの前置き、`if`・`while` の条件、`bash -c`・`bash <<<`・`eval`・`$(...)`・`find -exec`・`fd -x` で実行するコマンドも見ます。
`cd /` の後や作業ディレクトリが `/` のときは、相対パスや起点を省いた検索も拒否します。
`EOF` のような識別子を区切りにしたヒアドキュメントの本文は、shell に渡すときと、区切りを引用符で囲まないときの `$(...)` だけを見ます。
そのため `<<'EOF'` で渡す PR 本文やコミットメッセージに `find /` と書いても止まりません。
Claude Code では Grep・Glob ツールの `path` が `/` のときと、Glob の `pattern` が `/**/`・`/*/` で始まるときも拒否します。
ルートを探す必要があるときは、hook が効かない端末で人が実行してください。

| ブロック           | 生成先                                | 内容                                                                                                                                                                                                              |
| ------------------ | ------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `claudecode.hooks` | `~/.claude/settings.json`             | i-have-adhd（SessionStart）、plannotator、rtk、japanese-guard、docs-style（yomiyasu、文書向けの i-have-adhd チェックリスト）、ルートからの全体検索の拒否、CodeRabbit レビュー、編集後の formatter / type check 等 |
| `codexcli.hooks`   | `~/.codex/hooks.json`                 | i-have-adhd（SessionStart）、plannotator（`Stop`）、ルートからの全体検索の拒否、CodeRabbit レビュー等                                                                                                             |
| `copilotcli.hooks` | `~/.copilot/hooks/copilot-hooks.json` | ルートからの全体検索の拒否、CodeRabbit レビュー                                                                                                                                                                   |

`rulesync.jsonc` の `"preserveUnownedHooks": true` により、手動設定などで追加した hooks は generate 後も残る。
rulesync が書いた hooks は各 hooks ファイルの隣の `.rulesync-hooks-lock.json` に記録され、source から消した hooks は
次回の generate で削除される。将来、APM で配布するパッケージが hooks を追加した場合も、それらは保持される。

### permissions（`config/rulesync/.rulesync/permissions.jsonc`）

共通の `permission` ブロックで `sudo` / `rm -rf` と秘匿ファイル（`.env`・`.envrc`・`*.secret`・
`fnox.local.toml`・SSH 鍵・`secrets/`）へのアクセスを禁止し、ツールごとの差分を tool-scoped ブロックで上書きする
（tool-scoped の category は共通側の同名 category を丸ごと置き換えるので、共通のルールも再掲している）。

- Claude Code: `~/.claude/settings.json` の `permissions.deny` に生成する。ファイル名に `token` を含むファイルと、
  `key`・`key.*`・`keyfile*`・`keys`・`keys/`・`*.key`・`*_key`・`*-key`・`*apikey*` など鍵ファイルらしい名前も Read 禁止にしている。
  Claude Code の Read deny は Read・Grep・Glob・`@` メンションと同じパスの Edit・Write（v2.1.228 以降）に効くが、
  Bash で起動したサブプロセスには効かないため、Codex より影響が小さい。`*key*` や `keys.*` にすると
  `key_bindings.ron`・`keymap.toml`・`keys.lua` などの設定ファイルまで Read・Write できなくなるため使っていない。
- Codex CLI: bash ルールは `~/.codex/rules/rulesync.rules`（execpolicy の `forbidden`）、ファイルのルールは
  `~/.codex/config.toml` の `[permissions.rulesync]` プロファイルに生成する。Codex のファイル deny は
  サンドボックス内のシェルコマンドにも効くため、`*token*` / `*key*` のような広い glob は入れていない。
  rulesync が生成するプロファイルは `:workspace` を継承し、従来の `workspace-write` よりも厳しい
  （ワークスペース外の読み取りや一時ディレクトリへの書き込みが拒否される）ため、`:root` の読み取りと
  `:tmpdir` / `:slash_tmp` への書き込みを許可して従来相当にしている。承認は従来どおりユーザーが行う
  （`approvals_reviewer = "user"`。rulesync の既定は `auto_review`）。
  Codex は `.env*`・`**/secrets/**` のような glob で書き込みだけを拒否できないため、edit の deny は読み取りも拒否する。
  rulesync v45 以降の `doctor --strict` はこれを `permissions/conversion-warning` として失敗させるため、
  実際に効く読み取り拒否を codexcli の `read` 側にも書いている（生成される `config.toml` は変わらない）。
  rulesync v53.0.0 以降の `doctor --strict` は、共通 `read` の項目が codexcli の `read` に無いことも同じ警告で失敗させるため、
  共通側の `id_rsa`・`id_ed25519` も codexcli の `read` に再掲し、`**/id_rsa`・`**/id_ed25519` でワークスペース内のサブディレクトリも読み取り拒否にしている。
- `~/.codex/config.toml` のその他のキー（`shell_environment_policy` 等）は rulesync が保持するが、
  コメントは保持されない。

## skill のコンテキストへの載せ方

公開の自作 skill（`skills` リポジトリの `skills/`）を足したら、`claude/settings.json` の `skillOverrides` にも追加します
（[`docs/ai-skill.md` の「skill のコンテキスト管理」](ai-skill.md#skill-のコンテキスト管理)）。
非公開 skill の正本は `skills-private` の `skills/private/`・`skills/work3/` です。名前も非公開にする場合、公開の `claude/settings.json` には追加せず、非公開側で設定を管理します。

## 生成コマンド

```bash
mise --cd "$HOME" run rulesync:generate
```

`rulesync:generate` は内部で `skills:sync` を呼び、固定版の自作スキルを同期してから、`config/mise/tasks/dev.toml` で以下の2ステップを実行します。`skills:sync` が失敗した場合（非公開リポジトリの取得時にGit認証が使えない場合など）は、後続のプロジェクト単位・グローバルの生成を実行せず、タスク全体が失敗します。

1. **プロジェクト単位**: dotfiles リポジトリの checkout を `DOTFILES_DIR`（既定 `~/dotfiles`。
   別の場所に clone している場合は export で上書きする）として解決する。task 側は
   `$DOTFILES_DIR/mise.toml` の有無で本物の checkout か検証したうえで、`rulesync.jsonc` と
   `.rulesync/` が両方ある場合だけ `cd` して実行する。
2. **グローバル**: `~/.config/rulesync` に `rulesync.jsonc` と `.rulesync/` が両方ある場合だけ `cd` して実行する。

どちらのステップも `rulesync generate --strict` で実行します。指定した target が指定した feature を生成できなかった場合、生成できたファイルは書き込んだうえで失敗します。
rulesync v54.0.0 以降は `--strict` が無くても、安全に更新できないファイル（マーカーが壊れた `AGENTS.md` など）への書き込みを拒否したとき、残りを生成したうえで終了コード 1 になります。

どちらかのスコープが未初期化でも、もう片方の生成を止めないように warning を出して skip します。

`mise run rulesync:sync`（bootstrap の post-dotfiles hook から呼ばれる）は source のハッシュに加えて
`rulesync --version` も比較するため、rulesync を upgrade しただけでも次回の sync で再生成されます。

## トラブルシューティング

### `.rulesync directory not found. Run 'rulesync init' first.`

`rulesync generate` は **カレントディレクトリ**の `rulesync.jsonc` / `.rulesync/` しか見ません。
以下のいずれかが原因です。

- `~/.config/rulesync/.rulesync/` が存在しない → `mise bootstrap dotfiles apply` を実行する
- `mise run rulesync:generate` 以外の方法（直接 `rulesync generate` をどこかのディレクトリで実行）で
  呼び出した → プロジェクト単位なら `cd ~/dotfiles`（`DOTFILES_DIR`）、グローバルなら
  `cd ~/.config/rulesync` してから実行する

### グローバル生成物が `~/.claude`・`~/.codex` ではなく別の設定ディレクトリに出る

rulesync v47 から、グローバル出力は `CLAUDE_CONFIG_DIR` に従います。rulesync v57.0.0 からは、Codex CLI の
グローバル出力（`config.toml` の `mcp_servers`・`hooks.json`・`AGENTS.md` など）も `CODEX_HOME` に従います
（skill と command は引き続き `~/.agents/skills/`）。
`mise run rulesync:generate` と `mise run rulesync:generate-commands` はグローバル生成のときだけ `CLAUDE_CONFIG_DIR` と `CODEX_HOME` を外して実行するため、
ホストで `CLAUDE_CONFIG_DIR`・`CODEX_HOME` が `~/.claude-account2` などを指すシェルから実行しても `~/.claude`・`~/.codex` へ生成されます。
`sbx-agent` の sandbox の中では `HOME` が `/home/agent` で、ホストの `~/.config/rulesync` も無いため、グローバル生成はホストのシェルで実行してください。
グローバル生成を `rulesync generate` で直接実行するときは、`env -u CLAUDE_CONFIG_DIR -u CODEX_HOME rulesync generate` を使ってください。

### `'baseDirs' config field is deprecated; use 'outputRoots' instead.`

`rulesync.jsonc` に古い `baseDirs` フィールドが残っている場合に出る警告です。このリポジトリの
`rulesync.jsonc` / `config/rulesync/rulesync.jsonc` は `outputRoots` へ移行済みなので、
この警告が出る場合はリポジトリが最新でない（`mise bootstrap dotfiles apply` 前、または `git pull` 前）可能性が高いです。

### `~/.codex/skills/` に古い skill が残っている

rulesync v9.1.0 以降、Codex CLI 向け skill の出力先は `~/.codex/skills/` から Codex 標準の
`~/.agents/skills/`（APM と同じ場所）へ移動しました。`delete: false` のため旧出力は自動では削除されず、
Codex で同じ skill が重複して見える場合があります。tsumiki 由来の skill（`tsumiki-*`）は
`mise run apm:install` が state manifest を元に削除しますが、自作 skill（`memo` / `planning` 等）の旧出力は
手動で削除してください。

```bash
ls ~/.codex/skills/   # ~/.agents/skills/ に同名の skill があることを確認してから削除する
```

### 自作 skill の同期と削除

自作 skill は [スキルリポジトリの管理](ai-skill.md#自作スキルの管理)に従い、`mise run skills:sync` で配置します。
更新は `mise.toml` の `[bootstrap.repos]` のリリースタグを変更し、`mise run skills:sync` を実行します。独自のlockfileや所有ファイル台帳は使いません。
配布元と同名のファイルは手編集があっても上書きされるため、`SKILL.md` などの変更は正本へ反映してください。`delete: false` により、追加した `config.md` などの個人設定や、生成対象外のAPMスキルは削除しません。ソースから削除したスキルも配置先に残るため、個人設定を確認・退避してから手動で削除します。
`rulesync generate --delete` は使いません。

### プロジェクト単位の `.codex/config.toml` について

以前は Codex CLI の hooks を有効化するため `.codex/config.toml` に `[features] hooks = true` が生成されていましたが、
Codex CLI の hooks が GA（デフォルト有効）になったため、rulesync は生成しなくなりました。
このリポジトリでも git 管理から外しています。
