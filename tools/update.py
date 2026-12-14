#!/usr/bin/env python3
"""Self-update for the installed iam protocol unit (FR38 / D38).

Two installation shapes are supported:

  * git clone (e.g. ~/.iam/protocol) -> check via `git ls-remote` (read-only),
    apply via `git pull --ff-only` (refuses dirty / diverged trees).
  * gh skill install (no .git)       -> check via `gh skill update --dry-run`,
    apply via `gh skill update --all`.

Safety rules (D38):
  * `--check` (the default) writes nothing: it uses ls-remote, never fetch.
  * `--apply` is the ONLY mutating mode, meant to be called after the user
    confirms the diff reported by `--check`. The tool itself never prompts.
  * No force-reset, no stash, no clean: local modifications abort the update
    so the user's work is preserved.
  * After a git update, user-level slash commands are refreshed (they are
    copied into host dirs, not symlinked). The protocol unit itself is never
    copied over — that would destroy the .git directory.

UTF-8 is forced on stdout/stderr because the tools print Chinese and Windows
consoles may default to a legacy codepage.

Examples:
  python3 tools/update.py                 # read-only check, human output
  python3 tools/update.py --json          # read-only check, machine output
  python3 tools/update.py --apply         # perform the update (after confirm)
  python3 tools/update.py --unit /tmp/u   # operate on a non-default unit
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Windows consoles may default to a legacy codepage (cp936/cp1252); force UTF-8.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

UNIT = Path(__file__).resolve().parent.parent
SKILL = UNIT / "iam" / "SKILL.md"
TAG_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


class Fail(Exception):
    def __init__(self, msg: str, code: int = 2):
        super().__init__(msg)
        self.code = code


def say(msg: str = "") -> None:
    print(msg)


def run(argv: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
           "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"}
    try:
        return subprocess.run(argv, cwd=str(cwd) if cwd else None, env=env,
                              capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired as exc:
        return subprocess.CompletedProcess(argv, 1, stdout="", stderr=f"timeout: {exc}")


def run_remote(argv: list[str], cwd: Path | None = None, tries: int = 3) -> subprocess.CompletedProcess:
    """ls-remote over the network: retry transient TLS/connection failures."""
    result = run(argv, cwd)
    for _ in range(tries - 1):
        if result.returncode == 0 and result.stdout.strip():
            break
        result = run(argv, cwd)
    return result


def is_git(unit: Path) -> bool:
    if not (unit / ".git").exists():
        return False
    return run(["git", "-C", str(unit), "rev-parse", "--is-inside-work-tree"]).stdout.strip() == "true"


def default_branch(unit: Path, remote: str) -> str:
    """Remote's default branch name, e.g. master/main."""
    r = run_remote(["git", "-C", str(unit), "ls-remote", "--symref", remote, "HEAD"])
    m = re.search(r"ref:\s*refs/heads/([^\s]+)", r.stdout)
    if m:
        return m.group(1)
    local = run(["git", "-C", str(unit), "rev-parse", "--abbrev-ref", f"{remote}/HEAD"])
    if local.returncode == 0 and local.stdout.strip() and local.stdout.strip() != "HEAD":
        return local.stdout.strip().split("/")[-1]
    return "master"  # last resort; the repo in question uses master


def version_of(unit: Path) -> str:
    """Human version = newest release tag on the current commit, else VERSION file."""
    r = run(["git", "-C", str(unit), "tag", "--points-at", "HEAD"])
    tags = [t.strip() for t in r.stdout.splitlines() if TAG_RE.match(t.strip())]
    if tags:
        return sorted(tags, key=lambda t: tuple(int(n) for n in TAG_RE.match(t).groups()), reverse=True)[0]
    vf = unit / "VERSION"
    return f"v{vf.read_text(encoding='utf-8').strip()}" if vf.is_file() else "unknown"


def latest_remote(unit: Path, remote: str) -> tuple[str | None, str | None]:
    """Return (latest tag, HEAD sha) from the remote — read-only ls-remote."""
    tags_r = run_remote(["git", "-C", str(unit), "ls-remote", "--tags", remote])
    tags = []
    for line in tags_r.stdout.splitlines():
        ref = line.split("\t", 1)[-1].strip()
        name = ref.rsplit("/", 1)[-1]
        if name.endswith("^{}"):
            continue
        if TAG_RE.match(name):
            tags.append(name)
    latest_tag = (sorted(tags, key=lambda t: tuple(int(n) for n in TAG_RE.match(t).groups()),
                         reverse=True)[0]) if tags else None

    head_r = run_remote(["git", "-C", str(unit), "ls-remote", remote, "HEAD"])
    sha = head_r.stdout.split()[0] if head_r.stdout.strip() else None
    return latest_tag, sha


def git_check(unit: Path, remote: str) -> dict:
    local_sha = run(["git", "-C", str(unit), "rev-parse", "HEAD"]).stdout.strip() or None
    remote_tag, remote_sha = latest_remote(unit, remote)
    if remote_sha is None:
        # Some remotes have no HEAD ref advertised; fall back to the tracked branch.
        br = run(["git", "-C", str(unit), "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
        r = run(["git", "-C", str(unit), "ls-remote", remote, f"refs/heads/{br}"])
        remote_sha = r.stdout.split()[0] if r.stdout.strip() else None
    # Only tracked modifications/v staged changes block an update. Untracked
    # files (__pycache__, local notes) are never touched by `git pull`, so they
    # must not be reported as "local modifications" or they would permanently
    # wedge the update with tool-generated cache files.
    dirty = bool(run(["git", "-C", str(unit), "status", "--porcelain",
                      "--untracked-files=no"]).stdout.strip())
    return {
        "mode": "git",
        "remote": remote,
        "unit": str(unit),
        "current_version": version_of(unit),
        "latest_version": remote_tag,
        "current_sha": local_sha,
        "latest_sha": remote_sha,
        "update_available": bool(remote_sha and local_sha and remote_sha != local_sha),
        "dirty": dirty,
        "reason": None if remote_sha else "remote HEAD not found",
    }


def gh_check(unit: Path) -> dict:
    """Best-effort read-only check for gh-installed skills (no .git)."""
    r = run(["gh", "skill", "update", "--dry-run"])
    text = (r.stdout + "\n" + r.stderr).strip()
    available = bool(re.search(r"update available|updates? available", text, re.I))
    vf = unit / "VERSION"
    version = f"v{vf.read_text(encoding='utf-8').strip()}" if vf.is_file() else "unknown"
    return {
        "mode": "gh-skill",
        "unit": str(unit),
        "current_version": version,
        "latest_version": None,
        "current_sha": None,
        "latest_sha": None,
        "update_available": available,
        "dirty": False,
        "reason": None if r.returncode == 0 else (text[:300] or f"gh exit {r.returncode}"),
        "detail": text[:1000],
    }


def check(unit: Path, remote: str) -> dict:
    if not SKILL.is_file() and not (unit / "iam" / "SKILL.md").is_file():
        raise Fail(f"not a protocol unit (missing iam/SKILL.md): {unit}")
    return git_check(unit, remote) if is_git(unit) else gh_check(unit)


MARK = "<!-- managed by tools/install.py -->"


def refresh_commands(unit: Path) -> list[dict]:
    """Re-copy user-level slash commands from the updated unit into each host.

    Mirrors install.py's install_commands but WITHOUT calling install.py: running
    `install.py --update` here would copy the unit over itself and destroy .git.
    Foreign (unmanaged) command files are left untouched.
    """
    results: list[dict] = []
    try:
        sys.path.insert(0, str(unit / "tools"))
        import install as inst  # type: ignore
    except Exception as exc:  # pragma: no cover - only when tools/ is absent
        return [{"state": "skip", "reason": f"cannot import install.py: {exc}"}]

    src_dir = unit / "commands"
    if not src_dir.is_dir():
        return [{"state": "skip", "reason": "no commands/ in the updated unit"}]
    for host in inst.HOSTS:
        if not host["commands"]:
            continue
        cfg = inst.host_config(host)
        if not cfg.is_dir():
            continue
        dst_dir = cfg / host["commands"]
        for src in sorted(src_dir.glob("iam-*.md")):
            body = src.read_text(encoding="utf-8")
            if host["cmd_fmt"] == "toml":
                body = inst.md_to_toml(body)
                dst = dst_dir / f"{src.stem}.toml"
            else:
                dst = dst_dir / src.name
            if dst.exists():
                old = dst.read_text(encoding="utf-8", errors="replace")
                if MARK not in old and "# managed by tools/install.py" not in old:
                    results.append({"path": str(dst), "state": "foreign-skip"})
                    continue
                if old == body:
                    results.append({"path": str(dst), "state": "unchanged"})
                    continue
            try:
                dst_dir.mkdir(parents=True, exist_ok=True)
                dst.write_text(body, encoding="utf-8", newline="\n")
                results.append({"path": str(dst), "state": "ok"})
            except OSError as exc:
                results.append({"path": str(dst), "state": "fail", "reason": str(exc)})
    return results


def apply(unit: Path, remote: str) -> dict:
    if is_git(unit):
        state = git_check(unit, remote)
        if state["dirty"]:
            raise Fail("local protocol working tree has modifications; aborting to preserve them")
        if not state["update_available"]:
            raise Fail("already up to date; nothing to apply", code=3)
        # Fetch, then fast-forward the current HEAD to the remote's default
        # branch. Using an explicit ref works both on a branch and in
        # detached-HEAD (checkout at a tag) state, which a plain `git pull`
        # cannot handle. --ff-only refuses divergent trees (preserves work).
        r = run(["git", "-C", str(unit), "fetch", remote])
        if r.returncode != 0:
            raise Fail(f"git fetch failed: {(r.stderr or r.stdout).strip()[:400]}")
        br = default_branch(unit, remote)
        r = run(["git", "-C", str(unit), "merge", "--ff-only", f"{remote}/{br}"])
        if r.returncode != 0:
            raise Fail(f"fast-forward failed: {(r.stderr or r.stdout).strip()[:400]}")
        return {"mode": "git", "applied": True, "from": state["current_sha"],
                "to": run(["git", "-C", str(unit), "rev-parse", "HEAD"]).stdout.strip(),
                "version": version_of(unit), "commands": refresh_commands(unit)}

    r = run(["gh", "skill", "update", "--all"])
    if r.returncode != 0:
        raise Fail(f"gh skill update failed: {(r.stderr or r.stdout).strip()[:400]}")
    return {"mode": "gh-skill", "applied": True, "version": version_of(unit),
            "detail": (r.stdout or r.stderr).strip()[:1000]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="update.py",
        description="Check / apply updates for the installed iam protocol unit (FR38).",
    )
    parser.add_argument("--check", action="store_true",
                        help="read-only check (default; writes nothing)")
    parser.add_argument("--apply", action="store_true",
                        help="perform the update (only after user confirms the check)")
    parser.add_argument("--unit", default=str(UNIT),
                        help="protocol unit to operate on (default: this script's unit)")
    parser.add_argument("--remote", default="origin", help="git remote name (default: origin)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    if args.check and args.apply:
        parser.error("--check and --apply are mutually exclusive")
    unit = Path(args.unit).expanduser().resolve()
    try:
        if args.apply:
            result = apply(unit, args.remote)
            result["action"] = "apply"
        else:
            result = check(unit, args.remote)
            result["action"] = "check"
            # Non-zero only on error; availability is a field, not an exit code.
    except Fail as exc:
        if args.json:
            print(json.dumps({"action": "apply" if args.apply else "check",
                              "ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            say(f"[RED] {exc}")
        return exc.code

    result["ok"] = True
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    say(f"mode: {result['mode']}   unit: {result['unit']}")
    if result["action"] == "check":
        say(f"current: {result['current_version']}  ({result['current_sha'] or '-'})")
        say(f"latest : {result['latest_version'] or '-'}  ({result['latest_sha'] or '-'})")
        say(f"update : {'AVAILABLE' if result['update_available'] else 'up to date'}")
        if result.get("dirty"):
            say("[yellow] local modifications present — apply will abort until they are resolved")
        if result.get("reason"):
            say(f"[yellow] {result['reason']}")
        if result.get("detail"):
            say(result["detail"])
        if result["update_available"]:
            say("To update after confirming: python3 <unit>/tools/update.py --apply")
    else:
        say(f"[ok] updated to {result['version']}")
        for ent in result.get("commands", []):
            say(f"  command {ent['state']:<12} {ent.get('path', '')}")
        if result.get("detail"):
            say(result["detail"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
