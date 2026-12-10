# Dispatch context template (protocol v0.2)

> Copy to `<collab-root>/tasks/<task-id>/brief.md`. **This is dispatch context, not the task book**:
> the task book defines the task and is the sole authority (criteria); this file only provides
> background and guidance and **carries no criteria**.
> A missing brief does not block work; the executor still starts from `--whoami` and the task book.
> The checker only flags two things: a stale fingerprint, and criterion words (`MUST / MUST NOT / PROHIBITED`).

```
Task-ID:     T-<date>-<seq>
Task book:   <path to task.md>
Task book fingerprint: cksum=<crc> size=<bytes>
Author:      <dispatcher ID>
```

> Fill `Task book fingerprint` from `cksum <task.md>` (example: `cksum=1234567890 size=4567`).
> Editing the task book changes the fingerprint; the checker **hints** "context may be stale,
> dispatcher should re-check" (never red).

---

## Why this work

<Background and motivation: what happens if we skip it, why now>

## How this code / doc came to be

<Related modules, past pitfalls, decisions already made>

## Key documents (ordered by importance to this task)

<Docs the dispatcher knows are relevant: path + what question it answers / which section to read>

- <path> — <purpose / which section>

## Confirmed project decisions (index only; the sources and task book are authoritative)

<Project-level conventions + sources; do not create new rules here>

- <summary> — source: <doc path §>

## Suggested execution order

1. <step 1>
2. <step 2>

## Known pitfalls

- <easy-to-miss spots; describe only, no criteria>

## Relevant file locations

- <path + one-line description>

---

> **Prohibited**: this file **must not add criteria** — no red lines, acceptance commands, signature
> sites or header fields. When the dispatcher wants to say "you must X / must not Y", that sentence
> belongs in the task book; this file explains, it does not define.
