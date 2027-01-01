<div align="center">

# ryo's dotfiles

**cross-platform dotfiles & multi-agent AI coding setup**

![macOS](https://img.shields.io/badge/macOS-000000?style=for-the-badge&logo=apple&logoColor=white)
![WSL2](https://img.shields.io/badge/WSL2-FCC624?style=for-the-badge&logo=linux&logoColor=black)
![zsh](https://img.shields.io/badge/zsh-4EAA25?style=for-the-badge&logo=zsh&logoColor=white)
![tmux](https://img.shields.io/badge/tmux-1BB91F?style=for-the-badge&logo=tmux&logoColor=white)
![Neovim](https://img.shields.io/badge/Neovim-57A143?style=for-the-badge&logo=neovim&logoColor=white)
![mise](https://img.shields.io/badge/managed_by-mise-7C3AED?style=for-the-badge)

<!-- 画面キャプチャ: docs/images/screenshot.png を追加してこの行を <img src="docs/images/screenshot.png" width="800" alt="Ghostty と tmux の作業画面" /> に置き換える -->

</div>

## 🧰 What I use

- OS: [macOS](https://www.apple.com/macos/) / Windows([WSL2](https://learn.microsoft.com/windows/wsl/))
- Shell: [zsh](https://www.zsh.org/) + [sheldon](https://sheldon.cli.rs/)（plugin manager）
- Terminal: [Ghostty](https://ghostty.org/) + [tmux](https://github.com/tmux/tmux)
- Editor: [VSCode](https://code.visualstudio.com/) / [Neovim](https://neovim.io/)
- AI エージェント: [Claude Code](https://code.claude.com/docs/en/overview) / [Codex](https://github.com/openai/codex) / [T3 Code](https://t3.codes/)
- AI の周辺ツール: [rulesync](https://github.com/dyoshikawa/rulesync)（ルール生成）、[APM](https://github.com/microsoft/apm)（skill 配布）、[Docker Sandboxes](https://www.docker.com/products/docker-sandboxes/) (`sbx`)

## 🚀 Setup

初回は mise の導入や git の設定などの手順があるため、[setup](docs/setup.md) を上から順に実行します。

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
