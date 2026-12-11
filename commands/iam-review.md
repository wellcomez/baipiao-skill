---
description: "Verifier: run acceptance commands, check the acceptance form item by item, sign to completion."
argument-hint: "[task-id]"
---

Enter **Acceptance**. Argument = task ID (i.e. `$ARGUMENTS` where the host supports placeholders); may
be empty (first `C --wait <verifier-ID> --timeout 0` to self-discover tasks awaiting review; exit 3 =
standby — run `C --wait <verifier-ID> --interval 30 --timeout 1800` in the background to wait for work,
do not ping the user).
`U` = the protocol unit — the project copy `docs/agent-collab` if present, otherwise the parent of the `iam/SKILL.md` you loaded (resolve the link; typically `$IAM_HOME/protocol`, default `~/.iam/protocol`); `C` = `python3 U/tools/collab.py`; run commands from the project root.

## Steps

1. `C --status --task <task-id>` to read the verifier ID; `C --whoami <verifier-ID>` to confirm you can
   accept.
2. Run the acceptance form **once** per submission. The executor's close-out notes only tell you where
   the risk is — they are not passed items. Mechanical: run the command, record exit code / metric;
   checklist: collect evidence per item. Do not skip a case because the executor says it already ran it
   (CI logs or immutable artifacts may be cited as evidence for that case).
3. `C --accept <task-id> --by <verifier-ID> --verdict pass|fail --evidence '<command + result per item; failed / doubtful items>' [--leftover '<leftovers>']`
   (the tool writes the acceptance record, changes status and signs).
4. `C --check` to green; report the verdict + evidence + paths of accepted artifacts; on pass, remind the
   lead to run `--archive <task-id>`; on fail, the executor performs the second, targeted check and
   resubmits — re-run the failed items plus the regression surface, not the whole form by rote.

## Boundaries

- No self-verification (verifier ≠ executor), never edit the executor's code, do not touch the checker or
  `tools/collab-files.txt`.
- The executor's self-checks never substitute for running the form; a verdict without reproducible
  evidence ("looks fine") is not a verdict; on fail, state what is missing and return to `In Progress`.
<!-- managed by tools/install.py -->
