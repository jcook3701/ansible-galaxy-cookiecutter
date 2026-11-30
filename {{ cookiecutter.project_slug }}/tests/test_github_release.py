# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
"""Exercise release mirroring without writing to GitHub or Galaxy."""

import hashlib
import io
import json
import runpy
import sys
import tarfile
from email.message import Message
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".github/scripts/github_release.py"
with patch.object(sys, "path", [str(SCRIPT.parent), *sys.path]):
    POLICY = runpy.run_path(str(SCRIPT))
GLOBALS = POLICY["mirror"].__globals__
COMMIT = "a" * 40
OTHER = "b" * 40
REPO = "example/collection"
NAME = "example-demo-1.0.0.tar.gz"
PAYLOAD = b"published Galaxy archive"
METADATA = {
    "filename": NAME,
    "sha256": hashlib.sha256(PAYLOAD).hexdigest(),
    "size": len(PAYLOAD),
    "url": "https://example.invalid/archive",
}


def test_download_verifies_checksum(tmp_path: Path) -> None:
    target = tmp_path / NAME
    with patch.dict(GLOBALS, {"urlopen": MagicMock(return_value=io.BytesIO(PAYLOAD))}):
        POLICY["download_artifact"](METADATA, target)
    assert target.read_bytes() == PAYLOAD
    with patch.dict(
        GLOBALS, {"urlopen": MagicMock(return_value=io.BytesIO(b"changed"))}
    ):
        with pytest.raises(ValueError, match="checksum or size"):
            POLICY["download_artifact"](METADATA, tmp_path / "different")


def write_archive(path: Path, sha: str) -> None:
    files = json.dumps(
        {"files": [{"name": "README.md", "chksum_sha256": sha}]}
    ).encode()
    manifest = json.dumps(
        {
            "collection_info": {
                "namespace": "example",
                "name": "demo",
                "version": "1.0.0",
            },
            "file_manifest_file": {"chksum_sha256": hashlib.sha256(files).hexdigest()},
        }
    ).encode()
    with tarfile.open(path, "w:gz") as archive:
        for name, content in (("MANIFEST.json", manifest), ("FILES.json", files)):
            member = tarfile.TarInfo(name)
            member.size = len(content)
            archive.addfile(member, io.BytesIO(content))


def test_archive_signature_detects_changed_source(tmp_path: Path) -> None:
    first, second, changed = (
        tmp_path / name for name in ("first", "second", "changed")
    )
    write_archive(first, "a" * 64)
    write_archive(second, "a" * 64)
    write_archive(changed, "b" * 64)
    assert POLICY["archive_signature"](first) == POLICY["archive_signature"](second)
    assert POLICY["archive_signature"](first) != POLICY["archive_signature"](changed)


def mirror_mocks() -> dict[str, MagicMock]:
    return {
        "release_metadata": MagicMock(return_value=("example", "demo", "1.0.0")),
        "published_artifact": MagicMock(return_value=METADATA),
        "release_record": MagicMock(side_effect=[None, {"created": True}]),
        "require_release_notes": MagicMock(),
        "verify_main": MagicMock(),
        "download_artifact": MagicMock(
            side_effect=lambda _, path: path.write_bytes(PAYLOAD)
        ),
        "archive_signature": MagicMock(return_value=("metadata", "files")),
        "release_notes": MagicMock(return_value="Release notes"),
        "remote_tag": MagicMock(side_effect=[None, COMMIT]),
        "verify_release": MagicMock(),
        "run": MagicMock(),
    }


def test_new_release_uses_exact_galaxy_archive(tmp_path: Path) -> None:
    mocks = mirror_mocks()
    with patch.dict(GLOBALS, mocks):
        POLICY["mirror"](tmp_path, REPO, COMMIT, tmp_path)
    assert (tmp_path / NAME).read_bytes() == PAYLOAD
    assert (
        tmp_path / (NAME + ".sha256")
    ).read_text() == f'{METADATA["sha256"]}  {NAME}\n'
    commands = [call.args for call in mocks["run"].call_args_list]
    assert (
        "gh",
        "api",
        "--method",
        "POST",
        f"repos/{REPO}/git/refs",
        "-f",
        "ref=refs/tags/v1.0.0",
        "-f",
        f"sha={COMMIT}",
    ) in commands
    create = next(
        command for command in commands if command[:3] == ("gh", "release", "create")
    )
    assert create[3:6] == (
        "v1.0.0",
        str(tmp_path / NAME),
        str(tmp_path / (NAME + ".sha256")),
    )
    assert "--verify-tag" in create
    assert mocks["verify_release"].call_count == 1


@pytest.mark.parametrize("failure", ["source", "tag"])
def test_conflicts_never_publish(tmp_path: Path, failure: str) -> None:
    mocks = mirror_mocks()
    if failure == "source":
        mocks["archive_signature"].side_effect = [
            ("metadata", "old"),
            ("metadata", "new"),
        ]
    else:
        mocks["remote_tag"].side_effect = None
        mocks["remote_tag"].return_value = OTHER
    with patch.dict(GLOBALS, mocks):
        with pytest.raises(ValueError, match=r"does not match|different commit"):
            POLICY["mirror"](tmp_path, REPO, COMMIT, tmp_path)
    assert not any(call.args[0] == "gh" for call in mocks["run"].call_args_list)


def test_already_mirrored_version_is_never_rebuilt(tmp_path: Path) -> None:
    mocks = mirror_mocks()
    mocks["release_record"].side_effect = None
    mocks["release_record"].return_value = {"existing": True}
    with patch.dict(GLOBALS, mocks):
        POLICY["mirror"](tmp_path, REPO, COMMIT, tmp_path)
    mocks["verify_release"].assert_called_once()
    mocks["require_release_notes"].assert_not_called()
    mocks["run"].assert_not_called()


def test_existing_release_requires_matching_tag_and_assets(tmp_path: Path) -> None:
    assets = [{"name": NAME}, {"name": NAME + ".sha256"}]
    record = {
        "draft": False,
        "prerelease": False,
        "body": f"Source commit: `{COMMIT}`",
        "assets": assets,
    }
    with patch.dict(
        GLOBALS, {"remote_tag": MagicMock(return_value=OTHER), "run": MagicMock()}
    ):
        with pytest.raises(ValueError, match="not a verified"):
            POLICY["verify_release"](
                REPO, "v1.0.0", record, METADATA, tmp_path / "existing"
            )
        GLOBALS["run"].assert_not_called()
    assets.pop()
    with patch.dict(
        GLOBALS, {"remote_tag": MagicMock(return_value=COMMIT), "run": MagicMock()}
    ):
        with pytest.raises(ValueError, match="missing required assets"):
            POLICY["verify_release"](
                REPO, "v1.0.0", record, METADATA, tmp_path / "existing"
            )
        GLOBALS["run"].assert_not_called()


def metadata_response() -> MagicMock:
    """Return the expected public metadata with the authoritative archive URL."""
    data = {
        "version": "1.0.0",
        "artifact": {
            "filename": NAME,
            "sha256": METADATA["sha256"],
            "size": METADATA["size"],
        },
        "download_url": (
            "https://galaxy.ansible.com/api/v3/plugin/ansible/content/"
            f"published/collections/artifacts/{NAME}"
        ),
    }
    response = MagicMock()
    response.__enter__.return_value = io.BytesIO(json.dumps(data).encode())
    return response


def metadata_error(status: int) -> HTTPError:
    return HTTPError("https://example.invalid", status, "error", Message(), None)


def test_metadata_retries_until_visible() -> None:
    request = MagicMock(
        side_effect=[metadata_error(404), metadata_error(404), metadata_response()]
    )
    pause = MagicMock()
    with patch.dict(GLOBALS, {"urlopen": request, "sleep": pause}):
        result = POLICY["published_artifact"]("example", "demo", "1.0.0")
    assert result["sha256"] == METADATA["sha256"]
    assert request.call_count == 3
    assert pause.call_count == 2
    pause.assert_called_with(15)


def test_metadata_retries_are_bounded() -> None:
    request = MagicMock(side_effect=metadata_error(404))
    pause = MagicMock()
    with patch.dict(GLOBALS, {"urlopen": request, "sleep": pause}):
        with pytest.raises(HTTPError, match="404"):
            POLICY["published_artifact"]("example", "demo", "1.0.0")
    assert request.call_count == 9
    assert pause.call_count == 8


@pytest.mark.parametrize("status", [401, 403, 500])
def test_metadata_other_errors_fail_immediately(status: int) -> None:
    request = MagicMock(side_effect=metadata_error(status))
    pause = MagicMock()
    with patch.dict(GLOBALS, {"urlopen": request, "sleep": pause}):
        with pytest.raises(HTTPError, match=str(status)):
            POLICY["published_artifact"]("example", "demo", "1.0.0")
    request.assert_called_once()
    pause.assert_not_called()
