# rtk

[rtk](https://github.com/rtk-ai/rtk)（Rust Token Killer）は、`git`、`ls`、test runner、lintなどのコマンド出力を、AI agentのcontextへ入る前に圧縮するCLI proxyです。Claude CodeのPreToolUse hookでBashコマンドを`rtk <コマンド>`へ書き換え、要点（変更file、失敗したtest、errorなど）だけを返します。

codeburn（[`codeburn.md`](codeburn.md)）やAgentsView（[`agentsview.md`](agentsview.md)）が「どこでtokenを使ったか」を分析するのに対し、rtkは**Bash出力のtokenを実際に減らす**側のツールです。

## 導入

`config/mise/config.toml`で`aqua:rtk-ai/rtk`としてversionをpinしています。

```bash
mise install
rtk --version
```

hookは`PreToolUse`の`Bash` matcherで登録しています。ソースはrulesyncのglobal source（`config/rulesync/.rulesync/hooks.json`の`claudecode.hooks.preToolUse`）で、`mise run rulesync:generate`で`~/.claude/settings.json`（＝`claude/settings.json`）へ生成されます。生成後の形は次のとおりです。

```json
{
  "matcher": "Bash",
  "hooks": [
    {
      "type": "command",
      "command": "if command -v rtk >/dev/null 2>&1; then rtk hook claude; fi",
      "timeout": 5
    }
  ]
}
```

- `rtk init -g`は使いません。`~/.claude/settings.json`や`~/.claude/CLAUDE.md`を直接書き換えるため、このrepoの管理と衝突します。hookを変えるときは`config/rulesync/.rulesync/hooks.json`を編集して`mise run rulesync:generate`します（[`rulesync.md`](rulesync.md)）。
- `command -v rtk`で囲んでいるのは、rtkが入っていない環境（devcontainerなど、同じsettings.jsonを共有する場所）でBashのたびにhook errorを出さないためです。
- この書き方だとrtkは自分のhookを検出できず、`rtk gain`や`rtk discover`の先頭に`No hook installed — run rtk init -g`という警告が出ます（`rtk init --show`も「not found」と表示します）。書き換えは正しく動いているので、下の「設定file」にある`suppress_hook_warning = true`で警告を止めます。
- hookは書き換え後のコマンドを返すだけで、permissionの判定は変えません。
- telemetryは既定で無効です（`rtk telemetry status`で確認できます）。

### 同期後のhook登録確認

警告の抑制はhook登録の成功を保証しません。rulesyncの同期に失敗した場合はそのエラーを解消し、同期後に、Claude Codeが読む設定にBash用のRTK hookがあることと、`rtk`が実行可能なことを確認します。

```bash
command -v rtk &&
jq -e 'any(.hooks.PreToolUse[]?;
  .matcher == "Bash" and any(.hooks[]?;
    .type == "command" and (.command | contains("rtk hook claude"))))' \
  "$HOME/.claude/settings.json"
```

`command -v`が成功し、`jq`が`true`を出して終了コード0になれば登録済みです。`false`や非0終了なら、`config/rulesync/.rulesync/hooks.json`と同期結果を確認してください。`rtk init --show`は上記のguard付きhookを検出できないため、この確認の代わりにはなりません。

登録確認後はClaude Codeを再起動し、新しいセッションで`git status`を実行して`rtk gain`の利用回数が増えることを確認します。登録確認だけでは、Claude Codeによる実際の呼び出しまで保証しません。

## 何が変わるか

Claude CodeがBashで次のようなコマンドを実行すると、hookが自動で書き換えます。

| Claude Codeが実行したコマンド | 実際に実行されるコマンド | 出力の変化                          |
| ----------------------------- | ------------------------ | ----------------------------------- |
| `git status`                  | `rtk git status`         | branchと変更fileだけの短い形式      |
| `git log -n 3`                | `rtk git log -n 3`       | 1commit数行に要約し、長い本文は省略 |
| `ls -la`                      | `rtk ls -la`             | 一覧を圧縮                          |
| `cat README.md`               | `rtk read README.md`     | 不要部分を除いて読む                |
| `cargo test`、`pytest`など    | `rtk cargo test`など     | 失敗したtestとerrorだけ             |

Read、Grep、GlobなどClaude Code組み込みのtoolはBashを通らないため、書き換えの対象外です。

省略された出力が必要になった場合、rtkの出力に表示されるhashで元の出力を取り出せます（既定で30日、最大200件をlocalに保存）。

```bash
rtk recall --list          # 保存されている出力の一覧
rtk recall <hash>          # 省略された部分を表示
rtk recall <hash> --full   # 元の出力をすべて表示
```

## 効果を見る

```bash
# 削減したtoken数の合計とコマンド別の内訳
rtk gain

# 日別／週別／月別、ASCIIグラフ、履歴
rtk gain --daily
rtk gain --weekly
rtk gain --graph
rtk gain --history

# 現在のprojectだけ
rtk gain --project

# 圧縮に失敗して素の出力へfallbackしたコマンド
rtk gain --failures

# JSON／CSVで出す
rtk gain --format json
```

`rtk gain --quota --tier 20x`（`pro`／`5x`／`20x`）で、subscription planの月間枠に対してどれくらい節約できたかの目安も出せます。

## まだ削れるコマンドを探す

`rtk discover`は過去のClaude Code session log（`~/.claude/projects/`）を読み、rtkを通さずに実行された大きな出力のBashコマンドを洗い出します。session logは書き換えません。

```bash
rtk discover               # 現在のprojectの直近30日
rtk discover --all         # 全project
rtk discover --since 7     # 直近7日
rtk session                # 直近sessionごとのrtk利用率と出力量
```

`TOP UNHANDLED COMMANDS`に出るのは、rtkに専用filterがないコマンドです。頻度が高いものは、Claude Code側の指示（CLAUDE.mdやskill）で`--quiet`や`| tail`を使わせるか、codeburnの`optimize`の指摘とあわせて対策します。

## 書き換えを止める

1回だけ素の出力が欲しい場合は、コマンドの先頭に`RTK_DISABLED=1`を付けます。hookがそのコマンドを書き換えなくなります。

```bash
RTK_DISABLED=1 git log -n 3
```

特定のコマンドを常に書き換えの対象外にする場合は、rtkの設定fileに`exclude_commands`を書きます（次の「設定file」を参照）。

完全に止める場合は、`config/rulesync/.rulesync/hooks.json`から上記のhookを削除して`mise run rulesync:generate`します。

## 設定file

設定fileの場所はOSで異なります。`rtk config`の先頭に出る`Config:`のpathが、実際に読まれるfileです。

| OS    | path                                            |
| ----- | ----------------------------------------------- |
| macOS | `~/Library/Application Support/rtk/config.toml` |
| Linux | `~/.config/rtk/config.toml`                     |

このdotfilesでは`config/rtk/config.toml`を元ファイルとして管理し、`mise bootstrap dotfiles apply`で配置します。macOSでは`mise.mac.toml`で`~/Library/Application Support/rtk/config.toml`にもリンクします。rulesync管理のhookがrtkの自動検出に引っかからないため、`suppress_hook_warning = true`を設定済みです。変更するときは配置先ではなくrepoの`config/rtk/config.toml`を編集してください。

```toml
[hooks]
# 上記の「No hook installed」警告を出さない
suppress_hook_warning = true
# 常に書き換えない（素の出力を返す）コマンド
exclude_commands = ["git diff"]
```

環境変数`RTK_SUPPRESS_HOOK_WARNING=1`でも同じ効果があります。devcontainerではホストのRTK設定fileをmountしないため、`config/devcontainer/devcontainer.json`の`remoteEnv`にこの変数を設定しています。設定変更後は既存コンテナへ再接続し、新しいターミナルでClaude Codeを起動してください。`remoteEnv`は接続ツールとその子プロセスに渡されるため、コンテナの再作成は不要です（[Dev Container仕様](https://containers.dev/implementors/json_reference/#general-devcontainerjson-properties)）。現在の設定は`rtk config`で確認できます。

### 管理済みリンクの更新・復旧

管理元を`rtk/config.toml`から`config/rtk/config.toml`へ移したため、旧版を適用済みの環境では再applyが必要です。`AI_AGENT`の設定などでLefthookの自動applyが省略された場合や、applyが中断された場合、checkoutを更新しただけでは旧パスへのリンクが切れたままになります。

次の操作はworktreeではなく`~/dotfiles`で、適用したい版をcheckoutし、`git status --short`が空の状態で行います。applyの前提条件とhookの副作用は、下の「既存の設定fileからの移行（初回のみ）」の手順4を参照してください。

まず`readlink "$HOME/.config/rtk/config.toml"`で、リンク先がこのcheckoutの旧`rtk/config.toml`であることを確認します。macOSでは`readlink "$HOME/Library/Application Support/rtk/config.toml"`でも確認します。リンク切れでも`readlink`は参照先を表示できます。実ファイルや別のcheckoutへのリンクがある場合は、強制適用する前に下の移行手順で独自設定を取り込んでください。

管理済みリンクであることを確認したら、RTKだけを再配置します。Linuxでは次を実行します。

```bash
cd ~/dotfiles &&
mise bootstrap dotfiles diff "~/.config/rtk/config.toml" &&
mise bootstrap dotfiles apply --force --yes "~/.config/rtk/config.toml" &&
readlink "$HOME/.config/rtk/config.toml" &&
test -f "$HOME/.config/rtk/config.toml" &&
rtk config
```

macOSでは両方のリンクを更新・確認します。既存の`MISE_ENV`を保持し、未設定または空の場合だけ`mac`を使います。環境値には`mac`を含めてください。

```bash
cd ~/dotfiles &&
MISE_ENV="${MISE_ENV:-mac}" mise bootstrap dotfiles diff "~/.config/rtk/config.toml" "~/Library/Application Support/rtk/config.toml" &&
MISE_ENV="${MISE_ENV:-mac}" mise bootstrap dotfiles apply --force --yes "~/.config/rtk/config.toml" "~/Library/Application Support/rtk/config.toml" &&
readlink "$HOME/.config/rtk/config.toml" &&
readlink "$HOME/Library/Application Support/rtk/config.toml" &&
test -f "$HOME/.config/rtk/config.toml" &&
test -f "$HOME/Library/Application Support/rtk/config.toml" &&
rtk config
```

両OSともリンク先が`~/dotfiles/config/rtk/config.toml`となり、`test -f`が終了コード0になることを確認します。`rtk config`の`Config:`が上のOS別の配置先を示し、`suppress_hook_warning = true`であることも確認してください。hookが失敗した場合はエラーを解消し、リンクの配置結果とAPM/rulesyncの同期結果をそれぞれ確認します。

旧版へ戻す場合も、`~/dotfiles`で戻したい版をcheckoutしてから、上と同じOS別のdiff・apply・確認を行います。その場合のリンク先は`~/dotfiles/rtk/config.toml`です。checkoutだけで戻すと、新パスへのリンクが切れたままになるため、旧版の定義で再applyしてください。

### 既存の設定fileからの移行（初回のみ）

以前に`rtk config --create`や手動で設定fileを作った環境では、通常のapplyは既存の実ファイルと衝突して停止します。次の操作はworktreeではなく`~/dotfiles`で行ってください。

1. 既存fileとrepoの`config/rtk/config.toml`の差分を確認します（`diff`の終了コード1は差分ありを示します）。Linuxでは次を実行します。

   ```bash
   cd ~/dotfiles
   diff -u config/rtk/config.toml "$HOME/.config/rtk/config.toml"
   ```

   macOSでは`diff -u config/rtk/config.toml "$HOME/Library/Application Support/rtk/config.toml"`で確認します。macOSでも`~/.config/rtk/config.toml`に既存fileがある場合は、そちらも比較してください。

2. 既存fileだけにある`exclude_commands`など、残したい設定をrepoの`config/rtk/config.toml`へ取り込みます。`suppress_hook_warning = true`は維持してください。**内容の統合前に`--force`を使うと、既存の独自設定が失われます。**
3. 取り込んだ設定はコミットし、別作業の変更はコミットまたは退避します。`git status --short`の出力が空であることを確認し、未コミット変更がある間はapplyしないでください。取り込んだ設定も退避した場合は、移行前に復元・コミットしてください。
4. applyはRTKのtargetを指定しても`post-dotfiles` hookを実行します。hookはツールを導入・更新し、導入済みのAPM/rulesyncがあればuser-scopeの同期も行うため、ネットワーク接続とGitHub認証が必要です。先に`gh auth status`で確認し、未認証なら`gh auth login --scopes project`を実行してください。miseのglobal設定・タスクの配置を含む[初期セットアップ](setup.md)が完了した環境で実行します。Linuxでも`rulesync:sync`は共通の`config/mise/tasks/dev.toml`に定義されています。
5. 差分を確認してから、RTKのtargetだけを指定してリンクへ置き換えます。Linuxでは次を実行します。

   ```bash
   mise bootstrap dotfiles diff &&
   mise bootstrap dotfiles apply --force --yes "~/.config/rtk/config.toml"
   ```

   macOSでは既存の`MISE_ENV`に`mac`が含まれることを確認し、未設定または空の場合だけ`mac`を使って両方のtargetを一度に適用します。

   ```bash
   MISE_ENV="${MISE_ENV:-mac}" mise bootstrap dotfiles diff &&
   MISE_ENV="${MISE_ENV:-mac}" mise bootstrap dotfiles apply --force --yes "~/.config/rtk/config.toml" "~/Library/Application Support/rtk/config.toml"
   ```

targetは宣言したキーと完全一致で指定します。`"~/.config"`だけではRTKのentryは対象になりません。移行後は通常の`mise bootstrap dotfiles apply`で更新でき、`--force`は不要です。
