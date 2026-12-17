# escalation から導入した検査

リポジトリの checkout ルートで実行する。Python 3.11 以上が必要。CI は Python を明示的に導入してから検証する。

```bash
mise run lint:contracts
```

`lint:contracts` は `lint:all` と pre-push から呼ぶ。CI は task を介さず、同じ検査を
`python3 scripts/check-config-contracts.py` で直接実行する。検査するのは次の契約。

- project/global/devcontainer の oxlint の pin と devcontainer 用 schema URL の一致。
  schema URL の到達性は、ネットワーク依存で検査が不安定になるため確認しない。
- project/global/devcontainer の各スコープ内で、task 定義・依存先の存在、循環依存、
  `depends` と `run` の内部 task（`task` と `tasks` の両形式）の重複起動。mise が重複排除する共有 `depends` は許容する。
  `depends` の `*` は `:` で区切った1グループ内、`**` は複数グループに一致する（`lint:**:local` は `lint:local` にも一致する）。
  [mise の glob 規則](https://mise.jdx.dev/tasks/running-tasks.html#wildcards)と
  [run の task 参照](https://mise.jdx.dev/tasks/task-configuration.html#run)を参照。

hook の変更時は `mise exec -- lefthook dump` で実効設定を確認し、post-checkout の job が hook 再登録だけであることを確認する。
`dump` は job を実行しない。設定ファイル不在の分岐は別途、一時ディレクトリで
`LEFTHOOK_CONFIG` を存在しないパスに設定し、`lefthook-install` の `run` を実行して確認する。
終了コードが0で、`lefthook install` が呼ばれず hook が生成されないことを確認する。
この確認には mise.toml に固定した lefthook を使い、テストファイルは追加しない。
post-merge の更新・再適用は維持する。checkout 後の設定反映は手動で行う（`docs/mise.md`）。

ファイルの書込対象の推論、任意の schema の意味的互換性、シェル内から起動する task の解析は行わない。
これらを検査済みとは扱わない。task 引数付きの配列形式の依存を追加する際は、検査側も対応させる。

文書・コメント・CLI の意味、前提と反映手順、fallback、agent 差は
`.rulesync/rules/CLAUDE.md` と `.coderabbit.yaml` にレビュー規則を置く。
ソースから `rulesync generate` で AGENTS.md と CLAUDE.md を再生成する。
ルールは次のセッションから参照され、CodeRabbit の規則は PR レビュー時に使われる。
ホスト側の dotfiles 反映は `~/dotfiles` の checkout で、`docs/mise.md` の書き戻し・`MISE_ENV`・履歴の前提を確認し、
`mise bootstrap dotfiles diff` を確認してから `mise run bootstrap:dotfiles:apply` を行う。

agent-lessons の `ruled` 化には、各 Patterns 全件の違反・修正 fixture による実証が必要。
この変更だけで教訓全体を検査できたとは扱わず、チェックリストの印と status は変更しない。
