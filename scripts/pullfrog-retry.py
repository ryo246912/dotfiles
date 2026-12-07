#!/usr/bin/env python3
# ログ形式の厳格な判定を回帰テストするため、mise task のインライン処理にしない。
"""Fail closed unless the known OpenCode first-turn quota failure is observed."""

import re
import sys
from pathlib import Path


def can_retry(log: str) -> bool:
    # The action installs a floating CLI range; the ordered log contract is the gate.
    lines = [re.sub(r"^\d{4}-\d\d-\d\dT\S+ ", "", line) for line in log.splitlines()]
    versions = [line for line in lines if line.startswith("version:")]
    if len(versions) != 1 or not re.fullmatch(r"version: \d+\.\d+\.\d+", versions[0]):
        return False
    sessions = [i for i, line in enumerate(lines) if line.startswith("» opencode session: ")]
    if len(sessions) != 1:
        return False
    # Runner checkout and the printed prompt precede any agent execution. Only
    # recognize that wrapper when its action/prompt boundaries are present.
    start = 0
    action = [i for i, line in enumerate(lines) if re.fullmatch(
        r"##\[group\]Run pullfrog/pullfrog@[0-9a-f]{40}", line)]
    if action:
        if len(action) != 1:
            return False
        try:
            start = lines.index("##[endgroup]", action[0]) + 1
        except ValueError:
            return False
    prefix = lines[start:sessions[0]]
    if "##[group]View full prompt" in prefix:
        prompt = prefix.index("##[group]View full prompt")
        try:
            end = prefix.index("##[endgroup]", prompt)
        except ValueError:
            return False
        if versions[0] not in prefix[prompt:end]:
            return False
        prefix = prefix[:prompt] + prefix[end + 1:]
    startup = [
        r"version: \d+\.\d+\.\d+",
        r"» running pullfrog@\^\d+\.\d+\.\d+ via \S+",
        r"» running Pullfrog v\d+\.\d+\.\d+ \(ref: [0-9a-f]{40}\)\.\.\.",
        r"» using pre-created progress comment: \d+ \(issue\)",
        r"» created temp dir at /tmp/pullfrog-\w+",
        r"» wiped \d+ leak-surface file\(s\) from \$RUNNER_TEMP",
        r"» opencode: V2 \(default\)",
        r"» acquired (?:git|scoped MCP|gh|shell) token (?:mirroring \w+ )?\([a-z_:,]+(?: [a-z_:,]+)*\)",
        r'» "opencode/deepseek-v4.1-flash-free" is not a curated alias — passing through as a raw model specifier',
        r"» setting up git configuration\.\.\.",
        r"» git authentication configured",
        r"» codenav on PATH",
        r"\[FastMCP info\] server is running on HTTP Stream at http://127\.0\.0\.1:\d+/mcp",
        r"» MCP server started at http://127\.0\.0\.1:\d+/mcp",
        r"» learnings seeded at /tmp/pullfrog-\w+/notes/pullfrog-learnings\.md \(existing=(?:yes|no)\)",
        r"» summary snapshot seeded at /tmp/pullfrog-\w+/notes/pullfrog-summary\.md \(previous=(?:yes|no)\)",
        r"» model:   opencode/deepseek-v4.1-flash-free",
        r"» effort:  not applied — model not recognized",
        r"» agent:   opencode",
        r"» push:    enabled",
        r"» shell:   restricted",
        r"» timeout: 1h \(default\)",
        r"┌ Instructions ─+┐", r"│.*│", r"└─+┘",
        r"» installed agent-browser skill \(opencode\)",
        r"» installed bundled skills: git-archaeology",
        r"» subagent models: reviewfrog=\(inherit\)",
        r"» opencode server up: http://127\.0\.0\.1:\d+",
        r"\[FastMCP warning\] could not infer client capabilities after 10 attempts\. Connection may be unstable\.",
        r"\[FastMCP info\] HTTP Stream session established",
        r"\[mcp-proxy\] establishing new SSE stream for session ID \S+",
    ]
    if not all(any(re.fullmatch(p, line) for p in startup) for line in prefix):
        return False
    tail = lines[sessions[0] + 1 :]
    # Any model output, token table, tool call, second turn, or unfamiliar line
    # rejects retry. A 429 after useful work is not a safe first-request failure.
    quota = r'.*\(429\): .*"type":"FreeUsageLimitError".*'
    expected = [
        r"» provider error detected \(quota error\): .*Free usage limit reached\..*",
        r"» Pullfrog provider error: " + quota,
        r"» Pullfrog turn completed in \d+ms",
        r"\[mcp-proxy\] received delete request",
        r"\[mcp-proxy\] received delete request for session \S+",
        r"##\[warning\]» pr summary tmpfile unchanged from seed — skipping persist \(agent did not edit it\)",
        r"» learnings: .*unchanged",
        r"» finalized pullfrog check \(failure\)",
        r"» codenav: 0 call\(s\)",
        r"##\[error\]action failed: provider error: " + quota,
    ]
    if len(tail) < len(expected):
        return False
    if not all(re.fullmatch(pattern, line) for pattern, line in zip(expected, tail)):
        return False
    # Never ignore trailing agent output: only the observed runner post-hooks
    # are allowed after the terminal error, including exact checkout commands.
    cleanup = [
        re.escape(line) for line in [
            "Post job cleanup.", "oauth post-hook: no writeback state — skipping",
            "Adding repository directory to the temporary git global config as a safe directory",
            "Removing SSH command configuration", "Removing HTTP extra header",
            "Removing includeIf entries pointing to credentials config files",
            "Cleaning up orphan processes",
        ]
    ] + [
        r"\[command\]/usr/bin/git version", r"git version \d+\.\d+\.\d+",
        r"Temporarily overriding HOME='/home/runner/work/_temp/[0-9a-f-]+' before making global git config changes",
        re.escape("[command]/usr/bin/git config --global --add safe.directory /home/runner/work/dotfiles/dotfiles"),
        re.escape(r"[command]/usr/bin/git config --local --name-only --get-regexp core\.sshCommand"),
        re.escape('[command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp \'core\\.sshCommand\' && git config --local --unset-all \'core.sshCommand\' || :"'),
        re.escape(r"[command]/usr/bin/git config --local --name-only --get-regexp http\.https\:\/\/github\.com\/\.extraheader"),
        re.escape('[command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp \'http\\.https\\:\\/\\/github\\.com\\/\\.extraheader\' && git config --local --unset-all \'http.https://github.com/.extraheader\' || :"'),
        re.escape(r"[command]/usr/bin/git config --local --name-only --get-regexp ^includeIf\.gitdir:"),
        re.escape("[command]/usr/bin/git submodule foreach --recursive git config --local --show-origin --name-only --get-regexp remote.origin.url"),
    ]
    return all(any(re.fullmatch(p, line) for p in cleanup) for line in tail[len(expected):])


if __name__ == "__main__":
    if not can_retry(Path(sys.argv[1]).read_text(encoding="utf-8-sig")):
        sys.exit("Refusing retry: no verified first-turn free-tier 429 failure")
