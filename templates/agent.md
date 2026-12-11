# Agent-file template (protocol v0.2)

> Copy to `<collab-root>/agents/<ID>.md`; **the ID's owner** writes it via
> `--whoami <ID> --register` using their own tool. Nobody else may register or rewrite it.
> The lead only touches it for "release" (after archive / cancel, set `Current-Task` to `none`) and
> for "dispatch-right handover", always leaving a signed event.
> This file is **write-only**: agents do not read it on startup; the lead tracks work via `--status`.

```
# <ID> (<role>)

Role=<role>｜ID=<ID>｜Duty=Standby｜Workspace=<repo / dir / branch / dev port>｜Binding=<tool·model·session>｜Dispatch-Right=None｜Current-Task=none｜Task-File=-｜Prereq=Ready｜Close-Command=<command>

## Events

| Date | Entry | Sign |
|---|---|---|
| <YYYY-MM-DD> | <event> | Implementer / Verifier:<ID> |
```

Field rules (names and order are fixed; the tool parses by them):

- `Duty`: `Active | Standby`
- `Dispatch-Right`: `Holder | None` — **exactly one `Holder` per collab root** (checker asserts;
  more than one = red, zero = hint only)
- `Current-Task`: task id or `none` (cache pointer; authoritative binding lives in the task book's
  `Executor-ID` / `Verifier-ID`)
- `Task-File`: path relative to the project root, or `-`
- `Prereq`: `Ready | Not-Ready`
- `Close-Command`: auto-filled by the tool with the available implementation (`sh … / python3 …`)

The `## Events` table is append-only; **every row must be signed**
(SIGN declaration `agents/*.md#Events=rows-all`).
