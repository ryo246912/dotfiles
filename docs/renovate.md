# Renovate の設定と private リポジトリの認証

## 設定の置き場所

更新ルールは [`.github/renovate.json`](../.github/renovate.json) で管理します。共通設定として `github>ryo246912/renovate-config` を継承し、このリポジトリ固有の対象や例外を上書きしています。

GitHub 上の更新は Mend の Renovate App が実行します。private リポジトリを読むための PAT と Host Rule は [Mend Developer Portal の dotfiles](https://developer.mend.io/github/ryo246912/dotfiles) の Settings → Credentials で管理します。dotfiles の設定を変更しても、Mend 側の認証情報は自動設定されません。

## private リポジトリのタグを取得する

`skills-private` は `github-tags` datasource でタグを取得します。GitHub App による dotfiles へのアクセスと、依存先の private リポジトリへのアクセスは別なので、依存先を読める PAT を登録します。

### PAT を登録する

1. GitHub の Settings → Developer settings → Personal access tokens → Fine-grained tokens で PAT を作成します。
2. Resource owner を依存先の所有者にし、Repository access で対象の private リポジトリを選択します。`skills-private` なら `ryo246912/skills-private` です。
3. Repository permissions の **Contents: Read-only** を付けます。
4. Mend の dotfiles の Settings → Credentials で Secret を追加し、PAT を保存します。Secret 名は自分が識別できる名前にします。

PAT の値は Git に保存しません。Secret は dotfiles のリポジトリ設定、または dotfiles に継承される組織設定へ登録します。依存先の `skills-private` の設定だけに登録しても、dotfiles の実行では使われません。

### Host Rule を登録する

同じ Credentials 画面で Host Rule を追加します。`skills-private` の入力例は次のとおりです。

| 項目               | 入力・選択する値                                        |
| ------------------ | ------------------------------------------------------- |
| Description        | `skills-private tags` など識別用の名前                  |
| Select Host Type   | `github-tags`                                           |
| HostUrl            | `https://api.github.com/repos/ryo246912/skills-private` |
| Select Secret Type | `Token`                                                 |
| Host Username      | 空欄                                                    |
| Select secret      | PAT を保存した Secret                                   |

Host Type は、今回のタグ取得に対応する `github-tags` を指定します。HostUrl は GitHub のリポジトリ画面の URL ではなく、上記の API の URL にします。Renovate は GraphQL によるタグ取得でも、対象リポジトリに対応する Host Rule を探します。

別の private リポジトリのタグも追跡する場合は、対象を PAT の Repository access に加え、HostUrl の所有者名・リポジトリ名を変えた Host Rule を追加します。共通の `github.com` と `github` だけのルールでは、より具体的な App の認証ルールが優先される場合があります。

PAT を更新するときは Secret の値を差し替えます。対象リポジトリと Contents の読み取り権限も確認します。

設定の仕様は Renovate 公式の [Private Packages](https://docs.renovatebot.com/getting-started/private-packages/#github-and-enterprise-repo-scoped-credentials) と [Credentials](https://docs.renovatebot.com/mend-hosted/credentials/) を参照してください。

## mise のリポジトリ更新との分担

`mise.toml` の `[bootstrap.repos]` では、用途に応じて `ref` を指定します。

| 対象                              | ref                           | 更新する仕組み                                                                              |
| --------------------------------- | ----------------------------- | ------------------------------------------------------------------------------------------- |
| `skills`・`skills-private`        | `v1.2.3` のような semver タグ | Renovate の custom regex manager が新しいタグを検出し、ref の更新 PR を作成・自動マージする |
| `agent-lessons` の参照用 checkout | `main`                        | `mise bootstrap repos apply --yes` の実行時に main を取得して fast-forward する             |

Renovate のタグ抽出と自動マージの設定には、`skills`・`skills-private` だけを列挙します。`agent-lessons` はブランチに追従するため、タグの lookup 対象に含めません。この用途では Mend に `agent-lessons` のタグ取得用 Host Rule を用意する必要はありません。

```toml
[bootstrap.repos]
"~/Programming/private/agent-lessons" = { url = "https://github.com/ryo246912/agent-lessons.git", ref = "main" }
```

Renovate が更新するのは Git 上の ref の指定です。手元の checkout を揃えるときは、通常 checkout の `~/dotfiles` で次を実行します。

```sh
mise bootstrap repos apply --yes
```

`mise run skills:sync` からもこの apply を実行します。未コミットの変更や分岐した履歴を強制上書きしません。定期更新の設定ではないため、main の新しいコミットを取得するには再実行が必要です。詳細は [agent-lessons](agent-lessons.md#main-に追従する追加checkout)、[自作スキルの管理](ai-skill.md)、[mise の Git repositories](https://mise.jdx.dev/bootstrap/repos.html) を参照してください。

## 警告の確認と再実行

[Dependency Dashboard（Issue #29）](https://github.com/ryo246912/dotfiles/issues/29) に警告が出たら、Mend の最新ジョブログで対象の packageName を検索します。

### Package lookup failures

`Failed to look up github-tags package ...: no-result` だけでは原因を特定できません。詳細に `Could not resolve to a Repository with the name ...` がある場合、リポジトリ名の誤りか、実際に使われた認証からそのリポジトリが見えていない可能性があります。

名前が正しければ、PAT の対象・権限・有効期限、Secret の登録先、Host Rule の Host Type・HostUrl・選択した Secret を確認します。手元の `gh` で取得できても、Mend に登録した PAT と同じ認証とは限らないため、Mend 側のアクセス確認にはなりません。

### releaseTimestamp がない警告

既定の `minimumReleaseAge` は `3 days` です。日時のないリリースを `timestamp-optional` で許可すると、待機せず更新できる一方で警告が出ます。

`ghcr.io/atuinsh/atuin` はリリース日時を取得できないため、このパッケージだけ `minimumReleaseAge: "0 days"` にして待機の対象外にしています。日時を取得できるほかの依存では、既定の3日待機を維持します。新たな警告が出た場合も、ログで対象を特定してから例外を判断します。

### 再実行する

Mend 側の設定を保存した後、Dependency Dashboard の最下部にある **Check this box to trigger a request for Renovate to run again on this repository** にチェックします。ジョブ完了後のログと Dashboard で、対象の lookup が成功し、警告が解消したか確認します。リポジトリ内の設定を変更した場合は、base branch に反映されてから再実行します。
