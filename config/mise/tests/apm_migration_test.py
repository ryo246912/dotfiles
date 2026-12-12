# 個人設定を消す install の成功・失敗を再現するため、mise task の外で unittest と mock を使う。
import json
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
            self.assertTrue(legacy.exists())
            self.assertEqual(setting.read_text(), "personal")
            self.assertIn(
                "Sample workflow",
                (home / ".config/rulesync/.rulesync-commands/skills/tsumiki-sample/SKILL.md")
                .read_text(),
            )

    def test_retargeted_managed_root_never_deletes_new_target(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / ".apm/apm_modules/classmethod/tsumiki/commands"
            source.mkdir(parents=True)
            (source / "sample.md").write_text("Sample workflow\n")
            first = home / "first"
            second = home / "second"
            first.mkdir()
            second.mkdir()
            harness = home / ".agents"
            harness.mkdir()
            managed = harness / "skills"
            managed.symlink_to(first, target_is_directory=True)
            with patch("pathlib.Path.home", return_value=home):
                code = compile(task_python("apm:sync-commands", "PY"), "sync", "exec")
                exec(code, {})
                victim = second / "tsumiki-sample"
                victim.mkdir()
                (victim / "personal.md").write_text("unrelated settings")
                managed.unlink()
                managed.symlink_to(second, target_is_directory=True)
                with self.assertRaisesRegex(ValueError, "Managed root changed"):
                    exec(code, {})
            self.assertEqual((victim / "personal.md").read_text(), "unrelated settings")

    def test_invalid_late_manifest_path_does_not_partially_delete_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / ".apm/apm_modules/classmethod/tsumiki/commands"
            source.mkdir(parents=True)
            (source / "sample.md").write_text("Sample workflow\n")
            with patch("pathlib.Path.home", return_value=home):
                code = compile(task_python("apm:sync-commands", "PY"), "sync", "exec")
                exec(code, {})
                state = home / ".local/state/apm-command-sync/generated-paths.json"
                data = json.loads(state.read_text())
                output = next(home / path for path in data["paths"] if (home / path).exists())
                data["paths"].append("../unowned")
                state.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, "Invalid generated path"):
                    exec(code, {})
                self.assertTrue(output.exists())

    def test_restore_failure_preserves_backup_and_install_error(self):
        for install_fails in (False, True):
            with self.subTest(install_fails=install_fails), tempfile.TemporaryDirectory() as directory:
                home = Path(directory)
                setting = home / ".claude/skills/pr-behavior-review/config.md"
                setting.parent.mkdir(parents=True)
                setting.write_text("personal")
                original_copy = shutil.copy2
                backups = []

                def copy(source, destination, **kwargs):
                    if str(source).startswith(str(home)):
                        backups.append(Path(destination))
                        return original_copy(source, destination, **kwargs)
                    raise OSError("restore denied")

                def install(arguments, check):
                    setting.unlink()
                    if install_fails:
                        raise subprocess.CalledProcessError(7, arguments)

                with (
                    patch("pathlib.Path.home", return_value=home),
                    patch("subprocess.run", side_effect=install),
                    patch("shutil.copy2", side_effect=copy),
                ):
                    expected = subprocess.CalledProcessError if install_fails else ExceptionGroup
                    with self.assertRaises(expected) as caught:
                        exec(compile(task_python("apm:deploy", "PYDEPLOY"), "deploy", "exec"), {})
                if install_fails:
                    self.assertEqual(caught.exception.returncode, 7)
                    self.assertIsInstance(caught.exception.__cause__, ExceptionGroup)
                self.assertEqual(backups[0].read_text(), "personal")
                shutil.rmtree(backups[0].parents[2])


if __name__ == "__main__":
    unittest.main()
