# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
"""Ensure every role has Molecule coverage and the checker rejects broken includes."""

import json
import runpy
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "tests/molecule/role_contract.py"


def test_every_role_has_molecule_coverage() -> None:
    """Require a contract for all roles and a runtime scenario for runnable roles."""
    roles = sorted(
        role
        for role in (ROOT / "roles").glob("*")
        if role.is_dir() and (role / "tasks").is_dir()
    )
    for role in roles:
        contract = role / "molecule/contract"
        if not contract.is_dir():
            contract = role / "molecule/default"
        config = yaml.safe_load((contract / "molecule.yml").read_text(encoding="utf-8"))
        assert config["scenario"]["test_sequence"] == ["verify"], role.name
        assert config["prerun"] is False, role.name
        assert (contract / "verify.yml").is_file(), role.name
        main = role / "tasks/main.yml"
        if main.is_file() and yaml.safe_load(main.read_text(encoding="utf-8")):
            runtime = role / "molecule/runtime"
            assert (runtime / "molecule.yml").is_file(), role.name
            assert (runtime / "converge.yml").is_file(), role.name
            assert (runtime / "verify.yml").is_file(), role.name


def test_contract_detects_broken_include(tmp_path: Path) -> None:
    """A missing task file must fail, not be silently counted as passing."""
    tasks = tmp_path / "roles/example/tasks"
    tasks.mkdir(parents=True)
    (tasks / "main.yml").write_text(
        "---\n- name: Missing task\n  ansible.builtin.include_tasks: missing.yml\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(CHECKER), "--root", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    report = json.loads(result.stdout)[0]
    assert report["errors"] == ["tasks/main.yml: missing task missing.yml"]


def test_contract_reports_unfinished_role(tmp_path: Path) -> None:
    """An unfinished role is reported as a gap, never as runtime coverage."""
    tasks = tmp_path / "roles/example/tasks"
    tasks.mkdir(parents=True)
    (tasks / "main.yml").write_text("---\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(CHECKER), "--root", str(tmp_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    report = json.loads(result.stdout)[0]
    assert not report["runnable_main"]
    assert "No runnable tasks/main.yml" in report["interface_gaps"]


def test_scaffold_preserves_existing_scenarios(tmp_path: Path) -> None:
    """Add contract and runtime scenarios without overwriting existing files."""
    role = tmp_path / "roles/example"
    (role / "tasks").mkdir(parents=True)
    (role / "tasks/main.yml").write_text(
        "---\n- name: Example\n  ansible.builtin.debug:\n    msg: example\n",
        encoding="utf-8",
    )
    (tmp_path / "galaxy.yml").write_text(
        "namespace: example\nname: collection\n", encoding="utf-8"
    )
    existing = role / "molecule/default/molecule.yml"
    existing.parent.mkdir(parents=True)
    original = "driver:\n  name: docker\n"
    existing.write_text(original, encoding="utf-8")
    scaffold = runpy.run_path(str(ROOT / "tests/molecule/scaffold.py"))["scaffold"]
    assert scaffold(tmp_path, "example") == 5
    assert existing.read_text(encoding="utf-8") == original
    assert (role / "molecule/contract/verify.yml").is_file()
    assert (role / "molecule/runtime/converge.yml").is_file()
    assert scaffold(tmp_path, "example") == 0
