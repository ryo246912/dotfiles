# Raycast と代替ランチャー

## 比較表

| 観点                                                  | Raycast                                                                                                       | Tinycast                                                                                                                                                                                           | Vicinae                                                                                                                                              |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| 位置づけ                                              | 多機能な macOS 生産性ランチャー                                                                               | SwiftUI + AppKit 製の macOS 専用ランチャー                                                                                                                                                         | Qt/C++ 製の macOS/Linux/Windows 向けランチャー                                                                                                       |
| 軽量性                                                | 比較の基準                                                                                                    | 公式 README が「100 MB 未満の RAM」「サードパーティ依存なし」を明記                                                                                                                                | 公式 README は native/high-performance とするが、Raycast より軽量だと判断できる公称 RAM 値や同条件ベンチマークはない                                 |
| 基本機能                                              | アプリ/ファイル検索、計算、Clipboard History、Snippets、Quicklinks、Window Management、ブラウザータブ検索など | アプリ/ファイル検索、計算、Clipboard History、Snippets、Quicklinks、Window Management、Calendar、Notes など                                                                                        | アプリ/ファイル検索、計算、Clipboard History、Snippets、Quicklinks、Window/Workspace、ブラウザータブ検索など                                         |
| Raycast Extension                                     | 公式ランタイム/Store                                                                                          | 独自の JavaScriptCore shim。実機調査では view command 147 個中 114 個が描画できたとしており、完全互換ではない                                                                                      | React/TypeScript Extension と Raycast Store を統合する互換ランタイム。完全互換の保証ではない                                                         |
| Script Commands                                       | 対応                                                                                                          | custom shell command はあるが、Raycast Script Commands 互換としては案内されていない                                                                                                                | Raycast Script Commands 互換                                                                                                                         |
| AI                                                    | Raycast AI（今回は評価対象外）                                                                                | 任意。BYOK/ローカル CLI 連携で、初期状態は無効                                                                                                                                                     | 組み込み AI は公式の機能一覧にない                                                                                                                   |
| 設定の Git 管理                                       | `.rayconfig` はバイナリで diff/手編集不可                                                                     | `.tinycast` は archive。その内部は JSON/JSONL/Markdown だが、そのままでは通常の Git diff/手編集に不向き                                                                                            | `~/.config/vicinae/settings.json` が設定の元データ。GUI の変更も JSON に反映され、`imports` でファイル分割可能。password preference は書き込まれない |
| Raycast 設定の移行                                    | 不要                                                                                                          | `.rayconfig` の import に対応。ただし全項目の移行を保証しない                                                                                                                                      | `.rayconfig` の一括 import は公式文書に記載がないため、JSON を作り直す                                                                               |
| 同期                                                  | Raycast アカウントの Sync                                                                                     | クラウド同期なし。JSON を自分で同期                                                                                                                                                                | クラウド同期なし。設定 JSON を自分で同期                                                                                                             |
| ライセンス                                            | プロプライエタリ                                                                                              | AGPL-3.0                                                                                                                                                                                           | GPL-3.0                                                                                                                                              |
| **Raycast にはあり、本ツールにはない/制限があるもの** | —                                                                                                             | Raycast Sync/Teams、Store Extension の完全互換、Extension の `menu-bar` command、Raycast OAuth proxy、WebSocket/一部 Node API、Extension からの Raycast AI・BrowserExtension・WindowManagement API | Raycast Sync/Teams、`.rayconfig` 一括 import、Raycast AI。macOS 固有 API や未実装 API を使う Extension は個別確認が必要                              |

「互換」は Raycast Store の全 Extension が動くという意味ではない。特に Tinycast は[未対応 API を明記](https://github.com/abue-ammar/tinycast/blob/main/docs/features/extensions.md#what-isnt-supported-yet)している。
Vicinae も [Raycast API 互換レイヤー](https://docs.vicinae.com/extensions/introduction) で実行するため、使用中の Extension ごとに動作確認する。

## Tinycast 側で Git 管理できる設定

Tinycast の **Settings → Backup** は、選択した Settings & Shortcuts、Clipboard History、Snippets、
Notes、Launcher Learning を 1 個の `.tinycast` archive に出力する。内部は JSON、JSONL、Markdown
だが、archive のままでは通常のテキスト diff はできない。Extension、AI chat history、Keychain、
cache は含まれず、keystroke listening や第三者コード実行など capability を有効にする設定も
安全上の理由から除外される。追跡する場合は秘密情報を確認し、archive を opaque backup として
扱う。内部ファイルを展開して編集しても、アプリへ直接適用できる設定の元データにはならない。

## Vicinae 側で Git 管理できる設定

Vicinae は `~/.config/vicinae/settings.json` を直接読み書きする。GUI で設定した keybind、theme、
favorite、fallback、provider/entrypoint 設定なども同ファイルへ反映される。`imports` を使えば、
例えば keybind と provider を別 JSON に分けて chezmoi 管理できる。password preference、履歴、
cache、Extension 本体などは設定ファイルとは別であり、秘密情報や生成データを追跡しない。

### Shortcuts / Snippets（共有分 + PC ごとの分）

shortcuts・snippets は `~/.local/share/vicinae/{shortcuts,snippets}/*.json` に保存され、`imports` のような分割の
仕組みがない。`templates/vicinae/{shortcuts,snippets}.json.tera` に書き、mise の template で生成する（`mise.mac.toml`）。

- メールアドレスや、個人・仕事を特定できる URL（amazon のほしい物リスト・食べログ・仕事のリポジトリ）は
  テンプレートに枠だけ置き、値を git 管理外の `templates/vicinae/vicinae.secret.yaml`（雛形は `*.sample`）に書く。
  `mise.mac.toml` の `[vars]` で読み込み、テンプレートから `{{ vars.<key> | json_encode }}` で埋める
- PC ごとに要る・要らないが分かれるもの（仕事用など）は枠を `{% if vars.<key> is defined %}` で囲み、
  値を書いた PC でだけ出す。名前も公開したくないものは名前ごと YAML に置く
- `[vars]` で読めるのは文字列・数値・真偽値だけ（リストは不可）で、拡張子は `.yaml` にする（`.yml` は dotenv として読まれて失敗する）。
  そのため項目を増やすときはテンプレートに枠を足し、値だけを YAML に書く
- GUI での追加・編集と利用回数（`openCount`）は次の apply で上書きされる。変更はテンプレートに書く
- Vicinae を終了してから apply し、apply 後に起動し直す（起動時にしか読まず、起動中は shortcuts を利用のたびにメモリ上の一覧で書き戻すため）
- Git の post-checkout / post-merge は、この2ファイルを常に保留する。Vicinae を終了してから
  `mise run bootstrap:dotfiles:apply` を実行し、起動し直す。GUI だけで追加した項目は事前にテンプレートへ取り込む
- `mise run bootstrap:dotfiles:diff` と `mise run bootstrap:dotfiles:apply-interactive` は、この2ファイルの変更有無だけを表示する。
  内容を確認するときだけ、記録・画面共有のない端末で `DOTFILES_SHOW_SENSITIVE_DIFF=1 mise run bootstrap:dotfiles:diff` を実行する。
  生の `mise bootstrap dotfiles diff` は秘密値を含む内容を出力するので、通常は上記 task を使う

初回は apply の前に、既存の JSON にあってテンプレートに無いもの（apply で消えるもの）を確認し、必要ならテンプレートに枠を足す。

```sh
for kind in shortcuts snippets; do
  ids=$(grep -oE '"(sct|snp)-[0-9a-f]+"' "templates/vicinae/$kind.json.tera" | jq -s .)
  jq -r --argjson ids "$ids" '.[] | select(.id as $i | $ids | index($i) | not) | "\(.id)\t\(.name)"' \
    "$HOME/.local/share/vicinae/$kind/$kind.json"
done
```

## 参考資料

- [Tinycast repository](https://github.com/abue-ammar/tinycast)
- [Tinycast backup format](https://github.com/abue-ammar/tinycast/blob/main/docs/features/backup.md)
- [Tinycast Raycast Extension runtime](https://github.com/abue-ammar/tinycast/blob/main/docs/features/extensions.md)
- [Vicinae repository](https://github.com/vicinaehq/vicinae)
- [Vicinae default configuration](https://github.com/vicinaehq/vicinae/blob/main/extra/config.jsonc)
- [Vicinae extensions](https://docs.vicinae.com/extensions/introduction)
- [Raycast: Import & Export](https://manual.raycast.com/import-export)
