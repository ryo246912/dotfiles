#!/usr/bin/env python3
"""Check the repository's version and formatter scheduling contracts (Python 3.11+)."""

# Graph traversal and cross-file contract checks are clearer here than in inline mise tasks.

import fnmatch
import json
import sys
import tomllib
from collections import Counter
from functools import cache
from pathlib import Path

TASK_DIRECTORIES = ("tasks", "config/mise/tasks", "config/devcontainer/tasks")
OXLINT_PINS = ("mise.toml", "config/mise/config.toml", "config/devcontainer/mise.toml")


def load_toml(path):
    with path.open("rb") as stream:
        return tomllib.load(stream)


def check_versions(root):
    errors = []
    versions = [load_toml(root / path)["tools"]["npm:oxlint"] for path in OXLINT_PINS]
    if len(set(versions)) != 1:
        errors.append("oxlint-version: project・global・devcontainer の pin が一致しません")
    schema = json.loads((root / "config/devcontainer/lint/oxlint.json").read_text())["$schema"]
    expected = (
        "https://raw.githubusercontent.com/oxc-project/oxc/"
        f"oxlint_v{versions[0]}/npm/oxlint/configuration_schema.json"
    )
    if schema != expected:
        errors.append("oxlint-schema: schema URL を mise の pin と揃えてください")
    return errors


def task_matches(name, pattern):
    """Match colon-separated groups; only a whole ** group crosses separators.

    See https://mise.jdx.dev/tasks/running-tasks.html#wildcards.
    """
    groups, patterns = name.split(":"), pattern.split(":")

    @cache
    def match(group, part):
        if part == len(patterns):
            return group == len(groups)
        if patterns[part] == "**":
            # A trailing :** still requires the separator and a following group.
            if part == len(patterns) - 1:
                return group < len(groups)
            return match(group, part + 1) or (group < len(groups) and match(group + 1, part))
        return (
            group < len(groups)
            and fnmatch.fnmatchcase(groups[group], patterns[part])
            and match(group + 1, part + 1)
        )

    return match(0, 0)


def check_tasks(tasks):
    """Detect a task being scheduled twice through depends or run-task entries."""
    errors = []

    def targets(owner, pattern, *, exclude_self=False):
        if not isinstance(pattern, str):
            errors.append(f"task-dependency: {owner}: タスク参照は文字列で指定してください")
            return []
        if "{" in pattern or "}" in pattern:
            errors.append(
                f"task-dependency: {owner}: {pattern}: brace alternation は検査未対応です。"
                "タスク名を個別に列挙してください"
            )
            return []
        # mise gives exact names priority over wildcard expansion.
        candidates = (
            [pattern]
            if pattern in tasks
            else sorted(task for task in tasks if task_matches(task, pattern))
        )
        matches = [task for task in candidates if not exclude_self or task != owner]
        if not matches:
            errors.append(f"task-dependency: {owner}: {pattern} の対象がありません")
        return matches

    def dependencies(name):
        result = []
        for item in tasks[name].get("depends", []):
            if not isinstance(item, str):
                errors.append(f"task-dependency: {name}: 配列形式の依存は検査未対応です")
                continue
            # mise excludes self-matches only from depends, not run entries.
            result.extend(targets(name, item, exclude_self=True))
        return result

    def run_tasks(name):
        result = []
        run = tasks[name].get("run", [])
        for step in run if isinstance(run, list) else []:
            if not isinstance(step, dict):
                continue
            references = [step["task"]] if "task" in step else []
            multiple = step.get("tasks", [])
            if isinstance(multiple, list):
                references.extend(multiple)
            else:
                errors.append(
                    f"task-dependency: {name}: run の tasks は文字列の配列で指定してください"
                )
            invocation = []
            for task in references:
                invocation.extend(targets(name, task))
            if invocation:
                result.append(tuple(invocation))
        return result

    def dependency_closure(names):
        found, pending = set(), list(names)
        while pending:
            current = pending.pop()
            if current not in found:
                found.add(current)
                pending.extend(dependencies(current))
        return found

    @cache
    def executions(*names):
        # depends は同じ invocation 内で共有し、各 run は新しい invocation を起動する。
        scope = dependency_closure(names)
        counts = Counter(scope)
        for owner in scope:
            for step in run_tasks(owner):
                counts.update(executions(*step))
        return counts

    done = set()

    def visit(name, ancestors):
        if name in ancestors:
            errors.append(f"task-cycle: {' -> '.join((*ancestors, name))}")
            return
        if name in done:
            return
        children = dependencies(name) + [task for step in run_tasks(name) for task in step]
        for child in children:
            visit(child, (*ancestors, name))
        done.add(name)

    for name in tasks:
        visit(name, ())
    # 循環があると invocation の展開は終了しない。
    if any(error.startswith("task-cycle:") for error in errors):
        return sorted(set(errors))
    for name in tasks:
        duplicates = sorted(task for task, count in executions(name).items() if count > 1)
        if duplicates:
            errors.append(f"task-duplicate: {name}: 複数回起動: {', '.join(duplicates)}")
    return sorted(set(errors))


def check(root):
    errors = check_versions(root)
    for directory in TASK_DIRECTORIES:
        tasks = {}
        for path in sorted((root / directory).glob("*.toml")):
            for name, definition in load_toml(path).items():
                if name in tasks:
                    errors.append(f"task-definition: {directory}: {name} が重複しています")
                tasks[name] = definition
        errors.extend(f"{directory}: {error}" for error in check_tasks(tasks))
    return errors


def main():
    root = Path(__file__).resolve().parents[1]
    try:
        errors = check(root)
    except (OSError, ValueError, KeyError) as exc:
        print(f"config-contract: {exc}", file=sys.stderr)
        return 1
    for error in errors:
        print(error, file=sys.stderr)
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
