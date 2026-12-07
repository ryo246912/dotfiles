#!/usr/bin/env python3
# ログ形式の厳格な判定を回帰テストするため、mise task のインライン処理にしない。
"""Fail closed unless the known OpenCode first-turn quota failure is observed."""

import re
import sys
from pathlib import Path


def can_retry(log: str) -> bool:
    # The action bootstraps a semver CLI range. Recheck its logging contract before
    # allowing a new runtime version; missing/changed logs must never enable retry.
    lines = [re.sub(r"^\d{4}-\d\d-\d\dT\S+ ", "", line) for line in log.splitlines()]
    if lines.count("version: 0.1.167") != 1:
        return False
    sessions = [i for i, line in enumerate(lines) if line.startswith("» opencode session: ")]
    if len(sessions) != 1:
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
    return all(re.fullmatch(pattern, line) for pattern, line in zip(expected, tail))


if __name__ == "__main__":
    if not can_retry(Path(sys.argv[1]).read_text(encoding="utf-8-sig")):
        sys.exit("Refusing retry: no verified first-turn free-tier 429 failure")
