# User decision-book template (protocol v0.2)

> Copy to `<collab-root>/decisions/<user>.md`. **One file per user**, named after the cold-start
> `--authorizer <name>`. The three tables are append-only and **every row must be signed**.
> Agents generally do not read it; read on demand for attestation or authorization checks.

---

## Authorizations

| Date | Item | Authorizer | Effective | Sign |
|---|---|---|---|---|
| <YYYY-MM-DD> | <what was authorized> | <user> | <YYYY-MM-DD> | Implementer / Verifier:<recorder ID> |

## Handover

| Date | From | To | Authorizer | Note | Sign |
|---|---|---|---|---|---|
| <YYYY-MM-DD> | <old ID> | <new ID> | <user> | <why the switch> | Implementer / Verifier:<recorder ID> |

## Pending Attestation

| Item | Decider | Time | Basis | Status | Sign |
|---|---|---|---|---|---|
| <item the lead acted on> | <user> | <YYYY-MM-DD> | <source> | Pending / Attested / Rejected | Implementer / Verifier:<recorder ID> |
