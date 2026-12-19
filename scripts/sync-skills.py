#!/usr/bin/env python3
"""Install pinned personal skills without putting downloaded sources in dotfiles.

Filesystem ownership, conflict checks and staged generation are kept in Python;
embedding this transaction in a mise shell task would obscure failure handling.
"""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "config/rulesync/skill-sources"
TARGETS = {"claudecode": ["skills"], "codexcli": ["skills"]}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".skills-")
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(data, stream, indent=2)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def run(args, cwd, private=False):
    env = os.environ.copy()
    if env.get("GH_TOKEN") and not env.get("GITHUB_TOKEN"):
        env["GITHUB_TOKEN"] = env["GH_TOKEN"]
    if private and not (env.get("GITHUB_TOKEN") or env.get("GH_TOKEN")):
        if shutil.which("gh"):
            token = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)
            if token.returncode == 0:
                env["GITHUB_TOKEN"] = token.stdout.strip()
    result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True)
    if result.returncode:
        # Private source paths and contents must not leak into public task logs.
        details = " (private source; check authentication and pinned ref)" if private else "\n" + result.stderr + result.stdout
        raise RuntimeError(f"{args[0]} {args[1]} failed{details}")


def selected_groups():
    requested = os.environ.get("DOTFILES_PRIVATE_SKILL_GROUPS", "")
    groups = [g.strip() for g in requested.split(",") if g.strip()]
    if set(groups) - {"private", "work3"}:
        raise ValueError("DOTFILES_PRIVATE_SKILL_GROUPS accepts only private,work3")
    return ["public", *sorted(set(groups))]


def valid_path(name):
    p = Path(name)
    if (p.is_absolute() or ".." in p.parts or len(p.parts) < 4
            or p.parts[0] not in {".claude", ".agents"} or p.parts[1] != "skills"
            or not re.fullmatch(r"[A-Za-z0-9_-]+", p.parts[2])):
        raise ValueError("Invalid owned skill path")
    return p


def inventory(directory):
    result = {}
    for harness in (".claude", ".agents"):
        for file in sorted((directory / harness / "skills").rglob("*")):
            if file.is_symlink():
                raise ValueError("Skill outputs cannot contain symlinks")
            if file.is_file():
                key = file.relative_to(directory).as_posix()
                valid_path(key)
                result[key] = digest(file)
    return result


def generate(stage, groups, update=False):
    inputs = stage / "input/skills"
    inputs.mkdir(parents=True)
    names = set()
    for group in groups:
        work = stage / group
        work.mkdir()
        for name in ("rulesync.jsonc", "rulesync.lock"):
            source = SOURCES / group / name
            if source.exists():
                shutil.copy2(source, work / name)
            elif name == "rulesync.jsonc":
                raise FileNotFoundError(source)
        run(["rulesync", "install", "--update" if update else "--frozen"], work, group != "public")
        curated = work / ".rulesync/skills/.curated"
        for skill in sorted(curated.iterdir()) if curated.exists() else []:
            if not skill.is_dir() or not (skill / "SKILL.md").is_file():
                raise ValueError("Unexpected installed skill layout")
            if skill.name in names:
                raise ValueError("Skill name collision across selected sources")
            if any(p.is_symlink() for p in skill.rglob("*")) or skill.is_symlink():
                raise ValueError("Installed skills cannot contain symlinks")
            names.add(skill.name)
            # These are our reviewed, pinned sources. Normal inputs retain native
            # argument-hint / invocation policy, unlike curated generation.
            shutil.copytree(skill, inputs / skill.name)
    write_json(stage / "rulesync.jsonc", {
        "targets": TARGETS, "inputRoots": ["input"], "global": False, "delete": False,
    })
    run(["rulesync", "generate"], stage, len(groups) > 1)
    return inventory(stage)


def assert_destination(root, relative):
    target = root / valid_path(relative)
    for parent in (target, *target.parents):
        if parent == root:
            break
        if parent.is_symlink():
            raise ValueError(f"Refusing symlink at {parent}")
    if target.exists() and not target.is_file():
        raise ValueError(f"Expected a regular file: {target}")
    return target


def deploy(cache, files, destination, state):
    state_file = state / "owned-files.json"
    previous = json.loads(state_file.read_text()) if state_file.exists() else {}
    if not isinstance(previous, dict):
        raise ValueError("Invalid ownership state")
    # Adopt only byte-identical outputs from the explicitly requested migration.
    legacy_file = SOURCES / "legacy-files.json"
    legacy = json.loads(legacy_file.read_text()) if not state_file.exists() and legacy_file.exists() else {}
    changes = []
    for name in sorted(set(previous) | set(files)):
        target = assert_destination(destination, name)
        current = digest(target) if target.exists() else None
        desired = files.get(name)
        if current == desired:
            if desired is None or stat.S_IMODE(target.stat().st_mode) == (cache / name).stat().st_mode & 0o700:
                continue
        elif current is not None and current != previous.get(name) and current not in legacy.get(name, []):
            raise ValueError(f"Locally modified or unowned skill file: {target}")
        changes.append((name, target))
    backups = []
    try:
        for name, target in changes:
            backups.append((target, target.read_bytes() if target.exists() else None,
                            target.stat().st_mode if target.exists() else None))
            if name in files:
                target.parent.mkdir(parents=True, exist_ok=True)
                fd, temporary = tempfile.mkstemp(dir=target.parent, prefix=".skills-")
                os.close(fd)
                try:
                    shutil.copy2(cache / name, temporary)
                    # Private source files must remain private even when a parent
                    # directory predates this installer and is world-readable.
                    os.chmod(temporary, (cache / name).stat().st_mode & 0o700)
                    os.replace(temporary, target)
                finally:
                    Path(temporary).unlink(missing_ok=True)
            else:
                target.unlink(missing_ok=True)
        write_json(state_file, files)
    except BaseException:
        for target, content, mode in reversed(backups):
            if content is None:
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(content)
                target.chmod(mode)
        raise
    # Only empty directories left by owned files are removed. User additions stay.
    for name in set(previous) - set(files):
        parent = (destination / name).parent
        while parent != destination and parent.name != "skills":
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent
    print(f"Skills synchronized: {len(files)} files; {len(changes)} changed")


def update_locks(stage, groups):
    # Parse all results before writing, then prepare replacements and rollback
    # copies on the same filesystem as the tracked locks.
    updates = {}
    for group in groups:
        generated = stage / group / "rulesync.lock"
        updates[group] = json.loads(generated.read_text()) if generated.exists() else None
    with tempfile.TemporaryDirectory(dir=SOURCES, prefix=".skills-locks-") as temp:
        pending = Path(temp)
        originals = {}
        for group, data in updates.items():
            target = SOURCES / group / "rulesync.lock"
            originals[group] = target.exists()
            if target.exists():
                shutil.copy2(target, pending / (group + ".backup"))
            if data is not None:
                write_json(pending / group, data)
        changed = []
        try:
            for group, data in updates.items():
                target = SOURCES / group / "rulesync.lock"
                if data is None:
                    target.unlink(missing_ok=True)
                else:
                    os.replace(pending / group, target)
                changed.append(group)
        except BaseException:
            for group in reversed(changed):
                target = SOURCES / group / "rulesync.lock"
                if originals[group]:
                    os.replace(pending / (group + ".backup"), target)
                else:
                    target.unlink(missing_ok=True)
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["sync", "update"])
    parser.add_argument("--destination", type=Path, default=Path.home())
    parser.add_argument("--data-dir", type=Path, default=Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "dotfiles-skills")
    parser.add_argument("--state-dir", type=Path, default=Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "dotfiles-skills")
    args = parser.parse_args()
    os.umask(0o077)
    groups = selected_groups()
    for path in (args.data_dir, args.state_dir):
        path.mkdir(parents=True, exist_ok=True)
        path.chmod(0o700)
    with (args.state_dir / "sync.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.action == "update":
            with tempfile.TemporaryDirectory(dir=args.data_dir) as temp:
                stage = Path(temp)
                generate(stage, groups, update=True)
                update_locks(stage, groups)
            print("Selected skill lockfiles updated; review the diff before sync")
            return
        key = hashlib.sha256(Path(__file__).read_bytes())
        key.update(subprocess.check_output(["rulesync", "--version"]))
        for group in groups:
            key.update(group.encode())
            for name in ("rulesync.jsonc", "rulesync.lock"):
                source = SOURCES / group / name
                key.update(source.read_bytes() if source.exists() else b"missing-lock")
        cache = args.data_dir / key.hexdigest()
        manifest = cache / "files.json"
        files = json.loads(manifest.read_text()) if manifest.exists() else None
        if files is None or inventory(cache) != files:
            with tempfile.TemporaryDirectory(dir=args.data_dir) as temp:
                stage = Path(temp)
                files = generate(stage, groups)
                write_json(stage / "files.json", files)
                if cache.exists():
                    shutil.rmtree(cache)
                shutil.copytree(stage, cache)
        deploy(cache, files, args.destination.resolve(), args.state_dir)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
