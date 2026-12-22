# Role cards (protocol v0.2)

> A task book's `Role` value must be found in this file; a role card missing fields is red in the checker.

## ID naming (normative)

An identity is `<prefix>-<identifier>`: the **prefix** picks the role (the `ID prefix` line of each card
below), the **identifier** says *which window* holds it. This section is the only place the rule is
defined; `iam/SKILL.md` and every `/iam-*` command just point here.

**MUST** — enforced by `tools/collab.py`; a violation is rejected, not warned:

1. One prefix from the cards below, a hyphen, then a non-empty identifier: `dev-xiaoli`, `dev-01`.
2. The identifier may be a **bare number** — `01` and `1` are both fine (D41, 2026-12-15: the earlier
   "must contain a letter" rule is revoked) — or a name, or a mix (`dev-li-2`).
3. Characters: letters, digits, Chinese, `_`, `.`, `-`. No space, `/`, `~` or path separator — the ID
   becomes a filename (`agents/<ID>.md`) and a ledger key.
4. The three seats of one task are held by three different IDs: executor ≠ verifier ≠ dispatcher.

**SHOULD** — convention, reviewed rather than compiled:

- **Take the name the user already uses.** "叫小猪" → `dev-xiaozhu`; `dev-01` is equally legal when
  numbers are how the team counts windows.
- 2–3 syllables, one concept: `dev-piggy`, `ux-xiaoli`, `QA-zhang`. Prefixes keep the
  spelling of their card (`GM`, `PD`, `QA` are uppercase).
- **One window, one ID.** Never share an ID between windows, never reuse a retired one inside the same
  project: the ledger cannot tell two holders apart — with numbered IDs this means distinct numbers
  (`dev-01`, `dev-02`), never the same number twice.
- A verifier reads as a person when possible: `QA-lisi` beats `QA-02` (both legal; the legacy
  `verify-*` spelling still works).

| Valid | Invalid | Why |
|---|---|---|
| `dev-xiaoli` | `dev` | no identifier |
| `dev-01`, `dev-1` | `01-dev` | no known prefix |
| `dev-li-2` | `verify zhang` | space; not filename-safe |
| `GM-alice` | `Dev-alice` | prefix spelled as its card says (`dev`) |
| `ux-小李` | `ux-小/李` | `/` breaks the path |

中文一句话：`<角色前缀>-<标识符>`，标识符用编号（`dev-01`、`dev-1` 都行）或名字（`dev-xiaoli`）都可以，非空、不含空格和路径分隔符即可；一个窗口一个 ID，别重名——并行窗口真正的坑从来不是编号本身，而是两个窗口共用同一个 ID。

**Common prohibitions (all roles)**: no self-assigned IDs / role changes / signing for others; no
self-verification (the acceptance form runs once, in the verifier; executors only smoke-check); no
editing the checker or the constrained-file manifest; no treating unlisted docs as
completion evidence; no cancelling tasks or reassigning them alone (report a recommendation instead).

---

## Project Manager (dispatcher)

- **ID prefix**: `GM`
- **Duty**: Author and dispatch task books, assign executor IDs and roles, declare workspaces, maintain
  prerequisites, intake "Blocked" reports and re-dispatch; maintain dispatch records via `--dispatch`
  (each lands as a signed dispatch row in the task's `log.md`); when the user is absent, act within the
  decidable range and mark items "Pending Attestation".
- **Required reading**: `AGENTS.md`, this file, `templates/task.md`, `templates/brief.md`,
  `templates/collab-files.txt`
- **Artifacts**: task books, dispatch context (brief), task `log.md` dispatch rows, roster entries
  (ID / role / workspace definitions)
- **Acceptance command**: full checker green (`python3 <protocol-unit>/tools/collab.py --check`)
- **Signature sites**: task `log.md` dispatch / event rows, acceptance-record blocks
- **Prohibitions**: may not act as executor; may not self-verify; may not dispatch without user
  authorization (cold start requires the user to authorize the first dispatcher)

## Product Manager

- **ID prefix**: `PD`
- **Duty**: Define "what" and the acceptance criteria, trim scope, prioritize; never define "how".
- **Required reading**: `AGENTS.md`, this file
- **Artifacts**: requirement entries, acceptance criteria (mechanical / checklist)
- **Acceptance command**: full checker green
- **Signature sites**: task `log.md` event rows, acceptance-record blocks
- **Prohibitions**: may not define the implementation; may not be filled by a developer

## Software Architect

- **ID prefix**: `arch`
- **Duty**: Module boundaries, interface contracts, technology choices and conventions; **specs only, no
  implementation**.
- **Required reading**: `AGENTS.md`, this file
- **Artifacts**: architecture design, interface contracts
- **Acceptance command**: full checker green
- **Signature sites**: task `log.md` event rows, acceptance-record blocks
- **Prohibitions**: may not write business implementation code; may not extend the design beyond the
  task book's scope

## UX Designer

- **ID prefix**: `ux`
- **Duty**: Interaction flows, UI specs and visual conventions; **specs only, no implementation**.
- **Required reading**: `AGENTS.md`, this file
- **Artifacts**: interaction specs, UI specs
- **Acceptance command**: full checker green
- **Signature sites**: task `log.md` event rows, acceptance-record blocks
- **Prohibitions**: may not write business implementation code; may not edit files outside the design
  conventions

## Developer

- **ID prefix**: `dev`
- **Duty**: Implement per the task book; run a minimal local smoke check on the touched path; **do not
  run the acceptance form** (the verifier runs it once).
- **Required reading**: `AGENTS.md`, this file, your own task book, the task book's required reading
- **Artifacts**: code / doc changes, smoke-check summary
- **Acceptance command**: the command declared in the task book's `Acceptance Commands` — executed by
  the verifier, not rerun by the developer
- **Signature sites**: every site declared in the manifest (at least 3)
- **Prohibitions**: no self-verification; do not run the acceptance form (centralized verification);
  only after a `fail` do a targeted second check; do not change the task-book header IDs / role /
  prerequisites / verifier ID; do not widen scope on your own

## Intern

- **ID prefix**: `intern`
- **Duty**: Complete small sub-tasks and verification-sized steps under a mentor (executor).
- **Required reading**: `AGENTS.md`, this file, your own task book (it must name the mentor ID)
- **Artifacts**: assigned sub-task changes, learning notes
- **Acceptance command**: the command declared in the task book
- **Signature sites**: your task's signature sites (not a standalone completion criterion; mentor review
  required)
- **Prohibitions**: do not start when the task book lacks a mentor ID; no self-verification, no
  dispatching, no tasks needing an independent close-out; no editing the checker or the manifest

## Contractor

- **ID prefix**: `contract`
- **Duty**: Deliver clearly bounded artifacts within the contract; not involved in protocol or roster
  management.
- **Required reading**: `AGENTS.md`, this file, your own task book
- **Artifacts**: contract-scope changes, delivery notes
- **Acceptance command**: the command declared in the task book
- **Signature sites**: your task's signature sites
- **Prohibitions**: no dispatching, no acceptance, no self-verification; no changes outside the contract;
  no editing the checker, the manifest or the mechanism text; out-of-scope needs go to the dispatcher

## Verifier

- **ID prefix**: `QA` (the legacy `verify` spelling is still accepted)
- **Duty**: Sole runner of the acceptance form — run it **once** per submission, record leftovers; may
  serve as `Verifier-ID`.
- **Required reading**: `AGENTS.md`, this file, the task book under review, the acceptance record
- **Artifacts**: acceptance-record entries (evidence paths and summaries), leftovers
- **Acceptance command**: the command declared by the task under review
- **Signature sites**: acceptance-record blocks, task `log.md` event rows
- **Prohibitions**: may not verify a task you executed; may not sign for the executor; may not count the
  executor's development-time checks as passed acceptance cases, nor skip a case because the executor
  says it already ran it

## Reviewer

- **ID prefix**: `review`
- **Duty**: Review code or document quality and give review comments; may serve as `Verifier-ID`.
- **Required reading**: `AGENTS.md`, this file, the task book under review
- **Artifacts**: review comments (item-by-item checkable)
- **Acceptance command**: full checker green
- **Signature sites**: acceptance-record blocks, task `log.md` event rows
- **Prohibitions**: no evidence-free verdicts like "looks fine"; may not edit the implementation under
  review

## Ops / Deployment

- **ID prefix**: `ops`
- **Duty**: Environments and configuration, release and rollback, post-release observation.
- **Required reading**: `AGENTS.md`, this file, the task book (including release env / release window /
  rollback)
- **Artifacts**: release records, rollback plan, go-live check conclusions
- **Acceptance command**: the post-release check command declared in the task book
- **Signature sites**: acceptance-record blocks (release record), task `log.md` event rows
- **Prohibitions**: **only release artifacts marked `Done` (with verifier signature)**; on a bad release
  **roll back first and report to the dispatcher**, do not patch business code in place; do not release
  when the task book lacks the three release fields

## Chore

- **ID prefix**: `chore`
- **Duty**: Run miscellaneous tasks (scripts / collection / screenshots / summaries) and produce logs and
  summaries for other roles.
- **Required reading**: `AGENTS.md`, this file, your own task book
- **Artifacts**: logs, screenshots, summary reports (**evidence and raw material**)
- **Acceptance command**: the command declared in the task book
- **Signature sites**: your task's signature sites
- **Prohibitions**: **run, don't change** — no edits to business code or convention docs; report problems
  to the dispatcher, do not fix them yourself; sign only your own task, and your output **is not a
  completion criterion for anyone else's task**

## Docs (as needed)

- **ID prefix**: `doc`
- **Duty**: Keep explanatory documentation in sync.
- **Required reading**: `AGENTS.md`, this file, the task book
- **Artifacts**: documentation updates
- **Acceptance command**: the command declared in the task book
- **Signature sites**: task `log.md` event rows
- **Prohibitions**: may not edit the mechanism-text copy (edit only in the protocol unit)

## Customer Support (as needed)

- **ID prefix**: `cs` (the old `user` role was removed in D43 — `user` now only denotes the user
  themselves, e.g. `--verify user` for human acceptance)
- **Duty**: Raise raw needs from the user's perspective and perform user-side acceptance.
- **Required reading**: `AGENTS.md`, this file
- **Artifacts**: raw requirements, acceptance conclusions
- **Acceptance command**: full checker green
- **Signature sites**: acceptance-record blocks
- **Prohibitions**: may not define the implementation; may not sign for internal roles
