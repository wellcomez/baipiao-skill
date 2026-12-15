# Collaboration protocol (v0.2)

> The single copy of the mechanism text. **Executors / verifiers do not read this file**: their
> constraints are injected by `tools/collab.py --whoami` (identity / task / red lines / required
> reading / acceptance commands / acceptance form / steps / hard-rule summary) plus the task book and
> the project manifest. This file is for dispatchers (leads), protocol maintainers and humans. The
> project-side root `AGENTS.md` only holds a pointer line, never a copy of this text.

## 1 Hard rules (violation = rework)

1. **No task book, no dispatch**: `tasks/<task-id>/task.md` must exist; verbal instructions cannot
   start work.
2. **Self-discovery by ID**: before starting, run `--whoami <ID> [--register]`; its output is the
   constraint — follow it item by item. Self-registration means writing **the ID given to you** into
   `agents/<ID>.md`, not inventing an ID.
   When there is no task, do not wait for a human ping: poll your tasks with
   `--wait <ID> [--interval 30] [--timeout 1800]`; on return read the task book (exit 0). When the
   timeout expires with no task (exit 3), re-arm the wait. If the host has no background-task
   capability, run `--wait <ID> --timeout 0` once on every incoming message.
   Wait in the **current window's** background; no dedicated sub-agent is needed. Closing the window
   stops the wait; reopening re-arms it (tasks are never lost from the ledger).
   Waiting is **optional**: the start command may say `wait` / `nowait` (default `wait`); `nowait`
   means reply standby only — no background wait, no invented tasks.
3. **No jumping ahead on unmet prerequisites**: mark `Blocked`, report it and inform the dispatcher.
4. **Only a signature is a milestone**: every write is done by the tool and carries
   `Implementer / Verifier:<ID>`; sites are the manifest's `SIGN:` entries.
   **A sign-off must list artifacts and checks**: closing / acceptance reports must list what this
   session produced (new or modified file paths), what was run (commands / cases, execution time,
   results) and leftovers — never just "done".
   **Verification is centralized**: the executor stops at a local smoke check of the touched path and
   does **not** run the acceptance form; the verifier runs the acceptance form **once** per submission;
   only a `fail` sends the task back, and only then does the executor do a second, targeted check
   before resubmitting.
5. **Red blocks**: never report done while `--check` is red; hints do not block.
6. **No self-verification, no signing for others, no editing the checker or project manifest**;
   `Done` can only be pushed by the verifier via `--accept`. The acceptance form has exactly one
   runner (the verifier) — executors must not duplicate those cases.
7. **Records are write-only**: logs / acceptance / agent files are written via commands, never read in
   full; do not touch unrelated agent files or decision books.
8. **The task book is the sole authority**: `brief.md` is background only — no criteria, and it must
   not be used to widen scope.
9. **Do not change the task book's IDs / role / prerequisites / verifier ID**; changing scope means
   editing the task book and getting it approved again.

## 2 Conflict resolution

**Live user instruction > these hard rules > task-book red lines.** A task-book "do not modify docs
of type X" excludes the signature block. If two rules conflict and neither can decide, **stop and ask
the user**; do not unilaterally pick the "safer" answer.

## 3 State machine and write paths

`Pending → Dispatched → In Progress → Awaiting Review → Done`; at any point `Blocked` / `Cancelled`.
Transitions are driven only by signed events.

| Transition | Command (what gets written) |
|---|---|
| Draft | `/iam-gm`: `tasks/<id>/task.md` + `brief.md`; append `Note` to `log.md` |
| Pending → Dispatched | `--dispatch <id> --to <ID> --verify <ID>`: header fields + status + log |
| First start | `--whoami <ID> --register`: `agents/<ID>.md` machine line + event |
| Dispatched → In Progress | `--state <id> "In Progress" --by <ID>`: status + log |
| In Progress → Awaiting Review | `--state <id> "Awaiting Review" --by <ID>`: status + log |
| Awaiting Review → Done | `--accept <id> --by <verifier> --verdict pass --evidence …`: acceptance + status + log |
| Awaiting Review → In Progress | `--accept … --verdict fail`: acceptance + status + log |
| Any → Blocked / Cancelled | `--state <id> Blocked\|Cancelled --by <ID> --note …` |
| Close-out archive | `--archive <id>` (lead): log note + move the whole dir into `archive/<YYYY-MM>/` |
| Dispatch-right handover | `--handover --from <A> --to <B>`: both agent files + `decisions/<user>.md` |

## 4 Roles and IDs

Role cards live in `ROLES.md`; IDs follow `ROLES.md` § ID naming — `<role-prefix>-<identifier>`
(`dev-yihao` / `dev-01` / `GM-wang` …; a bare number is a legal identifier). One window, one ID —
parallel windows get mixed up when two of them share the same ID;
**never reuse or renumber**, keep IDs decoupled from tools / models; IDs are assigned by the user or
dispatcher — workers must not self-assign.
**Dispatch right is unique**: exactly one `agents/*.md` has `Dispatch-Right=Holder`; the dispatcher
does not take work and does not self-verify.

## 5 The dispatcher's (lead's) five stages

The lead **does not execute**: reads business code only, writes collaboration files only (task book /
brief / acceptance; logs and agent files are written by the tool).

| Stage | Do | Done when |
|---|---|---|
| Define | Accept the intent, allocate a task ID, draft the task book | draft on disk (`Pending`) |
| Flesh out | Read code / docs, discuss with humans, make the task book concrete | concrete and approved by a human |
| Dispatch | Pick executor / verifier, `--dispatch`, run `--check` | status `Dispatched` and check green |
| Track | Watch `--status`; handle blockers / returns / scope changes / cancels | reaches `Done` / `Cancelled` |
| Verify | Ensure the designated verifier runs the acceptance form **once** and records the verdict | pass → `Done` signed by the verifier; fail → returned for a second, targeted check |

- **Dispatch context (brief) is the lever for hand-off quality**: why / key documents / project-decision
  index / suggested order / known pitfalls; explains only, no criteria; recompute the fingerprint when
  the task book changes. A missing brief does not block; the checker only hints.
- **Default role for plan documents**: when a human hands over a plan / todo list, you are the analyst /
  manager of that document (split, create tasks, assign), not an item-by-item executor; only an explicit
  "do it yourself" means execute.
- **Source back-fill**: the source table is not a criterion; only the dispatcher touches it, only to add
  task-ID pointers — no edits to entries, no additions or deletions; omissions never block and the
  checker ignores them.

## 6 Commands (agent-internal tools, not a human interface)

`python3 <protocol-unit>/tools/collab.py <mode>` (works without sh; a sh twin must match args / output /
exit codes):

`--init` | `--whoami` | `--wait` | `--log` | `--state` | `--dispatch` | `--accept` | `--archive` |
`--handover` | `--status` | `--check` | `--selftest` (fixture self-test; must be all green after any
checker change).

Humans speak plain language: task IDs, IDs and paths are parsed and written by the agent; unique IDs are
allocated by the agent by scanning and echoed back — humans only quote them when ambiguous.

## 7 Sites and prohibitions

Task book `templates/task.md` | brief `templates/brief.md` | agent file `templates/agent.md` |
decision book `templates/decisions.md` | acceptance `templates/acceptance.md` | manifest
`templates/collab-files.txt` | roles `ROLES.md` | executor guide `iam/SKILL.md` | clauses
`docs/需求.md` | design `docs/冷启动流程设计.md`.

- Copy ban: no `agents/` / `tasks/` directories, and no same-named collaboration files, outside the
  collab root.
- Protocol version: manifest `PROTOCOL_VERSION`, task-book `Protocol-Version` and `VERSION` must agree.
