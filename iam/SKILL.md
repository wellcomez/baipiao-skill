---
name: iam
description: Entry point for the multi-agent collaboration protocol — use when starting work, dispatching, accepting, or checking status; also use it when a human hands over a plan / todo list / design doc with unfinished items and wants others to do them (first act as the document's analyst / manager, not an item-by-item executor). Criteria are not in this file; they are injected by tools/collab.py --whoami.
license: Apache-2.0
---

# Multi-agent collaboration protocol (entry pointer · v0.2)

This file only **puts the agent into the right state**; it contains no criteria.
**Do not read the mechanism text in full.** `<unit>` = the parent directory of this `iam/SKILL.md`
(resolve the link) — you already know this path from loading the skill; no fixed location.

## Opening (any role)

0. If the project has no `.iamdb/collab-files.txt`, the protocol is not enabled here — stop; do not
   create a ledger **except** when the user asks to enable/initialize iam in this project: that is
   the **Project Init** state (`/iam-init-project`), the one state allowed to bootstrap a project
   (initialize the ledger with the installed skill's tool, then write instruction-file entries).
   After init, resume normal start.
1. `python3 <unit>/tools/collab.py --whoami <ID> [--register]`
   — `<ID>` looks like `<role-prefix>-<name>` (e.g. `dev-piggy`, `ux-xiaoli`; never bare numbers);
   the output is the constraint: identity / task / red lines / required reading / acceptance commands /
   acceptance form / steps / hard-rule summary.
2. With a task: read `tasks/<id>/task.md` (sole authority) → `brief.md` (background, no criteria).
3. No task = wait: re-run `--whoami` on every incoming message; never invent tasks; a closed task also
   counts as waiting. Do not wait for a human ping: when idle run
   `--wait <ID> --interval 30 --timeout 1800` (use a background task if the host supports it; on return
   go back to step 1). Without background support, run `--wait <ID> --timeout 0` once per incoming
   message (exit 3 = no task yet). Wait in the current window's background; no sub-agent needed. Closing
   the window stops the wait; reopening re-arms it. Waiting is **optional**: the start command may say
   `wait` / `nowait` (default `wait`); `nowait` = reply standby only, no background wait.

## Trigger phrases → state

| The user says | State | Command |
|---|---|---|
| "start a new task / we need X" (开始一个新任务 / 我们要做 X) | Manager: define the task, write the task book | `/iam-gm` |
| "dispatch it / give it to dev-01" (派发吧 / 给 dev-01 做) | Manager: record only | `/iam-kickoff [executor-ID]` |
| "you are dev-01 / the work assigned to me" (你是 dev-01 / 我名下的活) | Executor: start or wait | `/iam-worker init <ID>` |
| "accept it" (验收一下) | Verifier: run commands, sign the verdict | `/iam-review [task-id]` |
| "what's the status" (现在什么情况) | Read-only | `/iam-status` |
| "clean up dead tasks" (清理死任务) | Manager: cancel + release roster entries | `/iam-config [task-id or ID]` |
| "hand the unfinished parts of this plan to someone else" (这份计划表里没做完的，交给别人做) | Manager: split, create tasks, assign; do not build | `/iam-gm` (packaging mode) |
| "enable iam in this project / initialize this project" (在这个项目里启用 iam / 初始化项目) | Project Init: initialize ledger, write instruction-file entries | `/iam-init-project` |
| "check for updates / update the iam skill" (检查更新 / 更新 Skill) | Update: read-only check, report version diff, apply only after the user confirms | `/iam-update` |

Tools without slash commands enter via the phrases above; detailed steps per state live in the host
project's command files (byte-identical across the four hosts, e.g. Qoder).

## Persist only through the tool, never by hand

- Executor close-out: `--state <id> "Awaiting Review" --by <self>` after a local smoke check (never the
  acceptance form) → `--check` to green, then report.
- Verifier: run the task book's acceptance commands **once** → `--accept <id> --by <self> --verdict pass|fail --evidence …`.
- Lead: `--dispatch` to dispatch, `--status` to track, `--archive` to archive.
- Every sign-off report (close-out / acceptance / archive) must list artifacts and what was run:
  file paths + commands / cases + execution time + results + leftovers. Verification is centralized —
  the verifier runs the form once; executor checks are context, not reused acceptance evidence. Only a
  `fail` triggers the executor's second, targeted check.

## Hard boundaries (criteria come from the manifest + `--whoami`)

- No task book, no work; no self-verification; red blocks; never sign for others.
- The acceptance form has one runner (the verifier); executors do only a local smoke check.
- Do not edit the checker or the project manifest `.iamdb/collab-files.txt`; records are write-only; no
  self-assigned IDs, no role changes.
- This file must not restate or rewrite criteria; the mechanism text is read-only and never copied.
