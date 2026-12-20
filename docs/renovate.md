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
