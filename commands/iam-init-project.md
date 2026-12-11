---
description: "Project Init — enable iam collaboration in a project that has none: initialize the ledger with the installed skill's tool, then write the instruction-file entries semantically. Use when the user asks to enable/initialize iam in a project, or when the project has no ledger yet."
---

Enter **Project Init**. This is the one state allowed to create a ledger in a project that has none
(SKILL.md opening step 0). No arguments are needed.

`U` = the parent directory of the `iam/SKILL.md` you loaded (resolve the link) — the protocol runs
from where the skill is installed; the unit is never copied into the project, and no in-project
unit directory is required.
`P` = target project root (cwd). `C` = `python3 U/tools/collab.py --project-root P`.

## Steps

1. Locate `U` (you already know it from loading the skill). Confirm `U/tools/collab.py` exists;
   if it does not, the skill copy is incomplete — stop and tell the user. Do not guess a path.

2. Deterministic part — hand it to the tool:
   `C --init --coord <ID> --authorizer <name>`
   Ask the user for the dispatcher ID (`<role-prefix>-<name>`) and the authorizer name first.
   This writes `P/.iamdb/collab-files.txt`, then `P/.iamdb/` (agents/ tasks/ decisions/ archive/),
   the decision book (`.iamdb/decisions/<authorizer>.md`) and the dispatcher roster entry
   (`.iamdb/agents/<ID>.md`, Dispatch-Right=Holder; roster / decision files are only created when
   missing). The manifest is the gate: if `P/.iamdb/collab-files.txt` already exists, the tool
   refuses (exit 1) — the project is already initialized; stop and report, never re-run or
   hand-edit.

3. Semantic part — YOU do this, not the script. For `AGENTS.md` (create if absent) and every other
   instruction file for the agents the user chose (`CLAUDE.md`, `GEMINI.md`, `.cursorrules`,
   `.github/copilot-instructions.md`, …): read the whole file first, find the place that fits
   (near existing conventions / workflow rules, not blindly at the end), and insert a concise iam
   section wrapped in `<!-- iam:deploy:begin (agent-authored) --> … <!-- iam:deploy:end -->`.
   The section must say: the entry is the installed `iam` skill (`iam/SKILL.md` — each agent
   resolves its own installed copy; do not hardcode a machine-specific path), before any task run
   its `collab.py --whoami <ID>` exactly as the skill directs, criteria come from `--whoami`
   (never invented), and plain phrases enter states ("we need X" / "dispatch it" / "you are
   dev-01" / "accept it" / "what's the status"). Preserve existing content and tone; do not paste
   the whole protocol.

4. Verify (local smoke only): `C --selftest` (all pass) and `C --whoami <coord>` (exit 0).
   Re-read each edited file to confirm placement and no conflict with existing rules.

5. Report: paths created/modified (with insertion point + reason per instruction file), commands run
   with exit codes, and leftovers. Do NOT create tasks, dispatch, or accept work here.

## Boundaries
- This is the only state allowed to bootstrap a ledger; elsewhere opening step 0 still applies.
- No business code; do not hand-edit `.iamdb/collab-files.txt` or the ledger (`.iamdb/`).
- Never copy the protocol unit into the project or any host directory; the skill stays installed
  where it is, and every agent reads it from there.
- Criteria only from `--whoami`; do not restate them here.
<!-- managed by tools/install.py -->
