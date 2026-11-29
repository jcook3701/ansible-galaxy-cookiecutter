# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
"""Require reviewed changelog fragments without writing to protected branches."""

import json
import os
import subprocess
from pathlib import Path
from typing import Any

SKIP_LABELS = {"skip_changelog", "skip-changelog", "skipchangelog"}


def requires_fragment(event: dict[str, Any]) -> bool:
    """Only integration PRs need a new note; promotion PRs reuse existing notes."""
    pr = event["pull_request"]
    labels = {label["name"].lower() for label in pr["labels"]}
    return pr["base"]["ref"] == "develop" and not labels.intersection(SKIP_LABELS)


def has_fragment(paths: list[str]) -> bool:
    """Require a new YAML fragment under the designated directory."""
    return any(
        Path(path).parent == Path("changelogs/fragments")
        and Path(path).suffix in {".yml", ".yaml"}
        for path in paths
    )


def main() -> None:
    """Validate the checked-out pull request merge tree against its base."""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    if not requires_fragment(event):
        print("New changelog fragment not required for this pull request.")
        return
    base = event["pull_request"]["base"]["sha"]
    result = subprocess.run(
        [
            "git",
            "diff",
            "--name-only",
            "--diff-filter=A",
            "-z",
            base,
            "HEAD",
            "--",
            "changelogs/fragments/",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    if not has_fragment(result.stdout.split("\0")):
        raise SystemExit(
            "Add a new YAML changelog fragment or obtain the maintainer's "
            "skip-changelog label before merging."
        )
    print("New changelog fragment is present.")


if __name__ == "__main__":
    main()
