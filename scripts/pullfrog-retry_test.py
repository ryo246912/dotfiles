#!/usr/bin/env python3
# ログ判定の境界条件を標準ライブラリで検証するため、mise task から分離する。
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("retry", Path(__file__).with_name("pullfrog-retry.py"))
retry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retry)

# 47524923237 の初回 quota failure ログ。セッション ID とエラー本文を短縮。
QUOTA = '(429): {"type":"error","error":{"type":"FreeUsageLimitError"}}'
LOG = "\n".join([
    "version: 0.1.167",
    "» opencode session: ses_example",
    "» provider error detected (quota error): Free usage limit reached.",
    "» Pullfrog provider error: " + QUOTA,
    "» Pullfrog turn completed in 246ms",
    "[mcp-proxy] received delete request",
    "[mcp-proxy] received delete request for session session-example",
    "##[warning]» pr summary tmpfile unchanged from seed — skipping persist (agent did not edit it)",
    "» learnings: read 0/51 sections, unchanged",
    "» finalized pullfrog check (failure)",
    "» codenav: 0 call(s)",
    "##[error]action failed: provider error: " + QUOTA,
    "Post job cleanup.",
])


class RetryTest(unittest.TestCase):
    def test_initial_quota_failure(self):
        self.assertTrue(retry.can_retry(LOG))
        timestamped = "\n".join("2026-12-05T13:25:58.000Z " + line for line in LOG.splitlines())
        self.assertTrue(retry.can_retry(timestamped))

    def test_rejects_work_before_quota_failure(self):
        for activity in [
            "» pullfrog_create_review({})",
            "» pullfrog_push_branch({})",
            "» write({})",
            "Model output",
            "» Pullfrog turn completed in 1000ms",
            "» subagent started: reviewfrog",
        ]:
            with self.subTest(activity=activity):
                self.assertFalse(retry.can_retry(LOG.replace(
                    "» provider error detected", activity + "\n» provider error detected")))

    def test_rejects_unknown_or_incomplete_logs(self):
        for log in [
            "",
            LOG.replace("0.1.167", "0.1.168"),
            LOG.replace("FreeUsageLimitError", "RateLimitError"),
            LOG.replace("(429)", "(500)"),
            LOG.replace("» codenav: 0 call(s)", "» codenav: 1 call(s)"),
            LOG.replace("» learnings:", "Unknown cleanup\n» learnings:"),
            LOG[:LOG.index("##[error]")],
            LOG + "\n» opencode session: ses_second",
        ]:
            with self.subTest(log=log):
                self.assertFalse(retry.can_retry(log))


if __name__ == "__main__":
    unittest.main()
