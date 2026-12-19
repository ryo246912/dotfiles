# 自作スキルの管理

| 対象          | 正本                                                                                       | 公開範囲            |
| ------------- | ------------------------------------------------------------------------------------------ | ------------------- |
| 汎用スキル    | [skills](https://github.com/ryo246912/skills) の `skills/<name>/SKILL.md`                  | public              |
| 個人用スキル  | [skills-private](https://github.com/ryo246912/skills-private) の `private/<name>/SKILL.md` | private             |
| 業務用スキル  | 同じリポジトリの `work3/<name>/SKILL.md`                                                   | private             |
| dotfiles 専用 | `.rulesync/skills/`                                                                        | dotfiles の公開範囲 |

`private/` と `work3/` は用途別の分類です。同じリポジトリの閲覧者は両方を読めます。閲覧権限を分ける必要があればリポジトリも分けます。
添付スクリプトや資料もスキルと同じディレクトリに置き、配置済みの `~/.claude/skills`・`~/.agents/skills` を正本として編集しません。
APM は引き続きサードパーティのスキルと tsumiki の commands を管理します。rules、hooks、permissions は dotfiles に残します。

## インストール

通常 checkout の `~/dotfiles` で実行します。bootstrap の `rulesync:sync` からも実行されます。

```bash
mise run skills:sync
```

`mise.toml` の `[bootstrap.repos]` に両リポジトリのURLと固定コミットSHAを宣言します。配置先は `~/Programming/private/skills` と `~/Programming/private/skills-private` です。親ディレクトリの `~/Programming/private` は既存の `~/Programming/work3` の隣です。このホスト側の配置と、後述のスキルリポジトリ内のグループは別です。非公開リポジトリを読めるGit認証が必要です（例: `gh auth setup-git`）。認証情報は設定に書きません。

1. `mise bootstrap repos apply --yes` で `[bootstrap.repos]` の全checkout（追加の `agent-lessons` を含む）を固定SHAで用意します。どれかのcheckoutに変更があると、強制上書きせず `skills:sync` 全体が停止します。
2. `tasks/skills.toml` の `--input-roots`（Rulesyncの `inputRoots`）と `config/rulesync/skills.json` の設定から `rulesync generate --global` で `~/.claude/skills`・`~/.agents/skills` に生成します。

公開側はリポジトリ直下、非公開側では用途別の `private/` と `work3/` が並列し、`.rulesync/private`・`.rulesync/work3` を入力にします。非公開側の各 `skills` は正本の `private/`・`work3/` への相対symlinkで、入力用コピーは不要です。後の入力に同名スキルがあればRulesyncの標準動作で上書きされるため、グループ間では名前を重複させないでください。

通常入力なのでツール固有frontmatterを保持します。固定SHAの更新時にソースと設定をレビューしてください。独自のキャッシュ、lockfile、所有ファイル台帳は持ちません。

`delete: false` により、配置先へ追加した `config.md` や教訓ファイルを保持します。配布元に存在する同名ファイルは上書きされるため、`SKILL.md` などの変更はソースリポジトリで行います。ソースから削除したスキルは配置先に残るため、個人設定を確認して手動で削除します。個人ファイルはcheckoutではなく配置先で編集します。checkout内のignore済みファイルもRulesyncの入力になり得るため、置かないでください。

## 個人設定を選んで編集する

ホストで `mise run skills:config` を実行し、個人ファイルを選び、`VISUAL`、`EDITOR`、未設定なら `vi` で開きます。`fzf` がある環境では検索でき、なければ番号で選択します。設定例から新規作成する候補も同じ一覧に表示します。作成するファイルは本人のみ読み書き可能で、既存ファイルは上書きしません。

```bash
mise run skills:config
mise run skills:config -- --list
mise run skills:config -- --editor 'code --wait'
```

ホストのClaude・Codexの個人ファイルをまとめて一覧に表示します。`--list` は候補の環境名・パス・作成元をJSON表示し、内容は出力しません。

Claudeは `~/.claude/skills`、Codexは `~/.agents/skills` が対象です。`config.md`、統合レビューの環境別Markdown、`pr-behavior-review/lessons/` を候補にします。`SKILL.md`、example、キャッシュ、ファイル・子ディレクトリのsymlinkは編集対象外です。対象の `*.example.md`・`*.md.example` は、対応する個人設定が存在しない場合だけ作成元として表示します。

個人設定はホストの各配置先で編集します。sbxではホストのスキル共有を利用する前提です。このタスクはホストの編集だけを担当し、sandboxへの接続・コピー・同期は行いません。

## 更新

1. 正本を編集し、スキルリポジトリで `mise run generate` を実行する。
2. ソースと生成物をcommit・pushする。
3. dotfiles の `mise.toml` の対象リポジトリの `ref` を、そのコミットの完全なSHAへ変更する。
4. 設定差分をレビュー・commitし、`mise run skills:sync` を実行する。

ブランチの新しいコミットを自動追従しません。`skills:update` や独自lockfileの更新操作は不要です。公開dotfilesにはリポジトリURLとSHAが載りますが、非公開スキル本文・個別のスキル名は含めません。

## Claude.ai / Codex Cloud

各スキルリポジトリの `.claude-plugin/marketplace.json` を GitHub から登録できます。ZIP を通常の配布手段にはしません。

| サービス        | 登録方法                                                          | 選ぶ plugin                   |
| --------------- | ----------------------------------------------------------------- | ----------------------------- |
| Claude.ai       | Plugins → Add marketplace → Add from repository                   | `<group>-claude` で終わるもの |
| Codex / ChatGPT | 管理者の Plugins → Import marketplace で GitHub repo とタグを指定 | `<group>-codex` で終わるもの  |

非公開側は `private` と `work3` が別 plugin です。空のグループは公開一覧に出ず、スキル追加後の生成で掲載されます。
GitHub の read 権限に加え、サービス側のプラン・管理権限・workspace の利用対象設定が必要です。Claude の組織用 GitHub 同期は private / internal リポジトリが対象で、public の個人用登録とは異なります。
クラウドの同期は dotfiles の固定SHA と独立しています。各サービスの同期対象・版・アクセス設定を確認してください。同じグループの両 plugin を同じサービスへ入れると重複します。

ローカルの USB、Mac、T3、Agent-Reach、MCP 接続は登録だけでは追加されません。各スキルの前提条件を確認し、対象環境で実行できるものを有効にします。サービスの UI での登録と実行確認は利用するアカウントで行います。

- [Claude の plugin 登録](https://support.claude.com/en/articles/13837440-use-plugins-in-claude)
- [Codex の marketplace import](https://learn.chatgpt.com/docs/enterprise/plugin-management)

## 検証

`mise run lint:skills` はネットワークを使い、公開スキルの固定版を一時ディレクトリへ取得・生成して配置を確認します。非公開グループは対象外です。CI で個別に実行し、ローカルの `lint:all` には含めません。
