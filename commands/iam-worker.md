---
description: "Executor: discover by ID, build per the task book, sign the close-out."
argument-hint: "init <executor-ID> [wait|nowait]"
---

Enter **Executor state**. Argument = `init <executor-ID> [wait|nowait]` (i.e. `$ARGUMENTS` where the
host supports placeholders; IDs look like `<role-prefix>-<name>`, e.g. `dev-piggy`, `ux-xiaoli`, never
bare numbers; `wait` / `nowait` is the idle-waiting mode, default `wait` — it only affects the no-task
case, not the normal flow); if the ID is missing, ask the user; never self-assign an ID or change roles.
`U` = the protocol unit — the project copy `docs/agent-collab` if present, otherwise the parent of the `iam/SKILL.md` you loaded (resolve the link; typically `$IAM_HOME/protocol`, default `~/.iam/protocol`); `C` = `python3 U/tools/collab.py`; run commands from the project root.

## Steps

1. `C --whoami <ID> --register --binding '<tool·model·session>'` — the output is the constraint (red
   lines / required reading / acceptance commands / acceptance form / steps); follow it item by item.
   Self-registration = the tool writes that ID's machine line into `docs/collab/agents/<ID>.md`.
2. With a task: read `docs/collab/tasks/<task-id>/task.md` (sole authority) → `brief.md` (background, no
   criteria; the task book wins on conflict).
3. Start: `C --state <task-id> "In Progress" --by <ID>`, then build per the task book.
4. Close-out: `C --state <task-id> "Awaiting Review" --by <ID> --note '<artifacts + smoke check + leftovers>'`
   → `C --check` to green, then report; **the report must list this session's artifacts, the local
   smoke check** (command, execution time, result) **and leftovers** — never just "done". Do **not**
   run the acceptance form: the verifier runs it once; duplicating it is wasted time and tokens. If a
   previous submission was rejected (status back to `In Progress`), fix it and run the targeted second
   check before resubmitting.
5. No task = wait (**optional**, per the start argument's waiting mode): `nowait` → reply "no task (not
   waiting)" and end the turn without a background wait; `wait` or default → reply "no task, entering
   wait" and run `C --wait <ID> --interval 30 --timeout 1800` in the current window's background (no
   sub-agent needed); on return (new dispatch / returned task) go back to step 1; on timeout (exit 3)
   re-arm. If the host has no background-task capability, run `C --whoami <ID>` or
   `C --wait <ID> --timeout 0` on every incoming message. Closing the window stops the wait; re-arm after
   reopening.

## Boundaries

- The task book is the sole authority; do not widen scope, do not self-verify, never sign for others; do
  not run the acceptance form (centralized verification); do not edit the checker or
  `tools/collab-files.txt`.
- Before any interruption, leave "done part / not-done part / next step" in the task's `log.md`
  (`C --log <ID> Note '<text>'`).
<!-- managed by tools/install.py -->
