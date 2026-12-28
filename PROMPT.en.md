Make this project capable of iam multi-agent collaboration. Decide the technical details yourself —
do not ask me about them. But there is one thing you must ask me first: **which Agents should this
project support** (see step 1).

**Step 1 · Ask about scope first: which Agents to support (this is a requirement decision — make me choose, do not decide for me)**:
Before doing anything, show me the candidate list below and let me check boxes. Candidates that can
get a native skill symlink are:
- Claude Code, WorkBuddy, Gemini CLI, OpenCode, generic `.agents/` convention, Zcode;
- **Support all** (checking this means all of the above).

Offer a separate unchecked option alongside host selection: “Also deploy Agent Comm for peer chat and file transfer.” All hosts only selects hosts. Honor existing choices. Only when selected, append `--with-agent-comm` to step 2 with the same scope. For older IAM versions use tools/deploy.py from https://github.com/wellcomez/agent-comm with the same --target, --only and --no-pointer.
After successful installation, add one separate hint outside the IAM block in step 3 to load ~/.agent-comm/client/SKILL.md if installed. Run `python3 ~/.agent-comm/client/tools/doctor.py`. Configure only explicitly supplied trusted addresses with configure.py there. Report missing settings and leave registration to each session. Continue IAM even if chat fails.

CodeBuddy, Qoder, GitHub Copilot and Cursor need no extra directories or file references — as long
as the project root has `AGENTS.md`, they can use it. Do not create `.codebuddy/`, `.qoder/`,
`.github/` or `.cursor/` directories for them, and do not write any `iam-*` command files.

**Hard rule: you are always on the list.** Work out which Agent you are currently running in,
check that item by default, and do not let me uncheck it — I am using this capability through you,
so it must work. I choose the rest; anything I did not choose, leave untouched.

**Scope discipline**: create the minimum directories and links only for "you + what I selected"
among the symlink-capable Agents. For unselected Agents, do not touch anything even if their
config directory already exists; do not invent directories and files nobody uses.

**What iam is**: a public multi-agent collaboration protocol, source at
`https://github.com/wellcomez/baipiao-skill` (public repo — fetch and read it yourself). It lets
any Agent that later opens this project discover one shared convention: what roles exist, how to
define / dispatch / execute / verify / query tasks, and where the criteria come from — instead of
every Agent inventing its own.

**What the protocol source is and how to get it (critical — don't get this wrong)**: the protocol
source is the installed iam skill itself on this machine. There is only one canonical copy, at
`~/.iam/protocol/` (installed by `gh skill install wellcomez/baipiao-skill` or the bundled
`tools/install.py`). Proceed in this order:
- If you already have the iam skill loaded: resolve the `iam/SKILL.md` you read (usually a
  symlink). Whatever it really points at is the protocol source — use that.
- Otherwise, if `~/.iam/protocol/` exists and contains `tools/collab.py` and `iam/SKILL.md`: use it.
- If neither, **clone from Git first**:
  `git clone https://github.com/wellcomez/baipiao-skill.git ~/.iam/protocol`
  (or `gh repo clone wellcomez/baipiao-skill ~/.iam/protocol` if `gh` is available). **Install it at
  `~/.iam/protocol/`**: not inside the current project, not in a temp directory — this copy must
  live there long term and all links must point to it.
- Only if neither git nor gh is available, fall back to any other way of putting the repository
  content at `~/.iam/protocol/`.
- **Never** treat a random local directory containing `tools/deploy.py` as the protocol source —
  it may be a stale copy. **Never** copy the protocol into the current project: only symlinks and
  the `.iamdb/` ledger belong there.
- Once you have it, confirm `tools/deploy.py` and `iam/SKILL.md` are present before continuing.

**Step 2 · Hand the deterministic work to the tool (especially creating links)**: using the
`tools/deploy.py` in the protocol source you determined, run this command against the current
project (replace the angle-bracket placeholders with real values):

```
python3 <protocol-source>/tools/deploy.py --target <project-root> --only <keys> --no-pointer --no-verify
```

- `<keys>` = the host keys selected in step 1, comma-separated: `shared`, `claude`, `workbuddy`,
  `gemini`, `opencode`, `zcode`. If "Support all" was checked, list **all six** — **do not omit
  `--only`**: omitting it only processes host directories that already exist and may create no
  links at all.
- `--no-pointer`: you will write the `AGENTS.md` section yourself (step 3).
- `--no-verify`: the ledger is untouched this round and `--verify` runs a whoami that needs it;
  do the checks yourself in step 4.
- **Do not** add `--no-native`: creating links must be done by the tool; hand-made entries are
  usually copies, not links.

The tool does only three things: write the `AGENTS.md` pointer (you skip this), create **absolute
symlinks pointing at the protocol source's `iam/`** for selected hosts, and write
`.deploy-manifest.json`. It does **not** copy the protocol, create the ledger, write command files
or uninstall anything.

**Do not touch the ledger this round**: the ledger is `.iamdb/collab-files.txt` plus the `.iamdb/`
directory in the project.
- If `.iamdb/collab-files.txt` already exists (even in an old-looking layout): **do nothing**.
  Leave it as is; do not `cp` the old manifest anywhere, re-initialize, hand-edit or migrate its
  layout. Report "ledger already present, left untouched".
- Only if the manifest is genuinely missing and you judge initialization necessary, use the
  protocol's own initializer:

```
python3 <protocol-source>/tools/collab.py --project-root <project-root> --init --coord <dispatcher-ID> --authorizer <authorizer-name>
```

  and **you must ask me first** for the dispatcher ID and the authorizer name — these are identity /
  authorization parameters and **must never be invented**. IDs follow `ROLES.md` § ID naming:
  `<role-prefix>-<identifier>` (e.g. `GM-wang`, `dev-yihao`, `dev-01`) — a number or a name are both
  legal, as long as it is non-empty and has no spaces. The tool refuses to re-initialize a project that
  already has a manifest; do not work around it.
  Ask **once**. If I decline or say "you decide", that is delegated authority: use `GM-lead` as the
  dispatcher ID and the OS user name (sanitized to letters / digits / Chinese) as the authorizer,
  initialize, and state both defaults in the report (changeable later). Asking once is required; a
  second round is a defect — do not stall there re-explaining.
- Wiring a project (AGENTS.md + symlinks) and initializing the ledger are two separate things;
  the former does not require touching the ledger.

**Step 3 (you do it by hand) · write only the project-root `AGENTS.md`**: this needs judgement
and the tool cannot do it.
- If there is no `AGENTS.md`, create one; otherwise read all of it and place the short entry
  section at the **semantically right place** (usually near existing "conventions / workflow /
  rules" sections, not mechanically at the end).
- Wrap what you add in these two HTML-comment markers (write them verbatim; they are invisible
  once rendered and only help a later run locate the block):

```
<!-- iam:deploy:begin (agent-authored) -->
(your entry section)
<!-- iam:deploy:end -->
```

  If the two comment lines go missing while copying this prompt (some viewers strip HTML
  comments), rebuild them from the marker text `iam:deploy:begin (agent-authored)` and
  `iam:deploy:end`, wrapped in `<!--` and `-->`. The author note must be exactly
  `(agent-authored)` — the tool's own block says `(managed by tools/deploy.py)`, and `--status`
  distinguishes the two.
- **Do not create or edit** `CLAUDE.md`, `GEMINI.md`, `.cursorrules`,
  `.github/copilot-instructions.md`, `.windsurfrules`, `.trae/` rules or any other Agent-specific
  instruction file. If such files already exist, leave them unchanged.
- The section must say: the skill entry is `iam/SKILL.md` in the protocol source; its absolute
  path can differ per machine, so resolve it from a skill you have loaded rather than hardcoding
  a machine path. Before any task, run `--whoami` as the protocol directs; criteria come solely
  from its output and must not be invented. Plain language enters each state: "we need X" →
  define, "dispatch it" → dispatch, "you are dev-yihao" → execute, "accept it" → verify,
  "what's the status" → status.
- Preserve the file's existing content and tone; do not paste the whole protocol.

**Step 4 · Link self-check (mandatory — put the results in the report)**: there is only one copy
of the skill on the machine; each selected host's skills dir must contain an **absolute symlink
pointing at the protocol source's `iam/`**, never a copied `iam/` directory. First run:

```
python3 <protocol-source>/tools/deploy.py --target <project-root> --status --json
```

Check four fields for every selected host:
- `"skill"` must be `"symlink"`; `"missing"` → re-run step 2; `"dir"` → it is a COPY, re-run with
  `--force` so the tool replaces it with a link.
- **`"symlink"` alone is not enough**: also require `"target_exists": true` (target exists and
  contains `SKILL.md`), `"on_target": true` (target is this run's protocol source `iam/`) and
  `"target"` equal to `<protocol-source>/iam`. Any mismatch (dangling link, old directory,
  another copy) is a failure: re-run step 2 — the tool automatically re-points a stale link at
  the current source; no `--force` needed.
- Cross-check with `readlink -f <project-root>/<host>/skills/iam`; the output must equal
  `<protocol-source>/iam`.
- Also use plain `readlink <project-root>/<host>/skills/iam` to see the **raw target**: it must
  start with `/`. A `../..` ladder means an older tool wrote a relative link — re-run step 2 and
  it will be rewritten as absolute (same target, no `--force`).
- `find . -maxdepth 4 -type d -name iam -not -path './docs/*'` must print nothing — output means
  a second copy; delete the copy and re-run with `--force`. `find . -maxdepth 4 -type l -name iam`
  must list **every selected entry**. Extra links are fine as long as they are not yours: the
  project may already have an iam link for a host the user did not select, or a stale link pointing
  at an old path. **Do not delete those** — name them in the report instead of failing the check.
- In `--status`, `"agents_md"` must be `"pointer": true` with `"pointer_kind": "agent-authored"`
  (you wrote the block in step 3). `"pointer_kind": "none"` means the markers did not land — go
  back to step 3; this is not a link failure.
- Entry paths: Claude Code `.claude/skills/iam`, WorkBuddy `.workbuddy/skills/iam`, Gemini CLI
  `.gemini/skills/iam`, OpenCode `.config/opencode/skills/iam`, generic `.agents/skills/iam`,
  Zcode `.zcode/skills/iam`. Create only for selected Agents; do not overwrite someone else's
  existing Skill. If a symlink cannot be created, report the failure — never fall back to copying.

Also run `python3 <protocol-source>/tools/collab.py --selftest` locally (expect all passed).
Run `--whoami` only if the ledger exists; this round left it untouched or it never existed — skip
it and do not treat its failure as a deployment failure.

**Boundaries**:
- Preserve the project's existing files, rules and data; do not overwrite or break them.
- You are only installing the "collaboration capability"; do not actually create tasks, dispatch,
  execute or accept work on my behalf.
- Handle the ledger as described above: no hand-edits, no copying the old manifest, no layout
  migration.
- Report anything you could not do truthfully; do not invent results.

**Final report**: which paths you changed and why, **which Agents you ended up supporting
(including yourself)**, **whether each Skill entry is a link or a copy (paste the key
`--status --json` output and each `readlink -f` result)**, **ledger status (already present and
untouched / not initialized / initialized with the ID I supplied)**, and anything left undone.
