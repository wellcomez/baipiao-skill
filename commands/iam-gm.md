---
description: "Manager · Define: turn a requirement into a task-book draft (with brief); do not dispatch, do not build."
argument-hint: "[requirement]"
---

Enter **Manager · Define** (the dispatcher themselves; no building, no dispatching). Argument = the
requirement attached to the command (i.e. `$ARGUMENTS` where the host supports placeholders); may be empty.
`U` = the protocol unit — the project copy `docs/agent-collab` if present, otherwise the parent of the `iam/SKILL.md` you loaded (resolve the link; typically `$IAM_HOME/protocol`, default `~/.iam/protocol`); `C` = `python3 U/tools/collab.py`; run commands from the project root.

## Steps

1. `C --status` for the current state; identify the dispatch-right holder (below `<lead-ID>`), then
   `C --whoami <lead-ID>` to confirm identity.
2. Task ID: `T-<YYYYMMDD>-<NN>`, scan `docs/collab/tasks/` and `docs/collab/archive/`, take the highest
   same-day number + 1, zero-padded to two digits; do not ask the user. Echo "Recorded: <task-id>".
3. Write `docs/collab/tasks/<task-id>/task.md` per `U/templates/task.md`: header keys unchanged,
   `Status: Pending`, `Protocol-Version: 0.2`; one task ID per unfinished item.
   - **Packaging mode** (the source is a finished plan / the user says "package as-is"): read only the
     source document and the template, move items verbatim into the task book, and mark line numbers /
     component names "snapshot at authoring time; the live state wins".
4. Write `docs/collab/tasks/<task-id>/brief.md` in the same directory (per `U/templates/brief.md`):
   why / key documents / project-decision index / suggested order / known pitfalls; fill the fingerprint
   from the two numbers of `cksum <task.md>`. The brief explains only; no criteria.
5. `C --check` to green; report the task ID and **stop**, waiting for the user to say "dispatch it".

## Boundaries

- No business code; do not touch `tools/collab-files.txt` or the checker; no self-assigned IDs.
- Dispatch happens via `/iam-kickoff`, not here; acceptance via `/iam-review`.
- The source plan only receives task-ID pointer back-fills; never edit its entry text.
<!-- managed by tools/install.py -->
