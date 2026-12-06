#!/usr/bin/env python3
"""Check the repository's version and formatter scheduling contracts (Python 3.11+)."""

import fnmatch
import json
import sys
import tomllib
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


def check_tasks(tasks):
    """Detect a task being scheduled twice through depends or run-task entries."""
    errors = []

    def dependencies(name):
        result = []
        for item in tasks[name].get("depends", []):
            if not isinstance(item, str):
                errors.append(f"task-dependency: {name}: 配列形式の依存は検査未対応です")
                continue
            # mise は glob に一致した自分自身を依存から除くので、同じ扱いにする。
            matches = sorted(match for match in fnmatch.filter(tasks, item) if match != name)
            if not matches:
                errors.append(f"task-dependency: {name}: {item} の対象がありません")
            result.extend(matches)
        return result

    def run_tasks(name):
        result = []
        run = tasks[name].get("run", [])
        for step in run if isinstance(run, list) else []:
            if isinstance(step, dict) and "task" in step:
                if step["task"] in tasks:
                    result.append(step["task"])
                else:
                    errors.append(f"task-dependency: {name}: {step['task']} が未定義です")
        return result

    def reachable(name):
        """Return every task reachable from name and those started by a run entry."""
        found, launched, pending = set(), set(), [name]
        while pending:
            current = pending.pop()
            children = [(child, False) for child in dependencies(current)]
            children += [(child, True) for child in run_tasks(current)]
            for child, by_run in children:
                if by_run:
                    launched.add(child)
                if child not in found:
                    found.add(child)
                    pending.append(child)
        return found, launched

    def branch(name):
        return {name} | reachable(name)[0]

    done = set()

    def visit(name, ancestors):
        if name in ancestors:
            errors.append(f"task-cycle: {' -> '.join((*ancestors, name))}")
            return
        if name in done:
            return
        for child in (*dependencies(name), *run_tasks(name)):
            visit(child, (*ancestors, name))
        done.add(name)

    for name in tasks:
        visit(name, ())
        deps = dependencies(name)
        steps = run_tasks(name)
        # mise は共有 depends を 1 回にまとめるが、run から起動した task は別実行になる。
        # depends の枝同士・run の枝同士・depends と run の間で重複を調べる。
        dep_branches = [branch(child) for child in deps]
        for child, other in ((a, b) for a in deps for b in deps if a != b):
            overlap = reachable(child)[1] & branch(other)
            if overlap:
                errors.append(
                    f"task-duplicate: {name}: {child} の内部タスクも {other} 経由で起動: "
                    f"{', '.join(sorted(overlap))}"
                )
        seen = set()
        for step in steps:
            overlap = seen & branch(step)
            if overlap:
                errors.append(f"task-duplicate: {name}: run が重複: {', '.join(sorted(overlap))}")
            seen |= branch(step)
        overlap = set().union(*dep_branches) & seen
        if overlap:
            errors.append(
                f"task-duplicate: {name}: depends と run が重複: {', '.join(sorted(overlap))}"
            )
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
