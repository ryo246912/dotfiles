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

既定は公開スキルのみです。非公開グループを使う端末では、端末側の環境設定に次を設定します。

```bash
export DOTFILES_PRIVATE_SKILL_GROUPS=private,work3
mise run skills:sync
```

`private` のみ、`work3` のみも指定できます。未指定グループにはアクセスしません。非公開スキルの取得には GitHub の read 権限がある `GITHUB_TOKEN`、`GH_TOKEN` または `gh auth` が必要です。トークンを manifest や lockfile に書きません。
初期状態の非公開グループは空です。設定ファイル内のコメントに取得元の例を用意しています。スキルを追加してリリースしたら `sources` にその取得元を追加して lockfile を生成します。空のグループには lockfile は生成されません。

同期処理は次の順序で動きます。

1. `config/rulesync/skill-sources/<group>/rulesync.jsonc` と `rulesync.lock` を作業領域にコピーする。
2. `rulesync install --frozen` で固定版を取得する。
3. スキル名の重複を検出し、通常の Rulesync 入力へ組み立てて Claude / Codex 用に生成する。レビュー済みの自作ソースに限り、この処理で `argument-hint` や Codex の invocation policy を保持する。
4. 配置先との衝突を全件確認してから配置し、所有ファイルと内容のハッシュを記録する。

取得・生成物は `${XDG_DATA_HOME:-$HOME/.local/share}/dotfiles-skills`、所有情報は `${XDG_STATE_HOME:-$HOME/.local/state}/dotfiles-skills` に置きます。どちらも本人のみアクセスできるディレクトリです。非公開本文を dotfiles の追跡ファイルへ書きません。
manifest、lockfile、Rulesync の版、同期スクリプトが同じでキャッシュが健全なら再取得しません。配置先の欠落はキャッシュから復旧します。
所有ファイルが手編集されていれば、配置を変更せずエラーで止まります。エラーに出たファイルの変更を正本へ反映するか退避してから再実行してください。追加した `config.md` などの非所有ファイルは保持します。
グループを選択から外すと、そのグループで同期していた変更のないファイルだけを削除します。再取得用のローカルキャッシュは残ります。

## 個人設定を選んで編集する

`mise run skills:config` で個人ファイルを選び、`VISUAL`、`EDITOR`、未設定なら `vi` で開きます。`fzf` がある環境では検索でき、なければ番号で選択します。設定例から新規作成する候補も同じ一覧に表示します。作成するファイルは本人のみ読み書き可能で、既存ファイルは上書きしません。

```bash
mise run skills:config -- --local
mise run skills:config -- --sbx <sandbox名>
mise run skills:config -- --local --list
mise run skills:config -- --local --editor 'code --wait'
```

引数なしでは、`sbx` が利用できる場合にローカルかsandboxを先に選びます。`--list` は既定でローカルの候補パスだけをJSON表示し、内容は出力しません。`--sbx <sandbox名> --list` でsandbox内の一覧を取得できます。

Claudeは `CLAUDE_CONFIG_DIR/skills`（未設定時 `~/.claude/skills`）、Codexは `~/.agents/skills` が対象です。同期の所有情報にある配布ファイルは編集候補から除きます。所有情報のないスキルでは、`config.md`、統合レビューの環境別Markdown、`pr-behavior-review/lessons/` に限定します。`SKILL.md`、example、キャッシュ、ファイル・子ディレクトリのsymlinkは編集対象外です。`*.example.md`・`*.md.example` は、対応する個人設定が存在しない場合だけ作成元として表示します。

個人設定は各配置先で保持し、Claude・Codex・sandbox間のコピーや同期は行いません。sandboxでは `sbx exec` によりagentユーザーで実行し、その環境のエディタを使います。読み取り専用の共有スキルは編集できません。タスクからマウント設定を変えたり、sandboxを再作成したりはしません。

## 更新

1. 正本を編集し、スキルリポジトリで `mise run generate` を実行する。
2. ソースと生成物を commit し、新しいタグを push する。
3. dotfiles の対象 manifest のタグを変更する。個別に選ぶ場合は `skills: ["name", ...]` にする。
4. 必要な非公開グループを選択した状態で `mise run skills:update` を実行する。
5. manifest / lockfile の差分を確認して commit し、`mise run skills:sync` で配置する。

公開側は Git transport で取得し、ファイルごとの GitHub API 呼び出しや認証を必要としません。
通常の sync では依存を更新しません。更新操作も配置先には書き込みません。
manifest / lockfile のリポジトリ名・スキル名・コミットは公開メタデータです。本文だけでなく名前も非公開にする場合は、この取得設定自体を非公開側へ移す設計が必要です。

## Claude.ai / Codex Cloud

各スキルリポジトリの `.claude-plugin/marketplace.json` を GitHub から登録できます。ZIP を通常の配布手段にはしません。

| サービス        | 登録方法                                                          | 選ぶ plugin                   |
| --------------- | ----------------------------------------------------------------- | ----------------------------- |
| Claude.ai       | Plugins → Add marketplace → Add from repository                   | `<group>-claude` で終わるもの |
| Codex / ChatGPT | 管理者の Plugins → Import marketplace で GitHub repo とタグを指定 | `<group>-codex` で終わるもの  |

非公開側は `private` と `work3` が別 plugin です。空のグループは公開一覧に出ず、スキル追加後の生成で掲載されます。
GitHub の read 権限に加え、サービス側のプラン・管理権限・workspace の利用対象設定が必要です。Claude の組織用 GitHub 同期は private / internal リポジトリが対象で、public の個人用登録とは異なります。
クラウドの同期は dotfiles の lockfile と独立しています。各サービスの同期対象・版・アクセス設定を確認してください。同じグループの両 plugin を同じサービスへ入れると重複します。

ローカルの USB、Mac、T3、Agent-Reach、MCP 接続は登録だけでは追加されません。各スキルの前提条件を確認し、対象環境で実行できるものを有効にします。サービスの UI での登録と実行確認は利用するアカウントで行います。

- [Claude の plugin 登録](https://support.claude.com/en/articles/13837440-use-plugins-in-claude)
- [Codex の marketplace import](https://learn.chatgpt.com/docs/enterprise/plugin-management)

## 検証

`mise run lint:skills` はネットワークを使い、公開スキルの固定版を一時ディレクトリへ取得・生成して配置を確認します。非公開グループは対象外です。CI で個別に実行し、ローカルの `lint:all` には含めません。
