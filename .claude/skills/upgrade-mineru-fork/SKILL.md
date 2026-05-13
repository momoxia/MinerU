---
name: upgrade-mineru-fork
description: Upgrade this MinerU fork (at /mnt/sda/xdzheng/lib/MinerU, branch *-dev) to a newer upstream opendatalab/MinerU version. Five phases — (0) branch strategy: same dev for patch bumps, archive+fork new dev for significant bumps; (1) merge upstream tag while preserving local REF_TEXT/LIST fixes; (2) rebuild docker + sync mineru.json model snapshot paths; (3) run tests/regression to verify layout↔content_list alignment; (4) optional merge back to fork's main 2.7-dev or cherry-pick to upstream PR. Invoke when the user says "upgrade mineru", "bump to X.Y.Z", "merge upstream", "sync from opendatalab", or asks about the version-track / dev-branch workflow.
---

# Upgrade MinerU Fork — End-to-End Runbook

This fork's headline guarantee is: **`*_layout.pdf` numbering == `*_content_list.json` `id`** (per-page). Every upgrade must end with `tests/regression/run.sh` green or the guarantee is broken.

The fork carries **two local fixes** that upstream does not have. They live in two narrow regions and must survive every merge:

- [mineru/backend/pipeline/pipeline_middle_json_mkcontent.py](../../mineru/backend/pipeline/pipeline_middle_json_mkcontent.py) — `para_to_standard_format_v2`, near line 1003: `BlockType.REF_TEXT` is in the TEXT-mapping `if` list. **If upstream's version doesn't list REF_TEXT, restore it.**
- [mineru/backend/vlm/vlm_middle_json_mkcontent.py](../../mineru/backend/vlm/vlm_middle_json_mkcontent.py) — `para_to_standard_format_v2`, near line 893-913: `BlockType.LIST` is a **separate `elif` branch** that iterates `para_block['blocks']` (not lumped with TEXT). **If upstream re-collapses LIST into the TEXT branch, re-split it.**

If either fix gets lost, the regression suite will catch it in phase 3 with very specific failure lines (search the commit `9def0c80` or the [3.1.5 regression findings memory](../../../../home/ubuntu/.claude/projects/-mnt-sda-xdzheng-lib-MinerU/memory/regression_3_1_5_findings.md) for the exact patches).

---

## Phase 0 — Branching decision (do this **before** Phase 1)

The fork uses long-lived **version-track branches** named `<X.Y.Z>-dev`. The history shows two patterns; pick one based on the size of the bump:

| Bump kind | Pattern | When |
|---|---|---|
| **Patch / minor** (e.g. `3.1.5 → 3.1.6`) | **Merge tag into the same `*-dev` branch** | Most upgrades. No new branch, no archive tag. Light. |
| **Significant** (new model, new API surface, broken downstream contract) | **Archive current dev, fork a new `<NEW>-dev` from it, merge tag there** | Pattern used for `3.0.9 → 3.1.5`: `archive/3.0.9` tag pins the old dev tip, then `3.1.5-dev` is created from that point. |

How to tell which: look at upstream's release notes — if any of these moved, prefer the significant-bump path:
- VLM model identifier or major version (`MinerU2.5-Pro-*` → `MinerU2.6-*`)
- A backend renamed/removed
- `mineru.json.config_version` bumped
- vLLM major version bumped in `pyproject.toml`

### 0.1 If significant — archive current dev, fork a new dev branch

Working directory: `/mnt/sda/xdzheng/lib/MinerU`

```bash
# Make sure local dev branch is in sync with origin and clean
git checkout <current>-dev          # e.g. 3.1.5-dev
git pull --ff-only
git status                          # clean

# Tag the current dev tip so the old state is recoverable by name
git tag archive/<current>           # e.g. archive/3.1.5
git push origin archive/<current>

# Fork the new dev branch from the same tip
NEW=<X.Y.Z>-dev                     # e.g. 3.1.6-dev
git checkout -b "$NEW" "archive/<current>"
git push -u origin "$NEW"
```

Now Phase 1's `git merge mineru-X.Y.Z-released` happens **on the new branch**.

### 0.2 If patch / minor — keep working on the current dev branch

```bash
git checkout <current>-dev
git pull --ff-only
git status                          # clean
```

Phase 1's merge happens directly on this branch.

### 0.3 Optional safety branch for risky upgrades

Even in the patch case, if you want a try-before-you-commit safety net:

```bash
git checkout -b upgrade-attempt-<X.Y.Z> <current>-dev
# do Phase 1, Phase 2, Phase 3 on this branch
# if green: git checkout <current>-dev && git merge --ff-only upgrade-attempt-<X.Y.Z>
# if broken: git checkout <current>-dev && git branch -D upgrade-attempt-<X.Y.Z>
```

This is rarely necessary because the upstream merge commit itself is a clean rollback point (`git reset --hard <pre-merge-sha>`), but useful when you want to ship the deploy & verify in parallel sessions.

---

## Phase 1 — Merge the upstream version tag

Working directory: `/mnt/sda/xdzheng/lib/MinerU`

### 1.1 Inspect what's upstream

```bash
git fetch upstream --tags --prune
git tag -l 'mineru-*-released' | sort -V | tail -10
```

Upstream tags the format `mineru-X.Y.Z-released` on each release. The fork's previous merge pattern (commit `19ebc065`):

```
Merge tag 'mineru-3.1.5-released' into 3.0.9-dev
```

So we always merge a tag into the current dev branch.

### 1.2 Confirm current branch and clean tree

```bash
git status                     # should be clean or only have intentional changes
git rev-parse --abbrev-ref HEAD  # e.g. 3.1.5-dev — bump this branch name only when we cut a new fork-dev branch (manual decision)
```

If the branch is already on the latest fork release line (e.g. `3.1.5-dev` and you're going to 3.1.6), you typically merge into the same branch and only rename later if it becomes a major divergence. Don't reflexively rename the branch.

### 1.3 Merge the chosen tag

```bash
TARGET=mineru-3.1.6-released   # whichever new tag you picked
git merge "$TARGET" -m "Merge tag '$TARGET' into $(git rev-parse --abbrev-ref HEAD)"
```

### 1.4 Resolve conflicts — prioritise the two local fixes

The two files most at risk are:

```
mineru/backend/pipeline/pipeline_middle_json_mkcontent.py
mineru/backend/vlm/vlm_middle_json_mkcontent.py
```

In each, `para_to_standard_format_v2` is the function to inspect after merge. Reference the canonical fork state — `git show 9def0c80:<path>` shows the after-fix versions. If conflict markers appear there, **keep our REF_TEXT line and our LIST elif**, then merge in any new upstream type handling that came alongside.

Other files that have been local-modified before and may conflict:

```
docker/compose.yml          # in git status as deleted — confirm intent before re-adding upstream's
mineru/version.py           # rewritten by update_version.py in step 1.5
```

After resolving:

```bash
git status                  # all "both modified" should be gone
git add <resolved files>
git commit                  # finish the merge commit if not auto-committed
```

### 1.5 Sync version.py to the new tag

`update_version.py` does `git describe --tags`, parses `mineru-X.Y.Z-released`, and writes `mineru/version.py`. Run it **after** the merge so `__version__` matches the upstream tag we just pulled in:

```bash
python3 update_version.py
cat mineru/version.py        # should now read __version__ = "X.Y.Z"
git add mineru/version.py && git commit -m "chore: bump version to X.Y.Z" || true
```

Skip the commit if `git describe` already produces the right version on HEAD (no diff).

---

## Phase 2 — Deploy

### 2.1 Decide whether to rebuild the image

Look at the upstream merge diff for these markers — if any changed, rebuild:

| Change | Action |
|---|---|
| `pyproject.toml` dependency bumps | `--build` (no-cache safer) |
| `docker/local/Dockerfile` | `--build --no-cache` |
| `mineru-models-download` invocation or model paths | rebuild — new model snapshot needs to be in the image |
| New `mineru-*-server` CLI subcommand or entrypoint | rebuild |
| Only `.py` changes under `mineru/` | **no rebuild needed** — the bind mount `./MinerU:/app:rw` in [/mnt/sda/xdzheng/lib/compose.yml](../../../compose.yml) picks up source changes at container start |

To rebuild:

```bash
cd /mnt/sda/xdzheng/lib
docker compose -f compose.yml --profile api build --no-cache
```

### 2.2 Sync `mineru.json` model paths (only if upstream changed model versions)

`mineru.json` (ro-mounted to `/root/mineru.json` in the container) pins the **exact HuggingFace snapshot hash** for each model:

```json
"models-dir": {
    "pipeline": "/root/.cache/huggingface/hub/models--opendatalab--PDF-Extract-Kit-1.0/snapshots/<HASH>",
    "vlm":      "/root/.cache/huggingface/hub/models--opendatalab--MinerU2.5-Pro-2604-1.2B/snapshots/<HASH>"
}
```

Upstream's `Dockerfile` runs `mineru-models-download -s huggingface -m all` at image-build time, which downloads to `~/.cache/huggingface/hub/...` and writes a sibling config inside the image — but **that config is shadowed by our ro-mounted `mineru.json`**, so the hash in our file does not auto-update.

**Discover the new hash after rebuild (most reliable):**

```bash
# Start the api so models are loaded fresh, then inspect cache contents.
cd /mnt/sda/xdzheng/lib
docker compose -f compose.yml --profile api up -d --force-recreate
docker exec mineru-api ls /root/.cache/huggingface/hub/models--opendatalab--PDF-Extract-Kit-1.0/snapshots/
docker exec mineru-api ls /root/.cache/huggingface/hub/models--opendatalab--MinerU2.5-Pro-2604-1.2B/snapshots/
```

Each listing should print a single directory whose name **is** the snapshot hash (an HF git commit). Paste those into [`mineru.json`](../../../mineru.json) under `models-dir.pipeline` and `models-dir.vlm`, save, and recreate again so the new mount picks up:

```bash
docker compose -f compose.yml --profile api up -d --force-recreate
```

If the upstream merge didn't bump model versions (most upgrades), the hashes won't have changed and `mineru.json` needs no edit. You can confirm by comparing the `docker exec ls` output to the current value in `mineru.json` before editing.

Also check upstream's `pyproject.toml` for `mineru-vl-utils` or model-name strings — if the model identifier (the `models--opendatalab--<NAME>` part of the cache dir) changed, the path keys themselves need updating, not just the hash.

### 2.3 Recreate the container (always do this — even if no rebuild)

The bind mount makes source changes live, but **the running Python process loads modules at startup**. To pick up edited `.py` files (Phase 1 conflict resolutions, the fork's two fixes, etc.):

```bash
cd /mnt/sda/xdzheng/lib
docker compose -f compose.yml --profile api up -d --force-recreate
```

### 2.4 Wait for health

```bash
until curl -sf -m 3 http://localhost:8010/health >/dev/null; do sleep 2; done
curl -sS http://localhost:8010/health | python3 -m json.tool
```

Expected fields:
- `status: "healthy"`
- `version: "X.Y.Z"` — should match `mineru/version.py` from Phase 1.5; mismatch is a warning (the regression script reports it)
- `max_concurrent_requests`, `processing_window_size` — sanity

If health stays at 503: `docker logs --since 2m mineru-api 2>&1 | tail -60`. Common causes: model snapshot path in `mineru.json` doesn't match what was actually downloaded; vLLM init failed (model file mismatch, OOM, port conflict).

---

## Phase 3 — Verify (the only honest signal that the upgrade succeeded)

### 3.1 Run the regression matrix

```bash
cd /mnt/sda/xdzheng/lib/MinerU
bash tests/regression/run.sh --save-artifacts tests/regression/_artifacts
```

This calls `/file_parse` for each registered sample on both `hybrid-auto-engine` and `pipeline` backends, replicates `draw_bbox.layout_bbox_list` rule from the returned `middle.json`, and asserts per-page slot count + content-type mapping match `content_list.json` IDs.

**Expected: 13/13 PASS** (8 PDF cases × 2 backends + small_ocr/test only run once each + 3 office docs).

### 3.2 Run business samples (misumi or whatever the current corpus is)

```bash
bash tests/regression/run.sh \
  --extra-file demo/misumi/debug-1572ab90.pdf \
  --extra-file demo/misumi/debug-ba95b785.pdf \
  --save-artifacts tests/regression/_artifacts
```

`--extra-file` accepts any path (PDF or office); each non-office file runs against the full `--matrix` (default `hybrid-auto-engine:auto,pipeline:auto`).

### 3.3 If anything fails or errors

Three failure modes, each with a specific next step:

| Symptom | Action |
|---|---|
| **ERR with `KeyError: 'X'`** in result `err:` line | `docker logs --since 5m mineru-api 2>&1 \| grep -B 2 -A 20 KeyError` — find the file:line, fix at source, recreate. The Bug 1 / 'lines' bug was located this way. |
| **FAIL with `expected N slots from draw_bbox rule, got M numeric entries`** | Some block type in `para_blocks` is being consumed by `make_page_to_content_list` (ID allocated) but dropped to `None` by `para_to_standard_format_v2`. This is exactly the Bug 2 pattern — add the missing type to the TEXT-mapping `if` list in the offending mkcontent file. The failure message lists the source types per page (e.g. `'ref_text', 'ref_text'`) — that's the type to look for. |
| **FAIL with `slot index N: expected id=X (src=Y), got id=Z type=W`** | The two iterators have **drifted** — `make_page_to_content_list` is iterating in a different order than `draw_bbox.layout_bbox_list`. Likely an upstream refactor of the iteration order in one of them. Diff the two functions side by side and re-align. |

### 3.4 Inspect artifacts manually (recommended after major upgrades)

```bash
ls tests/regression/_artifacts/
# Pick the most complex sample, e.g. demo1__pipeline__auto.zip
unzip -d /tmp/r tests/regression/_artifacts/demo1__pipeline__auto.zip
ls /tmp/r/demo1/auto/
# Open the markdown side by side with the content_list.json
jq '.[:8] | .[] | {id, type, page_idx}' /tmp/r/demo1/auto/demo1_content_list.json
```

Sanity-check 2-3 random pages: open the `_content_list.json` for that page in one window, eyeball the original PDF page in another, confirm the ordering follows reading order. (Automated assertions cover correctness of the alignment; manual check covers "do the contents actually make sense" — a separate axis.)

### 3.5 Commit and tag

When phase 3 is green, commit any non-merge changes (mineru.json updates, follow-up fixes):

```bash
git status
git add <intended files>      # never use git add -A — demo/misumi/ is business data, _artifacts/ is run output
git commit -m "chore: ..."

# Optionally tag the fork's own release
git tag fork-X.Y.Z-<your-suffix>
```

Push when ready: `git push origin <branch>` (and `--tags` if you tagged).

---

## Phase 4 — (Optional) Merge into fork's main (`2.7-dev`)

The fork's nominal main branch is `2.7-dev` (`origin/HEAD → origin/2.7-dev`). **In practice it lags far behind the active `*-dev` track** — `git log 2.7-dev..3.1.5-dev` shows the divergence is huge, and historically no `*-dev` work has been merged back. The active dev branch *is* the production branch; `2.7-dev` is closer to a historical anchor than a target.

Do **not** routinely merge dev work back to `2.7-dev`. Reserve it for:

- **Cutting a fork release** that needs a stable, named branch for downstream consumers
- **Submitting a PR** to opendatalab upstream (PRs target `2.7-dev` per the project's CLAUDE.md / env note, though this is convention, not enforced)
- **Major fork-level milestones** the team wants to mark on the main line

### 4.1 If merging back is the goal

```bash
# From the dev branch with green tests
git checkout <current>-dev
git push origin <current>-dev          # make sure remote is up to date

# Decide: merge commit (preserves dev history) or squash (clean single commit)?
# History shows the fork prefers merge commits with descriptive messages.

git checkout 2.7-dev
git pull --ff-only origin 2.7-dev
git merge --no-ff <current>-dev -m "Merge <current>-dev into 2.7-dev (fork release X.Y.Z)"

# Expect conflicts — 2.7-dev is years behind; resolve by taking dev's version
# for anything mineru/, docker/, tests/, mineru.json, version.py.
# Old 2.7-era files that no longer exist on dev should be deleted on 2.7-dev too.

# Re-run Phase 3 from this branch state — the working tree just changed,
# the test results may have shifted.
bash tests/regression/run.sh --save-artifacts tests/regression/_artifacts
```

### 4.2 Pre-merge checklist

Before pulling the merge trigger, all of these should be true:

- [ ] Phase 3 was green on `<current>-dev` (don't merge red into main)
- [ ] `mineru/version.py` matches the upstream tag (Phase 1.5 ran)
- [ ] No business-only commits in the dev branch you're about to merge (`demo/misumi/` data, internal notes) — if there are, either filter them out or accept they end up on main
- [ ] Push branch first, so origin sees both sides before the merge

### 4.3 If preparing a PR to opendatalab/MinerU upstream

This is a different beast — you almost never want to PR the whole dev branch (it contains fork-specific stuff like `demo/misumi/`, our two REF_TEXT/LIST fixes, the regression harness, etc.). Instead:

```bash
# Create a focused topic branch from upstream/dev (not from our fork's main)
git fetch upstream
git checkout -b upstream-pr-<topic> upstream/dev

# Cherry-pick only the upstreamable commits
git cherry-pick <sha-of-bug-fix>     # e.g. our REF_TEXT/LIST fix from 9def0c80
# resolve any conflicts that come from upstream not having our context

# Push to origin (your fork), open PR from there to opendatalab/MinerU
git push -u origin upstream-pr-<topic>
gh pr create --base dev --repo opendatalab/MinerU --title "..." --body "..."
```

The regression harness, business samples, and skill files **do not** belong in an upstream PR — they're fork concerns. Only bug fixes / spec-compliant features have a chance of landing.

---

## Quick-reference cheat sheet

```bash
# Phase 1 — merge upstream
cd /mnt/sda/xdzheng/lib/MinerU
git fetch upstream --tags --prune
git tag -l 'mineru-*-released' | sort -V | tail -5
git merge mineru-X.Y.Z-released
# resolve conflicts, preserving REF_TEXT (pipeline mkcontent) and LIST elif (vlm mkcontent)
python3 update_version.py

# Phase 2 — deploy
cd /mnt/sda/xdzheng/lib
# only if Dockerfile/pyproject changed:
docker compose -f compose.yml --profile api build --no-cache
docker compose -f compose.yml --profile api up -d --force-recreate
# new model hash sync (only if upstream bumped model versions):
docker exec mineru-api ls /root/.cache/huggingface/hub/models--opendatalab--MinerU2.5-Pro-2604-1.2B/snapshots/
# → paste into MinerU/mineru.json then re-recreate

until curl -sf -m 3 http://localhost:8010/health >/dev/null; do sleep 2; done
curl -sS http://localhost:8010/health

# Phase 3 — verify
cd /mnt/sda/xdzheng/lib/MinerU
bash tests/regression/run.sh --save-artifacts tests/regression/_artifacts
```

## Notes for the assistant

- The two local fixes are load-bearing — if a merge silently reverts them, the regression suite catches it, but only **if you remember to run phase 3**. Never skip phase 3.
- `docker compose --force-recreate` does **not** rebuild. The user's normal workflow when only `.py` changes is to skip `build` and only `--force-recreate`.
- The compose file at `/mnt/sda/xdzheng/lib/compose.yml` is the deployed one; `MinerU/docker/compose.yaml` is upstream's example and may be stale.
- `git status` at session start often shows `D docker/compose.yml` (the in-repo example was locally deleted at some point) and untracked `demo/misumi/` (business samples) — don't commit either without explicit user direction.
- When in doubt about which iterator drifted, the truth source is [mineru/utils/draw_bbox.py:226-248](../../mineru/utils/draw_bbox.py) — that defines what number appears on layout.pdf. Everything else (content_list IDs, regression script) must mirror that traversal.
