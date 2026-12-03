# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verify the specialized collection lifecycle and generated files."""

import hashlib
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml
from cookiecutter.main import cookiecutter

ROOT = Path(__file__).resolve().parents[1]


def _assert_release_preparation_lock(project: Path) -> None:
    """Verify the generated lock and its workflow consumer."""
    lock_path = ".github/requirements/release-preparation-linux-cp311-x86_64.txt"
    lock_lines = [
        line
        for line in (project / lock_path).read_text().splitlines()
        if line and not line.startswith("#")
    ]
    parent_lines = [
        line
        for line in (ROOT / "{{ cookiecutter.project_slug }}" / lock_path)
        .read_text()
        .splitlines()
        if line and not line.startswith("#")
    ]
    assert lock_lines == parent_lines
    names = []
    for line in lock_lines:
        match = re.fullmatch(r"([a-z0-9-]+)==[^\s]+ --hash=sha256:[a-f0-9]{64}", line)
        assert match is not None
        names.append(match.group(1))
    assert names == sorted(set(names))
    assert {"ansible-core", "galaxy-importer"} <= set(names)
    workflow = yaml.safe_load(
        (project / ".github/workflows/release-preparation.yml").read_text()
    )
    steps = workflow["jobs"]["prepare"]["steps"]
    install = next(
        step
        for step in steps
        if step.get("name") == "Install collection validation tools"
    )
    assert "--require-hashes --only-binary=:all:" in install["run"]
    assert f"-r {lock_path}" in install["run"]
    assert "python -m pip check" in install["run"]


def _assert_publication_locks(project: Path) -> None:
    """Preserve separate complete locks and existing publication gates."""
    workflow = yaml.safe_load((project / ".github/workflows/release.yml").read_text())
    jobs = workflow["jobs"]
    pin_sets = {}
    for job, purpose, step in (
        ("publish", "publishing", "Install collection publishing tools"),
        ("github-release", "mirror", "Install collection verification tools"),
    ):
        path = f".github/requirements/release-{purpose}-linux-cp311-x86_64.txt"
        pins = [
            line
            for line in (project / path).read_text().splitlines()
            if line and not line.startswith("#")
        ]
        parent = ROOT / "{{ cookiecutter.project_slug }}" / path
        assert pins == [
            line
            for line in parent.read_text().splitlines()
            if line and not line.startswith("#")
        ]
        names = []
        for line in pins:
            match = re.fullmatch(
                r"([a-z0-9-]+)==[^\s]+ --hash=sha256:[a-f0-9]{64}", line
            )
            assert match is not None
            names.append(match.group(1))
        assert names == sorted(set(names))
        assert {"ansible-core", "antsibull-changelog", "pyyaml"} <= set(names)
        pin_sets[purpose] = set(pins)
        steps = jobs[job]["steps"]
        setup = next(item for item in steps if item.get("name") == "Set up Python")
        assert setup["with"]["architecture"] == "x64"
        install = next(item for item in steps if item.get("name") == step)
        assert "--require-hashes --only-binary=:all:" in install["run"]
        assert f"-r {path}" in install["run"]
        assert "python -m pip check" in install["run"]
    assert pin_sets["mirror"] < pin_sets["publishing"]
    assert any(pin.startswith("galaxy-importer==") for pin in pin_sets["publishing"])
    assert not any(pin.startswith("galaxy-importer==") for pin in pin_sets["mirror"])
    assert jobs["publish"]["if"] == (
        "github.ref == 'refs/heads/main' && vars.GALAXY_AUTO_PUBLISH == 'true'"
    )
    assert jobs["github-release"]["needs"] == "publish"
    assert jobs["github-release"]["if"] == (
        "github.ref == 'refs/heads/main' && vars.GH_RELEASE_AUTO_PUBLISH == 'true'"
    )
    assert workflow["permissions"] == {"contents": "read"}
    assert jobs["github-release"]["permissions"] == {"contents": "write"}
    publish = next(
        item
        for item in jobs["publish"]["steps"]
        if item.get("name") == "Publish validated collection"
    )
    assert publish["if"] == "steps.version.outputs.publish == 'true'"
    assert publish["env"]["ANSIBLE_GALAXY_SERVER_RELEASE_TOKEN"] == (
        "${{ secrets.GALAXY_API_KEY }}"
    )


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
        metadata = tomllib.load(stream)["project"]
    assert metadata["description"] == 'A "quoted" collection'
    autodoc = yaml.safe_load((project / "autodoc.config.yaml").read_text())
    assert autodoc["description"] == metadata["description"]
    tools = metadata["optional-dependencies"]["tools"]
    assert "molecule==26.11.1" in tools
    assert "djlint==1.54.2" in tools
    hooks = yaml.safe_load((project / ".pre-commit-config.yaml").read_text())["repos"]
    lint = next(repo for repo in hooks if repo["repo"].endswith("ansible-lint.git"))
    assert lint["rev"] == "v26.11.1"
    assert lint["hooks"][0]["language_version"] == "python3.11"
    assert lint["hooks"][0]["additional_dependencies"] == [
        "ansible-core>=2.16.19,<2.20,!=2.17.*",
        "ansible",
    ]
    context = json.loads((project / "docs/cookiecutter_input.json").read_text())
    assert context["project_slug"] == "example.test_collection"
    shared = json.loads((ROOT / "cspell.json").read_text())
    generated = json.loads((project / "cspell.json").read_text())
    assert generated["import"] == shared["import"]
    assert "words" not in generated
    _assert_release_preparation_lock(project)
    _assert_publication_locks(project)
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


def test_manual_publish_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise direct and private-adapter publication with synthetic commands."""
    monkeypatch.setenv("CI", "true")
    monkeypatch.delenv("GALAXY_PUBLISH_COMMAND", raising=False)
    project = Path(
        cookiecutter(
            str(ROOT),
            no_input=True,
            output_dir=str(tmp_path / "output"),
            extra_context={
                "namespace": "example",
                "project_name": "Test Collection",
                "add_github_docs": False,
                "add_sphinx_docs": False,
            },
        )
    )
    artifact = project / "example-test_collection-1.0.0.tar.gz"
    log = tmp_path / "arguments"
    stub = tmp_path / "publisher"
    stub.write_text('#!/bin/bash\nprintf "%s\\n" "$@" > "$PUBLISH_LOG"\n')
    stub.chmod(0o700)
    monkeypatch.setenv("PUBLISH_LOG", str(log))
    # The synthetic executable is the only possible publication endpoint.
    base = ["make", "galaxy-publish", f"ANSIBLE_GALAXY=bash {stub}"]
    missing = subprocess.run(base, cwd=project, capture_output=True, check=False)
    assert missing.returncode != 0
    assert not log.exists()
    artifact.touch()
    subprocess.run(base, cwd=project, check=True, capture_output=True)
    assert log.read_text().splitlines() == ["collection", "publish", artifact.name]
    stub.write_text(
        '#!/bin/bash\ntest "$PUBLISH_ENV" = active || exit 8\n'
        'printf "%s\\n" "$@" > "$PUBLISH_LOG"\n'
    )
    base.append("ACTIVATE=export PUBLISH_ENV=active")
    override = [*base, f"GALAXY_PUBLISH_COMMAND=bash {stub}"]
    subprocess.run(override, cwd=project, check=True, capture_output=True)
    assert log.read_text().splitlines() == [artifact.name]
    monkeypatch.setenv("GALAXY_PUBLISH_COMMAND", f"bash {stub}")
    subprocess.run(base, cwd=project, check=True, capture_output=True)
    assert log.read_text().splitlines() == [artifact.name]
    stub.write_text("#!/bin/bash\nexit 7\n")
    failure = subprocess.run(base, cwd=project, capture_output=True, check=False)
    assert failure.returncode != 0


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


def assert_development_contract(project: Path, makefile: str) -> None:
    """Verify opt-in local setup and guarded publication in generated projects."""
    assert (project / "docs/development.md").is_file()
    for target in (
        "setup",
        "galaxy-dev",
        "galaxy-dev-env",
        "galaxy-dev-shell",
        "galaxy-dev-unlink",
        "galaxy-test-install",
        "galaxy-test-shell",
        "molecule-init",
        "molecule-contracts",
        "molecule-test",
        "molecule-runtime",
    ):
        assert f"{target}:" in makefile
    assert "release:\n\t$(AT)$(MAKE) pre-release" in makefile
    release = yaml.safe_load((project / ".github/workflows/release.yml").read_text())
    assert release[True]["push"]["branches"] == ["main"]
    assert release["permissions"] == {"contents": "read"}
    assert "GALAXY_AUTO_PUBLISH" in release["jobs"]["publish"]["if"]
    mirror = release["jobs"]["github-release"]
    assert mirror["needs"] == "publish"
    assert "GH_RELEASE_AUTO_PUBLISH" in mirror["if"]
    assert mirror["permissions"] == {"contents": "write"}
    assert mirror["runs-on"] == "ubuntu-latest"
    assert (project / ".github/scripts/github_release.py").is_file()
    assert (project / "tests/test_github_release.py").is_file()
    assert "upload-artifact" not in str(mirror)
    assert mirror["steps"][-1]["env"] == {"GH_TOKEN": "${{ github.token }}"}
    assert "secrets.GALAXY_API_KEY" in str(release)
    assert "artis3n/" not in str(release)


def test_generated_registry_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Preserve specialized collection targets and versioned CLA publication."""
    monkeypatch.setenv("CI", "true")
    project = Path(
        cookiecutter(
            str(ROOT),
            no_input=True,
            output_dir=str(tmp_path),
            extra_context={
                "namespace": "example",
                "project_name": "Test Collection",
                "github_org": "example-org",
            },
        )
    )
    makefile = (project / "Makefile").read_text()
    assert "GALAXY_ARTIFACT := " in makefile
    assert "SRC_DIR := $(PROJECT_ROOT)/plugins" in makefile
    assert "jekyll-build: sphinx" in makefile
    assert "jekyll-build: autodoc" in makefile
    assert "nutrimatic-readme: jekyll-build" in makefile
    assert "include: [README.md]" in makefile
    assert "markdown_ext: markdown" in makefile
    assert '$(ACTIVATE) && find "$(PROJECT_ROOT)" -name' in makefile
    assert 'BUNDLE_GEMFILE="$(JEKYLL_DIR)/Gemfile"' in makefile
    assert "$(MAKE) galaxy-build" in makefile
    assert "$(MAKE) changelog" in makefile
    assert "CHANGELOG_UPDATE_EXISTING ?= 0" in makefile
    assert "--suppress-no-test-exit-code" in makefile
    assert "install -e" in makefile and "$(DEV_TOOLS)" in makefile
    assert "pre-commit run ansible-lint" in makefile or (
        "$(ANSIBLE_LINT) run ansible-lint" in makefile
    )
    dry_run = subprocess.run(
        [
            "make",
            "-n",
            "galaxy-build",
            "galaxy-install",
            "galaxy-import",
            "galaxy-publish",
            "changelog",
            "update-changelog",
        ],
        cwd=project,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "overriding recipe" not in dry_run.stderr
    assert 'collection install "example-test_collection-1.0.0.tar.gz"' in dry_run.stdout
    assert 'collection publish "example-test_collection-1.0.0.tar.gz"' in dry_run.stdout
    assert (
        'galaxy_importer.main "example-test_collection-1.0.0.tar.gz"' in dry_run.stdout
    )
    assert "antsibull-changelog release --version 1.0.0" in dry_run.stdout
    manifest = (project / "galaxy.yml").read_text()
    assert "https://github.com/example-org/example.test_collection" in manifest
    assert "/blob/main/README.md" in manifest
    assert {"vendor", "collections", ".ansible"} <= set(
        yaml.safe_load(manifest)["build_ignore"]
    )
    changelog = yaml.safe_load(
        (project / ".github/workflows/generate_changelog.yml").read_text()
    )
    assert changelog["permissions"] == {"contents": "read"}
    assert changelog[True]["pull_request"]["branches"] == ["develop", "main"]
    assert "changelog-fragments" in changelog["jobs"]
    assert "pull_request_target" not in changelog[True]
    assert (project / "changelogs/README.md").is_file()
    assert_development_contract(project, makefile)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tests/test_changelog_fragment.py",
            "tests/test_collection_dev.py",
            "tests/test_galaxy_release.py",
            "tests/test_github_release.py",
            "tests/test_molecule_coverage.py",
        ],
        cwd=project,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "42 passed" in result.stdout
    assert_generated_cla(project)


def assert_generated_cla(project: Path) -> None:
    """Verify generated CLA agreement integrity and workflow configuration."""
    agreement = (project / "cla/v2/agreement.md").read_bytes()
    digest = hashlib.sha1(
        f"blob {len(agreement)}\0".encode() + agreement, usedforsecurity=False
    ).hexdigest()
    workflow = (project / ".github/workflows/cla.yml").read_text()
    assert digest in workflow
    assert "CLA_AGREEMENT_BLOB_SHA" not in workflow
    workflow = yaml.safe_load(workflow)
    job = workflow["jobs"]["CLAAssistant"]
    assert job["timeout-minutes"] == 5
    steps = job["steps"]
    assert (
        steps[0]["env"]["AGREEMENT_BRANCH"]
        == "${{ github.event.repository.default_branch }}"
    )
    assert steps[-1]["with"]["path-to-document"] == (
        "https://github.com/${{ github.repository }}/blob/"
        "${{ github.event.repository.default_branch }}/cla/v2/agreement.md"
    )
    assert (project / "cla/v2/privacy.md").is_file()
    assert not (project / "cla/v2/signatures.json").exists()
