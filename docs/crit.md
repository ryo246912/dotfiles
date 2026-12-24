# crit

[crit](https://github.com/tomasz-tomczyk/crit) は、プラン・diff・フロントエンドをブラウザ上でレビューし、
コメントをそのままエージェントへフィードバックできる CLI ツールです。
**AIエージェントは devcontainer 内で実行する前提**で統合しています（devcontainer 定義は
`config/devcontainer/` を参照）。
Docker Sandboxes (`sbx`) で動かす場合は `appPort` の代わりに
`sbx ports <sandbox> --publish 7842` でレビュー UI を公開し、割り当てられた host port は
`sbx ports <sandbox>` で確認します（host port を固定すると sandbox を複数起動したときに衝突する。
`sbx-agent` は起動時にこの公開と host port の記録まで自動で行う。
[docs/docker-sandboxes.md](./docker-sandboxes.md) 参照）。

## 構成

| 項目         | 設定                                                                               | 場所                                                        |
| ------------ | ---------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| バイナリ     | `github:tomasz-tomczyk/crit` を mise で導入（host も同じ version）                 | `config/devcontainer/mise.toml` / `config/mise/config.toml` |
| バインド先   | `CRIT_HOST=0.0.0.0` / `CRIT_PORT=7842`（コンテナ内は固定）                         | `config/devcontainer/devcontainer.json` (`remoteEnv`)       |
| 非認証許可   | `CRIT_ALLOW_UNAUTHENTICATED_NETWORK=1`                                             | `config/devcontainer/devcontainer.json` (`remoteEnv`)       |
| ポート公開   | `appPort: 127.0.0.1::7842` でホストへ publish（host port は自動採番）              | `config/devcontainer/devcontainer.json`                     |
| 自動起動抑止 | `CRIT_NO_UPDATE_CHECK=1`                                                           | `config/devcontainer/devcontainer.json`                     |
| 動作設定     | `${XDG_CONFIG_HOME:-~/.config}/crit/config.json` を生成（`no_open` / `agent_cmd`） | `config/devcontainer/scripts/post-create.sh`                |
| ポート記録   | 割り当てられた host port を `~/.crit-host-port` に記録                             | `config/devcontainer/scripts/post-start.sh`                 |

`${XDG_CONFIG_HOME:-~/.config}/crit/config.json` の内容（既存ファイルは保持し、`~/.crit/` がある場合は `~/.crit.config.json` に生成）:

```json
{
  "no_open": true,
  "agent_cmd": "claude --dangerously-skip-permissions -p"
}
```

- `no_open` … コンテナ内にはブラウザが無いため自動オープンを無効化（UIはホスト側で開く）
- `agent_cmd` … コメントの「Send to agent」で、コンテナ内の `claude` に権限スキップで処理を委譲

## v0.25.0 の保存先と操作変更

v0.25.0 は XDG に対応し、新規インストールでは設定を
`${XDG_CONFIG_HOME:-~/.config}/crit/config.json`、レビュー・セッションを
`${XDG_STATE_HOME:-~/.local/state}/crit/` に保存します。既存の `~/.crit.config.json` や
`~/.crit/` があれば従来の保存先を継続します。XDG 側に対象のファイル・ディレクトリが存在すると、
その項目は XDG 側が優先されます。プロジェクトの `.crit/` は変わりません。

このリポジトリの devcontainer / sbx は、新しいコンテナで設定を XDG 側の
`${XDG_CONFIG_HOME:-~/.config}/crit/config.json` に生成します。`~/.crit` も作らないので、
レビュー・セッションも `${XDG_STATE_HOME:-~/.local/state}/crit/` に保存されます。
既存の設定ファイルは保持します。XDG の設定ファイルが無く `~/.crit/` がある場合は、
`~/.crit.config.json` を生成し、crit と同じ保存先を選びます。
ここでの XDG 表記は絶対パスを指定した場合です。未設定・空・相対パスは既定の保存先を使います。

ラッパーが `--wait` 用に記録する状態は `${XDG_STATE_HOME:-~/.local/state}/crit-wrapper/detach-client` に
置きます。crit は `~/.crit` が存在すると従来の保存先を使うインストールとみなすため、crit 本体の保存先の外に
分けています。指定先が symlink や `..` の解決後に `~/.crit` 配下となる場合は、
既定の `~/.local/state/crit-wrapper/` を使います。既定先も `~/.crit` 配下なら保存せずエラーにします。
`~/.crit-host-port` は従来どおり使います。

- Finish Review は既定でプロンプトをクリップボードへコピーしなくなりました。待機中の agent への返却は
  継続するので、`--detach` / `--wait` のレビュー往復はそのまま使えます。手動コピーは終了ダイアログの
  Copy、常時コピーは Settings → Display → Copy prompt on finish を使います。
- `crit comment` は追加したコメントの ID を出力します。コメントカードのリンクボタンで
  `#c_...` 付き URL をコピーでき、コメント本文の `[関連指摘](#c_...)` でも相互参照できます。
  story では対象コメントの章まで開きます。
- テキスト選択時のツールバーからコメントや固定テンプレートを追加できます。
  Settings → Selection toolbar で位置の変更・無効化が可能です。
- `crit preview` は HTML を別 origin の sandbox に隔離します。プレビュー HTML から crit の API に
  アクセスする作りには依存しないでください。
- ポート範囲を指定できるようになりましたが、この構成はコンテナの `7842` を公開するため固定のままです。
  host port の競合は既存の Docker 自動採番で回避します。

公式情報: [v0.25.0](https://github.com/tomasz-tomczyk/crit/releases/tag/v0.25.0)、
[保存先の選択ロジック](https://github.com/tomasz-tomczyk/crit/blob/v0.25.0/internal/userdirs/userdirs.go)

### v0.25.1 の補足

保存済みレビューを列挙・整理するコマンドは、選択中の state root に加えて、存在する XDG・legacy・
既定の `~/.local/state/crit` も読みます。hook と shell の `XDG_STATE_HOME` が違う場合や、
移行途中で保存先が混在した場合も、レビューを見失いにくくなりました。新しい書き込み先の優先順位は従来どおりです。
また、rebase 後の範囲コメントの引き継ぎと、古いファイル内容への行コメントを拒否する判定が修正されています。

公式情報: [v0.25.1](https://github.com/tomasz-tomczyk/crit/releases/tag/v0.25.1)、
[StateDirs](https://github.com/tomasz-tomczyk/crit/blob/v0.25.1/internal/userdirs/userdirs.go)

## 使い方

コンテナ内でエージェント（または自分）が crit を起動します。

```bash
crit            # git の変更を自動検出してレビュー
crit plan.md    # 特定ファイルをレビュー
crit resume     # 保存済みレビュー（~/.local/state/crit/reviews または ~/.crit/reviews）を選んで再開
```

1. 上のコマンドで crit を起動します。
2. `~/.crit-host-port` に記録された番号で、ホストのブラウザから `http://localhost:<port>` を開きます。
3. コメントを送り、エージェントの修正を確認します。

コンテナ内の待受は `0.0.0.0:7842`、ホスト側の公開ポートは Docker が自動採番します。

crit は認証機能を持たないため、非 loopback の `CRIT_HOST` を指定すると、明示的な許可がない限り起動を
拒否します。この構成では `CRIT_ALLOW_UNAUTHENTICATED_NETWORK=1` を設定して確認を省略していますが、
Docker がコンテナのポートをホストの `127.0.0.1` にだけ publish するため、LAN やインターネットへは
公開されません。`appPort` を変更する場合は、ホスト側の bind address を `0.0.0.0` にしないでください。

> [!IMPORTANT]
> ポート公開には **`appPort` を使う**。`forwardPorts` は VS Code 拡張専用で、`multi-worktree` の
> `devcontainer up`（devcontainer CLI）では解釈されず publish されない（これが当初ホストから
> 開けなかった原因）。

## ポートの自動採番と記録

複数 devcontainer の衝突を避けるため、`appPort` は `127.0.0.1::7842` として自動採番します。
ポートは `postCreateCommand`・`postStartCommand` より前に確定するため、コンテナ内から選べません。
`post-start.sh` は起動ごとに次を行います。

1. コンテナの `$HOSTNAME`（Docker のデフォルトで short container ID と一致）を使い、
   `mac-host` へ SSH して `docker port "$HOSTNAME" 7842/tcp` を実行し、割り当てられた host port を取得
2. 取得できたら `~/.crit-host-port` に書き込む

`multi-worktree` に限らず、この base template (`config/devcontainer/devcontainer.json`) から
起動する devcontainer であればどの経路（devcontainer CLI 直接、VS Code など）でも同じ仕組みが働く。
devcontainer 外（`mac-host` に SSH できない環境）では静かにスキップされる。

ホストのブラウザで実際に開ける URL の relay は、`crit` ラッパー（後述）が `~/.crit-host-port` を
読んで `crit UI (host): http://localhost:<port>` を追加出力することで行う（crit が出力するのは
コンテナ内固定の `7842` であり、ホストから実際に開ける port とは異なるため）。

## `/crit` skill（APM で upstream 依存として配布）

crit@crit プラグインが提供する 2 つの skill を、**APM の外部依存として upstream から取得**しています。
`apm/apm.yml` の `dependencies.apm` に `tomasz-tomczyk/crit/integrations/claude-code/skills/{crit,crit-cli}`
をコミット SHA 付きで宣言しており、`mise bootstrap` → `mise run apm:install`（= `apm install -g`）で各エージェント
向けに配置されます（`docs/apm.md` 参照）。skill 本文はこのリポジトリに vendor せず、pristine な upstream を使います。

| skill      | 役割                                                               | 配布先                       |
| ---------- | ------------------------------------------------------------------ | ---------------------------- |
| `crit`     | レビューループ（起動 → レビュー → 反映）を自動化する `/crit`       | `~/.claude/skills/crit/`     |
| `crit-cli` | `crit comment` / `share` / `pull` / `push` など CLI のリファレンス | `~/.claude/skills/crit-cli/` |

配置された skill は devcontainer の `~/.claude` マウント経由でコンテナ内のエージェントからも利用できます。

> [!NOTE]
> このリポジトリ固有の devcontainer グルー（host port の URL 差し替え・再レビュー通知）は skill 本文には
> 埋め込まず、`crit` ラッパー（次節）へ分離しています。そのため skill は pristine な upstream をそのまま
> 依存として使えます。

## `crit` ラッパー（devcontainer グルー）

- **host URL の relay**: `~/.crit-host-port` があれば `crit UI (host): http://localhost:<port>` を
  crit 本体の出力とは別に 1 行追加する（crit の出力自体は改変しない）。
- **再レビュー待ち通知**: 既に crit daemon が `:7842` で待ち受けている状態でレビューを起動した
  （＝再レビューラウンド）場合に、`mac-host` へ SSH して `macos-notify-cli` で「再レビュー待ちです」を通知。
  `comments` / `share` / `comment` 等のサブコマンド呼び出しでは通知しない。
- **切り離した起動（`--detach`）**: `crit --detach pr 123` のように先頭に付けると、`setsid nohup` でエージェントとは別の
  セッションにレビューを起動し、起動ログと `crit log: <path>` を出してすぐ戻る。
  T3 Code ではターンごとにエージェントのプロセスが終わり、`run_in_background` で起動した crit とそのデーモンも一緒に
  止まるため、ホストのブラウザで UI を開けなくなる。切り離せばターンをまたいでもデーモンが残る。
  止めるときは `crit stop`。
  sandbox ではラッパーを template に焼き込むので、`--detach` / `--wait` 対応前の template で作った sandbox では使えない。
  `mise run sandbox:build-template` で template を再ビルドし、sandbox を作り直す（`mise run sandbox:recreate`）。
  作り直すと sandbox 内だけのデータは消えるので、事前に退避する。`sandbox:recreate` は作成時の起動引数が記録された sandbox だけを
  作り直すので、記録が無い sandbox は元の起動コマンドに `--new` を付けて一度作り直す（[docs/docker-sandboxes.md](./docker-sandboxes.md)）。
- **Finish Review を待つ（`--wait`）**: `--detach` で最後に起動したクライアントが終わるまで待ち、そのログを出して、
  クライアントの終了コードで終わる。クライアントが終了コードを残さずに止まった（kill された）場合は 1 で終わる。
  エージェントはこれを `run_in_background` で待ち、T3 Code ではタスク ID を `t3_background_wait` に渡して、
  Finish Review で起こされる。`--wait` は止まってもクライアントとデーモンに影響しないので、ターンが切れたら実行し直せばよい。

## GitHub PRとreview commentを同期する

`crit pull` / `crit push`でGitHub PRとlocal review fileを同期できます。
どちらも内部でGitHub CLI (`gh`)を使います。最初にdevcontainer内で認証状態と対象PRを確認してください。

```bash
gh auth status
gh pr view --json number,url,headRefName,baseRefName
```

`gh auth status`が失敗する場合は`gh auth login`で認証します。現在branchに対応するPRを`gh pr view`で検出できれば、
以降のcommand（`crit pull` / `crit push` / `crit pr`）ではPR番号を省略できます。検出できない場合や別PRを扱う場合は、
`crit pull 123`のように番号かPRのURLを明示します。

### `pull`: GitHubの指摘をlocal reviewへ取り込む

```bash
crit pull            # current branchからPR番号を自動検出
crit pull 123        # PR #123を明示
```

`pull`はGitHub上のinline review commentをactiveなcrit review fileへmergeします。同じcommentを再度pullしても、
author・line・bodyにより重複を除外します。取り込んだ後に`crit`を起動すると、GitHubの指摘をlocal UIで確認できます。

```bash
crit pull
crit                 # browserでGitHubの指摘を確認し、replyや追加commentを作成
```

AI agentへ任せる場合は、`/crit`または`$crit`を使ってreviewを開始し、取り込んだ未解決commentへの対応を依頼します。
agentが修正した後はround-to-round diffを確認し、必要ならlocal threadへreplyを追加します。

### `push`: local commentをGitHubへ投稿する

`push`はlocal review fileの未解決comment / replyをGitHub PR reviewとして投稿します。誤投稿を避けるため、必ず最初に
`--dry-run`で投稿対象とPR番号を確認します。

```bash
crit push --dry-run          # current branchのPRへ何を投稿するか表示
crit push --dry-run 123      # PR #123を明示
crit push                    # default event: comment
crit push 123                # PR #123へ投稿
```

v0.25.0 では `--commit <sha>` でレビュー対象のコミットを固定できます。コメント対象の差分を
確認するときに、対象 PR の head と手元の HEAD が一致することを確認し、その SHA を記録してください。
自分で修正を commit・push した場合は、新しい差分を確認して SHA を記録し直し、コメントの位置も
そのコミットに合わせて確認し直してください。同じ round 内でも、修正前の SHA は使い回しません。
投稿までに PR が更新されても、コメントや承認が未確認の新しいコミットに付くのを防ぎます。

```bash
if ! pr_head=$(gh pr view 123 --json headRefOid --jq .headRefOid) ||
  ! reviewed_commit=$(git rev-parse HEAD) ||
  [ "$pr_head" != "$reviewed_commit" ]; then
  printf 'PR head の取得または local HEAD との一致確認に失敗しました\n' >&2
  exit 1
fi
# この SHA の差分に対してレビュー・コメントを作成する
# 自分の修正を commit・push したら、上の取得・一致確認と差分・コメント確認をやり直す
# コメント対象と同じ SHA で確認と投稿を行う
crit push 123 --commit "$reviewed_commit" --dry-run
crit push 123 --commit "$reviewed_commit"
```

`--commit` は対象コミットの固定だけを行います。後述の draft 非対応や、reply・編集・削除を含む
投稿内容の確認は引き続き必要です。

review全体のmessageを付ける場合は`--message`（短縮形`-m`）、review outcomeを指定する場合は`--event`を使います。

```bash
crit push -m "Round 2の確認結果です"
crit push --event approve -m "指摘への対応を確認しました"
crit push --event request-changes -m "未対応の指摘があります"
```

`--event`は次の3種類です。

| value             | GitHub上の結果                     | message  |
| ----------------- | ---------------------------------- | -------- |
| `comment`         | 通常のPR review comment（default） | 任意     |
| `approve`         | PRをApprove                        | 任意     |
| `request-changes` | Request changes                    | **必須** |

> [!CAUTION]
> `crit push`はremoteへ書き込む操作です。AI agentに実行させる場合も、少なくとも運用開始時は`--dry-run`の結果をuserが
> 確認してから本番の`push`を許可してください。対象PR・file・line・comment bodyが意図どおりかを確認します。

### `--viewed`: Viewedのチェックを同期する

`--viewed`を付けると、通常のcommentの同期に加えて、fileのViewedのチェックもGitHub PRと同期します（GitHubのみ）。
`crit push --viewed`はpending commentを投稿してからViewedのチェックを付けるため、Viewedのチェックだけを同期するoptionではありません。
新規commentの投稿が失敗しても、既存commentの編集・削除など他の同期が1件でも成功すればViewedのチェックは付くため、出力の件数でcommentがすべて投稿されたかを確認してください。

```bash
crit pull --viewed        # GitHubでViewedにしたfileをlocal reviewへ取り込む
crit push --viewed --dry-run
crit push --viewed        # commentを投稿し、localでViewedにしたfileをGitHub PRでもViewedにする
```

Viewedのチェックはreview fileに保存されるため、critを再起動しても残ります。チェックを付けた後に内容が変わったfileはpushされません。

### 推奨するPR review loop

```text
1. PR branchへcheckoutし、`gh pr view`で対象PRを確認
2. `crit pull`でGitHubのreview commentをlocalへimport
3. `/crit`でagentが指摘を読み、修正
4. browserでround-to-round diffを再reviewし、replyまたは追加commentを作成
5. `crit push --dry-run`で投稿内容を確認
6. `crit push`でGitHubへreply / commentを投稿
7. 必要なら再度`crit pull`し、追加のremote feedbackを取り込んで繰り返す
8. 全指摘を確認したら`crit push --event approve -m "..."`（自分のPRを自分でapproveできない点に注意）
```

`pull`と`push`の向きを混同しないよう、**GitHub → localがpull、local → GitHubがpush**と覚えます。`pull`はcodeを
`git pull`するcommandではなく、review commentをcritのlocal review fileへ取り込むcommandです。

### よくある問題

| 症状                      | 確認すること                                                                                   |
| ------------------------- | ---------------------------------------------------------------------------------------------- |
| PRを自動検出できない      | `gh pr view`を実行できるbranchか確認する。難しければPR番号を明示する                           |
| `gh`の認証error           | devcontainer内で`gh auth status`を確認し、必要なら`gh auth login`する                          |
| pull後にcommentが見えない | 対象repository / branch / active review sessionが同じか`crit status`で確認してから`crit`を開く |
| push先や内容が不安        | `crit push --dry-run [PR番号]`を実行し、投稿先とpostable commentを確認する                     |
| `request-changes`が失敗   | `--message`を必ず指定する                                                                      |
| 自分のPRをapproveできない | GitHubの制約。別reviewerにapproveを依頼する                                                    |

複数のcrit reviewがある場合は`crit status`で現在のreview fileを確認します。default以外の保存先を同期する場合は、同じ
`--output <directory>`（短縮形`-o`）をpullとpushの両方へ指定します。たとえば`crit pull -o .crit 123`で取り込んだ後は、
`crit push -o .crit --dry-run 123`で同じreview fileの投稿内容を確認します。同じdirectory・branchに複数のsessionが
ある場合、`pull` / `push`は推測せずに失敗するので、`crit status`で確認したIDを`--session <id>`で指定します。

> [!NOTE]
> crit はGitLab MR sync（v0.18.4で追加）にも対応しています。GitLab運用を始める場合は、
> `glab auth status`、`crit pull --forge gitlab`、`crit push --forge gitlab --dry-run`を検証してから利用してください。

## 他人のPRをcritでreviewする（壁打ち → 選んだ指摘を投稿）

前節の「推奨するPR review loop」は**自分のPR**についた指摘をagentに直させる流れです。ここでは**reviewerとして**
他人のPRを読む流れを扱います。PRへcheckoutし、agentが裏取りした指摘候補をcritのUIに並べ、UI上で壁打ちしてから、
通常は選んだ指摘を**未submit（PENDING）のdraft review**として投稿し、GitHubの画面からsubmitできます。
公開指示に `submit` を使うと（`submit` 単独や開始時の `--submit` も含む）、投稿する No が決まり次第、追加の文面確認を挟まず公開します。既定の種別はCommentです。

この流れは`pr-crit` skill（[skills リポジトリの skills/pr-crit/SKILL.md](https://github.com/ryo246912/skills/blob/v1.1.2/skills/pr-crit/SKILL.md)、rulesyncでglobal配布）にまとめています。
agentに`/pr-crit 123`（Codexでは`$pr-crit 123`）のように頼むと、以下を順に進めます。指摘の区分（must / should / imo /
nit / Q）、本PRとの関係（◯ / △ / ☓）、投稿コメントやsubmit本文の書式は、critを使わない`pr-reviewer-all-review` skillと共通です。

### 手順

```bash
# 1. PRの情報を集めてcheckout（agentがcodeを読み、testを実行して根拠を確かめるため）
gh pr view 123 --json number,title,author,body,headRefOid,files
gh pr checkout 123
git rev-parse HEAD   # headRefOidと一致すること（critのcomment行番号は手元のfileの行番号）

# 2. agentが指摘候補を裏取りし、必要に応じてpr-behavior-reviewのHTMLレポートを作る

# 3. PRの差分（merge-base..head、GitHubと同じ範囲）をcritで開き、指摘候補をline commentとして並べる
crit --detach pr 123   # devcontainer・sandbox内。ラッパーが無いホストでは crit pr 123 をバックグラウンドで起動
crit --wait            # ラッパーがある場合だけ。バックグラウンドで待つ（T3 Codeではt3_background_waitに渡す）
# 本文1行目は「**以下、AIでの返信**」、2行目は「No.1 [should] 一言」
crit comment --json --file comments.json --author 'Claude Code'

# 4. UIで各指摘にreplyして壁打ち → Finish Review → agentが起こされてreplyで回答
#    → 手順3と同じ方法で再度crit pr 123を開き直して待つ … を繰り返す

# 5. 投稿するNoを決めたら、pr-reviewer-all-review skillのscriptでreviewを作る（通常はPENDING）
python3 <skills>/pr-reviewer-all-review/scripts/post_draft_review.py --repo owner/name --pr 123 --input draft.json --dry-run
python3 <skills>/pr-reviewer-all-review/scripts/post_draft_review.py --repo owner/name --pr 123 --input draft.json

# 6. 投稿とcrit側の後処理を終えたら、ブランチを戻す前にdaemonを止める
crit stop
```

公開を指定された場合は、入力JSONにレビュー全体の本文を `body` として追加し、検査と投稿の両方のコマンドに `--submit` を付けます。
詳細は共通手順の[公開指定がある場合](https://github.com/ryo246912/skills/blob/main/skills/pr-reviewer-all-review/references/draft-review.md#公開指定がある場合)を参照してください。

壁打ちは**Finish Reviewの往復**で行います。Finish Reviewを押すと、`crit --wait`で待っていたagentが起こされ、
未resolveのcommentとreplyを読み、各threadへreplyしてから手順3と同じ方法で次のラウンドを開き直します。何往復でもできます。
待っている途中でスレッドにメッセージを送るなどしてターンが切れた場合は、Finish Reviewの後にスレッドで「Finishしました」と
伝えると、agentがcommentを読むところから再開します。

devcontainerの`agent_cmd`による**Send now**も使えますが、補助に留めます。Send nowで呼ばれるのは
`claude --dangerously-skip-permissions -p`の別processで、会話の調査結果や指摘の表を知りません。また、critが渡す指示は
「commentに対応し、必要ならcodeを編集する」なので、PRのcodeを手元で書き換えることがあります。使うときはcommentに
「codeは変更せず回答だけ」と書きます。

### PR stackをまとめてレビューする

stackに入っているPRを`/pr-crit 12`のように1つ渡すと、PRごとにcritを開かず、そのstackのopenなPRすべての差分（一番下のPRの
merge-baseから一番上のPRのheadまで）を1つのcritで開きます。`/pr-crit stack 7`のようにstack番号でも指定できます。
PRの境界で途中まで作られた処理も、stack全体で成り立つかを見て指摘できます。渡したPRだけを見たいときは`--no-stack`を付けます。
`pr-reviewer-all-review`も同じ判定をし、critを使わない場合もstack全体をまとめてレビューします。

```bash
python3 <skills>/pr-reviewer-all-review/scripts/stack_review.py range --prs 12 > stack.json
gh pr checkout <一番上のPR>
git rev-parse HEAD   # stack.jsonのheadと一致すること
crit --range <stack.jsonのrange>

# 投稿時に、各指摘の行をgit blameでその行を足したPRへ振り分け、そのPRのheadの行番号に直す
python3 <skills>/pr-reviewer-all-review/scripts/stack_review.py map --range-file stack.json --input targets.json
```

振り分けた結果からPRごとに入力JSONを作り、`post_draft_review.py`でPRごとにreviewを作ります。stackで変わっていない行だけに
付けた指摘と、振り分け先のPRのheadで同じ行が見つからない指摘は自動で振り分けず、agentが内容に関係するPRを選んでdiffの
外の指摘として扱います。手順のソースは`pr-reviewer-all-review`の`references/stack.md`です。

### pr-reviewer-all-reviewとの共通化

指摘の区分・本PRとの関係・投稿書式・submit本文例は、critを使わない`pr-reviewer-all-review` skillと共通です。重複を避けるため、
共通部分は`pr-reviewer-all-review`の`references/`（`pr-info.md` / `findings.md` / `draft-review.md`）に置き、
両方のskillがそこを読みます。`pr-crit`にはcrit固有の手順だけを書いています。投稿scriptも`pr-reviewer-all-review`の
`scripts/post_draft_review.py`を使うため、2つのskillは一緒に配布しておきます。

### 投稿に`crit push`を使わない理由

`crit push`は投稿のたびにreviewを**submitまで**行い（`--event`の既定は`comment`）、PENDINGのdraftを作るoptionがありません。
また、指摘番号ごとに投稿対象を選ぶoptionは無く、review fileの状態で決まります。
v0.25.0 の layer scope（`crit pr`）では、`--commit` を指定すると固定 SHA を基準に stale を判定します。
固定 SHA で作成した comment は、その後 PR の head が進んでも投稿対象に残ります。

| review fileの状態                                   | `crit push`                                                                                                    |
| --------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| 未resolve・`github_id`なしのline comment            | **投稿される**（1つのPR reviewのinline commentとして）                                                         |
| resolve済みのline comment                           | 投稿されない                                                                                                   |
| review-level comment（file / line指定なし）         | 投稿されない（local only）                                                                                     |
| GitHub由来 / 投稿済みthreadへの`github_id`なしreply | **resolve状態に関係なく投稿される**                                                                            |
| 投稿済みcommentの本文をlocalで編集                  | 次のpushでGitHub側も編集される                                                                                 |
| layer scopeで判定基準のheadと一致しない古いcomment  | 投稿されず、staleとしてexport markdownへ退避される（`--commit`指定時は固定SHA、未指定時は現在のPR headが基準） |

さらに`crit push --dry-run`は新規line commentだけを表示し、reply・編集・削除は表示しません。壁打ちのreplyや
agentが付けた候補がそのまま投稿されやすいため、`pr-crit`ではcritを「調査と壁打ちの場」に限定し、投稿は
`post_draft_review.py`で選んだ指摘だけを投稿します。明示指定があれば公開し、通常はdraftを作ります。

自分のPRのthreadへ返信するなど、`crit push`を直接使う場合は上の表に注意し、必ず`--dry-run`に加えてreview fileも確認します。

```bash
review_file=$(crit status --json | jq -r '.review_file')
jq -r '
  def preview:
    split("\n")
    | if .[0] == "**以下、AIでの返信**" then
        (.[1:] | map(select(test("\\S"))) | first // "")
      else .[0] end;
  (.files // {} | to_entries[] | .key as $p | .value.comments[]? |
    ( select((.resolved | not) and .github_id == null and .dom_anchor == null)
      | "NEW-COMMENT  \($p):\(.start_line)-\(.end_line) [\(.id)] replies=\(.replies // [] | length) \(.body | preview)" ),
    ( select(.github_id != null) | .id as $root | .replies[]? | select(.github_id == null)
      | "NEW-REPLY    \($p) [\($root)] \(.body | preview)" )),
  (.review_comments[]? | select(.resolved | not) | "LOCAL-ONLY   (review) [\(.id)] \(.body | preview)")
' "$review_file"
```

- `NEW-COMMENT`: 新しく投稿されるline comment。壁打ちのreplyが付いている場合、投稿後の次のpushでreplyまで投稿される
- `NEW-REPLY`: 既存のGitHub threadへ投稿されるreply。意図しないものはUIから削除する
- `LOCAL-ONLY`: 投稿されないreview-level comment

## difit・crit・Plannotator比較レポート

調査日: 2026-08-11

比較表は調査日時点のupstream release（difit 5.0.11、crit 0.18.4、Plannotator 0.26.8）を対象にしています。
調査日時点でこのrepositoryがpinしていたcritはv0.18.2のため、version差がある機能は本文で区別します。

### 結論

このrepositoryの主用途には、**critを第一候補として継続利用する**のが最も適しています。

理由は、次の必須・希望条件を3つとも最も直接的に満たすためです。

1. local diffへline / range commentを付けられる
2. review終了後に同じAI agentがfeedbackを読み、修正後の差分を再reviewするloopを公式integrationが提供する
3. GitHub PR / GitLab MRのcommentをpullし、local comment・reply・review outcomeをpushできる

**Plannotatorは第二候補**です。local diff / remote PR・MR、agentへのfeedback返却、platformへのinline review投稿を満たし、
PR discussion、checks、stacked PR、複数VCS、組み込みAI reviewなど、review UIとしては最も高機能です。一方、既存threadへの
reply・同期を中心に運用する場合は、`pull` / `push`を明示するcritの方が機能境界と運用手順が分かりやすいです。

**difitは軽量なdiff viewerが欲しい場合の第三候補**です。local diff reviewとagentへのfeedback返却はできますが、GitHub連携は
PR patchと未解決inline threadのimportまでです。localで付けたcommentをPRへ投稿したり、既存threadへreplyしたりする機能は
確認できませんでした。今回の希望条件ではcrit / Plannotatorより不足があります。

### 評価条件

| 優先度 | 条件                | 判定基準                                                                               |
| ------ | ------------------- | -------------------------------------------------------------------------------------- |
| 必須   | local diff review   | 未commit / staged / branch差分をbrowserで表示し、code lineまたはrangeへcommentできる   |
| 必須   | agent feedback loop | clipboardへの手動copyなしでfeedbackをagentへ返し、修正後に再reviewできる               |
| 希望   | GitHub PR連携       | PRのdiff・既存commentを取得でき、local reviewのcomment・reply・outcomeをGitHubへ返せる |
| 加点   | review支援          | plan / frontend、round間diff、AI review、複数VCS、共有、privacy、container運用など     |

### 比較サマリー

| 項目                     | difit 5.0.11                                     | crit 0.18.4                                    | Plannotator 0.26.8                                                            |
| ------------------------ | ------------------------------------------------ | ---------------------------------------------- | ----------------------------------------------------------------------------- |
| local Git diff           | **○** working / staged / commit / branch / stdin | **○** 自動検出、line / range comment           | **○** uncommitted / staged / unstaged / commit / base branch                  |
| codeへのinline review    | **○** single line / range                        | **○** single line / range                      | **○** selection annotation / suggestion                                       |
| clipboard不要のagent返却 | **○** 終了時stdout + `difit` skill               | **○** `/crit` integrationのreview loop         | **○** 終了時stdout + agent skill / hook                                       |
| 修正後の再review         | **△** 再起動して新しいroundを開く                | **◎** round-to-round diff、通知、file watch    | **○** 再実行可能。planはversion historyあり                                   |
| GitHub PR diff取得       | **○** `--pr`                                     | **○** `crit pr` / remote review                | **○** PR URL、PR切替、Layer / Full stack                                      |
| 既存PR comment取得       | **△** 未解決inline threadのみ                    | **◎** reply / edit / delete / resolutionを同期 | **◎** full discussion / inline thread / checksを取得                          |
| GitHubへreview投稿       | **×** 確認できず                                 | **◎** comment、reply、approve、request changes | **○** inline / general review、approve                                        |
| 既存threadへのreply      | **×** 確認できず                                 | **◎** bidirectional sync                       | **△** 既存discussion取得は可能。既存threadへのreply APIは公式文書で確認できず |
| GitLab MR                | **×** 確認できず                                 | **◎** GitLab.com / self-managed                | **○** MR取得・review投稿                                                      |
| plan / Markdown          | **×** diffとしてのMarkdown表示のみ               | **○** plan / Markdown review                   | **◎** plan hook、文書・agent message annotation                               |
| running Web app review   | **×**                                            | **◎** proxy + DOM element feedback             | **△** HTML artifact review（running app proxyは確認できず）                   |
| 組み込みAI review        | **△** agentが`--comment`を生成                   | **△** agentのprogrammatic comment              | **◎** Ask AI、AI review、Guided Review                                        |
| 対応VCS                  | Git                                              | Git / jj / Sapling、GitHub / GitLab            | Git / jj / GitButler / Perforce、GitHub / GitLab                              |
| team共有                 | **×** 確認できず                                 | **○** share URL / organization / self-host     | **○** encrypted link、Workspaces（OSS link共有はdeprecated方向）              |
| 導入の軽さ               | **◎** npm / npx + skill                          | **○** single binary + integration              | **△** installerがbinary / hook / skillを設定                                  |

記号は、この調査で確認できた公式README・公式document・release sourceに基づく相対評価です。`△`は一部対応または
追加運用が必要、`×`は現行の公式情報で機能を確認できなかったことを表し、「実装が絶対に存在しない」という意味ではありません。

### 1. difit

#### 条件への適合

- `difit .`、`staged`、`working`、commit / branch比較、stdin patchに対応します。
- diffのsingle line / rangeへcommentでき、agent向けskillはforeground processの終了を待ちます。review commentが返れば
  同じconversationで修正を継続できるため、`Copy Prompt`は必須ではありません。
- `difit --pr <URL>`は`gh pr diff --patch`でPR diffを取得し、未解決inline review threadを起動時commentとしてimportします。
- `--comment`によりagent側の指摘や説明をUIへ事前投入できます。

#### 弱点

- GitHub連携は**read / import中心**です。local commentをGitHub reviewとして投稿するCLI、既存threadへのreply、approve / request
  changesは公式READMEとCLI optionから確認できませんでした。
- commentはbrowser localStorageへ保存されます。複数環境・複数reviewerで同期する用途には追加の仕組みが必要です。
- round-to-round専用UIは確認できず、agentが修正後にcommandを再実行してreviewを開き直す運用になります。

#### 向くケース

- installとUIが軽いGitHub風local diff viewerを使いたい
- GitHubへ書き戻す必要がなく、人間からagentへの単純なfeedback loopだけでよい
- 任意のunified diffをstdinでreviewしたい

公式情報: [README](https://github.com/yoshiko-pg/difit/blob/main/README.md)、
[`difit` skill](https://github.com/yoshiko-pg/difit/blob/main/skills/difit/SKILL.md)、
[v5.0.11](https://github.com/yoshiko-pg/difit/releases/tag/v5.0.11)

### 2. crit

#### 条件への適合

- local Git changeを自動検出し、single line / range commentを付けられます。
- 公式integrationの`/crit`は起動、human review待機、feedbackへの対応、再reviewをloopします。
- 修正後はround-to-round diffをsplit / unified viewで確認できます。
- `crit pull`はGitHub PR / GitLab MRのcommentを取得し、reply、edit、delete、discussion resolutionを重複なしで同期します。
- `crit push`はinline comment / replyに加え、summary、approve、request changesをremoteへ投稿できます。`--dry-run`で事前確認も可能です。

#### プラスアルファ

- plan / Markdown、static HTML、running Web applicationを同じCLIでreviewできます。
- running appではcookie fileやChrome DevTools Protocolを使ったsession cookie転送にも対応します。
- agentが`crit comment`でprogrammatic commentを追加できます。
- 実験的な「Send now」はcommentを設定済みagentへ即時送信し、replyをUIへ戻します。file watchによりagentの編集もUIへ反映します。
- async share、organization visibility、self-host可能なshare server、story mode、review round通知があります。
- GitHubだけでなくGitLab.com / self-managed GitLabにも対応します。

#### 注意点

- 「Send now」の`agent_cmd`へ強い権限を与える構成は便利ですが、実行可能範囲とrepositoryの信頼性を確認する必要があります。
- Web app proxyはoriginが変わるため、認証画面ではcookie転送設定が必要になる場合があります。
- 機能が多いため、diff表示だけが目的ならdifitより設定・運用項目は増えます。

#### 向くケース

- 今回の条件を1つのtoolで最も確実に満たしたい
- GitHub / GitLabのreview threadをlocalと双方向同期したい
- codeだけでなくplanやrunning Web appも同じfeedback loopでreviewしたい

公式情報: [README](https://github.com/tomasz-tomczyk/crit/blob/main/README.md)、
[GitHub PR / GitLab MR sync](https://github.com/tomasz-tomczyk/crit/blob/main/README.md#github-pr-and-gitlab-mr-sync)、
[v0.18.4](https://github.com/tomasz-tomczyk/crit/releases/tag/v0.18.4)

### 3. Plannotator

#### 条件への適合

- local Git diffはall changes、uncommitted、staged、unstaged、last commit、base branch比較を切り替えられます。
- diff selectionへcomment、delete、quick label、looks good、code suggestionを付け、`Send Feedback`でagentへ返せます。
- Codexでは`plannotator review`のstdoutをskillが待つ方式です。plan reviewはexperimentalな`Stop` hookからfeedbackを返し、
  version historyと差分を保ったまま同じturnでplanを修正できます。
- GitHub PR / GitLab MRはauthenticated CLIでdiff、metadata、checks、description、full discussion、inline threadを取得します。
- review先をagent sessionとplatformから選べ、GitHub / GitLabへinline / general reviewまたはapproveを投稿できます。

#### プラスアルファ

- PR Overviewでdescription、checks、discussionをまとめて確認し、bot、resolved / outdated、author、textでfilterできます。
- stacked PR / MRをLayerとFull stackで切り替えられます。platformへの投稿は正しくanchorできるLayerだけに制限されます。
- Ask AI、複数agentによるAI review、変更を章立てするGuided ReviewをUI内から実行できます。
- Git、GitButler、jj、Perforceを扱えます。Git status / Tree / Commits view、stage / unstage、base fetchも備えます。
- plan、spec、Markdown、agentのlast message、HTML artifact、URLをannotationできます。
- local dataはdefaultでlocalに残り、network機能が送信する内容もdocument化されています。

#### 注意点

- 既存GitHub / GitLab discussionの取得と新しいplatform reviewの投稿は確認できましたが、critのように「既存threadへのreply、edit、
  delete、resolutionをpull / pushする」と明記された同期commandは確認できませんでした。既存thread中心の運用では事前検証が必要です。
- installerはhook、skill、agent別設定まで扱います。多agent対応は強みですが、binary単体のdifit / critより導入範囲が広くなります。
- OSSのlink sharingは互換機能として残る一方、team共有の主方向はhosted Workspacesへ移っています。
- UI起動時のGitHub release checkには現時点でopt-outがありません。

#### 向くケース

- local diffだけでなくPR全体のdiscussion・checks・stackを1画面で理解したい
- UI組み込みAI review、Guided Review、複数VCSを重視する
- plan review hookも含む包括的なhuman-in-the-loop環境が欲しい

公式情報: [README](https://github.com/backnotprop/plannotator/blob/main/README.md)、
[Code Review documentation](https://github.com/backnotprop/plannotator/blob/main/apps/marketing/src/content/docs/commands/code-review.md)、
[Codex integration](https://github.com/backnotprop/plannotator/blob/main/apps/codex/README.md)、
[v0.26.8](https://github.com/backnotprop/plannotator/releases/tag/v0.26.8)

### 推奨する運用

#### 推奨: critを主review loopにする

```text
agentが実装
  → /crit でlocal diff review開始
  → userがline / range commentを付けてFinish Review
  → 起動元agentがfeedbackを検証・修正
  → critのround-to-round diffで再review
  → 指摘がなくなるまで繰り返す
```

GitHub PR作成後は次を追加します。

```bash
crit pull          # GitHub上のreview threadをlocal sessionへ取り込む
crit push --dry-run
crit push          # local reply / comment / review outcomeをGitHubへ返す
```

remoteへの投稿はagentに無条件で任せず、最初は`--dry-run`結果を確認する運用を推奨します。

#### Plannotatorを再評価する条件

次をcritより重視するようになったら、Plannotatorを小規模repositoryで並行評価する価値があります。

- PR description、checks、全discussion、stacked PRを含むreview cockpit
- Guided Reviewや複数providerのAI review
- GitButler / Perforceを含む複数VCS
- automatic plan review hook

その評価では、GitHub上の既存inline threadに対するreply / resolveが期待どおりのthreadへ紐づくかを最優先で検証します。

#### difitを残す条件

stdin patchの確認や、GitHub書き戻しを必要としない一時的なlocal diff reviewでは、difitの軽さが有利です。ただし今回の
主workflowをdifitへ置き換える理由は薄く、critの補助toolとしても用途が重複します。tool数を減らしたい場合は導入を見送ります。

### 最終判断

| 順位 | tool            | 判断                                                                                             |
| ---- | --------------- | ------------------------------------------------------------------------------------------------ |
| 1    | **crit**        | 採用継続。必須条件とGitHub双方向連携を最も明確に満たし、既存devcontainer integrationも利用できる |
| 2    | **Plannotator** | 高機能な比較候補。PR cockpit・AI review・複数VCSが必要になった時に試験導入する                   |
| 3    | **difit**       | 軽量viewerとしては良いが、GitHubへのwrite-back不足のため今回の主workflowには採用しない           |

したがって、前回案のようにdifitをcritと並ぶ常設review loopとして追加するのではなく、**現状はcritへ一本化**し、
Plannotatorは上記の再評価条件が生じた時に検証する方針を推奨します。
