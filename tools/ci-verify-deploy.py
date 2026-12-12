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


def run(argv: list[str], cwd: Path | None = None):
    # PYTHONUTF8=1: child tools print Chinese; on Windows CI the console
    # codepage may be legacy (cp1252) — force UTF-8 for the children too.
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    return subprocess.run(argv, cwd=str(cwd) if cwd else None,
                          capture_output=True, text=True, env=env)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="protocol unit root (repo checkout)")
    ap.add_argument("--target", required=True, help="fresh project dir to deploy into")
    ap.add_argument("--skip-agent-installs", action="store_true",
                    help="skip nothing here; reserved for local runs")
    args = ap.parse_args()
    src, proj = Path(args.source).resolve(), Path(args.target).resolve()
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
    c(st["ledger"]["manifest"] is False and st["ledger"]["root"] is False,
      "deploy created no ledger (FR37)")
    c(not (proj / ".iamdb").exists(), "no .iamdb directory after deploy")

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
             "--init", "--coord", "GM-01", "--authorizer", "ci-bot"])
    c(r.returncode == 0, "collab.py --init creates .iamdb in the target project",
      (r.stdout + r.stderr)[-300:])
    c((proj / ".iamdb" / "collab-files.txt").is_file(), "ledger manifest exists")
    r = run([sys.executable, str(src / "tools" / "collab.py"),
             "--project-root", str(proj), "--whoami", "GM-01"])
    c(r.returncode == 0, "--whoami GM-01 exits 0 (identity criteria injected)",
      (r.stdout + r.stderr)[-300:])
    c("GM-01" in (r.stdout or ""), "whoami output names the identity")

    print()
    if c.fails:
        print(f"RESULT: {len(c.fails)} FAILED -> " + "; ".join(c.fails))
        return 1
    print("RESULT: all checks passed — skill is usable on this platform")
    return 0


if __name__ == "__main__":
    sys.exit(main())
