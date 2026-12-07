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
        for version in ["0.1.167", "0.1.168", "0.2.0", "1.0.0"]:
            with self.subTest(version=version):
                self.assertTrue(retry.can_retry(LOG.replace("0.1.167", version)))
        timestamped = "\n".join("2026-12-05T13:25:58.000Z " + line for line in LOG.splitlines())
        self.assertTrue(retry.can_retry(timestamped))

    def test_action_startup_and_runner_cleanup(self):
        log = Path(__file__).with_name("fixtures").joinpath("pullfrog-first-quota.log").read_text(encoding="utf-8")
        self.assertTrue(retry.can_retry(log))
        self.assertTrue(retry.can_retry(log.replace("version: 0.1.167", "version: 0.1.168")))
        lines = log.splitlines()
        # Printed prompt/runner inputs are data; all execution output surrounding
        # the prompt and session must reject unexpected work or unknown messages.
        prompt = lines.index("##[group]View full prompt")
        end = lines.index("##[endgroup]", prompt)
        for index in list(range(2, prompt + 1)) + list(range(end + 1, len(lines) + 1)):
            for activity in ["» pullfrog_create_review({})", "» pullfrog_push_branch({})",
                             "Model output", "token usage: 100", "Unknown line",
                             "» Pullfrog turn completed in 1ms", "» opencode session: second"]:
                with self.subTest(index=index, activity=activity):
                    self.assertFalse(retry.can_retry("\n".join(lines[:index] + [activity] + lines[index:])))

    def test_opened_run_progress_comment(self):
        log = Path(__file__).with_name("fixtures").joinpath("pullfrog-first-quota.log").read_text(encoding="utf-8")
        # Opened-run startup observed in run 47759709706, before any agent session.
        marker = "» created temp dir"
        prefix, suffix = log.split(marker, 1)
        line = "» using pre-created progress comment: 7473226584 (issue)"
        opened = prefix + line + "\n" + marker + suffix
        self.assertTrue(retry.can_retry(opened))
        for malformed in [line + " extra", line.replace("7473226584", "unknown"),
                          line.replace("(issue)", "(review)"), "Unknown startup line"]:
            self.assertFalse(retry.can_retry(opened.replace(line, malformed)))
        self.assertFalse(retry.can_retry(opened + "\n" + line))

    def test_rejects_work_before_quota_failure(self):
        for activity in [
            "» pullfrog_create_review({})",
            "» pullfrog_push_branch({})",
            "» write({})",
            "Model output",
            "» Pullfrog turn completed in 1000ms",
            "» subagent started: reviewfrog",
            "token usage: 100", "Unknown line",
            "» opencode session: ses_second",
        ]:
            for index in range(len(LOG.splitlines()) + 1):
                with self.subTest(activity=activity, index=index):
                    lines = LOG.splitlines()
                    lines.insert(index, activity)
                    self.assertFalse(retry.can_retry("\n".join(lines)))

    def test_rejects_each_missing_failure_line(self):
        lines = LOG.splitlines()
        for index in range(len(lines) - 1):
            with self.subTest(index=index):
                self.assertFalse(retry.can_retry("\n".join(lines[:index] + lines[index + 1:])))

    def test_rejects_unknown_or_incomplete_logs(self):
        for log in [
            "",
            LOG.replace("version: 0.1.167\n", ""),
            LOG.replace("0.1.167", "latest"),
            LOG.replace("0.1.167", "0.1.168 extra"),
            LOG.replace("version: 0.1.167", "version: 0.1.167\nversion: 0.1.168"),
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
