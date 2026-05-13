#!/usr/bin/env python3
"""Bump the fork revision counter and sync ``fork-version.txt``.

Single command:
    python3 scripts/bump-fork.py            # +1 to __fork_revision__
    python3 scripts/bump-fork.py --reset    # reset to 1 (use when upstream
                                            # version bumps and the counter
                                            # should start fresh)

Reads / writes:
    mineru/fork_version.py     — the __fork_revision__ literal
    fork-version.txt           — plain-text mirror of version_label()
"""

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
FORK_VERSION_PY = REPO_ROOT / "mineru" / "fork_version.py"
FORK_VERSION_TXT = REPO_ROOT / "fork-version.txt"


def read_current_revision() -> int:
    text = FORK_VERSION_PY.read_text()
    m = re.search(r"^__fork_revision__\s*=\s*(\d+)\s*$", text, re.MULTILINE)
    if not m:
        sys.exit(f"could not find __fork_revision__ in {FORK_VERSION_PY}")
    return int(m.group(1))


def write_revision(new_value: int) -> None:
    text = FORK_VERSION_PY.read_text()
    new_text, n = re.subn(
        r"^__fork_revision__\s*=\s*\d+\s*$",
        f"__fork_revision__ = {new_value}",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if n != 1:
        sys.exit(f"failed to substitute __fork_revision__ in {FORK_VERSION_PY}")
    FORK_VERSION_PY.write_text(new_text)


def render_label_and_write_txt(new_value: int) -> str:
    sys.path.insert(0, str(REPO_ROOT))
    # Re-import to pick up the fresh __fork_revision__ value
    if "mineru.fork_version" in sys.modules:
        del sys.modules["mineru.fork_version"]
    from mineru.fork_version import version_label
    label = version_label()
    FORK_VERSION_TXT.write_text(label + "\n")
    return label


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true",
                    help="Set __fork_revision__ to 1 (e.g. after an upstream "
                         "version bump).")
    args = ap.parse_args()

    current = read_current_revision()
    new_value = 1 if args.reset else current + 1
    write_revision(new_value)
    label = render_label_and_write_txt(new_value)

    print(f"__fork_revision__: {current} -> {new_value}")
    print(f"version_label(): {label}")
    print(f"updated: {FORK_VERSION_PY.relative_to(REPO_ROOT)}")
    print(f"updated: {FORK_VERSION_TXT.relative_to(REPO_ROOT)}")
    print()
    print("next: commit, then `git tag fork-X.Y.Z-{}`".format(new_value))


if __name__ == "__main__":
    main()
