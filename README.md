# iam — make a few AI agents work like a small team

> 中文版：[README.zh-CN.md](./README.zh-CN.md)

**Website:** https://wellcomez.github.io/baipiao-skill/en/index.html

You may have come for **free quota** — but this is about more than that.

One agent directs, analyses and dispatches tasks; others do the work; one more checks the result.

This is not a brand-new idea. What I wanted was for it to be truly light: no MCP, no server, no database,
nothing to install and no extra software. To me, even a very small project should be able to form good
engineering practice — a process that can be traced and reviewed. Even with vibecoding making code volume
explode, the project stays under control.

## Today's agents and models are strong enough — but not perfect: expensive, slow, each with its own strengths

Some of this comes from engineering experience years ago: not everyone on a project is exceptional. Set the
bar too high and hiring is hard; make strong people do simple repetitive work and everyone is miserable.
When the whole development process is sound, output becomes predictable.

Put the smart agent in charge of direction and analysis: let it turn your needs and goals into task sheets,
then hand them to suitable agents — even free ones. Most models today are experienced performers in most
roles, as long as the task you give them is clear and unambiguous.

- Each agent focuses on its own work, with only its own context in view.
- The manager (GM) may analyse and manage a large volume of needs, yet uses far less context than the
  concrete development tasks — the same goes for a worker.
- Every step forward is signed and saved by the tool; each role's signature forms a chain of trust.

## The roles

Three roles are enough to run:

| Role | Called | What they do |
|---|---|---|
| Dispatcher | `GM-xiaoli` | Writes the task sheet, hands it out, names who builds and who verifies |
| Executor | `dev-yihao` | Builds what the task sheet says |
| Verifier | `qa-zhang` | Runs the acceptance command once and signs pass or fail |

Give each window its own ID (`GM-xiaoli`, `dev-yihao`, `qa-zhang`) and don't reuse one — an ID
is a name, not a queue number (`ROLES.md` § ID naming).

These roles can be added when you need them (details in `ROLES.md`):

| Role | ID prefix |
|---|---|
| Product Manager | `PD` |
| Software Architect | `arch` |
| UX Designer | `ux` |
| Intern | `intern` |
| Contractor | `contract` |
| Reviewer | `review` |
| Ops / Deployment | `ops` |
| Chore | `chore` |
| Docs | `doc` |
| Customer Support | `cs` |

## What it gives you

- Everyone reads the same records: task sheets and verdicts live in `.iamdb/` in your repo, so
  another window or another machine picks up where you left off.
- The dispatcher does not build, and the verifier is not the builder — nobody referees their own game.
- Each agent is handed only what concerns it (task, red lines, required reading, acceptance command)
  instead of the whole rulebook.

## What you need

- An AI coding agent that supports Agent Skills.
- A git repository.
- Python 3 (used once by the installer; you never run it again).

## Install

### Option A — plain prompt (recommended, AI-native install)

No install at all, and no assumption about which agent or IDE you use. Open the
[English prompt](./PROMPT.en.md) (or the [Chinese one](./PROMPT.zh-CN.md)), copy the whole file, and paste it
into any agent opened in your project.
The agent finds or
clones the protocol, deploys it into the project, and wires up every agent — nothing to fill in.
Use this for the widest agent support, or if you would rather not install anything globally.

### Option B — GitHub CLI (quickest)

```sh
gh skill install wellcomez/baipiao-skill iam --agent claude-code --scope user
```

`--agent` is your client (`claude-code`, `cursor`, `codex`, `gemini-cli`, `opencode`, `qoder`, `trae`,
`universal`, …); `--scope user` makes it available in every project (without it, it goes into the current
repo only). Restart the agent once.

This installs the skill entry only — no ledger tool, no `/iam-*` commands. For the full set, use Option C.

### Option C — run the installer (full set)

```sh
git clone https://github.com/wellcomez/baipiao-skill.git
cd baipiao-skill
python3 tools/install.py
```

It keeps one copy on your machine and hooks an entry into every client it finds. Add `--update` to
refresh, `--uninstall` to remove (it deletes only what it created). Restart the agent once.

### Optional combined installation

The bootstrap prompt offers peer chat alongside host selection. The CLI defaults to IAM alone. Choose one scope to opt in.

```sh
python3 tools/install.py --host codex,claude --with-agent-comm
python3 tools/deploy.py --target /path/to/project --only shared,claude --with-agent-comm
```

Preview with --dry-run --json. The installer uses a trusted local submodule when present, otherwise it fetches the pinned revision from [skills.json](skills.json). Requires Python 3.11+ and venv. Every Agent Comm deployment provisions verified NATS Server and NATS CLI binaries and the Python client automatically. No PATH changes or service startup are required. A failed chat installation returns nonzero and preserves IAM. Manage chat separately, including uninstall. See [Agent Comm](https://github.com/wellcomez/agent-comm#readme) for standalone installation and relay setup. Check with `python3 ~/.agent-comm/client/tools/doctor.py`. Each authorized session registers its own identity on startup.

## Enable it in a project — two ways, plus an optional tool

The installer above is a **user-level** install: one copy in `~/.iam/protocol`, linked into six
hard-coded host config dirs. It never touches the project, so agents it does not know (WorkBuddy,
Trae, CodeBuddy, new hosts) get nothing.

The fix is **project-level deployment**: the project gets a managed pointer in the project-root
`AGENTS.md` — the one file almost every coding agent reads. Hosts with a native `skills/` layout
also get an absolute symlink to the installed skill; other agents use the AGENTS.md pointer alone.
No protocol copy is placed in the project. The ledger is created by `/iam-init-project` or the
pure-prompt path, never by `deploy.py`. Deployment is agent-led, with two interchangeable main paths
(same result):

| Path | You do | Needs | Entry |
|---|---|---|---|
| ① Plain prompt | Paste one prompt into any agent in the target project; it does the rest | An agent that can read/write files (running commands helps) | [PROMPT.en.md](./PROMPT.en.md) |
| ② Skill | Tell an agent that already knows the iam skill "set up iam in this project" | iam skill already loaded | `/iam-init-project` |

- **Path 1** is the most universal: copy the whole [English](./PROMPT.en.md) or [Chinese](./PROMPT.zh-CN.md) prompt file verbatim —
  no placeholders to fill. The agent probes for git/gh, clones the repo if needed, writes the
  AGENTS.md pointer, asks the tool to create native skill symlinks for the selected agents,
  and self-checks.
- **Path 2** is the tidiest once the skill is installed: say "enable iam in this project" and the agent
  enters Project Init. `SKILL.md` step 0 forbids creating a ledger, with Project Init as the single
  exception.

**`tools/deploy.py` is an optional wiring helper, not a required deployment path.** It writes the
AGENTS.md pointer and native skill symlinks, and supports status queries / deterministic CI
(`--dry-run`, `--json`, `--force`, `--status`). It does **not** copy the protocol, create the
ledger, write command files, or uninstall.

Symlink hosts: `claude`, `workbuddy`, `gemini`, `opencode`, `shared` (`.agents/`), `zcode`.
CodeBuddy, Qoder, GitHub Copilot and Cursor rely on the AGENTS.md pointer; deploy creates no
directories or file references for them. Full details: [DEPLOY-README.md](./DEPLOY-README.md).

## How to use it

After installing you never touch the command line: open your project and talk to the agent.

The first time, say "set up iam collaboration in this project", or just type `/iam gm` (the menu entry `/iam-gm` is equivalent). It asks you to
authorize the first dispatcher, then creates `.iamdb/` in your repo.

### Just talk — or use the commands

Three ways that all work the same:

- **Talk**: when the agent hears "we need to build X", "give it to dev-01", "accept it", it steps into
  the right role on its own.
- **`/iam` — the one entry to remember (easiest)**: invoke the skill with arguments and every state is
  one step away — `/iam gm` start a task, `/iam kickoff dev-01` hand it out, `/iam dev-01` be the
  executor (a bare number is a legal ID; names like `dev-yihao` work too), `/iam review` accept,
  `/iam status` watch. This also works in sessions opened before the commands were installed.
  **The prefix is host-specific; the arguments are not** — these docs write `/iam`, while the Zcode
  and Codex input boxes use `$iam`: swap the prefix, keep the arguments. Unsure? Type `iam` in the
  input box and follow the autocomplete.
- **Commands**: use them when you want to pin a role or a task ID. Whatever you type after the command
  goes to the agent as-is.

| Role | You say / type | What the agent does | Command |
|---|---|---|---|
| GM | "We need to build X" | The dispatcher writes the task sheet and tells you the task ID | `/iam-gm <what you want>` |
| GM | "Give it to dev-yihao" | Records who builds and who verifies | `/iam-kickoff <executor-ID>` |
| Dev | "Check for any new tasks" | The executor reads its task sheet, then starts or waits | `/iam-worker init <executor-ID>` |
| Dev | Work done, sign off | Writes the result back to the ledger (state signed by the tool) | — |
| GM | "Accept it" | The verifier runs the acceptance command and signs pass or fail | `/iam-review [task-id]` |
| GM | "What's the status?" | Read-only look at progress and blockers | `/iam-status` |
| GM | "Clean up dead tasks" | Cancel, archive, hand over the dispatch right | `/iam-config` |
| GM | "Check for updates / update the iam skill" | Read-only version check, then update after you confirm | `/iam-update` |
| GM | "Hand the unfinished parts of this plan to someone else" | The dispatcher splits it into tasks and assigns them, without building | `/iam-gm` |

The `/iam-*` commands above only appear in a host's `/` menu when that host has a command surface
(Claude Code / Gemini CLI / OpenCode / Qoder / Zcode — and a new session is needed to see freshly
installed ones); the skill invocation `/iam <arguments>` works on every host that has the skill, and the two are
equivalent (on `$`-prefix hosts — Zcode / Codex — it is `$iam`).

### Window by window: what you actually type

> These steps write `/iam …`. On `$`-prefix hosts (Zcode / Codex) swap `/iam` for `$iam` — the
> arguments stay the same.

**Window 1 — the dispatcher (PM)**

The PM window does three things:

1. Make this window the dispatcher: type `/iam gm` (the menu entry `/iam-gm` is equivalent)
2. Then just say what you want in that window, for example

   > We need two-factor auth on the login page. The acceptance command is `npm run test:auth`. When it's
   > done you can log in by scanning a code on the login page; don't touch the sign-up flow.

   It talks it through with you, writes the task sheet, tells you the task ID (e.g. `T-20261211-01`) and
   stops.
3. Happy with it? Hand the work out: type `/iam kickoff dev-01` (menu entry `/iam-kickoff dev-01`)

   It records who builds and who verifies (the verifier defaults to `qa-zhang`; the legacy `verify-zhang` still works) and tells you what to
   type in the next window.

After that the PM window is where you watch progress (`/iam status` / `/iam-status`) and clean up dead
tasks (`/iam config` / `/iam-config`).

**Window 2 — the executor**

1. Type `/iam dev-01` to claim the identity (menu entry `/iam-worker init dev-01`; a bare number is a
   legal ID). If a task is waiting for it, it starts building.
2. When it says "no task", the work hasn't been handed out yet. Just ask it:

   > Check whether there's a new task for you

   Or just tell it to wait and check:

   > Wait in the background and check for a task

   It looks again; by default it also waits in the background on its own.

**Window 3 — the verifier**

Type `/iam review T-012` (menu entry `/iam-review T-012`), or just say "accept it". It runs the acceptance
command once: pass → signed done; fail → sent back to the executor to fix.

Keep these windows open side by side — they all read the same records in the repo, so they cannot drift
apart.

### How one task goes through

In the picture below the left column is you and the other three are the agents. **All you do is type or
say the lines on the right** — they take it from there (`/iam` is written `$iam` on Zcode / Codex,
same arguments):

```mermaid
sequenceDiagram
    autonumber
    participant Y as You
    participant D as Dispatcher
    participant E as Executor
    participant V as Verifier

    Note over Y,D: window 1 — dispatcher
    Y->>D: /iam gm
    Y->>D: "we need two-factor auth on the login page..."
    D-->>Y: task sheet ready, ID T-012

    Y->>D: /iam kickoff dev-01
    D->>E: hands the work out

    Note over Y,E: window 2 — executor
    Y->>E: /iam dev-01
    E-->>Y: built it, ready for review

    Note over Y,V: window 3 — verifier
    Y->>V: /iam review T-012
    V-->>Y: pass, signed Done
    V->>E: fail: sent back to executor to fix
```

The task sheet spells out four things: what to do, what "done" means, what not to touch, how to verify.

The status moves along: `Pending → Dispatched → In Progress → Awaiting Review → Done`.

Each role can live in its own window with a different agent — the expensive one directs, the cheap ones
build. They all read and write the same records in the repo.

## Which clients it supports

Install once; every client points at the same copy — no per-project copies to keep in sync.
`<source-root>` is the user-level install root (the `~` in older docs).

| Client | Skill entry | Slash commands |
|---|---|---|
| Shared `.agents` root (Qoder, Codex-compatible hosts, GitHub Copilot, Cursor, …) | `<source-root>/.agents/skills/iam` | `<source-root>/.agents/commands/iam-*.md` |
| Claude Code | `<source-root>/.claude/skills/iam` | `<source-root>/.claude/commands/iam-*.md` |
| Zcode | `<source-root>/.zcode/skills/iam` | `<source-root>/.zcode/commands/iam-*.md` |
| Gemini CLI | `<source-root>/.gemini/skills/iam` | `<source-root>/.gemini/commands/iam-*.toml` |
| OpenCode | `<source-root>/.config/opencode/skills/iam` | `<source-root>/.config/opencode/commands/iam-*.md` |
| WorkBuddy | `<source-root>/.workbuddy/skills/iam` | – |
| Qoder | via shared root (no native skills layout): `<source-root>/.agents/skills/iam` | `<source-root>/.qoder/commands/iam-*.md` |
| Codex CLI | `<source-root>/.codex/skills/iam` (plus an `AGENTS.md` pointer fallback) | – |

Clients without slash commands work the same way — just talk, or invoke the skill with trailing
arguments (`/iam init dev-yihao`): SKILL.md routes them to the matching state.

**Codex Cloud** runs in a container cloned from the repo: it reads the repo-root `AGENTS.md`, and
user-level installs do not travel with it. Recipe: keep the pointer from the project-level deploy,
and add a Setup Script line that clones the public protocol unit into the container's conventional
location — `git clone --depth 1 https://github.com/wellcomez/baipiao-skill ~/.iam/protocol` — so
the skill's path-agnostic locate procedure finds it when the pointer's absolute path does not exist.

**Tip**: slash commands are scanned when a session opens — restart or open a new session after
installing to see them in the `/` menu; in already-open sessions use argument invocation
(`/iam init dev-yihao`, or just `/iam dev-yihao`) or plain phrases, which are equivalent.

## What's new

**v1.3.9 — one-shot cold start (FR40) + enforced ID naming (FR39)**

- The skill unit is located in one deterministic step: copy installs carry the real unit path inside
  `SKILL.md`, link installs resolve with a one-line `realpath`; repo-wide / `$HOME`-wide `find` is
  explicitly banned.
- The gate runs once per project: wrong cwd (exit 2 / unwritable root) asks for the project root a
  single time, then every later command passes `--project-root` — no per-message re-checking loop.
- `--init` asks for the dispatcher ID and authorizer exactly once; a decline is treated as delegated
  authority (`GM-lead` + OS user name), with both defaults stated in the report.
- Role prefixes are case-insensitive (`gm-main` = `GM-main`); numeric IDs (`dev-01`, `dev-1`) and name
  IDs (`dev-yihao`) are both legal.
- New "who am I" rule: the ID comes only from the user or dispatcher; if none was given, run
  `--status` once and take the executor of the sole `Dispatched` task — never enumerate `.iamdb/` to
  guess a seat.

**v1.3.6 — self-update (`/iam-update`)**

- Say "check for updates" or type `/iam-update` for a read-only version diff; nothing changes until you
  confirm. It updates the one canonical copy, skill links follow automatically, and installed command files
  are refreshed.
- Both install styles are supported: git clones (fetch + fast-forward) and `gh skill install`
  (`gh skill update`); a dirty working tree is never overwritten.

**v1.3.5 — bilingual prompt**

- Plain-prompt mode now ships separate [Chinese](./PROMPT.zh-CN.md) and [English](./PROMPT.en.md)
  files — copy the whole file, no placeholders to fill.

**v1.3.0 – v1.3.4 — deployment hardening and cross-platform CI**

- Every release is deployed into a fresh project and verified on Linux, macOS and Windows against an exact
  directory tree and absolute link targets.
- Project skill entries are absolute links to the installed skill (no relative `../..` ladders), and an
  agent-authored `AGENTS.md` pointer is recognised and preserved.
- The plain-prompt path self-checks the same four fields as the tooling.

**v1.0.0 (protocol 0.2)**

- The ledger tool was rewritten: files are never half-written, and states and verdicts are signed by the
  tool.
- Install once per machine instead of copying into every project; uninstall removes only what it created.
- Verification sits with one verifier and runs once; executors only try things themselves.
- Each agent gets just its own slice of the rules at start-up.
- Slash commands renamed `/collab-*` → `/iam-*`; the skill is now `iam` (it was `collab-protocol`).
- Ledger fields are English now; an existing Chinese ledger can be migrated (preview first, no writes).
- The old shell tools are still here for migration and will be removed later.

## What's in the repo

[Agent Comm](https://github.com/wellcomez/agent-comm) is an optional Git submodule.
IAM works without it. To fetch the pinned source in an existing checkout, run
`git submodule update --init -- agent-comm`. For a new clone, use
`git clone --recurse-submodules https://github.com/wellcomez/baipiao-skill.git`.
Fetching the source does not install the skill or start the relay.

```
iam/SKILL.md        entry the agent reads
AGENTS.md           the rules, in one place
ROLES.md            role cards: what each role may and may not do
templates/          task sheet and other templates
tools/              ledger tool and installer
commands/           the eight /iam-* commands (incl. /iam-init-project and /iam-update)
docs/               requirements and design notes
```

## Going deeper

- `AGENTS.md` — the full rules.
- `ROLES.md` — the role cards.
- `DEPLOY-README.md` — enable iam in any project (two paths + optional tool) and how they differ.
- `PROMPT.md` — language chooser for plain-prompt mode; `PROMPT.zh-CN.md` / `PROMPT.en.md` — the two copy-paste prompts.
- `docs/需求.md` — requirements and clauses.
- `docs/冷启动流程设计.md` — the end-to-end flow from a cold start.

## License

Apache-2.0. See [LICENSE](./LICENSE).
