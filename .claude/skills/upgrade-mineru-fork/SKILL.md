---
name: upgrade-mineru-fork
description: Upgrade this MinerU fork (at /mnt/sda/xdzheng/lib/MinerU, branch `main`) to a newer upstream opendatalab/MinerU version. Four phases — (0) cut a short-lived `<X.Y.Z>-integration` branch off `main`; (1) merge upstream tag into it while preserving local REF_TEXT/LIST fixes; (2) rebuild docker + sync `mineru.json` model snapshot paths; (3) verify via `tests/regression/`; (4) fast-forward `main`, bump `__fork_revision__` via `scripts/bump-fork.py`, tag `fork-X.Y.Z-N`. Invoke when the user says "upgrade mineru", "bump to X.Y.Z", "merge upstream", "sync from opendatalab", or asks about the version/release workflow.
---

# Upgrade MinerU Fork — End-to-End Runbook

This fork's headline guarantee is: **`*_layout.pdf` numbering == `*_content_list.json` `id`** (per-page). Every upgrade must end with `tests/regression/run.sh` green or the guarantee is broken.

The fork carries **local fixes and knobs** that upstream does not have. They live in narrow, well-bounded regions and must survive every merge:

**mkcontent fixes (these MUST be present or downstream is broken):**

- [mineru/backend/pipeline/pipeline_middle_json_mkcontent.py](../../mineru/backend/pipeline/pipeline_middle_json_mkcontent.py) — `para_to_standard_format_v2`, near line 1003: `BlockType.REF_TEXT` is in the TEXT-mapping `if` list. **If upstream's version doesn't list REF_TEXT, restore it.**
- [mineru/backend/vlm/vlm_middle_json_mkcontent.py](../../mineru/backend/vlm/vlm_middle_json_mkcontent.py) — multiple sites need INDEX treated as a composite container (same structural pattern as LIST):
  - `para_to_standard_format_v2` (~line 893-913): `elif para_type in (BlockType.LIST, BlockType.INDEX):` (NOT lumped with TEXT)
  - `mk_blocks_to_markdown`, `make_blocks_to_content_list`, `make_blocks_to_content_list_v2` — each has a LIST/INDEX joint elif
  - `merge_para_with_text` and `merge_para_with_text_v2` — defensive `lines = para_block.get('lines', [])` at the top (backstop against unknown composite types)

Canonical fix commits: `9def0c80` (REF_TEXT + LIST + regression suite), `fed2159d` (INDEX + defensive `.get('lines')`). If either fix is lost, the regression suite catches it in phase 3 with very specific failure lines (see the [3.1.5 regression findings memory](../../../../home/ubuntu/.claude/projects/-mnt-sda-xdzheng-lib-MinerU/memory/regression_3_1_5_findings.md) for the exact patches).

**Fork-only env-var knobs (upstream-file edits, one-line each):**

| Env var | File | Default | Purpose |
|---|---|---|---|
| `MINERU_VLM_IMAGE_ANALYSIS` | [vlm_analyze.py](../../mineru/backend/vlm/vlm_analyze.py) ~line 237 | `True` | When `False`, predictor skips VLM chart→table transcription. `<details><summary>…</summary>` blocks disappear from markdown; chart entries get `type=image` (just `img_path`, no transcribed data). Set on the **client** (mineru-api / mkp-api / mkp-train), **NOT** the VLM server. |

Pattern (same as upstream's `MINERU_VLM_TABLE_ENABLE` / `MINERU_VLM_FORMULA_ENABLE`):
```python
image_analysis=os.getenv("MINERU_VLM_IMAGE_ANALYSIS", "True").lower() == "true",
```
`os` is already imported at top of file. Bare `True` ↔ env-gated keeps default behavior identical. On upstream merge, expect a 1-line conflict at this site — keep our env-gated form, merge in any upstream-renamed flag.

The fork's **version metadata layout** (see [FORK_VERSIONING.md](../../FORK_VERSIONING.md)):
- [mineru/version.py](../../mineru/version.py) — pure upstream value, auto-managed by [update_version.py](../../update_version.py). Never hand-edit.
- [mineru/fork_version.py](../../mineru/fork_version.py) — `__fork_revision__` counter + `version_label()`. Fork-only file; upstream merges can't touch it.
- [fork-version.txt](../../fork-version.txt) — plain-text mirror of `version_label()`, e.g. `3.1.5-fork.1`. For `cat` / `docker exec`.

---

## Phase 0 — Cut the integration branch

Always work the upgrade on a short-lived `<X.Y.Z>-integration` branch off `main`. Same flow regardless of bump size; the integration branch isolates the merge resolution + verification before anything lands on `main`.

Working directory: `/mnt/sda/xdzheng/lib/MinerU`.

```bash
# Make sure main is up to date and clean
git checkout main
git pull --ff-only
git status                          # must be clean

# Cut the integration branch
TARGET=mineru-X.Y.Z-released        # the upstream tag you'll merge
NEW=$(echo "$TARGET" | sed -E 's/mineru-(.*)-released/\1-integration/')
git checkout -b "$NEW" main
```

The integration branch only exists for the duration of this upgrade. It gets deleted in Phase 4 after merging into `main`.

If something goes catastrophically wrong on the integration branch, simply `git checkout main && git branch -D <X.Y.Z>-integration` and start over. `main` stays clean.

---

## Phase 1 — Merge the upstream version tag

### 1.1 Fetch upstream

```bash
git fetch upstream --tags --prune
git tag -l 'mineru-*-released' | sort -V | tail -10
```

### 1.2 Merge the chosen tag

```bash
git merge "$TARGET" -m "Merge tag '$TARGET' into $NEW"
```

### 1.3 Resolve conflicts — preserve the two local fixes

Files most at risk of conflict:

```
mineru/backend/pipeline/pipeline_middle_json_mkcontent.py
mineru/backend/vlm/vlm_middle_json_mkcontent.py
```

In each, `para_to_standard_format_v2` is the function to inspect. The canonical post-fix versions are visible via `git show 9def0c80:<path>`. Keep our `BlockType.REF_TEXT` line and our LIST `elif` branch, then merge in any new upstream type handling.

Files **never** at risk (kept fork-disjoint by design):
- [mineru/fork_version.py](../../mineru/fork_version.py), [fork-version.txt](../../fork-version.txt), [scripts/bump-fork.py](../../scripts/bump-fork.py), [FORK_VERSIONING.md](../../FORK_VERSIONING.md) — upstream doesn't have these paths
- [tests/regression/](../../tests/regression/) — same
- [.claude/skills/](../../.claude/skills/) — same
- [demo/misumi/](../../demo/misumi/) — fork business samples

After resolving:

```bash
git status                   # all "both modified" cleared
git add <resolved files>
git commit                   # finishes the merge commit if not auto-committed
```

### 1.4 Sync `mineru/version.py` to the new tag

`update_version.py` reads `git describe --tags`, parses `mineru-X.Y.Z-released`, and overwrites `mineru/version.py`. Run it post-merge:

```bash
python3 update_version.py
cat mineru/version.py        # should now read __version__ = "X.Y.Z"
git add mineru/version.py
git commit -m "chore: bump version.py to X.Y.Z" || true
```

Skip the commit if no diff (means the merge already brought the right version in).

---

## Phase 2 — Deploy on the integration branch

### 2.1 Decide whether to rebuild the image

Look at the merge diff for these markers — rebuild if any changed:

| Change | Action |
|---|---|
| `pyproject.toml` dependency bumps | `--build` (no-cache safer) |
| `docker/local/Dockerfile` | `--build --no-cache` |
| `mineru-models-download` invocation or model paths | rebuild — new model snapshot must be in the image |
| New `mineru-*-server` CLI subcommand or entrypoint | rebuild |
| Only `.py` changes under `mineru/` | **no rebuild needed** — the bind mount `./MinerU:/app:rw` in [/mnt/sda/xdzheng/lib/compose.yml](../../../compose.yml) picks up changes on container restart |

```bash
cd /mnt/sda/xdzheng/lib
docker compose -f compose.yml --profile api build --no-cache
```

### 2.2 Sync `mineru.json` model paths (only if upstream changed model versions)

[mineru.json](../../mineru.json) (ro-mounted to `/root/mineru.json`) pins the **exact HuggingFace snapshot hash**:

```json
"models-dir": {
    "pipeline": "/root/.cache/huggingface/hub/models--opendatalab--PDF-Extract-Kit-1.0/snapshots/<HASH>",
    "vlm":      "/root/.cache/huggingface/hub/models--opendatalab--MinerU2.5-Pro-2604-1.2B/snapshots/<HASH>"
}
```

Upstream's `Dockerfile` runs `mineru-models-download -s huggingface -m all` at build time. That writes a sibling config **inside the image**, but our ro-mounted `mineru.json` shadows it — our hash does not auto-update.

Discover the new hash after rebuild:

```bash
cd /mnt/sda/xdzheng/lib
docker compose -f compose.yml --profile api up -d --force-recreate
docker exec mineru-api ls /root/.cache/huggingface/hub/models--opendatalab--PDF-Extract-Kit-1.0/snapshots/
docker exec mineru-api ls /root/.cache/huggingface/hub/models--opendatalab--MinerU2.5-Pro-2604-1.2B/snapshots/
```

Each listing should print a single directory whose name **is** the snapshot hash (an HF git commit). Paste the new hashes into [`mineru.json`](../../mineru.json), save, recreate again so the new mount is in effect:

```bash
docker compose -f compose.yml --profile api up -d --force-recreate
```

If the upstream merge didn't bump model versions (most upgrades), the hashes are unchanged and `mineru.json` needs no edit. Compare the `ls` output to the current `mineru.json` values before deciding to edit.

Also check upstream `pyproject.toml` for `mineru-vl-utils` / model-name strings — if the model **identifier** (`models--opendatalab--<NAME>`) changed, the `mineru.json` keys themselves need updating, not just the hash.

### 2.3 Recreate the container

Always, even with no rebuild — Python loads modules at startup, so source-only edits on the bind mount need a process restart:

```bash
cd /mnt/sda/xdzheng/lib
docker compose -f compose.yml --profile api up -d --force-recreate
```

### 2.4 Wait for health

```bash
until curl -sf -m 3 http://localhost:8010/health >/dev/null; do sleep 2; done
curl -sS http://localhost:8010/health | python3 -m json.tool
```

Expected:
- `status: "healthy"`
- `version: "X.Y.Z"` — matches `mineru/version.py` after Phase 1.4
- `max_concurrent_requests`, `processing_window_size` — sanity

Note: `/health.version` reports the **upstream** version only. Fork revision is intentionally not in `/health` (we don't edit `fast_api.py` for zero-conflict reasons). Read fork revision via `docker exec mineru-api cat /app/fork-version.txt` or the git tag at the deployed commit.

If health stays at 503: `docker logs --since 2m mineru-api 2>&1 | tail -60`. Common causes: `mineru.json` hash mismatch, vLLM init (OOM, missing model files, port conflict).

---

## Phase 3 — Verify

### 3.1 Run the regression matrix

```bash
cd /mnt/sda/xdzheng/lib/MinerU
bash tests/regression/run.sh --save-artifacts tests/regression/_artifacts
```

Calls `/file_parse` for each registered sample on both `hybrid-auto-engine` and `pipeline` backends, replicates `draw_bbox.layout_bbox_list` rule from `middle.json`, asserts per-page slot count + content-type mapping match `content_list.json` IDs.

**Expected: 13/13 PASS** (5 PDFs × 2 backends + 3 office docs).

### 3.2 Run business samples (misumi or whatever the corpus is)

```bash
bash tests/regression/run.sh \
  --extra-file demo/misumi/debug-1572ab90.pdf \
  --extra-file demo/misumi/debug-ba95b785.pdf \
  --save-artifacts tests/regression/_artifacts
```

`--extra-file` accepts any path (PDF or office); each non-office file runs against the full `--matrix` (default `hybrid-auto-engine:auto,pipeline:auto`).

### 3.3 Failure triage

| Symptom | Action |
|---|---|
| **ERR with `KeyError: 'X'`** | `docker logs --since 5m mineru-api 2>&1 \| grep -B 2 -A 20 KeyError` — find the file:line, fix at source, recreate. The Bug 1 / `'lines'` bug was found this way. |
| **FAIL with `expected N slots from draw_bbox rule, got M numeric entries`** | A block type in `para_blocks` is consumed by `make_page_to_content_list` (ID allocated) but dropped to `None` by `para_to_standard_format_v2`. Bug 2 pattern — add the missing type to the TEXT-mapping `if` list in the offending mkcontent file. The failure message lists the source types per page (e.g. `'ref_text'`); that's what to look for. |
| **FAIL with `slot index N: expected id=X (src=Y), got id=Z type=W`** | The two iterators drifted — `make_page_to_content_list` iterates in a different order than `draw_bbox.layout_bbox_list`. Diff the two functions side by side and realign. |

### 3.4 Manual spot-check

```bash
unzip -d /tmp/r tests/regression/_artifacts/demo1__pipeline__auto.zip
jq '.[:8] | .[] | {id, type, page_idx}' /tmp/r/demo1/auto/demo1_content_list.json
```

Eyeball 2-3 random pages against the original PDF. Automated assertions cover correctness of alignment; manual check covers "do the contents make sense" — separate axis.

If Phase 3 is red, **do not advance to Phase 4**. Fix on the integration branch, recreate, re-run 3.1.

---

## Phase 4 — Merge to `main`, bump fork revision, tag

### 4.1 Pre-merge checklist

All of these must hold before merging the integration branch into `main`:

- [ ] Phase 3 was green (matrix + misumi)
- [ ] `mineru/version.py` matches the upstream tag
- [ ] No drive-by fork-only changes hidden in this integration branch — fork-only work goes in `fork/<topic>` branches off `main`, not bundled with the upstream merge
- [ ] You've decided what `__fork_revision__` value the next release should have (see 4.3)

### 4.2 Merge integration → main

```bash
git checkout main
git pull --ff-only

# Standard fast-forward — main has not moved since Phase 0 cut the integration branch
# (fork-only changes since Phase 0 should have gone through their own fork/* branches
# and shouldn't exist on main yet by this point).
git merge --no-ff <X.Y.Z>-integration -m "Integrate upstream X.Y.Z"
```

`--no-ff` keeps the merge commit so the integration history is visible at a glance in `git log --oneline --graph`.

If fork-only `fork/*` branches landed on main between Phase 0 and Phase 4, you may get conflicts here. Resolve normally and re-run Phase 3 against the post-merge state.

### 4.3 Bump fork revision

| Situation | Command |
|---|---|
| Upstream version changed (e.g. `3.1.5 → 3.1.6`) | `python3 scripts/bump-fork.py --reset` (fork revision starts at 1 on the new upstream base) |
| Upstream version same, just a fork-only follow-up release (rare for this phase — usually a fork-only release is its own flow) | `python3 scripts/bump-fork.py` (increments by 1) |

This updates [mineru/fork_version.py](../../mineru/fork_version.py) and [fork-version.txt](../../fork-version.txt) in one go. Commit the result:

```bash
git add mineru/fork_version.py fork-version.txt
git commit -m "chore: bump to fork-X.Y.Z-N"
```

### 4.4 Tag the fork release

```bash
git tag -a fork-X.Y.Z-N -m "Fork release N on upstream X.Y.Z

<short summary of what changed since previous fork release>"
```

Annotated tag, not lightweight — it carries the release notes inline.

### 4.5 Cleanup

```bash
git branch -d <X.Y.Z>-integration         # delete local integration branch
git push origin --delete <X.Y.Z>-integration 2>/dev/null || true  # only if you pushed it
```

### 4.6 Push (when you're ready to publish)

```bash
git push origin main
git push origin fork-X.Y.Z-N
git push origin archive/<old-name>  # only if you created new archive tags
```

This is the only outward-facing step. Until you push, the upgrade is fully reversible by `git reset --hard <prev-main-sha>`.

---

## Quick-reference cheat sheet

```bash
# Phase 0 — cut integration branch
cd /mnt/sda/xdzheng/lib/MinerU
git checkout main && git pull --ff-only
git fetch upstream --tags --prune
git tag -l 'mineru-*-released' | sort -V | tail -5     # pick X.Y.Z
git checkout -b X.Y.Z-integration main

# Phase 1 — merge upstream
git merge mineru-X.Y.Z-released
# resolve conflicts, preserving REF_TEXT (pipeline mkcontent) and LIST elif (vlm mkcontent)
python3 update_version.py
git add mineru/version.py && git commit -m "chore: bump version.py to X.Y.Z" || true

# Phase 2 — deploy
cd /mnt/sda/xdzheng/lib
# only if Dockerfile/pyproject changed:
docker compose -f compose.yml --profile api build --no-cache
docker compose -f compose.yml --profile api up -d --force-recreate
# if model versions bumped:
docker exec mineru-api ls /root/.cache/huggingface/hub/models--opendatalab--MinerU2.5-Pro-2604-1.2B/snapshots/
# → paste into MinerU/mineru.json then re-recreate
until curl -sf -m 3 http://localhost:8010/health >/dev/null; do sleep 2; done

# Phase 3 — verify
cd /mnt/sda/xdzheng/lib/MinerU
bash tests/regression/run.sh --save-artifacts tests/regression/_artifacts

# Phase 4 — promote
git checkout main
git merge --no-ff X.Y.Z-integration -m "Integrate upstream X.Y.Z"
python3 scripts/bump-fork.py --reset   # or no --reset if same upstream version
git add mineru/fork_version.py fork-version.txt
git commit -m "chore: bump to fork-X.Y.Z-1"
git tag -a fork-X.Y.Z-1 -m "Fork release 1 on upstream X.Y.Z"
git branch -d X.Y.Z-integration
git push origin main fork-X.Y.Z-1
```

## Companion flow — fork-only changes (not upstream-related)

For bug fixes, new features, or other fork-internal work that doesn't involve pulling upstream:

```bash
git checkout -b fork/<topic> main          # branch off main, not main directly
# ... make changes ...
bash tests/regression/run.sh               # always green before merge
git checkout main && git merge --no-ff fork/<topic>
python3 scripts/bump-fork.py               # increment, no --reset (same upstream)
git add mineru/fork_version.py fork-version.txt
git commit -m "chore: bump to fork-<current>-N+1"
git tag -a fork-<current>-N+1 -m "..."
git branch -d fork/<topic>
git push origin main fork-<current>-N+1
```

## Notes for the assistant

- The two local fixes (REF_TEXT in pipeline, LIST in vlm) are load-bearing. The regression suite catches their loss, but only **if you remember to run phase 3**. Never skip phase 3.
- `docker compose --force-recreate` does **not** rebuild. Normal workflow when only `.py` changes: skip `build`, just `--force-recreate`.
- `/mnt/sda/xdzheng/lib/compose.yml` is the deployed compose; the in-repo `MinerU/docker/compose.yaml` is upstream's example only.
- `main` is the long-lived ship branch (renamed from `3.1.5-dev` on 2026-05-13). All upgrades flow through short-lived `<X.Y.Z>-integration` branches. Older dead branches are reachable via `archive/*` tags (`archive/2.7-dev`, `archive/3.0.9`, `archive/3.0.9-dev`, `archive/3.1.5-dev`, `archive/master`).
- `git status` at session start may show untracked `_artifacts/` under `tests/regression/` (regression-suite output, `.gitignore`'d at the zip/log level but the dir itself is untracked) — never commit. `demo/misumi/` is tracked business data; check before adding new samples there.
- When in doubt about which iterator drifted, the truth source is [mineru/utils/draw_bbox.py:226-248](../../mineru/utils/draw_bbox.py) — that defines what number appears on layout.pdf. Everything else (content_list IDs, regression script) must mirror that traversal.
- Fork version is **never** in `/health`. To read what's deployed: `docker exec mineru-api cat /app/fork-version.txt` or `git describe --tags --match 'fork-*'` at the commit.
