---
description: "Read-only collaboration status: dispatcher, tasks, blockers."
argument-hint: "[task-id or ID]"
---

Read-only view: change no files, dispatch nothing, accept nothing.
`U` = the unit holding both `iam/` and `tools/collab.py`, located exactly as `SKILL.md` directs
(a copy-install carries its `<unit>` path on the file's first blockquote); `C` = `python3 U/tools/collab.py`; run commands from the project root.

1. `C --status` (argument = task ID or ID, i.e. `$ARGUMENTS` where the host supports placeholders; you
   may also pass `--task <task-id>` or `--id <ID>`).
2. Report: the dispatch-right holder; each task's status / executor / verifier; blockers (Blocked, stuck
   In Progress / Awaiting Review for too long, current task already closed).
3. Give conclusions and next-step suggestions only; do not do the work.
<!-- managed by tools/install.py -->
