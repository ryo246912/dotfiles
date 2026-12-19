# syntax=docker/dockerfile:1
#
# Docker Sandboxes 用のカスタム template。
# このディレクトリの mise.toml のツール群を sandbox の
# Linux microVM 側に入れる。ホストの mise で入れたツールは macOS バイナリなので
# sandbox（Linux）では一切使えないため、こちらで別に入れ直す必要がある。
#
# build context は dotfiles リポジトリ側のこのディレクトリ（config/sbx）。
# 配置先（~/.config/sbx）を使うと、実体ファイルでない場合に BuildKit が
# コンテキスト外の symlink を辿れず COPY が "not found" で失敗する:
#   mise run sandbox:build-template
#
# 配置:
#   - lint/ / scripts/ / lefthook-local.yml を `~/.config/sbx` 配下へ COPY する（mise.toml は /mise/config.toml、tasks/ は /mise/tasks）ので、
#     tasks が参照する `${XDG_CONFIG_HOME:-$HOME/.config}/sbx/lint/...` がそのまま解決する。
#   - base image は v3 の公開 workload (docker.io/sbx/<agent>:latest)。
#     VARIANT で agent を切り替え、ツール群入りの template を agent ごとに作る。
#     公開 workload の agent ユーザー・Docker 起動ラベルを継承する。
ARG VARIANT=claude
FROM docker.io/sbx/${VARIANT}:latest

ARG AGENT_HOME=/home/agent

USER root

# curl / ca-certificates / git は base image に入っているが、下の mise のインストールや
# git 操作に必須なので、別のバージョンでビルドしても困らないよう明示しておく。
#
# apt のパッケージリストとダウンロード済み .deb は BuildKit の cache mount に置く。
# image の layer には残らないので apt-get clean / rm -rf /var/lib/apt/lists/* は不要で、
# 再ビルド時は差分だけ取得される。sharing=locked は同時ビルドで apt のロックが競合しないため。
# Ubuntu 系 image の /etc/apt/apt.conf.d/docker-clean は install 後に .deb を消すので、
# cache を効かせるために外して Keep-Downloaded-Packages を有効にする。
RUN rm -f /etc/apt/apt.conf.d/docker-clean \
    && echo 'Binary::apt::APT::Keep-Downloaded-Packages "true";' > /etc/apt/apt.conf.d/keep-cache
RUN \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    --mount=type=cache,target=/var/cache/apt,sharing=locked \
    apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    git \
    passwd \
    rsync \
    zsh

# 既定シェルを zsh にする。
# sbx は /etc/sandbox-persistent.sh を bash 起動時に source する作りなので、
# zsh でも同じ内容を読むよう /etc/zsh/zshenv からも source する。
ENV SHELL=/usr/bin/zsh
# 公開 workload の PAM 設定に依存せず、root としてログインシェルを変更する。
RUN usermod --shell /usr/bin/zsh agent \
    && install -d /etc/zsh \
    && printf '%s\n' \
      '# sbx が書き込む永続環境変数を zsh でも読む（bash 側は sbx 本体が source する）' \
      '[ -r /etc/sandbox-persistent.sh ] && . /etc/sandbox-persistent.sh' \
      >> /etc/zsh/zshenv

# mise を全ユーザーから使える場所へ入れる。
# 2026.12.8 未満は MISE_DATA_DIR 変更時に古い shim へ戻り再帰するため、版と layer cache を固定する。
# renovate: datasource=github-releases depName=jdx/mise
ARG INSTALL_MISE_VERSION=v2026.12.21
RUN curl -fsSL https://mise.run -o /tmp/mise-install.sh \
    && MISE_VERSION="$INSTALL_MISE_VERSION" MISE_INSTALL_PATH=/usr/local/bin/mise sh /tmp/mise-install.sh \
    && rm -f /tmp/mise-install.sh

# data dir と config dir は分ける。同一にすると cache mount からの rsync が
# COPY した config.toml / tasks を上書きしてしまう。
ENV MISE_DATA_DIR=/mise/data \
    MISE_CONFIG_DIR=/mise \
    MISE_STATE_DIR=/mise/state \
    MISE_CACHE_DIR=/mise/cache
# agent セッションは sbx が起動するため、PATH は image 側で確定させる。
# crit ラッパー（scripts/crit）を mise shim より前に置く（docs/crit.md 参照）。
ENV PATH=${AGENT_HOME}/.config/sbx/scripts:/mise/data/shims:$PATH

RUN install -d -o agent -g agent /mise /mise/data /mise/cache /mise/state "${AGENT_HOME}/.config"

# mise install より前に COPY するのは mise.toml だけにする。
# 設定ツリー全体をここで COPY すると、scripts/ を 1 行直しただけで下の重い install layer が
# 無効化されてしまうため、残りは install の後に COPY する。
COPY --chown=agent:agent mise.toml /mise/config.toml
# コンテナ用の sandbox task を先に渡す（ホスト用 tasks/sandbox.toml とは別）。
COPY --chown=agent:agent tasks/sandbox.toml /mise/tasks/sandbox.toml

# Claude Code / Codex は image に入れ、Copilot など残りは起動後に非同期で入れる。
# version は共通の mise.toml で管理する。PATH は mise shim が base image より前になる。
# 特定のツールを外したい場合は --build-arg DISABLE_TOOLS=<tool>,... で指定する。
ARG DISABLE_TOOLS=""
# 起動・再アタッチ時の非同期導入にもビルド時の除外を引き継ぐ。
ENV MISE_DISABLE_TOOLS=${DISABLE_TOOLS}

# root で install して最後に chown する。BuildKit の cache mount の uid を base image の
# agent ユーザーに合わせて決め打ちしないための措置（uid は image 側の都合で変わりうる）。
#
# mise.toml が変わるとこの RUN は必ず再実行されるが、image 対象を毎回ゼロから入れ直すと遅いため、
# インストール済みツール(/mise/data)を cache mount(/mise/data-cache)へ保存し、次回ビルド時に
# 対象ツールの install dir だけ復元してから `mise install` する。差分（バージョンが変わったツール）だけが取得される。
# cache mount は `docker builder prune` で消える（消えても初回と同じ image 対象のインストールになるだけ）。
# root で動くツールの XDG キャッシュ・設定も cache mount に置き、agent のホームに残さない。
# 設定を残すと go の telemetry などが root 所有の ~/.config を作り、sandbox-post-create.sh が
# ~/.config 配下（ssh / nvim / secretlint）を配置できなくなる。
#
# /run/secrets/github_token は build 時に --secret で渡されるホストの GH_TOKEN。
# aqua:/github: backend の API レート制限回避に使う。無くてもビルドは続行する。
#
# mise の trust は実行ユーザーごとに記録されるため、root で `mise trust` しても agent では
# 効かない。ビルド中も実行時も env で宣言する（下の ENV が実行時用）。
RUN --mount=type=secret,id=github_token \
    --mount=type=cache,id=sandbox-mise-cache,target=/mise/cache \
    --mount=type=cache,id=sandbox-mise-data,target=/mise/data-cache,sharing=locked \
    set -eu; \
    export MISE_DISABLE_TOOLS="$DISABLE_TOOLS" \
      MISE_YES=1 \
      MISE_TRUSTED_CONFIG_PATHS=/mise \
      GOMODCACHE=/mise/cache/go-mod \
      GOCACHE=/mise/cache/go-build \
      GOFLAGS=-modcacherw \
      XDG_CACHE_HOME=/mise/cache/xdg \
      XDG_CONFIG_HOME=/mise/cache/xdg-config \
      BUN_INSTALL_CACHE_DIR=/mise/cache/bun; \
    if [ -s /run/secrets/github_token ]; then \
      export GITHUB_TOKEN="$(cat /run/secrets/github_token)"; \
    fi; \
    export CONTAINER_IMAGE_CACHE_DIR=/mise/data-cache; \
    mise run -C /mise --skip-tools sandbox:tools:install-image; \
    rm -rf /mise/data/downloads; \
    mise reshim -C /mise; \
    rsync -a --delete /mise/data/ /mise/data-cache/; \
    mkdir -p /mise/aqua-registry; \
    if [ -d /mise/cache/aqua-registry ]; then \
      cp -a /mise/cache/aqua-registry/. /mise/aqua-registry/; \
    fi; \
    chown -R agent:agent /mise/data /mise/state /mise/aqua-registry

# BuildKit cache mounts are not included in the image. Keep public registry metadata
# available at runtime, including mise's prefer-offline shell/shim resolution.
# extension 登録は非同期導入後に agent として行う。root が作った cache の所有権も戻す。
RUN ln -s /mise/aqua-registry /mise/cache/aqua-registry \
    && chown -R agent:agent /mise/cache

# tasks と設定ツリーは install の後に COPY する（上記の理由でキャッシュを守るため）。
# ~/.config/sbx 配下へ置くので、
# tasks が参照する ${XDG_CONFIG_HOME:-$HOME/.config}/sbx/lint/... がそのまま解決する。
COPY --chown=agent:agent tasks /mise/tasks
# 全体（COPY .）にしないのは、git 管理外の mcp.*.yml や allow-domains.*.txt などの環境別・私的な設定を
# image に焼き込まないため。
COPY --chown=agent:agent lint ${AGENT_HOME}/.config/sbx/lint
COPY --chown=agent:agent scripts ${AGENT_HOME}/.config/sbx/scripts
COPY --chown=agent:agent lefthook-local.yml ${AGENT_HOME}/.config/sbx/lefthook-local.yml

# sandbox 内の Claude Code に、エージェント自身の設定（共有している ~/.claude.json など）にある
# stdio サーバ（npx / uvx）を読み込ませない。sandbox で使う MCP はホストに登録した sbx mcp で、
# gateway は URL で登録されるため remote（HTTP/SSE）は通す（remote の宛先は network policy で別途止まる）。
# base image の managed-settings.json を上書きしないよう drop-in に置く。上の重い install layer を
# 無効化しないよう install の後に COPY する。詳細は docs/docker-sandboxes.md の「MCP の扱い」参照。
COPY claude/mcp-policy.sandbox.json /etc/claude-code/managed-settings.d/50-mcp.json

# mise の trust は実行ユーザーごとに記録されるため、root で trust しても agent では効かない。
# 代わりに trusted path を env で宣言する（sbx-agent は workspace を足した値を --env で渡す）。
ENV MISE_TRUSTED_CONFIG_PATHS=/mise
# workspace の外に clone したリポジトリなど、未 trust の設定がある場所で agent が shim 経由でツールを
# 起動しても失敗させない。その設定は読まずに警告だけ出して続ける（mise 2026.12.2 以降）。
ENV MISE_SHIMS_UNTRUSTED_CONFIG=skip

USER agent
WORKDIR ${AGENT_HOME}/workspace
