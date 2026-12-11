---
description: "Project Init — enable iam collaboration in a project that has none: deploy the self-contained protocol unit + ledger, then write the instruction-file entries semantically. Use when the user asks to enable/initialize iam in a project, or when the project has no ledger yet."
---

Enter **Project Init**. This is the one state allowed to create a ledger in a project that has none
(SKILL.md opening step 0). No arguments are needed.

`U` = the protocol unit — the directory containing the `iam/SKILL.md` you loaded (its parent): the
project copy `docs/agent-collab` if present, otherwise the installed skill's parent (e.g.
`$IAM_HOME/protocol`), or a fresh clone of `https://github.com/wellcomez/baipiao-skill.git`.
`P` = target project root (cwd). `D` = `python3 U/tools/deploy.py`.

## Steps

1. Locate `U`: find the `iam/SKILL.md` you loaded; `U` is its parent directory. Confirm
   `U/tools/deploy.py` exists. If not, clone the repo to a temp dir and set `U` to the clone.
   Do not guess a path.

2. Deterministic part — hand it to the tool:
   `D --target P --no-pointer --no-native --verify`
   This copies the protocol into `P/docs/agent-collab/` and creates `P/tools/collab-files.txt` +
   `P/docs/collab/`. Read the output; if a part is `reused`/`unchanged`, keep it — never overwrite
   project data. After this, the project copy `P/docs/agent-collab` becomes the new `U`.

3. Get the site-tailored brief: `D --target P --prompt` (add `--json` for the
   structured `site` snapshot). It lists the instruction files and config dirs already in `P`.

4. Semantic part — YOU do this, not the script. For `AGENTS.md` (create if absent) and every other
   instruction file in the snapshot (`CLAUDE.md`, `GEMINI.md`, `.cursorrules`,
   `.github/copilot-instructions.md`, …): read the whole file first, find the place that fits
   (near existing conventions / workflow rules, not blindly at the end), and insert a concise iam
   section wrapped in `<!-- iam:deploy:begin (agent-authored) --> … <!-- iam:deploy:end -->`.
   The section must say: the protocol is self-contained in `docs/agent-collab/`, the entry is
   `iam/SKILL.md`, run `python3 docs/agent-collab/tools/collab.py --whoami <ID>` before any task,
   criteria come from `--whoami` (never invented), and plain phrases enter states ("we need X" /
   "dispatch it" / "you are dev-01" / "accept it" / "what's the status"). Preserve existing content
   and tone; do not paste the whole protocol.

5. Optional native entries for detected config dirs: add `skills/iam` pointers or `iam-*` command
   files where they fit (sources in `U/commands/`, layouts in `U/tools/deploy.py` `NATIVE`). Skip
   anything you are unsure of.

6. Verify (local smoke only): `python3 docs/agent-collab/tools/collab.py --selftest` (all pass) and
   `--project-root P --whoami GM-01` (exit 0). Re-read each edited file to confirm placement and no
   conflict with existing rules.

7. Report: paths created/modified (with insertion point + reason per instruction file), commands run
   with exit codes, and leftovers. Do NOT create tasks, dispatch, or accept work here.

## Boundaries
- This is the only state allowed to bootstrap a ledger; elsewhere opening step 0 still applies.
- No business code; do not hand-edit `tools/collab-files.txt` or the ledger.
- Criteria only from `--whoami`; do not restate them here.
<!-- managed by tools/install.py -->
