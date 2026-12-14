---
description: "Manager · Dispatch: record pending task books as dispatched (record only, never edit the body)."
argument-hint: "[executor-ID]"
---

Enter **Manager · Dispatch** (record only). Argument = executor ID (i.e. `$ARGUMENTS` where the host
supports placeholders); may be empty (a task ID may be supplied too).
`U` = the unit holding both `iam/` and `tools/collab.py`, located exactly as `SKILL.md` directs
(a copy-install carries its `<unit>` path on the file's first blockquote); `C` = `python3 U/tools/collab.py`; run commands from the project root.

## Steps

1. `C --status`: determine the task ID (argument / context / the only `Pending` task; ask the user only if
   ambiguous) and the dispatch-right holder `<lead-ID>`.
2. Read `.iamdb/tasks/<task-id>/task.md`; if missing → not a dispatch, go back to `/iam-gm`.
3. Executor ID: naming rule lives in `ROLES.md` § ID naming — internalize it, do not restate it.
   Use the argument if given; if the user hands you a number (`dev-01`, "01"), map it to a name and say
   which one you registered (`01` → `dev-yihao`). If absent, ask the user or name it from the task
   context. It must not equal `<lead-ID>` (the dispatcher does not take work).
4. Verifier ID: same naming rule; default `verify-<name>`; `user` is allowed; must differ from the
   executor and from `<lead-ID>`.
5. `C --dispatch <task-id> --to <executor-ID> --verify <verifier-ID>` (writes status + log; the tool signs;
   a numeric-only ID is rejected here — take the rejection as the spec, not as a glitch).
6. `C --check` to green (red blocks); report task ID / executor / verifier and the next line:
   `/iam-worker init <executor-ID>`.

## Boundaries

- Never edit the task-book body; no building, no acceptance, no self-assigned IDs.
- If the task book lacks "Goal / Scope / Acceptance Commands / Acceptance Form", `--dispatch` refuses →
  go back to `/iam-gm` and make it concrete.
<!-- managed by tools/install.py -->
