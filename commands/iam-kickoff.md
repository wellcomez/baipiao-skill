---
description: "Manager · Dispatch: record pending task books as dispatched (record only, never edit the body)."
argument-hint: "[executor-ID]"
---

Enter **Manager · Dispatch** (record only). Argument = executor ID (i.e. `$ARGUMENTS` where the host
supports placeholders); may be empty (a task ID may be supplied too).
`U` = the protocol unit — the project copy `docs/agent-collab` if present, otherwise the parent of the `iam/SKILL.md` you loaded (resolve the link; typically `$IAM_HOME/protocol`, default `~/.iam/protocol`); `C` = `python3 U/tools/collab.py`; run commands from the project root.

## Steps

1. `C --status`: determine the task ID (argument / context / the only `Pending` task; ask the user only if
   ambiguous) and the dispatch-right holder `<lead-ID>`.
2. Read `docs/collab/tasks/<task-id>/task.md`; if missing → not a dispatch, go back to `/iam-gm`.
3. Executor ID: use the argument if given (format `<role-prefix>-<name>`; names in Chinese / letters,
   e.g. `dev-piggy`, `ux-xiaoli`; **never bare numbers like `dev-01`**, parallel windows get mixed up);
   if absent, ask the user or name it from the task context; it must not equal `<lead-ID>` (the
   dispatcher does not take work).
4. Verifier ID: default `verify-<name>` (names, not numbers); `user` is allowed; must differ from the
   executor and from `<lead-ID>`.
5. `C --dispatch <task-id> --to <executor-ID> --verify <verifier-ID>` (writes status + log; the tool signs).
6. `C --check` to green (red blocks); report task ID / executor / verifier and the next line:
   `/iam-worker init <executor-ID>`.

## Boundaries

- Never edit the task-book body; no building, no acceptance, no self-assigned IDs.
- If the task book lacks "Goal / Scope / Acceptance Commands / Acceptance Form", `--dispatch` refuses →
  go back to `/iam-gm` and make it concrete.
<!-- managed by tools/install.py -->
