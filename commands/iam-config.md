---
description: "Manager · Cleanup: cancel dead tasks, archive closed tasks, hand over the dispatch right."
argument-hint: "[task-id or ID]"
---

Enter **Manager · Cleanup** (no building, no dispatching, no acceptance).
Argument = task ID or ID (i.e. `$ARGUMENTS` where the host supports placeholders); may be empty.
`U` = the protocol unit — the project copy `docs/agent-collab` if present, otherwise the parent of the `iam/SKILL.md` you loaded (resolve the link; typically `$IAM_HOME/protocol`, default `~/.iam/protocol`); `C` = `python3 U/tools/collab.py`; run commands from the project root.

## Steps

1. `C --status`: scan for dead tasks (Blocked / long idle / executor off-duty) and closed-but-unarchived
   tasks.
2. Cancel: `C --state <task-id> Cancelled --by <lead-ID> --note '<reason>'`.
3. Archive closed tasks: `C --archive <task-id>` (Done / Cancelled only).
4. Dispatch-right handover: `C --handover --from <old-ID> --to <new-ID> --user <user> --note '<reason>'`.
5. `C --check` to green.

## Boundaries

- Never edit the executor's code, never self-verify, do not touch the checker or
  `tools/collab-files.txt`; roster entries are maintained by their owners via `--whoami --register`.
<!-- managed by tools/install.py -->
