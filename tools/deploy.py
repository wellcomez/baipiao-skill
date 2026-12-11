#!/usr/bin/env python3
"""Project-level deployer for the iam multi-agent collaboration protocol.

Why this exists (and how it differs from install.py):
  tools/install.py installs the protocol at *user* level, probes six hard-coded host
  config dirs, and deliberately never touches the project. Agents it does not know
  (WorkBuddy, Trae, CodeBuddy, or anything new) get nothing.

  This deployer works the other way round: it makes the protocol a self-contained part
  of the *target project*. The single cross-agent convention is the project-root
  AGENTS.md — nearly every coding agent reads it. So everything reachable from there
  works under any agent, with no host detection. Native skills/commands entries are a
  best-effort bonus for hosts whose config dir already exists in the project.

  Deployment is normally agent-led (see PROMPT.md or the /iam-init-project skill) — an agent
  probes for git/gh, clones the repo if needed, writes the symlinks and instruction entries
  semantically. This tool is an OPTIONAL helper, valued mainly for the things an agent does
  less reliably: precise uninstall (manifest-tracked rollback), status queries, and
  deterministic scripting / CI. It can still do a full deployment in one shot if wanted.

What it writes into the target project (all reversible, all recorded in a manifest):
  docs/agent-collab/          self-contained protocol unit (a copy of this repo's content)
  AGENTS.md                   a managed pointer block (appended; existing text preserved)
  tools/collab-files.txt      project manifest (written by the protocol's own collab.py --init)
  docs/collab/                ledger skeleton (agents/ tasks/ decisions/ archive/)
  <host>/skills/iam           native skill entries for hosts present in the project
  <host>/commands/iam-*       native slash commands (md / toml / prompt)

Examples:
  python3 tools/deploy.py                       # from the project root
  python3 tools/deploy.py --target /path/to/project
  python3 tools/deploy.py --dry-run --json --target /path/to/project
  python3 tools/deploy.py --status --target /path/to/project
  python3 tools/deploy.py --uninstall --target /path/to/project
  python3 tools/deploy.py --no-native              # AGENTS.md + unit + ledger only

Evidence: "measured" = checked on this machine this run; "planned" = would be written.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

UNIT = Path(__file__).resolve().parent.parent          # protocol source = this repo
VERSION = (UNIT / "VERSION").read_text(encoding="utf-8").strip()

UNIT_REL = "docs/agent-collab"                          # where the unit lands in a project
MANIFEST_NAME = ".deploy-manifest.json"                 # inside the copied unit
BEGIN = "<!-- iam:deploy:begin (managed by tools/deploy.py) -->"
END = "<!-- iam:deploy:end -->"
COPILOT_BEGIN = "<!-- iam:copilot:begin (managed by tools/deploy.py) -->"
COPILOT_END = "<!-- iam:copilot:end -->"

# key, config dir (relative to project root), skill subdir|None, cmd dir|None, cmd fmt|None, always
NATIVE = [
    ("shared",    ".agents",          "skills",   None,       None,     False),
    ("claude",    ".claude",          "skills",   "commands", "md",     False),
    ("workbuddy", ".workbuddy",       "skills",   None,       None,     False),
    ("codebuddy", ".codebuddy",       None,       "commands", "md",     False),
    ("gemini",    ".gemini",          "skills",   "commands", "toml",   False),
    ("opencode",  ".config/opencode", "skills",   "commands", "md",     False),
    ("qoder",     ".qoder",           None,       "commands", "md",     False),
    ("zcode",     ".zcode",           "skills",   "commands", "md",     False),
    ("copilot",   ".github",          None,       "prompts",  "prompt", False),
]

DRY = False


class Fail(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


def say(msg: str = "") -> None:
    print(msg)


def strip_block(text: str, begin: str, end: str) -> str:
    pattern = re.compile(re.escape(begin) + r".*?" + re.escape(end) + r"\n?", re.S)
    return pattern.sub("", text).rstrip("\n")


def pointer_block(target: Path) -> str:
    u = UNIT_REL
    return (
        f"{BEGIN}\n"
        "## Multi-agent collaboration (iam) — enabled in this project\n\n"
        f"The protocol is self-contained in `{u}/`. Any agent can use it — no install, no host\n"
        "detection. Before you start, dispatch, execute, verify or report status on any task:\n\n"
        f"1. Open `{u}/iam/SKILL.md` (the entry point; it holds no criteria).\n"
        f"2. Run `python3 {u}/tools/collab.py --whoami <ID>` with `<ID>` = `<role>-<name>`\n"
        "   (e.g. `GM-01`, `dev-piggy`, `verify-01`). Its output is the authoritative constraint:\n"
        "   identity, task, red lines, required reading, acceptance commands and steps.\n\n"
        "Task books and the ledger live in `docs/collab/`. No slash command is required — plain\n"
        "phrases work: \"we need X / start a task\" → define; \"dispatch it\" → dispatch; \"you are\n"
        "dev-01\" → execute; \"accept it\" → verify; \"what's the status\" → status; \"clean up dead\n"
        "tasks\" → config. Never hand-edit the ledger or `tools/collab-files.txt`; write only via\n"
        "the tool. Do not edit this block (managed by tools/deploy.py).\n"
        f"{END}"
    )


def copilot_block(target: Path) -> str:
    u = UNIT_REL
    return (
        f"{COPILOT_BEGIN}\n"
        "This project uses the iam multi-agent collaboration protocol. Before dispatching,\n"
        f"executing or verifying a task, read `{u}/iam/SKILL.md` and run\n"
        f"`python3 {u}/tools/collab.py --whoami <ID>`. Task books and the ledger are in\n"
        f"`docs/collab/`. Plain instructions (\"we need X\", \"dispatch it\", \"you are dev-01\",\n"
        f"\"accept it\") enter the matching state.\n"
        f"{COPILOT_END}"
    )


def md_to_toml(text: str) -> str:
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n(.*)$", text, re.S)
    if not m:
        raise Fail("command file has no YAML frontmatter")
    front, body = m.group(1), m.group(2)
    dm = re.search(r"^description:\s*(.+)$", front, re.M)
    if not dm:
        raise Fail("command frontmatter has no description")
    desc = dm.group(1).strip().strip('"')
    body = body.replace("$ARGUMENTS", "{{args}}")
    return (
        "# managed by tools/deploy.py\n"
        f"description = {json.dumps(desc, ensure_ascii=False)}\n"
        f"prompt = {json.dumps(body, ensure_ascii=False)}\n"
    )


def link_kind(path: Path) -> str:
    if path.is_symlink():
        return "symlink"
    if path.is_dir():
        return "dir"
    if path.exists():
        return "file"
    return "missing"


def remove_any(path: Path) -> None:
    kind = link_kind(path)
    if kind == "symlink":
        try:
            path.unlink()
        except OSError:
            shutil.rmtree(path, ignore_errors=True)
    elif kind == "dir":
        shutil.rmtree(path, ignore_errors=True)
    elif kind == "file":
        path.unlink()


def points_to(link: Path, target: Path) -> bool:
    try:
        return link.resolve() == target.resolve()
    except (OSError, RuntimeError):
        return False


def make_link(src: Path, dst: Path) -> str:
    """Relative symlink into the project unit; copy fallback when symlinks fail."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    rel = os.path.relpath(src, dst.parent)
    try:
        os.symlink(rel, dst, target_is_directory=True)
        return "symlink"
    except (OSError, NotImplementedError):
        shutil.copytree(src, dst)
        return "copy"


def load_manifest(unit_dir: Path) -> dict:
    p = unit_dir / MANIFEST_NAME
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return {}


def save_manifest(unit_dir: Path, data: dict) -> None:
    if DRY:
        return
    (unit_dir / MANIFEST_NAME).write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def copy_unit(target: Path, force: bool) -> str:
    dst = target / UNIT_REL
    kind = link_kind(dst)
    if kind == "missing":
        if DRY:
            return "planned"
        ignore = shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".DS_Store", MANIFEST_NAME)
        tmp = dst.parent / f".agent-collab.tmp-{os.getpid()}"
        if tmp.exists() or tmp.is_symlink():
            remove_any(tmp)
        shutil.copytree(UNIT, tmp, ignore=ignore)
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp, dst)
        return "installed"
    if (dst / "iam" / "SKILL.md").is_file() and not force:
        return "reused"
    if not force:
        raise Fail(f"{dst} exists and is not a protocol unit; rerun with --force", 1)
    if DRY:
        return "planned-replace"
    remove_any(dst)
    ignore = shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".DS_Store", MANIFEST_NAME)
    tmp = dst.parent / f".agent-collab.tmp-{os.getpid()}"
    shutil.copytree(UNIT, tmp, ignore=ignore)
    os.replace(tmp, dst)
    return "replaced"


def inject_agents_md(target: Path) -> dict:
    path = target / "AGENTS.md"
    old = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    base = strip_block(old, BEGIN, END)
    new = (base + "\n\n" if base.strip() else "") + pointer_block(target) + "\n"
    if old == new:
        return {"state": "unchanged"}
    if DRY:
        return {"state": "planned", "created": not path.exists()}
    path.write_text(new, encoding="utf-8", newline="\n")
    return {"state": "ok", "created": not path.exists()}


def init_ledger(target: Path, coord: str, authorizer: str, workspace: str | None) -> dict:
    mpath = target / "tools" / "collab-files.txt"
    if mpath.is_file():
        return {"state": "reused"}
    if DRY:
        return {"state": "planned"}
    cmd = [sys.executable, str(target / UNIT_REL / "tools" / "collab.py"),
           "--project-root", str(target),
           "--init", "--coord", coord, "--authorizer", authorizer]
    if workspace:
        cmd += ["--workspace", workspace]
    import subprocess
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise Fail(f"ledger init failed: {(proc.stderr or proc.stdout).strip()}", 1)
    return {"state": "ok", "coord": coord, "authorizer": authorizer}


def install_native(target: Path, force: bool) -> dict:
    """Best-effort native skill/command entries only where a host config dir already exists."""
    results = {}
    src_skill = target / UNIT_REL / "iam"
    cmd_files = sorted((UNIT / "commands").glob("iam-*.md"))
    for key, cfg, skill_sub, cmd_dir, fmt, always in NATIVE:
        cfg_path = target / cfg
        if not cfg_path.is_dir() and not always:
            results[key] = {"state": "host-not-present"}
            continue
        entry = {}
        if skill_sub:
            dst = cfg_path / skill_sub / "iam"
            kind = link_kind(dst)
            if kind in ("symlink", "junction") and points_to(dst, src_skill):
                entry["skill"] = "unchanged"
            elif kind == "missing":
                entry["skill"] = "planned" if DRY else make_link(src_skill, dst)
            elif force:
                if not DRY:
                    remove_any(dst)
                    entry["skill"] = make_link(src_skill, dst)
                else:
                    entry["skill"] = "planned-replace"
            else:
                entry["skill"] = "foreign-skip"
        if cmd_dir and cmd_files:
            outdir = cfg_path / cmd_dir
            cmds = []
            for src in cmd_files:
                if fmt == "toml":
                    name = f"{src.stem}.toml"
                    body = md_to_toml(src.read_text(encoding="utf-8"))
                elif fmt == "prompt":
                    name = f"{src.stem}.prompt.md"
                    body = src.read_text(encoding="utf-8")
                else:
                    name = src.name
                    body = src.read_text(encoding="utf-8")
                dst = outdir / name
                if dst.is_file():
                    old = dst.read_text(encoding="utf-8", errors="replace")
                    if old == body:
                        cmds.append({"state": "unchanged"})
                        continue
                    if not force and "managed by tools/deploy.py" not in old \
                            and "managed by tools/install.py" not in old:
                        cmds.append({"state": "foreign-skip"})
                        continue
                if DRY:
                    cmds.append({"state": "planned"})
                    continue
                outdir.mkdir(parents=True, exist_ok=True)
                dst.write_text(body, encoding="utf-8", newline="\n")
                cmds.append({"state": "ok", "path": str(dst)})
            entry["commands"] = cmds
        if key == "copilot" and cfg_path.is_dir():
            path = cfg_path / "copilot-instructions.md"
            old = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
            base = strip_block(old, COPILOT_BEGIN, COPILOT_END)
            new = (base + "\n\n" if base.strip() else "") + copilot_block(target) + "\n"
            if old == new:
                entry["copilot-instructions"] = "unchanged"
            elif DRY:
                entry["copilot-instructions"] = "planned"
            else:
                path.write_text(new, encoding="utf-8", newline="\n")
                entry["copilot-instructions"] = "ok"
        results[key] = entry
    return results


def verify(target: Path, coord: str) -> dict:
    """Local smoke only (executor-side): selftest + identity check. Not the acceptance form."""
    py = target / UNIT_REL / "tools" / "collab.py"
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


# Agent instruction files worth inspecting when generating a deployment prompt.
# (path relative to project root, label)
CONFIG_FILES = [
    ("AGENTS.md", "AGENTS.md"),
    ("CLAUDE.md", "CLAUDE.md"),
    ("GEMINI.md", "GEMINI.md"),
    (".cursorrules", ".cursorrules"),
    (".github/copilot-instructions.md", ".github/copilot-instructions.md"),
    (".windsurfrules", ".windsurfrules"),
    (".cursor/rules", ".cursor/rules (directory)"),
    (".trae/rules", ".trae/rules (directory)"),
]
HOST_DIRS = [".agents", ".claude", ".gemini", ".config/opencode", ".workbuddy",
             ".codebuddy", ".qoder", ".zcode", ".github", ".cursor", ".codex", ".windsurf"]


def scan_site(target: Path) -> dict:
    """Read-only snapshot of the target project: what config files / host dirs already exist."""
    return {
        "config_files": [rel for rel, _ in CONFIG_FILES if (target / rel).exists()],
        "host_dirs": [d for d in HOST_DIRS if (target / d).is_dir()],
        "unit_present": (target / UNIT_REL / "iam" / "SKILL.md").is_file(),
        "ledger_present": (target / "tools" / "collab-files.txt").is_file(),
    }


def build_agent_prompt(target: Path, args, site: dict) -> str:
    """Site-tailored, self-contained prompt for a strong agent to finish deployment itself.

    Philosophy: the script is good at deterministic filesystem work; an agent is better at
    editing instruction files (it reads their structure and inserts at a sensible place
    instead of blindly appending). This prompt hands the semantic part to the agent.
    """
    src = UNIT
    dest = str(target)
    existing_cfg = "\n".join(f"  - `{f}`" for f in site["config_files"]) or "  - (none detected)"
    existing_hosts = "\n".join(f"  - `{d}`" for d in site["host_dirs"]) or "  - (none detected)"
    unit_state = "already deployed at `docs/agent-collab/`" if site["unit_present"] else "not deployed yet"
    ledger_state = "already initialized" if site["ledger_present"] else "not initialized yet"
    return f"""# Enable the iam multi-agent collaboration protocol in this project

You are this project's coding agent. Complete the deployment below **using your own judgement**.
Do NOT rely on a script to guess where instruction text belongs — read each file and place things
where they semantically fit. The script only handles deterministic filesystem work.

## Site snapshot (scanned by `tools/deploy.py --prompt`)
- Project root: `{dest}`
- Protocol source (read-only): `{src}`
- Instruction files already present:
{existing_cfg}
- Agent config directories already present:
{existing_hosts}
- Protocol unit: {unit_state}
- Ledger: {ledger_state}

## Steps

1. **Deterministic part — hand it to the tool.** It copies the protocol unit and creates the
   ledger skeleton; doing that by hand is error-prone. Run:

   ```
   python3 {src}/tools/deploy.py --target {dest} --no-pointer --no-native --verify
   ```

   `--no-pointer` and `--no-native` deliberately skip editing config files — that is your job
   in the next step. If the tool reports "already exists / reused", read the message and adapt;
   never overwrite project data.

   **If this protocol source path is unavailable on the machine, don't stop — bootstrap a local
   copy.** Probe for `git` / `gh` and for any existing copy already on disk (`~/.iam/protocol`, a
   cloned `baipiao-skill` repo, any dir with `tools/deploy.py`); use one if found. Otherwise prefer
   Git: `git clone https://github.com/wellcomez/baipiao-skill.git` to a temp dir (or `gh repo clone
   wellcomez/baipiao-skill`) and use that as the source. Only fall back to other means (e.g. a
   downloaded zip) if git/gh are unavailable. Confirm the source has `tools/deploy.py` and
   `iam/SKILL.md` before continuing.

2. **Semantic part — write the iam entry into this project's instruction files yourself.**
   The snapshot lists the files detected by name, but your judgement is the real authority: an
   "instruction file" is ANY file whose purpose is to tell an agent how to work in this project —
   commonly `AGENTS.md`, `CLAUDE.md` (Claude Code), `GEMINI.md`, `.cursorrules`,
   `.github/copilot-instructions.md`, `.windsurfrules`, rules under `.cursor/` / `.trae/`, and files
   inside agent config dirs. Scan the project root and hidden dirs yourself for any others the
   snapshot may have missed. Include `AGENTS.md` even if absent — create it. For each such file:

   - Read the whole file first; understand its structure, tone and existing conventions.
   - Insert a short iam collaboration section at the **semantically right place** (e.g. next to
     existing "project conventions / workflow / rules" sections — NOT mechanically appended to
     the end if a better home exists). Keep it concise; do not paste the whole protocol.
   - The section must say: the protocol is self-contained in `docs/agent-collab/`, the entry point
     is `docs/agent-collab/iam/SKILL.md`, and that before starting / dispatching / executing /
     verifying / reporting status on any task, run
     `python3 docs/agent-collab/tools/collab.py --whoami <ID>` (`<ID>` = `<role>-<name>`, e.g.
     `GM-01`, `dev-piggy`, `verify-01`). State clearly that the criteria come from `--whoami`
     output and must not be invented, and that plain phrases enter each state: "we need X /
     start a task" (define), "dispatch it" (dispatch), "you are dev-01" (execute), "accept it"
     (verify), "what's the status" (status).
   - Wrap every section you add in markers so it can be found and removed later:

     ```
     <!-- iam:deploy:begin (agent-authored) -->
     ... your section ...
     <!-- iam:deploy:end -->
     ```

   - If an instruction file does not exist but its agent matters here, create a minimal one
     (e.g. `CLAUDE.md`, `GEMINI.md`) containing only the iam section. Do not duplicate the
     project's existing rules.

3. **Native skill entries for detected config directories — required for agents to actually USE
   the skill.** A paragraph in an instruction file only tells an agent the protocol exists; it does
   NOT give it a loadable skill. For EVERY agent config directory found in the snapshot, put an
   `iam/` skill entry in that host's skills directory so the agent can load iam as a skill — e.g.
   `.claude/skills/iam/`, `.workbuddy/skills/iam/`, `.gemini/skills/iam/`,
   `.config/opencode/skills/iam/`, `.agents/skills/iam/`. **Keep a single source of truth: these
   entries must be relative symlinks (or the host's equivalent pointer) into the one protocol copy
   at `docs/agent-collab/iam/`, NOT duplicated copies of `iam/`** — copying wastes space and breaks
   the single-copy rule. Only fall back to a copy if linking is genuinely impossible, and say so in
   the report. Hosts that use command/prompt entries instead (`.codebuddy/`, `.cursor/`, `.github/`)
   get the `iam-*` files from `{src}/commands/`; the `NATIVE` table in `{src}/tools/deploy.py` lists
   each host's exact layout. Skip hosts not present in the project; never overwrite a foreign skill.
   If step 1's `deploy.py` was run without `--no-native`, it already installed these as symlinks —
   verify rather than duplicate.

4. **Verify — local smoke only.** Do not create tasks, dispatch, or accept on the user's behalf.

   - `python3 docs/agent-collab/tools/collab.py --selftest` (expect all passed)
   - `python3 docs/agent-collab/tools/collab.py --project-root {dest} --whoami {args.coord}` (expect exit 0)
   - Re-read every instruction file you edited: is the section in a reasonable place, and does it
     conflict with existing rules?

5. **Report.** List the paths you created/modified (with the insertion point and why you chose it
   for each instruction file), the commands you ran with their exit codes, and anything left over.

## Boundaries
- Do not touch business code. Do not hand-edit the ledger (`docs/collab/`) or `tools/collab-files.txt`.
- Do not restate protocol criteria in the instruction files — `--whoami` is the sole source.
- Do not create tasks, dispatch, or accept work for the user.
- Every inserted section must carry the `iam:deploy:begin/end` markers above.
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
    if target == UNIT or UNIT in target.parents:
        raise Fail("target must be outside the protocol repo (avoid recursive copy)")

    unit_dir = target / UNIT_REL
    summary = {
        "target": str(target), "unit": str(unit_dir), "version": VERSION,
        "dry_run": DRY,
        "unit_copy": copy_unit(target, args.force),
        "agents_md": ({"state": "skipped (agent-authored)"} if args.no_pointer
                      else inject_agents_md(target)),
        "ledger": init_ledger(target, args.coord, args.authorizer, args.workspace),
    }
    if not args.no_native:
        summary["native"] = install_native(target, args.force)

    data = {
        "protocol_version": VERSION,
        "source": str(UNIT),
        "unit": UNIT_REL,
        "coord": args.coord,
        "authorizer": args.authorizer,
        "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "native": summary.get("native", {}),
        "agents_md": str(target / "AGENTS.md"),
    }
    save_manifest(unit_dir, data)

    if not DRY and args.verify:
        summary["verify"] = verify(target, args.coord)

    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        tag = "dry-run" if DRY else "ok"
        say(f"[{tag}] iam v{VERSION} -> {target}")
        say(f"  unit      {summary['unit_copy']:<14} {unit_dir}")
        say(f"  AGENTS.md {summary['agents_md'].get('state', '-'):<14} {target / 'AGENTS.md'}")
        say(f"  ledger    {summary['ledger'].get('state', '-'):<14} {target / 'tools' / 'collab-files.txt'}")
        for key, ent in summary.get("native", {}).items():
            if ent.get("state") == "host-not-present":
                say(f"  {key:<9} host-not-present (skipped)")
            else:
                bits = " ".join(f"{k}={v if isinstance(v, str) else '...'}" for k, v in ent.items())
                say(f"  {key:<9} {bits}")
        if "verify" in summary:
            v = summary["verify"]
            say(f"  verify    selftest exit={v['selftest']['exit']}  whoami exit={v['whoami']['exit']}")
        say("")
        say("Use it: open this project and say \"we need X\" / \"dispatch it\" / \"you are dev-01\" / \"accept it\".")
        say("Uninstall: python3 " + str(unit_dir / "tools" / "deploy.py") + " --uninstall --target " + str(target))
    return 0


def cmd_status(args) -> int:
    target = Path(args.target).expanduser().resolve()
    unit_dir = target / UNIT_REL
    agents_md = target / "AGENTS.md"
    manifest = load_manifest(unit_dir)
    rows = {
        "target": str(target),
        "version": manifest.get("protocol_version"),
        "unit": {"present": (unit_dir / "iam" / "SKILL.md").is_file(), "path": str(unit_dir)},
        "agents_md": {"present": agents_md.is_file(),
                      "pointer": (BEGIN in agents_md.read_text(encoding="utf-8", errors="replace"))
                      if agents_md.is_file() else False},
        "ledger": {"manifest": (target / "tools" / "collab-files.txt").is_file(),
                   "root": (target / "docs" / "collab").is_dir()},
        "native": {},
    }
    for key, cfg, skill_sub, cmd_dir, fmt, always in NATIVE:
        cfg_path = target / cfg
        if not cfg_path.is_dir():
            continue
        ent = {}
        if skill_sub:
            ent["skill"] = link_kind(cfg_path / skill_sub / "iam")
        if cmd_dir:
            pat = "iam-*." + ("toml" if fmt == "toml" else "prompt.md" if fmt == "prompt" else "md")
            ent["commands"] = len(list(cfg_path.glob(cmd_dir + "/" + pat)))
        rows["native"][key] = ent
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        say(f"target: {target}")
        say(f"unit:   {'yes' if rows['unit']['present'] else 'no'}  {unit_dir}")
        say(f"AGENTS: {'yes' if rows['agents_md']['present'] else 'no'}  pointer={'yes' if rows['agents_md']['pointer'] else 'no'}")
        say(f"ledger: manifest={'yes' if rows['ledger']['manifest'] else 'no'} root={'yes' if rows['ledger']['root'] else 'no'}")
        for key, ent in rows["native"].items():
            say(f"  {key:<9} {ent}")
    return 0


def cmd_uninstall(args) -> int:
    global DRY
    DRY = args.dry_run
    target = Path(args.target).expanduser().resolve()
    unit_dir = target / UNIT_REL
    manifest = load_manifest(unit_dir)
    removed = []

    # AGENTS.md pointer block
    agents_md = target / "AGENTS.md"
    if agents_md.is_file():
        old = agents_md.read_text(encoding="utf-8", errors="replace")
        new = strip_block(old, BEGIN, END)
        if new != old.rstrip("\n"):
            if not DRY:
                agents_md.write_text((new + "\n") if new.strip() else "", encoding="utf-8", newline="\n")
            removed.append(str(agents_md) + "  (iam pointer block removed)")

    # native entries recorded in the manifest (only what we created)
    for key, ent in manifest.get("native", {}).items():
        spec = next((n for n in NATIVE if n[0] == key), None)
        if not spec:
            continue
        _, cfg, skill_sub, cmd_dir, fmt, _ = spec
        cfg_path = target / cfg
        if skill_sub:
            p = cfg_path / skill_sub / "iam"
            if link_kind(p) in ("symlink", "dir", "file"):
                if link_kind(p) != "symlink" or points_to(p, unit_dir / "iam"):
                    if not DRY:
                        remove_any(p)
                    removed.append(str(p))
        if cmd_dir:
            pat = "iam-*." + ("toml" if fmt == "toml" else "prompt.md" if fmt == "prompt" else "md")
            for p in cfg_path.glob(cmd_dir + "/" + pat):
                text = p.read_text(encoding="utf-8", errors="replace")
                if "managed by tools/deploy.py" in text or "managed by tools/install.py" in text:
                    if not DRY:
                        p.unlink()
                    removed.append(str(p))
        if key == "copilot":
            p = cfg_path / "copilot-instructions.md"
            if p.is_file():
                old = p.read_text(encoding="utf-8", errors="replace")
                new = strip_block(old, COPILOT_BEGIN, COPILOT_END)
                if new != old.rstrip("\n"):
                    if not DRY:
                        p.write_text((new + "\n") if new.strip() else "", encoding="utf-8", newline="\n")
                    removed.append(str(p))

    # protocol unit directory
    if unit_dir.exists() or unit_dir.is_symlink():
        if not DRY:
            remove_any(unit_dir)
        removed.append(str(unit_dir))

    prefix = "would remove" if DRY else "removed"
    for p in removed:
        say(f"[{prefix}] {p}")
    if not removed:
        say("nothing to remove")
    say("[kept] docs/collab/ and tools/collab-files.txt (project data, never deleted)")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="deploy.py",
        description="Deploy the iam collaboration protocol into a target project (host-agnostic).")
    parser.add_argument("--target", default=os.getcwd(),
                        help="target project root (default: cwd)")
    parser.add_argument("--authorizer", default=os.environ.get("USER") or "user",
                        help="human name recorded in the decision book")
    parser.add_argument("--coord", default="GM-01",
                        help="ID of the first dispatcher (default: GM-01)")
    parser.add_argument("--workspace", default=None,
                        help="optional workspace string for the dispatcher agent file")
    parser.add_argument("--no-native", action="store_true",
                        help="skip native skills/commands entries (AGENTS.md still written)")
    parser.add_argument("--no-pointer", action="store_true",
                        help="skip AGENTS.md pointer injection (let the agent edit config files)")
    parser.add_argument("--prompt", action="store_true",
                        help="emit a site-tailored deployment prompt for an agent, write nothing")
    parser.add_argument("--verify", dest="verify", action="store_true", default=True,
                        help="run local smoke check after deploy (default)")
    parser.add_argument("--no-verify", dest="verify", action="store_false",
                        help="skip local smoke check")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, write nothing")
    parser.add_argument("--force", action="store_true", help="replace an existing non-protocol unit")
    parser.add_argument("--status", action="store_true", help="show deployment state")
    parser.add_argument("--uninstall", action="store_true", help="remove what this deployer created")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    try:
        if args.prompt:
            return cmd_prompt(args)
        if args.status:
            return cmd_status(args)
        if args.uninstall:
            return cmd_uninstall(args)
        return cmd_deploy(args)
    except Fail as exc:
        print(f"[RED] {exc}", file=sys.stderr)
        return exc.code
    except OSError as exc:
        print(f"[RED] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
