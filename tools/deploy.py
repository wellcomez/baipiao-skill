#!/usr/bin/env python3
"""Project-level deployer for the iam multi-agent collaboration protocol.

Difference from install.py:
  tools/install.py installs the protocol at *user* level (one canonical copy plus host links).
  This deployer works at *project* level: it wires a target project to the installed skill with
  an AGENTS.md pointer and native skill symlinks. It never copies the protocol unit into the
  project, never creates the ledger, and never writes command / prompt files.

The single cross-agent convention is the project-root AGENTS.md — nearly every coding agent
reads it. Hosts with a native `skills/` layout additionally get an absolute symlink
`<host>/skills/iam` -> `<installed skill>/iam`. Hosts without a native `skills/` layout are
supported by the AGENTS.md pointer alone; deploy does not create directories or file references
for them.

Deployment is normally agent-led (see PROMPT.md or the /iam-init-project skill). This tool is
an OPTIONAL helper for deterministic symlink creation, status queries and scripting / CI. The
ledger (.iamdb/) is created by /iam-init-project (or the pure-prompt path), never by this tool.

What it writes into the target project (all reversible by hand):
  AGENTS.md                   a managed pointer block (appended; existing text preserved)
  <host>/skills/iam           absolute symlinks into the installed skill, for selected hosts
  .deploy-manifest.json       deploy bookkeeping (version / source / what was created)

Supported symlink hosts (native `skills/` layout):
  claude, workbuddy, gemini, opencode, shared (.agents/), zcode
No command files, no prompt files, no agent-specific instruction files, no protocol copy,
no ledger, no uninstall.

Examples:
  python3 tools/deploy.py                          # from the project root
  python3 tools/deploy.py --target /path/to/project
  python3 tools/deploy.py --only claude,workbuddy   # only these hosts get native symlinks
  python3 tools/deploy.py --dry-run --json --target /path/to/project
  python3 tools/deploy.py --status --target /path/to/project
  python3 tools/deploy.py --no-native              # AGENTS.md pointer only

Evidence: "measured" = checked on this machine this run; "planned" = would be written.
"""

from __future__ import annotations

import argparse
import optional_skills
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

UNIT = Path(__file__).resolve().parent.parent          # installed protocol source (read-only)
VERSION = (UNIT / "VERSION").read_text(encoding="utf-8").strip()

MANIFEST_NAME = ".deploy-manifest.json"                 # at project root, deploy bookkeeping
BEGIN = "<!-- iam:deploy:begin (managed by tools/deploy.py) -->"
END = "<!-- iam:deploy:end -->"
# Either author may open the block: the tool (--no-pointer absent) or the agent
# (--no-pointer, semantic placement, marker text "(agent-authored)"). Both are
# valid pointers; --status says which.
POINTER_RE = re.compile(r"<!--\s*iam:deploy:begin(?:\s*\(([^)]*)\))?\s*-->")

# key, config dir (relative to project root), skill subdir
# Only hosts with a native skills/ layout are listed here.
NATIVE = [
    ("shared",    ".agents",          "skills"),
    ("claude",    ".claude",          "skills"),
    ("workbuddy", ".workbuddy",       "skills"),
    ("gemini",    ".gemini",          "skills"),
    ("opencode",  ".config/opencode", "skills"),
    ("zcode",     ".zcode",           "skills"),
]

# These agents are supported by the universal AGENTS.md pointer; no host dirs/files are written.
NO_NATIVE_AGENTS = ["codebuddy", "qoder", "copilot", "cursor"]

DRY = False


class Fail(Exception):
    def __init__(self, msg: str, code: int = 2):
        super().__init__(msg)
        self.code = code


def say(msg: str = "") -> None:
    print(msg)


def strip_block(text: str, begin: str, end: str) -> str:
    pattern = re.compile(re.escape(begin) + r".*?" + re.escape(end) + r"\n?", re.S)
    return pattern.sub("", text).rstrip("\n")


def pointer_state(text: str) -> dict:
    """Locate the AGENTS.md iam block and report who wrote it.

    The tool writes '(managed by tools/deploy.py)'; an agent running the prompt
    path writes '(agent-authored)'. Both count as a pointer — without this, a
    perfectly wired project reports pointer=false just because a human-like
    agent placed the section itself.
    """
    m = POINTER_RE.search(text)
    if not m:
        return {"present": False, "kind": "none"}
    note = (m.group(1) or "").strip()
    if note.startswith("managed by"):
        kind = "managed"
    elif note == "agent-authored":
        kind = "agent-authored"
    else:
        kind = note or "unknown"
    return {"present": True, "kind": kind}


def pointer_block(target: Path) -> str:
    u = str(UNIT)
    return (
        f"{BEGIN}\n"
        "## Multi-agent collaboration (iam) — enabled in this project\n\n"
        f"The iam skill is installed at `{u}/iam/SKILL.md` (the entry point; it holds no criteria).\n"
        "Any agent can use it — no host detection. Before you start, dispatch, execute, verify or\n"
        "report status on any task:\n\n"
        f"1. Open `{u}/iam/SKILL.md`.\n"
        f"2. Run `python3 {u}/tools/collab.py --whoami <ID>` with `<ID>` = `<role>-<name>`\n"
        "   (e.g. `GM-xiaoli`, `dev-piggy`, `qa-zhang`). Its output is the authoritative constraint:\n"
        "   identity, task, red lines, required reading, acceptance commands and steps.\n\n"
        "Task books and the ledger live in `.iamdb/` (initialize the project with /iam-init-project\n"
        "if missing). No slash command is required — plain phrases work: \"we need X / start a task\"\n"
        "→ define; \"dispatch it\" → dispatch; \"you are dev-yihao\" → execute; \"accept it\" → verify;\n"
        "\"what's the status\" → status; \"clean up dead tasks\" → config. Never hand-edit the ledger\n"
        "or `.iamdb/collab-files.txt`; write only via the tool. Do not edit this block (managed by\n"
        "tools/deploy.py).\n"
        f"{END}"
    )


def is_junction(path: Path) -> bool:
    checker = getattr(os.path, "isjunction", None)
    if checker is None:
        return False
    try:
        return checker(path)
    except OSError:
        return False


def link_kind(path: Path) -> str:
    if path.is_symlink():
        return "symlink"
    if is_junction(path):
        return "junction"
    if path.is_dir():
        return "dir"
    if path.exists():
        return "file"
    return "missing"


def link_report(path: Path, expect: Path) -> dict:
    """Entry type plus target health — a symlink can be dangling or point elsewhere."""
    kind = link_kind(path)
    if kind == "symlink":
        try:
            resolved = path.resolve(strict=False)
            exists = (path / "SKILL.md").is_file() if path.is_dir() else False
            return {"skill": kind, "target": str(resolved),
                    "target_exists": exists,
                    "on_target": path.resolve() == expect.resolve()}
        except (OSError, RuntimeError):
            return {"skill": kind, "target": None, "target_exists": False, "on_target": False}
    return {"skill": kind}


def points_to(link: Path, target: Path) -> bool:
    try:
        return link.resolve() == target.resolve()
    except (OSError, RuntimeError):
        return False


def is_absolute_link(path: Path) -> bool:
    """True when the entry stores an absolute target (junctions always do)."""
    if is_junction(path):
        return True
    try:
        return os.path.isabs(os.readlink(path))
    except OSError:
        return False


def make_link(src: Path, dst: Path) -> str:
    """Create an ABSOLUTE symlink into the installed skill. No copy fallback.

    install.py already links absolutely; deploy.py used to build a relative path, which
    across filesystems degenerates into ladders like
    `../../../../../../../../home/z/.iam/protocol/iam` — unreadable, and silently
    re-pointing at the wrong place if the project moves to another depth. The source is
    a fixed, machine-global location (`~/.iam/protocol`), so the target must be absolute.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    target = str(src)
    try:
        os.symlink(target, dst, target_is_directory=True)
        return "symlink"
    except (OSError, NotImplementedError) as exc:
        if os.name != "nt":
            raise Fail(f"cannot create symlink {dst} -> {target}: {exc}") from exc
    # Windows: symlink creation may be blocked (no developer mode / privilege).
    # Fall back to a directory junction — no elevation needed, resolves the same.
    proc = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
        capture_output=True, text=True)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or "mklink failed"
        raise Fail(f"cannot create symlink or junction {dst} -> {src}: {detail}")
    return "junction"


def drop_any(path: Path) -> None:
    kind = link_kind(path)
    if kind in ("symlink", "junction"):
        try:
            os.unlink(path)
        except OSError:
            os.rmdir(path)
    elif kind == "dir":
        shutil.rmtree(path)
    elif kind == "file":
        path.unlink()


def relink(src: Path, dst: Path) -> str:
    """Point an existing entry at src without a moment where the link is missing.

    The new link is built beside dst and swapped in with os.replace(); on platforms
    that cannot replace a directory link (Windows junctions) it falls back to
    delete-then-create.
    """
    staged = dst.with_name(dst.name + ".iam-new")
    if staged.is_symlink() or staged.exists():
        drop_any(staged)
    kind = make_link(src, staged)
    try:
        os.replace(staged, dst)
        return kind
    except OSError:
        if staged.is_symlink() or staged.exists():
            drop_any(staged)
        drop_any(dst)
        return make_link(src, dst)


def load_manifest(project_root: Path) -> dict:
    p = project_root / MANIFEST_NAME
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return {}


def save_manifest(project_root: Path, data: dict) -> None:
    if DRY:
        return
    (project_root / MANIFEST_NAME).write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def inject_agents_md(target: Path) -> dict:
    path = target / "AGENTS.md"
    old = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    # A hand-written (agent-authored) block is left alone: replacing it would throw
    # away the agent's semantic placement, and appending would duplicate the section.
    if BEGIN not in old and pointer_state(old)["present"]:
        return {"state": "kept (agent-authored)"}
    base = strip_block(old, BEGIN, END)
    new = (base + "\n\n" if base.strip() else "") + pointer_block(target) + "\n"
    if old == new:
        return {"state": "unchanged"}
    if DRY:
        return {"state": "planned", "created": not path.exists()}
    path.write_text(new, encoding="utf-8", newline="\n")
    return {"state": "ok", "created": not path.exists()}


def install_native(target: Path, force: bool, only: set[str] | None = None) -> dict:
    """Create native skill symlinks only for selected hosts with a skills/ layout."""
    results: dict[str, dict] = {}
    src_skill = UNIT / "iam"
    known = {key for key, *_ in NATIVE}

    if only:
        for key in sorted(only - known):
            results[key] = {"state": "no-native-layout"}

    for key, cfg, skill_sub in NATIVE:
        if only is not None and key not in only:
            results[key] = {"state": "not-selected"}
            continue

        cfg_path = target / cfg
        dst = cfg_path / skill_sub / "iam"
        if not cfg_path.is_dir():
            if only is None:
                results[key] = {"state": "host-not-present"}
                continue
            if DRY:
                results[key] = {"state": "planned-mkdir", "skill": "planned"}
                continue
            cfg_path.mkdir(parents=True, exist_ok=True)

        kind = link_kind(dst)
        if kind in ("symlink", "junction") and points_to(dst, src_skill):
            if kind == "symlink" and not is_absolute_link(dst):
                # Right target, wrong style: written by an older deploy as a relative
                # ladder. Same target, so no --force needed — rewrite it absolutely.
                if DRY:
                    results[key] = {"skill": "planned-relink-absolute"}
                else:
                    results[key] = {"skill": relink(src_skill, dst),
                                    "converted_from": "relative"}
            else:
                results[key] = {"skill": "unchanged", "kind": kind}
        elif kind in ("symlink", "junction"):
            # Stale link from an earlier deploy that pointed at a different source.
            # It is deploy's own artifact, so re-point it automatically — no --force
            # needed. This is exactly the "switch the source directory" case that
            # used to be reported as foreign-skip and never updated.
            if DRY:
                results[key] = {"skill": "planned-relink"}
            else:
                results[key] = {"skill": relink(src_skill, dst)}
        elif kind == "missing":
            results[key] = {"skill": "planned" if DRY else make_link(src_skill, dst)}
        elif force:
            if DRY:
                results[key] = {"skill": "planned-replace"}
            elif kind == "dir":
                # A real copy: it has to go before a link can take its name.
                shutil.rmtree(dst)
                results[key] = {"skill": make_link(src_skill, dst)}
            else:
                results[key] = {"skill": relink(src_skill, dst)}
        else:
            results[key] = {"skill": "foreign-skip"}

    return results


def verify(target: Path, coord: str) -> dict:
    """Local smoke only (executor-side): selftest + identity check. Not the acceptance form."""
    py = UNIT / "tools" / "collab.py"
    import subprocess
    selftest = subprocess.run([sys.executable, str(py), "--selftest"],
                              capture_output=True, text=True, cwd=str(target))
    whoami = subprocess.run([sys.executable, str(py), "--project-root", str(target),
                             "--whoami", coord], capture_output=True, text=True, cwd=str(target))
    return {
        "selftest": {"exit": selftest.returncode,
                     "tail": (selftest.stdout + selftest.stderr).strip()[-400:]},
        "whoami": {"exit": whoami.returncode,
                   "tail": (whoami.stdout + whoami.stderr).strip()[-400:]},
    }


HOST_DIRS = [cfg for _, cfg, _ in NATIVE]


def scan_site(target: Path) -> dict:
    """Read-only snapshot of the target project."""
    return {
        "agents_md": (target / "AGENTS.md").is_file(),
        "host_dirs": [d for d in HOST_DIRS if (target / d).is_dir()],
        "source_present": (UNIT / "iam" / "SKILL.md").is_file(),
        "ledger_present": (target / ".iamdb" / "collab-files.txt").is_file(),
    }


def build_agent_prompt(target: Path, args, site: dict) -> str:
    """Site-tailored, self-contained prompt for a strong agent to finish deployment itself.

    The tool handles deterministic symlinks. The agent only writes the universal AGENTS.md
    pointer at a sensible place; no agent-specific instruction files are created or edited.
    """
    src = UNIT
    dest = str(target)
    existing_hosts = "\n".join(f"  - `{d}`" for d in site["host_dirs"]) or "  - (none detected)"
    source_state = "installed at `{src}`".format(src=src) if site["source_present"] \
        else "not found at `{src}` — follow step 1 to obtain the installed skill".format(src=src)
    ledger_state = ("already initialized (DO NOT touch it)" if site["ledger_present"]
                    else "not initialized (do NOT initialize it in this deployment)")
    agents_md_state = "yes" if site["agents_md"] else "no (create it)"
    return f"""# Enable the iam multi-agent collaboration protocol in this project

You are this project's coding agent. Complete the deployment below **using your own judgement**.
The tool creates native skill symlinks; you write only the universal AGENTS.md pointer.

Optional chat: {"already selected" if args.with_agent_comm else "offer Agent Comm alongside host selection, off by default"}.
If selected, append `--with-agent-comm` to the deployment command below. When using
`--no-pointer`, also add a separate Agent Comm hint in AGENTS.md for pointer-only
hosts, referring to `~/.agent-comm/client/SKILL.md` only after successful installation.
Leave IAM's managed block independent. No chat setup when declined.

## Site snapshot (scanned by `tools/deploy.py --prompt`)
- Project root: `{dest}`
- Installed skill source (read-only): `{src}`
- AGENTS.md present: {agents_md_state}
- Symlink-capable host dirs already present:
{existing_hosts}
- Skill source: {source_state}
- Ledger: {ledger_state}

## Steps

0. **Scope — ASK THE USER which agents to support, before touching anything.** This is a requirement
   decision, not a technical detail. Candidates with a native `skills/` layout (the key in
   parentheses is what you pass to `--only` later): Claude Code (`claude`), WorkBuddy
   (`workbuddy`), Gemini CLI (`gemini`), OpenCode (`opencode`), generic `.agents/` (`shared`),
   Zcode (`zcode`) — plus an **"all agents"** option meaning every one of these keys.

   CodeBuddy, Qoder, GitHub Copilot, Cursor and similar tools are already supported by the
   universal AGENTS.md pointer. Do **not** create directories or file references for them.

   **Hard rule: you yourself are always in.** Determine which agent you are currently running as,
   mark that one selected by default, and do NOT let the user unselect it. Everything else is the
   user's choice.

   **Scope discipline:** create directories and symlinks ONLY for selected symlink-capable hosts.
   For unselected hosts, do not modify anything — even if their config directory already exists.

1. **Deterministic part — hand it to the tool.** It creates one absolute **symlink** per selected
   host at `<host>/skills/iam`, pointing at `{src}/iam`. It does NOT copy the protocol, create the
   ledger, write command / prompt files, or uninstall anything. Run:

   ```
   python3 {src}/tools/deploy.py --target {dest} --only <keys> --no-pointer --no-verify
   ```

   `<keys>` = comma-separated host keys from step 0. If the user chose "all agents", list all six
   explicitly (`shared,claude,workbuddy,gemini,opencode,zcode`) — do NOT omit `--only`: without it
   the tool only wires hosts whose config dir already exists in the project, so it may create no
   links at all. `--no-pointer` leaves AGENTS.md to step 2. `--no-verify` skips the tool's own
   smoke check, which runs `--whoami` and needs a ledger this deployment does not touch — you do
   the checks in step 4 yourself. Do **NOT** pass `--no-native`: the tool is the reliable symlink
   maker; hand-built entries tend to end up as copies.

   **Where the protocol source comes from — do not guess.** The source is the single *installed*
   iam skill on this machine; its canonical location is `~/.iam/protocol/`. In order: (a) if you
   already loaded the iam skill, resolve the `iam/SKILL.md` you read — the unit it points at is the
   source; (b) otherwise use `~/.iam/protocol/` if it has `tools/deploy.py` + `iam/SKILL.md`;
   (c) otherwise prefer Git: `git clone https://github.com/wellcomez/baipiao-skill.git
   ~/.iam/protocol` (or `gh repo clone wellcomez/baipiao-skill ~/.iam/protocol`) — install it at
   that fixed path, NOT inside the project and NOT in a temp dir; it must stay there because every
   link points at it. Only fall back to other means if git/gh are unavailable. Do NOT treat an
   arbitrary local dir that merely has `tools/deploy.py` as the source — it may be an outdated copy.
   Do NOT copy the protocol into the project. Confirm `tools/deploy.py` and `iam/SKILL.md` first.

   **The ledger is out of scope in this deployment.** The ledger is `{dest}/.iamdb/collab-files.txt`
   plus `.iamdb/`.
   - If `{dest}/.iamdb/collab-files.txt` already exists (even if it looks like an old layout): do
     nothing. Do not `cp` an old manifest anywhere, do not re-initialize, do not hand-edit, and do
     not migrate the layout. Report "ledger already present, left untouched".
   - Only if the manifest is genuinely missing and you judge initialization necessary, run
     `python3 {src}/tools/collab.py --project-root {dest} --init --coord <ID> --authorizer <name>` —
     and **ask the user first** for the dispatcher ID (`<role-prefix>-<name>`) and the authorizer
     name. These are identity / authorization parameters; never invent them. The tool refuses to
     re-initialize a project that already has a manifest; do not work around it.
   - Wiring a project (AGENTS.md + symlinks) and initializing a ledger are two separate things;
     this step does not need the ledger.

2. **Semantic part — write only AGENTS.md yourself.** Create it if missing; otherwise read it and
   insert a concise iam section at the semantically right place (near existing project conventions
   / workflow rules, not mechanically appended if a better home exists). Do **not** create or edit
   `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `.github/copilot-instructions.md`, `.windsurfrules`,
   `.trae/` rules or any other agent-specific instruction file for this deployment. AGENTS.md is
   the universal pointer; if agent-specific files already exist, leave them unchanged.

   The section must say: the entry is the installed iam skill (`iam/SKILL.md`); its absolute path
   can differ per machine, so resolve it from a skill you have loaded rather than hardcoding a
   machine path. Before starting / dispatching / executing / verifying / reporting status on any
   task, run `--whoami <ID>` as the skill directs (`<ID>` = `<role>-<name>`, e.g. `GM-xiaoli`,
   `dev-piggy`, `qa-zhang`). State clearly that criteria come from `--whoami` output and must not
   be invented, and that plain phrases enter each state: "we need X / start a task" (define),
   "dispatch it" (dispatch), "you are dev-yihao" (execute), "accept it" (verify), "what's the status"
   (status).

   Wrap the section in these two HTML-comment markers (write them verbatim; they are invisible
   once rendered, which is the point — they only help a later run locate the block):

   ```
   <!-- iam:deploy:begin (agent-authored) -->
   ... your section ...
   <!-- iam:deploy:end -->
   ```

   If the two comment lines go missing while you copy this prompt (some viewers strip HTML
   comments), rebuild them from the marker text `iam:deploy:begin (agent-authored)` and
   `iam:deploy:end`, wrapped in `<!--` and `-->`. `--status` expects this exact author note:
   the tool's own block says `(managed by tools/deploy.py)`; yours must say `(agent-authored)`.

3. **Native skill entries — already installed by the tool in step 1; verify, do not redo.** A
   paragraph in AGENTS.md tells an agent the protocol exists; the symlink in the host's skills dir
   is what lets it load iam. Step 1 created one absolute symlink per selected host:
   `.claude/skills/iam/`, `.workbuddy/skills/iam/`, `.gemini/skills/iam/`,
   `.config/opencode/skills/iam/`, `.agents/skills/iam/`, `.zcode/skills/iam/`.

   Verify with:

   ```
   python3 {src}/tools/deploy.py --target {dest} --status --json
   ```

   Every selected host must report `"skill": "symlink"`. If one reports `"missing"`, re-run the
   tool. If it reports `"dir"`, it is a COPY — delete it and re-run with `--force`.
   **`"symlink"` alone is not enough:** `--status` also reports `"target_exists"` (target really
   present, with SKILL.md), `"on_target"` (points at this run's source) and `"target"` (resolved
   path). All three must hold: `target_exists: true`, `on_target: true`, and `target` must equal
   `{src}/iam`. Any mismatch (dangling link, or pointing at an old/different source) is a failure —
   re-run step 1: the tool automatically re-points a stale link at the current source, so `--force`
   is NOT needed. As a cross-check you may resolve each selected host directly:

   ```
   readlink -f {dest}/<host>/skills/iam
   ```

   The output must equal `{src}/iam`. Also check that `find . -maxdepth 4
   -type d -name iam -not -path './docs/*'` prints nothing (a directory copy means a second
   protocol copy — remove it and re-run with `--force`). `find . -maxdepth 4 -type l -name iam`
   must list every selected entry; extra links are fine as long as they are not yours — a project
   may already carry an iam link for a host the user did not select, or a stale link pointing at
   an old path. Leave those alone, do not delete them, and name them in the report instead of
   failing the check. Never copy `iam/` into a host dir. No command/prompt entries are written
   here.

4. **Verify — local smoke only.** Do not create tasks, dispatch, or accept on the user's behalf.

   - `python3 {src}/tools/collab.py --selftest` (expect all passed)
   - `python3 {src}/tools/deploy.py --target {dest} --status --json` — every selected symlink
     host's `"skill"` must be `"symlink"`; unselected hosts must be `"not-selected"`. Then apply
     the `readlink -f` target check from step 3 to every selected host.
   - `"agents_md"` must report `"pointer": true` with `"pointer_kind": "agent-authored"` (your
     hand-written block). `"pointer_kind": "none"` means the markers did not land — fix step 2,
     it is not a link failure.
   - Run `--whoami` ONLY if `{dest}/.iamdb/collab-files.txt` exists. If this deployment left the
     ledger untouched or it does not exist, skip `--whoami` — its failure is NOT a deployment
     failure. Do not initialize a ledger just to make this check pass.
   - Re-read AGENTS.md: is the section in a reasonable place, and does it conflict with rules?

5. **Report.** State which agents you ended up supporting (including yourself), which were left
   out at the user's choice, the link type of each skill entry (symlink / copy) with the key
   `--status --json` output AND each `readlink -f` result, the ledger status (already present and
   untouched / not initialized / initialized with the ID the user supplied), the paths you
   created/modified, the commands you ran with their exit codes, and anything left over.

## Boundaries
- Do not touch business code. Do not hand-edit, copy, migrate, or initialize the ledger
  (`.iamdb/` / `.iamdb/collab-files.txt`) unless step 1's explicit exception applies.
- Do not restate protocol criteria in AGENTS.md — `--whoami` is the sole source.
- Do not create tasks, dispatch, or accept work for the user.
- Do not create or edit agent-specific instruction files for this deployment.
- The inserted section must carry the `iam:deploy:begin/end` markers above.
"""


def cmd_prompt(args) -> int:
    target = Path(args.target).expanduser().resolve()
    if not target.is_dir():
        raise Fail(f"target project does not exist: {target}")
    site = scan_site(target)
    prompt = build_agent_prompt(target, args, site)
    if args.json:
        print(json.dumps({"target": str(target), "source": str(UNIT), "site": site,
                          "prompt": prompt}, indent=2, ensure_ascii=False))
    else:
        say(prompt)
    return 0


def cmd_deploy(args) -> int:
    global DRY
    DRY = args.dry_run
    target = Path(args.target).expanduser().resolve()
    if not target.is_dir():
        raise Fail(f"target project does not exist: {target}")

    summary = {
        "target": str(target), "source": str(UNIT), "version": VERSION,
        "dry_run": DRY,
        "agents_md": ({"state": "skipped (--no-pointer, agent writes it)"} if args.no_pointer
                      else inject_agents_md(target)),
    }
    if not args.no_native:
        only = None
        if getattr(args, "only", None):
            only = {k.strip() for k in args.only.split(",") if k.strip()}
        summary["native"] = install_native(target, args.force, only)

    data = {
        "protocol_version": VERSION,
        "source": str(UNIT),
        "coord": args.coord,
        "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "native": summary.get("native", {}),
        "agents_md": str(target / "AGENTS.md"),
    }
    save_manifest(target, data)

    if not DRY and args.verify:
        summary["verify"] = verify(target, args.coord)

    chat_ok = optional_skills.include_chat(summary, UNIT, args, target)
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        tag = "dry-run" if DRY else "ok"
        say(f"[{tag}] iam v{VERSION} -> {target}")
        say(f"  source    {UNIT}")
        say(f"  AGENTS.md {summary['agents_md'].get('state', '-'):<14} {target / 'AGENTS.md'}")
        for key, ent in summary.get("native", {}).items():
            if ent.get("state") in ("host-not-present", "not-selected", "no-native-layout"):
                say(f"  {key:<9} {ent['state']} (skipped)")
            else:
                bits = " ".join(f"{k}={v if isinstance(v, str) else '...'}" for k, v in ent.items())
                say(f"  {key:<9} {bits}")
        if "verify" in summary:
            v = summary["verify"]
            say(f"  verify    selftest exit={v['selftest']['exit']}  whoami exit={v['whoami']['exit']}")
        say("")
        say("Use it: open this project and say \"we need X\" / \"dispatch it\" / \"you are dev-yihao\" / \"accept it\".")
    return 0 if chat_ok else 1


def cmd_status(args) -> int:
    target = Path(args.target).expanduser().resolve()
    agents_md = target / "AGENTS.md"
    manifest = load_manifest(target)
    recorded = manifest.get("native") or {}
    rows = {
        "target": str(target),
        "version": manifest.get("protocol_version"),
        "source": {"present": (UNIT / "iam" / "SKILL.md").is_file(), "path": str(UNIT)},
        "agents_md": {"present": agents_md.is_file(),
                      "pointer": False, "pointer_kind": "none"},
        "ledger": {"manifest": (target / ".iamdb" / "collab-files.txt").is_file(),
                   "root": (target / ".iamdb").is_dir()},
        "no_native_layout": list(NO_NATIVE_AGENTS),
        "native": {},
    }
    if rows["agents_md"]["present"]:
        st = pointer_state(agents_md.read_text(encoding="utf-8", errors="replace"))
        rows["agents_md"].update(pointer=st["present"], pointer_kind=st["kind"])

    for key, cfg, skill_sub in NATIVE:
        ent = recorded.get(key) or {}
        if ent.get("state") == "not-selected":
            rows["native"][key] = {"state": "not-selected"}
        else:
            rows["native"][key] = link_report(target / cfg / skill_sub / "iam", UNIT / "iam")

    for key, ent in recorded.items():
        if key not in rows["native"] and ent.get("state") == "no-native-layout":
            rows["native"][key] = {"state": "no-native-layout"}

    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        say(f"target: {target}")
        say(f"source: {'yes' if rows['source']['present'] else 'no'}  {UNIT}")
        say(f"AGENTS: {'yes' if rows['agents_md']['present'] else 'no'}  pointer={rows['agents_md']['pointer_kind']}")
        say(f"ledger: manifest={'yes' if rows['ledger']['manifest'] else 'no'} root={'yes' if rows['ledger']['root'] else 'no'}")
        say(f"AGENTS.md-only agents: {', '.join(NO_NATIVE_AGENTS)}")
        for key, ent in rows["native"].items():
            say(f"  {key:<9} {ent}")
    return 0


def main(argv=None) -> int:
    global UNIT
    parser = argparse.ArgumentParser(
        prog="deploy.py",
        description="Wire a target project to the installed iam skill via AGENTS.md and symlinks.")
    parser.add_argument("--target", default=os.getcwd(),
                        help="target project root (default: cwd)")
    parser.add_argument("--source", metavar="DIR", default=None,
                        help="installed iam skill source directory (default: deploy.py's unit; "
                             "use '.' for the current directory)")
    parser.add_argument("--coord", default="GM-lead",
                        help="ID of the dispatcher, used only by --verify (default: GM-lead)")
    parser.add_argument("--only", metavar="KEYS", default=None,
                        help="comma-separated host keys for native symlinks (e.g. claude,workbuddy); "
                             "selected hosts get their config dir created if missing, unselected ones "
                             "are left untouched. Known keys: "
                             + ",".join(key for key, *_ in NATIVE))
    parser.add_argument("--no-native", action="store_true",
                        help="skip native skill symlink entries (AGENTS.md still written)")
    parser.add_argument("--no-pointer", action="store_true",
                        help="skip AGENTS.md pointer injection (let the agent edit the file)")
    parser.add_argument("--prompt", action="store_true",
                        help="emit a site-tailored deployment prompt for an agent, write nothing")
    parser.add_argument("--verify", dest="verify", action="store_true", default=True,
                        help="run local smoke check after deploy (default)")
    parser.add_argument("--no-verify", dest="verify", action="store_false",
                        help="skip local smoke check")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, write nothing")
    parser.add_argument("--force", action="store_true", help="replace an existing non-skill entry")
    parser.add_argument("--status", action="store_true", help="show deployment state")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    optional_skills.add_options(parser)
    args = parser.parse_args(argv)
    try:
        if args.source:
            src = Path(args.source).expanduser().resolve()
            if not (src / "iam" / "SKILL.md").is_file():
                raise Fail(f"skill source does not contain iam/SKILL.md: {src}")
            UNIT = src
        elif args.status:
            recorded = load_manifest(Path(args.target).expanduser().resolve()).get("source")
            if recorded:
                UNIT = Path(recorded).expanduser().resolve()

        if args.prompt:
            return cmd_prompt(args)
        if args.status:
            return cmd_status(args)
        return cmd_deploy(args)
    except Fail as exc:
        print(f"[RED] {exc}", file=sys.stderr)
        return exc.code
    except OSError as exc:
        print(f"[RED] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
