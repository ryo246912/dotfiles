# 個人設定を消す install の成功・失敗を再現するため、mise task の外で unittest と mock を使う。
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
TASKS = tomllib.loads((ROOT / "config/mise/tasks/dev.toml").read_text())


def task_python(name, delimiter):
    return TASKS[name]["run"].split(f"python3 - <<'{delimiter}'\n", 1)[1].rsplit(
        f"\n{delimiter}", 1
    )[0]


class MigrationTest(unittest.TestCase):
    def test_personal_settings_survive_success_and_failure(self):
        for fails in (False, True):
            with self.subTest(fails=fails), tempfile.TemporaryDirectory() as directory:
                home = Path(directory)
                expected = {}
                for harness in (".claude", ".agents"):
                    root = home / harness / "skills"
                    for name, relative in (
                        ("pr-author-all-review", "work3.md"),
                        ("pr-reviewer-all-review", "work2.md"),
                        ("pr-behavior-review", "config.md"),
                        ("pr-behavior-review", "lessons/owner/repo/note.md"),
                    ):
                        path = root / name / relative
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(str(path.relative_to(home)))
                        expected[path] = path.read_text()
                    (root / "pr-author-all-review/SKILL.md").write_text("old")

                def install(arguments, check):
                    self.assertEqual(
                        arguments, ["apm", "install", "-g", "--only", "apm", "--frozen"]
                    )
                    self.assertTrue(check)
                    for harness in (".claude", ".agents"):
                        root = home / harness / "skills"
                        shutil.rmtree(root)
                        path = root / "pr-author-all-review/SKILL.md"
                        path.parent.mkdir(parents=True)
                        path.write_text("new")
                    if fails:
                        raise subprocess.CalledProcessError(7, arguments)

                with (
                    patch("pathlib.Path.home", return_value=home),
                    patch("subprocess.run", side_effect=install),
                    patch.dict("os.environ", {"usage_frozen": "true"}),
                ):
                    code = task_python("apm:deploy", "PYDEPLOY")
                    if fails:
                        with self.assertRaises(subprocess.CalledProcessError):
                            exec(compile(code, "apm:deploy", "exec"), {})
                    else:
                        exec(compile(code, "apm:deploy", "exec"), {})
                for path, content in expected.items():
                    self.assertEqual(path.read_text(), content)
                self.assertEqual(
                    (home / ".claude/skills/pr-author-all-review/SKILL.md").read_text(),
                    "new",
                )

    def test_local_skill_generation_reports_missing_rulesync_and_failures(self):
        for tool_status in (None, 0, 7):
            with (
                self.subTest(tool_status=tool_status),
                tempfile.TemporaryDirectory() as directory,
            ):
                home = Path(directory)
                source = home / ".config/rulesync/.rulesync/skills"
                source.mkdir(parents=True)
                bin_dir = home / "bin"
                bin_dir.mkdir()
                if tool_status is not None:
                    tool = bin_dir / "rulesync"
                    tool.write_text(
                        '#!/bin/sh\n'
                        'printf "%s\\n" "$PWD" "$@" > "$HOME/invocation"\n'
                        f'exit {tool_status}\n'
                    )
                    tool.chmod(0o755)
                result = subprocess.run(
                    ["/bin/bash", "-c", TASKS["rulesync:generate-local-skills"]["run"]],
                    env={"HOME": str(home), "PATH": str(bin_dir)},
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(
                    result.returncode, 1 if tool_status is None else tool_status
                )
                if tool_status is None:
                    self.assertIn("rulesync is not installed", result.stderr)
                else:
                    self.assertEqual(
                        (home / "invocation").read_text().splitlines(),
                        [
                            str(source.parents[1]), "generate", "--targets",
                            "claudecode,codexcli", "--features", "skills",
                        ],
                    )

    def test_command_source_migration_preserves_unowned_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / ".apm/apm_modules/classmethod/tsumiki/commands"
            source.mkdir(parents=True)
            (source / "sample.md").write_text("Sample workflow\n")
            legacy = home / ".config/rulesync/.rulesync/skills/tsumiki-sample"
            legacy.mkdir(parents=True)
            (legacy / "SKILL.md").write_text("old")
            setting = legacy.parent / "pr-fix/config.md"
            setting.parent.mkdir()
            setting.write_text("personal")
            state = home / ".local/state/apm-command-sync/generated-paths.json"
            state.parent.mkdir(parents=True)
            state.write_text('[".config/rulesync/.rulesync/skills/tsumiki-sample"]')
            with patch("pathlib.Path.home", return_value=home):
                for _ in range(2):
                    exec(compile(task_python("apm:sync-commands", "PY"), "sync", "exec"), {})
            self.assertFalse(legacy.exists())
            self.assertEqual(setting.read_text(), "personal")
            self.assertIn(
                "Sample workflow",
                (home / ".config/rulesync/.rulesync-commands/skills/tsumiki-sample/SKILL.md")
                .read_text(),
            )


if __name__ == "__main__":
    unittest.main()
