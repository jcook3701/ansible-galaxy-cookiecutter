# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Align optional documentation with exact reviewed collection version selectors."""

import ast
import json
import re
import tomllib
from pathlib import Path


def derive_sphinx(text: str, version: str) -> str:
    """Remove the duplicate version and read the package version at docs build time."""
    derived = 'release = tomllib.loads((Path(__file__).resolve().parents[2] / "pyproject.toml").read_text())["project"]["version"]'
    if any(
        isinstance(n, ast.Assign)
        and len(n.targets) == 1
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id == "release"
        and ast.unparse(n) == ast.unparse(ast.parse(derived).body[0])
        for n in ast.parse(text).body
    ):
        return text
    marker = 'release = metadata["version"]'
    if text.splitlines().count(marker) != 1:
        raise ValueError("Unsupported generated Sphinx release declaration")
    nodes = [
        node
        for node in ast.parse(text).body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "metadata"
    ]
    if len(nodes) != 1:
        raise ValueError("Ambiguous generated Sphinx metadata")
    node = nodes[0]
    value = node.value
    for _ in range(2):
        if (
            not isinstance(value, ast.Call)
            or ast.unparse(value.func) != "json.loads"
            or len(value.args) != 1
            or value.keywords
        ):
            raise ValueError("Unsupported generated Sphinx metadata")
        value = value.args[0]
    if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
        raise ValueError("Generated Sphinx metadata must be literal")
    metadata = json.loads(json.loads(value.value))
    if not isinstance(metadata, dict) or metadata.pop("version", None) != version:
        raise ValueError("Generated Sphinx version mismatch")
    if node.end_lineno != node.lineno:
        raise ValueError("Unsupported multiline Sphinx metadata")
    lines = text.splitlines(keepends=True)
    lines[node.lineno - 1] = (
        f"metadata = json.loads({json.dumps(json.dumps(metadata))})  # fmt: skip\n"
    )
    result = "".join(lines).replace(marker, derived, 1)
    imports = ""
    if not re.search(r"^import tomllib$", result, re.MULTILINE):
        imports += "import tomllib\n"
    if not re.search(r"^from pathlib import Path$", result, re.MULTILINE):
        imports += "from pathlib import Path\n"
    if imports:
        result = (
            result.replace("import sys\n", "import sys\n" + imports, 1)
            if "import sys\n" in result
            else result.replace("import json\n", "import json\n" + imports, 1)
        )
    ast.parse(result)
    return result


def configure_documentation_versions(root: Path, version: str) -> None:
    """Register only documentation files that exist, with exact selectors."""
    config = root / "pyproject.toml"
    text = config.read_text()
    current = tomllib.loads(text)["tool"]["bumpversion"]["files"]
    existing = {item["filename"] for item in current}
    updates = {}
    for name, search, pattern in (
        (
            "docs/jekyll/Makefile",
            'VERSION := "{current_version}"',
            r"""^VERSION\s*:=\s*["']?([0-9.]+)["']?[ \t]*$""",
        ),
        (
            "docs/jekyll/_config.yml",
            'version: "{current_version}"',
            r"""^version:\s*["']?([0-9.]+)["']?[ \t]*$""",
        ),
    ):
        path = root / name
        if path.is_file():
            content = path.read_text()
            if re.findall(pattern, content, re.MULTILINE) != [version]:
                raise ValueError(
                    f"Inconsistent generated documentation version: {name}"
                )
            content = re.sub(
                pattern,
                search.format(current_version=version),
                content,
                flags=re.MULTILINE,
            )
            updates[name] = (content, search)
    selectors = []
    for name, (content, search) in updates.items():
        if content.count(search.format(current_version=version)) != 1:
            raise ValueError(f"Ambiguous version selector: {name}")
        if name not in existing:
            selectors.append(
                f'[[tool.bumpversion.files]]\nfilename = "{name}"\nsearch = \'{search}\'\nreplace = \'{search.replace("{current_version}", "{new_version}")}\'\n'
            )
    marker = "# ====================================\n# Codespell Configuration:"
    if text.count(marker) != 1:
        raise ValueError("Missing version configuration boundary")
    updated = text.replace(marker, "".join(selectors) + marker, 1)
    tomllib.loads(updated)
    sphinx = root / "docs/sphinx/conf.py"
    derived = derive_sphinx(sphinx.read_text(), version) if sphinx.is_file() else None
    for name, (content, _) in updates.items():
        (root / name).write_text(content)
    if derived is not None:
        sphinx.write_text(derived)
    config.write_text(updated)
