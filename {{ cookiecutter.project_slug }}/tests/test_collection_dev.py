# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
"""Test development links without modifying installed collections."""

import os
import runpy
from pathlib import Path

import pytest

POLICY = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / ".github/scripts/collection_dev.py")
)


def test_link_and_unlink(tmp_path: Path) -> None:
    """Create, reuse and remove only the checkout link."""
    source = tmp_path / "source"
    source.mkdir()
    (source / "galaxy.yml").touch()
    link = POLICY["collection_link"](tmp_path / "dev", "example", "snap")
    POLICY["update_link"](link, source)
    assert link.is_symlink() and link.resolve() == source
    POLICY["update_link"](link, source)
    POLICY["update_link"](link, source, remove=True)
    assert not link.exists() and source.is_dir()


def test_conflict(tmp_path: Path) -> None:
    """Never replace another installation or link."""
    source = tmp_path / "source"
    source.mkdir()
    (source / "galaxy.yml").touch()
    link = tmp_path / "existing"
    link.mkdir()
    for remove in (False, True):
        with pytest.raises(ValueError):
            POLICY["update_link"](link, source, remove=remove)
    assert link.is_dir()
    link.rmdir()
    link.symlink_to(tmp_path / "other")
    with pytest.raises(ValueError):
        POLICY["update_link"](link, source)
    assert link.is_symlink()


def test_paths(tmp_path: Path) -> None:
    """Preserve existing search paths and deduplicate the new path."""
    paths = POLICY["collection_paths"](
        tmp_path, os.pathsep.join(("/other", str(tmp_path), "/normal"))
    )
    assert paths.split(os.pathsep) == [str(tmp_path), "/other", "/normal"]


@pytest.mark.parametrize("invalid", ["../other", "a/b", "UPPER", ""])
def test_invalid_identifier(tmp_path: Path, invalid: str) -> None:
    """Reject identifiers outside the canonical namespace format."""
    with pytest.raises(ValueError):
        POLICY["collection_link"](tmp_path, invalid, "snap")
