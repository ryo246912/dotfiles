# agentsview pg-sync

複数端末のセッション情報をCockroachDB Cloudに集約し、Cloud Run上のread-only Web UIで参照する構成。

token使用量・costなどの分析方法（画面の見方、CLI、API）は末尾の「[分析: token使用量・costの見方](#分析-token使用量costの見方)」を参照。

> [!IMPORTANT]
> Fly.ioからの移行は完了している。Fly上のAgentsView app（`ryo-agentsview`）と`agentsview` schema／roleは削除済みで、rollback先は存在しない。Atuinは引き続きFly.io（`psgl`／`ryo-shellhistory`）を使う。GCP/CockroachDBの基盤管理（Terraform）は`ryo246912/infra`リポジトリへ移行済みで、このリポジトリにはCloud Run manifestとtaskだけが残る。

## 実装済みファイル

| ファイル                                  | 目的                                                                                                                   |
| ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `config/agentsview/Dockerfile`            | upstream AgentsView imageをArtifact RegistryへmirrorするCloud Build context。`FROM`のtagがdeployするAgentsView version |
| `config/agentsview/cloudrun-service.yaml` | clrndが所有するCloud Run Service manifest（Knative形式）。image、resource、scaling、環境変数、Secret Manager参照       |
| `config/agentsview/clrnd.yml`             | clrnd設定。region、service名、manifest pathだけを持ち、project IDはcommitしない                                        |
| `config/agentsview/scripts/cloudrun.sh`   | Cloud Run系taskの実体。設定解決、image URIの組み立て、secret versionのpin、Cloud Build、clrnd実行                      |
| `config/agentsview/compose.yaml`          | local検証用CockroachDBのDocker Compose定義                                                                             |
| `config/agentsview/prepare-dump-auth`     | dump／psql用に一時`.pgpass`を作り、passwordをprocess引数へ出さないためのhelper                                         |
| `config/mise/tasks/agentsview.toml`       | `agentsview:*` task。secret登録、build／deploy／diff／status／rollback、local CockroachDBへのpush                      |
| `config/mise/config.toml`                 | clrnd、gcloud、postgresql-binariesなどのversion pin                                                                    |

各ファイルを変更したあとの適用手順は[運用: インフラ設定を変更したあとの適用手順](#運用-インフラ設定を変更したあとの適用手順)にある。GCP/CockroachDBの基盤（Terraform）は`ryo246912/infra`リポジトリを参照。

## Cloud Run／CockroachDBへの移行手順

対象構成:

- AgentsView app: Google Cloud Run
- AgentsView DB: CockroachDB Cloud Basic

AgentsViewのsource of truthは各PCのlocal SQLite archiveであり、CockroachDBはそこからの派生である。Atuinのdatabase／role／appには触れない。

### ゼロから構築する場合の全体手順

#### A. 完了条件と作業順序

##### 作業1. account、CLI、課金alertを準備する

###### Google CloudのUI操作

1. [Google Cloud Console](https://console.cloud.google.com/)へloginする。
2. 上部のproject selectorを開き、**NEW PROJECT／新しいプロジェクト**を押す。
3. Project nameに`agentsview`等を入力し、Organization／Locationを選択して**CREATE**を押す。
4. 作成したprojectを選び、**Billing > Link a billing account**からbilling accountを紐付ける。無料枠を使う場合もbillingの有効化は必要。
5. **Billing > Budgets & alerts > CREATE BUDGET**を開き、scopeをこのprojectだけに限定する。
6. 月額予算を自分が許容する最小額にし、50%／90%／100%通知を有効化する。budgetは課金を自動停止しないため、通知先emailも確認する。

###### CockroachDB CloudのUI操作

Terraformはservice accountのAPI keyでCockroachDB Cloud APIを呼ぶ。**1. service accountを作成**し、**2. そのservice accountでAPI keyを発行**する、という2段階である。

**1. サービスアカウントを作成する（未作成の場合）**

1. [CockroachDB Cloud Console](https://cockroachlabs.cloud/)へloginし、organizationを作成または選択する。
2. 左navigationの**Access Management**ページを開く。
3. **Service Accounts** tabを選択する。
4. **Create**をクリックする。
5. **Account name**と**Description**を入力して作成する。

作成直後のservice accountは`Organization Member`だけを持ち、cluster作成権限がない。**Actions > Edit Roles**を開き、organization scopeで**Cluster Creator**を付与する。既存clusterも含めて管理させる必要がある場合だけ**Cluster Admin**を使う。

**2. API Key を発行する**

1. **Access Management**ページの**Service Accounts** tabを開く。
2. API Keyを作成したいservice accountをクリックし、**Service Account Details**ページを開く。
3. **Create API Key**をクリックする。
4. **API key name**を入力し、**Create**をクリックする。
5. 表示された**Secret key**をコピーして安全な場所に保存する。

Secret keyは`CCDB1_...`形式で、**画面を閉じると二度と表示できない**。直ちにBitwarden Secrets Managerへ`COCKROACH_API_KEY`として保存する。保存するのはSecret key全体であり、API keyのnameやUUIDではない。

###### CLI準備

Google Cloudへloginする。

```sh
gcloud auth login
gcloud auth application-default login
```

**完了確認:** Google Cloud Consoleでprojectとbudgetが見え、CockroachDB service accountにorganization scopeの`Cluster Creator`が表示され、その`CCDB1_...` secretがsecret storeに保存され、上記の`gcloud auth login`と`gcloud auth application-default login`がどちらもerrorなく完了している。

##### 作業2. 固定値、password、ローカルsecretを準備する

Cloud RunとCockroachDBは可能な限り同じGCP regionにする。CockroachDBのcluster作成画面で選択可能なregion名を確認してから値を決める。

###### 選択するregion

**日本から個人利用する現在の構成では、CockroachDBとCloud Runを両方`us-west2`にする。** CockroachDB Consoleで表示されるCaliforniaは`us-west2`、Google Cloudのregion表記ではLos Angelesである。利用者から北米西海岸までの経路が、Iowa／South Carolinaより短くなりやすく、Cloud RunとDBを同一region名に揃えられるためである。[Cloud Runの公式region一覧](https://cloud.google.com/run/docs/locations)でも`us-west2`、`us-central1`、`us-east1`、`asia-south1`を利用できる。

候補の優先順位は次のとおり。

| 優先 | CockroachDBの表示 | region ID     | Cloud Runも置く場所 | この構成での判断                                                        |
| ---: | ----------------- | ------------- | ------------------- | ----------------------------------------------------------------------- |
|    1 | California        | `us-west2`    | `us-west2`          | **採用**。日本からの対話的なviewer利用と、app／DB間の近さを両立しやすい |
|    2 | Iowa              | `us-central1` | `us-central1`       | 西海岸が利用できない場合。`us-centralq`ではなく`us-central1`            |
|    3 | Mumbai            | `asia-south1` | `asia-south1`       | 主な利用者がインド／南アジアにいる場合だけ優先                          |
|    4 | South Carolina    | `us-east1`    | `us-east1`          | 主な利用者が北米東海岸にいる場合向け。日本中心では優先しない            |

```sh
export GCP_PROJECT_ID='agentsview'
export GCP_REGION='us-west2'
export TF_STATE_BUCKET="${GCP_PROJECT_ID}-terraform-state"
export TF_VAR_gcp_project_id="$GCP_PROJECT_ID"

gcloud config set project "$GCP_PROJECT_ID"
gcloud config set run/region "$GCP_REGION"
gcloud projects describe "$GCP_PROJECT_ID" --format='value(projectId)'
```

URLへ安全に埋め込める16進passwordとAgentsView tokenを生成する。各出力をそれぞれ別のBitwarden secretへ保存し、terminalのscrollbackを消す。

```sh
openssl rand -hex 32 # TF_VAR_cockroach_owner_password
openssl rand -hex 32 # TF_VAR_cockroach_push_password
openssl rand -hex 32 # TF_VAR_cockroach_read_password
openssl rand -hex 32 # AGENTSVIEW_AUTH_TOKEN
openssl rand -hex 32 # AGENTSVIEW_CURSOR_SECRET
```

Bitwarden Secrets ManagerのUIでprojectを開き、**New secret**から次の5件を作る。CockroachDB URL 3件はcluster作成後の作業4で追加する。

```text
TF_VAR_cockroach_owner_password
TF_VAR_cockroach_push_password
TF_VAR_cockroach_read_password
AGENTSVIEW_AUTH_TOKEN
AGENTSVIEW_CURSOR_SECRET
```

**完了確認:** 次は値を表示せず、すべて`set`を返す。

```sh
fnox exec -- sh -c '
  for name in AGENTSVIEW_AUTH_TOKEN AGENTSVIEW_CURSOR_SECRET; do
    eval "test -n \"\${$name:-}\"" && echo "$name=set" || exit 1
  done
'
```

##### 作業3〜4. GCP／CockroachDBの基盤をinfraリポジトリでprovisionする

**Google Cloud API有効化、Artifact Registry、runtime service account、Secret Managerのsecret container、CockroachDB Cloud Basic cluster／database／owner・push・read SQL user、Cloud Run invoker IAMのTerraformコードは[`ryo246912/infra`](https://github.com/ryo246912/infra)リポジトリへ移行した。** このdotfilesリポジトリに`terraform/agentsview`は存在しない。state bucketの作成、`terraform init`／`plan`／`apply`、state lockの扱いはすべてinfraリポジトリのrunbookに従う。

初回provisioningの手順（state bucket作成、CockroachDB service account／API keyの発行を反映したtfvars作成、target applyでの基盤構築）もinfraリポジトリ側に移った。作業2で用意したpassword（`TF_VAR_cockroach_owner_password`等）とCockroachDB API keyは、Bitwarden Secrets Manager上で引き続きこのdotfilesリポジトリと同じprojectから読めるようにしておく。

**完了確認:** infraリポジトリのapplyが完了し、CockroachDB Consoleの**Clusters**で`agentsview` clusterが`Basic`としてReadyになり、**SQL Users**にowner／push／readが表示され、Google Cloud ConsoleでArtifact Registry repository・2つのSecret Manager secret container・runtime service accountが作成されている。cluster ID、database名、SQL hostはinfraリポジトリのTerraform outputまたは各Consoleから取得する。

##### 作業5. CockroachDB接続URL、schema、最小権限を作る

infraリポジトリのTerraform outputでhostとdatabaseを確認する（`terraform output -raw cockroach_sql_host` / `cockroach_database`）。passwordはfnoxの子processだけへ渡すため、現在のshellへ`export`しない。

Bitwarden Secrets ManagerのUIで、作業2に保存した各passwordと上記outputを使い、次のtemplateから3本のURLを作成する。16進passwordなので追加のURL encodeは不要である。

```text
postgresql://agentsview_owner:<owner password>@<SQL host>:26257/<database>?sslmode=verify-full
postgresql://agentsview_push:<push password>@<SQL host>:26257/<database>?sslmode=verify-full
postgresql://agentsview_read:<read password>@<SQL host>:26257/<database>?sslmode=verify-full
```

3本をBitwarden Secrets Managerへ同名で登録する。CockroachDB Consoleの**Connect**画面が別port、database、CA指定を案内した場合は、手作業で組み立てた値よりConsoleの接続文字列を優先し、usernameとpasswordだけ各role用に差し替える。

まずlocal AgentsViewに存在するprojectをsession数の少ない順に表示する。

```sh
agentsview projects --format json |
  jq -r 'sort_by(.session_count)[] | select(.name != "" and .session_count > 0) | [.session_count, .name] | @tsv'
```

出力の1列目はsession数、2列目が`--projects`へ渡すproject名である。最初はsession数が少なく、内容を確認できるprojectを1つ選ぶ。例えば実際の一覧に`dotfiles`があれば次のように設定する。

```sh
export AGENTSVIEW_MIGRATION_PROJECTS='dotfiles'
fnox exec -- sh -c '
  AGENTSVIEW_PG_SCHEMA=agentsview \
  AGENTSVIEW_PG_URL="$AGENTSVIEW_COCKROACH_OWNER_PG_URL" \
    agentsview pg push --no-vectors --projects "$AGENTSVIEW_MIGRATION_PROJECTS"
'
```

もしエラーが出た場合は、接続を確認する。

```sh
fnox exec -- sh -c '
  psql "$AGENTSVIEW_COCKROACH_OWNER_PG_URL" -X -v ON_ERROR_STOP=1 \
    -c "SELECT current_user, current_database();"
'
```

`root certificate file "~/.postgresql/root.crt" does not exist`は、password認証へ到達する前にlibpqがCA bundleを見つけられていない状態である。`PGSSLROOTCERT=system`の後に`SSL error: certificate verify failed`へ変わる場合、使用中の`psql`がlinkするOpenSSLのdefault trust storeが空またはmacOS Keychainと連携していない。`system`を続けて使わず、上記のように実在するCA bundleを明示する。

macOSでは最初に`/etc/ssl/cert.pem`を使う。これは`MISE_ENV`に`mac`を含むhostで読み込まれるため、mise shell activation後の`fnox exec`、`psql`、AgentsViewに共通して適用される。既に開いているshellには遡って反映されないので、mise bootstrap dotfiles apply 後に新しいshellを開くか上記の`exec zsh`を実行する。

`/etc/ssl/cert.pem`が存在しないmacOS hostでは、`config/mise/config.mac.toml`の値を次のHomebrew OpenSSL bundleへ変更し、`mise bootstrap dotfiles apply`を再実行する。

```sh
export PGSSLROOTCERT="$(brew --prefix openssl@3)/etc/openssl@3/cert.pem"
test -r "$PGSSLROOTCERT"
```

Linuxでは通常`/etc/ssl/certs/ca-certificates.crt`を使う。どのOSでも`test -r`が成功してから接続し、`sslmode=disable`やhostnameを検証しない設定へ弱めない。migration scriptはこれらの既知のpathからreadableなCA bundleを自動選択する。

このcommandもSQLSTATE `28P01`になる場合、infraリポジトリのTerraformがSQL userへ設定した`TF_VAR_cockroach_owner_password`と、後から手作業で作った`AGENTSVIEW_COCKROACH_OWNER_PG_URL`内のpasswordが一致していない。特に、SQL user作成後にBitwardenの`TF_VAR_cockroach_owner_password`だけを更新した場合や、URLへ別userのpasswordを貼った場合に発生する。

5. 上記`psql`を再実行し、`current_user`が`agentsview_owner`になることを確認してから`agentsview pg push`へ進む。

CockroachDB Console等でpasswordを別途変更していない前提で、infraリポジトリ側のplanが`No changes`なのにURLだけが28P01になる場合、URL secretだけが誤っている可能性が高い。`TF_VAR_cockroach_owner_password`と同じ値で`AGENTSVIEW_COCKROACH_OWNER_PG_URL`を作り直し、Terraform applyは行わず`psql`を再試行する。Consoleで変更した履歴がある場合は、planの有無にかかわらず上記rotationを実施してinfraリポジトリのTerraformをsource of truthへ戻す。

続いて最小権限を設定する。CockroachDB CloudのConsole／APIで作成したSQL userは初期状態で`admin` roleに所属する。そのため、`GRANT SELECT`だけを追加しても既存の`admin`権限は消えず、read userは書き込み可能なままである。最初にpush／read userから`admin`を`REVOKE`する必要がある。

bootstrap時に一度だけ行う操作なのでmise taskにはしない。owner接続の`psql`で次を実行する。passwordをcommand historyやprocess引数へ出さないよう、URLはfnox経由で渡す。

```sh
fnox exec -- sh -c 'psql "$AGENTSVIEW_COCKROACH_OWNER_PG_URL" -X -v ON_ERROR_STOP=1' <<'SQL'
-- CockroachDB CloudはConsole／APIで作ったSQL userをadminのmemberにする。
-- 応用側の権限を付ける前に、継承された広い権限を外す。
REVOKE admin FROM agentsview_push, agentsview_read;

-- schemaとtableの最小権限。push userにだけ、schema syncに必要なCREATEを与える。
GRANT USAGE ON SCHEMA agentsview TO agentsview_read;
GRANT CREATE, USAGE ON SCHEMA agentsview TO agentsview_push;
GRANT SELECT ON ALL TABLES IN SCHEMA agentsview TO agentsview_read;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA agentsview TO agentsview_push;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA agentsview TO agentsview_push;

-- owner／push userが今後作るtableにも同じ最小権限が適用されるようにする。
ALTER DEFAULT PRIVILEGES FOR ROLE agentsview_owner IN SCHEMA agentsview
  GRANT SELECT ON TABLES TO agentsview_read;
ALTER DEFAULT PRIVILEGES FOR ROLE agentsview_owner IN SCHEMA agentsview
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO agentsview_push;
ALTER DEFAULT PRIVILEGES FOR ROLE agentsview_owner IN SCHEMA agentsview
  GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO agentsview_push;
ALTER DEFAULT PRIVILEGES FOR ROLE agentsview_push IN SCHEMA agentsview
  GRANT SELECT ON TABLES TO agentsview_read;
SQL
```

read userが読めて書けないことを必ず検証する。`SELECT`の失敗やnetwork／TLS errorを成功扱いにしないこと。

```sh
# SELECTは成功する
fnox exec -- sh -c 'psql "$AGENTSVIEW_COCKROACH_READ_PG_URL" -X -v ON_ERROR_STOP=1 \
  -c "SELECT count(*) FROM agentsview.sessions;"'

# DELETEは SQLSTATE 42501（permission denied）で失敗する
fnox exec -- sh -c 'psql "$AGENTSVIEW_COCKROACH_READ_PG_URL" -X -v ON_ERROR_STOP=1 \
  --set=VERBOSITY=verbose -c "DELETE FROM agentsview.sessions WHERE 1=0"'
```

`REVOKE`前に`DELETE 0`が返るのは、対象rowが0件だっただけで権限検査には成功している状態である。`REVOKE`後は同じstatementが`permission denied`になる。ここで`DELETE 0`が返る場合は`REVOKE`が効いていない。

macOSでは`PGSSLROOTCERT`が必要になる（`config/mise/config.mac.toml`が`/etc/ssl/cert.pem`を設定する）。TLS errorが出る場合は`echo $PGSSLROOTCERT`で読めるpathになっているか確認する。

**完了確認:** ownerでschemaが作成され、push userで`agentsview pg status`が成功し、read userの`SELECT`は成功、DMLはpermission deniedになる。

##### 作業6. Artifact Registryへ最初のimageをbuildする

Cloud Buildのdefault build service accountと、Artifact Registry repositoryに付与されたwriter権限をCLIで確認する。**Cloud Build > Settings**はbuild service accountが別serviceの権限を持つかを確認する画面ではなく、repository-level IAMは表示されない。infraリポジトリのTerraform applyのlogにある`google_artifact_registry_repository_iam_member.cloud_build_writer`の`Refresh complete`／`No changes`は、候補となる両方のservice accountへのwriter bindingが既にstateと実環境に存在することを示す。

```sh
BUILD_SA=$(gcloud builds get-default-service-account \
  --project="$GCP_PROJECT_ID")
printf 'Cloud Build default service account: %s\n' "$BUILD_SA"

gcloud artifacts repositories get-iam-policy agentsview \
  --project="$GCP_PROJECT_ID" \
  --location=us-west2 \
  --flatten='bindings[].members' \
  --filter="bindings.role:roles/artifactregistry.writer AND bindings.members:serviceAccount:${BUILD_SA}" \
  --format='table(bindings.role,bindings.members)'
```

結果にdefault service accountと`roles/artifactregistry.writer`が1行表示されれば付与済みである。Consoleで見る場合は**Artifact Registry > Repositories > agentsview > Permissions**を開く。何も表示されない場合だけ、infraリポジトリ側の最新Terraformを通常の`plan`／`apply`で反映し直す。

次に、現在のdirectoryにかかわらずmise taskでimageをbuildする。task wrapperは`build` modeを通常のshell script引数として渡すため、inline `bash -c`の末尾へmodeが連結されない。

```sh
if AGENTSVIEW_IMAGE=$(mise run agentsview:cloudrun:build) &&
  test -n "$AGENTSVIEW_IMAGE"; then
  printf 'AGENTSVIEW_IMAGE=%s\n' "$AGENTSVIEW_IMAGE"
  gcloud artifacts docker images describe "$AGENTSVIEW_IMAGE" \
    --project="$GCP_PROJECT_ID" --format='value(image_summary.digest)'
else
  echo 'Cloud Build failed; Artifact Registryの確認を中止します' >&2
fi

```

interactive shellはcommandが失敗しても次の行を実行し続ける。したがって、代入、`test`、`gcloud artifacts ... describe`を独立したcommandとして貼らない。上記の`if`を使えばbuild失敗時に空の`AGENTSVIEW_IMAGE`を`gcloud`へ渡さない。

tagは`<upstream version>-<commit>`（例: `0.38.1-e310d8af1f32`）になる。commitが変われば別tagになるため、別のcommitのimageで同じURIを上書きすることがない（同一commitでのrebuildは同じtagを作り直す）。build contextに未commitの変更がある場合はtagへ`-dirty`が付き、警告が出る。

Google Cloud Consoleの**Artifact Registry > Repositories > agentsview**でそのtagとdigestが表示されることを確認する。

**完了確認:** 最後のcommandが`sha256:...`を返す。

##### `HealthCheckContainerError`で初回revisionが起動しない場合

このerrorは「containerがPORT=8080でlistenしなかった」という結果だけを示す。`agentsview pg serve`はlistenを開始する**前**に一連のcheckを実行し、どれか1つでも失敗するとprocessがexitする。したがって原因はほぼ常にlisten以前の失敗であり、bind addressやstartup probeのtimeoutではない。

`pg serve`がlistenするまでに通る、失敗するとexitする処理は次の順である。

| 順  | 処理                                  | 失敗時のlog                           |
| --- | ------------------------------------- | ------------------------------------- |
| 1   | configの読み込み（lock取得を伴う）    | `loading config file:`                |
| 2   | `cursor_secret`の生成（未設定時のみ） | `ensuring cursor secret:`             |
| 3   | `auth_token`の生成（未設定時のみ）    | `pg serve: generating auth token:`    |
| 4   | CockroachDBへの接続                   | `pg serve:`（`28P01`／TLS errorなど） |
| 5   | schema互換check                       | `pg serve: schema incompatible:`      |
| 6   | data version互換check                 | `pg serve:`                           |

**最初にrevision logを読む。** 原因はここにしか出ない。

```sh
gcloud run services logs read ryo-agentsview \
  --project="$GCP_PROJECT_ID" \
  --region=us-west2 \
  --limit=100
```

logの最初のerror行に応じて対処する。

- **`schema migration failed: database data version N is newer than this agentsview binary's data version M`** — CockroachDBへpushしたAgentsViewが、Cloud Run imageのAgentsViewより新しい。viewerは古いdata versionのbinaryでは新しいarchiveを開けない。`config/agentsview/Dockerfile`の`FROM`をpush側と同じversionへ上げ、**再buildしてdeployする**（tagは`FROM`のversionから作られるため`AGENTSVIEW_SKIP_BUILD=1`は使えない）。data versionとreleaseの対応は`internal/db/db.go`の`const dataVersion`にある（74 = v0.39.0、79 = v0.40.0、88 = v0.41.0、96 = v0.42.0）。
- **`/api/v1/sessions/sidebar-index`だけが極端に遅い（`--write-timeout`を延ばしても切れる）** — まず`EXPLAIN ANALYZE`で、時間がどこで消えているかを確定させる。**件数やindexの問題とlock待ちは対処が正反対**なので、ここを飛ばさない。

  ```sh
  fnox exec -- sh -c 'psql "$AGENTSVIEW_COCKROACH_OWNER_PG_URL" -X -c "
  EXPLAIN ANALYZE
  SELECT count(*) FROM agentsview.sessions
  WHERE deleted_at IS NULL
    AND COALESCE(ended_at, started_at, created_at) >= now() - INTERVAL '"'"'7 days'"'"';"'
  ```

  出力の`cumulative time spent due to contention`と`sql cpu time`を比べる。

  **contentionがexecution timeのほとんどを占める場合（lock待ち）。** これが実際に起きたcaseである。`sql cpu time: 4ms`／`KV rows decoded: 4,367`に対して`KV contention time: 1m22s`だった。表が小さく全走査自体は一瞬なので、indexを足しても直らない。`sessions`へ書き込みintentを残したまま終わっていないtransactionが原因である。中断した`agentsview pg push`や`pg watch`が典型。

  ```sh
  # 実行中transactionを古い順に見る。startが極端に古いものが原因。
  fnox exec -- sh -c 'psql "$AGENTSVIEW_COCKROACH_OWNER_PG_URL" -X -c "
  SELECT id, session_id, start, application_name, num_stmts
  FROM crdb_internal.cluster_transactions ORDER BY start;"'

  # sessions表で待たされているlockを見る
  fnox exec -- sh -c 'psql "$AGENTSVIEW_COCKROACH_OWNER_PG_URL" -X -c "
  SELECT table_name, txn_id, ts, lock_strength, granted, contended
  FROM crdb_internal.cluster_locks WHERE table_name = '"'"'sessions'"'"' LIMIT 20;"'
  ```

  原因のsessionを止める。まず各PCで`agentsview pg push`／`pg watch`／daemonが残っていないかを確認し、残っていなければCockroachDB側でcancelする。

  ```sh
  fnox exec -- sh -c 'psql "$AGENTSVIEW_COCKROACH_OWNER_PG_URL" -X -c "CANCEL SESSION '"'"'<session_id>'"'"';"'
  ```

  cancel後にもう一度`EXPLAIN ANALYZE`を実行し、`contention`が消えていることを確認する。

  **contentionがほぼ0で、scanに時間がかかっている場合（本当に遅いquery）。** そのときだけindexを検討する。sidebarのORDER BYとdate filterは`COALESCE(ended_at, started_at, created_at)`という式を使うが、AgentsViewが作る`sessions`のindexにこの式を支えるものは無い（`parent_session_id`、`termination_status`、`cwd`、`(project, git_branch)`、`secret_leak_count`だけ）。AgentsViewは自分のindexを`CREATE INDEX IF NOT EXISTS`で作るだけなので、追加したindexが消されることはない。

  ```sh
  fnox exec -- sh -c 'psql "$AGENTSVIEW_COCKROACH_OWNER_PG_URL" -X -v ON_ERROR_STOP=1 -c "
  CREATE INDEX IF NOT EXISTS idx_sessions_activity
    ON agentsview.sessions ((COALESCE(ended_at, started_at, created_at)) DESC, id DESC);"'
  ```

  なお`limit`を下げても解決しない。`limit=500`はfrontendの`SESSION_PAGE_SIZE`定数（`frontend/src/lib/stores/sessions.svelte.ts`）でimageにcompile済みで設定から変えられず、かつ`GetSidebarSessionIndex`は`limit > 0`だと`WITH RECURSIVE`のpaging経路に入り、その中の`COUNT(*)`はlimitと無関係に全体を走査する（`internal/postgres/sessions.go`）。

  どちらでもない場合はCockroachDB Cloud Consoleの**Metrics > Request Units**を見る。Basic planはburst RUを使い切ると強くthrottleされる。

- **画面に`request timed out`が出る／logに`status 503`と`latency 30.0秒`が並ぶ** — Cloud Runではなく**AgentsView自身のwrite timeout**である。既定は30秒で、超えると`http.TimeoutHandler`が503と`{"error":"request timed out"}`を返す（`internal/server/middleware.go`）。dashboardはanalytics APIを同時に複数叩くため、`maxScale: 1`／1 CPUの上でCockroachDBへの集計が重なると30秒に収まらない。`cloudrun-service.yaml`で`--write-timeout`を延ばし、Cloud Run側の`timeoutSeconds`をそれより長くする（先に切れるとCloud Runが504を返し、appのJSONが届かない）。延ばしても解消しない場合はCPUを2にするか、期間を短くして切り分ける。

- **`locking config: open /data/config.toml.lock: read-only file system`** — `AGENTSVIEW_DATA_DIR`（image既定は`/data`）へSecret Managerのvolumeを直接mountすると起きる。AgentsViewはconfigを読む前に必ず同じdirectoryへlock fileを作るため、data dirがread-onlyだと config.toml の内容以前に落ちる。secretは`/etc/agentsview`へmountし、起動時に`$AGENTSVIEW_DATA_DIR`へcopyする（`cloudrun-service.yaml`の`command`）。data dirにsecret volumeを重ねてはならない。
- **`install: skipping file ... as it was replaced while being copied`** — `cp`／`install`はコピー前後でsourceのmetadataを比較し、動いていれば中断する。Secret ManagerのvolumeはFUSEベースでmetadataが安定しないため誤検知する。この検査を持たない`cat`でdata dirへ書き出す（`cloudrun-service.yaml`の`command`）。
- **`schema incompatible` / `sessions table missing required columns`** — CockroachDB側に`agentsview` schemaのtableがまだない。作業9の最初の`push`が未実行のまま作業8をdeployするとこうなる。`pg serve`はread-only roleで接続するためschema migrationを自分では実行できず、compatibility checkに落ちてexitする。先に作業9の`agentsview:cockroach:push:remote`を済ませてから再deployする。
- **`28P01` / `password authentication failed`** — `agentsview-pg-url` secretのpasswordが誤っている。CockroachDB Cloud consoleでread-only roleのpasswordを再発行し、`agentsview:cloudrun:secrets`で新versionを登録してから再deployする。
- **TLS / certificate error** — imageは`ca-certificates`入りのdebian-slimなので、通常はCockroachDB Cloudのcertを検証できる。出る場合はDB URLのhostとsslmodeを確認する。

bind addressは原因ではない。upstream imageの`CMD`は`--host 0.0.0.0 --no-browser`であり、entrypointは`agentsview pg serve "$@"`としてこれを渡す。`cloudrun-service.yaml`の`args`はこのCMDを明示的に固定しているだけで、listen先を変えるものではない。同じimageはFlyでも同じ引数で動いていた。

修正後は成功済みbuildと同じimageを明示して再deployする。

```sh
git -C ~/dotfiles pull
mise bootstrap dotfiles apply ~/.config/agentsview
export AGENTSVIEW_IMAGE='us-west2-docker.pkg.dev/agentsview/agentsview/agentsview:0.38.1-bac4d72dc567'
AGENTSVIEW_SKIP_BUILD=1 mise run agentsview:cloudrun:deploy
```

repository root以外から実行すると、taskはsource treeではなくapply済みの`~/.config/agentsview`のmanifestを使う。`mise bootstrap dotfiles apply`を忘れると古いmanifestがdeployされるため、`build`／`deploy`／`verify`／`render`／`diff`はdotfiles sourceとの差分があると停止する。`clrnd`のdiffに期待した変更が出ていない場合は、まずapply漏れを疑う。

`AGENTSVIEW_SKIP_BUILD=1`だけを指定してimageを省略してはいけない。taskは現在のdotfiles commitから新しいtagを組み立てるため、そのtagのimageがまだbuildされていないとverifyで停止する。

**完了確認:** revisionがReadyになり、`mise run agentsview:cloudrun:status`が最新revisionに100% trafficを示す。

##### 作業7. Secret Managerへ最初のsecret versionを登録する

Cloud Run URLはまだ存在しないため、初回configだけplaceholderを使う。URL確定後の作業8で必ず置き換える。

```sh
export GCP_RUNTIME_SERVICE_ACCOUNT="agentsview-runtime@${GCP_PROJECT_ID}.iam.gserviceaccount.com"
export AGENTSVIEW_CLOUD_RUN_URL='https://invalid.example'
fnox exec -- mise run agentsview:cloudrun:secrets
```

Google Cloud Consoleの**Security > Secret Manager**で両secretを開き、Enabledなversionが1つあることを確認する。値そのものを表示する必要はない。deploy時にscriptが最新のENABLED versionを引いてnumeric versionとしてrevisionへ焼き込むため、version番号を手で控える必要はない。

**完了確認:** 両secretにEnabledなversionが1つある。

```sh
for secret in agentsview-pg-url agentsview-config-toml; do
  gcloud secrets versions list "$secret" --project="$GCP_PROJECT_ID" \
    --filter='state=ENABLED' --format='value(name)' | head -1
done
```

##### 作業8. clrndでCloud Run serviceを作り、Terraformでinvoker IAMを付ける

> **前提:**
>
> - `pg serve`は起動時にschema互換checkを行い、`sessions` tableが無いとlistenする前にexitする。read roleではmigrationを実行できないため、作業5の権限設定と`agentsview pg status`でtableが作られていることを先に確認する。まだ無い場合は作業9の`agentsview:cockroach:push:remote`を先に済ませる。
> - **Cloud Run imageのAgentsView versionは、CockroachDBへpushする側のversionと揃える。** viewerは自分より新しいdata versionのarchiveを開けず、read roleではmigrationもできないため起動に失敗する。push側を上げたら`config/agentsview/Dockerfile`の`FROM`も上げて再buildする。現在のDB側のdata versionは次で確認できる。
>
> ```sh
> agentsview --version   # push側のbinary
> ```

Cloud Run ServiceはTerraformではなくclrndが作る。まずmanifestとその参照先を検証する。`verify`はschemaをlocalで検証したうえで、runtime service account、secretとそのversion、Artifact Registry imageの実在をAPIで確認する。

```sh
mise run agentsview:cloudrun:verify
mise run agentsview:cloudrun:diff     # 初回はすべてが追加として表示される
mise run agentsview:cloudrun:deploy
```

image URIは作業6と同じ規則でcommitから組み立てられるため、`AGENTSVIEW_IMAGE`を手で設定する必要はない。digestなど別のURIをdeployする場合だけ明示する。

`deploy`はdiffを表示して確認を求め、適用後はrevisionがReadyになるまで待つ。rollout失敗時はnon-zeroで終了するため、失敗に気づかず次へ進むことはない。

clrndが作るserviceは**private**である。公開はinfraリポジトリが管理するTerraformのinvoker bindingで行う。serviceが存在した状態で、infraリポジトリ側の該当moduleに対して通常のplan／applyを実行する。

Cloud Run URLを取得し、placeholder configを実URLへ置き換えて新revisionを作る。revisionにはsecretのnumeric versionが焼き込まれているため、新versionを追加しただけでは切り替わらない。`deploy`が新しいversion番号でmanifestをrenderし、新revisionを作る（imageは変わらないので`AGENTSVIEW_SKIP_BUILD=1`でbuildを省く）。

```sh
export AGENTSVIEW_CLOUD_RUN_URL=$(gcloud run services describe ryo-agentsview \
  --project="$GCP_PROJECT_ID" --region="$GCP_REGION" --format='value(status.url)')
fnox exec -- mise run agentsview:cloudrun:secrets
AGENTSVIEW_SKIP_BUILD=1 mise run agentsview:cloudrun:deploy
```

Google Cloud Consoleの**Cloud Run > ryo-agentsview**で、region、1 CPU、512 MiB、min 0、max 2、runtime service account、Secret Manager参照を確認する。**Revisions**で最新revisionが100% trafficになっていることも確認する。同じ内容は`mise run agentsview:cloudrun:status`でも確認できる。

**完了確認:** 次がHTTPS URLを返し、未認証APIが401を返す。

```sh
mise run agentsview:cloudrun:status
curl -i "${AGENTSVIEW_CLOUD_RUN_URL}/api/v1/sessions"
```

##### 作業9. 小規模projectでpushとCloud Run検証を行う

各PCのlocal SQLite archiveがsource of truthなので、CockroachDBへは`agentsview pg push`で入れ直す。

まず対象projectを決める。`AGENTSVIEW_MIGRATION_PROJECTS`にはGoogle Cloud等のproject名ではなく、`agentsview projects --format json`に表示される既存のAgentsView projectから、session数の少ないものを1つ指定する。

```sh
agentsview projects --format json | jq -r '.[].name'
```

全PCの`agentsview pg push`、`pg watch`、cron／launchd／systemd timerを一時停止する。Atuinは別systemなので停止しない。停止確認後だけ次を実行する。

```sh
export AGENTSVIEW_MIGRATION_PROJECTS='<agentsview projectsで確認した実在名>'
fnox exec -- mise run agentsview:cockroach:push:remote -- --projects "$AGENTSVIEW_MIGRATION_PROJECTS"
fnox exec -- sh -c 'AGENTSVIEW_PG_URL="$AGENTSVIEW_COCKROACH_PUSH_PG_URL" AGENTSVIEW_PG_SCHEMA=agentsview agentsview pg status'
```

最初の`push`がCockroachDBの`agentsview` schemaにtableを作る。push userには`CREATE`があるため、この経路でだけschemaが作られる。read roleで動くCloud Run viewerは自分でschemaを作れないので、**viewerより先にpushを済ませる**。

`push`が`Pushing to PostgreSQL via the local daemon...`と表示するのは正常である。local daemonがSQLite archiveを保持しているため、CLIはpushをdaemonへ委譲する。接続先URLはCLI側で解決してdaemonへ渡すので、CockroachDBへ書かれる。daemonを介さず直接書きたい場合だけ`agentsview daemon stop`のうえ`AGENTSVIEW_NO_DAEMON=1`を使う。

認証と画面を確認する。

```sh
curl -i "${AGENTSVIEW_CLOUD_RUN_URL}/api/v1/sessions" # 401を期待
fnox exec -- sh -c 'curl -fsS \
  -H "Authorization: Bearer $AGENTSVIEW_AUTH_TOKEN" \
  "'"$AGENTSVIEW_CLOUD_RUN_URL"'/api/v1/sessions" >/dev/null'
```

UIではCloud Runの**Logs**または**Logging > Logs Explorer**を開き、resource typeをCloud Run Revision、service nameを`ryo-agentsview`に絞る。startup error、CockroachDB接続error、secret値、`token=`付きURLが記録されていないことを確認する。CockroachDB Consoleのcluster Metrics／Usageでstorage、RU、connection数を記録する。

**完了確認:** 上の`fnox exec -- sh -c 'AGENTSVIEW_PG_URL="$AGENTSVIEW_COCKROACH_PUSH_PG_URL" AGENTSVIEW_PG_SCHEMA=agentsview agentsview pg status'`が対象projectのsessionを報告し、認証済みAPI、session一覧、detail、analytics、usageが表示され、Cloud RunとCockroachDBにerrorがない。

##### 作業10. 全projectへ広げて運用を始める

1. 全PCのpush／watch／timerを停止し、停止した端末一覧とUTC時刻を記録する。
2. 各PCで残りの全projectを`agentsview:cockroach:push:remote`する（`--projects`を付けなければ全project）。
3. remoteの`fnox exec -- sh -c 'AGENTSVIEW_PG_URL="$AGENTSVIEW_COCKROACH_PUSH_PG_URL" AGENTSVIEW_PG_SCHEMA=agentsview agentsview pg status'`とCloud Run viewerで、想定するsessionが揃っていることを確認する（`agentsview:cockroach:status`はlocal containerを見るtaskなので、ここでは使わない）。
4. 各PCの通常taskを`agentsview:cockroach:push:remote`へ切り替え、小さいprojectから再開する。
5. Cloud Runを再度smoke testする。
6. 数日はCloud Run error、CockroachDBのRU／storage、backupを毎日確認する。

```sh
fnox exec -- mise run agentsview:cockroach:push:remote
fnox exec -- sh -c 'AGENTSVIEW_PG_URL="$AGENTSVIEW_COCKROACH_PUSH_PG_URL" AGENTSVIEW_PG_SCHEMA=agentsview agentsview pg status'
fnox exec -- mise run agentsview:cockroach:merge
mise run agentsview:cockroach:dump:local
```

**完了確認:** 全PCがCockroachDBへpushし、Cloud Run viewerとbackup／restoreが成功する。

### AgentsView appの実行基盤はどれを選ぶか

調査日: **2026-09-02**

#### 結論

この用途では、**Cloud Runを継続するのが第一候補**。Fly.ioよりログの検索・絞り込み・保持が扱いやすく、現在の実装をそのまま利用できる。個人用AgentsViewは常時接続を必要とせず、閲覧時だけ起動できるため、Cloud Runのscale-to-zeroと相性がよい。

「管理画面の分かりやすさ」を最優先してGoogle Cloud自体を避けたいなら、**Northflank Developer Sandboxを第二候補としてPoC**する。ただしDeveloper Sandboxは本番SLAを期待する基盤ではなく、無料枠やresource planの変更リスクがCloud Runより高い。単純なスペック表だけでNorthflankへ即移行せず、cold start、ログ保持期間、CockroachDBへのlatencyを実測してから決める。

#### 比較表

無料枠は予告なく変わる。契約・移行直前に各公式Pricingを再確認する。ここでいう「スペック」は無料quotaまたは選択可能resourceの上限であり、専有CPU性能を保証しない。

|  順位 | 基盤                                                                                            | 無料computeの目安                                                                  | ログの使いやすさ                                                                            | AgentsViewとの相性                                                          | 判定                    |
| ----: | ----------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- | ----------------------- |
| **1** | [Google Cloud Run](https://cloud.google.com/run/pricing)                                        | 月180,000 vCPU秒、360,000 GiB秒、200万request。現在は1 vCPU／512 MiB、min 0、max 2 | Cloud Run画面、Logs Explorer、CLI tail／read。構造化JSON、severity、request traceで検索可能 | 既存image／Secret Manager／deploy taskを実装済み。scale-to-zero可能         | **採用**                |
| **2** | [Northflank Developer Sandbox](https://northflank.com/pricing)                                  | Sandbox内のservice／CPU／memory quota。現行consoleで利用可能resource planを要確認  | app、build、deployment、logが一つのproject UIにまとまる                                     | OCI imageとsecretを登録しやすい。無料Sandboxの継続性・SLAは弱い             | **UI重視のPoC候補**     |
| **3** | [Azure Container Apps Consumption](https://azure.microsoft.com/pricing/details/container-apps/) | Consumptionの月次無料grantは公式Pricingで移行直前に確認                            | Portal／CLIでsystem logとconsole logを分離してlive stream可能                               | scale-to-zeroとsecret対応。Cloud Runから移す利益が小さく、Azure構築が増える | 既にAzureを使う場合のみ |
| **4** | [Koyeb Free](https://www.koyeb.com/pricing)                                                     | Free instanceは小さいCPU／memory枠。現行instance表を要確認                         | service画面でruntime logを見やすい                                                          | deployは簡単だが、CPU余裕とcold startはCloud Runより不利                    | hobby／検証用           |
| **5** | [Render Free](https://render.com/docs/free)                                                     | Free web service。idle時のspin-downや月間利用条件あり                              | dashboardからdeploy／runtime logを確認しやすい                                              | 操作は簡単だが、cold startと無料resourceが弱い                              | hobby／fallback         |
| **6** | Oracle Always Free VM                                                                           | VM quota内ならPaaSより大きいCPU／RAMを取れる場合がある                             | journald、rotation、検索、alertをすべて自分で構築                                           | raw specは強いが、今回避けたい運用・ログ監視負担が最大                      | **不採用**              |

#### Cloud Runを選ぶ理由

1. **ログ監視がFly.ioより明確**: containerのstdout／stderrはCloud Loggingへ自動送信される。Cloud Run service画面で直近ログ、Logs Explorerで期間・severity・revision・文字列を絞り込める。
2. **CLIでも読める**: browserを開かず、次のcommandで直近ログと追従表示を使える。

   ```sh
   gcloud run services logs read ryo-agentsview \
     --project="$GCP_PROJECT_ID" --region="$GCP_REGION" --limit=100

   gcloud beta run services logs tail ryo-agentsview \
     --project="$GCP_PROJECT_ID" --region="$GCP_REGION"
   ```

   `logs tail`がcomponent不足を返す場合は、gcloudが案内するlog-streaming componentを追加する。CIでは追従表示を使わず、終了する`logs read`だけを使う。

3. **無料ログ枠に余裕がある**: [Cloud Logging pricing](https://cloud.google.com/logging/pricing)は通常log storageについて最初の50 GiB／project／月を無料とし、30日までの保存をingestion料金に含める。個人用AgentsViewのapp logは通常この規模を大幅に下回る。ただしaudit／network logや同一projectの他serviceも合算して監視する。
4. **必要時だけ高いresourceを使える**: 無料枠は固定の低spec VMを1か月占有する方式ではなく、request処理中のvCPU秒／GiB秒に充当される。現在の1 vCPU／512 MiBで不足したら、memoryを1 GiBへ上げて実測できる。ただし1 GiBは無料memory秒を2倍消費する。
5. **既存実装を再利用できる**: build、Secret Manager mount、read-only CockroachDB URL、min 0／max 2、deploy taskが既にこのrepositoryにある。別PaaSへ移るとsecret、domain、health check、logging、rollbackをもう一度検証する必要がある。

#### Cloud Runの弱点と対策

| 弱点                                               | 対策                                                                                                      |
| -------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Google Cloud Consoleは機能が多く、最初は画面が複雑 | 日常操作を`gcloud run services logs read`、`logs tail`、`mise run agentsview:cloudrun:deploy`へ限定する   |
| scale-to-zero後にcold startがある                  | 個人viewerでは許容する。常時`min=1`にはせず無料を維持する                                                 |
| CockroachDBへの通信はexternal egress               | 同一または近いregionを選び、Cloud BillingとCockroachDB Consoleの転送量を監視する                          |
| `--allow-unauthenticated`でURL自体は公開           | AgentsViewの`require_auth=true`と長いbearer tokenを維持し、未認証APIが401になることをdeployごとに確認する |
| Logs Explorerのqueryに慣れが必要                   | service名とseverityを固定したsaved queryを作り、error alertだけ先に設定する                               |

推奨saved query:

```text
resource.type="cloud_run_revision"
resource.labels.service_name="ryo-agentsview"
severity>=ERROR
```

最低限、次をalert／budget対象にする。

- Cloud Run revisionの5xx response
- container startup失敗とCockroachDB接続失敗
- request latencyのp95
- instance countとbillable instance time
- Cloud Logging ingestion量
- CockroachDB RU、storage、connection数

#### Northflankへ変更する判断基準

次をすべて満たす場合だけ、Cloud RunからNorthflankへ移す価値がある。

1. 現行Developer SandboxでAgentsView containerに512 MiB以上を割り当てられる。
2. idle／sleep後の起動時間がCloud Runより短い、または許容範囲である。
3. runtime logの保持期間、検索、downloadが必要条件を満たす。
4. CockroachDB regionへのp95 latencyとegress条件がCloud Run以下である。
5. 無料枠超過時が自動課金、停止、削除のどれになるか確認した。
6. `require_auth`、secret file mount相当、read-only DB URL、rollback用旧revisionを再現できる。

NorthflankはUIの分かりやすさでは魅力があるが、今回の目的は「無料・ログ改善・十分なspec・安全な移行」を同時に満たすこと。**現状ではCloud Runのままログ操作をCLI／saved queryへ整備する方が、再移行より低リスク**である。

### 0. 変更前の安全確認

1. 各PCのlocal SQLite archiveがsource of truthである。CockroachDBはそこからの派生なので、まずlocal archiveが健全であることを確認する。

```sh
agentsview projects --format json | jq -r '.[] | "\(.name)\t\(.session_count // "?")"'
```

2. 既にCockroachDBを使っている場合は、現在の件数を控えておく。作業後の比較対象になる。

```sh
fnox exec -- sh -c 'AGENTSVIEW_PG_URL="$AGENTSVIEW_COCKROACH_PUSH_PG_URL" AGENTSVIEW_PG_SCHEMA=agentsview agentsview pg status'
```

3. local CockroachDBへ統合backupを作れる状態にしておく。CockroachDBとlocal archiveの両方をまとめたdumpが手元に残る。

```sh
fnox exec -- mise run agentsview:cockroach:merge
mise run agentsview:cockroach:dump:local
```

4. そのbackupをlocal CockroachDBへrestoreできることを確認する。backup fileを作っただけでは合格にしない。

```sh
bash ~/.config/agentsview/scripts/localdb.sh restore
```

### 1. CockroachDBの権限設計を決める

Basic cluster、database、owner／push／read userは[`ryo246912/infra`](https://github.com/ryo246912/infra)リポジトリのTerraformで作成する。Terraformは10 GiB storage／5,000万RUのusage limitも設定し、意図しない有料利用を防ぐ。passwordはuserごとに異なるrandom valueを用意する。

CockroachDB Terraform providerはdatabase内のschema／table権限を管理しないため、AgentsViewのschema bootstrap後に次だけSQL consoleまたはowner接続で実行する。CockroachDB versionによって`ALL TABLES IN SCHEMA`／default privilegeの対応が異なる場合は、Consoleが示す現行syntaxに合わせる。

```sql
REVOKE admin FROM agentsview_push, agentsview_read;
GRANT USAGE ON SCHEMA agentsview TO agentsview_read;
GRANT CREATE, USAGE ON SCHEMA agentsview TO agentsview_push;
GRANT SELECT ON ALL TABLES IN SCHEMA agentsview TO agentsview_read;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA agentsview TO agentsview_push;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA agentsview TO agentsview_push;
ALTER DEFAULT PRIVILEGES FOR ROLE agentsview_owner IN SCHEMA agentsview
  GRANT SELECT ON TABLES TO agentsview_read;
ALTER DEFAULT PRIVILEGES FOR ROLE agentsview_owner IN SCHEMA agentsview
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO agentsview_push;
ALTER DEFAULT PRIVILEGES FOR ROLE agentsview_owner IN SCHEMA agentsview
  GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO agentsview_push;
ALTER DEFAULT PRIVILEGES FOR ROLE agentsview_push IN SCHEMA agentsview
  GRANT SELECT ON TABLES TO agentsview_read;
```

CockroachDB CloudがConsole／APIで作成するSQL userは初期状態で`admin` roleを持つため、上記の`REVOKE`は省略しない。`GRANT`は権限を追加するだけで、`admin`から継承した全権限を縮小しない。実際の適用とread-only検証の手順は作業5に記載している。

`terraform apply`後、`sslmode=verify-full`を含む3本のconnection URLをBitwarden Secrets Managerへ登録する。

| secret名                            | user               | 用途                            |
| ----------------------------------- | ------------------ | ------------------------------- |
| `AGENTSVIEW_COCKROACH_OWNER_PG_URL` | `agentsview_owner` | schema bootstrap／migrationのみ |
| `AGENTSVIEW_COCKROACH_PUSH_PG_URL`  | `agentsview_push`  | 各PCの`pg push`                 |
| `AGENTSVIEW_COCKROACH_READ_PG_URL`  | `agentsview_read`  | Cloud Run viewer                |

### 2. Google Cloud／CockroachDBの基盤とCloud Runのdeploy分離

**基盤のTerraformコードは[`ryo246912/infra`](https://github.com/ryo246912/infra)リポジトリに存在する。** このdotfilesリポジトリからはterraformを実行しない。infraリポジトリのTerraformは次を一括管理する。

- Google Cloud API有効化、Artifact Registry repository
- Cloud Run runtime service account
- Secret Managerのsecret containerとruntime IAM（secret value／versionはstateへ保存しない）
- Cloud Run invoker IAM（`allUsers`向けpublic invoker binding。Service本体はclrndが所有し、Terraformは管理しない）
- CockroachDB Cloud Basic cluster、database、owner／push／read SQL user

このdotfilesリポジトリが引き続き担当するのは、CockroachDBへのdata同期（3節・4節）と、clrndによるCloud Run app deploy（このあと）だけである。基盤のprovisioning・変更手順はinfraリポジトリのrunbookを参照する。

#### 2.0 Terraform resourceの意味

infraリポジトリのTerraformは「永続的な基盤」を管理し、Cloud Run自体のapp deployは管理しない（deployはclrndが行う）。各resourceの役割は次のとおり。

| Terraform resource                                  | コード上の主要設定                              | 作成されるもの／必要な理由                                                                                                                                  |
| --------------------------------------------------- | ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `google_project_service.required`                   | `gcp_apis.tf`のAPI名setを`for_each`             | Cloud Run、Artifact Registry、Cloud Build、Secret Manager、IAM、STS等のGoogle Cloud APIをprojectで有効化する。APIを使う前提条件であり、app revisionではない |
| `data.google_project.current`                       | `gcp_project_id`からprojectを参照               | project numberを取得し、Cloud Buildで使われ得るGoogle管理service account名を組み立てる。resourceは新規作成しない                                            |
| `google_artifact_registry_repository.agentsview`    | `us-west2`、Docker format                       | AgentsView container imageを保存するrepository。ECR repositoryに相当する                                                                                    |
| `google_artifact_registry_repository_iam_member.*`  | runtime=`reader`、Cloud Build／deploy=`writer`  | runtimeはimage pullだけ、build／deploy主体はpushできるよう最小権限を分離する                                                                                |
| `google_service_account.runtime`                    | `agentsview-runtime`                            | Cloud Run containerが実行時に使うidentity。Secret Managerを読むがdeployはしない。ECS task roleに近い                                                        |
| `google_secret_manager_secret.pg_url`               | secret containerのみ                            | CockroachDB read-only URLの入れ物。値／versionはTerraformへ入れず別taskで追加する                                                                           |
| `google_secret_manager_secret.config`               | secret containerのみ                            | `/etc/agentsview/config.toml`としてmountするAgentsView configの入れ物                                                                                       |
| `google_secret_manager_secret_iam_member.runtime_*` | `secretAccessor`                                | runtimeだけがDB URL／configを読めるようにする                                                                                                               |
| `cockroach_cluster.agentsview`                      | GCP、Basic、`us-west2`、10 GiB／5,000万RU limit | AgentsView用CockroachDB cluster本体。persistent dataを持つためdelete protectionを有効にする                                                                 |
| `cockroach_database.agentsview`                     | database名`agentsview`                          | app schemaを格納するlogical database                                                                                                                        |
| `cockroach_sql_user.owner`                          | owner password                                  | schema bootstrap／migration専用user                                                                                                                         |
| `cockroach_sql_user.push`                           | push password                                   | 各PCからsessionを送るuser。app viewerとは分離する                                                                                                           |
| `cockroach_sql_user.read`                           | read password                                   | Cloud Run viewer用user。後続SQLでSELECTだけを付与する                                                                                                       |
| `google_cloud_run_v2_service_iam_member.public`     | `allUsers` + `roles/run.invoker`                | Cloud Run URLへの未認証到達を許可する。AgentsView自身のbearer認証は別途維持する。clrndはIAMを扱わないため、この1件だけCloud Run側に残す                     |

**deploy用service accountとGitHub Workload Identity連携もこの表にない。** GitHub ActionsからTerraformやCloud Run deployを行っていない（`.github/workflows/`に残るのはAtuinのFly.io deployだけ）ため、`agentsview-deploy` service account、そのproject IAM、`secretVersionAdder`、Workload Identity Pool／Providerはいずれも使われていなかった。使わないidentityを置くと権限の棚卸し対象が増えるだけなので削除した。build・deploy・secret登録はoperator自身の認証情報（`gcloud auth login`）で実行する。将来CIから実行する場合はWIFごと作り直す。

**Cloud Run Service本体(`google_cloud_run_v2_service.agentsview`)はこの表にない。** 2.0.2のとおりclrndが所有するため、Terraformコードから削除した。表に残る`google_cloud_run_v2_service_iam_member.public`だけはCloud Run resourceを参照せず、service名と`local.region`を直接指定するので、Terraform stateはCloud Run Serviceに依存しない。

Cloud Run service名はmanifest・`clrnd.yml`・infraリポジトリのTerraformの3箇所で一致している必要がある。image URIとSecret Managerのversionはclrnd manifest側で解決するため、Terraform変数としては扱わない。Cloud Run URLはTerraform outputではなく`clrnd status`または`gcloud run services describe`から取得する。

#### 2.0.1 ECS + ecspressoに相当するCloud Runの分離

Cloud Runにはoperatorが作成・維持するECS cluster相当resourceがない。Google管理のregional control plane上に**Service**を作成し、templateを更新するたびにimmutableな**Revision**が作られる。

| AWS                        | Cloud Runで近いもの                                                                    |
| -------------------------- | -------------------------------------------------------------------------------------- |
| ECS cluster                | 直接の相当物なし。project、region、API有効化が実行基盤の境界                           |
| ECR repository             | Artifact Registry repository                                                           |
| task role／execution role  | Cloud Run runtime service accountとdeploy service account                              |
| task definition            | Cloud Run Service内のrevision template                                                 |
| ECS Service                | Cloud Run Service                                                                      |
| ALB／target group          | Cloud Run管理のHTTPS endpointとtraffic split                                           |
| ecspresso deploy／rollback | `clrnd deploy`／`clrnd rollback`、または`gcloud run services replace`／traffic command |

したがって採用した分離は、**infraリポジトリのTerraformがAPI、Artifact Registry、runtime service account、Secret Manager、CockroachDBを管理し、clrndがCloud Run Service／Revision／trafficを管理する**形である。Cloud Run Serviceを空の「cluster」としてTerraformで先に作り、後から別toolが同じService templateを管理する構成にはしない。同じresourceをTerraformとclrndの両方が所有すると、次回`terraform apply`がclrndのdeployを差し戻す競合を起こす。

#### 2.0.2 `clrnd`によるdeploy分離（採用済み）

[`masasuzu/clrnd`](https://github.com/masasuzu/clrnd)をv0.5.0でpinして採用し、Cloud Run Serviceのownershipをclrndへ移した。TerraformコードからCloud Run Service resourceを削除済みで、**同じresourceを2つのtoolが所有する状態は作らない**。

| 所有者                         | 対象                                                                                                                                  |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------- |
| Terraform（`infra`リポジトリ） | Google Cloud API有効化、Artifact Registry、runtime service account、Secret Manager container／IAM、CockroachDB、Cloud Run invoker IAM |
| clrnd（このリポジトリ）        | Cloud Run Service定義（image、CPU／memory、concurrency、timeout、scaling、環境変数、Secret Manager参照）、Revision、traffic、rollback |

ecspressoとの対応は`verify`／`diff`／`deploy`／`rollback`がほぼそのまま対応する。deploy後はrevisionがReadyになるまで待ち、rollout失敗時はnon-zeroで終了するのでCIでも使える。

mise taskは次を追加した。いずれもrepository rootでも、mise dotfiles適用後の`~/.config/agentsview`だけがある環境でも動作する。

| task                            | 内容                                                                     |
| ------------------------------- | ------------------------------------------------------------------------ |
| `agentsview:cloudrun:build`     | commitでtagを固定してArtifact Registryへimageをbuild                     |
| `agentsview:cloudrun:verify`    | manifestのschema検証と、service account／secret version／imageの実在確認 |
| `agentsview:cloudrun:render`    | templateを展開したmanifestを表示（APIへ接続しない）                      |
| `agentsview:cloudrun:diff`      | live serviceとmanifestの差分                                             |
| `agentsview:cloudrun:deploy`    | build → verify → deploy → rollout待ち                                    |
| `agentsview:cloudrun:status`    | Ready状態、traffic split、URL                                            |
| `agentsview:cloudrun:revisions` | revision一覧とtraffic share                                              |
| `agentsview:cloudrun:refresh`   | 定義を変えずに新revisionを作る（containerの再起動）                      |
| `agentsview:cloudrun:rollback`  | 直前のrevisionへtrafficを戻す                                            |

共通処理（project／region／service名の解決、image URIの組み立て、secret versionのpin、Cloud Build、clrnd実行）はhidden taskの`agentsview:cloudrun:_lib`が持つ。このtaskは関数定義を標準出力へ出すだけで、各taskが先頭で`eval "$(mise run agentsview:cloudrun:_lib)"`して読み込む。設定の解決は1箇所にしかない。

この形にしているのは、**miseがtaskへ渡した追加引数をscript末尾へ文字列として連結する**ためである。`"$@"`は常に空になり、子taskへ引数を渡す方式は成立しない。

```console
$ mise run t -- --projects resume     # run = 'printf "ARGS>"; printf " [%s]" "$@"'
ARGS> []--projects resume
```

そのため引数は`usage` fieldで受け取る。miseはshell quote済みの1行を`usage_args`に入れるので、`eval "set -- ${usage_args:-}"`で元のargvへ戻す。空白や引用符を含む引数も保持される。tera の`{{arg()}}`でも同じことはできるが、mise 2027.5.0で削除予定の警告が出るため使わない。

採用にあたって前提にした制約は次のとおり。

- **IAMはclrnd管理外。** `allUsers`のinvoker bindingはinfraリポジトリのTerraformに残す。clrndが作るserviceは常にprivateなので、初回は「clrnd deployでserviceを作る → infraリポジトリでTerraform applyしてinvoker bindingを付ける」の順序になる。
- **manifestはGo templateであり、実行可能な入力として扱う。** 任意の環境変数を読めるため、fork PRのmanifestをproduction credentialでrender／deployしない。今回のmanifestは`must_env`で`GCP_RUNTIME_SERVICE_ACCOUNT`と`AGENTSVIEW_IMAGE`だけを読み、secret値は展開せずSecret Manager参照だけを書く。
- **`diff`はserver defaultの解決にdry-run updateを使うため、read-only権限では動かない。** read-only credentialで確認する場合だけ`--no-server-defaults`を付ける。
- **secret versionはnumericへpinする。** Cloud Runはsecret参照をinstance起動時に解決するため、`latest`のままだと同じrevisionのinstance同士が別の値を読み、rollbackしても当時の値を再現できない。mise taskはmanifestをrenderするmode（`verify`／`render`／`diff`／`deploy`）でだけ最新のENABLED versionをSecret Managerから引き、その番号をrevisionへ焼き込む。古いversionを意図的に使う場合は`AGENTSVIEW_PG_URL_SECRET_VERSION`／`AGENTSVIEW_CONFIG_SECRET_VERSION`を明示する。**新しいsecret versionを反映するのは`deploy`であり、`refresh`ではない**（`refresh`はliveの定義をそのまま再適用するため、pinされた古い番号を持ち回る）。
- **image tagはcommitで固定する。** `gcloud builds submit --tag`は同じtagを上書きするため、`agentsview:0.38.1`のような可変tagのままだと、同じURIが時期によって別のartifactを指し、CIが検証したimageと手元deployのimageがずれ得る。taskは`<upstream version>-<commit>`をtagにし、CIでは`GITHUB_SHA`を使う。digestを直接指定する場合は`AGENTSVIEW_IMAGE`で上書きする。
- **v0系のthird-party tool。** version pinを必ず維持し、bumpするときは`verify`→`diff`→`deploy`→`rollback`をrehearsalしてから上げる。

#### 2.0.3 clrnd manifestの各設定

`config/agentsview/cloudrun-service.yaml`の設定は、以前Terraformの`google_cloud_run_v2_service`が持っていた値と1対1で対応する。

| manifestの位置                                                          | 値                                                                         | 意味／旧Terraform属性                                                                            |
| ----------------------------------------------------------------------- | -------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `metadata.name`                                                         | `ryo-agentsview`                                                           | service名。`clrnd.yml`の`service`とTerraformの`local.cloud_run_service_name`に一致させる         |
| `metadata.annotations."run.googleapis.com/ingress"`                     | `all`                                                                      | 旧`ingress = "INGRESS_TRAFFIC_ALL"`                                                              |
| `spec.template.metadata.annotations."autoscaling.knative.dev/minScale"` | `0`                                                                        | 旧`scaling.min_instance_count`。idle時は0まで縮む                                                |
| 同`maxScale`                                                            | `2`                                                                        | 旧`scaling.max_instance_count`。無料枠を超える暴走を防ぐ                                         |
| 同`run.googleapis.com/cpu-throttling`                                   | `true`                                                                     | 旧`resources.cpu_idle = true`                                                                    |
| 同`run.googleapis.com/startup-cpu-boost`                                | `true`                                                                     | 旧`resources.startup_cpu_boost = true`                                                           |
| `spec.template.spec.serviceAccountName`                                 | `{{ must_env "GCP_RUNTIME_SERVICE_ACCOUNT" }}`                             | Terraform outputのruntime service account。deploy権限は持たない                                  |
| `spec.template.spec.containerConcurrency`                               | `20`                                                                       | 旧`max_instance_request_concurrency`                                                             |
| `spec.template.spec.timeoutSeconds`                                     | `60`                                                                       | 旧`timeout = "60s"`                                                                              |
| `containers[].image`                                                    | `{{ must_env "AGENTSVIEW_IMAGE" }}`                                        | 旧`var.agentsview_image`。既定値は`<upstream version>-<commit>`（例`0.38.1-e310d8af1f32`）       |
| `containers[].ports`                                                    | `http1` / `8080`                                                           | 旧`ports.container_port`                                                                         |
| `containers[].resources.limits`                                         | `cpu: "1"` / `memory: 512Mi`                                               | 旧`resources.limits`                                                                             |
| `containers[].env`                                                      | `PG_SERVE`／`AGENTSVIEW_DISABLE_UPDATE_CHECK`／`AGENTSVIEW_PG_SCHEMA`      | 旧`env`ブロックと同じ非secret値                                                                  |
| `containers[].env[].valueFrom.secretKeyRef`                             | `agentsview-pg-url` / `{{ must_env "AGENTSVIEW_PG_URL_SECRET_VERSION" }}`  | 旧`value_source.secret_key_ref` + `var.pg_url_secret_version`。read-only CockroachDB URL         |
| `volumes[].secret`                                                      | `agentsview-config-toml`（version pin付き）→ `/etc/agentsview/config.toml` | 旧`volumes.secret` + `volume_mounts` + `var.config_secret_version`                               |
| `spec.traffic`                                                          | `latestRevision: true` / 100%                                              | 最新revisionへ100%。`clrnd rollback`はここをrevision名へpinし、`clrnd traffic --to-latest`で戻す |

manifestはGo templateとして必ずrenderされるため、上記2箇所以外に`{`を2つ並べた表記を書かない。書く必要がある場合はclrnd READMEのescape記法を使う。

#### 2.1 初回provisioningの流れ

state bucketの作成、`terraform init`／`plan`／target applyによる基盤構築、CockroachDB service accountのAPI key発行はすべてinfraリポジトリのrunbookに従う。このdotfilesリポジトリ側で行うのは、基盤ができたあとのimage buildとCloud Run deployだけである。

```sh
# 1. infraリポジトリ側でGoogle Cloud API／Artifact Registry／runtime service account／
#    Secret Manager container／CockroachDB cluster・database・SQL userをapplyする
#    （Cloud Run invoker bindingはclrndがserviceを作ったあとに回す。手順は次項）

# 2. このリポジトリで最初のimageをbuild
mise run agentsview:cloudrun:build

# 3. CockroachDBのread-only URLとAgentsView configをSecret Managerへ登録する
#    （初回だけplaceholder URLを使い、service作成後に実URLへ更新する）
export GCP_RUNTIME_SERVICE_ACCOUNT="agentsview-runtime@${GCP_PROJECT_ID}.iam.gserviceaccount.com"
export AGENTSVIEW_CLOUD_RUN_URL='https://invalid.example'
fnox exec -- mise run agentsview:cloudrun:secrets

# 4. clrndからCloud Run Serviceを作る（Terraformはこの時点でServiceを作らない）
mise run agentsview:cloudrun:verify
mise run agentsview:cloudrun:deploy

# 5. infraリポジトリ側でCloud Run invoker binding（allUsers）をapplyし、serviceを公開する

# 6. 実URLを取得してconfig secretを更新し、新revisionへ反映する
export AGENTSVIEW_CLOUD_RUN_URL=$(gcloud run services describe ryo-agentsview \
  --project="$GCP_PROJECT_ID" --region="$GCP_REGION" --format='value(status.url)')
fnox exec -- mise run agentsview:cloudrun:secrets
AGENTSVIEW_SKIP_BUILD=1 mise run agentsview:cloudrun:deploy
```

Cloud Runのmin 0／max 2、1 vCPU／512 MiBは`mise run agentsview:cloudrun:diff`と`clrnd status`で確認する。CockroachDB clusterが`Basic`でReadyになっていること、SQL Users一覧などはCockroachDB Consoleかinfraリポジトリのoutputで確認する。

#### 2.4 deploy方法を確認する

初回構築とsecret version追加は手元で行い、通常のapp deployはrepository rootから次を実行する。Terraformは基盤変更のときだけ実行する。

```sh
mise run agentsview:cloudrun:diff     # 適用前に差分を読む
mise run agentsview:cloudrun:deploy   # build → verify → deploy → rollout待ち
mise run agentsview:cloudrun:status
```

rollbackとtraffic操作もclrnd側で行う。`rollback`はtemplateを変えずtrafficだけを戻すため、新revisionは作られない。

```sh
mise run agentsview:cloudrun:revisions
mise run agentsview:cloudrun:rollback              # 直前のrevisionへ戻す
mise run agentsview:cloudrun:rollback -- --revision ryo-agentsview-00006-def
```

このrepositoryには現時点でCloud Run用GitHub Actions workflowを含めていない。CIへ載せる場合は`mise run agentsview:cloudrun:deploy -- --auto-approve`を実行する形になる（taskへ渡した引数はそのまま`clrnd deploy`へ渡る）。image tagはGitHub Actionsが渡す`GITHUB_SHA`から組み立てられるので、workflow側でimage URIを組み立てる必要はない。

このときsecret versionの解決に注意する。taskは既定で最新のENABLED versionをSecret Managerから引くが、それには`secretmanager.versions.list`が要る。CI用のidentityへ`secretVersionAdder`だけを与えた場合、versionを追加できても一覧できない。次のどちらかを選ぶ。

- secret登録stepが返したversion番号を`AGENTSVIEW_PG_URL_SECRET_VERSION`／`AGENTSVIEW_CONFIG_SECRET_VERSION`としてdeploy stepへ渡す（追加の権限が不要で、deployするversionをCI側が確定できる）。
- 2つのsecretに対して`roles/secretmanager.viewer`を追加し、taskに引かせる。metadataのみのroleなのでsecret値は読めない。

権限不足のまま実行した場合、taskはgcloudのerrorに続けてこの2択を表示して停止する。

**現時点ではdeploy用service accountもWorkload Identity連携もTerraformに存在しない。** CIから実行していないためである（2節参照）。CIへ載せるときは、deploy service account、そのproject IAM、Workload Identity Pool／Provider、state bucketへの`roles/storage.objectAdmin`をinfraリポジトリ側でまとめて作り直す。service-account key JSONは作らずGitHub OIDC／WIFを使う。

### 3. CockroachDB schemaをbootstrapしてlocalからpush

**方針: local archiveからpushして作る。** AgentsViewのlocal SQLite archiveが各PCのsource of truthであり、CockroachDBはそこからの派生である。したがって他のDBからdump／restoreするのではなく、各PCから`agentsview pg push`で入れ直す。

#### 3.1 小さいprojectでbootstrap

`AGENTSVIEW_MIGRATION_PROJECTS`には、Google Cloud等のproject名ではなく`agentsview projects --format json`に表示される既存のAgentsView projectから、最初に試すsession数の少ないものを1つ指定する。任意の`small-project`という名前を新規作成する意味ではない。候補一覧と選び方は作業5の手順を参照する。

```sh
export AGENTSVIEW_MIGRATION_PROJECTS='<agentsview projectsで確認した実在名>'
fnox exec -- mise run agentsview:cockroach:push:remote -- --projects "$AGENTSVIEW_MIGRATION_PROJECTS"
```

最初の`push`が次を行う。

1. `agentsview` schemaとtableをCockroachDBに作成する（push userの`CREATE`が必要）。
2. 指定projectのsessionをlocal archiveからCockroachDBへ書き込む。
3. data versionを記録する。以降のviewer imageはこのversion以上でなければ起動しない。

`--no-vectors`はtaskが常に付ける。CockroachDBはpgvectorを持たないため、vectorは押し込まない。

#### 3.2 pushがdaemon経由になることについて

`push`は`Pushing to PostgreSQL via the local daemon...`と表示する。これは異常ではない。local daemon（背景で動くAgentsView server）がSQLite archiveを排他的に保持しているため、CLIは自分で書かずdaemonへ`POST /api/v1/push/pg`で委譲し、進捗をstreamで受け取る。

接続先はCLI側で解決してrequest bodyでdaemonへ渡すため、`AGENTSVIEW_PG_URL`に指定したCockroachDBへ書かれる。daemonが別のDBへ書くことはない。

daemonを介さず直接書きたい場合だけ次を使う。

```sh
agentsview daemon stop
AGENTSVIEW_NO_DAEMON=1 fnox exec -- mise run agentsview:cockroach:push:remote -- --projects '<project>'
```

#### 3.3 内容を照合

```sh
fnox exec -- sh -c 'AGENTSVIEW_PG_URL="$AGENTSVIEW_COCKROACH_PUSH_PG_URL" AGENTSVIEW_PG_SCHEMA=agentsview agentsview pg status'
```

CockroachDB側の件数はowner／read接続で直接確認できる。

```sql
SELECT count(*) FROM agentsview.sessions;
SELECT count(*) FROM agentsview.messages;
```

実際のtable名は次で確認する。

```sql
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'agentsview'
ORDER BY table_name;
```

比較対象はlocal archiveである。`agentsview projects --format json`のsession数と、Cloud Run viewerに表示される件数が一致することを確認する。

semantic／hybrid searchを利用している場合、CockroachDBではpgvectorが使えないためここで中止する。利用しない場合は、vector searchが`501 Not Available`になる機能差を受け入れて先へ進む。

### 4. local dataとCockroachDBのpush／pull

#### 結論: pushは可能、DBからlocalへのpullは提供されない

AgentsViewの同期元はlocal databaseではなく、各PCにあるsession fileとAgentsViewのlocal SQLite indexである。`agentsview pg push`は、local sessionを同期してからshared databaseへupsertする**一方向同期**であり、shared databaseからlocal SQLite／session fileへ戻す`pg pull` commandはない。

CockroachDBはPostgreSQL wire protocolで接続でき、AgentsView 0.38.1はCockroachDBをshared databaseとして扱える。このrepositoryでは次の経路を採用する。

```text
各PCのsession file + local SQLite
    │
    │ agentsview pg push（public TLS、push role）
    ▼
CockroachDB Cloud Basic
    │                                │
    │ SELECTのみ（read role）        │ psql（data-only／column INSERT、push role）
    ▼                                ▼
Cloud Run上のagentsview pg serve     local CockroachDB（single-nodeのcontainer）
                                     │
                                     │ agentsview pg serve（mise run agentsview:serve:cockroach）
                                     ▼
                                     手元のviewer／SQL
```

差分pushは各PCからCockroachDBのTLS endpointへ直接送る。proxyは介さない。

```sh
# 接続とwatermarkを確認
fnox exec -- sh -c 'AGENTSVIEW_PG_URL="$AGENTSVIEW_COCKROACH_PUSH_PG_URL" AGENTSVIEW_PG_SCHEMA=agentsview agentsview pg status'

# まず1 projectだけ
fnox exec -- mise run agentsview:cockroach:push:remote -- --projects '<project>'

# 差分を全projectへ反映
fnox exec -- mise run agentsview:cockroach:push:remote

# schema resetや内容修復後に限り全件を再送
fnox exec -- mise run agentsview:cockroach:push:remote -- --full --no-vectors
```

`agentsview:cockroach:push:remote` taskは常に`--no-vectors`を追加し、CockroachDBに送る対象をsession contentへ限定する。AgentsViewはDB vendorだけを見てvector phaseを自動停止しないため、taskを介さず直接実行するときも`--no-vectors`または`push_vectors=false`を必ず指定する。incremental watermarkは接続target／project filterごとにlocal保存される。初回CockroachDB pushは必ず小さいprojectで確認してから広げる。

#### 定期 push（launchd / systemd timer で 15 分ごと）

各PCから手動で`mise run agentsview:cockroach:push:remote`を都度叩く代わりに、mise bootstrapのuser service（macOS: LaunchAgent / Linux: systemd user timer）で15分ごとに自動pushできる。bootstrapのuser service機構そのものは[docs/mise.md](./mise.md)を参照。

実体は非対話task`agentsview:cockroach:push:daemon`（`config/mise/tasks/agentsview.toml`）。pushは`agentsview:cockroach:push:remote`と同じ（fnoxで`AGENTSVIEW_COCKROACH_PUSH_PG_URL`を解決し`agentsview pg push --no-vectors`）で、daemon用に次を足している。

- **接続モード**: URI の既存の `default_query_exec_mode` をすべて除き、`simple_protocol` を1件だけ指定して `AGENTSVIEW_PG_URL` に渡す。他の query parameter と percent-encode 済みの認証情報は保持し、URI を引数やログへ出さない。

- **fnox解決込みの自己再実行**: launchd/systemdはzsh起動を経ず`AGENTSVIEW_COCKROACH_PUSH_PG_URL`がenvに無いため、taskが`fnox exec -- mise run ...`で自身を再実行して解決する。最小PATHでも辿れるようmiseは絶対パスで叩く（`~/.config/fnox/age.txt`があればbwsは非対話で解ける）。
- **machine名の補完**: launchd/systemdは`AGENTSVIEW_PG_MACHINE`を持たないので、`templates/zsh/.zshenv.tera`と同じく`host-env.map`から導出し、対話pushと同じmachine名に揃える（導出できなければ`hostname`）。
- **多重起動防止**: Python 3 標準の `fcntl.flock` で `${XDG_STATE_HOME:-$HOME/.local/state}/agentsview/push.flock` を排他取得する。lock の file descriptor を push 自身へ継承するため、停止中も保持し、終了時には OS が自動解放する。重複起動は skip する。file は実行後も残し、実行中には削除しない（削除すると別 inode に同時取得できる）。Python 3 が PATH に必要。

定期実行には interval/timer が必要なため、共通の`[bootstrap.services]`ではなくOS別設定を使う（[mise services](https://mise.jdx.dev/bootstrap/services.html)）。定義は`config-mac/mise/config.mac.toml`（`[bootstrap.macos.launchd.agents.agentsview-push]`）と`config/mise/config.linux.toml`（service の`[bootstrap.linux.systemd.units.agentsview-push]` + timer の`[bootstrap.linux.systemd.units.agentsview-push-timer]`）。`mise bootstrap dotfiles apply`で反映後、OS別に適用する。

```sh
# macOS: ログ出力先を先に作る（launchd は親ディレクトリを作らない）
mkdir -p ~/.local/state/agentsview

# clean な ~/dotfiles checkout で source TOML を deploy（worktree から apply しない）
mise bootstrap dotfiles apply

# 差分だけ確認 → 適用
MISE_ENV=mac   mise bootstrap macos launchd-agents apply --dry-run
MISE_ENV=mac   mise bootstrap macos launchd-agents apply

MISE_ENV=linux mise bootstrap linux systemd-units apply --dry-run
MISE_ENV=linux mise bootstrap linux systemd-units apply
# headless / WSL では停止中も timer を動かすため lingering を有効化
loginctl enable-linger "$USER"
```

動作確認:

```sh
tail -f ~/.local/state/agentsview/push.log            # macOS のログ
systemctl --user list-timers 'agentsview-push*'       # Linux（次回発火時刻）
journalctl --user -u agentsview-push -f               # Linux のログ
mise run agentsview:cockroach:push:daemon             # 手動で 1 回（fnox 解決込み）
```

#### 「pull」の代わりに何を使うか

| 目的                                      | 方法                                                                                                                                   |
| ----------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| 別PCから同じsessionを閲覧する             | localへpullせず、Cloud Runのread-only viewerでCockroachDBを読む                                                                        |
| 新しいPCのlocal AgentsViewへsessionを戻す | AgentsViewの`pg pull`ではできない。元のagent session directoryのbackup／同期機能で復元してから再indexする                              |
| remoteのdataをlocalで参照する             | `agentsview:cockroach:merge`でremoteのrowをlocal CockroachDBへmergeし、`agentsview:serve:cockroach`で読む                              |
| CockroachDB障害に備える                   | `agentsview:cockroach:merge`でdataをlocal CockroachDBへmergeし、`agentsview:cockroach:dump:local`で保存する。自動replicaとはみなさない |
| localでSQL分析する                        | `localdb.sh sql`でlocal CockroachDBへ接続する（taskは置いていない）。本番へ直接繋ぐ場合はread-only roleを使い、双方向同期はしない      |

`agentsview pg pull`が無い以上、remoteのdataをlocalで扱う経路は「dumpして取り込む」しかない。localもCockroachDBにしているのは、この取り込みでengine差を跨がないようにするためである。dumpはdata-only／column INSERTでexportし、現在のAgentsViewがlocal CockroachDBへ作ったschemaへ、不足rowだけをmergeする。schema DDL・権限・sequenceはdumpから持ち込まない（schemaは常にAgentsViewのmigrationが作る）。

#### local CockroachDBの位置づけ

local CockroachDB（`config/agentsview/compose.yaml`の`cockroach` service）はCockroachDBの自動pull先ではない。日常運用は、各PCのsession sourceからCockroachDBへ直接pushし、Cloud Runからreadする。localを使うのは、remote dataの取り込み・backup・手元での閲覧のときだけである。

```sh
# remoteのdataをlocalへ取り込む（dump → merge）
fnox exec -- mise run agentsview:cockroach:merge

# remoteへ接続せず、現在のlocal CockroachDBだけをdump（統合backupはmergeのあとにこれ）
mise run agentsview:cockroach:dump:local

# 手元のdumpを選んでlocalへmergeする（remote／localどちらのdumpでもよい）
bash ~/.config/agentsview/scripts/localdb.sh restore

# 取り込んだ内容をlocalのviewerで見る
mise run agentsview:serve:cockroach
```

CockroachDB側にだけ存在するrowはlocalへ追加するが、同じprimary keyがlocalにある場合は`ON CONFLICT DO NOTHING`でlocalを維持する。このdumpは完全な双方向同期やreplicaではなく、閲覧・disaster recovery用の統合snapshotである。

importはINSERTを一定件数ごとのtransactionへ分けて流す。CockroachDBは1 transactionで書ける量に上限があり、dump全体を1 transactionにすると大きなbackupで失敗するためである。件数は`AGENTSVIEW_IMPORT_CHUNK_ROWS`（既定500）で変えられる。途中で失敗した場合、そこまでのchunkはcommit済みで残るが、すべてのINSERTが`ON CONFLICT DO NOTHING`なので、原因を直して同じfileを再実行すればよい。

取り込みの前に、localのidentity列（`GENERATED ALWAYS AS IDENTITY`）を`ALTER COLUMN ... SET GENERATED BY DEFAULT`で緩める。そのままでは明示idのINSERTが`cannot insert into column "id"`で止まり、`OVERRIDING SYSTEM VALUE`はCockroachDBが解釈しないためである。緩めたまま戻さない。localは鏡であり、AgentsView自身のINSERTはidを指定しないので`BY DEFAULT`でも挙動は変わらない（remoteのschemaには触らない）。このALTERが通らないengine、またはidentity列を列挙できない場合は、1行も取り込まずに中止する。緩めるのはdumpを読み切って形を確認したあとなので、受け付けないdumpでschemaが変わることはない。

取り込みの前に、同じfilterで読み切るだけのpassを1度走らせる。dumpが途中で切れている場合、filterの出力をそのままpsqlへ繋ぐと、切れていると分かる時点では手前のchunkが既にcommit済みになってしまうためである。この検証passはDBへ触らないので、壊れたdumpでは1行も書き込まれない。

#### `agentsview:serve:cockroach`が`already locked`で止まる場合

```text
fatal: pg push --watch: already locked (~/.agentsview/pg-watch.lock)
agentsview pg push --watch exited with status 1; stopping serve
fatal: pg serve: schema migration failed: creating pg tables: context canceled
```

前回の`agentsview pg push --watch`がまだ生きている。lockは`flock`なのでprocessが終われば外れ、lock fileを消しても意味はない（最後の`context canceled`はwatcherの失敗でserveを止めた巻き添えで、原因ではない）。

今すぐの対応は、残っているprocessを確認して止めることである。

```sh
ps -o pid,ppid,args -e | grep -E 'localdb.sh serve|agentsview pg' | grep -v grep
```

- PPIDが`1`の`localdb.sh serve`があれば、取り残された残骸である。そのPIDへ`kill <pid>`を送ると、scriptの後片付け（`cleanup_serve`）がwatcherと`pg serve`も止める。
- `localdb.sh serve`が無く`agentsview pg push --watch`だけが残っている場合は、そのPIDへ`kill <pid>`を送る。
- 親が生きている（別terminalやghostで動いている）場合は、そちらのserveを止める。

止めたあと、もう一度psで何も出ないことを確かめてから`mise run agentsview:serve:cockroach`を実行する。

**ghostで動かす場合。** `ghost run mise run agentsview:serve:cockroach`で起動し、`ghost stop`（TUIでは`s`）で止める。`mise run`はtaskを別process groupで起動するため、ghostのsignalはmiseにしか届かないが、次のように扱っている。

| 止め方                                         | 挙動                                                                                                                                                                                 |
| ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `ghost stop`／TUIの`s`（SIGTERM）              | miseがtaskのprocess groupへSIGTERMを転送し、`cleanup_serve`がwatcherと`pg serve`の終了を待つ。ghostは送った瞬間に停止扱いにするが、process自体はpushの区切りまで少し残る             |
| `ghost stop --force`／TUIの`Ctrl-K`（SIGKILL） | miseだけが即死する。`serve`は親が消えたことを1秒以内に検知して、自分でwatcherと`pg serve`を止める                                                                                    |
| 停止直後に再起動                               | `serve`は起動前に前回のwatcherを最大15秒待つ。PPIDが1の`localdb.sh serve`（親を失った残骸）はSIGTERMで片付ける。親が生きたままのwatcherは別のserveが使用中とみなし、触らずに中断する |

#### dumpの作り方（`pg_dump`を使わない理由）

`pg_dump`はCockroachDBをsupportしない（[cockroachdb/cockroach#20296](https://github.com/cockroachdb/cockroach/issues/20296)）。`--schema`を渡すと`pg_dump`はschemaを絞るために次のqueryを送るが、CockroachDBは修飾付きのcollation名を解釈できず`at or near ".": syntax error`になる。

```text
WHERE n.nspname OPERATOR(pg_catalog.~) '^(agentsview)$' COLLATE pg_catalog.default
```

この`COLLATE pg_catalog.default`は、`pg_dump` 12以降がserver versionを12以上と見たときに必ず付ける（PostgreSQLの`src/fe_utils/string_utils.c`）。optionでは外せないため、remote／localのどちらのdumpでも`pg_dump`は使えない。

代わりに、行の組み立てはserver側に任せる。`config/agentsview/dump-inserts.sql`が`information_schema`と`quote_ident`／`quote_literal`から「INSERT文を返すSELECT」を作り、`psql`の`\gexec`で実行する。同じfileをremote（`agentsview:cockroach:dump:remote`）とlocal（`agentsview:cockroach:dump:local`）の両方が読むので、出力の形も一致する。

- 列名を明示するので、AgentsViewが列を増やしても古いdumpをそのまま取り込める。
- 値は`col::text`を文字列literalにしたもので、挿入先の列型へcoerceされる（`pg_dump --column-inserts`と同じ往復）。
- tableの順はforeign keyに従い、参照される側を先に出す。辺は`pg_catalog.pg_constraint`から取る。PostgreSQLの`information_schema.table_constraints`はSELECT以外の権限を持つtableしか返さないため、read-only roleでdumpすると辺が見えないからである。自己参照と循環はtableの順序では解けないので、その分はbest effortである。
- 生成列（`GENERATED ALWAYS AS ... STORED`）は列一覧から外す。値を指定したINSERTは`cannot insert a non-DEFAULT value`でrestoreが止まるためである。外した結果dumpできる列が1つも残らないtable（全列が生成列、列が無い）があれば、dumpは`has no dumpable column`で止まる。markerはschemaのtableを数えるので、黙って落とすとrowだけ失われたdumpが成功扱いになる。
- identity列（`GENERATED ALWAYS AS IDENTITY`）にも値を入れる。AgentsViewの`id`はこの形で、idは他tableから参照されうるため採番し直すわけにはいかない。SQL標準の`OVERRIDING SYSTEM VALUE`は**付けない**。CockroachDBが解釈せず`at or near "overriding": syntax error`になるためである。代わりに取り込み側が、取り込み前にlocalのidentity列を`BY DEFAULT`へ緩める（下記）。
- `psql`には`FETCH_COUNT`を渡してcursorで受け取る。これが無いと生成したINSERT文を全件client memoryへ溜めるため、session本文を含む大きなtableでpsqlが落ちる。件数は`AGENTSVIEW_DUMP_FETCH_ROWS`（既定1000）で変えられ、`0`はcursorを使わない指定である（cursorを扱えないengineに当たったときの逃げ道）。psqlが一度に持つ量は「件数×1行の大きさ」なので、session本文が極端に大きいschemaでは件数を下げる（PostgreSQL 16で183MBのtableを流したときのpsqlのmaxRSSは、`0`で192MiB、`1000`で100MiB、`200`で27MiBだった）。
- dumpの進捗は`AGENTSVIEW_DUMP_PROGRESS_SECONDS`（既定15秒、`0`で無効＝完了行も出さない、指定できるのは0.1秒以上）ごとにstderrへ出る。`psql`は書き出し中なにも言わないため、経過時間・行数・書き出したbyte数を別threadで報告する。`0 lines`のままなら、dumpの行をまだ1つも受け取っていない。進捗は`psql`の接続と並行して動くので、DNS・TCP・TLS・最初のqueryのどこで待っていても`0 lines`になる。接続とTLSの成否は`psql`のstderrで見る。取り込み側は`AGENTSVIEW_IMPORT_PROGRESS_ROWS`（既定2000件、`0`で無効）ごとに件数を出す。
- remote dumpはsession単位の差分にできる。`sessions`は起点より後に更新されたrow、`session_id`を持つtable（`messages`・`tool_calls`・`tool_result_events`・`usage_events`・`secret_findings`）はその範囲のsessionに属するrowだけを出す。それ以外のtable（`model_pricing`・`sync_metadata`・identity snapshot系）は全件で、AgentsViewでは合計1万行弱なので絞らない。取り込みが`ON CONFLICT DO NOTHING`である以上、localに既にあるrowを送っても捨てられるだけなので、差分にしても結果は変わらない。
- 差分をsession単位にしているのは、`tool_calls`のように時刻列を持たないtableがあり、再parseで古い`timestamp`のrowが後から増えることもあるためである。親が入れば子は必ず揃い、foreign keyの順序も崩れない。
- 起点は**machineごと**に決める。`agentsview:cockroach:merge`が`localdb.sh since`を呼び、localが持っている各machineの`max(sessions.updated_at)`から`AGENTSVIEW_DUMP_SINCE_OVERLAP`（既定`7 days`）だけ戻した時刻の並びを受け取って、`AGENTSVIEW_DUMP_SINCE_BY_MACHINE`として渡す。形は`('mac', '2026-09-06 12:00:00+00'), ('mini', '2026-08-25 09:00:00+00')`である。戻すのは、machine間の時計ずれと、少し前に更新されたsessionが後から現れるぶんを吸収するためである。localがまだ空なら全件になる。
- machineごとに分けるのは、起点が1つだと取りこぼすからである。毎日pushしている自分のmachineの更新がlocalの`max`になるので、起点を1つにすると別machineのそれより古いsessionは毎回「起点より古い」と判定され、永久に送られない。machineごとなら、localに1行も無いmachineは起点を持たず全件の対象になり、localが遅れているmachineはそのmachineの遅れた起点が使われる。
- 同じmachineの、localの最後の更新より古いままのremote sessionは送られない。そこまで取り直すには`AGENTSVIEW_DUMP_SINCE=all`を使う。
- 並びは文字列ではなくSQLとして（`VALUES`の中身として）remoteへ渡る。machine名のescapeはlocal DBの`quote_literal`が行い、名前に改行やtabを含むmachineは並びから外す（起点を持たないので全件の対象になる。取りこぼす側には倒れない）。`agentsview:cockroach:dump:remote`は`psql`へ渡す前に、その出力らしい形かを文字種で確かめ、外れていれば全件dumpへ倒す。
- `agentsview:cockroach:dump:remote`を単体で実行した場合は全件である（backupを作る用途）。人が指定する`AGENTSVIEW_DUMP_SINCE`には`all`（全件）、`30d`（今から30日前）、時刻の文字列を渡せる。こちらを指定した場合は単一の起点として扱われ、machineごとの起点より優先される。
- dump fileは所有者だけが読める（0600）。dumpにはsession本文が入るためである。`umask`は新しく作るfileにしか効かないので、既にあるpathへ書く場合に備えて、dumpを作るtaskが書く前に`chmod`し、bytesを書く`dump-progress`も開いたdescriptorへ`fchmod`する。
- schema DDLは持ち出さない。schemaは常に現在のAgentsViewが作る。

dumpの最後には完了markerが付く。

```text
-- agentsview-dump-complete tables=2
```

schema名を間違えた場合や、roleにtableのSELECT権限が無い場合、`information_schema`が権限でfilterされるため、生成側はerrorではなく「行が無い」という結果になる。markerが無い（途中で切れた）、あるいは`tables=0`のdumpは、`agentsview:cockroach:dump:remote`とimport filter（`config/agentsview/scripts/batch-insert-dump.py`）の両方がerrorにして、空のbackupを残さない。

markerを持たないdumpのうち、`SET`や`setval`のような非INSERT statementを含むものは、以前のplain `pg_dump`形式のbackupとみなして取り込む（新しいdumpの出力はINSERTだけなので区別できる）。この経路ではtable数の確認ができないため、filterは注意書きを出す。

ただし受け入れるのは`--column-inserts`で作ったdump（dataがINSERTで書かれているもの）だけである。`pg_dump`の既定は`COPY ... FROM stdin`でdataを書き、そのdataはSQL statementではないので、このfilterのparserからは「非INSERT statement」にしか見えない。そのまま通すと0行を取り込んで成功したように見えるため、`COPY ... FROM stdin`を見つけた時点でerrorにして止める（`--column-inserts`で作り直すよう表示する）。

markerより後にSQLがあるdump、markerが2つあるdumpはerrorにする。dumpを連結した場合に、どこまでが完全なdumpなのか分からないままrowを取り込んでしまうためである。markerの後のcommentと空行は許す。

dump周りのregressionは`mise run test:agentsview`で走る（`config/agentsview/tests/`）。取り込みの経路はfilter1つなので、statement分割・切り詰めの検出・marker・旧形式の受け入れを入力と期待のtableで押さえてある（`batch-insert-dump_test.py`）。remote URIをURLと`.pgpass`へ分ける側も、passwordがURLへ残らないこと・`sslrootcert`のpathを別fileへ出すこと・`system`を渡さないことを同じ形で確かめる（`prepare-dump-auth_test.py`）。

`ON CONFLICT DO NOTHING`が付いていないINSERT（旧形式のbackupにありうる）は、filterが付け直してから流す。VALUESの閉じ括弧で終わるstatementにだけ付けるので、既にconflict句があるものは触らない。既存句の判定は改行やcommentを跨いで行う（`ON\nCONFLICT`や`ON /* c */ CONFLICT`もSQLとしては正しい）。付ける位置は最後の閉じ括弧の直後で、末尾のcommentはそのまま後ろに残す（末尾へ付けると句と`;`が行commentの中に入る）。形が読めずに付けられなかった場合は、件数を警告に出す（そのdumpは再実行でduplicate keyになりうる）。

生成dumpのINSERTは末尾が必ず`ON CONFLICT DO NOTHING;`なので、その形は末尾だけを見て素通しする。この判定を入れないと、statement全体をmaskした文字列をさらに2度大文字化して走査することになる（PostgreSQL 16で32MiBの値を1行流したとき、1.54秒から0.30秒に下がった）。peakのmemoryは変わらない。そちらを決めているのは、literal／commentをmaskした並びをstatementと同じ長さで持つparserの作り（1 statement分で、dumpの大きさには比例しない）である。

#### localをCockroachDBに揃える理由と制約

| 項目       | local（`compose.yaml`）                            | remote（CockroachDB Cloud Basic）         |
| ---------- | -------------------------------------------------- | ----------------------------------------- |
| engine     | `cockroachdb/cockroach`のsingle-node               | Basic cluster（複数node）                 |
| 認証       | `--insecure`（TLSなし・passwordなし、`root`接続）  | `sslmode=verify-full`＋role別password     |
| port       | `127.0.0.1:26257`（DB consoleは`127.0.0.1:18080`） | 公開SQL endpointの`26257`                 |
| schema作成 | `agentsview pg push`（`root`）                     | `agentsview pg push`（`agentsview_push`） |
| vector     | 使わない（`--no-vectors`）                         | 使わない（`--no-vectors`）                |

localをPostgreSQLにしていると、取り込みのたびにDDL・sequence・型・transaction semanticsの差を迂回する必要があり、「remoteで動くがlocalで再現できない」状態が生まれる。engineを揃えると、AgentsViewのmigrationとqueryがlocalでも本番と同じcode pathを通り、remoteのdumpをそのまま取り込める。

代償として、localでもpgvectorが無くなる。`agentsview:cockroach:push:local`は常に`--no-vectors`を付け、semantic／hybrid searchは`501 Not Available`になる（remoteと同じ制約）。vector searchをlocalで試したい場合だけ、別途PostgreSQLを立てて`AGENTSVIEW_PG_URL`を手で指定する。

versionは`compose.yaml`の`image` tagで固定し、renovateが更新する。Basic clusterは自動upgradeされるため、localと厳密に一致はしない。差が問題になったときは両者を見比べる。

```sh
# local側のversion（machineごとのsession数も出る）
mise run agentsview:cockroach:status

# remote側のversion
fnox exec -- sh -c 'psql "$AGENTSVIEW_COCKROACH_READ_PG_URL" -Atc "SELECT version()"'
```

#### 切り替え後の確認

localのengineが変わるため、各PCで初回だけ次を順に確認する。上から順に実行し、失敗したところで止める。

1. `mise run agentsview:cockroach:push:local` — containerがhealthyになって`agentsview` databaseができ、AgentsViewのmigrationがCockroachDB上でschemaとtableを作る（PostgreSQL専用のindexやvectorを要求して失敗しないこと）。containerの起動はどのtaskでも自動なので、起動だけのtaskは置いていない
2. `mise run agentsview:cockroach:status` — engine versionと、machineごとのsession数が出る
3. `fnox exec -- mise run agentsview:cockroach:merge` — remoteのrowが取り込まれ、tableごとの増分が出る。続けてもう一度実行すると増分が`+0 rows`になる（冪等）
4. `mise run agentsview:cockroach:dump:local` → `bash ~/.config/agentsview/scripts/localdb.sh restore` — 作ったdumpを選び直して取り込めること（`+0 rows`になる）
5. `mise run agentsview:serve:cockroach` — localのviewerでsession一覧とdetailが見える。semantic／hybrid searchは`501 Not Available`で正しい

1でcontainerが即`exited (1)`になる場合は、taskが自動で出すcontainer logを読む。CockroachDB imageのentrypointは`start-single-node`に渡せるflagを制限しており、`--listen-addr`のhostが`127.0.0.1`／`localhost`以外だとそこで止まる。

sequence補正はrestore／importの中で自動的に走るので、taskは置いていない。単体で実行しても副作用はない（sequenceを持たないschemaでは何もしない）。

```sh
bash ~/.config/agentsview/scripts/localdb.sh repair-sequences
```

### 5. Cloud Run secretとserviceを作成

初回はCloud Run URLがまだないため、config作成用に一時URLを指定する。ServiceはclrndがKnative manifestから作る。

```sh
export GCP_PROJECT_ID='<project-id>'
export GCP_REGION='us-west2'
export GCP_RUNTIME_SERVICE_ACCOUNT="agentsview-runtime@${GCP_PROJECT_ID}.iam.gserviceaccount.com"
export AGENTSVIEW_CLOUD_RUN_URL='https://invalid.example'

fnox exec -- mise run agentsview:cloudrun:secrets
mise run agentsview:cloudrun:deploy
```

clrndが作るserviceはprivateなので、infraリポジトリ側でTerraformの`allUsers`のinvoker bindingをapplyする（2回目以降は差分なし）。

実URLを取得し、config secretを更新して新revisionを作る。

```sh
export AGENTSVIEW_CLOUD_RUN_URL=$(
  gcloud run services describe ryo-agentsview \
    --project="$GCP_PROJECT_ID" --region="$GCP_REGION" \
    --format='value(status.url)'
)
fnox exec -- mise run agentsview:cloudrun:secrets
AGENTSVIEW_SKIP_BUILD=1 mise run agentsview:cloudrun:deploy
```

Cloud Runでは次のようにsecretを注入する。どちらもmanifestには参照だけを書き、値はSecret Managerに残る。

- `AGENTSVIEW_PG_URL`: `agentsview-pg-url`のnumeric versionを環境変数として参照
- `/etc/agentsview/config.toml`: `agentsview-config-toml`のnumeric versionをread-only secret volumeとしてmountし、起動時に`$AGENTSVIEW_DATA_DIR`へcopyする（data dirは書き込み可能でなければならない）

versionは`latest`ではなく番号で固定する。Cloud Runはsecret参照をinstance起動時に解決するため、`latest`では同じrevisionのinstance同士が別の値を読み、rollbackしても当時の値を再現できない。deploy scriptが最新のENABLED versionを引いてrevisionへ焼き込むので、**新versionを追加しただけでは動作中のrevisionは切り替わらない。** 反映するのは`deploy`であり、`refresh`（liveの定義をそのまま再適用する）ではない。

infraリポジトリが管理するTerraformのinvoker bindingはCloud Run URLへの到達だけを許可する。AgentsView自身の`require_auth=true`とbearer tokenは維持する。

### 6. Cloud Runを検証

```sh
mise run agentsview:cloudrun:status

url=$(gcloud run services describe ryo-agentsview \
  --project="$GCP_PROJECT_ID" --region="$GCP_REGION" \
  --format='value(status.url)')

curl -i "$url/api/v1/sessions"                    # 401を期待
fnox exec -- sh -c 'curl -fsS -H "Authorization: Bearer $AGENTSVIEW_AUTH_TOKEN" \
  "'"$url"'/api/v1/sessions" >/dev/null'
curl -I "$url"                                    # UI応答を確認
```

`clrnd status`はReady条件、latest ready revision、traffic split、URLを表示する。`mise run agentsview:cloudrun:diff`が空であれば、live serviceとmanifestが一致している。

Google Cloud Consoleで次も確認する。

- `min instances = 0`、`max instances = 2`
- memory 512 MiB、CPU 1、request-based billing
- runtime service accountが`agentsview-runtime`
- secretの値がlogへ出ていない
- CockroachDB RU、storage、connection数が無料枠内

## 運用: インフラ設定を変更したあとの適用手順

**この構成に自動適用は無い。** `.github/workflows/`に残るのはAtuinのFly.io deployだけで、Cloud RunもTerraformもCIからは触らない。したがってこのdotfilesリポジトリのPRをmainへmergeしても、Google Cloud側は何も変わらない。**mergeは「変更が承認された」だけを意味し、適用はoperatorが手で行う。** `terraform/agentsview`はこのリポジトリには無い。基盤のTerraform変更は[`ryo246912/infra`](https://github.com/ryo246912/infra)リポジトリ側のPRで管理し、適用手順もそちらのrunbookに従う。

適用は変更したfileによって経路が違う。まず次で判断する。

| 変更したfile                              | 適用に必要なこと                                                                       |
| ----------------------------------------- | -------------------------------------------------------------------------------------- |
| `config/agentsview/cloudrun-service.yaml` | `mise bootstrap dotfiles apply` → `agentsview:cloudrun:deploy`（新revisionが作られる） |
| `config/agentsview/Dockerfile`            | 同上。image tagが変わるため**再buildが要る**（`AGENTSVIEW_SKIP_BUILD`は使えない）      |
| `config/agentsview/clrnd.yml`             | `mise bootstrap dotfiles apply` のみ（次回のclrnd実行から反映）                        |
| `config/mise/tasks/agentsview.toml`       | `mise bootstrap dotfiles apply` のみ                                                   |
| `config/mise/config.toml`（tool version） | `mise bootstrap dotfiles apply` → `mise install`                                       |
| infraリポジトリの`*.tf`                   | infraリポジトリ側で`terraform plan` → 内容確認 → `terraform apply`                     |

### 手順1. mainを取り込み、applyする

Cloud Run関連のfileは`~/.config/agentsview`へmiseの`[dotfiles]`が配置したものが使われる。**source treeを更新しただけでは反映されない。**

```sh
git -C ~/dotfiles switch main
git -C ~/dotfiles pull
mise bootstrap dotfiles apply
```

`mise bootstrap dotfiles apply`を忘れると古いmanifestがそのままdeployされる。`build`／`deploy`／`verify`／`render`／`diff`はdotfiles sourceとの差分があると停止するので気づけるが、`mise bootstrap dotfiles diff`で先に確認しておくとよい。

```sh
mise bootstrap dotfiles diff ~/.config/agentsview   # 何も出なければ最新
```

### 手順2. Terraformの変更を適用する

このリポジトリにTerraformコードは無い。基盤の変更は[`ryo246912/infra`](https://github.com/ryo246912/infra)リポジトリ側のPRで行い、`terraform plan`／`apply`もそちらのrunbookに従って実行する。**planに`destroy`が含まれていたら、その1件ずつを説明できるまでapplyしない。** とくにCloud Run serviceがdestroy対象に出た場合は、clrndが所有するserviceをTerraformが消そうとしている可能性が高い。そのままapplyしてはいけない。

`tftui`（`mise`でinstall済み）を使うとplanの中身をtree表示で追える。infraリポジトリ側で次を実行する。

```sh
fnox exec -- tftui
```

### 手順3. Cloud Runの変更を適用する

manifestやDockerfileを変えた場合だけ実行する。まず差分を確認する。

```sh
mise run agentsview:cloudrun:diff
```

出た差分が意図したものだけであることを確認してからdeployする。

```sh
# manifestだけを変えた場合（imageは変わらないのでbuildを省ける）
AGENTSVIEW_SKIP_BUILD=1 mise run agentsview:cloudrun:deploy

# Dockerfile（AgentsViewのversion）を変えた場合はbuildから
unset AGENTSVIEW_IMAGE
mise run agentsview:cloudrun:deploy
```

`AGENTSVIEW_IMAGE`を過去にexportしたshellをそのまま使うと、古いimageが固定されたままdeployされる。Dockerfileを変えたときは必ず`unset`する。

`deploy`は差分を表示して確認を求め、新revisionがReadyになるまで待ち、rollout失敗時はnon-zeroで終了する。

### 手順4. 適用結果を確認する

```sh
mise run agentsview:cloudrun:status                    # 最新revisionが100% traffic
mise run agentsview:cloudrun:diff                      # 差分が無いこと
curl -i "$(mise run agentsview:cloudrun:status | rg -o 'https://\S+' | head -1)/api/v1/sessions"  # 401
```

失敗した場合は作業6のtroubleshootingへ戻る。revisionが起動しない原因はrevision logにしか出ない。

### 適用順序に依存関係がある場合

infraリポジトリのTerraformとこのリポジトリのmanifestを両方変える場合、**権限を足す変更はinfraリポジトリのTerraform applyが先、権限を外す変更はCloud Run側が先**である。runtime service accountに新しいsecretへのaccessorを足してからそのsecretを参照するmanifestをdeployしないと、revisionは起動時にsecretを解決できずに失敗する。逆に参照をやめる場合は、先にmanifestから外してからIAMを削る。

### Cloud Run revisionを戻す

manifestやimageの変更で問題が出た場合、DBには触れずCloud Run側だけを前のrevisionへ戻せる。trafficの向き先が変わるだけで、新しいrevisionは作られない。

Cloud Run側のapp revisionだけを戻す場合は、DB移行のrollbackとは切り離してclrndで行う。trafficだけが変わり、新revisionは作られない。

```sh
mise run agentsview:cloudrun:revisions
mise run agentsview:cloudrun:rollback                       # 直前のrevisionへ
mise run agentsview:cloudrun:rollback -- --revision <name>  # revisionを指定する
```

rollback後はtrafficがrevision名にpinされる。最新revisionを追う状態へ戻すまで`refresh`は動かない（新revisionがtrafficを受け取れないため）。戻すには次を実行する。

```sh
mise run agentsview:cloudrun:clrnd -- traffic --to-latest
```

### 複数PCで運用している場合

Cloud Runへのdeployはどれか1台から行えばよい（serviceはGoogle Cloud上に1つしかない）。ただし`mise bootstrap dotfiles apply`と`mise install`は各PCで必要である。各PCから`agentsview:cockroach:push:remote`する構成のため、tool versionがPC間でずれるとpushするdata versionもずれる。

---

## 分析: token使用量・costの見方

AgentsViewでtoken使用量・cost・作業傾向を分析するときの「どこを見て、何を読み取るか」をまとめる。構築・運用手順はこのdocumentの前半を参照。

内容は`config/agentsview/Dockerfile`でpinしているAgentsView 0.39.0のupstream docs（[agentsview.io](https://agentsview.io/)）に基づく。versionを上げたら画面やflagが変わっていないか確認する。

### まず「どのデータを見ているか」を決める

同じ数字でも、見る入口によって集計対象の端末が変わる。最初にここを間違えると「PCごとの合計と合わない」状態になる。

| 入口                                                       | 集計対象                                                       | 向いている用途                                    |
| ---------------------------------------------------------- | -------------------------------------------------------------- | ------------------------------------------------- |
| Cloud Run上のWeb UI（`$AGENTSVIEW_CLOUD_RUN_URL`）         | CockroachDB Cloudへpush済みの**全端末**                        | 普段の分析。端末をまたいだ合計・比較              |
| `mise run agentsview:serve:cockroach`（local CockroachDB） | local CockroachDBへmergeした端末（dumpを取り込んだ分）＋このPC | Cloud Runを使わずに全端末をまとめて見る           |
| `mise run agentsview:serve`（local SQLite）                | **このPCのlocal SQLite archiveだけ**                           | このPCのsessionを手早く見る。Insights生成もできる |
| `agentsview usage daily`／`stats`などのCLI                 | **このPCのlocal SQLite archiveだけ**                           | このPCの日次cost、scriptやstatuslineへの組込      |
| REST API（`/api/v1/usage/summary`など、Cloud Run経由）     | Cloud Run UIと同じ（全端末）                                   | jqで加工したい、定期的に数値を取りたい            |

- Web UIのPG-backed表示（`pg serve`）はread-onlyで、SSEによる自動更新がない。最新値は各画面の**refresh**ボタンか期間変更で取り直す。数字が古いときは、まず各PCから`agentsview pg push`（または`agentsview:cockroach:push:remote`）されているかを疑う。
- CLIは`pg serve`を見ない。CLIの数字とCloud Run UIの数字が違うのは、CLIがこのPC分しか持っていないためで正常である。
- 端末ごとに分けたいときは、Web UIの**Machine**フィルタを使う。machine名は`templates/zsh/.zshenv.tera`で`HOST_ENV`から作っている。

### 画面の歩き方（Web UI）

ヘッダーから4つの画面に入れる。目的別に入口が違う。

| 知りたいこと                                     | 画面                       | URL                    |
| ------------------------------------------------ | -------------------------- | ---------------------- |
| いくら使ったか、何に使ったか（token・cost）      | **Usage**                  | `/usage`               |
| いつ・どれだけ並行して動かしたか、時間あたりcost | **Activity**               | `/activity`            |
| session数・tool利用・速度・健全性などの全体傾向  | **Dashboard**（Analytics） | `/`（session未選択時） |
| 特定sessionのtoken・cost・step内訳               | session詳細のheader        | sessionを開く          |

フィルタ状態はURLのquery parameterへ書き戻される。よく見る切り口はURLをbookmarkしておくと再現できる。**Settings > Date ranges > Link date ranges across pages**を有効にすると、Usage／Activity／Dashboardで期間が連動する。

#### Usage画面: token使用量とcostの分析

token分析の中心。既定は直近30日。上部toolbarで期間、Project／Agent／Model（複数選択可）、Machineを絞り込む。

| panel                     | 見方                                                                                                                                                                                                     |
| ------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Summary cards             | Total Cost、total tokens、daily burn（1日平均）、peak day、cache hit rate、project／model数、active days。まずここで規模感をつかむ                                                                       |
| Cost Over Time            | 日別costの積み上げ。`Project`／`Model`／`Agent`で色分けを切り替える。急に跳ねた日を見つける                                                                                                              |
| Cost Attribution          | 期間合計の内訳をtreemap（または`List`）で表示。**cellをclickするとその項目を上のchartから隠せる**。大きいprojectを隠していくと、残りの小さい支出の行き先が見える                                         |
| Comparative Cost Analysis | 左右に`Project`か`Model`を1つずつ選び、total cost、session数、session当たりcost、token数、input／outputを差分付きで比較する。「projectAはBの何倍か」「modelを変えてsession当たりcostが下がったか」を見る |
| Top Sessions by Cost      | 期間内で高かったsession順。clickでtranscriptへ飛べるので、高い理由（長時間・巨大context・retry連発など）を直接確認する                                                                                   |
| Cache Efficiency          | cache read／cache write／cacheなしinput／outputの比率と、cacheなしの場合との差額（savings）。cache writeばかりでreadが少ない＝cacheを作っても再利用できていない                                          |

##### token列の読み方

| 列                        | 意味                                | 注意点                                                                    |
| ------------------------- | ----------------------------------- | ------------------------------------------------------------------------- |
| `INPUT`                   | cacheを使わずに送ったinput token    |                                                                           |
| `OUTPUT`                  | modelが生成したtoken                | 単価が最も高い。cost増の主因になりやすい                                  |
| `CACHE_CR`（cache write） | prompt cacheへ新しく書き込んだtoken | inputより割高。context compactionやprompt変更直後に増える                 |
| `CACHE_RD`（cache read）  | cacheから再利用したtoken            | 量は桁違いに多くなるが単価は安い。token総量を見て驚かず、cost側で判断する |

token「総量」はcache readが支配するので、**比較はcostかoutput tokenで行う**のが基本。costはLiteLLMの価格表（`model_pricing` table）から計算した推定値で、請求額そのものではない（subscription planでは実費と一致しない）。価格表にないmodelはcostが付かない。

#### Activity画面: 時間と並行度の分析

既定は当日。`Day`／`Week`／`Month`／`Custom`で範囲を変え、Project／Agent／Machine／Automation（Interactive／Automated）で絞る。

- **Peak Concurrency**: 同時に動いていたagent数の最大値と、その時刻
- **Active**／**Agent-minutes**: 実際に動いていた壁時計時間と、並行agentの稼働分を合計した時間。並行で回すほどAgent-minutesがActiveより大きくなる
- **Concurrency chart**: 青がinteractive、橙がautomated。**Overlay**で`Tokens`か`Cost`を重ねると、どの時間帯に費用が出たかがわかる。bucketをclickするとその時間帯のsessionだけに絞れる
- **Breakdown**: `Agent-min`と`Cost`を切り替えてProject／Model／Agent別に並べる。「時間はかかっているがcostは小さい」「短時間だが高い」projectを見分ける

Total Costは、同じ日・timezone・集計対象（UIではMachine filter。CLIはこのPCのsessionだけ）にそろえた場合にUsage画面や`agentsview usage daily`と一致する（subagent・fork sessionも含めて重複除去済み）。

#### Dashboard: 使い方の傾向

session未選択時のトップ画面。tokenではなく「どう使っているか」を見る。

| panel                      | 読み取れること                                                                         |
| -------------------------- | -------------------------------------------------------------------------------------- |
| Activity Heatmap           | 日別の利用量。cellをclickするとその日に全chartが絞られる                               |
| Hour of Week Heatmap       | 曜日×時間帯の利用。作業時間帯の偏り                                                    |
| Project Breakdown          | projectごとのsession／message数                                                        |
| Session Shape Distribution | session長、所要時間、autonomy（turnあたりtool call数）の分布                           |
| Tool Usage／Top Skills     | Read／Edit／Bash等のtool比率、skillの利用回数と推移                                    |
| Velocity Metrics           | turn cycle time、first response timeのp50／p90                                         |
| Agent Comparison           | agentごとのsession数・応答時間・tool利用                                               |
| Session Health             | health score、completed／erroredの数、tool失敗率、compaction回数（特に作業途中のもの） |

**Export CSV**でsummary／activity／projects／tools／velocityをまとめてCSV出力できる。ほかに**More → Trends**で任意の単語（例: `flaky`、`timeout`）の出現頻度の推移を描ける。

> [!NOTE]
> **More → Insights**（AIによる要約生成）はread-onlyの`pg serve`では無効。Cloud Run UIでは既存のinsightを見るだけになる。生成したい場合は、そのPCでlocalの`agentsview serve`を使う。

#### session単位の分析

sessionを開くとheaderにinput／output tokenと推定cost（subagentがある場合は合計）が出る。step数をclickすると、prompt／usage eventごとのmodel、context size（input＋cache read＋cache write）、output token、step costが展開される。context sizeが急に膨らむstepやcompaction直後のcache writeを探すのに使う。

health gradeのbadgeをclickすると、score、outcome、tool失敗、context pressure、compactionの減点内訳が見られる。Session Vital Signs panelではtool種別ごとの所要時間と、遅かったtool callがわかる。

### よくある問いと見る場所

| 問い                        | 手順                                                                                                          |
| --------------------------- | ------------------------------------------------------------------------------------------------------------- |
| 今月いくら使ったか          | Usageで期間を月初〜今日にし、Total Costを見る                                                                 |
| どのprojectが一番高いか     | Usage → Cost Attributionを`Project`に。上位を隠して残りも確認                                                 |
| model別の比率は             | Usage → Cost Over Time／Cost Attributionを`Model`に                                                           |
| PC別に分けたい              | Usage／ActivityのMachineフィルタで1台ずつ選ぶ                                                                 |
| 急にcostが跳ねた日の原因    | Cost Over Timeで日を特定 → 期間をその日に絞る → Top Sessions by Cost → transcriptとstep内訳を確認             |
| cacheが効いているか         | Usage → Cache Efficiencyのsavingsとcache hit rate。cache write比率が高いsessionはcompactionやprompt変更を疑う |
| 並行で回しすぎていないか    | Activity → Peak ConcurrencyとAgent-minutes、OverlayでCost                                                     |
| model変更・運用変更の効果   | Usage → Comparative Cost Analysisで`Model`同士、または期間を変えてsession当たりcostを比較                     |
| 自動実行（automated）のcost | ActivityのAutomationを`Automated`にしてBreakdownを`Cost`で見る                                                |

### CLIで見る（このPCの分だけ）

CLIはlocal SQLite archiveを読むので、このPCのsessionだけが対象。実行前に未取り込みのsession fileを自動でsyncする（`--no-sync`で省略）。

```sh
# 直近30日の日次cost（input／output／cache write／cache read／cost／model）
agentsview usage daily

# model別の内訳行を付ける
agentsview usage daily --breakdown

# 期間・agentを指定
agentsview usage daily --since 2026-10-01 --agent claude

# 今日のcostを1行で（tmuxやstarshipのstatusline向け）
agentsview usage statusline

# 今月の合計cost
agentsview usage daily --since "$(date +%Y-%m-01)" --json | jq '.totals.totalCost'

# 特定sessionのtokenとcost（session IDはWeb UIのURLや`agentsview session list`で取得）
agentsview session usage <session-id>

# 直近28日の利用傾向（session数、tool／model mix、cache economics、outcomeなど。experimental）
agentsview stats
agentsview stats --since 2026-10-01 --agent claude --format json

# 時間帯別の稼働・並行度・cost（Activity画面と同じreport）
agentsview activity report --preset week --date 2026-10-10
```

`--offline`を付けるとLiteLLMの価格表を取りに行かず、組込みのfallback価格で計算する。

### API で全端末の数字を取る

Cloud Run上のAPIはWeb UIと同じく全端末分を返す。bearer tokenはfnox経由で渡し、shellやhistoryへ出さない。headerは`printf`（shell組み込み）からstdin経由で`curl -H @-`へ渡し、process一覧（`ps`）にtokenが出ないようにする（`-H @-`はcurl 7.55.0以降が必要。macOS同梱のcurlならCatalina以降）。

```sh
# 期間内のtotal（totalCost、各token数、cacheSavings）
fnox exec -- sh -c 'printf "Authorization: Bearer %s\n" "$AGENTSVIEW_AUTH_TOKEN" \
  | curl -fsS -H @- "'"$AGENTSVIEW_CLOUD_RUN_URL"'/api/v1/usage/summary?from=2026-10-01&to=2026-10-10&timezone=Asia/Tokyo"' \
  | jq '.totals'

# model別cost（高い順）
fnox exec -- sh -c 'printf "Authorization: Bearer %s\n" "$AGENTSVIEW_AUTH_TOKEN" \
  | curl -fsS -H @- "'"$AGENTSVIEW_CLOUD_RUN_URL"'/api/v1/usage/summary?from=2026-10-01&to=2026-10-10&timezone=Asia/Tokyo"' \
  | jq '.modelTotals | sort_by(-.cost) | .[] | {model, cost, outputTokens}'
```

`summary`は`agent`、`project`、`machine`、`model`などのquery parameterでUsage画面と同じ絞り込みができる。ほかに`/api/v1/usage/top-sessions`、`/api/v1/usage/pairwise-comparison`、`/api/v1/activity/report`、`/api/v1/analytics/*`、`/api/v1/trends/terms`がある。

### tool・コマンド単位でtoken効率を分析する

Usage画面とCLIはsession・model・project単位までで、「どのtool・どのBashコマンドがtokenを食ったか」は出ない。DashboardのTool Usageも呼び出し回数だけである。ただしAgentsViewのlocal SQLite（`~/.agentsview/sessions.db`）には、tool callごとに次の列が入っているので、SQLで直接集計できる。

| table        | 使う列                                                                                                          |
| ------------ | --------------------------------------------------------------------------------------------------------------- |
| `tool_calls` | `tool_name`、`input_json`（Bashなら`$.command`）、`file_path`、`result_content_length`（結果の文字数）          |
| `messages`   | `context_tokens`（input＋cache read＋cache write）、`output_tokens`、`claude_request_id`、`is_compact_boundary` |
| `sessions`   | `project`、`agent`、`started_at`                                                                                |

#### 考え方

tool結果は次のAPI requestからinput（ほぼcache read）としてcontextに載り、compactionされるまで**毎requestで読み直される**。そのため効率の悪さは2つの量で見る。

1. **一度に入れた量**: 結果の文字数（`result_content_length`）、または次のrequestで増えた`context_tokens`の差分（こちらが実token数に近い）
2. **持ち越した回数**: 大きな結果を取り込んだあと、compactionまでに何回requestが続いたか。量×回数が実際に払ったcache readになる

文字数からtokenへの換算は目安で、英語・コードは約4文字で1token、日本語は1〜2文字で1token程度。

#### 実行方法

このPCのsessionだけが対象（端末をまたいだ集計はできない）。daemonが動いていても`-readonly`で開けば安全に読める。下のSQLをfileに保存して流し込むか、`sqlite3`の対話画面に貼る。

```sh
sqlite3 -readonly -header -column ~/.agentsview/sessions.db < query.sql
```

期間を変えるときは`date('now', '-30 days')`を書き換える。AgentsViewのversionを上げたら列名が変わっていないか`sqlite3 ~/.agentsview/sessions.db '.schema tool_calls'`で確認する。

#### 1. tool別の結果サイズ

どのtoolが最もcontextを埋めているか。`calls`が多いのに`avg_chars`が小さいtoolは問題になりにくく、`total_chars`と`max_chars`が大きいtoolを疑う。

```sql
-- tool別: 呼び出し回数と結果サイズ（contextへ入った文字数）
SELECT tc.tool_name,
       COUNT(*)                                   AS calls,
       SUM(tc.result_content_length)              AS total_chars,
       CAST(AVG(tc.result_content_length) AS INT) AS avg_chars,
       MAX(tc.result_content_length)              AS max_chars
FROM tool_calls tc
JOIN sessions s ON s.id = tc.session_id
WHERE s.started_at >= date('now', '-30 days')
GROUP BY tc.tool_name
ORDER BY total_chars DESC
LIMIT 20;
```

#### 2. Bashコマンド別の結果サイズ

`git log`、`mise run`、test runner、`cat`など、どのコマンドの出力が重いか。先頭2語でまとめているので、`mise run lint:md`まで分けたい場合は`instr`をもう1段増やすか、`substr(cmd, 1, 40)`でまとめる。

```sql
-- Bashコマンド別（先頭2語でまとめる）
WITH b AS (
  SELECT trim(json_extract(tc.input_json, '$.command')) || ' ' AS cmd,
         tc.result_content_length AS len
  FROM tool_calls tc
  JOIN sessions s ON s.id = tc.session_id
  WHERE tc.tool_name = 'Bash'
    AND s.started_at >= date('now', '-30 days')
), w AS (
  SELECT substr(cmd, 1, instr(cmd, ' ') - 1) AS w1,
         ltrim(substr(cmd, instr(cmd, ' ') + 1)) AS rest,
         len
  FROM b
)
SELECT w1 || ' ' || substr(rest, 1, instr(rest || ' ', ' ') - 1) AS command,
       COUNT(*)                     AS calls,
       SUM(len)                     AS total_chars,
       CAST(AVG(len) AS INT)        AS avg_chars,
       MAX(len)                     AS max_chars
FROM w
GROUP BY command
ORDER BY total_chars DESC
LIMIT 30;
```

#### 3. tool callごとの実token増分

`claude_request_id`でAPI requestの境界を判定するため、**Claude Codeのsessionだけ**が対象になる（他のagentはこの列が空）。tool callを発行したassistant messageと、次のAPI requestの`context_tokens`の差から、そのtool結果で増えたtokenを出す。同じmessageで並列に呼んだtoolはまとめて1行になる。user入力が挟まった場合はその分も含むので、上位を見て個別にtranscriptで確認する。

```sql
-- tool callごとの実token増分（次のAPI requestでcontextがどれだけ増えたか）
WITH calls AS (
  SELECT m.session_id, m.ordinal, m.context_tokens, m.output_tokens,
         m.claude_request_id,
         GROUP_CONCAT(tc.tool_name || ':' ||
           substr(COALESCE(json_extract(tc.input_json, '$.command'),
                           tc.file_path, json_extract(tc.input_json, '$.pattern'), ''), 1, 60),
           ' | ') AS tools
  FROM messages m
  JOIN tool_calls tc ON tc.message_id = m.id
  WHERE m.role = 'assistant' AND m.has_context_tokens = 1
  GROUP BY m.id
)
SELECT c.session_id,
       c.tools,
       (SELECT n.context_tokens FROM messages n
         WHERE n.session_id = c.session_id AND n.ordinal > c.ordinal
           AND n.role = 'assistant' AND n.has_context_tokens = 1
           AND n.claude_request_id <> c.claude_request_id
         ORDER BY n.ordinal LIMIT 1)
         - c.context_tokens - c.output_tokens AS added_tokens
FROM calls c
WHERE added_tokens > 0
ORDER BY added_tokens DESC
LIMIT 30;
```

#### 4. 同じfileの繰り返しRead

同じsessionで同じfileを3回以上Readしている箇所。compaction後の読み直しや、全体Readの繰り返しが多い場合は、`offset`／`limit`指定やGrepで済ませる指示をCLAUDE.mdに書く候補になる。

```sql
-- 同じsessionで同じfileを何度もReadしている箇所
SELECT tc.session_id, tc.file_path,
       COUNT(*) AS reads, SUM(tc.result_content_length) AS total_chars
FROM tool_calls tc
WHERE tc.tool_name = 'Read' AND tc.file_path IS NOT NULL
GROUP BY tc.session_id, tc.file_path
HAVING COUNT(*) >= 3
ORDER BY total_chars DESC
LIMIT 30;
```

#### 5. 大きい結果を何回持ち越したか

3と同じく`claude_request_id`でrequestを数えるので、**Claude Codeのsessionだけ**が対象になる。10,000文字以上の結果について、次のcompaction（`is_compact_boundary`）までに続いたAPI request数を掛ける。`reread_chars`が大きいものほど、早めに捨てる（subagentに任せる、出力を絞る、`/compact`する）価値がある。

```sql
-- 大きいtool結果が、次のcompactionまでに何回API requestへ載り直したか
WITH big AS (
  SELECT tc.session_id, tc.tool_name, m.ordinal,
         substr(COALESCE(json_extract(tc.input_json, '$.command'), tc.file_path, ''), 1, 60) AS target,
         tc.result_content_length AS chars,
         COALESCE((SELECT MIN(b.ordinal) FROM messages b
                    WHERE b.session_id = m.session_id AND b.ordinal > m.ordinal
                      AND b.is_compact_boundary = 1), 1e9) AS until_ordinal
  FROM tool_calls tc
  JOIN messages m ON m.id = tc.message_id
  WHERE tc.result_content_length >= 10000
)
SELECT big.session_id, big.tool_name, big.target, big.chars,
       COUNT(DISTINCT n.claude_request_id)             AS later_requests,
       big.chars * COUNT(DISTINCT n.claude_request_id) AS reread_chars
FROM big
JOIN messages n ON n.session_id = big.session_id
 AND n.ordinal > big.ordinal AND n.ordinal < big.until_ordinal
 AND n.role = 'assistant' AND n.claude_request_id <> ''
GROUP BY big.session_id, big.ordinal, big.tool_name, big.target, big.chars
ORDER BY reread_chars DESC
LIMIT 30;
```

#### 結果からわかる改善の例

| 見つかったもの                             | 対策の例                                                                                                  |
| ------------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| test・lint・buildの出力が大きい            | 失敗だけを出すflag、`tail -n 50`へのpipe、quiet modeを使う指示をCLAUDE.mdやskillに書く。rtkで自動圧縮する |
| `git log`／`git diff`が大きい              | `--stat`、`-n`、path指定を使う                                                                            |
| 巨大fileの全体Read、同じfileの繰り返しRead | Grepで位置を特定してから範囲指定でReadする                                                                |
| 大きい結果のあとsessionが長く続いている    | 調査はsubagentに任せて要約だけを戻す。区切りで`/compact`か新しいsessionにする                             |
| MCP toolの結果が大きい                     | 使わないMCP serverを外す。ページングや件数指定のある呼び方にする                                          |

#### 外部ツール

AgentsView以外にもtool・コマンド単位の分析をうたうツールがある。いずれも個人開発で、削減率などの数字は各READMEの自己申告である（2026年10月時点で調査、未検証）。多くは`~/.claude/projects/`のJSONLを直接読むので、Claude Code以外のagentや他端末の分は見えない。

| ツール                                                                              | 分かること                                                                                                                                | 形態                        |
| ----------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | --------------------------- |
| [CodeBurn](https://github.com/getagentseal/codeburn)                                | task種別（debug、refactor、testなど）・tool・model・MCP server・project別のspend、作業種別ごとの一発成功率（Edit→Bash→Editのretryを検出） | CLI／TUI／web（`codeburn`） |
| [claude-usage-analyzer](https://github.com/SingggggYee/claude-usage-analyzer)       | tool別の呼び出し回数と推定token影響、token sinkのranking、異常に高いsession                                                               | Rust CLI                    |
| [claude-token-analyzer](https://github.com/li195111/claude-token-analyzer)          | ExcessiveToolUse、LowCacheHitRateなど6種類の異常検知                                                                                      | Claude Code plugin          |
| [claude-context-optimizer](https://github.com/egorfedorov/claude-context-optimizer) | Readしたが使われなかったfile、CLAUDE.mdや固定overheadの監査                                                                               | Claude Code plugin          |
| [context-analyzer](https://github.com/manavgup/context-analyzer)                    | hookでcontextの中身を記録し、call当たりcostとcontext sizeの関係を可視化                                                                   | hook＋SQLite＋dashboard     |
| [rtk](https://github.com/rtk-ai/rtk)                                                | `rtk discover`で過去のsessionから出力を圧縮できたBashコマンドを洗い出す。hookで実際に圧縮し、`rtk gain`で削減量を見る                     | Bash hook／CLI              |
| [claude-trace](https://github.com/badlogic/lemmy/tree/main/apps/claude-trace)       | API request／responseを丸ごと記録。1 requestに何が載っていたか（system prompt、tool定義、tool結果）を直接見られる                         | Claude Code wrapper         |

公式の方法として、Claude CodeのOpenTelemetryも使える。`claude_code.tool_result` eventに`tool_name`、`tool_input_size_bytes`、`tool_result_size_bytes`、`duration_ms`が載り、`OTEL_LOG_TOOL_DETAILS=1`を付けるとBashの`bash_command`も入る。`claude_code.api_request` eventにはrequestごとのtoken数とcostがある。ただしcollectorとbackend（Grafana＋Lokiなど）を別途用意する必要があり、記録は有効にした後のsessionからである（[Monitoring](https://code.claude.com/docs/en/monitoring-usage)）。

CodeBurn、context-analyzer、rtkはこのdotfilesで導入済みである。使い方は[`codeburn.md`](codeburn.md)、[`context-analyzer.md`](context-analyzer.md)、[`rtk.md`](rtk.md)を参照。まずは既存のAgentsView DBへの上記SQLかCodeBurnで傾向をつかみ、1つのsessionのどのturn・どのtool結果がcontextを膨らませたかはcontext-analyzerで掘り下げ、Bash出力が重いと分かったらrtkで削る。claude-traceは、普段使うnative binary版のClaude Code（2.1.113以降）では動かないため導入していない。

### 数字が合わない・出ないとき

- **Cloud Run UIに最近のsessionがない**: そのPCからpushされていない。`fnox exec -- sh -c 'AGENTSVIEW_PG_URL="$AGENTSVIEW_COCKROACH_PUSH_PG_URL" AGENTSVIEW_PG_SCHEMA=agentsview agentsview pg status'`でremote（CockroachDB Cloud）のwatermarkを確認し、`mise run agentsview:cockroach:push:remote`を実行する（「4. local dataとCockroachDBのpush／pull」）。
- **costが付かないsession／model**: そのmodelがLiteLLM価格表にない、またはagentがtokenをlocal logへ書いていない。AgentsViewはagentが書き出したtokenしか集計できない。
- **dashboardが`request timed out`になる**: 期間が長く、CockroachDBへの集計が重なっている。期間を短くして切り分ける。恒常的なら「`HealthCheckContainerError`で初回revisionが起動しない場合」内の`request timed out`の項（`--write-timeout`）を参照。
- **CLIとUIの合計が違う**: CLIはこのPCだけ、UIは全端末。UIでMachineをこのPCに絞ると近い値になる。
