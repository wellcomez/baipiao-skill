# iam — make a few AI agents work like a small team

> 中文版：[README.zh-CN.md](./README.zh-CN.md)

In one line: one agent directs, others do the work, and one more checks the result.

It is light: no MCP, no server, no database, nothing to install. A few Markdown files in your repository
plus Python 3's standard library are enough to run it.

## Why use it: keep the expensive agent talking, not typing

Let the smart, expensive agent be the dispatcher and turn what you want into task sheets. Hand the actual
work to the cheap agents — or the ones that still have free quota. That is the whole point of this
project: **get the work done on free capacity**.

This is safe because whether the work is right never depends on the worker's own say-so:

- The task sheet rules. A worker cannot add requirements or rewrite the task.
- Every step forward is signed and saved by the tool; nobody edits it by hand.
- One person verifies, and only once. Workers cannot verify themselves.
- If the checker is red, it is not done.

So "who does the work" and "is the work right" are separate questions: cheap agents build, the rules hold
the line.

## The roles

Three roles are enough to run:

| Role | Called | What they do |
|---|---|---|
| Dispatcher | `GM-01` | Writes the task sheet, hands it out, names who builds and who verifies |
| Executor | `dev-01` | Builds what the task sheet says |
| Verifier | `verify-01` | Runs the acceptance command once and signs pass or fail |

Give each window its own number (`GM-01`, `dev-01`, `verify-01`) and don't reuse them.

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
| User Rep / Customer Support | `user` / `cs` |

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

### Option A — plain prompt (recommended, works with any agent)

No install at all, and no assumption about which agent or IDE you use. Copy the whole **Chinese or
English** prompt from [PROMPT.md](./PROMPT.md) and paste it into any agent opened in your project.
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
| ① Plain prompt | Paste one prompt into any agent in the target project; it does the rest | An agent that can read/write files (running commands helps) | [PROMPT.md](./PROMPT.md) |
| ② Skill | Tell an agent that already knows the iam skill "set up iam in this project" | iam skill already loaded | `/iam-init-project` |

- **Path 1** is the most universal: copy either the Chinese or English prompt in [PROMPT.md](./PROMPT.md) verbatim —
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

The first time, say "set up iam collaboration in this project", or just type `/iam-gm`. It asks you to
authorize the first dispatcher, then creates `.iamdb/` in your repo.

### Just talk — or use the commands

Both work the same way:

- **Talk**: when the agent hears "we need to build X", "give it to dev-01", "accept it", it steps into
  the right role on its own.
- **Commands**: use them when you want to pin a role or a task ID. Whatever you type after the command
  goes to the agent as-is.

| You say / type | What the agent does | Command |
|---|---|---|
| "We need to build X" | The dispatcher writes the task sheet and tells you the task ID | `/iam-gm <what you want>` |
| "Give it to dev-01" | Records who builds and who verifies | `/iam-kickoff <executor-ID>` |
| "You are dev-01" | The executor reads its task sheet, then starts or waits | `/iam-worker init <executor-ID>` |
| "Accept it" | The verifier runs the acceptance command and signs pass or fail | `/iam-review [task-id]` |
| "What's the status?" | Read-only look at progress and blockers | `/iam-status` |
| "Clean up dead tasks" | Cancel, archive, hand over the dispatch right | `/iam-config` |
| "Check for updates / update the iam skill" | Read-only version check, then update after you confirm | `/iam-update` |
| "Hand the unfinished parts of this plan to someone else" | The dispatcher splits it into tasks and assigns them, without building | `/iam-gm` |

### Window by window: what you actually type

**Window 1 — the dispatcher (PM)**

The PM window does three things:

1. Make this window the dispatcher: type `/iam-gm`
2. Then just say what you want in that window, for example

   > We need two-factor auth on the login page. The acceptance command is `npm run test:auth`. When it's
   > done you can log in by scanning a code on the login page; don't touch the sign-up flow.

   It talks it through with you, writes the task sheet, tells you the task ID (e.g. `T-20261211-01`) and
   stops.
3. Happy with it? Hand the work out: type `/iam-kickoff dev-01`

   It records who builds and who verifies (the verifier defaults to `verify-01`) and tells you what to
   type in the next window.

After that the PM window is where you watch progress (`/iam-status`) and clean up dead tasks
(`/iam-config`).

**Window 2 — the executor**

1. Type `/iam-worker init dev-01` to claim the identity. If a task is waiting for it, it starts
   building.
2. When it says "no task", the work hasn't been handed out yet. Just ask it:

   > Check whether there's a new task for you

   It looks again; by default it also waits in the background on its own.

**Window 3 — the verifier**

Type `/iam-review T-012`, or just say "accept it". It runs the acceptance command once: pass → signed
done; fail → sent back to the executor to fix.

Keep these windows open side by side — they all read the same records in the repo, so they cannot drift
apart.

### How one task goes through

In the picture below the left column is you and the other three are the agents. **All you do is type or
say the lines on the right** — they take it from there:

```
  You                 Dispatcher                 Executor                 Verifier
  |                 |                 |                 |
  |---------------->|                 |                 |   you type /iam-gm: this window is the dispatcher
  |---------------->|                 |                 |   you say: "we need two-factor auth on the login page..."
  |<----------------|                 |                 |   dispatcher: task sheet ready, ID T-012
  |                 |                 |                 |
  |---------------->|                 |                 |   you type /iam-kickoff dev-01
  |                 |---------------->|                 |   dispatcher hands the work out
  |                 |                 |                 |
  |-----------------+---------------->|                 |   another window: you type /iam-worker init dev-01
  |<----------------+-----------------|                 |   executor: built it, ready for review
  |                 |                 |                 |
  |-----------------+-----------------+---------------->|   a third window: you type /iam-review T-012
  |<----------------+-----------------+-----------------|   verifier: pass, signed Done
  |                 |                 |<----------------|   fail: sent back to the executor to fix
```

The task sheet spells out four things: what to do, what "done" means, what not to touch, how to verify.

The status moves along: `Pending → Dispatched → In Progress → Awaiting Review → Done`.

Each role can live in its own window with a different agent — the expensive one directs, the cheap ones
build. They all read and write the same records in the repo.

## Which clients it supports

Install once; every client points at the same copy — no per-project copies to keep in sync.

| Client | Skill entry | Slash commands |
|---|---|---|
| Shared `.agents` root (Qoder, Codex-compatible hosts, GitHub Copilot, Cursor, …) | `~/.agents/skills/iam` | – |
| Claude Code | `~/.claude/skills/iam` | `~/.claude/commands/iam-*.md` |
| Zcode | `~/.zcode/skills/iam` | – |
| Gemini CLI | `~/.gemini/skills/iam` | `~/.gemini/commands/iam-*.toml` |
| OpenCode | `~/.config/opencode/skills/iam` | `~/.config/opencode/commands/iam-*.md` |
| Codex CLI | pointer in `~/.codex/AGENTS.md` | – |

Clients without slash commands work the same way — just talk.

## What's new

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

```
iam/SKILL.md        entry the agent reads
AGENTS.md           the rules, in one place
ROLES.md            role cards: what each role may and may not do
templates/          task sheet and other templates
tools/              ledger tool and installer
commands/           the seven /iam-* commands (incl. /iam-init-project)
docs/               requirements and design notes
```

## Going deeper

- `AGENTS.md` — the full rules.
- `ROLES.md` — the role cards.
- `DEPLOY-README.md` — enable iam in any project (two paths + optional tool) and how they differ.
- `PROMPT.md` — the copy-paste prompt for the plain-prompt mode (Chinese and English versions).
- `docs/需求.md` — requirements and clauses.
- `docs/冷启动流程设计.md` — the end-to-end flow from a cold start.

## License

Apache-2.0. See [LICENSE](./LICENSE).
