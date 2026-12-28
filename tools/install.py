#!/usr/bin/env python3
"""User-level installer for the collaboration protocol unit.

One canonical copy lives at <home>/protocol (default ~/.iam/protocol). Each
detected agent host gets a single skill entry:

    <host user skills dir>/iam -> <home>/protocol/iam

The link is a symlink on POSIX and a directory junction on Windows (copy
fallback when neither is permitted). No project directory is touched: projects
only keep their own ledger at .iamdb/.

Qoder has no native skills layout (its skill comes from the shared `.agents`
root). Codex additionally keeps a one-line pointer in its global
~/.codex/AGENTS.md as a cross-machine fallback (cloud containers resolve the
unit via $IAM_HOME / ~/.iam/protocol).

Examples:
  python3 tools/install.py                 # install, link mode
  python3 tools/install.py --dry-run       # print the plan, write nothing
  python3 tools/install.py --status        # show targets and their state
  python3 tools/install.py --update        # refresh the copy and the links
  python3 tools/install.py --uninstall     # remove only what this tool created
  python3 tools/install.py --mode copy --host claude,gemini
  python3 tools/install.py --home /tmp/iam # alternate canonical root

Evidence column: "measured" = the directory exists on this machine and was
checked; "doc" = documented standard path, not yet exercised by a real session.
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

UNIT = Path(__file__).resolve().parent.parent
VERSION = (UNIT / "VERSION").read_text(encoding="utf-8").strip()
MARK = "<!-- managed by tools/install.py -->"
BEGIN = "<!-- iam:begin (managed by tools/install.py) -->"
END = "<!-- iam:end -->"

HOSTS = [
    {
        "key": "shared",
        "label": "shared .agents root",
        "config": ".agents",
        "skills": "skills",
        "commands": "commands",
        "cmd_fmt": "md",
        "pointer": None,
        "evidence": "measured",
    },
    {
        "key": "claude",
        "label": "Claude Code",
        "config": ".claude",
        "skills": "skills",
        "commands": "commands",
        "cmd_fmt": "md",
        "pointer": None,
        "evidence": "measured",
    },
    {
        "key": "zcode",
        "label": "Zcode",
        "config": ".zcode",
        "skills": "skills",
        "commands": "commands",
        "cmd_fmt": "md",
        "pointer": None,
        "evidence": "measured",
    },
    {
        "key": "gemini",
        "label": "Gemini CLI",
        "config": ".gemini",
        "skills": "skills",
        "commands": "commands",
        "cmd_fmt": "toml",
        "pointer": None,
        "evidence": "measured",
    },
    {
        "key": "opencode",
        "label": "OpenCode",
        "config": ".config/opencode",
        "skills": "skills",
        "commands": "commands",
        "cmd_fmt": "md",
        "pointer": None,
        "evidence": "measured",
    },
    {
        "key": "workbuddy",
        "label": "WorkBuddy",
        "config": ".workbuddy",
        "skills": "skills",
        "commands": None,
        "cmd_fmt": None,
        "pointer": None,
        "evidence": "measured",
    },
    {
        "key": "qoder",
        "label": "Qoder",
        "config": ".qoder",
        "skills": None,
        "commands": "commands",
        "cmd_fmt": "md",
        "pointer": None,
        "evidence": "measured",
    },
    {
        "key": "codex",
        "label": "Codex CLI",
        "config": ".codex",
        "skills": "skills",
        "commands": None,
        "cmd_fmt": None,
        "pointer": "AGENTS.md",
        "evidence": "measured",
    },
]
HOST_BY_KEY = {h["key"]: h for h in HOSTS}

IAM_HOME = Path(os.environ.get("IAM_HOME", "~/.iam")).expanduser()
PROTOCOL = IAM_HOME / "protocol"
MANIFEST = IAM_HOME / "install.json"
DRY = False


class Fail(Exception):
    pass


def say(msg: str = "") -> None:
    print(msg)


def user_home() -> Path:
    return Path(os.path.expanduser("~"))


def host_config(host: dict) -> Path:
    return user_home() / host["config"]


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


def points_to(link: Path, target: Path) -> bool:
    try:
        if os.path.samefile(link, target):
            return True
    except OSError:
        pass
    try:
        return link.resolve() == target.resolve()
    except (OSError, RuntimeError):
        return False


def remove_any(path: Path) -> None:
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


def make_link(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        # Absolute target: a host config dir may itself be a symlink to another
        # filesystem location, where a relative target would resolve elsewhere.
        os.symlink(src, dst, target_is_directory=True)
        return
    try:
        os.symlink(src, dst, target_is_directory=True)
        return
    except OSError:
        pass
    proc = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or "mklink failed"
        raise OSError(detail)


COPY_STAMP_RE = re.compile(r"^> \*\*Installed copy\*\*:.*\n", re.M)


def stamp_unit(skill_md: Path, unit: Path) -> None:
    """A copied skill has no link to resolve: write the real unit path into the file.

    SKILL.md defines `<unit>` as "the parent of iam/SKILL.md — resolve the link". A copy-install
    breaks that premise: the file is plain, so its parent holds only SKILL.md and the agent goes
    hunting for tools/collab.py. Stamping the absolute path makes "you already know this path" true.
    """
    if not skill_md.is_file():
        return
    text = skill_md.read_text(encoding="utf-8")
    line = (f"> **Installed copy**: `<unit>` = `{unit}` "
            f"(this host holds a copy, not a link — use this path as-is).\n")
    text = COPY_STAMP_RE.sub("", text)
    if text.startswith("---"):
        close = text.find("\n---", 3)
        head_end = len(text) if close == -1 else close + len("\n---")
        nl = text.find("\n", head_end)
        head_end = len(text) if nl == -1 else nl + 1
        # Normalize the blank run after the frontmatter so re-stamping an
        # already-stamped file is byte-idempotent, not just stamp-once.
        rest = text[head_end:].lstrip("\n")
        text = text[:head_end] + "\n" + line + "\n" + rest
    else:
        text = line + "\n" + text
    skill_md.write_text(text, encoding="utf-8")


def copy_unit(dst: Path) -> None:
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".git", ".DS_Store", "agent-comm", ".iamdb", ".venv")
    tmp = dst.parent / f".protocol.tmp-{os.getpid()}"
    if tmp.exists() or tmp.is_symlink():
        remove_any(tmp)
    shutil.copytree(UNIT, tmp, ignore=ignore)
    if dst.exists() or dst.is_symlink():
        remove_any(dst)
    os.replace(tmp, dst)


def load_manifest() -> dict:
    if MANIFEST.is_file():
        try:
            return json.loads(MANIFEST.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return {}


def save_manifest(data: dict) -> None:
    if DRY:
        return
    IAM_HOME.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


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
        "# managed by tools/install.py\n"
        f"description = {json.dumps(desc, ensure_ascii=False)}\n"
        f"prompt = {json.dumps(body, ensure_ascii=False)}\n"
    )


def strip_pointer(text: str) -> str:
    pattern = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", re.S)
    return pattern.sub("", text).rstrip("\n")


def pointer_block() -> str:
    return (
        f"{BEGIN}\n"
        "Multi-agent collaboration protocol (iam) is installed at "
        f"`{PROTOCOL}`. Before dispatching, executing or verifying a task in any project, read "
        f"`{PROTOCOL / 'iam' / 'SKILL.md'}` and run "
        f"`python3 {PROTOCOL / 'tools' / 'collab.py'} --whoami <ID>`. "
        "If that path does not exist on this machine (e.g. a fresh cloud container), look for the "
        "unit at `$IAM_HOME` or `~/.iam/protocol` and read `SKILL.md` there — the skill's own "
        "locate procedure is path-agnostic. "
        "Task books and ledgers stay in the project's `.iamdb/`.\n"
        f"{END}"
    )


def protocol_state() -> str:
    if not PROTOCOL.exists():
        return "missing"
    if MANIFEST.is_file():
        return f"installed v{load_manifest().get('protocol_version', '?')}"
    return "present (no manifest)"


def ensure_protocol(force: bool) -> str:
    state = protocol_state()
    if state.startswith("installed v"):
        current = load_manifest().get("protocol_version")
        if current == VERSION and not force:
            return f"reused v{VERSION}"
        if DRY:
            return f"would refresh v{VERSION}"
        copy_unit(PROTOCOL)
        return f"refreshed v{VERSION}"
    if state == "missing":
        if DRY:
            return f"would install v{VERSION}"
        copy_unit(PROTOCOL)
        return f"installed v{VERSION}"
    if not force:
        raise Fail(f"{PROTOCOL} exists without an install manifest; use --force to replace")
    if DRY:
        return f"would replace with v{VERSION}"
    copy_unit(PROTOCOL)
    return f"replaced with v{VERSION}"


def install_skill(host: dict, mode: str, force: bool) -> dict | None:
    cfg = host_config(host)
    if not cfg.is_dir() or not host["skills"]:
        return None
    dst = cfg / host["skills"] / "iam"
    src = PROTOCOL / "iam"
    kind = link_kind(dst)
    owned = load_manifest().get("hosts", {}).get(host["key"], {})
    owned_copy = owned.get("path") == str(dst) and owned.get("kind") == "copy"
    if kind == "missing":
        pass
    elif kind in ("symlink", "junction") and points_to(dst, src):
        return {"path": str(dst), "kind": kind, "state": "unchanged", "evidence": host["evidence"]}
    else:
        if not (force or owned_copy):
            raise Fail(f"{dst} exists ({kind}) and is not ours; rerun with --force to replace it")
        if DRY:
            return {"path": str(dst), "kind": mode, "state": "would replace", "evidence": host["evidence"]}
        remove_any(dst)

    if DRY:
        return {"path": str(dst), "kind": mode, "state": "would install", "evidence": host["evidence"]}
    dst.parent.mkdir(parents=True, exist_ok=True)
    if mode == "copy":
        shutil.copytree(src, dst)
        stamp_unit(dst / "SKILL.md", PROTOCOL)
        kind = "copy"
    else:
        try:
            make_link(src, dst)
            kind = link_kind(dst)
        except OSError as exc:
            shutil.copytree(src, dst)
            stamp_unit(dst / "SKILL.md", PROTOCOL)
            kind = "copy"
            say(f"  [warn] link failed for {dst} ({exc}); copied instead")
    return {"path": str(dst), "kind": kind, "state": "ok", "evidence": host["evidence"]}


def install_commands(host: dict) -> list[dict]:
    if not host["commands"]:
        return []
    cfg = host_config(host)
    if not cfg.is_dir():
        return []
    src_dir = UNIT / "commands"
    if not src_dir.is_dir():
        return []
    dst_dir = cfg / host["commands"]
    results = []
    for src in sorted(src_dir.glob("iam-*.md")):
        text = src.read_text(encoding="utf-8")
        if host["cmd_fmt"] == "toml":
            body = md_to_toml(text)
            dst = dst_dir / f"{src.stem}.toml"
        else:
            body = text
            dst = dst_dir / src.name
        if dst.exists():
            old = dst.read_text(encoding="utf-8", errors="replace")
            if MARK not in old and "# managed by tools/install.py" not in old:
                results.append({"path": str(dst), "state": "foreign-skip"})
                continue
            if old == body:
                results.append({"path": str(dst), "state": "unchanged"})
                continue
        if DRY:
            results.append({"path": str(dst), "state": "would install"})
            continue
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst.write_text(body, encoding="utf-8", newline="\n")
        results.append({"path": str(dst), "state": "ok"})
    return results


def install_pointer(host: dict) -> dict | None:
    if not host["pointer"]:
        return None
    cfg = host_config(host)
    if not cfg.is_dir():
        return None
    path = cfg / host["pointer"]
    created = not path.exists()
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    base = strip_pointer(old)
    new = (base + "\n\n" if base else "") + pointer_block() + "\n"
    if old == new:
        return {"path": str(path), "state": "unchanged", "created": created}
    if DRY:
        return {"path": str(path), "state": "would install", "created": created}
    path.write_text(new, encoding="utf-8")
    return {"path": str(path), "state": "ok", "created": created}


def pick_hosts(spec: str) -> list[dict]:
    if spec.strip() in ("", "all"):
        return list(HOSTS)
    keys = [k.strip() for k in spec.split(",") if k.strip()]
    unknown = [k for k in keys if k not in HOST_BY_KEY]
    if unknown:
        raise Fail(f"unknown host(s): {', '.join(unknown)}; known: {', '.join(HOST_BY_KEY)}")
    return [HOST_BY_KEY[k] for k in keys]


def cmd_install(args) -> int:
    global DRY
    DRY = args.dry_run
    hosts = pick_hosts(args.host)
    if not args.dry_run:
        IAM_HOME.mkdir(parents=True, exist_ok=True)
    summary = {"protocol": ensure_protocol(args.force), "hosts": {}, "commands": {}, "pointers": {}}

    for host in hosts:
        cfg = host_config(host)
        if not cfg.is_dir():
            summary["hosts"][host["key"]] = {"state": "host-not-installed", "evidence": host["evidence"]}
            continue
        skill = install_skill(host, args.mode, args.force)
        if skill:
            summary["hosts"][host["key"]] = skill
            summary["hosts"][host["key"]]["evidence"] = host["evidence"]
        pointer = install_pointer(host)
        if pointer:
            summary["pointers"][host["key"]] = pointer
        if args.commands:
            cmds = install_commands(host)
            if cmds:
                summary["commands"][host["key"]] = cmds

    if not args.dry_run:
        data = load_manifest()
        data.update(
            {
                "protocol_version": VERSION,
                "home": str(IAM_HOME),
                "source": str(UNIT),
                "mode": args.mode,
                "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        )
        data.setdefault("hosts", {})
        data.setdefault("commands", {})
        data.setdefault("pointers", {})
        for key, ent in summary["hosts"].items():
            if ent["state"] in ("ok", "unchanged"):
                data["hosts"][key] = ent
        for key, entries in summary["commands"].items():
            paths = [e["path"] for e in entries if e["state"] in ("ok", "unchanged")]
            if paths:
                data["commands"][key] = {"paths": paths}
        for key, ent in summary["pointers"].items():
            if ent["state"] in ("ok", "unchanged"):
                data["pointers"][key] = {"path": ent["path"], "created": ent.get("created", False)}
        save_manifest(data)

    chat_ok = optional_skills.include_chat(summary, UNIT, args)
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        say(f"[{'dry-run' if args.dry_run else 'ok'}] {summary['protocol']} -> {PROTOCOL}")
        for key, ent in summary["hosts"].items():
            if ent["state"] == "host-not-installed":
                say(f"  {key:<9} host not installed (skipped)")
            else:
                say(f"  {key:<9} {ent['state']:<13} {ent.get('kind', ''):<8} {ent['path']}  [{ent['evidence']}]")
        for key, entries in summary["commands"].items():
            for ent in entries:
                say(f"  {key:<9} command {ent['state']:<13} {ent['path']}")
        for key, ent in summary["pointers"].items():
            say(f"  {key:<9} pointer {ent['state']:<13} {ent['path']}")
        if not args.dry_run:
            say(f"Uninstall: python3 {PROTOCOL / 'tools' / 'install.py'} --uninstall")
    return 0 if chat_ok else 1


def cmd_status(as_json: bool) -> int:
    data = load_manifest()
    rows = []
    for host in HOSTS:
        cfg = host_config(host)
        row = {
            "host": host["key"],
            "label": host["label"],
            "evidence": host["evidence"],
            "config": str(cfg),
            "config_present": cfg.is_dir(),
            "skill": None,
            "commands": 0,
            "pointer": False,
        }
        if cfg.is_dir() and host["skills"]:
            dst = cfg / host["skills"] / "iam"
            kind = link_kind(dst)
            if kind in ("symlink", "junction"):
                if not dst.exists():
                    row["skill"] = "broken"
                else:
                    state = "ours" if points_to(dst, PROTOCOL / "iam") else "foreign"
                    row["skill"] = f"{state} ({kind}) -> {os.readlink(dst) if kind == 'symlink' else dst.resolve()}"
            else:
                row["skill"] = kind
        if cfg.is_dir() and host["commands"]:
            dst_dir = cfg / host["commands"]
            if dst_dir.is_dir():
                row["commands"] = len(list(dst_dir.glob("iam-*.md"))) + len(list(dst_dir.glob("iam-*.toml")))
        if cfg.is_dir() and host["pointer"]:
            path = cfg / host["pointer"]
            row["pointer"] = path.is_file() and BEGIN in path.read_text(encoding="utf-8", errors="replace")
        rows.append(row)

    if as_json:
        print(json.dumps({"protocol": protocol_state(), "home": str(IAM_HOME), "hosts": rows}, indent=2, ensure_ascii=False))
        return 0
    say(f"protocol: {protocol_state()}  ({PROTOCOL})")
    say(f"manifest: {MANIFEST if MANIFEST.is_file() else '(none)'}")
    say("")
    say(f"{'host':<9} {'evidence':<8} {'config':<7} skill / commands / pointer")
    for row in rows:
        flags = []
        if row["skill"]:
            flags.append(f"skill={row['skill']}")
        if row["commands"]:
            flags.append(f"commands={row['commands']}")
        if row["pointer"]:
            flags.append("pointer=yes")
        installed = "yes" if row["config_present"] else "no"
        say(f"{row['host']:<9} {row['evidence']:<8} {installed:<7} {'; '.join(flags) or '-'}")
    return 0


def cmd_uninstall(dry: bool) -> int:
    data = load_manifest()
    if not data:
        say("nothing installed (no manifest)")
        return 0
    removed = []
    for key, ent in data.get("hosts", {}).items():
        path = Path(ent["path"])
        kind = link_kind(path)
        if kind == "missing":
            continue
        if kind in ("symlink", "junction"):
            if points_to(path, PROTOCOL / "iam") or not PROTOCOL.exists():
                if not dry:
                    remove_any(path)
                removed.append(str(path))
            else:
                say(f"[warn] {path} points elsewhere; left untouched")
        else:
            if not dry:
                remove_any(path)
            removed.append(str(path))
    for key, ent in data.get("commands", {}).items():
        for raw in ent.get("paths", []):
            path = Path(raw)
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if MARK in text or "# managed by tools/install.py" in text:
                if not dry:
                    path.unlink()
                removed.append(str(path))
            else:
                say(f"[warn] {path} no longer carries our marker; left untouched")
    for key, ent in data.get("pointers", {}).items():
        path = Path(ent["path"])
        if not path.is_file():
            continue
        old = path.read_text(encoding="utf-8", errors="replace")
        new = strip_pointer(old)
        if new == old.rstrip("\n"):
            continue
        if not dry:
            if new.strip():
                path.write_text(new + "\n", encoding="utf-8")
            elif ent.get("created"):
                path.unlink()
            else:
                path.write_text("", encoding="utf-8")
        removed.append(str(path))
    if PROTOCOL.exists() or PROTOCOL.is_symlink():
        if not dry:
            remove_any(PROTOCOL)
        removed.append(str(PROTOCOL))
    if MANIFEST.is_file() and not dry:
        MANIFEST.unlink()
    if not dry:
        try:
            IAM_HOME.rmdir()
        except OSError:
            pass
    prefix = "would remove" if dry else "removed"
    for path in removed:
        say(f"[{prefix}] {path}")
    if not removed:
        say("nothing to remove")
    return 0


def main(argv: list[str] | None = None) -> int:
    global IAM_HOME, PROTOCOL, MANIFEST
    parser = argparse.ArgumentParser(
        prog="install.py",
        description="Install the collaboration protocol at user level and link it into agent hosts.",
    )
    parser.add_argument("--home", default=os.environ.get("IAM_HOME", "~/.iam"),
                        help="canonical install root (default: ~/.iam)")
    parser.add_argument("--host", default="all",
                        help="comma-separated host keys, or all (default)")
    parser.add_argument("--mode", choices=("link", "copy"), default="link",
                        help="link into host skill dirs, or copy (default: link)")
    parser.add_argument("--no-commands", dest="commands", action="store_false",
                        help="skip user-level slash commands")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, write nothing")
    parser.add_argument("--force", "--update", dest="force", action="store_true",
                        help="refresh the installed copy and replace foreign targets")
    parser.add_argument("--status", action="store_true", help="show installed targets")
    parser.add_argument("--uninstall", action="store_true", help="remove what this tool created")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    optional_skills.add_options(parser)
    args = parser.parse_args(argv)

    IAM_HOME = Path(args.home).expanduser().resolve()
    PROTOCOL = IAM_HOME / "protocol"
    MANIFEST = IAM_HOME / "install.json"
    try:
        if IAM_HOME == UNIT or UNIT in IAM_HOME.parents:
            raise Fail("install root must be outside the protocol unit")
        if args.status:
            return cmd_status(args.json)
        if args.uninstall:
            return cmd_uninstall(args.dry_run)
        return cmd_install(args)
    except Fail as exc:
        print(f"[RED] {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"[RED] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
