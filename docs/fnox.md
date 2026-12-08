# fnox

[fnox](https://github.com/jdx/fnox) は secret を `fnox.toml` で宣言的に管理し、shell / CI から環境変数として注入するツールです。

## age / fnox / dotenvx / sops のどれを使うべきか

4つは役割が違うので、素朴に「1つ選ぶ」ものではありません。

| ツール    | 何をするか                                         | secret の保存場所                         | 主な用途                                                    |
| --------- | -------------------------------------------------- | ----------------------------------------- | ----------------------------------------------------------- |
| `age`     | 暗号化アルゴリズム/CLI 単体                        | どこでもいい（自分でファイル管理）        | 単発ファイルの暗号化（fnox の中では provider の1つ）        |
| `dotenvx` | `.env` を暗号化して git 管理できるようにするツール | 暗号化 `.env` を git に置く               | `.env` ファイルという形式を維持したいチーム                 |
| `sops`    | YAML/JSON/ENV/INI の**値だけ**を暗号化するエディタ | 部分暗号化したファイルを git に置く       | k8s manifest や設定ファイルの構造を保ったまま秘匿したい場合 |
| `fnox`    | secret の**注入・参照の統一レイヤー**              | 複数 provider（暗号化 or リモート）を横断 | provider を切り替えても呼び出し側は変えない                 |

- `age` は暗号化の実装そのもの（`age -e -r <recipient>` でファイルを暗号化するだけ）。fnox はこれを
  「providers.age」として内部で使っており、単体の `age` コマンドを直接運用する場面はほぼありません。
- `dotenvx` は `.env` というファイル形式を保ったまま暗号化する発想です。既存の dotenv ワークフロー
  （`.env` を読むツールが多い）との親和性は高い一方、secret の出どころは「暗号化 `.env` を git に
  コミットする」の1系統に固定されます。リモート secret ストア（Bitwarden / AWS SM など）と併用したい
  場合は別立てで統合が要ります。
- [`sops`](https://github.com/getsops/sops) は YAML/JSON/ENV/INI/BINARY を対象に、**キーはそのまま・
  値だけ暗号化**するのが特徴です。ファイル全体を暗号化する `age` と違い、`git diff` でどのキーが
  変わったかが読めます。鍵バックエンドは age/PGP/AWS KMS/GCP KMS/Azure Key Vault などを選べ、
  `sops exec-env` / `sops exec-file` で復号した値をプロセスに注入することもできます。ただし secret の
  出どころは「暗号化ファイルを git に置く」の1系統で、fnox のようにリモート secret ストア（Bitwarden
  や AWS SM の「参照キーだけ git に置く」方式）は持ちません。Kubernetes manifest や Terraform tfvars
  のように**構造を保ったまま**秘匿したいファイルに向いていて、単純な `KEY=VALUE` の env secret には
  `age`/dotenvx や fnox の方がシンプルです。
- `fnox` の強みは **provider を差し替えても `fnox.toml` の構造と `fnox exec` / `fnox activate` という
  呼び出し方が変わらない**ことです。ローカル開発では `age` 暗号化、ステージングでは Bitwarden Secrets
  Manager、本番では AWS Secrets Manager、といった使い分けを1つの設定ファイル形式（`[profiles.<name>]`）
  で表現できます。ローテーションも「fnox は常に最新版を取得する」ため、ciphertext を選んだとき以外は
  git 側の更新が不要です。`sops` と役割が重なるのは「git に暗号化して置く」ケースだけで、fnox は
  それに加えてリモート参照も同じ形式で扱える点が異なります。`dotenvx` は「`.env` という形式に強くこだわりがある」場合の、
  `sops` は「YAML/JSON の構造を保ったまま秘匿したい」場合の選択肢として残ります

## provider の使い分け

| provider             | 認証                            | 向いている用途                                                |
| -------------------- | ------------------------------- | ------------------------------------------------------------- |
| `age`                | recipients に登録した鍵         | ローカル専用の小さい bootstrap 値（例: `BWS_ACCESS_TOKEN`）   |
| `bitwarden-sm` (bws) | `BWS_ACCESS_TOKEN`（machine）   | アプリ/サービス用 env の第一候補。セッション切れがない        |
| `bitwarden` (bw)     | `BW_SESSION`（human, 期限あり） | 既存の Bitwarden Password Manager item をそのまま参照したい時 |
| `aws-sm`             | AWS credential chain            | AWS 上で完結する secret、`aws-vault` との併用                 |

Bitwarden は 2 系統あります（Password Manager と Secrets Manager の違い・project の概念・両者を
連携できるか等は `docs/bitwarden.md` を参照）。

### 常時 shell に注入せず、使うときだけ解決したい secret

`fnox activate` は shell hook（`cd` での再評価、および fnox 自身のドキュメントによれば prompt 表示時の
変更検知も含む）のたびに、設定されている secret を解決しにいきます。

これを避けるには、secret ごとに `env` フィールドを指定します:

| `env` の値     | 挙動                                                                      |
| -------------- | ------------------------------------------------------------------------- |
| `true`（既定） | `fnox activate` によるシェルへの自動注入 + `fnox exec` の両方で解決される |
| `"exec"`       | `fnox exec -- <command>` 実行時にだけ解決される。シェルには自動注入しない |
| `false`        | 自動注入されない。`fnox get <NAME>` で明示的に取得した時だけ解決される    |

## グローバル設定と work profile の分割

`config/fnox/config.toml`（グローバル）から、`config.work.toml`（共通 work profile）を import しています。mise が `config.toml` + `config.work2.toml` のように役割ごとにファイルを
分けているのと揃える狙いです。ただし fnox には `MISE_ENV` に相当する「ホスト種別で自動的にファイルを
選ぶ」機能が無いため、次の設定を組み合わせて実現しています。

- `config.toml` の先頭で `import = ["config.work.toml"]` を宣言し、同じディレクトリ
  （`$FNOX_CONFIG_DIR`）にあるファイルを明示的に取り込む（fnox の `import` は
  「現在の config ファイルからの相対パスで他の TOML を merge する」機能）。
- `config.work.toml` 側は work の設定を `[profiles.work]` 配下に置く。これは
  `FNOX_PROFILE=work` のときだけ有効になるので、import されているだけでは何も起きない。
- `templates/zsh/.zshenv.tera` が `HOST_ENV` に work ロール（`work1` / `work2` / `work3`）が含まれる
  ホストだけ `FNOX_PROFILE=work` を export する（`MISE_ENV` を `HOST_ENV` から導出しているのと
  同じ仕組み）。

## fnox の更新

グローバル設定の `import` は [1.35.2 の修正](https://github.com/jdx/fnox/pull/818)で対応済みです。profile の定義を
上記ファイルへ分離しても、通常の `fnox get --profile ...` で読み込めます。
`--config` の追加指定は不要です。

```bash
mise bootstrap dotfiles apply
mise install github:jdx/fnox
exec zsh
fnox check --strict
```

既存の age 暗号文、鍵ファイル、Bitwarden Secrets Manager の provider / access token は
そのまま利用でき、更新のための再暗号化・再登録は不要です。
fnox daemon を有効にしている場合は、更新前に `fnox daemon stop` で停止してください。
更新後に必要に応じて自動起動されます。

`fnox check --strict`（1.50.0 で追加）は warning も error として扱い、設定を解決できない provider があると
exit 1 になります。値を解決するのは `if_missing = "error"` の secret だけで、`--all` を付けると
`warn` / `ignore` の secret も解決します。このリポジトリの secret は `if_missing` を指定しておらず既定の `warn` なので、
`--all` を付けなければ Bitwarden Secrets Manager の token が無い環境でも設定の確認に使えます。
`--all` や `if_missing = "error"` で `bws` の secret を解決する場合は、`BWS_ACCESS_TOKEN` を復号できる必要があります。

1.50.0 から、provider 自身の設定値（例: `endpoint = { secret = "..." }`）を解決できないと、
secret 側の `if_missing = "ignore"` / `"warn"` に関係なく `exec` / `export` / `get` が失敗します。
このリポジトリの provider（`age` / `bitwarden` / `bitwarden-sm`）は設定値を直接書いているので影響しません。
provider の設定値を secret から読む構成を足すときは、その secret を必ず設定するか `default` を付けてください。

`fnox exec` の出力マスクは `--redact` / `redact_exec = true` / `FNOX_EXEC_REDACT=1` で
明示的に有効化する機能です。既定では既存の出力を変えません。
MCP / proxy / `fnox push` は、このリポジトリの設定では使っていません。

## CodeRabbit

private / work3 とも、sandbox 内のブラウザーログインを利用します。
CodeRabbit の API key は fnox / Bitwarden に登録しません。
ログインと callback の転送手順は
[Docker Sandboxes の CodeRabbit 設定](docker-sandboxes.md#coderabbit-cli-のブラウザーログイン)を参照してください。
既に Bitwarden に保存したキーは自動では削除しません。不要なら自身で削除してください。

## aws-vault との併用

`fnox` の `aws-sm` provider は AWS credential chain（環境変数 / `AWS_PROFILE` / IAM role）で認証するため、
`aws-vault` と同居できます。標準パターンは `aws-vault exec <profile> -- fnox exec --profile work -- <command>`
です（`--profile work` は上記の work profile を有効化するため）。`aws-vault` が
`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_SESSION_TOKEN` を子プロセスの環境変数として渡すため、
`config.work.toml` 側の `[profiles.work.providers.aws]` に `profile` を書かなければそのまま拾われます。

複数 AWS アカウント/ロールを切り替える場合は `[profiles.<aws_profile>]` で `aws-vault` のプロファイル名と
揃えた独立した profile を追加で定義してください。テンプレートは `config/fnox/config.work.toml`
末尾のコメントアウト済みブロック（`aws-vault の複数アカウント/ロールをさらに細かく切り替えたい場合`）を
参照してください。

```sh
aws-vault list
aws-vault exec <aws_profile> -- fnox exec --profile <aws_profile> -- <command>
```

zsh 側の abbreviation は `config/zabrze/general.toml` の `aws-vault` 系 (`awv` / `awe` / `awl` /
`awlo`) と `config/zabrze/fnox.toml` の `fnox` 系 (`fna` = activate, `fne` = exec, `fnv` = aws-vault
exec + fnox exec) を参照してください。`fne` は global snippet のため、コマンドラインの途中でも展開できます。

## セットアップ手順

### 1. Bitwarden Secrets Manager (`bitwarden-sm` provider, `bws`)

`BWS_ACCESS_TOKEN` は machine account の access token で、`bw` のようなセッション切れが無い代わりに
「このトークン自体をどう安全に保管するか」という bootstrap 問題があります。fnox 公式の解決策は
`age` でトークン自体を暗号化して git 管理下に置くことです。

1. age keypair を作る（まだ無ければ）。:
   ```sh
   age-keygen -o ~/.config/fnox/age.txt
   ```
   出力される `age1...` から始まる公開鍵を、`config/fnox/config.toml` の
   `[providers.age.recipients]` に PC 名をキーにして追加する。`recipients` は暗号化に使う公開鍵の
   **一覧**です（後述の複数 PC 対応のため、複数指定できる）。キー名はどの PC の鍵かを示すラベルに
   すぎず、暗号化には全員分が使われる。配列形式（`recipients = ["age1..."]`）も使えるが、どの鍵が
   どの PC かをコメントに頼らず読めるよう、fnox 1.47.0 で入った名前付きテーブル形式にしている。
   復号には別途秘密鍵の場所を fnox に伝える必要があるため、同じ `[providers.age]` に `key_file` も
   設定する（`FNOX_AGE_KEY_FILE` 環境変数で渡す方法もあるが、恒常的に使うならここに書く方が漏れない）:
   ```toml
   [providers.age]
   key_file = "~/.config/fnox/age.txt"
   type = "age"
   [providers.age.recipients]
   mac-private = "age1..."
   ```
2. Bitwarden の Web Vault → **Secrets Manager** → **Machine accounts** で新規 machine account を
   作成し、そこから access token を発行する（有効期限は要件に応じて設定。無期限も可）。
3. 発行したトークンを age で暗号化して保存する（この1回だけ hidden prompt に平文を入力する。
   トークンをコマンド引数にそのまま渡すと shell history や `ps` に残るため避ける）。

   `--global` を付けると ciphertext は `~/.config/fnox/config.toml`（mise dotfiles の**デプロイ先**）に
   直接書き込まれます。ここに書くと、次に `mise bootstrap dotfiles apply` したときにまだ書き換えていない
   git 側のソース（`config/fnox/config.toml`）の内容で上書きされて消えてしまうため、`FNOX_CONFIG_DIR`
   を dotfiles リポジトリのソースディレクトリに向けて、最初から git 管理下のファイルへ直接書き込みます:

   ```sh
   FNOX_CONFIG_DIR="$HOME/dotfiles/config/fnox" fnox set --global --provider age BWS_ACCESS_TOKEN
   ```

   書き込んだら `git diff` で追加された ciphertext 行だけの差分になっているか確認してから
   commit・push し、`mise bootstrap dotfiles apply` してください。

4. 動作確認:
   ```sh
   fnox get CZ_OPENAI_API_KEY   # config.toml の場合
   fnox exec --profile work -- env | rg '^SOME_APP_API_KEY='   # config.work.toml の場合
   ```

#### 複数 PC で使う場合（2台目以降のセットアップ）

age の秘密鍵は PC ごとに別々に生成するのが基本です（同じ秘密鍵ファイルを複数マシンにコピーして
使い回すことも技術的には可能ですが、鍵の運用が煩雑になるため非推奨）。`recipients` は複数の公開鍵を
リストで持てるので、「新しい PC の公開鍵を追加してから、既存の ciphertext をその公開鍵向けに
再暗号化する」という手順になります。

1. 2台目の PC で新しい age keypair を作る（1台目とは別の鍵）:
   ```sh
   age-keygen -o ~/.config/fnox/age.txt
   ```
2. 出力された公開鍵を、`config/fnox/config.toml` の `[providers.age.recipients]` に PC 名をキーに
   して追記する（1台目の公開鍵は消さず、2つ目のエントリを足すだけ）。キー名は後から変えても
   `fnox reencrypt` は不要。この編集自体は git を扱える側（1台目や
   別の作業環境）で行って構いません。
3. 1台目（今まで使っていた秘密鍵で既存 ciphertext を復号できる側）で、追加した recipient に
   向けて既存の ciphertext を再暗号化する:
   ```sh
   fnox reencrypt --provider age
   ```
   これで `config/fnox/config.toml` 内の `BWS_ACCESS_TOKEN` の ciphertext が、1台目・2台目
   どちらの秘密鍵でも復号できる形に更新されます。
4. `recipients` の追加と再暗号化後の `config/fnox/config.toml` を commit して push する。
5. 2台目で `git pull` 後に `mise bootstrap dotfiles apply` すれば、2台目の
   `age.txt` でも `fnox get BWS_ACCESS_TOKEN` が復号できるようになります。

> [!IMPORTANT]
> 2台目の公開鍵を `recipients` に追加しただけで `fnox reencrypt` を忘れると、既存の ciphertext は
> 古い recipients のまま変わらないため、2台目では復号できません。age の暗号文は暗号化した時点の
> recipients がヘッダに埋め込まれる方式で、`recipients` の設定を後から書き換えても既存の ciphertext
> には遡って反映されないためです。

### 2. AWS Secrets Manager + `aws-vault` (`aws-sm` provider)

1. `aws-vault` に AWS credential を登録する（IAM user の access key、または SSO 設定に応じた方法で）:
   ```sh
   aws-vault add <aws_profile>
   aws-vault list
   ```
2. `config/fnox/config.work.toml` の `[profiles.work.providers.aws]` ブロックのコメントを外し、
   `region` / `prefix` を実際の値に置き換える。`profile` は書かない（`aws-vault` が渡す環境変数を
   そのまま拾わせるため。詳しくは [「aws-vault との併用」](#aws-vault-との併用) を参照）。
3. `[profiles.work.secrets]`（既に開いている単一テーブル）に secret 行を追加する。
4. 動作確認:
   ```sh
   aws-vault exec <aws_profile> -- aws sts get-caller-identity   # AWS 認証自体の確認
   aws-vault exec <aws_profile> -- fnox exec --profile work -- env | rg '^(AWS_|DATABASE_URL)'
   ```
5. `HOST_ENV` に work ロール（`work1`/`work2`/`work3`）が含まれるホストでは、上記の `--profile work` を
   明示しなくても shell 起動時に `FNOX_PROFILE=work` が自動で export されるので、
   `fnox activate zsh` 経由の secret（`env = true` のもの）はそのまま使えます（`env = "exec"` に
   した secret は引き続き `fnox exec` 経由が必要）。

複数 AWS アカウント/ロールを個別に切り替えたい場合は、[「aws-vault との併用」](#aws-vault-との併用)
に書いた `[profiles.<aws_profile>]` の複数プロファイル構成を使ってください。

## secret ファイル運用

- `.env`, `.envrc`, `*.secret` や local override には平文の secret を保存しない。
  `fnox.local.toml` / `.fnox.local.toml` の暗号化 cache は、下記の同期 task で生成して gitignore する。
  `claude/settings.json` の deny による secret ファイルの Read/Write 制限も維持する。
- `fnox.toml` は `provider = "age"` の暗号文か、リモート provider への参照キーのみを持つ
  （plain text default は使わない）。
- このリポジトリ自身（dotfiles）が使う secret は `config/fnox/config.toml`
  （`~/.config/fnox/config.toml` にデプロイされる fnox のグローバル設定）で管理する。
  cwd に関係なく全 shell にマージされるため、複数リポジトリを横断して使う secret
  （例: `czg` の AI トークン）はここに置く。
- 個別プロジェクト用の `fnox.toml` はそのプロジェクトのリポジトリ側に置く。最小構成は以下の形:

  ```toml
  [providers.bws]
  type = "bitwarden-sm"
  project_id = "xxx"
  
  [secrets]
  DATABASE_URL = { provider = "bws", value = "DATABASE_URL" }
  ```

## Bitwarden の値を age でローカルキャッシュする

これは `.env.local` を生成する仕組みではありません。commit する `fnox.toml` には Bitwarden の
参照先だけを書き、`fnox sync` が取得した値を age で暗号化して、個人用の
`fnox.local.toml`（`.fnox.toml` を使う場合は `.fnox.local.toml`）に保存します。つまり、値は
local override の `sync` フィールドに暗号文として書き出され、以後は Bitwarden へ接続せずに
ローカルで復号できます。local override は暗号化済みですが、端末ごとの cache であり
source of truth ではないため **gitignore したまま運用**します。GitHub に同期したい暗号文は、team/CI
全員を recipient に含めた別の age provider で `fnox.toml` に保存してください。

この dotfiles では既存の Bitwarden Secrets Manager (`bws`) provider と個人用の `sync-age` provider を
使う global mise task を用意しています。初回実行時は両方の local override 名を project の
`.gitignore` に自動追加します。Git worktree 外では cache を生成せず停止するため、
先に `git init` を実行してください。既に git 管理されている場合も、安全のため同期前に停止します。

```toml
# project の fnox.toml（commit する）
[providers.bws]
type = "bitwarden-sm"
project_id = "xxx" # repository/environment ごとに Secrets Manager project を分けられる

[secrets]
DATABASE_URL = { provider = "bws", value = "DATABASE_URL" }
```

```sh
# BWS_ACCESS_TOKEN は global fnox config の age 暗号文から shell 起動時に設定される
mise run fnox:sync

# Bitwarden 側で値をローテーションした後は cache を強制更新
mise run fnox:sync -- --force

# cache された値を環境変数として対象 process だけに渡す
fnox exec -- your-command
```

新しい secret は、まず Bitwarden Secrets Manager の対象 project に保存し、その secret 名または ID の
参照を `fnox.toml` の `[secrets]` に追加してから task を実行します。Password Manager の vault を使う
`bitwarden` (`bw`) provider ではなく、セッション切れのない machine account 向けの
`bitwarden-sm` (`bws`) provider をこの task の対象にしています。

`config/fnox/config.toml` の `[providers.age]` を鍵設定の正とし、端末の追加・削除時は
`[providers.sync-age]` の `key_file` と `recipients` もそろえてください。既存 cache は
各 project で `mise run fnox:sync -- --force` を実行して更新します。
