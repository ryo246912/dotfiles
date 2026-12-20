# GitHub CLI / gh skill メモ

## 方針

`gh skill` は GitHub CLI 組み込みの agent skill 管理コマンドです。この dotfiles では、短期の試用は
`gh skill`、常時使う外部 skill は APM で管理する方針にします。

`gh:skill-install-all` は GitHub Copilot / Cursor / Codex / Claude Code に user scope でまとめて install する
mise task です。skill を省略した場合は一時 directory への install で対話選択を 1 回だけ行い、選択結果を各 agent
へ配布します（`gh skill install` の `--agent` は単一値のため、実際の配布処理は agent ごとに実行します）。

```bash
mise run gh:skill-install-all github/awesome-copilot git-commit
mise run gh:skill-install-all github/awesome-copilot git-commit --pin v2.0.0
```

`--pin` 未指定時は、latest を浮かせたままにしないため、最新 release tag を解決して `gh skill install --pin <tag>`
に渡します。release が無い repository は default branch HEAD SHA に pin します。

## gh skill と APM の使い分け

`gh skill search`・`gh skill preview` で探して内容を確認し、`mise run gh:skill-install-all` で試します。継続使用するものを APM の manifest と lockfile で管理します。

### 昇格フロー

1. `gh skill search <keyword>` で候補を探す。
2. `gh skill preview <owner>/<repo> [skill]` で内容を読む。
3. `mise run gh:skill-install-all <owner>/<repo> [skill]` で user scope に pin install して試す。
4. 常時使いたいと判断したら、`apm/apm.yml` の `dependencies.apm` に upstream 依存として追加する。
5. `git ls-remote https://github.com/<owner>/<repo> HEAD` などで immutable な commit SHA に pin する。
6. `mise --cd "$HOME" run apm:install` で APM 管理の標準セットとして再配布する。

## 注意

- `gh skill preview` は人間が読むための確認であり、不可視 Unicode などの自動検査までは代替しません。
- APM 側の詳しい manifest / pin / lock 方針は [`docs/apm.md`](./apm.md) を参照してください。

## GitHub Actions Workflow Lockfiles

このリポジトリでは workflow の `uses:` に完全なバージョンタグを書き、
`.github/workflows/actions.lock` で実行する commit と依存元の repository ID を固定します。
lockfile は手で編集せず、mise で管理する `gh-actions-lock` で生成します。
バイナリを直接呼ぶため、GitHub CLI の拡張登録は不要です。

```bash
# workflow の追加・uses の変更後に lockfile を更新
mise run fix:action-pins
# オフラインで全 workflow の依存が記録されているか確認
mise run lint:action-pins
# GitHub API を使い、commit の到達性と依存元も検証
gh-actions-lock --verify
```

pre-push は `actions.lock` 自体の変更も検査対象にします。CI の `actions-lock` job は
Renovate を含む bot の PR でも `--verify` を実行します。

Renovate の `github-actions` manager は workflow のタグ更新と lockfile の再生成を同じ PR で行います。
`pinDigests: false` を指定し、workflow への SHA の再埋め込みを防ぎます。
共通の mise task（ホスト・devcontainer）は `actions.lock` があるプロジェクトでは
`gh-actions-lock`、それ以外では pinact を使います。

仕様は [GitHub の lockfile 手順](https://docs.github.com/en/actions/how-tos/secure-your-work/lock-workflow-dependencies)と
[Renovate の actions.lock 対応](https://docs.renovatebot.com/modules/manager/github-actions/#github-actions-lockfile-actionslock)を参照してください。
