# Acceptance-record template (protocol v0.2)

> Copy, or let the tool write, `<collab-root>/tasks/<task-id>/acceptance.md`
> (**one file per task**). Only that task's verifier writes it; the executor never touches it;
> the lead reads the verdict summary from `--status`.
> Every `###` block must contain a signature
> (SIGN declaration `tasks/*/acceptance.md#*=blocks-h3`).

```
# Acceptance · T-<date>-<seq>

### T-<date>-<seq> <title>

- Acceptance form: <Mechanical / Checklist>
- Verdict: <pass / fail>
- Evidence: <command + path + summary; externalize large evidence outside the collab root>
- Leftovers: <none / list>

Implementer / Verifier:<verifier ID>
```

Rules:

- Verdict `pass` → task status moves to `Done` (only the verifier can do this; the checker asserts the
  last `Done` log row is signed by the verifier ID).
- Verdict `fail` → task status returns to `In Progress`, stating what is missing.
  **No evidence-free verdicts like "looks fine".**
- For a re-review, **open a new `###` block**; never edit an old block.
- **Verification is centralized**: the verifier runs the acceptance form **once per submission**. The
  executor's development-time checks are context for locating risk, **not** acceptance evidence — do
  not count them as passed items. Only a `fail` returns the task to `In Progress`; the executor fixes
  it and runs a targeted second check, then resubmits; on resubmission the verifier re-runs the failed
  items plus the regression surface the fix touches.
