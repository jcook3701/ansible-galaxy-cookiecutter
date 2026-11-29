# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verify the specialized collection lifecycle and generated files."""

import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from cookiecutter.main import cookiecutter

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("ci", [True, False])
def test_collection_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ci: bool
) -> None:
    """Preserve specialized files while the shared hook seeds collection directories."""
    if ci:
        monkeypatch.setenv("CI", "true")
    else:
        monkeypatch.delenv("CI", raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    project = Path(
        cookiecutter(
            str(ROOT),
            no_input=True,
            output_dir=str(tmp_path / "output"),
            extra_context={
                "project_name": "Test Collection",
                "namespace": "example",
                "description": 'A "quoted" collection',
                "add_github_docs": False,
                "add_sphinx_docs": False,
                "_hooks": {
                    "post_gen_make_cmds": dict.fromkeys(
                        (
                            "python-install",
                            "git-init",
                            "pre-commit-init",
                            "changelog",
                            "build-docs",
                        ),
                        False,
                    )
                },
            },
        )
    )
    assert project.name == "example.test_collection"
    for folder in (
        "roles",
        "playbooks",
        "plugins/modules",
        "tests/units/plugins",
        "tests/integration/targets",
        "changelogs/fragments",
    ):
        assert (project / folder).is_dir()
    for name in (
        "galaxy.yml",
        "Makefile",
        "README.md",
        "LICENSE.md",
        "meta/runtime.yml",
    ):
        assert (project / name).is_file()
    assert not (project / "STARTER.md").exists()
    assert not (project / ".git").exists()
    assert not (project / ".venv").exists()
    assert not (home / ".config/nutri-matic").exists()
    with (project / "pyproject.toml").open("rb") as stream:
        assert tomllib.load(stream)["project"]["description"] == 'A "quoted" collection'
    context = json.loads((project / "docs/cookiecutter_input.json").read_text())
    assert context["project_slug"] == "example.test_collection"
    makefile = (project / "Makefile").read_text()
    for target in (
        "galaxy-build",
        "galaxy-install",
        "galaxy-publish",
        "autodoc",
        "changelog-lint",
    ):
        assert f"{target}:" in makefile
    result = subprocess.run(
        ["make", "-n", "galaxy-build", "ACTIVATE=true"],
        cwd=project,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "collection build" in result.stdout


def test_relative_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A relative CLI source resolves to the template, not the output directory."""
    monkeypatch.setenv("CI", "true")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "cookiecutter",
            ".",
            "--no-input",
            "--output-dir",
            str(tmp_path),
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert (tmp_path / "jcook3701.ansible_galaxy_collection" / "roles").is_dir()
