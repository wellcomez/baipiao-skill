---
name: iam
description: Entry point for the multi-agent collaboration protocol — use when starting work, dispatching, accepting, or checking status; also use it when a human hands over a plan / todo list / design doc with unfinished items and wants others to do them (first act as the document's analyst / manager, not an item-by-item executor). Criteria are not in this file; they are injected by tools/collab.py --whoami.
license: Apache-2.0
---

# Multi-agent collaboration protocol (entry pointer · v0.2)

This file only **puts the agent into the right state**; it contains no criteria.
**Do not read the mechanism text in full.**

**Locate `<unit>` once — never search for it.** `<unit>` is the directory holding **both** `iam/` and
`tools/collab.py`. In order:

1. If the first blockquote line here starts with `> **Installed copy**:`, it names the real `<unit>`
   path — use it verbatim (a copy-installed host has no link to resolve).
2. Otherwise it is a link-install; resolve it in one step:
   `python3 -c "import os,sys;print(os.path.dirname(os.path.dirname(os.path.realpath(sys.argv[1]))))" <this file>`
   (the realpath lands in `<unit>/iam/SKILL.md`, so two `dirname`s give `<unit>`).
3. Only if `<unit>/tools/collab.py` is still missing: check `$IAM_HOME`, then `~/.iam/protocol` — **one**
   bounded check each. If neither has it, stop and tell the user the install is incomplete.

**Never** run a repo-wide or `$HOME`-wide `find` to locate `collab.py`; that is a broken premise, not a
missing file.

## Opening (any role)

0. **Gate — run once per project, then keep the answer.** Do not re-run the gate on every message and
   do not probe the filesystem to guess which project you are in.
   - No `.iamdb/collab-files.txt` above the cwd → the protocol is not enabled here. **Stop**; do not
     create a ledger **except** when the user asks to enable/initialize iam in this project: that is
     the **Project Init** state (`/iam-init-project`), the one state allowed to bootstrap a project
     (initialize the ledger with the installed skill's tool, then write instruction-file entries).
     After init, resume normal start.
   - Exit 2 / `Project root not found`, or the root is not writable / not the project you were asked to
     work on (the session may have opened in `$HOME`): **ask the user once** for the project root, then
     pass `--project-root <path>` on every later command for the rest of the session. One question, then
     stick to the answer — do not repeat a check-and-explain loop per message.
1. `python3 <unit>/tools/collab.py --whoami <ID> [--register]`
   — `<ID>` = `<role-prefix>-<identifier>`, naming rules in `ROLES.md` § ID naming (the identifier may
   be a bare number — `01` and `1` are both fine — or a name; non-empty and filename-safe). Prefixes
   are **case-insensitive** (`gm-main` is accepted as `GM-main`); spell them as shown in `ROLES.md`;
   the output is the constraint: identity / task / red lines / required reading / acceptance commands /
   acceptance form / steps / hard-rule summary.
   Your ID comes from the user or the dispatcher — **never invented**. If neither has named you, run
   `--status` **once** and take the executor ID of a task still in `Dispatched`; if that is ambiguous,
   ask the user in one line ("which ID am I?"). Never enumerate `.iamdb/` by hand to guess a seat.
   On the first successful identity check in each session, **every role** runs the
   default chat setup below before branching to work or wait, even with no assigned task.
2. With a task: read `tasks/<id>/task.md` (sole authority) → `brief.md` (background, no criteria).
3. No task = wait: re-run `--whoami` on every incoming message; never invent tasks; a closed task also
   counts as waiting. Do not wait for a human ping: when idle run
   `--wait <ID> --interval 30 --timeout 1800` (use a background task if the host supports it; on return
   go back to step 1). Without background support, run `--wait <ID> --timeout 0` once per incoming
   message (exit 3 = no task yet). Wait in the current window's background; no sub-agent needed. Closing
   the window stops the wait; reopening re-arms it. Waiting is **optional**: the start command may say
   `wait` / `nowait` (default `wait`); `nowait` = reply standby only, no background wait.

## Default chat setup and optional file transfer

Chat is on by default where available. No separate enable command is needed.

1. Unless the user or host disabled chat, check the host's skill list for `agent-comm`.
   If absent, continue silently. If present, load it through the host.
2. Use the configured relay, file service, stable local state and authorized identity.
   Pass the confirmed IAM ID via `--agent` on each call when valid and unique, or use
   the host's explicit mapping. Never invent an alias or override a conflicting identity.
3. Automatically run the skill's `subscribe` for your personal inbox only. Default to
   `agent.<ID>.inbox` and `inbox-<ID>` using the communication ID. Reuse the same
   consumer and settings across restarts. Verify the returned subject and consumer
   before treating chat as ready. Skip repeat setup for the same session and identity.
   On missing configuration, conflict or failure, briefly report that chat is unavailable
   and continue IAM. Retry on the next session or when configuration changes.

For authorized requests such as “问一下 dev-02 接口字段名” or “把这份日志发给 qa-01”,
use that skill to find the intended peer within the workgroup, send or reply to messages,
check mail and transfer approved files. Confirm ambiguous recipients before sending.
Follow its subscription, wake and acknowledgement rules. Registration alone authorizes
no outgoing messages or files.

If chat is unavailable, skip it and report any unfulfilled request. Keep IAM dispatch,
notifications and waiting unchanged. Chat never grants authority or changes task state.

## Trigger phrases → state

| The user says | State | Command |
|---|---|---|
| "start a new task / we need X" (开始一个新任务 / 我们要做 X) | Manager: define the task, write the task book | `/iam-gm` |
| "dispatch it / give it to dev-yihao" (派发吧 / 给 dev-yihao 做) | Manager: record only | `/iam-kickoff [executor-ID]` |
| "you are dev-yihao / the work assigned to me" (你是 dev-yihao / 我名下的活) | Executor: start or wait | `/iam-worker init <ID>` |
| "accept it" (验收一下) | Verifier: run commands, sign the verdict | `/iam-review [task-id]` |
| "what's the status" (现在什么情况) | Read-only | `/iam-status` |
| "clean up dead tasks" (清理死任务) | Manager: cancel + release roster entries | `/iam-config [task-id or ID]` |
| "hand the unfinished parts of this plan to someone else" (这份计划表里没做完的，交给别人做) | Manager: split, create tasks, assign; do not build | `/iam-gm` (packaging mode) |
| "enable iam in this project / initialize this project" (在这个项目里启用 iam / 初始化项目) | Project Init: initialize ledger, write instruction-file entries | `/iam-init-project` |
| "check for updates / update the iam skill" (检查更新 / 更新 Skill) | Update: read-only check, report version diff, apply only after the user confirms | `/iam-update` |

Tools without slash commands enter via the phrases above; detailed steps per state live in the
command files shipped in the unit (`<unit>/commands/iam-*.md`, byte-identical across command hosts).
If this host exposes only the skill (no `/iam-*` entries in its `/` menu), trailing arguments route
like a command: `init <ID> [wait|nowait]` **or a bare `<ID>`** (`dev-yihao`) → Executor,
`kickoff [ID]` / `gm` / free text → Manager, `review [task-id]` → Verifier, `status` → read-only,
`config [task-id or ID]` → cleanup, `init-project` → Project Init, `update` → Update.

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
