# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
{% raw %}"""Add missing Molecule scenarios without replacing existing tests."""

import argparse
from pathlib import Path

import yaml

TEMPLATES = {
    "default/molecule.yml": """---
prerun: false
ansible:
  executor:
    backend: "ansible-playbook"
    args:
      ansible_playbook:
        - "--inventory=localhost,"
  playbooks:
    verify: "verify.yml"
scenario:
  test_sequence:
    - "verify"
verifier:
  name: "ansible"
""",
    "default/verify.yml": """---
- name: Verify @ROLE@ role contract
  ansible.builtin.import_playbook: "../../../../tests/molecule/contract.yml"
  vars:
    molecule_contract_root: "{{ lookup('ansible.builtin.env', 'MOLECULE_SCENARIO_DIRECTORY') }}/../../../.."
    molecule_contract_role: "@ROLE@"
""",
    "runtime/molecule.yml": """---
ansible:
  executor:
    backend: "ansible-playbook"
    args:
      ansible_playbook:
        - "--inventory=${MOLECULE_TEST_INVENTORY}"
  playbooks:
    converge: "converge.yml"
    verify: "verify.yml"
scenario:
  test_sequence:
    - "converge"
    - "verify"
verifier:
  name: "ansible"
""",
    "runtime/converge.yml": """---
- name: Converge @ROLE@ on disposable test targets
  ansible.builtin.import_playbook: "../../../../tests/molecule/runtime-converge.yml"
  vars:
    molecule_runtime_role: "@FQCN@"
""",
    "runtime/verify.yml": """---
- name: Verify the disposable deployment
  ansible.builtin.import_playbook: "../../../../tests/molecule/runtime-verify.yml"
""",
}


def scaffold(root: Path, role_name: str) -> int:
    """Create missing files only, preserving all existing scenarios."""
    if not role_name.isidentifier():
        raise ValueError("ROLE must be a role directory name")
    role = root / "roles" / role_name
    if not (role / "tasks").is_dir():
        raise ValueError("Role must contain a tasks directory")
    manifest = yaml.safe_load((root / "galaxy.yml").read_text(encoding="utf-8"))
    fqcn = f"{manifest['namespace']}.{manifest['name']}.{role_name}"
    base = role / "molecule"
    existing = base / "default/molecule.yml"
    contract = "default"
    if existing.exists():
        config = yaml.safe_load(existing.read_text(encoding="utf-8"))
        if config.get("scenario", {}).get("test_sequence") != ["verify"]:
            contract = "contract"
    main = role / "tasks/main.yml"
    tasks = yaml.safe_load(main.read_text(encoding="utf-8")) if main.is_file() else None
    count = 0
    for relative, content in TEMPLATES.items():
        scenario, filename = relative.split("/")
        if scenario == "runtime" and not (isinstance(tasks, list) and tasks):
            continue
        dest = base / (contract if scenario == "default" else scenario) / filename
        if dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            "\n".join(Path(__file__).read_text(encoding="utf-8").splitlines()[:2])
            + "\n"
            + content.replace("@FQCN@", fqcn).replace("@ROLE@", role_name),
            encoding="utf-8",
        )
        count += 1
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    print(f"Created {scaffold(root, args.role)} missing scenario files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
{% endraw %}
