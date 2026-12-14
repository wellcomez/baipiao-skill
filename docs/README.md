# Collaboration protocol release unit (v0.2)

A cross-tool, cross-language, cross-repo multi-agent collaboration protocol:
**a task book on disk is the only dispatch, a signature is the only milestone, red blocks**.
The unit is a self-contained tree: **install it once per machine** (recommended — every agent host links
to one canonical copy, projects carry only their ledger), or vendor it into a repository (legacy, for
pinning one project to its own copy).

> There is one copy of the rules: [`AGENTS.md`](./AGENTS.md) (mechanism) | [`ROLES.md`](./ROLES.md)
> (role cards) | [`docs/需求.md`](./docs/需求.md) (all clauses FR / NFR / D).
> This README explains **how to use it** and does not restate the rules. **Executors / verifiers do
> not read AGENTS.md at runtime**: their constraints are injected by `--whoami`.

## Quick start (user level)

```sh
python3 tools/install.py            # ~/.iam/protocol + one link per detected host
python3 tools/install.py --status   # verify: link kind, commands, pointer
```

Restart each agent host once afterwards (skill lists are read at session start). Then, inside any
project: `python3 ~/.iam/protocol/tools/collab.py --init --coord GM-xiaoli --authorizer <name>`.

Why install: it replaces the old model where every project carried its own skill and command copies.
The installer writes nothing into project trees. Details — targets, Windows behavior, `--update` /
`--uninstall`, measured vs documented paths — are in **Install** below; native marketplaces are covered
in **Packaging for native installers**.

## Layout

```
AGENTS.md            mechanism text (single copy): hard rules / conflicts / state machine / IDs / commands / sites
ROLES.md             13 role cards: ID prefix, duty, required reading, artifacts, acceptance command, signature sites, prohibitions
VERSION              protocol version (0.2); a mismatch with manifest / task book reports "needs migration", never red
templates/           task.md task book | brief.md dispatch context | agent.md agent file | decisions.md user decision book
                     acceptance.md acceptance | collab-files.txt constrained-file manifest
tools/collab.py      v2 tool (python3 stdlib, zero deps): init / whoami / log / state / dispatch / accept /
                     archive / handover / status / check / selftest; atomic append + file lock
tools/install.py     user-level installer: canonical copy + per-host symlink / junction / copy + pointer fallback
tools/deploy.py      project-level wiring helper: AGENTS.md pointer + absolute native skill links
tools/update.py      self-update of the user-level copy: read-only --check, confirmed --apply, refresh command files
commands/            eight canonical slash commands (iam-gm / iam-kickoff / iam-worker / iam-review /
                     iam-status / iam-config / iam-init-project / iam-update), installed once at user level
tools/collab-*       v1 tools (check / dispatch / init / board + selftest fixtures): kept during migration, retired after cutover
tools/migrate_en.py  one-time ledger migration to the English schema; dry-run by default, --write applies
iam/SKILL.md         entry pointer (guidance and command wrappers, not authoritative)
docs/需求.md         requirements and all clauses (copy shipped with the unit)
docs/冷启动流程设计.md   end-to-end flow + sequence diagrams + command list; §10 is the v2 storage model and decisions
```

## Install (user level, recommended)

One canonical copy per machine; every project then carries only its ledger. No skill or command files are
copied into project trees.

```sh
python3 tools/install.py --dry-run     # show the plan, write nothing
python3 tools/install.py               # ~/.iam/protocol + one link per detected host
python3 tools/install.py --status      # targets, link kind, commands, pointer
python3 tools/install.py --update      # refresh the copy and replace our links
python3 tools/install.py --uninstall   # remove only what the installer created
```

- Canonical root: `~/.iam/protocol` (`--home` or `IAM_HOME` to override). The source is copied, not linked,
  so updating or deleting the checkout does not break installed hosts.
- The skill is exposed as `<host user skills dir>/iam -> ~/.iam/protocol/iam`:
  POSIX symlink; on Windows a directory junction (`mklink /J`, no admin needed) and a copy as last resort.
  A copy has no link to resolve, so `install.py` stamps the real unit path into the copied
  `SKILL.md` (`> **Installed copy**: <unit> = /abs/path`) — without it an agent would follow
  "resolve the link" into an empty directory and start searching the filesystem for `collab.py`.
- Hosts are only touched when their config directory exists. `--host claude,gemini` narrows the set,
  `--mode copy` forces copies, `--no-commands` skips slash commands.
- Hosts without a skills directory get a marked one-line pointer block in their global instruction file
  (currently Codex: `~/.codex/AGENTS.md`). Foreign files/directories are never overwritten without
  `--force`; `--uninstall` removes only entries recorded in `~/.iam/install.json`.
- Restart each host once after install or update: skill and command lists are read at session start.
- Only the entry pointer (`iam/SKILL.md`) is installed. Rules, red lines and acceptance criteria are
  injected at runtime by `--whoami`, so there is no second copy to keep in sync.
- Qoder has no verified user-level command directory; it reads the shared `~/.agents/skills` entry, so
  use the skill's trigger phrases there instead of `/iam-*`.

**Self-update** (`/iam-update`): to move an installed copy to the latest published version, say "check for
updates" in the agent or run `tools/update.py`. `--check` is read-only (reports current / latest / diff);
`--apply` updates only after you confirm — git clones fast-forward, `gh skill install` uses `gh skill update`,
and the copied `iam-*` command files are refreshed. Skill entries are symlinks, so they follow automatically.
A dirty working tree is refused. See `DEPLOY-README.md` for the full two-step flow.

`<source-root>` below is the user-level install root (the `~` in older docs).

| Host | User-level target | Commands | Evidence |
|---|---|---|---|
| shared `.agents` root | `<source-root>/.agents/skills/iam` | – | measured (read by Qoder / Codex-compatible hosts) |
| Claude Code | `<source-root>/.claude/skills/iam` | `<source-root>/.claude/commands/iam-*.md` | measured |
| Zcode | `<source-root>/.zcode/skills/iam` | – | measured |
| Gemini CLI | `<source-root>/.gemini/skills/iam` | `<source-root>/.gemini/commands/iam-*.toml` | doc |
| OpenCode | `<source-root>/.config/opencode/skills/iam` | `<source-root>/.config/opencode/commands/iam-*.md` | doc |
| Codex CLI | pointer in `<source-root>/.codex/AGENTS.md` | – | doc |

`measured` = the directory was checked on a real installation; `doc` = documented standard path, not yet
exercised by a real session. Hosts that do not read any user-level directory are out of scope until their
path is measured.

## Packaging for native installers (optional)

The installer is the universal baseline and needs no per-platform artifact. Native channels are **thin
adapters over the same tree**, never copies of the skills:

| Channel | What to add | Install command |
|---|---|---|
| Claude Code plugin | `.claude-plugin/plugin.json` (+ `marketplace.json` if self-hosting a marketplace) referencing `iam/` | `/plugin marketplace add <repo>` then `/plugin install iam@<marketplace>` |
| Gemini CLI extension | `gemini-extension.json` at repo root (`name` / `version` / context file) | `gemini extensions install <git-url>` |
| OpenCode plugin | `package.json` + a small `index.js` that registers the skill folder | plugin spec in `opencode.json` |
| Codex / others | no package needed: `.agents/skills` or the pointer route above | – |

Rules for adapters: no rule text inside the manifests, no duplicated `SKILL.md`, version kept in `VERSION`,
and every field verified against the host's installed version before claiming support. Vendors that only
accept marketplace submissions (Claude, Codex) add review latency and format churn; ship them only when
external distribution is actually needed.

## Five-minute setup (cold start)

1. **Install the unit once on the machine**: `python3 tools/install.py` (see “Install” above). The project
   tree stays clean — no skill or command copies, no per-project entry file.
   *(Legacy alternative: vendor the whole tree under `docs/agent-collab/` and add one
   pointer line in the project-root `AGENTS.md`; only use this when the project must pin its own copy.)*
2. **Create the collab root + manifest + authorize the first dispatcher** from the project root:
   `python3 ~/.iam/protocol/tools/collab.py --init --coord GM-xiaoli --authorizer <name>`
   — creates `<COLLAB_ROOT>/{agents,tasks,decisions,archive}/`, the project-side
   `.iamdb/collab-files.txt`, the first dispatcher's agent file (`Dispatch-Right=Holder`) and that user's
   decision book. (With the legacy layout, run `<protocol-unit>/tools/collab.py` instead.)
3. **Adjust the manifest**: set `COLLAB_ROOT` / `SIGN` (signature sites) / `SIGN_RE` / `MUST_READ` /
   `MAX_LINES` per project.
4. **Dispatch** (a human just says "dispatch it"): the lead first runs `/iam-gm` to make the task book
   concrete and echo the task ID, then `/iam-kickoff <executor-ID>` runs `--dispatch` **recording only**
   (fills IDs / workspace / status + a log row), and runs `--check` to green.
5. **Start work**: the executor self-registers with `--whoami <ID> --register`; IDs follow
   `ROLES.md` § ID naming (`<role-prefix>-<name>`, e.g. `dev-yihao`, `ux-xiaoli` — never a bare
   number). The output is the constraint; read the task book and brief, then work.
   With no task, waiting is optional: `/iam-worker init <ID> wait` (default) arms `--wait` when idle;
   `nowait` just replies standby.
6. **Close / accept / archive**: the executor closes after a **local smoke check** (no acceptance form);
   the verifier runs the acceptance form **once** and `--accept`s (a `fail` returns the task for a
   targeted second check); the lead `--archive <id>` moves the closed task directory into
   `archive/<YYYY-MM>/`.

## Schema language (English canonical, bilingual read)

The data layer uses a fixed English schema; **prose is never translated** (titles, notes, evidence and
role names of people stay as written). The tool reads legacy Chinese tokens and writes English:

| Layer | Canonical tokens |
|---|---|
| Task header | `Task-ID / Title / Executor-ID / Role / Verifier-ID / Workspace / Depends-On / Due / Status / Protocol-Version` |
| Status | `Pending / Dispatched / In Progress / Awaiting Review / Done / Blocked / Cancelled` |
| Log | `# Log · <id>`, `| Time | ID | Stage | Note | Sign |`; stages = statuses + `Note` |
| Task sections | `Goal / Scope / Red Lines / Required Reading / Acceptance Commands / Acceptance Form / Handover Notes` |
| Agent file | `Role / ID / Duty / Workspace / Binding / Dispatch-Right / Current-Task / Task-File / Prereq / Close-Command`; values `Active/Standby`, `Holder/None`, `Ready/Not-Ready`; `## Events`, `| Date | Entry | Sign |` |
| Acceptance | `# Acceptance · <id>`, `- Acceptance form: / - Verdict: pass\|fail / - Evidence: / - Leftovers:` |
| Decision book | `# User decision book · <user>`; `## Authorizations / ## Handover / ## Pending Attestation` |
| Signature | `Implementer / Verifier:<ID>` (the checker also accepts the legacy `完成者 / 实施者:<ID>`) |

- Legacy Chinese keys, states, stages, sections and machine-line values are normalized on read, so old
  ledgers keep checking green; `--state`, `--accept --verdict` also accept the Chinese aliases.
- New writes (init / register / state / accept / archive / handover) are English-only.
- Migrating an existing Chinese ledger: run `python3 tools/migrate_en.py --root <collab-root> --manifest <project>/.iamdb/collab-files.txt`
  (dry run, lists files) → rerun with `--write`, then `--check` and `--selftest`. The script rewrites only
  schema tokens; prose stays untouched. Back up `.iamdb/` first.

## Making each tool see it (pointer-style integration)

There is one copy of the rules; each tool only gets a **pointer** — never copy the mechanism text:

| Tool | Entry it reads automatically | Where the pointer goes | Slash commands |
|---|---|---|---|
| Qoder | project-root `AGENTS.md`; skill root `<project>/.agents/skills` | one line in root `AGENTS.md` + `.agents/skills/iam/SKILL.md` | `.qoder/commands/iam-*.md` (supports `$ARGUMENTS`) |
| Zcode | project-root `AGENTS.md`; skill root `<workspace>/.agents/skills` | same as Qoder (shared) | `.zcode/commands/iam-*.md` |
| WorkBuddy | project-root `AGENTS.md`; skill root `<project>/.workbuddy/skills` | `.workbuddy/skills/iam/SKILL.md` | `.codebuddy/commands/iam-*.md` (project command dir is `.codebuddy`) |
| Trae | skill root `<project>/.trae/skills` (project must be in a trusted dir) | `.trae/skills/iam/SKILL.md` | no built-in slash commands: enter via the trigger table; steps live in the host command files |
| OpenCode | project-root `AGENTS.md`; project skill root `.opencode/skills` (global is `~/.config/opencode/skills`; external compat only auto-loads global `~/.agents/skills`) | `.opencode/skills/iam/SKILL.md` (byte-identical; 1.18.x does not auto-read project `.agents/skills`) | `.opencode/commands/iam-*.md` (plural `commands`; singular `command/` is deprecated but still accepted) |
| Claude Code | project-root `CLAUDE.md` | one pointer line in `CLAUDE.md` + `.claude/skills/iam/SKILL.md` (byte-identical) | `.claude/commands/iam-*.md` (`$ARGUMENTS`; the skill can also be invoked as `/iam`) |
| Codex CLI | project / parent `AGENTS.md`; project skills `.agents/skills` (measured on 0.147) | reuse root `AGENTS.md` + `.agents/skills/iam/SKILL.md` (no extra copy) | no project-level custom commands (custom prompts live only in `~/.codex/prompts`); trigger via the skill or the phrase table |
| Gemini CLI | project-root `GEMINI.md`; skill root `.gemini/skills` (workspace scope requires a trusted dir) | one pointer line in `GEMINI.md` + relative symlink `.gemini/skills/iam` → `.agents/skills` | `.gemini/commands/iam-*.toml` (`description` + `prompt`, placeholder `{{args}}`) |
| VS Code / Copilot | `.github/copilot-instructions.md` | `.github/copilot-instructions.md` | `.github/prompts/iam-*.prompt.md` |

Skill files stay **byte-identical** across copies (`.agents` / `.workbuddy` / `.trae` / `.opencode/skills`
/ `.claude`; Gemini reuses `.agents` via a relative symlink); command files stay **byte-identical** across
six hosts (Qoder / Zcode / WorkBuddy / Copilot / OpenCode / Claude Code), and Gemini wraps the same body
as TOML (`$ARGUMENTS` → `{{args}}`). The entry only gives identity and task; `--whoami` prints the criteria.

> **Command rename (2026-12-08, v0.2)**: `/collab-new → /iam-gm`, `/collab-issue → /iam-kickoff`,
> `/collab-worker → /iam-worker`, `/collab-review → /iam-review`, `/collab-status → /iam-status`,
> `/collab-manager → /iam-config`. The old `/collab-*` set is frozen and no longer changed.

## Token budget (per role)

| Scenario | v1 | v0.2 |
|---|---|---|
| Executor start | command 3.2 KB + mechanism 8.7 KB + SKILL 6.3 KB + task book 6.7 KB + brief 4.5 KB + ledger ≈ **30 KB** | command + `--whoami` output ≈2 KB + task book 6.7 KB + brief 4.5 KB ≈ **16 KB** (brief can shrink further) |
| Verifier | reads four ledgers + mechanism text | task-book goal / scope + acceptance commands / form / red lines printed by `--whoami`; runs the form **once** |
| Lead tracking | reads plan + dispatch + status.log + acceptance | one `--status` |

How it is achieved: `--whoami` injects the criteria; record files are write-only (logs / acceptance /
agent files are written by the tool); derived views (status tables / change logs / queues / dependency
graphs) are **never persisted**.
**Verification is centralized**: executors stop at a local smoke check, so the same acceptance cases are
not rerun by every executor; the single verifier runs them once, and a failed verdict is the only thing
that sends work back for a second, targeted check.

## Commands

| Purpose | Command |
|---|---|
| Cold start (once) | `python3 tools/collab.py --init --coord <ID> --authorizer <name>` |
| Self-discovery / self-registration | `python3 tools/collab.py --whoami <ID> [--register] [--binding <tool·model·session>]` |
| Wait for a new task when idle | `--wait <ID> [--interval 30] [--timeout 1800]`: returns with a task (0); exit 3 on timeout with none; `--timeout 0` = single check |
| Log / change state | `--log <ID> <stage> <note>` \| `--state <id> <new-state> --by <ID> [--note …]` |
| Dispatch / accept | `--dispatch <id> --to <ID> --verify <ID>` \| `--accept <id> --by <ID> --verdict pass\|fail --evidence …` |
| Archive / handover | `--archive <id>` \| `--handover --from <A> --to <B>` |
| Read-only view / check | `--status [--task <id>] [--id <ID>]` \| `--check [<ID>\|<task-id>]` |
| Self-test | `--selftest` |

Exit codes: `0` green / success | `1` red / refused | `2` usage or environment error.
Output: `[RED]` includes file and fix action (blocking); `[Hint]` needs human judgement (non-blocking);
the last line is `RED N | Hint M`.
An internal tool, not a human interface: humans do not type commands or paths; the agent scans and
allocates task IDs and echoes them back.

## What the checker covers (13 assertions)

Status single-source (only `task.md`) | unique dispatch right | three-way separation (executor ≠ verifier
≠ right-holder) | Done closure (signed acceptance block + last `Done` log row signed by the verifier) |
log format / stage enum / signatures / timestamps | agent machine line complete and ordered | brief
fingerprint sync and criterion words (hint) | required reading exists | copy ban | size limit and archive
hints (hint) | cold zone skipped by default (`--archive-check` optional) | red-line items cannot be
downgraded | dispatch completeness (missing goal / scope / acceptance commands / acceptance form →
refused, exit 1).

It **does not read business code and does not run project tests**: acceptance commands live in the task
book and are run **once by the verifier**; the executor only runs a local smoke check.

## Self-test

```sh
python3 tools/collab.py --selftest
```

Runs the full loop in a temporary project (init → skeleton dispatch refused → dispatch → self-register →
state progression → self-verify refused → acceptance → fingerprint hint → bad log turns red → archive →
unique dispatch right → handover), plus a **legacy Chinese-ledger compatibility fixture** that must stay
green. Currently **30/30 passing**, no `sh` dependency. Any assertion change must add selftest cases.

## Test report (2026-12-08 · v0.2 first batch)

> Naming note: the measurements used `/collab-*`; the rename to `/iam-*` happened the same day (mapping
> above). The table below is evidence from before the rename; host command files must be retested under
> the new names in the cutover batch.

Environment: Linux x86_64 | Python 3.12.3 (stdlib only, zero third-party deps) | branch `token-slim`
(based on master `e3d19a3`, worktree-isolated, master untouched).

### Automated

| Item | Command | Result |
|---|---|---|
| Built-in self-test | `python3 tools/collab.py --selftest` | **20/20 at the time of the report** (30/30 after the bilingual cases were added), exit 0 |
| POSIX checksum matches system `cksum` bit-for-bit | `cd collab-protocol && python3 -c 'import sys; sys.path.insert(0,"tools"); import collab; print(collab.cksum(b"abc"))'` ↔ `printf 'abc' \| cksum` | `(1219131554, 3)` ↔ `1219131554 3` |

### Manual full loop (copied into an empty project, real path)

Copy this directory wholesale to `docs/agent-collab/` of an empty project, keep only a
one-line pointer in root `AGENTS.md`, then:

```sh
C() { python3 docs/agent-collab/tools/collab.py "$@"; }
C --init --coord GM-xiaoli --authorizer <name>
# write tasks/T-20261208-01/task.md by hand (goal / scope / acceptance commands / acceptance form /
# executor dev-yihao / verifier verify-zhang)
C --dispatch T-20261208-01 --to dev-yihao --verify verify-zhang
C --wait dev-yihao --timeout 0          # idle self-check: exit 0 with a task, 3 without
C --whoami dev-yihao                    # inspect executor constraints and size
C --whoami dev-yihao --register         # self-register
C --state T-20261208-01 "In Progress" --by dev-yihao
C --state T-20261208-01 "Awaiting Review" --by dev-yihao
C --accept T-20261208-01 --by dev-yihao --verdict pass      # expected refusal
C --whoami verify-zhang --register
C --accept T-20261208-01 --by verify-zhang --verdict pass
C --check
C --archive T-20261208-01
C --status
```

| Assertion | Measured |
|---|---|
| `--whoami` output is the constraint (identity / task / red lines / required reading / acceptance commands / acceptance form / steps / hard-rule summary) | **≈1.6 KB** (1.58 KB in the 2026-12-08 run); the executor need not read the mechanism text |
| Executor self-verify | refused with exit 1 (verifier ID mismatch) |
| Full check | `RED 0 \| Hint 3` (missing brief / closed pointer), exit 0 |
| Archive | whole directory moved into `archive/2026-12/T-20261208-01/`; no longer listed by `--status` |

The demo ran in a temporary directory and was cleaned up afterwards, leaving the workspace untouched;
reproduce with the commands above, no extra scripts needed.

### Size (measured on the same branch; v1 = master)

| File | v1 | v0.2 | Note |
|---|---|---|---|
| `AGENTS.md` | 8698 B | 5758 B | executors / verifiers do not read it; criteria are injected by `--whoami` |
| `iam/SKILL.md` | 6305 B | 2611 B | pure entry pointer, no criteria restated |
| `README.md` | 16537 B | 7464 B* | for integrators only; not in the runtime path |
| `--whoami` single output | — | 1576 B | replaces "mechanism + SKILL + ledger" |

\* measured before this report was added. Executor start-up reading: v1 ≈ 30 KB (command + mechanism 8.7
+ SKILL 6.3 + task book + brief + ledger) → v0.2 ≈ 16 KB (command + whoami 1.6 + task book + brief).

> The skill was renamed from `collab-protocol` to `iam` on 2026-12-08; paths above use the current name.

### Host integration verification (OpenCode 1.18.32)

- Commands: `opencode debug config` resolved 6 `collab-*` commands (`collab-new/issue/worker/review/status/manager`)
  from `.opencode/commands/collab-*.md`, byte-identical to the four host copies.
- Skill: project-level `.opencode/skills/iam/SKILL.md` (fourth byte-identical copy); headless run
  `opencode run --model opencode/flint-40b-free "List the exact skill IDs you have available…"` output
  contained `collab-protocol`.
- Pitfall 1: `opencode debug skill` lists only global / external skills, **not project skills** (not even
  a minimal test skill), so it cannot verify project skills; trust a real session.
- Pitfall 2: 1.18.x project skills only come from `.opencode/skills`; project `.agents/skills` is not
  auto-loaded (external compat paths apply only to global `~/.claude/skills` / `~/.agents/skills`), hence
  the copy under `.opencode/skills`.

### Vendor clients (Codex / Gemini / Claude, 2026-12-08)

- **Codex CLI 0.147.0**: `codex debug prompt-input` (no model call) → root `AGENTS.md` injected; the skill
  list includes `collab-protocol` sourced from project `.agents/skills/iam/SKILL.md`, **no new files
  needed**. Custom slash prompts are user-level only (`~/.codex/prompts`), not in the repo.
- **Gemini CLI 0.54.4**: `gemini skills link .agents/skills/iam --scope workspace --consent` created the
  `.gemini/skills/iam` symlink (relative, so it survives repo moves); 6 `.gemini/commands/collab-*.toml`
  parsed by `tomllib`, bodies generated from `.qoder/commands` (`$ARGUMENTS` → `{{args}}`).
  Pitfall: workspace skills only apply after the directory is trusted; otherwise `gemini skills list`
  omits them.
- **Claude Code 2.1.327**: `.claude/commands` and `.claude/skills` follow the official layout (copies md5-
  identical to `.agents` / the command source); `claude --help` confirms skills and commands share the
  slash namespace (Skills resolve via `/skill-name`; `--disable-slash-commands` disables both).
  No real session run (to avoid API cost), so this is "per installed version's self-description + docs".

### Not covered (next cutover batch, not v0.2 acceptance items)

- The other host copies (Qoder / Zcode / WorkBuddy / Trae / Copilot): their 24 command files and skill
  copies are still v1 — the v2 cutover (merge, ledger migration, `.iamdb/collab-files.txt` switch) happens
  and is tested in one batch.
- No sh twin: only the python3 implementation exists; cross-implementation output comparison not done.
- `--migrate` is not implemented: use `tools/migrate_en.py` (dry-run by default; `--write` applies) with
  the manual steps in design doc §10.9.

## Boundaries

- Copy ban: no `agents/` / `tasks/` or same-named collaboration files outside the collab root; the
  protocol unit's `templates/` is exempt.
- Archiving moves the whole directory; history is never deleted; `archive/**` is excluded from assertions
  by default.
- `iam/SKILL.md` is an entry pointer, not authority; criteria come from the task book + manifest +
  `--whoami` output.
