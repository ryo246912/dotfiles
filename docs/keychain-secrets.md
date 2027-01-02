# macOS Keychain で環境変数用のシークレットを管理する

macOS の `security` コマンドで Keychain に値を保存し、必要なシェルや direnv から読み込みます。
保存・取得・削除には、サービス名 `keychain-cli` と用途ごとのアカウント名を使います。
macOS の Keychain が利用できるホストで実行してください。

## navi で操作する

配置元は `config/navi/cheats/keychain.cheat.md` です。`~/dotfiles` の checkout で
`mise bootstrap dotfiles diff` を確認し、`mise bootstrap dotfiles apply` で配置した後、
`navi` で `keychain` を検索します。

- **保存・更新**: アカウント名を入力し、続く `security` の非表示プロンプトで秘密値を2回入力します。
- **取得**: アカウント名を入力すると秘密値を標準出力に表示します。録画・共有しているターミナルやログへの出力に注意してください。
- **削除**: 対象のアカウント名を入力して削除します。
- **メタデータの確認**: サービス名に一致する1件の属性を表示します。複数アカウントの全件一覧にはなりません。全件を確認する場合は macOS の「キーチェーンアクセス」でサービス名を検索してください。

秘密値を navi の入力候補・コマンド引数・シェル変数に入れず、`security` に直接入力します。
`add-generic-password` の `-w` は、値を付けずに必ず末尾へ置きます。省略すると空の値を保存するため、
`-w` 自体は残してください。アカウント名は `read -r` で受け取り、引用して渡すため、空白や引用符を含む名前も1つの引数になります。

この挙動は [Apple の `security` マニュアル](https://github.com/apple-oss-distributions/Security/blob/main/SecurityTool/macOS/security.1)
の `add-generic-password` と、[公開実装](https://github.com/apple-oss-distributions/Security/blob/main/SecurityTool/macOS/keychain_add.c) に基づきます。
端末が使える対話実行で保存してください。

## direnv から読み込む

対象プロジェクトの `.envrc` では、秘密値を直接書かず、保存時と同じサービス名・アカウント名を指定します。

```bash
# 取得に失敗したら、その先へ進まず direnv の読み込みも失敗にする
STRIPE_API_KEY=$(security find-generic-password -s "keychain-cli" -a "stripe_api_key" -w) || return
export STRIPE_API_KEY

# 秘密ではない設定
export APP_NAME="My Cool App"
```

Keychain のロック状態やアクセス制御により、取得時にも確認が必要な場合があります。
読み込んだ値はそのプロセスと子プロセスの環境変数になります。`set -x` や環境変数の全件出力で記録しないでください。
アクセス許可の扱いは [Apple の Keychain アクセス制御の説明](https://support.apple.com/guide/mac-help/kychn002/mac) を参照してください。
