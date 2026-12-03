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


def commit(lines: list[str], message: str) -> str:
    Path("a.py").write_text("".join(f"{line}\n" for line in lines))
    git("add", "a.py")
    git("commit", "-q", "-m", message)
    return git("rev-parse", "HEAD")


class MapTargetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cwd = os.getcwd()
        cls.tmp = tempfile.TemporaryDirectory()
        os.chdir(cls.tmp.name)
        git("init", "-q")
        git("config", "user.email", "t@example.com")
        git("config", "user.name", "t")
        base = commit(["c1", "c2", "c3"], "trunk")
        pr1 = commit(["c1", "p1", "c2", "c3"], "pr1")
        pr2 = commit(["p2a", "p2b", "c1", "p1", "c2", "c3"], "pr2")
        pr3 = commit(["p2a", "p2b", "c1", "p1", "c2", "c3", "p3"], "pr3")
        cls.stack = {
            "base": base,
            "head": pr3,
            "prs": [
                {"number": 1, "base": base, "head": pr1},
                {"number": 2, "base": pr1, "head": pr2},
                {"number": 3, "base": pr2, "head": pr3},
            ],
        }

    @classmethod
    def tearDownClass(cls):
        os.chdir(cls.cwd)
        cls.tmp.cleanup()

    def map(self, start: int, end: int) -> dict:
        return stack_review.map_target(self.stack, {"no": 1, "path": "a.py", "start_line": start, "end_line": end})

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


if __name__ == "__main__":
    unittest.main()
