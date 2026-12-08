"""stack 全体の差分に付けたコメントが、その行を足した PR の行へ振り分けられることのテスト。"""

import argparse
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import stack_review


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


def commit_file(path: str, lines: list[str], message: str) -> str:
    Path(path).write_text("".join(f"{line}\n" for line in lines))
    git("add", path)
    git("commit", "-q", "-m", message)
    return git("rev-parse", "HEAD")


def commit(lines: list[str], message: str) -> str:
    return commit_file("a.py", lines, message)


class MapTargetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.addClassCleanup(os.chdir, os.getcwd())
        os.chdir(cls.tmp.name)
        git("init", "-q")
        git("config", "user.email", "t@example.com")
        git("config", "user.name", "t")
        base = commit(["c1", "c2", "c3"], "trunk")
        pr1 = commit(["c1", "p1", "c2", "c3"], "pr1")
        pr2 = commit(["p2a", "p2b", "c1", "p1", "c2", "c3"], "pr2")
        pr3 = commit(["p2a", "p2b", "c1", "p1", "c2", "c3", "p3"], "pr3")
        git("mv", "a.py", "b.py")
        git("commit", "-q", "-m", "rename")
        renamed = commit_file("b.py", ["p2a", "p2b", "c1", "p1", "c2", "c3", "p3", "p4"], "pr4")
        cls.stack = {
            "base": base,
            "head": pr3,
            "prs": [
                {"number": 1, "base": base, "head": pr1},
                {"number": 2, "base": pr1, "head": pr2},
                {"number": 3, "base": pr2, "head": pr3},
            ],
        }
        cls.renamed_stack = {
            "base": base,
            "head": renamed,
            "prs": [*cls.stack["prs"], {"number": 4, "base": pr3, "head": renamed}],
        }
        moved_base = commit_file("x.py", ["k1", "k2"], "trunk x")
        commit_file("x.py", ["k1", "n1", "k2"], "pr5 add")
        git("mv", "x.py", "y.py")
        git("commit", "-q", "-m", "pr5 rename")
        moved_pr5 = git("rev-parse", "HEAD")
        git("mv", "y.py", "z.py")
        git("commit", "-q", "-m", "pr6 rename")
        moved_pr6 = git("rev-parse", "HEAD")
        cls.moved_stack = {
            "base": moved_base,
            "head": moved_pr6,
            "prs": [
                {"number": 5, "base": moved_base, "head": moved_pr5},
                {"number": 6, "base": moved_pr5, "head": moved_pr6},
            ],
        }

    def map(self, start: int, end: int | None, path: str = "a.py", stack: dict | None = None) -> dict:
        target = {"no": 1, "path": path, "start_line": start, "end_line": end}
        return stack_review.map_target(stack or self.stack, target)

    def test_line_shifted_by_later_pr_maps_to_its_line_in_the_pr_that_added_it(self):
        result = self.map(4, 4)
        self.assertEqual((result["pr"], result["start_line_in_pr"], result["line_in_pr"]), (1, None, 2))

    def test_line_added_by_top_pr_maps_to_top_pr(self):
        result = self.map(7, 7)
        self.assertEqual((result["pr"], result["line_in_pr"]), (3, 7))

    def test_range_spanning_prs_maps_to_upper_pr_including_context_lines(self):
        result = self.map(2, 4)
        self.assertEqual((result["pr"], result["start_line_in_pr"], result["line_in_pr"]), (2, 2, 4))

    def test_unchanged_lines_are_left_for_manual_choice(self):
        result = self.map(5, 6)
        self.assertIsNone(result["pr"])
        self.assertIn("変わっていない", result["reason"])

    def test_missing_end_line_maps_single_line(self):
        result = self.map(7, None)
        self.assertEqual((result["pr"], result["start_line_in_pr"], result["line_in_pr"]), (3, None, 7))

    def test_line_in_renamed_file_maps_to_old_path_in_lower_pr(self):
        result = self.map(4, 4, path="b.py", stack=self.renamed_stack)
        self.assertEqual((result["pr"], result["path_in_pr"], result["line_in_pr"]), (1, "a.py", 2))

    def test_line_renamed_twice_maps_to_its_path_in_the_owner_pr_head(self):
        result = self.map(2, 2, path="z.py", stack=self.moved_stack)
        self.assertEqual((result["pr"], result["path_in_pr"], result["line_in_pr"]), (5, "y.py", 2))

    def test_line_not_found_in_owner_pr_head_is_left_for_manual_choice(self):
        with mock.patch.object(stack_review, "path_at", return_value="missing.py"):
            result = self.map(2, 2, path="z.py", stack=self.moved_stack)
        self.assertIsNone(result["pr"])
        self.assertIn("#5 の head で同じ行が見つからない", result["reason"])

    def test_fetch_unshallows_so_lower_pr_head_is_an_ancestor(self):
        origin = os.getcwd()
        with tempfile.TemporaryDirectory() as clone:
            git("clone", "-q", "--depth=1", f"file://{origin}", clone)
            os.chdir(clone)
            try:
                lower, top = self.moved_stack["prs"][0]["head"], self.moved_stack["head"]
                stack_review.fetch({lower, top})
                self.assertTrue(stack_review.is_ancestor(lower, top))
            finally:
                os.chdir(origin)

    def test_unknown_path_is_reported_as_error(self):
        result = self.map(1, 1, path="missing.py")
        self.assertIsNone(result["pr"])
        self.assertIn("blame できない", result["error"])

    def test_unmerged_stack_exits(self):
        ordered = [
            {"number": 1, "headRefOid": self.stack["prs"][2]["head"]},
            {"number": 2, "headRefOid": self.stack["prs"][0]["head"]},
        ]
        with self.assertRaises(SystemExit):
            stack_review.check_rebased(ordered)

    def test_rebased_stack_passes(self):
        ordered = [{"number": pr["number"], "headRefOid": pr["head"]} for pr in self.stack["prs"]]
        stack_review.check_rebased(ordered)

    def test_unknown_commit_in_ancestry_check_exits(self):
        with self.assertRaises(SystemExit):
            stack_review.is_ancestor("0" * 40, self.stack["head"])


class ValidateTargetsTest(unittest.TestCase):
    def test_accepts_target_without_end_line(self):
        targets = [{"no": 1, "path": "a.py", "start_line": 3}]
        self.assertEqual(stack_review.validate_targets(targets), targets)

    def test_rejects_invalid_targets(self):
        for targets in (
            {"path": "a.py"},
            [{"no": 1, "start_line": 1}],
            [{"no": 1, "path": "a.py", "start_line": 0}],
            [{"no": 1, "path": "a.py", "start_line": 5, "end_line": 3}],
            [{"no": 1, "path": "a.py", "start_line": 5, "end_line": 0}],
            [{"no": 1, "path": "a.py", "start_line": "1"}],
        ):
            with self.subTest(targets=targets), self.assertRaises(SystemExit):
                stack_review.validate_targets(targets)


class ResolveNumbersTest(unittest.TestCase):
    STACK: ClassVar[dict] = {"number": 7, "pull_requests": [{"number": 11}, {"number": 12}, {"number": 13}]}

    def resolve(self, api_result, **args):
        namespace = argparse.Namespace(**{"prs": None, "stack": None, "no_stack": False, **args})
        with mock.patch.object(stack_review, "stacks_api", return_value=api_result) as api:
            return stack_review.resolve_numbers("o/r", namespace), api

    def test_single_pr_expands_to_its_stack(self):
        (numbers, stack), _ = self.resolve([self.STACK], prs=[12])
        self.assertEqual((numbers, stack), ([11, 12, 13], 7))

    def test_no_stack_keeps_single_pr(self):
        (numbers, stack), api = self.resolve([self.STACK], prs=[12], no_stack=True)
        self.assertEqual((numbers, stack), ([12], None))
        api.assert_not_called()

    def test_multiple_prs_are_kept_as_given(self):
        (numbers, stack), api = self.resolve([self.STACK], prs=[13, 12])
        self.assertEqual((numbers, stack), ([13, 12], None))
        api.assert_not_called()

    def test_single_pr_without_stack_api_stays_single(self):
        (numbers, stack), _ = self.resolve(None, prs=[12])
        self.assertEqual((numbers, stack), ([12], None))

    def test_stack_number_selects_whole_stack(self):
        (numbers, stack), _ = self.resolve(self.STACK, stack=7)
        self.assertEqual((numbers, stack), ([11, 12, 13], 7))

    def test_pr_in_multiple_stacks_exits(self):
        with self.assertRaises(SystemExit):
            self.resolve([self.STACK, {**self.STACK, "number": 8}], prs=[12])


class OrderStackTest(unittest.TestCase):
    def test_orders_by_branch_chain(self):
        prs = [
            {"number": 3, "baseRefName": "b2", "headRefName": "b3"},
            {"number": 1, "baseRefName": "main", "headRefName": "b1"},
            {"number": 2, "baseRefName": "b1", "headRefName": "b2"},
        ]
        self.assertEqual([pr["number"] for pr in stack_review.order_stack(prs)], [1, 2, 3])

    def test_gap_in_stack_exits(self):
        prs = [
            {"number": 1, "baseRefName": "main", "headRefName": "b1"},
            {"number": 3, "baseRefName": "b2", "headRefName": "b3"},
        ]
        with self.assertRaises(SystemExit):
            stack_review.order_stack(prs)

    def test_branching_stack_exits(self):
        prs = [
            {"number": 1, "baseRefName": "main", "headRefName": "b1"},
            {"number": 2, "baseRefName": "b1", "headRefName": "b2"},
            {"number": 3, "baseRefName": "b1", "headRefName": "b3"},
        ]
        with self.assertRaises(SystemExit):
            stack_review.order_stack(prs)

    def test_cycle_exits(self):
        prs = [
            {"number": 1, "baseRefName": "main", "headRefName": "b1"},
            {"number": 2, "baseRefName": "b2", "headRefName": "b3"},
            {"number": 3, "baseRefName": "b3", "headRefName": "b2"},
        ]
        with self.assertRaises(SystemExit):
            stack_review.order_stack(prs)

    def test_duplicate_head_branch_exits(self):
        prs = [
            {"number": 1, "baseRefName": "main", "headRefName": "b1"},
            {"number": 2, "baseRefName": "b1", "headRefName": "b1"},
        ]
        with self.assertRaises(SystemExit):
            stack_review.order_stack(prs)


class StacksApiTest(unittest.TestCase):
    def call(self, returncode: int, stdout: str = "", stderr: str = ""):
        result = subprocess.CompletedProcess([], returncode, stdout, stderr)
        with mock.patch.object(stack_review.subprocess, "run", return_value=result):
            return stack_review.stacks_api("repos/o/r/stacks/7")

    def test_returns_json(self):
        self.assertEqual(self.call(0, '{"number": 7}'), {"number": 7})

    def test_not_found_is_none(self):
        self.assertIsNone(self.call(1, stderr="gh: Not Found (HTTP 404)"))

    def test_other_failure_exits(self):
        with self.assertRaises(SystemExit):
            self.call(1, stderr="gh: Bad credentials (HTTP 401)")


if __name__ == "__main__":
    unittest.main()
