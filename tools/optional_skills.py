"""Explicit opt-in for the independent Agent Comm installer."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def add_options(parser):
    parser.add_argument("--with-agent-comm", action="store_true",
                        help="also install Agent Comm for the selected hosts (default: IAM only)")


def install_chat(unit, args, project, entries):
    spec = json.loads((unit / "skills.json").read_text(encoding="utf-8"))["agent-comm"]
    source = unit / "agent-comm"
    options = ["--json"]
    if project is None:
        options += ["--mode", args.mode]
        selected = [k.strip() for k in args.host.split(",")] if args.host.strip() else ["all"]
        if "qoder" in selected:
            selected = ["shared" if k == "qoder" else k for k in selected]
        if args.force:
            options.append("--update")
    else:
        options += ["--target", str(project)]
        native = {"shared", "claude", "workbuddy", "gemini", "opencode", "zcode"}
        if args.only:
            selected = [k.strip() for k in args.only.split(",") if k.strip() in native]
        else:
            selected = [k for k, row in entries.items()
                        if row.get("state") not in {"host-not-present", "not-selected"}]
        if args.no_pointer:
            options.append("--no-pointer")
        if args.no_native:
            selected = []
    if "all" not in selected:
        options += ["--host", ",".join(selected)] if selected else ["--no-native"]
    if args.dry_run:
        options.append("--dry-run")
    with tempfile.TemporaryDirectory() as tmp:
        if not (source / "tools" / "install.py").is_file():
            if args.dry_run:
                return {"action": "would fetch and install", "source": spec, "options": options}
            source = Path(tmp) / "agent-comm"
            subprocess.run(["git", "init", "-q", str(source)], check=True)
            subprocess.run(["git", "-C", str(source), "fetch", "-q", "--depth=1",
                            spec["source"], spec["revision"]], check=True)
            subprocess.run(["git", "-C", str(source), "checkout", "-q", "--detach",
                            spec["revision"]], check=True)
        result = subprocess.run([sys.executable, str(source / "tools" / "install.py"), *options],
                                stdout=subprocess.PIPE, text=True, check=True)
        return json.loads(result.stdout)


def include_chat(summary, unit, args, project=None):
    if not args.with_agent_comm:
        return True
    try:
        report = install_chat(unit, args, project, summary.get("native", {}))
        summary["agent-comm"] = report
        if not args.json:
            print("Agent Comm:", json.dumps(report, ensure_ascii=False))
        return True
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        detail = f"Agent Comm unavailable: {exc}. IAM was not rolled back."
        summary["agent-comm"] = {"error": detail}
        print(detail, file=sys.stderr)
        return False
