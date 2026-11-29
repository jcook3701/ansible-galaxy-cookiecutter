# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
"""Manage opt-in live collection development links without replacing installs."""

import argparse
import os
import re
import shlex
from pathlib import Path

DEFAULT_PATHS = (
    Path.home() / ".ansible/collections",
    Path("/usr/share/ansible/collections"),
)


def collection_link(root: Path, namespace: str, name: str) -> Path:
    """Return the canonical collection location for a development root."""
    for part in (namespace, name):
        if not re.fullmatch(r"[a-z][a-z0-9_]*", part):
            raise ValueError(f"Invalid collection identifier: {part}")
    return root / "ansible_collections" / namespace / name


def update_link(link: Path, source: Path, *, remove: bool = False) -> None:
    """Create or remove only our own link; never overwrite another checkout."""
    source = source.resolve(strict=True)
    if not (source / "galaxy.yml").is_file():
        raise ValueError(f"No galaxy.yml at {source}")
    if link.is_symlink():
        if link.resolve() != source:
            raise ValueError(f"Refusing to replace another collection: {link}")
        if remove:
            link.unlink()
        return
    if link.exists():
        raise ValueError(f"Refusing to replace an installed collection: {link}")
    if not remove:
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(source, target_is_directory=True)


def collection_paths(root: Path, existing: str | None) -> str:
    """Prepend development collections and preserve configured search paths."""
    paths = [str(root.resolve())]
    paths.extend(existing.split(os.pathsep) if existing else map(str, DEFAULT_PATHS))
    return os.pathsep.join(dict.fromkeys(path for path in paths if path))


def main() -> None:
    """Run the requested local-only operation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["link", "unlink", "env", "test-env"])
    parser.add_argument("root", type=Path)
    parser.add_argument("namespace")
    parser.add_argument("collection")
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    root = args.root.expanduser().resolve()
    link = collection_link(root, args.namespace, args.collection)
    if args.action != "test-env":
        update_link(link, args.source, remove=args.action == "unlink")
    if args.action in {"env", "test-env"}:
        paths = collection_paths(root, os.environ.get("ANSIBLE_COLLECTIONS_PATH"))
        print("export ANSIBLE_COLLECTIONS_PATH=" + shlex.quote(paths))
    else:
        print(f"{args.action}: {link}")


if __name__ == "__main__":
    main()
