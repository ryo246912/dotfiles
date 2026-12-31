<div align="center">

# ryo's dotfiles

**cross-platform dotfiles & multi-agent AI coding setup**

![macOS](https://img.shields.io/badge/macOS-000000?style=for-the-badge&logo=apple&logoColor=white)
![WSL2](https://img.shields.io/badge/WSL2-FCC624?style=for-the-badge&logo=linux&logoColor=black)
![zsh](https://img.shields.io/badge/zsh-4EAA25?style=for-the-badge&logo=zsh&logoColor=white)
![tmux](https://img.shields.io/badge/tmux-1BB91F?style=for-the-badge&logo=tmux&logoColor=white)
![Neovim](https://img.shields.io/badge/Neovim-57A143?style=for-the-badge&logo=neovim&logoColor=white)
![mise](https://img.shields.io/badge/managed_by-mise-7C3AED?style=for-the-badge)

mise 1 つで macOS / WSL2 の環境を再現します。導入は [🚀 Setup](docs/setup.md) から。

</div>

## ✨ Highlights

- 📦 **1 つのツールで管理** — ファイル配置・パッケージ・ツールのバージョンを [mise](https://mise.jdx.dev/)（`[dotfiles]` / `mise bootstrap`）にまとめる
- 🖥️ **クロスプラットフォーム** — macOS と Windows(WSL2) で共通の設定を使い、差分は OS・ロール別の config に分ける
- 🤖 **AI エージェント前提** — Claude Code / Codex の設定、skill、ルールをコードとして管理し、sandbox 内で動かす
- 🔄 **自動で最新に保つ** — ツールのバージョンは Renovate が更新する

## 🧰 Stack

| 分類                   | ツール                                                                         |
| ---------------------- | ------------------------------------------------------------------------------ |
| OS                     | macOS / Windows(WSL2)                                                          |
| Shell                  | zsh + [sheldon](https://sheldon.cli.rs/)（plugin manager）、zabrze（略語展開） |
| Terminal               | [Ghostty](https://ghostty.org/) + [tmux](https://github.com/tmux/tmux)         |
| Editor                 | VSCode / Neovim                                                                |
| Git                    | lazygit、delta、hunk、gwq / worktrunk（worktree 管理）                         |
| 検索・移動             | fzf、zoxide、atuin、yazi、navi                                                 |
| AI エージェント        | Claude Code、Codex、rulesync（ルール生成）、APM（skill 配布）、rtk（出力圧縮） |
| 隔離環境・シークレット | Docker Sandboxes (`sbx`)、fnox                                                 |

## 🚀 Setup

初回は mise の導入や git の設定などの手順があるため、[setup](docs/setup.md) を上から順に実行します。

mise とリポジトリの用意ができた後の適用は、次の 2 段階です（macOS の例）。

```sh
MISE_ENV=mac mise bootstrap dotfiles apply --yes # ① 設定ファイルを配置
mise trust ~/.config/mise/config.mac.toml
MISE_ENV=mac mise bootstrap                      # ② パッケージとツールを導入
```

```mermaid
flowchart LR
  repo["dotfiles リポジトリ"] -- "① dotfiles apply" --> home["~/.config, ~/.local, ~/.claude など"]
  home -- "② mise bootstrap" --> env["パッケージ・ツール・AI skill"]
```

## 🗂️ Layout

| パス                          | 内容                                     |
| ----------------------------- | ---------------------------------------- |
| `config/`                     | `~/.config` に配置する共通設定           |
| `config-mac/` `config-linux/` | OS 別の設定                              |
| `local/`                      | `~/.local`（自作コマンドは `local/bin`） |
| `claude/` `codex/` `apm/`     | AI エージェントの設定と skill の依存定義 |
| `templates/`                  | 環境ごとに生成するファイルの雛形         |
| `tasks/`                      | mise tasks                               |
| `docs/`                       | 各機能の詳しいドキュメント               |
