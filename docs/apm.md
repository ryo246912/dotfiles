# APM（Agent Package Manager）による外部スキル管理

外部 skill を追加・更新するときは、[使い方](#使い方)の手順を実行します。

[APM](https://github.com/microsoft/apm) は、`apm/apm.yml` に宣言した upstream の skill を
`~/.claude/skills/`・`~/.agents/skills/` へ配布します。skill 本文はリポジトリに持たず、
release tag または `apm.lock.yaml` の commit で固定します。
依存・lockfile の更新は Renovate の [apm manager](https://docs.renovatebot.com/modules/manager/apm/) が担当します。

## 役割分担（rulesync との住み分け）

外部から取得して tag・lockfile で固定するものは APM、このリポジトリや自作スキルのリポジトリにソースがあるものは rulesync で管理します。

| 対象                                       | 管理ツール                   | ソース                                                                      | 配布先                                                                                                                               |
| ------------------------------------------ | ---------------------------- | --------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| このリポジトリの `CLAUDE.md` / `AGENTS.md` | rulesync                     | `.rulesync/rules/CLAUDE.md`                                                 | リポジトリ直下の `CLAUDE.md` / `AGENTS.md`（Git 管理）                                                                               |
| グローバルな自作 rule・hook・permissions   | rulesync                     | `config/rulesync/.rulesync/`（`rules/`・`hooks.json`・`permissions.jsonc`） | `~/.claude/` 等（mise `[dotfiles]` + `rulesync generate`）                                                                           |
| 自作スキル                                 | rulesync                     | skills / skills-private リポジトリ（[AIスキル](ai-skill.md)）               | `~/.claude/skills/` 等（`mise run skills:sync`）                                                                                     |
| dotfiles 専用スキル・hook                  | rulesync                     | `.rulesync/skills/`・`.rulesync/hooks.json`                                 | このリポジトリの `.claude/` 等                                                                                                       |
| **外部スキル（グローバル）**               | **APM**                      | `apm/apm.yml` の `dependencies.apm`                                         | `~/.claude/skills/` 等（`mise run apm:install` の `apm install -g`）                                                                 |
| tsumiki などの外部 command                 | APM で取得し rulesync で生成 | `apm/apm.yml` の `dependencies.apm`                                         | Claude Code は command、Codex は skill（`mise run apm:install` が続けて `apm:sync-commands` と `rulesync:generate-commands` を実行） |
| MCP サーバ（sandbox 用）                   | sbx mcp                      | `config/sbx/mcp.yml`（APM の `dependencies.mcp` と同じ書式）                | ホストの `sbx mcp`（`mise run sandbox:mcp-add`）。agent には登録しない                                                               |

rulesync の生成物との整合性は `mise run lint:rulesync` と CI で検査します。詳細は [rulesync](rulesync.md) を参照してください。

### APM の hook・MCP を使わない理由

APM は skill のほかに hook・MCP・LSP も配布できます。`apm.yml` の `executables:` などで承認のゲートを有効にすると、
package に含まれる実行ファイル（hook・MCP・native plugin）は `apm approve` で承認した内容だけを動かします。
このリポジトリの `apm/apm.yml` はゲートを有効にしていません。このリポジトリでは次の理由で、hook と MCP を APM に移しません。

- 自作の hook を APM で配るには、自分用の local package を作る必要がある。rulesync なら、今の `config/rulesync/.rulesync/hooks.json`
  から Claude Code・Codex CLI・Copilot CLI の hook をそのまま生成できる。
- [APM 1.0.0](https://github.com/microsoft/apm/releases/tag/v1.0.0) 以降は、Codex のドキュメントに載っていない event の hook を、警告を出して書き出さない。
- MCP はホストの agent に登録しない方針のため（[MCP サーバ](#mcp-サーバ)）。ホストの agent へ直接登録する場合は、
  `config/sbx/mcp.yml` の定義を `dependencies.mcp` へコピーし、`apm:install` / `apm:ci` / `apm:lock-local` の `--only apm` を外す。
  `config/sbx/mcp.yml` は `sandbox:mcp-add` が読むため残す。

## MCP サーバ

MCP サーバは **ホストの agent には登録せず**、Docker Sandboxes からホストの `sbx mcp`（gateway）経由でだけ
使います。そのため `apm install -g` は `--only apm` で実行し（`apm:install` / `apm:ci`）、MCP は
`~/.claude.json` などへ書き込みません。`apm.yml` の `dependencies.mcp` は空のままにします。

- `dependencies.mcp` に書くと、`--only apm` では lockfile に載らないため `apm install --frozen`（`apm:ci`）が
  「MCP server '...' is missing from apm.lock.yaml」で失敗します。
- MCP の定義とバージョンは `config/sbx/mcp.yml` に、APM の `dependencies.mcp` と同じ書式で書きます
  （詳細は `docs/docker-sandboxes.md` の「MCP の扱い」）。
- rulesync から移行したホストでは、以前 rulesync が配布した定義が残ります。一度だけ
  `~/.config/rulesync/.rulesync/mcp.json` を削除し、`~/.copilot/mcp-config.json` から旧名
  （`makenotion/notion-mcp-server`・`io.github.ChromeDevTools/chrome-devtools-mcp` など）の
  エントリを消してください（rulesync の `mcp` target は外してあるので再生成はされません）。

## 依存の宣言と pin

APMは依存先を取得した後、対象pathの構成からpackageを判別します。追加するときは、まずupstreamを確認して
次のどちらとして取り込むかを決めます。

- リポジトリ内の1つの`SKILL.md`だけが必要なら、**skill（virtual package）**としてそのdirectoryを`path`に指定する。
- リポジトリに`apm.yml`、またはClaude Code plugin形式のskills・commandsなどがあり、複数primitiveをまとめて
  取り込みたいなら、**plugin/package**としてリポジトリ全体を指定する。

### 書式（文字列形式で書く）

Renovate の apm manager は `dependencies.apm` の**文字列形式**（`owner/repo[/path]#<ref>`）だけを読みます。
object 形式（`git:`/`path:`/`ref:`/`alias:`）の依存は Renovate に無視されるため、更新を Renovate に任せる
依存は文字列形式で書きます。

```yaml
dependencies:
  apm:
    # 1つのskill（virtual package）: SKILL.md が置かれた directory を path に書く
    - owner/repository/path/to/skill#v1.2.3
    # plugin/package全体: path を書かない
    - owner/plugin-repository#v2.0.0
    # release tag の無い依存: ref を書かず、apm.lock.yaml の commit で pin する
    - owner/no-tag-repository/path/to/skill
```

配置名は path の末尾（path が無ければ repo 名）になります。これが期待する skill 名と異なる場合だけ、object
形式の `alias` で配置名を明示します（例: `peteromallet/desloppify` の `desloppify/data/global`）。依存ごとに配布先を
絞る `targets` も object 形式で指定します。Renovate の組み込み apm manager による version 更新は文字列形式が対象です。

pluginが選択可能なskillsを公開しており、その一部だけが必要な場合はobject formへ`skills`を追加します
（この場合も apm manager による version 更新の対象外です）。

```yaml
dependencies:
  apm:
    - git: owner/plugin-repository
      ref: v2.0.0
      skills:
        - selected-skill
```

`skills`を省略するとpackage全体を取り込みます。`skills: ["*"]`は公開されたskillsをすべて選択します。

### pin と Renovate による更新

- **release tag がある依存**は `#<tag>` に pin します。Renovate（`github-tags` datasource）が新しい tag を
  見つけると `apm.yml` を更新し、同じPRで `apm install` を実行して `apm.lock.yaml` も更新します。
  CLI も配布するリポジトリ（plannotator・crit・ctx・desloppify など）は `.github/renovate.json` の `groupName` で mise の
  CLI 更新と同一PRにまとめます。
- **release tag が無い依存**（effective-html・tsumiki・diagram-design・`marekkirejczyk/skills` の2スキル・`soudai/postgresql-use-improve-agents-skill` など）は ref を書きません。`apm.lock.yaml`
  の `resolved_commit` が pin になり、manifest の他の依存が変わっても lockfile の commit が維持されます。
  Renovate の lockFileMaintenance（`.github/renovate.json` の `apm.lockFileMaintenance`、既定の schedule は
  週1回）が lockfile を作り直し、最新 commit へ更新するPRを作ります。
- **object 形式で ref が無い依存**: `fkubota/understand-mode` は `targets: [claude]` を指定するため、object 形式で宣言します。
  apm manager による version 更新の対象外ですが、lockFileMaintenance の `apm install --update` で
  `resolved_commit` が upstream の既定ブランチの最新 commit に再解決されます。
  `classmethod/tsumiki` も `targets` から `claude` を外すため object 形式で、同じく lockFileMaintenance で更新されます。
- **object 形式で ref を固定する依存**: desloppify は object 形式のため組み込みの apm manager の対象外ですが、
  `.github/renovate.json` の regex manager が `ref` だけを更新し、mise の `pipx:desloppify` と同じPRにまとめます。
  組み込みの apm manager ではないため lockfile は再生成されず、そのPRのブランチで
  `mise run apm:lock-local` を実行して lockfile を再生成し、commit します。
- 詳細なfieldと判別規則はAPM公式の[Manifest Schema](https://github.com/microsoft/apm/blob/main/docs/src/content/docs/reference/manifest-schema.md#41-dependenciesapm----listapmdependency)を参照してください。

### Renovate が lockfile を生成する仕組みと制約

Renovate は `apm/` で project scope の `apm install`（`-g` なし）を実行して `apm.lock.yaml` を再生成します。
このリポジトリで使う lockfile は user scope（`apm install -g`）のものなので、両者が同じ内容になるように
次の構成にしています。

- **`targets` に `copilot` を含めない**: copilot は scope によって配布先が異なり（project scope は `.github/`、
  user scope は `~/.copilot/`）、tsumiki の commands の配布先が lockfile に入るため、
  scope ごとに lockfile が変わってしまいます。`claude`・`codex`・`cursor` は両 scope で同じ内容になります。
- **Claude Code plugin 形式の package を Claude へ配布しない**: APM 0.38 以降は、`.claude-plugin/plugin.json` を持つ
  package を Claude 向けに native plugin（`.agents/plugins/` と `settings.json` の `enabledPlugins`）として配布します。
  native plugin の marketplace 名は scope ごとに異なる（project scope は `apm-p-…`、user scope は `apm-u-…`）ため、
  Renovate が作った lockfile では `apm install -g` が「Native plugin declaration failed」で失敗します。
  `skills: ["*"]` で通常の skill として配布させる方法は project scope でしか効かず、user scope では
  「Parked native plugin」として Claude への配布が保留されます。そのため次のようにしています。
  - skill だけが必要な package（`soudai/postgresql-use-improve-agents-skill`）は、skill directory ごとに
    virtual package として宣言する。
  - commands も必要な tsumiki は package 全体を `targets: [codex, cursor]` で宣言し、Claude Code へは
    `mise run apm:sync-commands` が `~/.apm/apm_modules/classmethod/tsumiki/skills/` を `~/.claude/skills/` へ
    コピーする（command は従来どおり rulesync で配布する）。コピー対象はタスク内の `skill_sources` で宣言する。
- **APM CLI の version を揃える**: lockfile の `apm_version` が mise の APM と一致しないと
  `mise run apm:validate-lock-version` が失敗します。そのため mise の `aqua:microsoft/apm`、
  `.github/renovate.json` の `constraints.apm`（Renovate が `apm install` に使う version）、
  `apm/apm.lock.yaml` の `apm_version` をすべて `microsoft/apm` として抽出し（`constraints.apm` は組み込みの
  renovate-config manager、`apm_version` は regex manager）、`apm` group の同じPRで揃えて更新します。Renovate は `constraints` を base branch の設定から読むため、このPRで新しい
  APM による lockfile の再生成はできず、`apm_version` の値だけを書き換えます（0.32.0 → 0.33.0 では、
  書き換えた lockfile で `apm install -g --frozen` が成功し、lockfile の内容も変わらないことを確認済み）。
  新しい APM で content hash の計算方法などが変わり install が失敗する場合は、ローカルで
  `mise run apm:lock-local --update` を実行して `apm/apm.lock.yaml` を再生成してから commit してください。
  依存の commit を変えずに作り直すだけなら `--update` を付けずに実行します（0.33.0 → 0.39.1 では、lockfile が
  `lockfile_version: '4'` に上がり、native plugin への切り替えで `apm install -g --frozen` が失敗したため、
  `--update` なしで再生成した）。lockfile v4 は APM 0.36 以前では読めず、APM 0.39.2 が書き直した lockfile は
  0.37.0〜0.39.1 では読めないため、mise・`constraints.apm`・lockfile の version は必ず同じPRで揃えます。
  APM は解決結果が変わらない限り既存の lockfile を書き直さないため、`apm:lock-local` を実行しても `apm_version`
  は古いままです（0.41.0 → 0.42.0 では内容が変わらず、Renovate が書き換えた `apm_version` をそのまま使い、
  `apm install --frozen` が成功することを確認した。0.42.0 → 1.0.0 も同様に内容は変わらない）。
  このタスクは一時ディレクトリで project scope の `apm install` を実行するだけで、`~/.apm` には触れないため、
  feature ブランチの worktree でも現在の checkout の `apm/apm.yml` から lockfile を作れます。
- **project scope の生成物を commit しない**: `apm install` は `apm/` 配下に `.claude/`・`.agents/`・
  `apm_modules/` などを生成します。Renovate は変更・未追跡ファイルをすべてPRに含めるため、`.gitignore` で
  `apm/apm.yml`・`apm/apm.lock.yaml` 以外を除外しています。

## 同期の削除対象と symlink の移行

`apm:sync-commands` は `~/.local/state/apm-command-sync/generated-paths.json` に所有パスと
管理ルートの実パスを記録します。`~/.claude/skills` などを HOME 外へ symlink で配置していても、
前回と同じ参照先なら同期と削除を継続できます。参照先が変わった場合は、削除を始める前に停止します。
コピー先の個別 skill directory 自体やその配下に symlink がある場合も、既存成果物の削除前に停止します。
表示されたパスのリンク先と内容を確認し、リンクを退避するか通常のファイル・directory に戻して再実行してください。

旧形式（パスの配列だけ）の state は、symlink を経由しない管理ルートなら自動移行します。
旧形式で symlink を使っている場合は、前回の参照先を確認できないため停止します。
停止した場合は、state の各所有パスとリンク先の内容を照合してください。以前の配置へ戻せる場合は戻して再実行します。
新しい配置へ移行する場合は、旧生成物を手動で確認・整理してから state をバックアップして退避し、再実行します。
退避後の初回同期は既存の同名 skill directory を引き継ぐため、ユーザー作成物を含まないことを先に確認してください。

## 配布後の Codex 呼び出し制限

`mise run apm:install` / `apm:ci` / `apm:sync` は `apm:skill-policy` を実行し、
`ponytail-task-to-pr` の `agents/openai.yaml` に `policy.allow_implicit_invocation: false` を設定します。
upstream に同ファイルがある場合は、ほかの設定を保持してこの値だけを変更します。
APM の直接実行ではこの制限を適用しないため、配布には mise task を使います。
lockfile は upstream の配布物を記録し、このローカル方針は mise task で管理します。

## ディレクトリ構成

- `apm/apm.yml` → `~/.apm/apm.yml`: user scope の APM マニフェスト（`targets` / `dependencies`）。
- `~/.apm/apm.lock.yaml` / `~/.apm/apm_modules/` / `~/.claude/skills/` 等: `apm install -g` の生成物（配布先）。

## 使い方

### lockfile の同期と再現インストール

APM が `~/.apm/apm.lock.yaml` を更新すると、配置時の symlink が実ファイルに置き換わることがあります。
`apm:sync-lock` はその内容を dotfiles source の `apm/apm.lock.yaml` へコピーし、
`~/.apm/apm.lock.yaml` の symlink を張り直します。コピー先は `DOTFILES_DIR`、未設定なら `~/dotfiles` です。
通常 checkout に未コミットの lockfile 編集がないことを確認してから実行してください。

```bash
mise --cd "$HOME" run apm:sync-lock
```

`apm:install` と `apm:ci` はこの同期も実行するため、通常は別途実行する必要はありません。
同期後は通常 checkout の `git diff -- apm/apm.lock.yaml` を確認し、意図した更新だけを commit します。
commit 済みの lockfile から依存を再現するときは、通常 checkout で dotfiles を配置した後に実行します。

```bash
mise --cd "$HOME" run apm:ci
```

`apm:ci` は `apm install -g --frozen --only apm` を使い、manifest と lockfile が不整合なら失敗します。
APM 0.40.3 以降は、pull で lockfile から外れた package の未編集ファイルが配置先に残っている間も
`--frozen` が何も削除せずに失敗します。依存を削除した変更を取り込んだ後は、先に `apm:install` を1回実行して
残ったファイルを削除してから `apm:ci` を実行します。
worktree で lockfile を生成する場合は、ホスト配置を使うこの手順ではなく `mise run apm:lock-local` を使います。

### Modern Web Guidance を使う

[スキルの呼び出し方と CLI の使用例](ai-skill.md#modern-web-guidance)を参照してください。

### 配置済みのスキルや設定を確認する

APM 0.40 以降の `apm list` は、ネットワークへ接続せず、ディスク上の skill・agent・instruction・hook・
plugin・MCP server を一覧にします。APM 以外で配置した設定も含め、folder ごとに package・pin・lock の
状態を確認できます。既定では project と user scope の両方を表示するため、この dotfiles の user scope
だけを確認するときは `-g` を付けます。

```bash
apm list -g
apm list -g --target codex
apm list -g -f json
```

`-f json` は `schema_version` を含む1つの JSON document を返します。`harnesses` は非推奨で schema 2
から削除されるため、JSON を処理するときは `lock_target` を使います。

`apm list` は `apm.yml` の scripts を表示しなくなりました。scripts の一覧だけを確認する場合は、対象の
project directory で `apm run --list` を実行します（script は実行されません）。APM 1.0.0 以降は
`pnpm run build` のような単語だけの command はそのまま表示し、option とその値を含む部分は `[REDACTED]` に
伏せます。伏せられた部分は `apm.yml` を開いて確認します。

### 更新できる依存を確認する

`apm outdated -g` は user scope の lockfile の各依存を upstream と比べ、新しい tag や commit があるかを
表示します。tag に固定した依存は Renovate が更新PRを作りますが、tag のない依存（`(default)` と表示される
branch 追従のもの）は lockFileMaintenance まで lockfile の commit のままなので、次の更新で入る差分を
事前に確認するときに使います。`-v` で取得できた tag も表示します。

```bash
apm outdated -g
apm outdated -g -v
```

APM 0.42 以降は `apm outdated` と `apm deps list` が `-f json` に対応し、`schema_version` を含む1つの
JSON document を標準出力へ返します。jq などで絞り込むときに使います。

```bash
apm outdated -g -f json | jq -r '.data.packages[] | select(.status == "outdated") | .package'
apm deps list -g -f json
```

APM 1.0.0 以降の `apm update -g --dry-run` は、更新される依存ごとに新旧の commit と、追加・削除・変更される
skill・agent・instruction・prompt・hook・MCP server を表示します。lockfile と配置先は変更しないため、
lockFileMaintenance で何が変わるかを事前に確認するときに使います。

```bash
apm update -g --dry-run
```

依存の更新は Renovate のPR（tag の更新と lockFileMaintenance）で行います。ローカルで最新の commit に
解決し直した lockfile を作る場合は、`apm update -g` ではなく worktree で `mise run apm:lock-local --update` を使います。

### 外部スキルを追加・更新する（依存として取り込む）

1. `apm/apm.yml` の `dependencies.apm` を編集します。tag があれば固定し、なければ ref を省略します。
2. `claude/settings.json` の `skillOverrides` に、skill の一覧への載せ方を追加します。
3. `~/dotfiles` の checkout から反映します。worktree から apply しないでください。

   ```bash
   mise bootstrap dotfiles diff
   mise bootstrap dotfiles apply
   mise --cd "$HOME" run apm:install
   ```

4. エージェントを新しいセッションで起動します。

`apm install -g` を単体で実行すると APM パッケージの配置だけで終わり、下記の tsumiki の command 同期と
Claude Code 向け skill のコピーは行われないため、`mise run apm:install` を使います。

`apm install -g` は cwd に依存せず `~/.apm/apm.yml` を読み、`targets` に応じた各エージェントの user scope
ディレクトリ（`claude` なら `~/.claude/skills/`、その他は `~/.agents/skills/`）へスキルを配置します。
`mise run apm:install` は続けて tsumiki commands を rulesync source へ同期し、Claude Codeにはcommand、
Codexにはskillとして配布します。tsumiki の skill は Claude Code 向けに `~/.claude/skills/` へコピーします
（理由は「Renovate が lockfile を生成する仕組みと制約」を参照）。Claude Codeでは `/tsumiki-init-tech-stack`、Codexでは新しいセッションから
`$tsumiki-init-tech-stack` のように呼び出します。Codexのcustom prompt（`/prompts:...`）には依存しません。
`mise bootstrap` の post-dotfiles / post-tools hook が呼ぶ `apm:sync` は、`~/.apm/apm.yml` と `~/.apm/apm.lock.yaml` の内容を
前回の成功時と比較します。変更がなく、配布先の `ponytail-task-to-pr/SKILL.md` も存在する場合は、
install・command 同期・command生成をスキップします。呼び出し制限の policy は毎回適用します。
手動の `mise --cd "$HOME" run apm:install` はこの判定に関係なく常に実行できます。
同期時は source directory 側の `apm/apm.lock.yaml` を `0644` に正規化するため、APM が user scope の
lockfile を `0600` で生成しても、その後の `mise bootstrap dotfiles apply` で mode 差分は表示されません。

> [!NOTE]
> skill の名前・説明は索引のコンテキストを使います。Claude Code では `skillOverrides` で掲載を絞れます。
> 本文は使用時だけ読み込まれます。設定方法は [AIスキル](ai-skill.md#skill-のコンテキスト管理)を参照してください。

## コンテキストへの載せ方

外部スキルを足したら、`claude/settings.json` の `skillOverrides` にも追加して一覧への載せ方を決めます
（書かないと `"on"` 扱いになり、説明文も一覧に載る）。詳細は [`docs/ai-skill.md` の「skill のコンテキスト管理」](ai-skill.md#skill-のコンテキスト管理) を参照してください。

## 注意事項

- 配布先（`~/.claude/skills/` 等）は生成物です。skill 本文はこのリポジトリに持たないため、内容を変えたい
  場合は upstream を fork するか、`dependencies.apm` の pin を差し替えます。
- `apm` 本体はグローバルの mise（`config/mise/config.toml`）の `aqua:microsoft/apm`
  バックエンド（aqua レジストリ経由の GitHub リリースのバイナリ）で管理しています。
- `targets` は `claude` / `codex` / `cursor`。`claude` は `~/.claude/skills/`、
  それ以外は共通の `~/.agents/skills/` へ配布されます。`copilot` を外している理由は
  「Renovate が lockfile を生成する仕組みと制約」を参照してください。
