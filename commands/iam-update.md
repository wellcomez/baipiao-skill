---
description: "Check for and apply updates to the installed iam protocol skill (FR38/D38). Read-only check first, report the version diff, apply only after the user confirms. Use when the user asks to check for updates, upgrade, or update the iam skill."
argument-hint: "[--check | --apply]"
---

Update the installed iam skill to the latest published version. **The deterministic work belongs to the tool; you only orchestrate check → report → confirm → apply.** Never edit the protocol files by hand.

`U` = the unit holding both `iam/` and `tools/collab.py`, located exactly as `SKILL.md` directs
(a copy-install carries its `<unit>` path on the file's first blockquote) — the installed protocol unit. `T` = `python3 U/tools/update.py`.

## Steps

1. **Read-only check (always do this first):**
   `T --check --json`
   It reports `mode` (`git` or `gh-skill`), `current_version`, `latest_version`,
   `current_sha` / `latest_sha`, `update_available`, and `dirty`. It writes nothing —
   even with local files present it only reads the remote via `ls-remote`.

2. **Report to the user before changing anything.** State the current version, the
   latest available version, the mechanism in use (`git pull` vs `gh skill update`), and:
   - `update_available: false` → tell them it is already up to date and **stop**;
   - `update_available: true` → show the diff and ask for an explicit go-ahead.
     If `dirty: true`, warn that local protocol edits exist and the tool will refuse
     to apply until they are resolved; do not discard them yourself.

3. **Apply only after the user confirms:**
   `T --apply --json`
   The tool fetches and fast-forwards (`--ff-only`, so divergent local history is
   refused), then refreshes the copied user-level slash commands from the updated unit.
   It never force-resets, stashes or cleans. A non-zero exit with an `error` field means
   it refused — relay the error verbatim; do not work around it by editing files.

4. **Verify:** run `T --check --json` again — `update_available` must now be `false`.
   Run `python3 U/tools/collab.py --selftest` (expect all passed).

5. **Final report:** versions before/after, mechanism used, whether slash commands were
   refreshed, and any files the tool skipped (foreign/unmanaged). If nothing was
   updated, say so plainly.

## Boundaries
- `--check` is read-only; never claim an update happened without running `--apply`.
- Do not ask the user for a version number or guess a tag — the tool reads the remote.
- Pin usage: a skill installed with `--pin` may be skipped by `gh skill update`; report that
  rather than unpinning on the user's behalf.
- Updating the protocol unit is separate from project ledgers (`.iamdb/`) and project
  deployment (`deploy.py`); do not touch either here.
<!-- managed by tools/install.py -->
