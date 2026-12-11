# Task book template (protocol v0.2)

> Copy to `<collab-root>/tasks/<task-id>/task.md` and fill every field.
> **Do not rename the header keys** (the checker reads them by name); the body is free-form.
> Every task must exist as a task-book file — **a verbal dispatch is not a dispatch**.
> Status lives only here (single source of truth); tables such as "dispatch log" or "blocker intake"
> are gone — events go into the task's `log.md`.

```
Task-ID:     T-<date>-<seq>
Title:       <one line>
Executor-ID: <ID from the roster; "none" while drafting>
Role:        <role name from ROLES.md>
Verifier-ID: <ID from the roster, or "user"; "none" while drafting>
Workspace:   <repo / dir / branch / dev port>
Depends-On:  <task-id list, or "none">
Due:         <ISO time, or "none">
Status:      Pending
Protocol-Version: 0.2
```

> If Role = Ops / Deployment, three more header lines are required (missing any one = red):
> `Release-Env: <env>` / `Release-Window: <ISO range>` / `Rollback: <command or steps>`
>
> Status values: `Pending | Dispatched | In Progress | Awaiting Review | Done | Blocked | Cancelled`.
> **Status exists only in the task-book header**; change it via `--dispatch` / `--state` / `--accept`,
> each of which appends a signed row to the task's `log.md`.
> Signature requirements are global constants (see the SIGN declarations in `.iamdb/collab-files.txt`),
> not part of the header.

---

## Goal

<What this must achieve: one line + a decidable done-state>

## Scope

- In scope: <files / dirs>
- Out of scope: <explicit exclusions>

## Red Lines

- <what must not be done; conflicts with the protocol's hard rules are resolved by the protocol text,
  except the signature block>

## Required Reading

- <path relative to the project root; the checker asserts these files exist>

## Source (optional, for back-filling pointers)

Source: <source doc path>#<entry / section> (snapshot at authoring time; the live state wins)

> When this line is present, after the task is `Done` / `Cancelled` the dispatcher back-fills the
> task-id pointer into the source table (`✅ Done T-…` / `Cancelled T-…`). Back-filling is not a
> criterion and the checker ignores it; if the source table and the ledger disagree, the task book wins.

## Acceptance Commands

```
<executable command; mechanical acceptance goes here>
```

> These commands are run **once by the verifier**. The executor does **not** rerun them; it only runs a
> local smoke check of the touched path. Only a `fail` sends the task back for a targeted second check.

## Acceptance Form

Pick one:

- **Mechanical**: the acceptance command above + pass criteria (exit code 0 / metric threshold).
- **Checklist** (design / docs / product / review work): item-by-item checks + evidence requirements;
  the verifier ticks each item and signs. **No evidence-free verdicts like "looks fine".** The
  executor's own checks are context for the verifier, never a pre-signed item.

## Handover Notes

<Pitfalls and open items for the next owner / verifier; before any interruption, leave
"done part / not-done part / next step" in the task's `log.md`>
