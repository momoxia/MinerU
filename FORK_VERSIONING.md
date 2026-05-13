# Fork versioning

This fork tracks two version axes:

| Axis | Source of truth | Who maintains | Example |
|---|---|---|---|
| Upstream MinerU version | [mineru/version.py](mineru/version.py) `__version__` | Upstream (auto-written by [update_version.py](update_version.py) from `git describe --tags`) | `3.1.5` |
| Fork revision on top of upstream | [mineru/fork_version.py](mineru/fork_version.py) `__fork_revision__` + [fork-version.txt](fork-version.txt) | Us (bump via [scripts/bump-fork.py](scripts/bump-fork.py)) | `1`, `2`, … |

Combined label exposed by [`mineru.fork_version.version_label()`](mineru/fork_version.py): `3.1.5-fork.1`.

## Why split

`mineru/version.py` is upstream code; we never edit it manually. `update_version.py` re-derives it on every upstream tag merge, so any value we wrote there would be wiped. Fork revision lives in [mineru/fork_version.py](mineru/fork_version.py) — a file upstream does not maintain, so upstream merges cannot conflict with it.

We also avoid editing upstream-maintained files such as [mineru/cli/fast_api.py](mineru/cli/fast_api.py) (the `/health` endpoint) and [README.md](README.md) for fork-version display. Doing so would create merge conflicts on every upstream pull. Fork version is discoverable through the three independent paths below instead.

## How to read the deployed version

```bash
# 1. Git tag (most authoritative — pinned by us at fork release time)
git describe --tags --match 'fork-*'              # → fork-3.1.5-1

# 2. Plain-text file (no Python or git needed)
cat fork-version.txt                              # → 3.1.5-fork.1
# In running container:
docker exec mineru-api cat /app/fork-version.txt

# 3. Python API (programmatic)
python3 -c "from mineru.fork_version import version_label; print(version_label())"
```

All three should agree on a deployed commit. If they don't, [scripts/bump-fork.py](scripts/bump-fork.py) was skipped at some point — re-run it.

## When to bump

Bump the fork revision whenever a `main`-branch state is intended to be deployable and is meaningfully different from the previous tagged fork release. Roughly:

- new fork-specific feature or bug fix lands on `main` → `python3 scripts/bump-fork.py` → tag `fork-X.Y.Z-N` → ship
- upstream version bump merged into `main` → `python3 scripts/bump-fork.py --reset` (start counter fresh on the new upstream base) → tag `fork-X.Y.Z-1` → ship

Patch-level changes that don't ship (docs, internal cleanup) don't need a bump.

## Relationship with the upgrade-mineru-fork skill

The skill at [.claude/skills/upgrade-mineru-fork/SKILL.md](.claude/skills/upgrade-mineru-fork/SKILL.md) covers the full upgrade pipeline. The version mechanics described here are the **C** track of that skill's design — kept here as a focused reference.
