# git / Docker credential

アプリ・API の secret は fnox、Git の認証は credential helper で管理します。
Docker の credential 設定はローカル状態として扱い、dotfiles では管理しません。

## git: `credential.helper`

HTTPS 認証を繰り返さずに済むよう、`templates/git/config.tera` の `[credential]` で OS ごとに helper を設定します。

| OS         | helper                                                                                              | 保存先                             | 永続化                 |
| ---------- | --------------------------------------------------------------------------------------------------- | ---------------------------------- | ---------------------- |
| macOS      | `osxkeychain`                                                                                       | macOS Keychain（暗号化）           | 永続（再起動後も残る） |
| WSL2/Linux | `manager`（[git-credential-manager](https://github.com/git-ecosystem/git-credential-manager), GCM） | `pass`（GPG 暗号化されたファイル） | 永続（GPG 鍵で暗号化） |

Windows は WSL2 側で適用するため、Tera の `os()` による macOS / それ以外の分岐です。

WSL2/Linux には `osxkeychain` 相当の OS keychain 連携が標準に無いため、GCM +
`pass`（GPG ベースの credential store）を使い、コミット署名に使っている既存の GPG 鍵
（`user.signingkey`）でそのまま暗号化して永続化している。

1. `pass` の store を、コミット署名に使っている GPG 鍵（`templates/git/config.tera` の
   `user.signingkey`）で初期化する。ハードコードすると鍵ローテーション時に複数箇所を
   更新することになるため、`git config` から直接参照する:
   ```sh
   pass init "$(git config user.signingkey)"
   ```
2. GCM を git の credential helper として登録する。`configure` が書くのは
   `credential.helper = manager` のみで、`credential.credentialStore = gpg` は
   `templates/git/config.tera` 側が既に設定済みの値を GCM が読むだけなので、
   `configure` 実行後もそちらが上書きされることはない:
   ```sh
   git-credential-manager configure
   ```
3. 非対話 TTY での pinentry は `setup-git-gpg`（`local/bin/setup-git-gpg`）と
   `config/zsh/lazy/wsl.zsh` の `GPG_TTY` export で既に設定済みなので追加対応は不要。

GitHub への push は `templates/git/config.tera` の `pushInsteadOf` で SSH 運用に寄せているため、この
`credential.helper` は GitHub の HTTPS clone や、ほかの HTTPS git host（社内 GitLab 等）で使います。

### 動作確認

```sh
git config credential.helper
# macOS: osxkeychain
# WSL2/Linux: manager

# WSL2/Linux のみ（macOS では `credentialStore` は未設定で osxkeychain が直接使われる）
git config credential.credentialStore
# gpg

pass show git-credential-manager/<host> # GCM が保存したエントリを pass 側からも確認できる
```

実際に HTTPS 認証が必要なホストへ一度アクセスし、2回目以降パスワードを聞かれなければ有効。

## Docker credential

`docker login`の認証情報は`~/.docker/config.json`から参照される。credential storeが設定されて
いない場合、認証情報は同ファイルの`auths`へbase64エンコードされるだけで保存されるため、暗号化
されたsecretとしては扱えない。

`credsStore`を設定すると、認証情報の保存を`docker-credential-<値>`という外部credential helperへ
委譲できる。たとえば`"credsStore": "desktop"`はDocker Desktop付属の
`docker-credential-desktop`を使用する。Docker DesktopではOSのkeychainと連携するcredential
storeがインストール・設定されるため、通常はDocker Desktopが生成した設定をそのまま利用する。

`credHelpers`はレジストリごとに使用するhelperを指定する設定であり、対象レジストリでは
`credsStore`より優先される。helperバイナリはDocker CLIを実行する環境の`PATH`に必要となる。
Docker Desktopを使わないLinux環境では、環境に応じて`docker-credential-pass`や
`docker-credential-secretservice`などを用意する。

### Linux/WSL2 で pass を使う場合

`pass` と `docker-credential-pass` を Docker CLI と同じ環境に導入し、使用する GPG 秘密鍵を
インポートしてから、認証情報を保存する前に store を初期化する。`pass` は Linux 用の
`mise bootstrap` で導入されるが、Docker helper の導入と store の初期化は手動で行う。
Windows ではこの手順を WSL2 内で実行する。ネイティブ Windows の Docker 設定は配布しない。

```sh
command -v pass
command -v docker-credential-pass
gpg --list-secret-keys --keyid-format LONG
```

未初期化の場合は、上で確認した鍵の ID または fingerprint を指定して `pass init <GPG_KEY_ID>` を
一度実行する。Git 用に同じ store を初期化済みなら再実行は不要。`PASSWORD_STORE_DIR` や
`GNUPGHOME` を指定している場合は、初期化時と Docker 実行時で同じ値を使う。

初期化後、ローカルの Docker 設定で `"credsStore": "pass"` を設定する。他のキーや既存の
`credHelpers` は保持し、レジストリ別の指定が優先される点に注意する。`docker login` の前に
`docker-credential-pass list` が成功することを確認する。

詳細は [Docker credential helpers](https://github.com/docker/docker-credential-helpers#usage) と
[Docker login](https://docs.docker.com/reference/cli/docker/login/#credential-stores) を参照。

### このリポジトリでの扱い

`~/.docker/config.json`にはcredential設定だけでなく、`auths`、`currentContext`、`plugins`、
`features`などDocker DesktopやCLIが更新するマシン固有の状態も含まれる。そのため、
ファイル全体を dotfiles 管理の対象外とする。

設定内容は次のコマンドで確認する。`auths`の各要素に`auth`が直接含まれている場合は、credential
storeへ移行するため、利用環境に適したhelperを用意してから`docker logout`と`docker login`を
やり直す。

```sh
jq '{credsStore, credHelpers, auths}' ~/.docker/config.json

docker logout <registry>
docker login <registry>
```
