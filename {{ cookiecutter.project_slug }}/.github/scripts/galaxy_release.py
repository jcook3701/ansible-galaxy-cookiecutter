# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
"""Check immutable Galaxy versions and reviewed release metadata."""

import argparse
import re
import tomllib
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import yaml

API = (
    "https://galaxy.ansible.com/api/v3/plugin/ansible/content/"
    "published/collections/index"
)


def version_url(namespace: str, collection: str, version: str) -> str:
    """Only accept safe collection identifiers and stable semantic versions."""
    for part in (namespace, collection):
        if not re.fullmatch(r"[a-z][a-z0-9_]*", part):
            raise ValueError(f"Invalid collection identifier: {part}")
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
        raise ValueError(f"Expected a stable semantic version: {version}")
    return f"{API}/{namespace}/{collection}/versions/{version}/"


def version_exists(url: str) -> bool:
    """Treat only an explicit 404 as absent; fail closed on other errors."""
    try:
        with urlopen(
            Request(url, headers={"Accept": "application/json"}), timeout=30
        ) as response:
            if response.status != 200:
                raise RuntimeError(f"Unexpected Galaxy status: {response.status}")
            return True
    except HTTPError as error:
        if error.code == 404:
            return False
        raise


def release_metadata(root: Path) -> tuple[str, str, str]:
    """Ensure version declarations agree before making a release decision."""
    galaxy = yaml.safe_load((root / "galaxy.yml").read_text(encoding="utf-8"))
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    namespace, collection, version = (
        str(galaxy[key]) for key in ("namespace", "name", "version")
    )
    version_url(namespace, collection, version)
    if project["project"]["version"] != version:
        raise ValueError("galaxy.yml and pyproject.toml versions disagree")
    return namespace, collection, version


def require_release_notes(root: Path, version: str) -> None:
    """Require finalized release notes and no unconsumed YAML fragments."""
    data = yaml.safe_load(
        (root / "changelogs/changelog.yml").read_text(encoding="utf-8")
    )
    if version not in (data.get("releases") or {}):
        raise ValueError(f"Finalize changelog for {version} before publication")
    pending = [
        path
        for path in (root / "changelogs/fragments").glob("*")
        if path.is_file() and path.suffix in {".yaml", ".yml"}
    ]
    if pending:
        raise ValueError(
            "Consume pending changelog fragments during release preparation"
        )


def main() -> None:
    """Emit GitHub Actions outputs; never read or use a publishing token."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    namespace, collection, version = release_metadata(args.root)
    exists = version_exists(version_url(namespace, collection, version))
    if not exists:
        require_release_notes(args.root, version)
    with args.output.open("a", encoding="utf-8") as output:
        output.write(f"publish={'false' if exists else 'true'}\n")
        output.write(f"artifact={namespace}-{collection}-{version}.tar.gz\n")
    print(
        f"{namespace}.{collection} {version}: {'already published' if exists else 'ready for publication'}"
    )


if __name__ == "__main__":
    main()
