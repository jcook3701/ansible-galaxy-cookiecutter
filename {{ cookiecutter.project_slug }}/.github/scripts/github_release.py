# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
"""Mirror a verified Galaxy collection without overwriting GitHub releases."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path
from time import sleep
from urllib.error import HTTPError
from urllib.request import urlopen

import yaml

from galaxy_release import release_metadata, require_release_notes, version_url


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*args: str) -> str:
    return subprocess.check_output(args, text=True, stdin=subprocess.DEVNULL).strip()


def published_artifact(namespace: str, name: str, version: str) -> dict:
    """Read the authoritative public Galaxy artifact metadata."""
    url = version_url(namespace, name, version)
    for attempt in range(9):
        try:
            with urlopen(url, timeout=30) as response:
                data = json.load(response)
            break
        except HTTPError as error:
            if error.code != 404 or attempt == 8:
                raise
            print("Galaxy artifact metadata is not visible yet; retrying in 15 seconds")
            sleep(15)
    artifact = data["artifact"]
    filename = f"{namespace}-{name}-{version}.tar.gz"
    url = (
        "https://galaxy.ansible.com/api/v3/plugin/ansible/content/"
        f"published/collections/artifacts/{filename}"
    )
    if (
        data["version"] != version
        or artifact["filename"] != filename
        or data["download_url"] != url
        or not re.fullmatch(r"[0-9a-f]{64}", artifact["sha256"])
        or not isinstance(artifact["size"], int)
        or artifact["size"] <= 0
    ):
        raise ValueError("Unexpected published Galaxy artifact metadata")
    return {**artifact, "url": url}


def download_artifact(metadata: dict, target: Path) -> None:
    """Never upload an archive whose size or SHA-256 differs from Galaxy."""
    with urlopen(metadata["url"], timeout=60) as response, target.open("xb") as out:
        shutil.copyfileobj(response, out)
    if (
        target.stat().st_size != metadata["size"]
        or digest(target) != metadata["sha256"]
    ):
        raise ValueError("Galaxy artifact checksum or size mismatch")


def archive_signature(path: Path) -> tuple:
    """Compare collection metadata and all manifest entries, ignoring tar timestamps."""
    with tarfile.open(path, "r:gz") as archive:
        manifest_stream = archive.extractfile("MANIFEST.json")
        files_stream = archive.extractfile("FILES.json")
        if manifest_stream is None or files_stream is None:
            raise ValueError("Missing collection manifests")
        manifest = json.load(manifest_stream)
        files_bytes = files_stream.read()
        files = json.loads(files_bytes)
    if (
        hashlib.sha256(files_bytes).hexdigest()
        != manifest["file_manifest_file"]["chksum_sha256"]
    ):
        raise ValueError("Collection file manifest checksum mismatch")
    return manifest["collection_info"], sorted(
        files["files"], key=lambda item: item["name"]
    )


def release_record(repo: str, tag: str) -> dict | None:
    """A successful paginated listing distinguishes an absent release from an API error."""
    output = run(
        "gh",
        "api",
        "--paginate",
        f"repos/{repo}/releases?per_page=100",
        "--jq",
        f'.[] | select(.tag_name == "{tag}")',
    )
    if not output:
        return None
    return json.loads(output)


def remote_tag(tag: str) -> str | None:
    ref = f"refs/tags/{tag}"
    output = run("git", "ls-remote", "--tags", "origin", ref, ref + "^{}")
    refs = dict(line.split()[::-1] for line in output.splitlines())
    return refs.get(ref + "^{}", refs.get(ref))


def verify_release(
    repo: str, tag: str, record: dict, metadata: dict, directory: Path
) -> None:
    """An existing release is verified, never edited or overwritten."""
    match = re.search(
        r"^Source commit: `([0-9a-f]{40})`$", record.get("body") or "", re.M
    )
    if (
        record["draft"]
        or record["prerelease"]
        or not match
        or remote_tag(tag) != match.group(1)
    ):
        raise ValueError("Existing GitHub release is not a verified immutable release")
    filename = metadata["filename"]
    checksum = filename + ".sha256"
    assets = {asset["name"] for asset in record["assets"]}
    if not {filename, checksum} <= assets:
        raise ValueError("Existing GitHub release is missing required assets")
    directory.mkdir()
    run(
        "gh",
        "release",
        "download",
        tag,
        "--repo",
        repo,
        "--dir",
        str(directory),
        "--pattern",
        filename,
        "--pattern",
        checksum,
    )
    if (
        digest(directory / filename) != metadata["sha256"]
        or (directory / checksum).read_text() != f'{metadata["sha256"]}  {filename}\n'
    ):
        raise ValueError("Existing GitHub release differs from the Galaxy archive")


def release_notes(root: Path, repo: str, version: str, commit: str, sha: str) -> str:
    data = yaml.safe_load((root / "changelogs/changelog.yml").read_text())
    changes = data["releases"][version].get("changes", {})
    lines = [f"Source commit: `{commit}`", f"Galaxy archive SHA-256: `{sha}`", ""]
    if changes.get("release_summary"):
        lines.extend([str(changes["release_summary"]), ""])
    config = yaml.safe_load((root / "changelogs/config.yaml").read_text())
    for key, title in config.get("sections", []):
        if changes.get(key):
            lines.extend(
                [f"## {title}", "", *(f"- {item}" for item in changes[key]), ""]
            )
    lines.append(
        f"[Full release notes](https://github.com/{repo}/blob/{commit}/CHANGELOG.rst)"
    )
    return "\n".join(lines) + "\n"


def verify_main(commit: str) -> None:
    if run("git", "rev-parse", "HEAD") != commit:
        raise ValueError("Checkout does not match the approved commit")
    if (
        run("git", "ls-remote", "--heads", "origin", "refs/heads/main").split()[0]
        != commit
    ):
        raise ValueError("Production branch moved; rerun on the approved main commit")


def mirror(root: Path, repo: str, commit: str, directory: Path) -> None:
    namespace, name, version = release_metadata(root)
    tag = f"v{version}"
    metadata = published_artifact(namespace, name, version)
    existing = release_record(repo, tag)
    if existing is not None:
        verify_release(repo, tag, existing, metadata, directory / "existing")
        print(f"{tag} already mirrored and verified")
        return
    require_release_notes(root, version)
    verify_main(commit)
    run("antsibull-changelog", "lint")
    run("antsibull-changelog", "generate")
    run("git", "diff", "--exit-code", "--", "CHANGELOG.rst", "changelogs/changelog.yml")
    archive = directory / metadata["filename"]
    download_artifact(metadata, archive)
    candidate = directory / "candidate"
    candidate.mkdir()
    run(
        "ansible-galaxy",
        "collection",
        "build",
        str(root),
        "--output-path",
        str(candidate),
    )
    if archive_signature(archive) != archive_signature(candidate / archive.name):
        raise ValueError("Published Galaxy archive does not match the approved source")
    checksum = directory / (archive.name + ".sha256")
    checksum.write_text(f'{metadata["sha256"]}  {archive.name}\n')
    notes = directory / "release-notes.md"
    notes.write_text(release_notes(root, repo, version, commit, metadata["sha256"]))
    verify_main(commit)
    target = remote_tag(tag)
    if target is not None and target != commit:
        raise ValueError("Release tag points to a different commit")
    if target is None:
        run(
            "gh",
            "api",
            "--method",
            "POST",
            f"repos/{repo}/git/refs",
            "-f",
            f"ref=refs/tags/{tag}",
            "-f",
            f"sha={commit}",
        )
    if remote_tag(tag) != commit:
        raise ValueError("Release tag points to a different commit")
    run(
        "gh",
        "release",
        "create",
        tag,
        str(archive),
        str(checksum),
        "--repo",
        repo,
        "--verify-tag",
        "--title",
        tag,
        "--notes-file",
        str(notes),
    )
    created = release_record(repo, tag)
    if created is None:
        raise ValueError("GitHub release could not be verified")
    verify_release(repo, tag, created, metadata, directory / "verification")
    print(f"{tag} mirrored and verified")


def main() -> None:
    repo, commit = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"]
    if (
        os.environ["GITHUB_REF"] != "refs/heads/main"
        or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo)
        or not re.fullmatch(r"[0-9a-f]{40}", commit)
    ):
        raise ValueError("Release requires an approved main workflow")
    with tempfile.TemporaryDirectory(prefix="github-release-") as directory:
        mirror(Path.cwd(), repo, commit, Path(directory))


if __name__ == "__main__":
    main()
