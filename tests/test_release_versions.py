# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verify exact generated collection version preparation."""

import importlib
import json
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
from cookiecutter.main import cookiecutter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".cookiecutter_includes/hooks"))
versions: Any = importlib.import_module("post_gen_logic.release_versions")
VERSION = "1.0.0"


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


@pytest.mark.parametrize("docs", [False, True])
def test_version_patch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, docs: bool
) -> None:
    monkeypatch.setenv("CI", "true")
    root = Path(
        cookiecutter(
            str(ROOT),
            no_input=True,
            output_dir=str(tmp_path),
            extra_context={
                "namespace": "example",
                "project_name": "Version Smoke",
                "version": VERSION,
                "add_github_docs": False,
                "add_sphinx_docs": False,
            },
        )
    )
    if docs:
        jekyll = root / "docs/jekyll"
        jekyll.mkdir(parents=True)
        (jekyll / "Makefile").write_text(f'VERSION := "{VERSION}"\n')
        (jekyll / "_config.yml").write_text(f'version: "{VERSION}"\n')
        sphinx = root / "docs/sphinx"
        sphinx.mkdir(parents=True)
        metadata = json.dumps(
            json.dumps({"project_name": "Version Smoke", "version": VERSION})
        )
        (sphinx / "conf.py").write_text(
            "import json\n"
            f"metadata = json.loads(json.loads({metadata!r}))  # fmt: skip\n"
            'release = metadata["version"]\n'
        )
        versions.configure_documentation_versions(root, VERSION)
        before = (root / "pyproject.toml").read_bytes()
        versions.configure_documentation_versions(root, VERSION)
        assert (root / "pyproject.toml").read_bytes() == before
    git(root, "init", "-b", "feat-001")
    git(root, "config", "user.name", "Synthetic Test")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "add", "-A")
    git(root, "commit", "-m", "chore: synthetic published baseline")
    base = git(root, "rev-parse", "HEAD")
    git(root, "commit", "--allow-empty", "-m", "fix: synthetic package fix")
    head = git(root, "rev-parse", "HEAD")
    out = tmp_path / "prepared"
    subprocess.run(
        [
            sys.executable,
            ".github/scripts/release_prepare.py",
            "--baseline",
            base,
            "--published-version",
            VERSION,
            "--current-version",
            VERSION,
            "--output",
            str(out),
        ],
        cwd=root,
        check=True,
    )
    assert json.loads((out / "plan.json").read_text())["proposed_version"] == "1.0.1"
    assert git(root, "rev-parse", "HEAD") == head
    assert not git(root, "status", "--porcelain")
    git(root, "apply", str(out / "version.patch"))
    expected = {
        "pyproject.toml",
        "galaxy.yml",
        "Makefile",
        "docs/cookiecutter_input.json",
    }
    if docs:
        expected.update({"docs/jekyll/Makefile", "docs/jekyll/_config.yml"})
        namespace = {"__file__": str(root / "docs/sphinx/conf.py")}
        exec(
            compile(
                (root / "docs/sphinx/conf.py").read_text(),
                namespace["__file__"],
                "exec",
            ),
            namespace,
        )
        assert namespace["release"] == "1.0.1"
    assert set(git(root, "diff", "--name-only").splitlines()) == expected
    assert (
        tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
        == "1.0.1"
    )
    assert not git(root, "tag", "--list")
