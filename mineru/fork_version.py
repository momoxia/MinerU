"""Fork-only version metadata. Upstream does not maintain this file.

`__version__` (in `mineru.version`) is the upstream MinerU version — auto-managed
by `update_version.py` from `git describe --tags`. We never edit it directly,
so upstream merges never conflict on it.

`__fork_revision__` here is the *fork's* revision counter on top of a given
upstream version. It increments each time we cut a fork release (tagged
`fork-X.Y.Z-N` in git). It lives in this file so upstream cannot collide
with it.

`fork-version.txt` at the repo root mirrors `version_label()` as plain text
for `cat` / `docker exec` consumption (no Python required).

Keep `__fork_revision__` and `fork-version.txt` in sync via
`scripts/bump-fork.py`.
"""

from mineru.version import __version__

__fork_revision__ = 1


def version_label() -> str:
    """Return the deployed fork version label, e.g. '3.1.5-fork.1'."""
    return f"{__version__}-fork.{__fork_revision__}"
