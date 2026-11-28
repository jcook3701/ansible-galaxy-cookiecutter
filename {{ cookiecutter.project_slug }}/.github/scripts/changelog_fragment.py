# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
"""Generate one idempotent Antsibull changelog fragment for a merged PR."""

import json
import os
import re
from pathlib import Path

import yaml


def create_fragment(event: dict, root: Path) -> Path | None:
    """Record a merged develop PR once; never modify published release records."""
    pr = event["pull_request"]
    if not pr["merged"] or pr["base"]["ref"] != "develop":
        return None

    labels = {label["name"].lower() for label in pr["labels"]}
    if labels & {"skip_changelog", "skip-changelog", "skipchangelog"}:
        return None

    number = int(pr["number"])
    name = f"pr-{number}.yml"
    directory = root / "changelogs"
    history = yaml.safe_load((directory / "changelog.yml").read_text())
    if any(
        name in release.get("fragments", [])
        for release in history.get("releases", {}).values()
    ):
        return None

    fragment = directory / "fragments" / name
    if fragment.exists():
        return None

    title = " ".join(pr["title"].split())
    kind = title.split(":", 1)[0].split("(", 1)[0].rstrip("!").lower()
    prefix = title.split(":", 1)[0]
    if labels & {"breaking", "breaking-change"} or prefix.endswith("!"):
        section = "breaking_changes"
    elif labels & {"security", "security-fix"}:
        section = "security_fixes"
    elif labels & {"deprecated"}:
        section = "deprecated_features"
    elif labels & {"removed"}:
        section = "removed_features"
    elif labels & {"major"}:
        section = "major_changes"
    elif labels & {"bug", "bugfix", "type/bug"} or kind == "fix":
        section = "bugfixes"
    elif labels & {"minor", "enhancement", "type/feature-request"} or kind == "feat":
        section = "minor_changes"
    else:
        section = "trivial"

    # Escape RST inline markup; PR text is data, never executable shell input.
    title = re.sub(r"([\\`*_|<>])", r"\\\1", title)
    entry = f"{title} ({pr['html_url']})"
    fragment.parent.mkdir(parents=True, exist_ok=True)
    fragment.write_text(
        yaml.safe_dump({section: [entry]}, explicit_start=True, sort_keys=False),
        encoding="utf-8",
    )
    return fragment


if __name__ == "__main__":
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    result = create_fragment(event, Path.cwd())
    print(f"Generated {result}" if result else "No new changelog fragment needed.")
