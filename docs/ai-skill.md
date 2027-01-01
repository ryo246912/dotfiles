# AIスキル

スキルの管理方法と使い方をまとめます。エージェントの起動・セッション・ブラウザ接続は [AI エージェント](ai.md) を参照してください。

## 自作スキルの管理

| 対象          | 正本                                                                                              | 公開範囲            |
| ------------- | ------------------------------------------------------------------------------------------------- | ------------------- |
| 汎用スキル    | [skills](https://github.com/ryo246912/skills) の `skills/<name>/SKILL.md`                         | public              |
| 個人用スキル  | [skills-private](https://github.com/ryo246912/skills-private) の `skills/private/<name>/SKILL.md` | private             |
| 業務用スキル  | 同じリポジトリの `skills/work3/<name>/SKILL.md`                                                   | private             |
| dotfiles 専用 | `.rulesync/skills/`                                                                               | dotfiles の公開範囲 |

`skills/private/` と `skills/work3/` は用途別の分類です。同じリポジトリの閲覧者は両方を読めます。閲覧権限を分ける必要があればリポジトリも分けます。
添付スクリプトや資料もスキルと同じディレクトリに置き、配置済みの `~/.claude/skills`・`~/.agents/skills` を正本として編集しません。
APM は引き続きサードパーティのスキルと tsumiki の commands を管理します。rules、hooks、permissions は dotfiles に残します。

### インストール

通常 checkout の `~/dotfiles` で実行します。bootstrap の `rulesync:sync` からも実行されます。

```bash
mise run skills:sync
```

`mise.toml` の `[bootstrap.repos]` に両リポジトリのURLとリリースタグを宣言します。配置先は `~/Programming/private/skills` と `~/Programming/private/skills-private` です。親ディレクトリの `~/Programming/private` は既存の `~/Programming/work3` の隣です。このホスト側の配置と、後述のスキルリポジトリ内のグループは別です。非公開リポジトリを読めるGit認証が必要です（例: `gh auth setup-git`）。認証情報は設定に書きません。

Renovate による private リポジトリのタグ更新には、手元の Git 認証とは別に [Mend の PAT・Host Rule 設定](renovate.md#private-リポジトリのタグを取得する) が必要です。

1. `mise bootstrap repos apply --yes` で `[bootstrap.repos]` のcheckoutを用意します。`skills`・`skills-private` は指定タグ、参照用の `agent-lessons` は `main` の最新コミットに揃えます。どれかのcheckoutに変更があると、強制上書きせず `skills:sync` 全体が停止します。
2. `tasks/skills.toml` の `--input-roots`（Rulesyncの `inputRoots`）と `config/rulesync/skills.json` の設定から `rulesync generate --global` で `~/.claude/skills`・`~/.agents/skills` に生成します。

公開側はリポジトリ直下、非公開側では用途別の `skills/private/` と `skills/work3/` が並列し、`.rulesync/private`・`.rulesync/work3` を入力にします。非公開側の各 `skills` は正本の `skills/private/`・`skills/work3/` への相対symlinkで、入力用コピーは不要です。後の入力に同名スキルがあればRulesyncの標準動作で上書きされるため、グループ間では名前を重複させないでください。

通常入力なのでツール固有frontmatterを保持します。指定タグの更新時にソースと設定をレビューしてください。独自のキャッシュ、lockfile、所有ファイル台帳は持ちません。

`delete: false` により、配置先へ追加した `config.md` や教訓ファイルを保持します。配布元に存在する同名ファイルは上書きされるため、`SKILL.md` などの変更はソースリポジトリで行います。ソースから削除したスキルは配置先に残るため、個人設定を確認して手動で削除します。個人ファイルはcheckoutではなく配置先で編集します。checkout内のignore済みファイルもRulesyncの入力になり得るため、置かないでください。

### 個人設定を選んで編集する

ホストで `mise run skills:config` を実行し、個人ファイルを選び、`VISUAL`、`EDITOR`、未設定なら `vi` で開きます。`fzf` がある環境では Tab で複数選択でき、なければ番号をカンマか空白で区切って複数指定します。選んだファイルは一覧の順に、1 つずつ続けて開きます。設定例から新規作成する候補も同じ一覧に表示します。作成するファイルは本人のみ読み書き可能です。

```bash
mise run skills:config
mise run skills:config -- --list
mise run skills:config -- --editor 'code --wait'
```

ClaudeとCodexの同じ相対パスのファイルは1件にまとめて表示します。Claude側（なければCodex側）を開き、編集後の内容をもう一方へ同じ内容でコピーします。両者の内容が異なる場合は警告を出し、編集結果で上書きします。`--list` は候補の相対パス・環境名・パス・作成元をJSON表示し、内容は出力しません。

Claudeは `~/.claude/skills`、Codexは `~/.agents/skills` が対象です。`config.md`、統合レビューの環境別Markdown、`pr-behavior-review/lessons/`、host のプリセット（`host/presets/*.md`。skills リポジトリで配布する `dotfiles-apply.md` などは同期で上書きされるため除く）を候補にします。`SKILL.md`、example、キャッシュ、ファイル・子ディレクトリのsymlinkは編集対象外です。対象の `*.example.md`・`*.md.example` は、対応する個人設定が存在しない場合だけ作成元として表示します。

host のプリセットは、公開 skills の checkout（`~/Programming/private/skills/skills/host/SKILL.md`）を確認できる場合だけ候補にします。確認できない場合は警告を出して host のプリセットを除外します。`mise run skills:sync` を実行してから選び直してください。他の個人設定は引き続き編集できます。

個人設定はホストの各配置先で編集します。sbxではホストのスキル共有を利用する前提です。このタスクはホストの編集だけを担当し、sandboxへの接続・コピー・同期は行いません。

### 更新

1. 正本を編集し、スキルリポジトリで `mise run generate` を実行する。
2. ソースと生成物をcommit・pushし、`v1.2.3` 形式の新しいタグを作成する。公開済みタグは付け替えない。
3. RenovateがGitHubのタグを検出し、dotfiles の `mise.toml` の `ref` を更新するPRを作成する。
4. Renovateの更新PRが自動マージされたら、`mise run skills:sync` を実行する。

### Claude.ai / Codex Cloud

各スキルリポジトリの `.claude-plugin/marketplace.json` を GitHub から登録できます。ZIP を通常の配布手段にはしません。

| サービス        | 登録方法                                                          | 選ぶ plugin                   |
| --------------- | ----------------------------------------------------------------- | ----------------------------- |
| Claude.ai       | Plugins → Add marketplace → Add from repository                   | `<group>-claude` で終わるもの |
| Codex / ChatGPT | 管理者の Plugins → Import marketplace で GitHub repo とタグを指定 | `<group>-codex` で終わるもの  |

非公開側は `private` と `work3` が別 plugin です。空のグループは公開一覧に出ず、スキル追加後の生成で掲載されます。
GitHub の read 権限に加え、サービス側のプラン・管理権限・workspace の利用対象設定が必要です。Claude の組織用 GitHub 同期は private / internal リポジトリが対象で、public の個人用登録とは異なります。
クラウドの同期は dotfiles の指定タグ と独立しています。各サービスの同期対象・版・アクセス設定を確認してください。同じグループの両 plugin を同じサービスへ入れると重複します。

ローカルの USB、Mac、T3、Agent-Reach、MCP 接続は登録だけでは追加されません。各スキルの前提条件を確認し、対象環境で実行できるものを有効にします。サービスの UI での登録と実行確認は利用するアカウントで行います。

- [Claude の plugin 登録](https://support.claude.com/en/articles/13837440-use-plugins-in-claude)
- [Codex の marketplace import](https://learn.chatgpt.com/docs/enterprise/plugin-management)

### 検証

`mise run lint:skills` はネットワークを使い、公開スキルの固定版を一時ディレクトリへ取得・生成して配置を確認します。非公開グループは対象外です。CI で個別に実行し、ローカルの `lint:all` には含めません。

## skill のコンテキスト管理

skill の本体は APM（[`docs/apm.md`](apm.md)）と rulesync（[`docs/rulesync.md`](rulesync.md)）で global
（`~/.claude/skills` など）に配布したまま、**Claude に見せるかどうか**だけを設定で切り替えます。

### skill はどれだけコンテキストを使うか

- 常に入るのは、各 skill の**名前と説明文の一覧**だけです（Claude がどの skill を使うか判断するため）。
- 本文（`SKILL.md`）は、その skill を実際に使ったときだけ読み込まれます。
- 一覧には上限があり、既定はコンテキストの 1% です。超えると、使われていない skill から説明文が削られます
  （`skillListingBudgetFraction` または環境変数 `SLASH_COMMAND_TOOL_CHAR_BUDGET` で変更できる）。
- 量は `/context` の Skills の行で確認できます。`/skill-doctor` を使うと、一度も使っていない skill や plugin が分かります。

### skill を絞る方法（3 系統）

#### 1. 設定で skill ごとの見せ方を決める（`skillOverrides`）

`/skills` の画面で切り替えると `.claude/settings.local.json` に書かれます。どの設定ファイルにも書けます。

| 値                      | 効果                                                      |
| ----------------------- | --------------------------------------------------------- |
| `"on"`                  | 名前と説明を一覧に載せる（書かなかった skill もこの扱い） |
| `"name-only"`           | 名前だけ載せる。説明文の分のコンテキストが減る            |
| `"user-invocable-only"` | Claude からは見えない。`/名前` で手動でだけ使える         |
| `"off"`                 | Claude からも `/` メニューからも隠す                      |

Claude Code の plugin の skill には効きません（下の 2 で plugin ごと切り替える）。

#### 2. plugin をプロジェクトごとにオン・オフする（`enabledPlugins`）

`"<plugin>@<marketplace>": true | false` を user（`~/.claude/settings.json`）・project（`.claude/settings.json`）・
local（`.claude/settings.local.json`）のどこにでも書けます。plugin ごとに、優先度の高い場所に書いた値が勝ちます
（local > project > user）。無効にした plugin の skill が一覧から消えることはドキュメントに明記されていないため、
`/context` で確認します。

#### 3. skill 側の書き方で絞る

- `disable-model-invocation: true`（`SKILL.md` のフロントマター）: 説明ごとコンテキストから消え、`/名前` でだけ動く。
  `user-invocable: false` は `/` メニューから隠すだけで、コンテキストは減らない。
- `paths`（フロントマター）: 指定したパターンに合うファイルを触ったときだけ自動で読み込む。
- サブディレクトリの `.claude/skills/`: 起動時には読まれず、そのディレクトリのファイルを最初に読み書きしたときに読み込まれる。

APM で入れた upstream の skill はフロントマターを書き換えても更新で消えるため、3 は自作の skill（rulesync）でだけ使います。

### rulesync で agent ごとのフロントマターを書く

rulesync の skill（全プロジェクト用は `skills リポジトリの skills/*/SKILL.md`、このリポジトリ専用は `.rulesync/skills/*/SKILL.md`）は、トップレベルに `name`・`description`・`targets` だけを書きます。
agent 固有のフィールドは agent 名のセクションに書き、そのセクションの中身は対応する agent の出力にだけ渡ります
（rulesync 43.16.0 で生成して確認）。

```yaml
---
name: pr-fix
description: ...
targets:
  - claudecode
  - codexcli
claudecode:
  argument-hint: "[PR番号またはURL] [--watch | -w]"
codexcli:
  policy:
    allow_implicit_invocation: false
---
```

| セクション   | 渡せるフィールド                                                                                                                                                                                               | 出力先                                              |
| ------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------- |
| `claudecode` | `argument-hint`・`arguments`・`when_to_use`・`allowed-tools`・`disallowed-tools`・`model`・`effort`・`context`・`agent`・`background`・`shell`・`paths`・`hooks`・`disable-model-invocation`・`user-invocable` | `~/.claude/skills/<name>/SKILL.md` のフロントマター |
| `codexcli`   | `short-description`（`metadata` へ）、`policy.allow_implicit_invocation`・`interface`（`agents/openai.yaml` へ）                                                                                               | `~/.agents/skills/<name>/`                          |

このリポジトリでの使い方:

- 引数を受け取る skill には `claudecode.argument-hint` を書き、`/` の補完に使い方を出す。値は本文の使い方と
  同じ引数・オプション（短い名前と長い名前の両方）にし、省略できる引数は `[]` で囲む。`-h` / `--help` は対応する
  skill の本文だけに書き、補完の欄を短く保つ。Codex には対応するフィールドが無い
- Claude Code で自動で呼ばせるかは、フロントマターの `disable-model-invocation` ではなく `skillOverrides` で決める
  （1 つの設定ファイルで一覧できるようにするため）。`user-invocable-only` にした skill は、Codex でも
  `codexcli.policy.allow_implicit_invocation: false` にして `$名前` の明示呼び出しだけにそろえる
- `effort` と `model` は呼び出し元のセッションの設定を上書きするため書かない。`allowed-tools` も書かず、
  許可確認はセッションの permission mode に任せる（`config/rulesync/.rulesync/permissions.jsonc` にまとめているのは
  主に共通の deny で、skill ごとの許可の代わりにはならない）
- グローバルの rulesync では Copilot に skill を生成しない（`config/rulesync/rulesync.jsonc` の `targets`）ため、
  `copilot` セクションは書かない

そのほか、セッション単位で全部止めるなら `--disable-slash-commands`（skill とコマンドを全部無効）や `--bare`
（skill・plugin・MCP・CLAUDE.md の自動読み込みを止める）があります。

### 3 層に分けて管理する

| 層                         | 置き場所                                                                                | 役割                                                           |
| -------------------------- | --------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| 本体                       | `apm/apm.yml`・`skills リポジトリの skills/` → `~/.claude/skills`                       | skill をインストールする。どのプロジェクトでも使える状態にする |
| 既定の見せ方               | `claude/settings.json`（`~/.claude/settings.json`）の `skillOverrides`                  | 普段の一覧を軽くしておく                                       |
| プロジェクトごとの切り替え | 各リポジトリの `.claude/settings.local.json`（commit しない）か `.claude/settings.json` | そのプロジェクトで使う skill を `"on"` に上げる                |

プロジェクト側に書くときは、`claude/settings.json` の `skillOverrides` を丸ごとコピーしてから、そのプロジェクトで
使う skill の値だけを変えます。

```jsonc
// 例: フロントエンドのリポジトリの .claude/settings.local.json
{
  "skillOverrides": {
    // claude/settings.json の skillOverrides をすべてコピーし、次の値だけ変える
    "html-prototype": "on",
    "html-wireframe": "on",
  },
}
```

> [!IMPORTANT]
> user とプロジェクトの両方に `skillOverrides` を書いたとき、skill ごとに合わさるのか、プロジェクト側で丸ごと
> 置き換わるのかはドキュメントで確認できていません。丸ごと置き換わる場合、プロジェクト側に変えたい skill だけを
> 書くと、書かなかった skill がすべて `"on"` に戻ります。そのため上のとおり全 skill をコピーして書きます。
> 確かめるときは、1 つのリポジトリで `/context` の Skills の行を見ます。

### plugin の管理

Claude Code の plugin は、skill とは別に `enabledPlugins` で管理します。

| 種類                                                   | 例                                                  | 管理の仕方                                                                                                              |
| ------------------------------------------------------ | --------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| 公式 marketplace（`claude-plugins-official`）の plugin | `frontend-design` など                              | marketplace は最初から登録済み。`enabledPlugins` に書いて有効にする                                                     |
| 他の marketplace の plugin                             | `expo-deployment@expo-plugins` など                 | `/plugin marketplace add` で marketplace を足し、`enabledPlugins` に書く                                                |
| Claude Code 本体に同梱の skill（bundled）              | `/code-review`、`/simplify`、`/loop`、`/claude-api` | 普段は残す（使うときだけ本文が読まれる）。全部外すなら `disableBundledSkills`（`CLAUDE_CODE_DISABLE_BUNDLED_SKILLS=1`） |
| claude.ai のアカウント側の skill・plugin               | Web / cloud セッションの `anthropic-skills:*` など  | dotfiles では管理できない。claude.ai の設定で外す                                                                       |

方針:

- どのプロジェクトでも使う plugin は `claude/settings.json` の `enabledPlugins` で `true` にし、marketplace も
  `extraKnownMarketplaces` に書く。今は mise の plugin（`mise@mise`、下記）だけ。
- 特定のプロジェクトでだけ使う plugin（例: Expo のリポジトリの `expo-deployment`）は、global には書かず、
  そのリポジトリの `.claude/settings.json`（チームで共有する）か `.claude/settings.local.json`（自分だけ）で `true` にする。
- `enabledPlugins` は有効・無効を切り替えるだけで、plugin を入れてはくれない。plugin を使う端末ごとに
  `/plugin install <plugin>@<marketplace>`（他の marketplace なら先に `/plugin marketplace add`）で入れておく。

#### mise の plugin（`mise@mise`）

mise 2026.12.18 で公式の Claude Code plugin が出ました。Claude Code の Bash ツールは非対話シェルで動き、
`mise activate` が走らないため、shim の無いツールや project の `[env]` が見えません。この plugin の
SessionStart hook は `$CLAUDE_ENV_FILE` に `mise hook-env` を足し、Bash コマンドのたびに、そのコマンドを
始めたディレクトリの mise のツールと `[env]` を読み込みます（`cd` で別の project に移れば次のコマンドから
そちらに切り替わる）。あわせて、入っている mise に同梱の skill を読ませる短い skill も入ります。

- marketplace（`extraKnownMarketplaces`）と `enabledPlugins` は `claude/settings.json` に書いてある。plugin 本体は
  jdx/mise リポジトリの `packaging/claude-code/mise` から取るため、端末ごとに一度次を実行し、新しいセッションを始める
  （`claude plugin install` だけだと、marketplace が未登録で `Plugin "mise" not found` になる）。

  ```sh
  claude plugin marketplace add https://mise.jdx.dev/claude-code/marketplace.json
  claude plugin install mise@mise
  ```

- `claude plugin install` は `~/.claude/settings.json`（このリポジトリの `claude/settings.json` への symlink）を
  書き直し、トップレベルのキーを Claude Code の順に並べ替える。値は変わらないので、差分は並び順だけなら戻してよい。
- 使うのは PATH 上の mise で、mise が無いと何もしない。ツールの導入（`mise install`）と `mise trust` はしない。
- 自動更新は既定で無効。`claude plugin update mise@mise` で更新する。
- 公式の手順: [Coding agents](https://mise.jdx.dev/agents.html)

#### Codex・Copilot CLI の mise plugin

mise 2026.12.20 で Codex・GitHub Copilot CLI 向けの plugin も出ました。Claude Code と違い hook は無く、
`mise exec`・`mise run` を使うよう促す skill と、入っている mise に同梱の docs を読ませる skill が入ります
（Bash のたびに `[env]` を読み込むわけではない）。2026.12.20 から agent が起動した mise は CI でも project を
自動で trust せず、`mise mcp` や入れ子の mise も trust 済みの project でしか設定を読まない。sbx では
`MISE_TRUSTED_CONFIG_PATHS` で workspace を trust 済みにしているので影響しない。

- Codex は `codex/config.toml`（`~/.codex/config.toml` の実体）に `[marketplaces.mise]` と
  `[plugins."mise@mise"]` を書いてある。rulesync の global generate はこのファイルのコメントを残さないため、
  説明はここに書く。plugin 本体は端末ごとに一度次で取り込む（設定に同じ内容があれば書き換わらない）。

  ```sh
  codex plugin marketplace add jdx/mise --sparse .agents/plugins --sparse packaging/agents/mise
  codex plugin add mise@mise
  ```

- Copilot CLI の設定（`~/.copilot`）は dotfiles で管理していないため、使う端末で次を実行する。

  ```sh
  copilot plugin marketplace add jdx/mise
  copilot plugin install mise@mise
  ```

- 公式の手順: [Agent shell setup](https://mise.jdx.dev/agents/shells.html)

### 関連リンク

- [Skills（Claude Code）](https://code.claude.com/docs/en/skills)
- [Plugins の読み込み](https://code.claude.com/docs/en/plugins/loading)
- [Settings](https://code.claude.com/docs/en/settings)

## 配布とインストール

外部skillは `apm/apm.yml`、自作skillはrulesyncで管理します。このページでは次のskillの使い方を説明します。

- Plannotator / Effective HTML skills
- [`explain-with-slides`](#explain-with-slides)
- `understand`
- `crit` / `crit-cli`
- Tsumiki skills
- Ponytailの3 skill
- `ctx-agent-history-search`
- `grill-me`（内部で `grilling` を使用）
- `diagram-design`
- `find-skills`
- `last30days`
- `modern-web-guidance`
- [`impeccable`](#impeccableimpeccable)
- [TasteLab と `viewport-audit`](#tastelab-と-viewport-audit)
- [`ui-research`](#ui-research)
- `prompt-master`
- `desloppify`
- [`i-have-adhd`](#i-have-adhd)
- `tsuzuri` / `yomiyasu`

### インストール

1. 外部 skill は `apm/apm.yml`、自作 skill は [skills / skills-private](#自作スキルの管理) の正本を編集し、dotfiles の `mise.toml` にある `[bootstrap.repos]` のリリースタグをRenovateの更新PRで更新します。
2. `~/dotfiles` の checkout から設定を反映します。worktree から apply しないでください。

   ```bash
   mise bootstrap dotfiles diff
   mise bootstrap dotfiles apply
   mise --cd "$HOME" run apm:install
   mise --cd "$HOME" run skills:sync
   ```

3. エージェントを新しいセッションで起動します。

Claude Code の配布先は `~/.claude/skills/`、Codex・Cursor は共通の `~/.agents/skills/` です。
自作 skill は rulesync、外部 skill は APM が生成します。APM の `targets` に Copilot は含めていません。
依存先の固定・更新方法は [APM](apm.md#pin-と-renovate-による更新)を参照してください。

## TasteLab と `viewport-audit`

`pr-uiux-review` は、代替案を具体化した後、動き・操作感・文言・情報密度の選好で推奨が変わる場合だけ [TasteLab](https://github.com/PostHog/tastelab) で案をすり合わせます。現 PR 案と代替案を同じ条件で比較し、提出済みの選好や文言修正を最終比較に渡します。回答がなくても指摘と暫定推奨を返します。未導入環境では画像とチャットで続行します。

通常 checkout の `~/dotfiles` で `mise bootstrap dotfiles diff` と `mise bootstrap dotfiles apply` を実行し、`mise install github:PostHog/tastelab`、`mise run skills:sync`、`mise --cd "$HOME" run apm:install` で CLI とスキルを反映します。

TasteLab CLI は mise、MCP は `config/sbx/mcp.yml` のホスト側 stdio サーバーとして管理します。`mise run sandbox:mcp-add` で登録後、通常の sandbox MCP 読み込み手順で利用します。Web UI はホストの `http://127.0.0.1:4179/` で開きます。port が使用中なら起動を失敗させ、別セッションの画面を使うことを防ぎます。コンテナの port 公開は不要です。ホスト権限で `project_dir` 配下のファイルを読み書きし、回答・スケッチを `TASTELAB_CONFIG_DIR`（既定 `~/.config/tastelab`）へ保存します。どちらも sandbox のファイルシステム隔離は適用されません。0.2.1 から入った 1 日 1 回の新版確認と通知、`tastelab update` による自己更新は使いません。版は mise と Renovate で管理するため、MCP サーバーには `TASTELAB_NO_UPDATE_CHECK=1` を渡して新版確認を止めています。信頼できる agent/task の sandbox にだけ読み込み、信頼できないコードや指示を扱う task には読み込まないでください。

レビューの round と試作は MCP サーバー側の一時ディレクトリへ保存し、`project_dir` にそのホスト側パスを指定します。コンテナ内だけのパスは渡しません。回答・スケッチはサーバー側の `TASTELAB_CONFIG_DIR`（既定 `~/.config/tastelab`）配下に保存されます。回答待ちの間は round の一時領域を残し、最終レポートに比較画像と選定理由を保存してから後片付けします。対象リポジトリへの設定・履歴追加は行いません。試作での選好は、実装済み画面の検証とは区別します。

[viewport-audit](https://interfaces.dev/skills/viewport-audit) は APM で配布します。単体では全ルートの監査と修正を行う upstream スキルです。`pr-uiux-review` から使う場合は PR の影響画面・状態に絞り、狭幅から広幅、ブレークポイントの境界で崩れを確認し、画像・発生幅・原因を返します。自動修正・テスト追加は行いません。実機のタッチ操作は `pr-mobile-review` に残し、同じ条件の確認記録を再利用します。

## `ui-research`

[ui-research](https://github.com/emilkowalski/skills/blob/main/skills/ui-research/SKILL.md) は、設計を決める前に他製品・OSS・アクセシビリティ指針を調べ、出典と確認方法を付けて推奨案をまとめるスキルです。既存 UI やレビューの原則だけでは操作方式を決めにくい場合に使います。

```text
/ui-research 検索欄に入力する前に何を表示するべきか、既存 UI の制約も踏まえて調べて    # Claude Code
$ui-research 検索欄に入力する前に何を表示するべきか、既存 UI の制約も踏まえて調べて     # Codex
```

Claude Code では `name-only` で登録しているため、スキル一覧には名前だけが表示されます。必要なときに上記のように明示的に呼び出します。

上流が調査後の候補として挙げる `prototype` と `animation-vocabulary` は、この構成では導入していません。案内された場合は、そのスキルの実行を前提にせず、調査結果を使って通常の実装・モック作成を依頼するか、必要なスキルの追加を別途検討します。

## `i-have-adhd`

Claude Code・Codex は SessionStart hook で自動的に有効になります。
回答を「次の操作が先に分かる・複数の手順は番号で追える・余談を抑える」形に整えます。

そのセッションで解除するには `stop adhd mode` または `normal mode` と伝えます。
次の SessionStart では再び有効になります。手動で有効に戻す場合や Cursor では、明示的に呼び出します。

```text
/i-have-adhd docs/apm.md の説明をシンプルにして    # Claude Code
$i-have-adhd docs/apm.md の説明をシンプルにして     # Codex
```

## `tsuzuri` / `yomiyasu`

[tsuzuri](https://github.com/MaryCache/tsuzuri) は、日本語の文章を要件定義・設計・執筆・推敲の順で作成し、文ごとの執筆意図や修正履歴を閲覧できるスキルです。依存する日本語推敲スキル [yomiyasu](https://github.com/nanaism/yomiyasu) も APM で配布します。

上記のインストールを行った後、Claude Code で「tsuzuri で README を書いて」などと依頼します。

書き上がった文章のレビューには `pr-tsuzuri` skill を使います。
`/pr-tsuzuri <PR番号またはURL>` で PR の本文を、`/pr-tsuzuri <PR番号またはURL> <ファイルパス>...` で PR の head にあるファイルを、
`/pr-tsuzuri <ファイルパス>...` で手元のファイルを、tsuzuri の「人の文を読む」手順で一文ずつ読みます。
Codex では `/pr-tsuzuri` の代わりに `$pr-tsuzuri` で起動します。
文ごとに推定した執筆意図と指摘を `${XDG_DATA_HOME:-~/.local/share}/pr-tsuzuri/` 配下の記録に残します。
ファイルを指定したときは、反映する案を選んでもらってから、直した文だけを元のファイルに反映します。
PR のファイルは、手元の checkout が PR の head のときだけ直します。PR の本文は直しません。
レビュー後は閲覧アプリを起動します。閲覧アプリだけを開くときは `/pr-tsuzuri serve [<文書の名前>.tsuzuri]` を使います。
skill はアプリをセッションから切り離して起動し、ブラウザで開く URL（既定は `http://localhost:8770/`）を出します。
初回起動時と、lockfile の commit が更新されて取得済みのものと一致しなくなったときに、APM の lockfile で固定した commit（release tag と同じバージョン）のリポジトリを取得します。
Python は既存の mise 管理のものを使用します。

Docker Sandboxes（sbx）では、crit と同じく sandbox の 8770 を mac の loopback へ公開し、
host port は自動で割り当てます。割り当てられた port は `~/.tsuzuri-host-port` に記録され
（`sbx-agent` と `sandbox-post-create.sh` が行います）、skill はその port の URL を出します。
閲覧アプリは `127.0.0.1` でしか待ち受けないため、skill は 8770 から閲覧アプリへの中継も起動します。
Host と Origin はブラウザの `localhost:<host port>` のまま届くので、閲覧アプリの確認は通ります。
公開する port は1つなので、コンテナの中で起動し直すと、前に起動した閲覧アプリは止まります。
既存の sandbox は使う agent を指定した `mise run sandbox:build-template <agent>` で template を作り直してから
`mise run sandbox:recreate` で作り直すと、port の公開と記録の両方が入ります。作り直すと sandbox 内だけのデータは消えるので、
事前に退避します。作成時の起動引数が記録されていない sandbox は、元の起動コマンドに `--new` を付けて作り直します。
sbx には `~/.apm` が無いので、ホストと同じパスにマウントされた `~/dotfiles/apm/apm.lock.yaml` を読みます。

閲覧アプリでコメントを付け、Claude Code に「tsuzuri のコメントを読んで直して」と依頼できます。

要件・執筆意図・コメントなどは文章の隣の `*.tsuzuri/` に保存されるため、共有やバックアップ時には内容を確認してください。

## `last30days`

トピックについて直近30日間の投稿や反応を調べます。Claude Code では `/last30days <トピック>`、
Codex では `$last30days <トピック>` で起動します。実行には Python 3.12 以上が必要です。
APM はロックファイルに従ってスキルを配布し、既存の配布先を更新します。
まず API キーなしで使える情報源を試せます。初回セットアップをスキップした後でも、たとえば
Claude Code では `/last30days X を使えるよう設定して`、Codex では `$last30days X を使えるよう設定して`
と入力すると、その情報源の設定案内を開けます。
選択した情報源によっては、セットアップ時にブラウザのログイン情報の利用を求められたり、
Homebrew で `yt-dlp` を導入したりします。入力した API キーは通常 `~/.config/last30days/.env` に保存されます。

## `explain-with-slides`

リポジトリの仕組みや PR の変更を、図・コード抜粋・実行結果を使ったスライドで説明します。
対象が CLI の場合は、実際に実行したコマンドの出力を載せられます。

対象の checkout でエージェントを起動し、説明したい範囲、読み手、言語を伝えます。

```text
# Claude Code
/explain-with-slides APM で外部スキルを配布する仕組みを、日本語で dotfiles の新規利用者向けに説明して

# Codex
$explain-with-slides APM で外部スキルを配布する仕組みを、日本語で dotfiles の新規利用者向けに説明して

# Codex で PR の変更を説明する
$explain-with-slides pr 123 日本語でレビュー担当者向けに、変更点と確認方法を説明して
```

短い発表なら「5分・6枚程度」のように指定できます。Codex ではブラウザで開ける単一の `deck.html` が生成されます。
左右の矢印キーで移動し、`N` キーで発表者ノートを表示できます。

## Plannotator / Effective HTML

### 導入構成

- Plannotator CLIはhostとsbxの両方でmise toolとしてインストールします。
  sbxでは`PLANNOTATOR_UPDATE_CHECK=0`を渡し、Plannotator自身の更新通知と`plannotator update`の案内を止めます。
  あわせて`NO_ANON_PING=1`を渡し、0.28.48から既定で送られる匿名の日次pingと、0.29.15から既定で送られる利用統計を止めます
  （0.29.15以降、`DO_NOT_TRACK`は利用統計だけを止め、pingは止めません）。hostのInbox Settings → About → Privacyは利用統計だけを止めるため、pingも止めるにはPlannotatorの起動環境に`NO_ANON_PING=1`を設定します。
- `plannotator-review`、`plannotator-annotate`、`plannotator-last`とEffective HTMLの6 skillsは
  APMでuser scopeへ配布します。
- APMのskillはClaude Codeでは`/<skill-name>`、Codexでは`$<skill-name>`として呼び出せるため、
  Plannotator用のslash command fileを別途管理しません。
- Claude Codeのplan review hookはRulesyncのglobal hook、Codexのplan review hookは`~/.codex/hooks.json`で
  設定します。どちらもplan終了時にCLIを呼び、Plannotatorが未インストールのhostでは何もせず終了します。
- code、HTML、agent responseのreviewはhookでは自動起動せず、次のskillを明示的に呼び出します。

### HTML artifactを作成してreviewする

[Effective HTML](https://github.com/plannotator/effective-html)のskillは、作りたいartifactに合わせて使い分けます。

| skill              | 使いどころ                                                  |
| ------------------ | ----------------------------------------------------------- |
| `$html`            | report、explainer、presentation、landing pageなどの汎用HTML |
| `$design-artifact` | palette、typography、layoutなどのvisual directionを決める   |
| `$html-wireframe`  | 情報設計や導線を確認するlow-fidelity wireframe              |
| `$html-prototype`  | 見た目を確認するmockup、または操作できるprototype           |
| `$html-plan`       | plan、roadmap、rollout、実装手順                            |
| `$html-diagram`    | architecture、sequence、process、state、hierarchyのdiagram  |

`$html`は汎用のskillです。作るものがwireframeやprototypeと明確な場合は、
対応するspecialist skillを直接指定します。`$design-artifact`は他のskillと組み合わせて
visual directionを調整する場合に使えます。

```text
$html-wireframe 管理画面の情報階層と2つの導線案をHTMLで作成して

$html-prototype ユーザー登録から完了までの操作可能なprototypeをHTMLで作成して

$design-artifact $html-plan この実装planをprojectのdesign languageに合わせて可視化して
```

作成したHTMLはPlannotator skillからreviewできます。Plannotatorはskill実行時に起動するため、
container起動時にPlannotatorを常駐起動する必要はありません。

```text
$plannotator-annotate path/to/artifact.html
```

CLIを直接実行する場合は次を使います。

```bash
plannotator annotate path/to/artifact.html
```

### 開発中のfrontendをreviewする

sbx内でfrontendのdev serverを起動します。Expo Webの例では次を実行します。

```bash
npx expo start --web --host lan
```

Viteなど、任意のhostからのaccessを明示的に許可するdev serverは次のように起動します。

```bash
npm run dev -- --host 0.0.0.0
```

dev serverが表示したloopback URLを別のterminalまたはagent sessionからPlannotatorへ渡します。
`--app`はlive annotationを必須にし、pageを開けない場合はstatic contentへ自動fallbackせずerrorを返します。

```text
$plannotator-annotate http://localhost:8081 --app
```

CLIで直接起動する場合は次のとおりです。Viteの例ではportを`5173`に変えます。

```bash
plannotator annotate 'http://localhost:8081' --app
plannotator annotate 'http://localhost:5173/admin?tab=users' --app
```

Plannotatorはdev serverを内部のrandom portでreverse proxyします。review起動時にeditor portと
このlive-app proxy portを同じport番号のままSSH reverse tunnelでmacOSへ公開し、browserで自動的に開きます。
URLとCSPのoriginがcontainer内とhost側で一致するため、live iframeも表示できます。
review中もnavigation、form操作、hot reload、WebSocketを利用できます。pen toolで要素をclickするか
textを選択してcommentを付け、**Send Annotations**でfeedbackをagentへ戻します。

tabを自動で閉じたくない場合は、Plannotator右上の**Settings**を開き、
**Auto-close Tab**を**Off**にします。この選択はbrowserに保存されるため、以後のreviewにも適用されます。
ただし、**Send Annotations**は現在のCLI sessionを完了させる操作です。tabを残しても完了画面になり、
同じannotation UIやlive appを引き続き操作することはできません。agentがfeedbackを反映した後に
`$plannotator-annotate <URL> --app`をもう一度実行し、新しいreview sessionで確認してください。
critのように1つの画面をfeedback送信後も継続利用する動作は、Plannotatorの現行session modelでは利用できません。

live modeで開けないpageをcontentとしてreviewする場合は、snapshot取得を明示します。

```bash
plannotator annotate 'http://localhost:8081' --static --no-jina
```

host側のPlannotator URLで「接続が拒否されました」と表示される場合は、tunnelの状態とlogを確認します。

```bash
ps -ef | grep '[s]sh.*127.0.0.1:19433'
cat ~/.cache/plannotator-tunnels/19433.log
```

`plannotator-browser`はreview起動ごとに必要な2本のtunnelを起動します。複数のsandboxが同時に
Plannotatorを使うとeditor portの`19433`が衝突するため、reviewするsandboxは1つだけにしてください。
`19433`は`PLANNOTATOR_PORT`です。変更する場合は、この確認commandも同じ値に読み替えます。
Plannotatorとdev serverのprocessは、review中はterminalで終了させないでください。

### code diffをreviewする

current branchの変更は次のskillでreviewします。

```text
$plannotator-review
```

GitHub PRをreviewする場合はPR URLを渡します。

```text
$plannotator-review https://github.com/owner/repository/pull/123
```

### agentの最後の返答をreviewする

```text
$plannotator-last
```

## `crit` / `crit-cli`

### 用途

`crit`はcode diff、plan、ローカルHTML、実行中のWeb applicationをbrowser UIで確認し、行や要素へcommentを付けて
エージェントへ戻すreview skillです。`crit-cli`はcommentの作成・返信、reviewの共有、GitHub PRとの同期などを
エージェントがCLIから操作するための補助skillであり、通常は直接起動しません。

### 使い方

`crit`はユーザーが明示的に起動します。Claude Codeでは`/crit`、Codexでは`$crit`を使い、必要に応じてreview対象を
指定します。

```text
/crit docs/plan.md
```

```text
$crit を使って、現在のgit diffをreviewできるようにしてください。
```

sbxでは`crit`を起動した後、表示されたhost側URLをbrowserで開きます。commentを送信するとエージェントが
修正し、再reviewできます。CLIの構成、PR commentのpull / push、tool比較は[`docs/crit.md`](crit.md)を参照してください。

## Tsumiki skills

Tsumikiは、project初期化、context生成、plan作成、TDD実装、検証、debug、Web test、security checkをつなぐ開発workflowです。
Codexでは依頼内容に応じて自動選択され、`$<skill-name>`で明示もできます。Claude Codeでは`dev-impl`・`dev-verify`・`dev-debug`は`name-only`で、Claudeから自動呼び出しできます。それ以外の表中のskillは`user-invocable-only`として、`/<skill-name>`で明示的に呼び出します（[skill のコンテキスト管理](#skill-のコンテキスト管理)）。

| skill                | 用途                                                                                         |
| -------------------- | -------------------------------------------------------------------------------------------- |
| `dev-context`        | projectの技術stack、test framework、規約、architectureを分析し、context fileを生成・更新する |
| `dev-debug`          | test失敗、build・compile error、環境問題を分類し、原因を絞って修正する                       |
| `dev-impl`           | plan内のtaskまたは直接指定した小規模変更を、TDDをguardrailとして実装する                     |
| `dev-init`           | 対話で新規projectの技術stackを決め、承認後にscaffoldとcontextを生成する                      |
| `dev-navigate`       | 目的を聞き取り、使用するTsumiki skillと実行順序を案内する                                    |
| `dev-plan`           | 要件をinterface-firstの設計とtest可能なtaskへ分解し、`docs/dev/plans/`へ保存する             |
| `dev-run`            | plan内のtask範囲を`dev-impl`、`dev-verify`、`dev-debug`のflowで連続実行する                  |
| `dev-screen-spec`    | source codeまたはplanから画面仕様を生成し、既存仕様を差分更新する                            |
| `dev-verify`         | planの完了状態とtest・build・lintの整合性を検証し、reportを出力する                          |
| `dev-webtest-plan`   | dev planや画面仕様からPlaywright用のWeb test planを生成・更新する                            |
| `dev-webtest`        | Playwrightで画面動作、visual、accessibility、responsive、formをtestする                      |
| `ipa-security-check` | IPAの公開資料に基づいてsource codeを静的検査し、出典付きで脆弱性候補を報告する               |
| `ipa-security-guide` | security診断reportを読み、優先順位付きの`dev-debug`依頼リストへ変換する                      |
| `task-breakdown`     | 開発に限らない依頼を、依存関係と完了条件を持つ実行可能なtaskへ構造分解する                   |
| `uat-test-design`    | repositoryを分析し、業務・system・非機能の受入test項目を階層化して生成する                   |

最初にどのskillを使うべきか分からない場合は、次のように`dev-navigate`へ相談します。

```text
/dev-navigate
既存Web applicationへ決済機能を追加したいです。どの順番で進めるべきですか。
```

```text
$dev-plan checkout "決済providerを追加し、失敗時に安全にretryできるようにする"
```

既存projectで一連のworkflowを始める場合は、通常`dev-context` → `dev-plan` → `dev-impl`または`dev-run` →
`dev-verify`の順で使用します。Web UIを含む場合は`dev-webtest-plan`と`dev-webtest`、security確認が必要な場合は
`ipa-security-check`と`ipa-security-guide`を組み合わせます。

### Tsumiki 入門ガイド

#### 現行の中心は Dev Skills

Tsumikiの現行workflowはDev Skillsです。従来このページで中心としていたKairo・個別TDD・DIRECT commandは、upstreamで
`tsumiki-legacy` pluginへ分離されたlegacy機能です。新しい開発ではDev Skillsを使用し、Kairoを前提とした
`kairo-requirements` → `kairo-design` → `kairo-tasks`という手順は採用しません。

Dev Skillsは、新規projectの初期化または既存projectの分析から、計画、test-first実装、検証、debug、Web testまでを
次のようにつなぎます。

```mermaid
flowchart TD
    A[新規project] --> B[dev-init]
    C[既存project] --> D[dev-context]
    B --> E[docs/dev/context.md]
    D --> E
    E --> F[dev-plan]
    F --> G[dev-impl]
    F --> H[dev-run]
    G --> I[dev-verify]
    H --> I
    G -->|失敗| J[dev-debug]
    H -->|失敗| J
    F --> K[dev-screen-spec]
    K --> L[dev-webtest-plan]
    L --> M[dev-webtest]
    M -->|問題を検出| J
```

どこから始めるか判断できない場合は、`dev-navigate`へ目的を伝えます。

```text
/dev-navigate
既存Web applicationへ決済機能を追加したいです。どのskillから始めるべきですか。
```

#### 基本workflow

##### 1. Contextを準備する

新規projectでは`dev-init`が技術stackを対話で決定し、承認後にscaffoldします。既存projectでは`dev-context`が技術stack、
test framework、規約、architectureを分析します。どちらも後続skillが共有する`docs/dev/context.md`を生成します。

```text
/dev-init
```

```text
/dev-context
```

##### 2. Planを作る

`dev-plan`はinterface-firstの設計とtest可能なtaskを`docs/dev/plans/<plan-name>/`へ出力します。素早く計画する
Lightweight modeと、EARS要件、user story、受け入れ条件まで作るFull-spec modeがあり、実行中に選択します。

```text
/dev-plan auth "ユーザー認証機能を実装"
```

既存のPRDを入力にすることもできます。

```text
/dev-plan auth ./docs/prd.md
```

##### 3. 実装する

taskを1件ずつ実装する場合は`dev-impl`へplan名とtask IDを渡します。Planを作るほどではない軽微な変更には、修正指示を
直接渡すquick modeを使用できます。どちらもRed → Green → Refactorをguardrailとするtest-first実装です。

```text
/dev-impl auth 001
```

```text
/dev-impl "validation messageを日本語へ変更"
```

複数taskを連続実行する場合は`dev-run`へ対象範囲を渡します。各taskについて`dev-impl`、`dev-verify`、失敗時の
`dev-debug`を組み合わせて実行します。

```text
/dev-run auth 001 005
```

##### 4. 検証・debugする

`dev-verify`はplanのtask完了状態、test、build、lint、file sizeを確認し、
`docs/dev/plans/<plan-name>/reports/`へreportを出力します。

```text
/dev-verify auth
```

失敗の原因を調べて修正する場合は`dev-debug`を使用します。errorの自動検出、error messageの直接指定、Web testで
検出した問題を扱う`webtest` modeに対応します。

```text
/dev-debug "TypeError: Cannot read properties of undefined"
```

#### Web UIをtestする

Web UIを含む変更では、画面仕様、Playwright test計画、実行を分離します。

1. `dev-screen-spec`でsource codeまたはplanから`docs/dev/screen-specs/`へ画面仕様を生成・差分更新する。
2. `dev-webtest-plan`でplanと画面仕様からPlaywright用test計画を生成・差分更新する。
3. `dev-webtest`で計画test、monkey test、visual、accessibility、responsive、formを確認する。
4. 問題が見つかった場合は`dev-debug webtest`で修正する。

```text
/dev-screen-spec from-plan auth
/dev-webtest-plan auth
/dev-webtest auth
/dev-debug webtest
```

#### その他の現行command

Dev Skills以外にも、目的別のcommandを使用できます。

| カテゴリ            | 主なcommand                                                              | 用途                                                     |
| ------------------- | ------------------------------------------------------------------------ | -------------------------------------------------------- |
| DCS                 | `dcs:feature-rubber-duck`、`dcs:impact-analysis`、`dcs:bug-analysis`など | PRD作成、影響範囲・bug・performance・edge caseなどの分析 |
| utility             | `help`、`orchestrate`、`refine-plan`、`refine-execute`                   | command案内、複雑な依頼の編成、小規模変更の計画と実行    |
| error対応           | `auto-debug`、`build-fix`、`env-fix`、`flaky-fix`、`timeout-fix`         | test、build、環境、flaky test、timeoutの修正             |
| reverse engineering | `rev-tasks`、`rev-design`、`rev-specs`、`rev-requirements`               | 既存codeからtask、設計、test仕様、要件を逆生成           |

このdotfilesではTsumiki commandをRulesync経由で配布します。Claude Codeでは`/tsumiki-<name>`、Codexでは
`$tsumiki-<name>`として呼び出します。たとえばhelpは`/tsumiki-help`または`$tsumiki-help`です。詳細は
[`docs/rulesync.md`](rulesync.md)を参照してください。

#### Legacy commandについて

Kairo、個別TDD、DIRECTが必要な既存workflowでは、upstreamの`tsumiki-legacy` pluginを明示的に導入し、Claude Codeで
`/tsumiki-legacy:<command>`として実行します。たとえばKairoの要件定義は
`/tsumiki-legacy:kairo-requirements`です。現行の`tsumiki` pluginだけを導入した環境では利用できません。

新規作業でKairoの成果物や手順をそのままDev Skillsへ読み替えないでください。Dev Skillsではcontextを
`docs/dev/context.md`、planを`docs/dev/plans/<plan-name>/`で管理し、個別のTDD commandではなく`dev-impl`が
test-first実装を担当します。

## Ponytail skills

Ponytailは、YAGNI、standard library、native platform機能、既存dependencyの順に検討し、要件を満たす最小の実装を
選ぶcoding workflowです。短いcodeを目的化するのではなく、security、accessibility、trust boundaryのvalidation、
data lossを防ぐerror handlingは省略しません。

| skill             | 用途                                                                            |
| ----------------- | ------------------------------------------------------------------------------- |
| `ponytail`        | 最小の正しい実装を選ぶmode。`lite`、`full`、`ultra`の3段階を切り替えられる      |
| `ponytail-review` | 現在のdiffから過剰なabstraction、不要なdependency、再実装されたstdlibなどを探す |
| `ponytail-audit`  | repository全体を対象に、削除・単純化できる箇所を優先順位付きで報告する          |

### 使い方

通常modeは`full`です。Claude Codeでは`/ponytail`、Codexでは`$ponytail`を使い、必要に応じてlevelを指定します。

```text
/ponytail lite
このAPI clientへretryを追加してください。
```

```text
$ponytail ultra を使って、この変更を実現する最小のdiffを作ってください。
```

過剰実装だけをreviewするときは`ponytail-review`、repository全体を調べるときは`ponytail-audit`を使用します。これらは
correctness、security、performanceのreviewを置き換えないため、必要に応じて通常のcode reviewと併用してください。

```text
$ponytail-review を使って、現在のdiffから削除できるabstractionを探してください。
```

APM は3つのスキルを個別に配布します。必要なときにスキルを直接呼び出してください。
`pr-author-all-review` は一般レビューのあとに、同じ差分を `ponytail-review` で確認します。
Ponytail の起動・モード切替用の hooks は配布しません。

## `ctx-agent-history-search`

### 用途

ローカルに保存された過去のcoding-agent sessionを`ctx` CLIで検索し、以前の判断、試行、失敗理由、関連する会話を
現在の作業前に確認するskillです。Codexでは、同じrepositoryで過去の経緯が役立つ可能性があるときに自動的に使用されます。Claude Codeでは`skillOverrides`で`user-invocable-only`にしているため自動では使われません（[skill のコンテキスト管理](#skill-のコンテキスト管理)）。

### 使い方

初回だけ`ctx setup`でindexを作成します。Claude Codeでは`/ctx-agent-history-search`で呼び出します。Codexで明示する場合は
`$ctx-agent-history-search`を指定します。

```text
$ctx-agent-history-search を使って、以前database migrationに失敗したsessionとその原因を調べてください。
```

手動検索では`ctx search "query"`、詳細表示では`ctx show session <session-id>`などを使用します。setup、主要command、
local historyに含まれる秘密情報の注意点は[`docs/ctx.md`](ctx.md)を参照してください。

## `grill-me`

### 用途

計画、設計、意思決定を実行に移す前に、未決定事項や暗黙の前提を質問によって洗い出す skill です。質問を
decision tree として扱い、前提が確定した時点で回答可能になる質問を round ごとに提示します。

`grill-me` はユーザーが明示的に起動する skill です。質問処理の本体である `grilling` も APM で一緒に
インストールされます。

### 使い方

Claude Code では `/grill-me`、Codex では `$grill-me` に続けて検討対象を渡します。

```text
/grill-me
社内 API を外部パートナーへ公開する計画について、実装前に不足している判断を洗い出してください。
```

```text
$grill-me を使って、新しい CLI の配布方法を固めたいです。
```

各 round では複数の質問と推奨回答が提示されます。質問へ回答すると、その回答に依存する次の質問が提示されます。
すべての branch が解決すると interview は終了しますが、合意内容を実装へ移すのはユーザーが明示的に確認した後です。

効果的に使うため、最初の依頼には次を含めます。

- 達成したい結果と対象ユーザー
- 既に決まっていること
- 変更できない制約（期限、互換性、予算など）
- 特に不安な判断

## `diagram-design`

### 用途

architecture、flowchart、sequence、ER、timeline、swimlane、quadrant、Gantt などの図を、inline SVG/CSS を含む
self-contained HTML として生成する skill です。文章や表より図の方が理解しやすい情報に使用します。

### 初回セットアップ

最初の図を作るとき、skill は同梱の `references/style-guide.md` がデフォルトのままか確認します。デフォルトの場合は、
次のいずれかを選択します。

1. Web サイトの URL から色と font を抽出する。
2. インストール済み skill の design token を参照する。
3. ローカルの design system directory から抽出する。
4. token を手動で渡す。
5. デフォルトテーマをそのまま使う。

APM の再インストールや更新では配布先が再生成される可能性があります。ブランド設定を継続的に管理したい場合は、
upstream skill を直接編集せず、生成時に URL・design system・token を指定してください。

### 使い方

作りたい図、含める要素、要素間の関係、出力先を自然言語で依頼します。skill は依頼内容から図の種類を選択します。
明示的に指定する場合は、Claude Code では `/diagram-design`、Codex では `$diagram-design` を使用します。

```text
/diagram-design
Web、API、PostgreSQL、Redis、外部決済サービスを含む architecture diagram を作り、
docs/architecture.html に保存してください。主要な request と data flow も表示してください。
```

```text
$diagram-design を使って、OAuth authorization code flow の sequence diagram を
docs/oauth-sequence.html に作成してください。
```

出力は build step や外部画像を必要としない HTML なので、browser で直接確認できます。

```bash
open docs/architecture.html # macOS
xdg-open docs/architecture.html # Linux
```

PNG または SVG が必要な場合は、生成後に自然言語で対象ファイルと形式を指定します。

```text
docs/architecture.html の図を SVG と PNG に export してください。
```

SVG は standalone file として生成されます。PNG export には Python 版 Playwright と Chromium が必要です。
未導入の場合は、export を依頼する前に次のコマンドを実行します。

```bash
pip install playwright
playwright install chromium
```

SVG は Google Fonts を外部参照するため、font を取得しない offline viewer などでは代替 font で表示される可能性が
あります。pixel-perfect な持ち運びが必要な場合は PNG を使用してください。diagram 生成時は、要素を詰め込みすぎず、
複雑な場合は overview と detail に分割してください。

## `prompt-master`

[Prompt Master](https://github.com/nidhinjs/prompt-master) は、利用するAI toolに合わせてpromptを生成・改善するskillです。
APMでupstreamを取得し、tagが無いためlockfileのcommitでpinします。追加のAPI keyやCLIは不要です。
Claude Codeでは`skillOverrides`を`user-invocable-only`にしているため、`/prompt-master`で明示的に呼び出します。
Codexでは`$prompt-master`で呼び出せます。

```text
/prompt-master
CodexにReactアプリのログイン不具合を修正させるpromptを作ってください。
必要な情報が足りなければ質問してください。
```

## `find-skills`

### 用途

実現したい作業に利用できる既存のagent skillを検索し、候補の品質を確認して提案するskillです。「この作業に使える
skillはあるか」「エージェントへ特定分野の能力を追加したい」といった依頼で使用します。

検索結果をそのまま勧めるのではなく、install数、配布元の信頼性、GitHub starsなどを確認してから候補を提示します。
適切なskillが見つからなかった場合は、通常のエージェント機能で作業を続けるか、独自skillを作る方法を提案します。

### 使い方

Codexでは該当する依頼から自動的に選択され、`$find-skills`で明示もできます。Claude Codeでは`skillOverrides`で
`user-invocable-only`にしているため、`/find-skills`で呼び出します。どちらも探したい分野と具体的な作業を伝えます。

```text
/find-skills
Playwrightを使ったE2E testの設計と実装を支援するskillを探してください。
```

```text
$find-skills を使って、Pull Requestのreviewに利用できるskillを探してください。
```

skillは最初に[skills.sh](https://skills.sh/)のleaderboardを確認し、必要に応じてSkills CLIで検索します。

```bash
npx skills find "react performance"
npx skills find "pr review"
npx skills find testing --owner vercel-labs
```

候補が見つかると、用途、install数、配布元、install command、詳細ページが提示されます。提示されたskillをこの
dotfilesで継続管理する場合は、提案された`npx skills add`を直接実行するのではなく、upstreamを確認して
`apm/apm.yml`へcommit SHAまたはrelease tagでpinし、APMでインストールしてください。

## Impeccable（`impeccable`）

[Impeccable の公式スキル](https://github.com/pbakaus/impeccable/tree/main/plugin/skills/impeccable) は、Web 画面やコンポーネントの設計・評価・改善に使います。dotfiles では APM が公式リポジトリのスキルを Claude Code・Codex 向けに配布します。

| サブコマンド      | 用途                                                                   |
| ----------------- | ---------------------------------------------------------------------- |
| `critique <対象>` | 画面を確認し、視覚階層、余白、強調の強さなど UI/UX の改善点を出す      |
| `audit <対象>`    | アクセシビリティ、パフォーマンス、レスポンシブ表示を技術面から確認する |
| `shape <対象>`    | 実装前に、目的と利用場面を踏まえて画面や操作を設計する                 |

Claude Code では `/impeccable critique 設定画面`、Codex では `$impeccable critique 設定画面` のように呼び出します。対象にルート、画面名、コンポーネントのパスなどを添えると、確認範囲が明確になります。

`pr-uiux-review` は見た目や情報配置に変更がある場合に `critique` の評価手順を使い、観察結果をレビューにまとめます。

## `modern-web-guidance`

Modern Web Guidance は、Web UI を実装するときに、ブラウザ標準の API や CSS の実装パターンを調べるスキルです。
APM で配置した後、新しいセッションで Claude Code なら `/modern-web-guidance`、Codex なら `$modern-web-guidance` で呼び出せます。
Claude Code では既定で `name-only` にしており、スキル一覧に名前だけを表示します。
たとえば「`$modern-web-guidance` を使って、ダイアログの開閉と背景のアニメーションを実装して」と入力します。

ターミナルから直接調べる場合は Node.js 22 以上が必要です。`search` で候補の ID を探し、`retrieve` にその ID を渡します。

```bash
npx -y modern-web-guidance@latest search "animate a dialog modal backdrop"
npx -y modern-web-guidance@latest retrieve "animate-to-from-top-layer"
```

`search` で合うものが無いときは、分類の一覧から探します（1.0.4 から skill もこの順で探します）。
既存の画面に古い書き方が残っていないかは `legacy-scan` で調べ、見つかった項目ごとに `retrieve` で置き換え方を読みます。

```bash
npx -y modern-web-guidance@latest list --categories      # 分類の一覧
npx -y modern-web-guidance@latest list -c ui-components  # その分類のガイド
npx -y modern-web-guidance@latest legacy-scan src --json  # 置き換えられる古い実装を探す
```

[Modern Web Guidance の公式ドキュメント](https://developer.chrome.com/docs/modern-web-guidance)

## desloppify（コードベースの品質改善ループ）

[desloppify](https://github.com/peteromallet/desloppify) は、コードベースをスキャンして「雑な実装（slop）」を検出し、
優先度付きの修正キューを作ってエージェントに順番に直させる CLI です。

### 導入

`config/mise/config.toml` に `pypi:desloppify`（extras は `full`）を pin しています。Python 3.11 以上が必要です。

```bash
mise bootstrap dotfiles apply
mise --cd "$HOME" install pypi:desloppify
desloppify --help
```

スキャン結果などのローカル状態は各プロジェクトの `.desloppify/` に保存されます。
`config/git/gitignore`（グローバル gitignore）に追加済みなので、プロジェクトごとの設定は不要です。

### 仕組み: CLI が本体、skill は手順書

desloppify は skill ではなく CLI が本体です。CLI が検出・状態管理・キュー管理を行い、LLM の判断が必要な部分だけを
エージェントに任せます。CLI 自身は LLM の API を呼びません。

1. `scan`: 重複、未使用、結合度、命名、セキュリティ、テストカバレッジなどを機械的な検出器で調べ、結果を
   `.desloppify/` に保存します（LLM は使いません）。
2. `review`: 命名、抽象化、エラー処理、境界といった主観的な品質を評価します。`review --prepare` が評価用データを作り、
   エージェントが並列のサブエージェントで採点して、`review --import` で取り込みます。
3. `plan`: 問題を整理（triage）してクラスタ化し、優先度を並べ替えて実行キューを作ります。
4. `next`: キューの先頭の 1 件と、完了時に実行する `resolve` コマンドを返します。
5. エージェントが修正して `resolve` し、キューが空になったら再度 `scan` します。

スコアは「機械的 25% + 主観 75%」です。主観スコアはレビューするまで 0 点から始まります。`strict score` は wontfix
（直さないと決めた項目）も未解決として数えるので、「直さないことにして点を稼ぐ」ことはできません。

skill（`SKILL.md`）の中身は「`next` を実行して、その指示に従う」という手順書で、description には「ユーザーが明示的に
desloppify を求めたときだけ使う」と書かれています。普段のレビューや単発のバグ修正では発火しません。

### skill のインストール

`apm/apm.yml` で、CLI に同梱されている `SKILL.md` を `v1.0` tag に pin して配布しています。
パスの末尾が `global` で配置名が skill 名にならないため、`alias: desloppify` を付けた object 形式で書いています
（Renovate の regex manager が `ref` を読み、mise の `pypi:desloppify` と同じ PR で更新します。ただし object 形式は
`apm.lock.yaml` を再生成しないため、その PR のブランチで `mise run apm:lock-local` を実行します）。

```bash
mise bootstrap dotfiles apply
mise --cd "$HOME" run apm:install
```

`~/.claude/skills/desloppify/` と `~/.agents/skills/desloppify/` に配置されます。
`desloppify update-skill claude` でもプロジェクト直下の `.claude/skills/desloppify/SKILL.md` に同じ手順書を生成できますが、
APM で配布しているため通常は不要です。使うと同名の skill が二重になるので、どちらか一方にしてください。

### 基本の使い方

```bash
desloppify scan --path .   # コードベース全体をスキャン
desloppify next            # 実行キューから次のタスクを表示
desloppify backlog         # 優先度外の未対応項目を確認
desloppify plan            # 優先度を並べ替える
desloppify exclude <path>  # スキャン対象から外す（生成物・vendor など）
desloppify status --json   # 状態を JSON で出力
```

改善ループは次の流れです。

1. `scan` でスキャンする
2. 初回は主観レビュー（`review --prepare` → サブエージェントで採点 → `review --import`）と `plan`（triage）を行う。
   主観スコアは総合スコアの 75% を占め、レビューするまで 0 点のままです
3. `next` で次のタスクを確認する
4. コードを修正する
5. `resolve` で完了を報告する
6. キューが残っていれば 3 に戻る。空になったら 1 に戻って再スキャンする

エージェントには「desloppify の `next` を見て、キューが空になるまで直して」のように依頼します。

### 注意点

- 複数プロジェクトを含むリポジトリでは、プロジェクトごとに個別にスキャンします。
- サブエージェントによるレビューは 3〜5 個ずつの波に分けて実行します。20 個以上を同時に起動すると、クォータ切れで
  空の結果になります。
- 専用ブランチ（`desloppify/code-health` など）で作業し、main に直接コミットしません。
- CI で実行する場合は `--profile ci` と `--no-badge` を付けます。
- 修正は大量になりやすいので、1 タスクごとにコミットして差分を小さく保ちます。

## PR レビュースキルの組み合わせ例

```text
/pr-brief 123                          # 解説資料
/pr-brief 123 -be                      # 解説資料と動作確認
/pr-brief 123 --no-code-structure-review            # コード解説の章を省く
/pr-code-structure-review 123          # 読み解きにくいコードの書き方の理由を解説
/pr-code-structure-review src/a.ts:13-38 # 範囲を指定して解説
/pr-behavior-review 123                       # 動作確認だけ
/pr-reviewer-all-review 123                     # レビューと条件が揃えば動作確認
/pr-reviewer-all-review 123 -br                 # 解説資料も作る
/pr-reviewer-all-review 123 -c                  # crit で確認
/pr-reviewer-all-review 123 -br -c              # 解説資料と crit
/pr-reviewer-all-review 123 -br -c -nb          # 実環境の操作を省略
/pr-reviewer-all-review 123 -s                  # レビュースキルと crit・brief・behavior を開始前に選ぶ
/pr-reviewer-all-review stack 7                 # stack 7 の PR 全体の差分をまとめてレビューし、指摘を各 PR へ投稿
/pr-reviewer-all-review 123 -ns                 # 123 が stack に入っていても 123 だけをレビュー
/ticket-catchup-review 123 124 <Slack リンク>  # PR と経緯に追いつくための HTML を plan/ に作る
/ticket-all-review <チケット URL>               # 要望の統合レビュー。既存の振る舞いが前提ならキャッチアップも作る
```

T3 Code では、`delegate` skill で PR ごとの子スレッドや、自由文の依頼を子スレッドに任せると、1 つのスレッドから複数の作業を回せる
（[T3 Code の delegate_task の節](t3-code.md#1-つのスレッドから-pr-ごとに子スレッドへ任せるdelegate_task)）。

```text
/delegate pr-reviewer-all-review 123 124        # PR ごとの worktree の子スレッドでレビュー
/delegate pr-reviewer-all-review -ns 123 124    # stack の 123・124 をまとめて 1 つの子スレッドでレビュー
/delegate pr-author-all-review 125              # 自分の PR の対応を子スレッドに任せる
/delegate 〇〇の分岐を削除してコミットして      # 自由文の依頼を 1 つの子スレッドに任せる
/delegate-list                                  # 直近 7 日に任せた子スレッドを日付・依頼・状態・PR の表で一覧表示
/host ~/dotfiles で mise bootstrap dotfiles apply して   # sandbox からホストの T3 に作業を依頼
```

## understand-mode

Claude Code の回答、コード、PR、未コミット差分をブラウザのホワイトボードで読み、気になる箇所を選んで付箋ごとに質問できます。Node.js 18 以上が必要です。PR を指定する場合は `gh` を使います。

1. 直前の回答には `/understand`、未コミット差分には `/understand diff`、PR には `/understand #123のPR` を実行します。
2. ホワイトボードで気になる箇所を選び、付箋の中で追加質問します。付箋の会話はメインの Claude Code セッションから分岐します。
3. 「理解を終える」で本筋に返す付箋を選び、返信案を確認して「メインに送って閉じる」を押します。Claude Code に戻って「終わった」と伝えると、まとめた内容がメインの会話に反映されます。
