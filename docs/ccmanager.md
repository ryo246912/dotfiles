# ccmanager

[ccmanager](https://github.com/kbwo/ccmanager) は Git worktree ごとに AI エージェントのセッションを管理する TUI です。
設定は `config/ccmanager/config.json` にあります。

## 起動する

zabrze の snippet で起動します。

| trigger | 用途                                                                                              |
| ------- | ------------------------------------------------------------------------------------------------- |
| `ccm`   | ホストで起動                                                                                      |
| `ccmc`  | devcontainer で起動（リポジトリの root で実行。詳細は [`docs/devcontainer.md`](devcontainer.md)） |
| `ccmcm` | multi-worktree の task root を横断管理（`--multi-project`。どこからでも起動できる）               |

`selectPresetOnStart` を有効にしているため、セッション作成時に preset（Claude account1 / account2 / Work3 / Work3-2、Codex、Copilot）を選びます。

multi-worktree との組み合わせは [`docs/multi-worktree.md`](multi-worktree.md) の「ccmanager との統合」を参照してください。

## 設定の変更を反映する

`config/ccmanager/config.json` を編集して `mise bootstrap dotfiles apply` したあとは、起動中の ccmanager を再起動しなくても
メニューの Configuration（multi-project では `C`、単一 project では `C` Global Configuration）から
**Reload Config from Disk** を選ぶと読み直せます。別の ccmanager から変更した設定も同じ操作で取り込めます。

## 設定を編集・検証する

ccmanager は不正な JSON や未知のキーを黙って無視するため、設定ミスが「機能が効かない」ようにしか見えません。

- `config.json` の `$schema` に upstream の JSON Schema を指定しているので、エディタで補完と検証が効きます
  （upstream の `main` を参照するため、新しいキーは CLI の更新より先に入ることがあります）
- AI エージェントには公式の `ccmanager-config` skill（`apm/apm.yml` で配布）を使わせます。preset・status hook・
  worktree hook・auto approval などの設定例と validator を同梱しており、変更後に次のコマンドで検証します

  ```bash
  node ~/.claude/skills/ccmanager-config/scripts/validate-ccmanager-config.mjs config/ccmanager/config.json
  ```

## worktree の作成と再起動

- リポジトリの root に `.worktreeinclude` があると、ccmanager が作る worktree へ該当する gitignored ファイルをコピーします。
  `lefthook-worktree-include`（post-checkout）と同じ規約で、既にあるファイルは上書きしないため二重にコピーされても問題ありません
- 終了時に開いていたセッションは `~/.config/ccmanager/sessions.json` に記録され、次回起動時に Restore で同じ preset を起動し直せます
  （会話や画面の内容は戻りません）

## 同じ worktree で複数セッションを立ち上げる

メニューで worktree を Enter で選ぶと、その worktree で動いているセッションがあれば最初の1つにアタッチします。
同じ worktree に追加でセッションを立てるときは Session Actions を使います。

1. 起動済みセッションの**セッション行**にカーソルを合わせる
2. `Space` で Session Actions を開く
3. `S`（New session in same directory）を押す
4. preset 選択画面で preset を選ぶ（同じ preset でも新規セッションとして起動する）

Session Actions では次の操作もできます。

| キー | 操作                                                                                                        |
| ---- | ----------------------------------------------------------------------------------------------------------- |
| `S`  | 同じディレクトリで新規セッションを作成                                                                      |
| `R`  | セッション名を変更（メニューに `パス : 名前` で表示され、同じ worktree の複数セッションを見分けやすくなる） |
| `X`  | セッションを閉じる                                                                                          |

同じディレクトリで複数のエージェントが同時にファイルを編集すると衝突しやすいため、
2つ目以降は調査・レビュー専用にするなど役割を分けて使います。

## Docker Sandbox で Claude アカウントを切り替える

Docker Sandbox の Claude preset は `--claude-account account1/account2/work3/work3-2` を渡し、
専用 kit と sandbox 固有のサブスク用 token を使います。初回登録が済むまでは起動しません。
設定ディレクトリだけを分ける方式では sbx の共通 OAuth が優先されるためです。

登録・credential binding・旧 sandbox の移行・制約は
[Claude サブスクを account ごとに固定する kit](docker-sandboxes.md#claude-サブスクを-account-ごとに固定する-kit実験的)
を参照してください。sandbox 内で `/login` は使わず、token の更新もホストで行います。
