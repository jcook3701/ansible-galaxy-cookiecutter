# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
"""Test publication decisions without using credentials or uploading."""

import runpy
from email.message import Message
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

import pytest

POLICY = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / ".github/scripts/galaxy_release.py")
)
GLOBALS = POLICY["version_exists"].__globals__


def test_existing_version() -> None:
    """Existing versions must not be published again."""
    response = MagicMock()
    response.__enter__.return_value.status = 200
    with patch.dict(GLOBALS, {"urlopen": MagicMock(return_value=response)}):
        assert POLICY["version_exists"]("https://example.invalid") is True


@pytest.mark.parametrize("status", [401, 403, 429, 500])
def test_lookup_failure(status: int) -> None:
    """Other errors must not be treated as absence."""
    error = HTTPError("https://example.invalid", status, "", Message(), None)
    with patch.dict(GLOBALS, {"urlopen": MagicMock(side_effect=error)}):
        with pytest.raises(HTTPError):
            POLICY["version_exists"]("https://example.invalid")


def test_missing_version() -> None:
    """Only 404 allows a new publication."""
    error = HTTPError("https://example.invalid", 404, "", Message(), None)
    with patch.dict(GLOBALS, {"urlopen": MagicMock(side_effect=error)}):
        assert POLICY["version_exists"]("https://example.invalid") is False


def test_metadata(tmp_path: Path) -> None:
    """Version declarations must agree."""
    (tmp_path / "galaxy.yml").write_text(
        'namespace: example\nname: snap\nversion: "1.0.0"\n'
    )
    project = tmp_path / "pyproject.toml"
    project.write_text('[project]\nversion = "1.0.0"\n')
    assert POLICY["release_metadata"](tmp_path) == ("example", "snap", "1.0.0")
    project.write_text('[project]\nversion = "1.0.1"\n')
    with pytest.raises(ValueError):
        POLICY["release_metadata"](tmp_path)


def test_release_notes(tmp_path: Path) -> None:
    """Require finalized notes without pending fragments."""
    changes = tmp_path / "changelogs"
    fragments = changes / "fragments"
    fragments.mkdir(parents=True)
    (changes / "changelog.yml").write_text('releases: {"1.0.0": {}}\n')
    POLICY["require_release_notes"](tmp_path, "1.0.0")
    with pytest.raises(ValueError):
        POLICY["require_release_notes"](tmp_path, "1.0.1")
    (fragments / "pending.yml").touch()
    with pytest.raises(ValueError):
        POLICY["require_release_notes"](tmp_path, "1.0.0")
