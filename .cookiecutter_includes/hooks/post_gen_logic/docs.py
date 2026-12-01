# post_gen_logic/docs.py for cookiecutter-cookiecutter
#
# SPDX-FileCopyrightText: Copyright (c) 2025-2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import logging
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from cookiecutter.main import cookiecutter

from .release_versions import configure_documentation_versions

logger = logging.getLogger(__name__)


def normalize_jekyll_version(root: Path, version: str) -> None:
    """Keep newly generated collection documentation version-bearing files aligned."""
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
        raise ValueError("Expected a stable collection version")
    makefile = root / "Makefile"
    config = root / "_config.yml"
    text = makefile.read_text()
    if re.search(r"^VERSION\s*[:?+!]?=", text, re.MULTILINE):
        values = re.findall(
            r"""^VERSION\s*:=\s*["']?([0-9.]+)["']?[ \t]*$""", text, re.MULTILINE
        )
        if values != [version]:
            raise ValueError("Inconsistent generated Jekyll Makefile version")
    else:
        text = f'VERSION := "{version}"\n\n' + text
    values = re.findall(
        r"""^version:\s*["']?([0-9.]+)["']?[ \t]*$""", config.read_text(), re.MULTILINE
    )
    if values != [version]:
        raise ValueError("Inconsistent generated Jekyll site version")
    makefile.write_text(text)


def generate_docs_templates(
    context: dict[str, Any],
    *,
    template_sources: dict[str, str] | None = None,
) -> None:
    """Generate one or more documentation templates inside docs/"""
    if context.get("_is_sub_template"):
        logger.debug("Skipping docs generation inside sub-template")
        return

    project_dir = Path.cwd()
    docs_dir = project_dir / "docs"
    template_sources = template_sources or {}

    project_name = context.get("package_name") or context.get("project_name")

    base_ctx = {
        "project_name": project_name,
        "project_slug": context.get("project_slug"),
        "company": context.get("company"),
        "author": context.get("author"),
        "email": context.get("email"),
        "version": context.get("version"),
        "timezone": context.get("timezone"),
        "license": context.get("license"),
        "contribution_model": context.get("contribution_model"),
        "publication_year": context.get("publication_year"),
        "current_year": context.get("current_year"),
        "__year_range": context.get("__year_range"),
        "copyright": context.get("copyright"),
        "description": context.get("description"),
        "github_org": context.get("github_org"),
        "template_type": context.get("template_type"),
        "_is_sub_template": True,
        "_default_branch": context.get("_default_branch"),
    }

    templates = {
        "github": {
            "enabled": context.get("add_github_docs", True),
            "name": "Github",
            "repo": "cookscodeinc/github-docs-cookiecutter",
            "target": docs_dir / "jekyll",
            "extra_ctx": {
                **base_ctx,
                "theme": context.get("theme"),
                "ga_tracking": context.get("ga_tracking"),
                "github_username": context.get("github_username"),
                "github_io": context.get("github_io"),
                "linkedin_usercode": context.get("linkedin_usercode"),
                "twitter_username": context.get("twitter_username"),
                "buymeacoffee_username": context.get("buymeacoffee_username"),
                "repo_url": context.get("repo_url"),
            },
        },
        "sphinx": {
            "enabled": context.get("add_sphinx_docs", False),
            "name": "Sphinx",
            "repo": "cookscodeinc/sphinx-cookiecutter",
            "target": docs_dir / "sphinx",
            "extra_ctx": {
                **base_ctx,
            },
        },
    }

    for key, cfg in templates.items():
        if not cfg.get("enabled", True):
            logger.info(f"🚫 Skipping {cfg['name']} docs (disabled)")
            continue

        name = cfg["name"]
        repo = cfg["repo"]
        target = cfg["target"]
        extra_ctx = cfg["extra_ctx"]

        logger.info(f"📦 Generating {name} docs from {repo} → {target}")
        if target.exists() and any(target.iterdir()):
            logger.info("Skipping existing documentation: %s", target)
            continue

        docs_dir.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".cookiecutter-docs-", dir=docs_dir) as work:
            source = template_sources.get(key, f"https://github.com/{repo}.git")
            generated = Path(
                cookiecutter(
                    source,
                    no_input=True,
                    extra_context={k: v for k, v in extra_ctx.items() if v is not None},
                    output_dir=work,
                )
            ).resolve()
            if not generated.is_dir() or not generated.is_relative_to(
                Path(work).resolve()
            ):
                raise RuntimeError(f"Invalid documentation output: {generated}")
            if target.exists():
                # A concurrent creator must not be overwritten.
                target.rmdir()
            shutil.move(str(generated), str(target))
            if key == "github" and context.get("template_type") == "ansible":
                normalize_jekyll_version(target, str(context["version"]))
                guide = target / "_manual/contribute/developer-guide.md"
                if guide.is_file():
                    content = guide.read_text(encoding="utf-8")
                    content = content.replace(
                        "### 🚀 Release (git tag)", "### Local release preparation"
                    ).replace(
                        "$ make release\n```",
                        "$ make release\n```\n\n"
                        "This prepares the collection locally without publishing. "
                        "See docs/development.md in the repository for the "
                        "local development and automated publishing workflow.",
                    )
                    guide.write_text(content, encoding="utf-8")
            logger.info("Documentation generated in %s", target)
    if context.get("template_type") == "ansible" and not context.get(
        "_is_sub_template"
    ):
        configure_documentation_versions(Path.cwd(), str(context["version"]))
