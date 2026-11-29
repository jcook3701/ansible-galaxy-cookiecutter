# SPDX-FileCopyrightText: {{ cookiecutter.copyright }}
# SPDX-License-Identifier: {{ cookiecutter.license }}
"""Run the safe Molecule contract suite or an explicitly opted-in runtime scenario."""

import argparse
import os
import subprocess
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", default="")
    parser.add_argument("--runtime", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    cwd = root
    scenario = "contract"
    if args.role:
        if not args.role.isidentifier():
            parser.error("ROLE must be a role directory name")
        cwd = root / "roles" / args.role
        if not (cwd / "tasks").is_dir():
            parser.error("Unknown role")
        scenario = (
            "contract"
            if (cwd / "molecule/contract/molecule.yml").is_file()
            else "default"
        )
    if args.runtime:
        if not args.role:
            parser.error("Runtime tests require an explicit ROLE")
        inventory = os.environ.get("MOLECULE_TEST_INVENTORY", "")
        if os.environ.get("MOLECULE_ALLOW_RUNTIME") != "1" or not inventory:
            parser.error("Set MOLECULE_ALLOW_RUNTIME=1 and MOLECULE_TEST_INVENTORY")
        inventory_path = Path(inventory).expanduser()
        if not inventory_path.is_absolute() or not inventory_path.is_file():
            parser.error("Runtime inventory must be an existing absolute file path")
        scenario = "runtime"
        if not (cwd / "molecule/runtime/molecule.yml").is_file():
            parser.error(
                "Role has no runnable main task; runtime scenario is unavailable"
            )
    return subprocess.run(
        ["molecule", "test", "-s", scenario], cwd=cwd, check=False
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
