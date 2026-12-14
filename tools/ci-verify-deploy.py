#!/usr/bin/env python3
"""CI end-to-end check: deploy the iam skill into a fresh project and prove it
is usable on this OS platform. Pure Python (stdlib only, no shell), so it runs
identically on Linux / macOS / Windows CI runners.

What it verifies, in order:
  1. deploy.py wires the project: AGENTS.md pointer + native skill entries
     (claude -> .claude/skills/iam, opencode -> .config/opencode/skills/iam)
     as symlinks (junctions on Windows) resolving to the single source.
  2. --status --json reports healthy entries: kind in {symlink, junction},
     target_exists true, on_target true; unselected hosts not-selected;
     ledger untouched by deploy (FR37: deploy only wires).
  3. AGENTS.md pointer is present and points at the source — this is also the
     native mechanism for agents without a skills/ layout (Codex among them),
     so the pointer itself is the Codex entry; no .codex/ dir must be created.
  4. An agent-path simulation: read the source location out of AGENTS.md and
     run the pointed collab.py --selftest there — the tool the pointer names
     must actually work on this OS.
  5. Full usable chain inside the target project: initialize the ledger via
     the source tool, then --whoami <coord> exits 0 and prints the identity.

Usage:
  python3 ci-verify-deploy.py --source <repo checkout> --target <fresh dir>

Exit 0 = all green; 1 = any assertion failed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

GREEN, RED = "\033[32m", "\033[31m"
if os.name == "nt" or not sys.stdout.isatty():
    GREEN = RED = ""
OK, BAD = GREEN + "ok", RED + "FAIL"


class Check:
    def __init__(self) -> None:
        self.fails: list[str] = []

    def __call__(self, cond: bool, label: str, detail: str = "") -> None:
        if cond:
            print(f"  [{OK}] {label}")
        else:
            print(f"  [{BAD}] {label}" + (f" — {detail}" if detail else ""))
            self.fails.append(label)


def run(argv: list[str], cwd: Path | None = None, env_extra: dict | None = None):
    # PYTHONUTF8=1: child tools print Chinese; on Windows CI the console
    # codepage may be legacy (cp1252) — force UTF-8 for the children too.
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    if env_extra:
        env.update(env_extra)
    return subprocess.run(argv, cwd=str(cwd) if cwd else None,
                          capture_output=True, text=True, env=env)


def tree_of(root: Path) -> set[str]:
    """Every file/dir under root (relative posix paths). Symlinked dirs are
    leaves — they are entries but are not descended into."""
    out: set[str] = set()
    for dirpath, dirnames, filenames in os.walk(root):
        rel = Path(dirpath).relative_to(root).as_posix()
        for d in dirnames:
            # symlinked dirs are entries too (os.walk lists them but, with
            # followlinks=False, never descends into them)
            out.add(d if rel == "." else f"{rel}/{d}")
        for f in filenames:
            out.add(f if rel == "." else f"{rel}/{f}")
        if rel != ".":
            out.add(rel)
    return out


# Exactly what deploy.py --only claude,opencode must produce in a fresh
# project: two host link entries + AGENTS.md pointer + manifest. Nothing else
# — no .iamdb ledger, no command files, no protocol copy (FR37).
EXPECTED_TREE = {
    "AGENTS.md",
    ".deploy-manifest.json",
    ".claude", ".claude/skills", ".claude/skills/iam",
    ".config", ".config/opencode", ".config/opencode/skills",
    ".config/opencode/skills/iam",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="protocol unit root (repo checkout)")
    ap.add_argument("--target", required=True, help="fresh project dir to deploy into")
    ap.add_argument("--skip-agent-installs", action="store_true",
                    help="skip nothing here; reserved for local runs")
    args = ap.parse_args()
    src, proj = Path(args.source).resolve(), Path(args.target).resolve()
    proj.mkdir(parents=True, exist_ok=True)
    c = Check()

    print("== 1. deploy.py wires the fresh project ==")
    src_py = src / "tools" / "deploy.py"
    r = run([sys.executable, str(src_py), "--target", str(proj),
             "--source", str(src), "--only", "claude,opencode", "--no-verify", "--json"])
    c(r.returncode == 0, "deploy.py exits 0", (r.stderr or r.stdout)[-300:])
    if r.returncode != 0:
        return 1
    summary = json.loads(r.stdout)
    print(f"  source: {summary['source']}")
    print(f"  claude: {summary['native']['claude']}  opencode: {summary['native']['opencode']}")

    print("== 2. status --json: entries healthy, deploy did not touch the ledger ==")
    r = run([sys.executable, str(src_py), "--target", str(proj),
             "--source", str(src), "--status", "--json"])
    c(r.returncode == 0, "status exits 0")
    st = json.loads(r.stdout)
    for key in ("claude", "opencode"):
        ent = st["native"][key]
        c(ent.get("skill") in ("symlink", "junction"),
          f"{key} entry is a link (got {ent.get('skill')!r})")
        c(ent.get("target_exists") is True, f"{key} target exists (SKILL.md present)")
        c(ent.get("on_target") is True, f"{key} resolves to the deployed source")
    for key in ("shared", "workbuddy", "gemini", "zcode"):
        c(st["native"][key].get("state") == "not-selected",
          f"{key} not selected — zero footprint")
    c(st["agents_md"].get("pointer") is True, "AGENTS.md carries the managed pointer")
    c(st["agents_md"].get("pointer_kind") == "managed",
      "pointer author is the tool (pointer_kind=managed)")
    c(st["ledger"]["manifest"] is False and st["ledger"]["root"] is False,
      "deploy created no ledger (FR37)")
    c(not (proj / ".iamdb").exists(), "no .iamdb directory after deploy")

    print("== 2b. full directory tree is exactly as expected ==")
    got = tree_of(proj)
    c(got == EXPECTED_TREE,
      "deployed project tree matches the expected set exactly",
      f"missing={sorted(EXPECTED_TREE - got)} extra={sorted(got - EXPECTED_TREE)}")
    for rel in (".claude/skills/iam", ".config/opencode/skills/iam"):
        real = os.path.realpath(proj / rel)
        c(real == os.path.realpath(src / "iam"),
          f"{rel} points at the cloned/installed source", f"resolves to {real}")
        raw = os.readlink(proj / rel) if (proj / rel).is_symlink() else None
        if raw is not None:
            c(os.path.isabs(raw),
              f"{rel} stores an absolute target (no ../.. ladder)", f"got {raw!r}")

    print("== 2c. re-running deploy is idempotent (no relink churn) ==")
    r = run([sys.executable, str(src_py), "--target", str(proj), "--source", str(src),
             "--only", "claude,opencode", "--no-verify", "--json"])
    again = json.loads(r.stdout)["native"] if r.returncode == 0 else {}
    for key in ("claude", "opencode"):
        c(again.get(key, {}).get("skill") == "unchanged",
          f"{key} reports unchanged on a second deploy", f"got {again.get(key)}")

    print("== 3. AGENTS.md pointer = the entry for skills-less agents (Codex et al.) ==")
    agents = (proj / "AGENTS.md").read_text(encoding="utf-8")
    m = re.search(r"installed at `(.+?)/iam/SKILL.md`", agents)
    c(bool(m), "pointer names the iam skill entry")
    pointed_root = Path(m.group(1)) if m else None
    c(pointed_root == src,
      "pointer path resolves to the deployed source", f"got {pointed_root}")
    c("collab.py --whoami" in agents, "pointer names the collab.py --whoami command")
    c(not (proj / ".codex").exists() and not (proj / ".claude" / "commands").exists(),
      "no command files / no skills-less agent dirs written")

    print("== 4. agent-path simulation: tool behind the pointer works on this OS ==")
    c((proj / ".claude" / "skills" / "iam" / "SKILL.md").is_file(),
      "SKILL.md readable through the deployed claude entry")
    c((proj / ".config" / "opencode" / "skills" / "iam" / "SKILL.md").is_file(),
      "SKILL.md readable through the deployed opencode entry")
    r = run([sys.executable, str(src / "tools" / "collab.py"), "--selftest"])
    c(r.returncode == 0, "collab.py --selftest passes from the pointed source",
      (r.stdout + r.stderr)[-300:])

    print("== 5. full usable chain in the deployed project: init ledger -> whoami ==")
    r = run([sys.executable, str(src / "tools" / "collab.py"),
             "--project-root", str(proj),
             "--init", "--coord", "GM-xiaoli", "--authorizer", "ci-bot"])
    c(r.returncode == 0, "collab.py --init creates .iamdb in the target project",
      (r.stdout + r.stderr)[-300:])
    c((proj / ".iamdb" / "collab-files.txt").is_file(), "ledger manifest exists")
    r = run([sys.executable, str(src / "tools" / "collab.py"),
             "--project-root", str(proj), "--whoami", "GM-xiaoli"])
    c(r.returncode == 0, "--whoami GM-xiaoli exits 0 (identity criteria injected)",
      (r.stdout + r.stderr)[-300:])
    c("GM-xiaoli" in (r.stdout or ""), "whoami output names the identity")

    print("== 5b. ID naming: ROLES.md is the spec, the tool enforces it, docs follow it ==")
    roles = (src / "ROLES.md").read_text(encoding="utf-8")
    c("## ID naming (normative)" in roles, "ROLES.md carries the normative ID-naming section")
    c("`dev-01` is **not** an ID" in roles, "ROLES.md names the forbidden shape explicitly")
    r = run([sys.executable, str(src / "tools" / "collab.py"),
             "--project-root", str(proj), "--whoami", "dev-01"])
    c(r.returncode == 1 and "a name is required" in (r.stdout + r.stderr),
      "new numeric-only ID is rejected by --whoami", (r.stdout + r.stderr)[-200:])
    # Copy-paste facing docs must never offer a numeric example. A line may still *name* the
    # forbidden shape while teaching the rule ("never `dev-01`", "不要用 GM-01"), so teaching
    # lines are stripped before the check.
    numeric = re.compile(r"\b(?:GM|PD|arch|ux|dev|intern|contract|verify|review|ops|chore|doc)-\d+\b")
    teaching = re.compile(r"不要用|不是|拒绝|never|reject|not an?\b", re.I)
    for rel in ("README.md", "README.zh-CN.md", "PROMPT.en.md", "PROMPT.zh-CN.md",
                "DEPLOY-README.md", "docs/README.md"):
        text = (src / rel).read_text(encoding="utf-8")
        offered = [ln for ln in text.splitlines()
                   if numeric.search(ln) and not teaching.search(ln)]
        bad = sorted(set(numeric.findall(" ".join(offered))))
        c(not bad, f"{rel} offers no numeric-only example ID", f"found {bad}")
        c("dev-yihao" in text, f"{rel} shows a compliant example ID")

    print("== 5c. role prefixes are case-insensitive (SKILL.md examples are lowercase) ==")
    r = run([sys.executable, str(src / "tools" / "collab.py"),
             "--project-root", str(proj), "--whoami", "gm-ci"])
    c(r.returncode == 0, "lowercase prefix gm- is accepted (not a wasted failed call)",
      (r.stdout + r.stderr)[-200:])
    c("No such ID" not in (r.stdout + r.stderr), "lowercase prefix is not rejected")
    c("[Identity]" in (r.stdout or ""), "lowercase prefix resolves to an identity block")

    print("== 6. local user-level install -> deploy from the installed source ==")
    tmp = Path(tempfile.mkdtemp(prefix="iam-installed-"))
    iam_home, fake_home, proj2 = tmp / "iamhome", tmp / "fakehome", tmp / "proj"
    fake_home.mkdir(parents=True)
    proj2.mkdir(parents=True)
    # install.py only links into host config dirs that already exist (measured
    # evidence) — mimic a user who has the agents installed.
    for host_cfg in (".agents", ".claude", ".zcode", ".gemini", ".config/opencode",
                     ".workbuddy", ".qoder", ".codex"):
        (fake_home / host_cfg).mkdir(parents=True, exist_ok=True)
    # Isolate both the canonical install root and the host dirs: install.py
    # resolves hosts via expanduser("~") (HOME on POSIX, USERPROFILE on NT).
    iso_env = {"IAM_HOME": str(iam_home), "HOME": str(fake_home),
               "USERPROFILE": str(fake_home)}
    r = run([sys.executable, str(src / "tools" / "install.py"),
             "--home", str(iam_home), "--json"], env_extra=iso_env)
    c(r.returncode == 0, "install.py installs the skill at user level",
      (r.stdout + r.stderr)[-300:])
    unit = iam_home / "protocol"
    for rel in ("iam/SKILL.md", "tools/deploy.py", "tools/collab.py",
                "commands/iam-init-project.md", "VERSION"):
        c((unit / rel).is_file(), f"installed unit has {rel}")
    for rel in (".zcode/commands/iam-worker.md", ".agents/commands/iam-gm.md",
                ".claude/commands/iam-kickoff.md", ".qoder/commands/iam-review.md"):
        c((fake_home / rel).is_file(), f"host command file installed: {rel}")
    links = [p for p in fake_home.rglob("*")
             if p.is_symlink() or (hasattr(os.path, "isjunction")
                                   and os.path.isjunction(p))] \
        if fake_home.exists() else []
    skill_links = [p for p in links if p.name == "iam" and p.parent.name == "skills"]
    c(len(skill_links) >= 4,
      f"user-level install linked {len(skill_links)} host skill dirs", "")
    for p in skill_links:
        c(os.path.realpath(p) == os.path.realpath(unit / "iam"),
          f"host entry {p.relative_to(fake_home).as_posix()} -> installed unit/iam",
          f"resolves to {os.path.realpath(p)}")
    c((fake_home / ".workbuddy" / "skills" / "iam").is_symlink(),
      "workbuddy user-level skill entry linked")
    c((fake_home / ".codex" / "skills" / "iam").is_symlink(),
      "codex user-level skill entry linked")

    print("== 7. deploy from the INSTALLED source (no --source): the real local flow ==")
    r = run([sys.executable, str(unit / "tools" / "deploy.py"),
             "--target", str(proj2), "--only", "claude,opencode",
             "--no-verify", "--json"], env_extra=iso_env)
    c(r.returncode == 0, "deploy.py runs from the installed unit",
      (r.stdout + r.stderr)[-300:])
    if r.returncode == 0:
        c(tree_of(proj2) == EXPECTED_TREE,
          "installed-source deploy tree matches the expected set exactly",
          f"got={sorted(tree_of(proj2))}")
        for rel in (".claude/skills/iam", ".config/opencode/skills/iam"):
            c(os.path.realpath(proj2 / rel) == os.path.realpath(unit / "iam"),
              f"{rel} points at the installed unit (the local 'clone')",
              f"resolves to {os.path.realpath(proj2 / rel)}")
        agents2 = (proj2 / "AGENTS.md").read_text(encoding="utf-8")
        m2 = re.search(r"installed at `(.+?)/iam/SKILL.md`", agents2)
        c(bool(m2) and Path(m2.group(1)).resolve() == unit.resolve(),
          "AGENTS.md pointer names the installed unit",
          f"pointer={m2.group(1) if m2 else None} unit={unit}")
        r = run([sys.executable, str(unit / "tools" / "collab.py"), "--selftest"],
                env_extra=iso_env)
        c(r.returncode == 0, "installed collab.py --selftest passes",
          (r.stdout + r.stderr)[-300:])

    print("== 7b. copy-install: SKILL.md carries the real <unit> path (no dangling premise) ==")
    tmpc = Path(tempfile.mkdtemp(prefix="iam-copy-"))
    chome, croot = tmpc / "home", tmpc / "iamhome"
    ciam = croot / "protocol"
    (chome / ".zcode").mkdir(parents=True)
    envc = {"IAM_HOME": str(croot), "HOME": str(chome), "USERPROFILE": str(chome)}
    r = run([sys.executable, str(src / "tools" / "install.py"),
             "--home", str(croot), "--mode", "copy", "--host", "zcode", "--json"],
            env_extra=envc)
    c(r.returncode == 0, "install.py --mode copy succeeds", (r.stdout + r.stderr)[-300:])
    cskill = chome / ".zcode" / "skills" / "iam" / "SKILL.md"
    c(cskill.is_file() and not cskill.is_symlink(), "the copy is a plain file, not a link")
    ctext = cskill.read_text(encoding="utf-8") if cskill.is_file() else ""
    ms = re.search(r"(?m)^> \*\*Installed copy\*\*: `<unit>` = `(.+?)`", ctext)
    c(bool(ms), "the copy names <unit> in its first blockquote",
      "missing — a copy-install would send the agent hunting for collab.py")
    if ms:
        c(Path(ms.group(1)).resolve() == ciam.resolve(),
          "the stamped path is the real protocol root",
          f"stamped={ms.group(1)} protocol={ciam}")
    c(len(re.findall(r"(?m)^> \*\*Installed copy\*\*:", ctext)) == 1,
      "the stamp is written once (idempotent)")

    print("== 7c. no instruction file rests on an unresolvable <unit> premise ==")
    stale = ("resolve the link", "already know this path", "already know it from loading")
    entries = ["iam/SKILL.md"] + [f"commands/{p.name}"
                                  for p in sorted((src / "commands").glob("iam-*.md"))]
    for rel in entries:
        t = (src / rel).read_text(encoding="utf-8")
        hit = [s for s in stale if s in t]
        c(not hit, f"{rel} has no unresolvable <unit> premise", f"found {hit}")
    skill_txt = (src / "iam" / "SKILL.md").read_text(encoding="utf-8")
    c("wide `find`" in skill_txt, "SKILL.md forbids a repo-wide / $HOME-wide find")
    c("or a bare `<ID>`" in skill_txt, "SKILL.md routes a bare-ID argument to Executor init")

    print("== 8. prompt path: agent-authored AGENTS.md block (--no-pointer) ==")
    proj3 = Path(tempfile.mkdtemp(prefix="iam-prompt-")) / "proj"
    proj3.mkdir(parents=True)
    r = run([sys.executable, str(src_py), "--target", str(proj3),
             "--source", str(src), "--only", "claude",
             "--no-pointer", "--no-verify", "--json"])
    c(r.returncode == 0, "deploy with --no-pointer exits 0", (r.stderr or r.stdout)[-300:])
    c(not (proj3 / "AGENTS.md").exists(), "--no-pointer leaves AGENTS.md to the agent")
    hand = ("# Test project\n\n## Conventions\n\n"
            "<!-- iam:deploy:begin (agent-authored) -->\n"
            f"iam entry: `{src}/iam/SKILL.md`\n"
            "<!-- iam:deploy:end -->\n")
    (proj3 / "AGENTS.md").write_text(hand, encoding="utf-8", newline="\n")
    r = run([sys.executable, str(src_py), "--target", str(proj3),
             "--source", str(src), "--status", "--json"])
    st3 = json.loads(r.stdout) if r.returncode == 0 else {}
    c((st3.get("agents_md") or {}).get("pointer") is True,
      "status sees the hand-written block as a pointer")
    c((st3.get("agents_md") or {}).get("pointer_kind") == "agent-authored",
      "status attributes it to the agent (pointer_kind=agent-authored)",
      f"got {(st3.get('agents_md') or {}).get('pointer_kind')!r}")
    # A later deploy (pointer injection on) must keep the agent's block, not duplicate it.
    r = run([sys.executable, str(src_py), "--target", str(proj3),
             "--source", str(src), "--only", "claude", "--no-verify", "--json"])
    c(r.returncode == 0, "re-deploy over an agent-authored block exits 0")
    if r.returncode == 0:
        c(json.loads(r.stdout)["agents_md"].get("state") == "kept (agent-authored)",
          "re-deploy reports the block as kept, not rewritten")
    after = (proj3 / "AGENTS.md").read_text(encoding="utf-8")
    c(after.count("iam:deploy:begin") == 1, "exactly one iam block after re-deploy",
      f"count={after.count('iam:deploy:begin')}")
    c("## Conventions" in after, "agent's surrounding text preserved")

    print("== 9. a legacy RELATIVE link is rewritten to absolute (no --force) ==")
    # realpath: on macOS tempfile lives under /var, a symlink to /private/var, and a
    # relative target computed from the /var spelling dangles once it is resolved.
    proj4 = Path(os.path.realpath(tempfile.mkdtemp(prefix="iam-rel-"))) / "proj"
    (proj4 / ".claude" / "skills").mkdir(parents=True)
    legacy = proj4 / ".claude" / "skills" / "iam"
    skip = None
    try:
        rel_target = os.path.relpath(src / "iam", legacy.parent)
        os.symlink(rel_target, legacy, target_is_directory=True)
    except ValueError as exc:
        # Windows: source and temp on different drives — no relative path exists.
        skip = f"no relative path across drives: {exc}"
    except (OSError, NotImplementedError) as exc:
        skip = f"cannot create a relative symlink: {exc}"
    if skip:
        print(f"  [skip] {skip}")
    else:
        c(not os.path.isabs(os.readlink(legacy)), "fixture really is a relative link")
        c(os.path.realpath(legacy) == os.path.realpath(src / "iam"),
          "fixture resolves before the conversion (style issue, not a stale link)")
        r = run([sys.executable, str(src_py), "--target", str(proj4), "--source", str(src),
                 "--only", "claude", "--no-pointer", "--no-verify", "--json"])
        ent = json.loads(r.stdout)["native"]["claude"] if r.returncode == 0 else {}
        c(ent.get("converted_from") == "relative",
          "deploy reports the relative->absolute conversion", f"got {ent}")
        raw = os.readlink(legacy)
        c(os.path.isabs(raw), "link now stores an absolute target", f"got {raw!r}")
        c(os.path.realpath(legacy) == os.path.realpath(src / "iam"),
          "converted link still resolves to the same source")
        r = run([sys.executable, str(src_py), "--target", str(proj4), "--source", str(src),
                 "--only", "claude", "--no-pointer", "--no-verify", "--json"])
        c(json.loads(r.stdout)["native"]["claude"].get("skill") == "unchanged",
          "conversion happens once, then the entry is unchanged")

    print("== 10. self-update tool: read-only check + command file + trigger word ==")
    upd_py = src / "tools" / "update.py"
    c(upd_py.is_file(), "update.py ships with the protocol")
    cmd_md = src / "commands" / "iam-update.md"
    c(cmd_md.is_file(), "iam-update command file ships with the protocol")
    if cmd_md.is_file():
        cmd_text = cmd_md.read_text(encoding="utf-8")
        c("managed by tools/install.py" in cmd_text,
          "command file carries the managed marker (refreshable by install)")
        c("--check" in cmd_text and "--apply" in cmd_text,
          "command orchestrates check-then-apply")
        c("confirms" in cmd_text.lower() or "确认" in cmd_text,
          "command requires user confirmation before apply (D38)")
    skill_text = (src / "iam" / "SKILL.md").read_text(encoding="utf-8")
    c("/iam-update" in skill_text and "检查更新" in skill_text,
      "SKILL.md trigger table routes 'check for updates' to /iam-update")

    def tree_snapshot(root: Path) -> dict[str, int]:
        out: dict[str, int] = {}
        for p in root.rglob("*"):
            if p.is_file():
                out[str(p.relative_to(root))] = p.stat().st_size
        return out

    snap_before = tree_snapshot(src)
    r = run([sys.executable, str(upd_py), "--unit", str(src), "--check", "--json"])
    data = json.loads(r.stdout) if r.returncode == 0 else {}
    c(r.returncode == 0, "update.py --check exits 0", f"stderr={r.stderr[:200]}")
    c(data.get("action") == "check" and data.get("ok") is True,
      "check reports a well-formed result", f"got {data}")
    c(data.get("mode") in ("git", "gh-skill"), "check reports a known update mechanism")
    c(isinstance(data.get("update_available"), bool), "check reports update_available as bool")
    c(isinstance(data.get("dirty"), bool), "check reports dirty as bool")
    snap_after = tree_snapshot(src)
    c(snap_before == snap_after,
      "check is read-only (no file written in the protocol unit)",
      f"changed={set(snap_before) ^ set(snap_after)}")

    # Non-git directory must fall back to the gh-skill path without crashing.
    non_git = Path(tempfile.mkdtemp(prefix="iam-nongit-"))
    r = run([sys.executable, str(upd_py), "--unit", str(non_git), "--check", "--json"])
    ng = json.loads(r.stdout) if r.returncode == 0 else {}
    c(ng.get("mode") == "gh-skill", "non-git unit falls back to gh-skill mode", f"got {ng.get('mode')}")

    # Mutually exclusive flags must be rejected.
    r = run([sys.executable, str(upd_py), "--check", "--apply"])
    c(r.returncode != 0 and "mutually exclusive" in (r.stderr or ""),
      "--check and --apply are rejected together")

    print()
    if c.fails:
        print(f"RESULT: {len(c.fails)} FAILED -> " + "; ".join(c.fails))
        return 1
    print("RESULT: all checks passed — skill is usable on this platform")
    return 0


if __name__ == "__main__":
    sys.exit(main())
