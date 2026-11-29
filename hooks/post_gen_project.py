# post_gen_project.py for ansible-galaxy-cookiecutter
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

import json
import sys
from pathlib import Path
from typing import Any


def main() -> None:
    """Run the shared collection post-generation lifecycle."""
    context: dict[str, Any] = json.loads(json.loads(r'''{{ cookiecutter | jsonify | tojson }}'''))  # fmt: skip
    source = Path(json.loads(r'''{{ template_source_path() | tojson }}''')) / ".cookiecutter_includes" / "hooks"  # fmt: skip
    if not (source / "post_gen_logic" / "runtime.py").is_file():
        raise RuntimeError("Shared Cookiecutter hook runtime is missing.")
    sys.path.insert(0, str(source))
    from post_gen_logic.runtime import run_post_generation  # noqa: PLC0415

    run_post_generation(context)


if __name__ == "__main__":
    main()
