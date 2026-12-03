# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exercise an actual generated Galaxy archive without any publication."""

import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from cookiecutter.main import cookiecutter

ROOT = Path(__file__).resolve().parents[1]


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def test_collection_candidate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CI", "true")
    root = Path(
        cookiecutter(
            str(ROOT),
            no_input=True,
            output_dir=str(tmp_path),
            extra_context={
                "namespace": "example",
                "project_name": "Release Smoke",
                "version": "1.0.0",
                "add_github_docs": False,
                "add_sphinx_docs": False,
            },
        )
    )
    (root / ".gitignore").write_text(
        (root / ".gitignore").read_text() + "\nlocal-only.txt\n"
    )
    git(root, "init", "-b", "feat-001")
    git(root, "config", "user.name", "Synthetic Test")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "add", "-A")
    git(root, "commit", "-m", "chore: synthetic collection fixture")
    head = git(root, "rev-parse", "HEAD")
    (root / "local-only.txt").write_text("synthetic ignored data")
    assert not git(root, "status", "--porcelain")
    output = tmp_path / "candidate"
    command = [
        sys.executable,
        ".github/scripts/build_candidate.py",
        "--current-version",
        "1.0.0",
        "--target",
        head,
        "--output",
        str(output),
    ]
    subprocess.run(command, cwd=root, check=True)
    manifest = json.loads((output / "release.json").read_text())
    assert manifest["commit"] == head
    assert manifest["version"] == "1.0.0"
    assert manifest["adapter"] == {
        "kind": "galaxy",
        "namespace": "example",
        "collection": "release_smoke",
    }
    assert len(manifest["assets"]) == 1
    archive = output / "example-release_smoke-1.0.0.tar.gz"
    with tarfile.open(archive) as package:
        assert "local-only.txt" not in package.getnames()
        assert "release-policy.json" not in package.getnames()
        assert not any(name.startswith(".github/") for name in package.getnames())
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=output, check=True)
    assert not git(root, "status", "--porcelain")
    assert not git(root, "tag", "--list")
    dirty = root / "untracked.txt"
    dirty.write_text("not approved")
    command[-1] = str(tmp_path / "dirty-candidate")
    result = subprocess.run(
        command, cwd=root, capture_output=True, text=True, check=False
    )
    assert result.returncode != 0
    assert "clean checkout is required" in result.stderr
    assert not Path(command[-1]).exists()
