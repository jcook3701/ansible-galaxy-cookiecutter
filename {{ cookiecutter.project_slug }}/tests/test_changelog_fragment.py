# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
"""Check the read-only pull request changelog policy."""

import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
POLICY = runpy.run_path(str(ROOT / ".github/scripts/changelog_fragment.py"))


@pytest.mark.parametrize(
    ("branch", "labels", "expected"),
    [
        ("develop", [], True),
        ("develop", ["skip-changelog"], False),
        ("develop", ["skip_changelog"], False),
        ("main", [], False),
        ("develop", ["enhancement"], True),
    ],
)
def test_fragment_requirement(branch: str, labels: list[str], expected: bool) -> None:
    """Only integration PRs require a note unless a maintainer opts out."""
    event = {
        "pull_request": {
            "base": {"ref": branch},
            "labels": [{"name": label} for label in labels],
        }
    }
    assert POLICY["requires_fragment"](event) is expected


@pytest.mark.parametrize(
    ("paths", "expected"),
    [
        (["changelogs/fragments/fix.yml"], True),
        (["changelogs/fragments/feature.yaml"], True),
        (["changelogs/changelog.yml"], False),
        (["changelogs/fragments/nested/fix.yml"], False),
        (["changelogs/fragments/README.md"], False),
        ([], False),
    ],
)
def test_fragment_paths(paths: list[str], expected: bool) -> None:
    """Only new YAML files in the fragment directory count."""
    assert POLICY["has_fragment"](paths) is expected
