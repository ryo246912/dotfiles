"""mutate.py が作業ツリーを書き換えずに変異を走らせるかのテスト。"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "mutate.py"
sys.path.insert(0, str(SCRIPT.parent))
from mutate import SpecError, apply, build_sandbox, judge, run

MODULE = "def clamp(n):\n    if n < 0:\n        return 0\n    return n\n"
TEST = (
    "import unittest\nfrom calc import clamp\n\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_negative(self):\n        self.assertEqual(clamp(-1), 0)\n"
)


class MutateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.repo = root / "repo"
        (self.repo / "pkg" / "deps").mkdir(parents=True)
        (self.repo / "pkg" / "calc.py").write_text(MODULE, encoding="utf-8")
        (self.repo / "pkg" / "test_calc.py").write_text(TEST, encoding="utf-8")
        (self.repo / "pkg" / "deps" / "big.txt").write_text("x", encoding="utf-8")
        self.work = root / "work"

    def tearDown(self):
        self.tmp.cleanup()

    def spec(self, mutants):
        spec = {
            "card": "c1",
            "copy": ["pkg/calc.py", "pkg/test_calc.py"],
            "cwd": "pkg",
            "command": [sys.executable, "-m", "unittest", "test_calc"],
            "mutants": mutants,
        }
        path = self.work / "c1.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(spec), encoding="utf-8")
        return path

    def run_script(self, spec, *extra):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", str(self.repo)]
            + ["--sandbox", str(self.work / "mutants" / "c1"), "--spec", str(spec)]
            + ["--out", str(self.work / "c1.result.json"), *extra],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_records_killed_and_survived_without_touching_repo(self):
        spec = self.spec(
            [
                {"id": "m1", "reason": "r1", "file": "pkg/calc.py", "lines": [2, 2]}
                | {"find": "n < 0", "replace": "n < -5"},
                {"id": "m2", "reason": "r2", "file": "pkg/calc.py", "lines": [4, 4]}
                | {"find": "return n", "replace": "return n + 0"},
            ]
        )
        result = self.run_script(spec)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads((self.work / "c1.result.json").read_text(encoding="utf-8"))
        self.assertEqual(data["baseline"]["status"], "passed")
        self.assertEqual([m["status"] for m in data["mutants"]], ["killed", "survived"])
        self.assertEqual((self.repo / "pkg" / "calc.py").read_text(encoding="utf-8"), MODULE)
        self.assertFalse((self.work / "mutants" / "c1").exists())

    def test_ambiguous_find_is_an_error(self):
        spec = self.spec([{"id": "m1", "file": "pkg/calc.py", "find": "n", "replace": "m"}])
        result = self.run_script(spec)
        data = json.loads((self.work / "c1.result.json").read_text(encoding="utf-8"))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(data["mutants"][0]["status"], "error")

    def test_sandbox_copies_targets_and_links_the_rest(self):
        sandbox = self.work / "box"
        build_sandbox(self.repo, sandbox, ["pkg/calc.py"], "pkg")
        self.assertFalse((sandbox / "pkg").is_symlink())
        self.assertFalse((sandbox / "pkg" / "calc.py").is_symlink())
        self.assertTrue((sandbox / "pkg" / "deps").is_symlink())
        self.assertTrue((sandbox / "pkg" / "test_calc.py").is_symlink())

    def test_sandbox_makes_cwd_real_and_starts_clean(self):
        sandbox = self.work / "box"
        build_sandbox(self.repo, sandbox, ["pkg/calc.py"], "pkg/deps")
        self.assertFalse((sandbox / "pkg" / "deps").is_symlink())
        self.assertTrue((sandbox / "pkg" / "deps" / "big.txt").is_symlink())
        (sandbox / "pkg" / "left.txt").write_text("x", encoding="utf-8")
        build_sandbox(self.repo, sandbox, ["pkg/calc.py"], "pkg")
        self.assertFalse((sandbox / "pkg" / "left.txt").exists())

    def test_sandbox_under_repo_plan_skips_its_own_ancestors(self):
        sandbox = self.repo / "plan" / ".pr-code-structure-review" / "box"
        sandbox.parent.mkdir(parents=True)
        build_sandbox(self.repo, sandbox, ["pkg/calc.py"], "pkg")
        self.assertFalse((sandbox / "plan").exists())
        self.assertTrue((sandbox / "pkg" / "deps").is_symlink())

    def test_refuses_to_write_through_symlink(self):
        sandbox = self.work / "box"
        build_sandbox(self.repo, sandbox, ["pkg/calc.py"], "pkg")
        mutant = {"file": "pkg/test_calc.py", "find": "clamp(-1)", "replace": "clamp(1)"}
        with self.assertRaises(SpecError):
            apply(sandbox, mutant)
        self.assertEqual((self.repo / "pkg" / "test_calc.py").read_text(encoding="utf-8"), TEST)

    def test_refuses_existing_directory_it_did_not_create(self):
        other = self.work / "mutants" / "c1"
        other.mkdir(parents=True)
        (other / "keep.txt").write_text("keep", encoding="utf-8")
        spec = self.spec([])
        result = self.run_script(spec)
        self.assertEqual(result.returncode, 2)
        self.assertTrue((other / "keep.txt").exists())

    def test_syntax_error_is_not_a_kill(self):
        spec = self.spec(
            [
                {
                    "id": "m1",
                    "file": "pkg/calc.py",
                    "lines": [2, 2],
                    "find": "n < 0:",
                    "replace": "n <",
                }
            ]
        )
        self.run_script(spec)
        data = json.loads((self.work / "c1.result.json").read_text(encoding="utf-8"))
        self.assertEqual(data["mutants"][0]["status"], "error")

    def test_import_error_is_not_a_kill(self):
        spec = self.spec(
            [
                {
                    "id": "m1",
                    "file": "pkg/calc.py",
                    "lines": [1, 1],
                    "find": "def clamp",
                    "replace": "def clamp2",
                }
            ]
        )
        self.run_script(spec)
        data = json.loads((self.work / "c1.result.json").read_text(encoding="utf-8"))
        self.assertEqual(data["mutants"][0]["status"], "error")

    def test_import_error_before_long_output_is_not_a_kill(self):
        script = "print('ImportError: x'); print('.' * 5000); print('FAILED (errors=1)'); exit(1)"
        outcome = run([sys.executable, "-c", script], self.repo, 30)
        self.assertNotIn("ImportError", outcome["output"])
        self.assertEqual(judge(outcome), "error")

    def test_missing_runner_leaves_mutants_unrun(self):
        spec = self.spec([{"id": "m1", "file": "pkg/calc.py", "find": "n < 0", "replace": "n < 1"}])
        data = json.loads(spec.read_text(encoding="utf-8"))
        data["command"] = ["no-such-runner-for-pr-code-structure-review"]
        spec.write_text(json.dumps(data), encoding="utf-8")
        result = self.run_script(spec)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads((self.work / "c1.result.json").read_text(encoding="utf-8"))
        self.assertEqual(data["baseline"]["status"], "error")
        self.assertEqual(data["mutants"][0]["status"], "not-run")

    def test_baseline_without_tests_leaves_mutants_unrun(self):
        spec = self.spec([{"id": "m1", "file": "pkg/calc.py", "find": "n < 0", "replace": "n < 1"}])
        data = json.loads(spec.read_text(encoding="utf-8"))
        data["command"] = [sys.executable, "-c", "pass"]
        spec.write_text(json.dumps(data), encoding="utf-8")
        self.run_script(spec)
        data = json.loads((self.work / "c1.result.json").read_text(encoding="utf-8"))
        self.assertEqual(data["mutants"][0]["status"], "not-run")

    def test_writes_through_links_stop_the_run(self):
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        spec = self.spec([])
        data = json.loads(spec.read_text(encoding="utf-8"))
        data["command"] = [sys.executable, "-c", "open('deps/new.txt', 'w').close()"]
        spec.write_text(json.dumps(data), encoding="utf-8")
        result = self.run_script(spec)
        self.assertEqual(result.returncode, 3)
        self.assertFalse((self.work / "c1.result.json").exists())

    def test_writes_to_existing_untracked_files_stop_the_run(self):
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        spec = self.spec([])
        data = json.loads(spec.read_text(encoding="utf-8"))
        data["command"] = [sys.executable, "-c", "open('deps/big.txt', 'w').write('y')"]
        spec.write_text(json.dumps(data), encoding="utf-8")
        result = self.run_script(spec)
        self.assertEqual(result.returncode, 3)
        self.assertFalse((self.work / "c1.result.json").exists())

    def test_rejects_paths_outside_repo(self):
        spec = self.spec([])
        data = json.loads(spec.read_text(encoding="utf-8"))
        data["copy"].append("../escape.py")
        spec.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.run_script(spec).returncode, 2)


if __name__ == "__main__":
    unittest.main()
