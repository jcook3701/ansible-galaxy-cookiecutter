# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
{% raw %}"""Read-only role contract inspection, used by Molecule and pytest."""

import argparse
import json
from pathlib import Path
from typing import Any

import yaml


def inspect_role(root: Path, role_name: str) -> dict[str, Any]:
    """Parse role files and check literal includes; report missing interfaces."""
    role = root / "roles" / role_name
    if not role.is_dir() or role.parent != root / "roles":
        raise ValueError(f"Unknown role: {role_name}")
    errors: list[str] = []
    gaps: list[str] = []
    parsed: dict[Path, Any] = {}
    for folder in ("defaults", "vars", "tasks", "handlers", "meta"):
        for path in sorted((role / folder).rglob("*.yml")):
            try:
                parsed[path] = yaml.safe_load(path.read_text(encoding="utf-8"))
            except yaml.YAMLError as exc:
                errors.append(f"{path.relative_to(role)}: {exc}")
    main = parsed.get(role / "tasks/main.yml")
    runnable = isinstance(main, list) and bool(main)
    if not runnable:
        gaps.append("No runnable tasks/main.yml")
    if not isinstance(parsed.get(role / "defaults/main.yml"), dict):
        gaps.append("No populated defaults/main.yml")
    if not isinstance(parsed.get(role / "meta/argument_specs.yml"), dict):
        gaps.append("No populated argument_specs.yml")
    if not (role / "README.md").is_file():
        gaps.append("No role README.md")
    errors.extend(task_errors(role, parsed))
    return {
        "role": role_name,
        "yaml_files": len(parsed),
        "runnable_main": runnable,
        "interface_gaps": gaps,
        "errors": errors,
    }


def task_errors(role: Path, parsed: dict[Path, Any]) -> list[str]:
    """Check the static task list and include contracts."""
    errors: list[str] = []
    for path, value in parsed.items():
        if path.is_relative_to(role / "tasks") or path.is_relative_to(
            role / "handlers"
        ):
            if value is not None and not isinstance(value, list):
                errors.append(f"{path.relative_to(role)} must be a task list")
            for task in walk(value):
                for key in ("include_tasks", "import_tasks"):
                    entry = task.get("ansible.builtin." + key, task.get(key))
                    if isinstance(entry, dict):
                        entry = entry.get("file")
                    if (
                        not isinstance(entry, str)
                        or "{{" in entry
                        or entry.startswith("/")
                    ):
                        continue
                    if (
                        not (path.parent / entry).is_file()
                        and not (role / "tasks" / entry).is_file()
                    ):
                        errors.append(f"{path.relative_to(role)}: missing task {entry}")
                for key in ("include_role", "import_role"):
                    entry = task.get("ansible.builtin." + key, task.get(key))
                    if isinstance(entry, dict) and (
                        "task_from" in entry or "file" in entry
                    ):
                        errors.append(
                            f"{path.relative_to(role)}: invalid {key} argument"
                        )
    return errors


def walk(value: Any) -> Any:
    """Walk nested YAML mappings without executing tasks."""
    if isinstance(value, dict):
        yield value
        for nested in value.values():
            yield from walk(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from walk(nested)


def main() -> int:
    """Check one role or all roles in the current collection."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--role", default="")
    args = parser.parse_args()
    root = args.root.resolve()
    names = (
        [args.role]
        if args.role
        else sorted(
            path.name
            for path in (root / "roles").glob("*")
            if path.is_dir() and (path / "tasks").is_dir()
        )
    )
    results = [inspect_role(root, name) for name in names]
    print(json.dumps(results))
    return int(any(result["errors"] for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
{% endraw %}
