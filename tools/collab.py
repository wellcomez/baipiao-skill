#!/usr/bin/env python3
"""collab.py — multi-agent collaboration protocol tool (protocol v0.2, v2 storage model).

Zero dependencies: Python 3.8+ standard library. All decisions are driven by
<project root>/.iamdb/collab-files.txt; no project paths are hardcoded.

Usage (run at repo root; --project-root selects another project):
  collab.py --init --coord <ID> --authorizer <name> [--workspace <workspace>]
  collab.py --whoami <ID> [--register] [--binding <tool·model·session>]
  collab.py --wait <ID> [--interval sec] [--timeout sec]   # self-discovery poll
  collab.py --log <ID> <stage> <note>
  collab.py --state <task> <new-state> --by <ID> [--note <text>]
  collab.py --dispatch <task> --to <executor-ID> --verify <verifier-ID> [--by <dispatcher-ID>] [--workspace <workspace>]
  collab.py --accept <task> --by <verifier-ID> --verdict <pass|fail> [--evidence <text>] [--leftover <text>]
  collab.py --archive <task> [--by <ID>]
  collab.py --handover --from <old-ID> --to <new-ID> [--user <name>] [--note <text>] [--by <recorder-ID>]
  collab.py --status [--task <task>] [--id <ID>]
  collab.py --check [<ID>|<task>] [--archive-check]
  collab.py --selftest

State / stage names accept English or legacy Chinese input; new writes are English.

Exit codes: 0 green / success | 1 red / rejected | 2 usage or environment error
            3 wait timed out (--wait expired with no task)
"""

import fnmatch
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

VERSION = "0.2"

STATES = ["Pending", "Dispatched", "In Progress", "Awaiting Review",
          "Done", "Blocked", "Cancelled"]
STAGES = ["Dispatched", "In Progress", "Awaiting Review", "Done",
          "Blocked", "Cancelled", "Note"]
TERMINAL = ("Done", "Cancelled")

# Legacy Chinese values stay readable during the expand phase; all writes use English.
STATE_ALIAS = {
    "待派发": "Pending", "已派发": "Dispatched", "进行中": "In Progress",
    "待验收": "Awaiting Review", "已完成": "Done", "阻塞": "Blocked",
    "已取消": "Cancelled",
}
for _s in STATES:
    STATE_ALIAS[_s] = _s
STAGE_ALIAS = dict(STATE_ALIAS)
STAGE_ALIAS["备注"] = "Note"
STAGE_ALIAS["Note"] = "Note"

ROLES = {
    "GM": "Project Manager",
    "PD": "Product Manager",
    "arch": "Software Architect",
    "ux": "UX Designer",
    "dev": "Developer",
    "intern": "Intern",
    "contract": "Contractor",
    # QA is the canonical verifier prefix (D42); `verify` remains a legacy alias.
    "QA": "Verifier",
    "verify": "Verifier",
    "review": "Reviewer",
    "ops": "Ops",
    "chore": "Chore",
    "doc": "Documentation",
    # legacy alias (D43/D44): the `user` role was removed, and `user` is no longer the
    # human-acceptance keyword either (`human` is). Old `user-*` ledger IDs keep working.
    "user": "User-side",
    "cs": "Customer Support",
}

# Prefixes are case-insensitive on input (`gm-main` == `GM-main`): a mixed-case table invites a
# pointless failed call for anyone who types what SKILL.md's lowercase examples suggest.
ROLE_ALIASES = {k.lower(): k for k in ROLES}

HEADER_KEYS = ["Task-ID", "Title", "Executor-ID", "Role", "Verifier-ID",
               "Workspace", "Depends-On", "Due", "Status", "Protocol-Version"]
HDR_ALIAS = {"任务号": "Task-ID", "标题": "Title", "执行者ID": "Executor-ID",
             "角色": "Role", "验收者ID": "Verifier-ID", "工作区": "Workspace",
             "前置依赖": "Depends-On", "截止时间": "Due", "状态": "Status",
             "协议版本": "Protocol-Version"}
AGENT_KEYS = ["Role", "ID", "Duty", "Workspace", "Binding", "Dispatch-Right",
              "Current-Task", "Task-File", "Prereq", "Close-Command"]
AGENT_ALIAS = {"角色": "Role", "ID": "ID", "在岗": "Duty", "工作区": "Workspace",
               "绑定": "Binding", "派发权": "Dispatch-Right",
               "当前任务": "Current-Task", "任务书": "Task-File",
               "前置": "Prereq", "收尾命令": "Close-Command"}
AGENT_VALUE_ALIAS = {
    "项目经理": "Project Manager", "产品经理": "Product Manager",
    "软件架构师": "Software Architect", "UX 设计者": "UX Designer",
    "开发者": "Developer", "实习生": "Intern", "合同工": "Contractor",
    "验证者": "Verifier", "评审者": "Reviewer",
    "待命": "Standby", "进行中": "Active",
    "持有": "Holder", "无": "None",
    "就绪": "Ready", "未就绪": "Not-Ready",
}
SECTIONS = {"Goal": "目标", "Scope": "改动范围", "Red Lines": "红线",
            "Required Reading": "必读文件", "Acceptance Commands": "验收命令",
            "Acceptance Form": "验收形态", "Handover Notes": "交接注意事项"}
SIGN_LABEL = "Implementer / Verifier"
DEFAULT_SIGN_RE = r"(?:Implementer / Verifier|完成者 */ *实施者): *[A-Za-z0-9_.-]+"
SIGN_ID_RE = r"(?:Implementer / Verifier|完成者 */ *实施者): *([A-Za-z0-9_.-]+)"

LEGAL = {
    "Pending": {"Dispatched", "Cancelled"},
    "Dispatched": {"In Progress", "Blocked", "Cancelled"},
    "In Progress": {"Awaiting Review", "Blocked", "Cancelled"},
    "Awaiting Review": {"Done", "In Progress", "Blocked", "Cancelled"},
    "Blocked": {"In Progress", "Awaiting Review", "Cancelled"},
    "Done": set(),
    "Cancelled": set(),
}

DEFAULT_MANIFEST = """# Constrained-file manifest (protocol v0.2, generated by collab.py --init)
PROTOCOL_VERSION: 0.2
COLLAB_ROOT: .iamdb

FILE: decisions/*.md
FILE: agents/*.md
FILE: tasks/*/task.md
FILE: tasks/*/log.md
FILE: tasks/*/acceptance.md
NONJUDGE: tasks/*/brief.md
ARCHIVE: archive/*/*

SIGN: tasks/*/log.md#Log=rows-all
SIGN: tasks/*/acceptance.md#*=blocks-h3
SIGN: agents/*.md#Events=rows-all
SIGN: decisions/*.md#*=rows-all

SIGN_RE: (Implementer / Verifier|完成者 / 实施者): *[A-Za-z0-9_.-]+

MUST_READ: AGENTS.md
MUST_READ: .iamdb/collab-files.txt

MAX_LINES: 300
"""


class Fail(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


# ---------------------------------------------------------------- Base I/O

def read_text(path):
    return Path(path).read_text(encoding="utf-8").lstrip("\ufeff").replace("\r\n", "\n")


def read_lines(path):
    return read_text(path).split("\n")


def write_lines(path, lines):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def today():
    return datetime.now().strftime("%Y-%m-%d")


def this_month():
    return datetime.now().strftime("%Y-%m")


_CRC = []
for _i in range(256):
    _c = _i << 24
    for _ in range(8):
        _c = ((_c << 1) ^ 0x04C11DB7) if (_c & 0x80000000) else (_c << 1)
        _c &= 0xFFFFFFFF
    _CRC.append(_c)


def cksum(data):
    crc = 0
    for b in data:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ _CRC[((crc >> 24) ^ b) & 0xFF]
    n = len(data)
    while n:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ _CRC[((crc >> 24) ^ (n & 0xFF)) & 0xFF]
        n >>= 8
    return (~crc) & 0xFFFFFFFF, len(data)


# ---------------------------------------------------------------- Args and root

VALUE_FLAGS = {"manifest", "project_root", "root", "to", "verify", "by", "note",
               "evidence", "leftover", "user", "binding", "coord", "authorizer",
               "workspace", "from", "verdict", "interval", "timeout"}
MODE_FLAGS = {"init", "selftest", "register", "archive_check", "status", "check",
              "handover", "migrate", "whoami", "wait", "log", "state", "dispatch",
              "accept", "archive", "help", "write"}


def parse_args(argv):
    opts = {}
    pos = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            opts["help"] = True
            i += 1
            continue
        if a.startswith("--"):
            key = a[2:].replace("-", "_")
            if key in MODE_FLAGS:
                opts[key] = True
                i += 1
                continue
            if key in VALUE_FLAGS:
                if i + 1 >= len(argv):
                    raise Fail(f"Option {a} needs a value")
                if key in opts:
                    raise Fail(f"Duplicate option {a}")
                opts[key] = argv[i + 1]
                i += 2
                continue
            raise Fail(f"Unknown option {a}")
        pos.append(a)
        i += 1
    return opts, pos


def find_project_root(start):
    d = Path(start).resolve()
    for p in [d] + list(d.parents):
        if (p / ".iamdb" / "collab-files.txt").is_file():
            return p
    return None


def load_manifest(path):
    cfg = {"FILE": [], "NONJUDGE": [], "SIGN": [], "MUST_READ": [], "ARCHIVE": []}
    for raw in read_lines(path):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        k, sep, v = s.partition(":")
        if not sep:
            continue
        k = k.strip()
        v = v.strip()
        if k in ("FILE", "NONJUDGE", "SIGN", "MUST_READ", "ARCHIVE"):
            cfg[k].append(v)
        else:
            cfg[k] = v
    return cfg


def resolve_root(proj, cfg, opts):
    cand = opts.get("root") or os.environ.get("COLLAB_ROOT") or cfg.get("COLLAB_ROOT")
    if cand:
        p = Path(cand)
        return (p if p.is_absolute() else proj / p).resolve()
    return (proj / ".iamdb").resolve()


def load_ctx(opts):
    start = opts.get("project_root") or os.getcwd()
    proj = find_project_root(start)
    if proj is None:
        raise Fail(f"Project root not found (no .iamdb/collab-files.txt above {start})")
    mpath = Path(opts["manifest"]) if opts.get("manifest") else proj / ".iamdb" / "collab-files.txt"
    if not mpath.is_file():
        raise Fail(f"Manifest not found: {mpath}")
    cfg = load_manifest(mpath)
    return proj, cfg, resolve_root(proj, cfg, opts)


def sign_re(cfg):
    try:
        return re.compile(cfg.get("SIGN_RE") or DEFAULT_SIGN_RE)
    except re.error:
        return re.compile(DEFAULT_SIGN_RE)


def sign_ok(cfg, text):
    return bool(sign_re(cfg).search(text) or re.search(DEFAULT_SIGN_RE, text))


def rel(p, proj):
    try:
        return str(Path(p).resolve().relative_to(proj))
    except ValueError:
        return str(p)


def role_of(agent_id):
    if "-" not in agent_id:
        return None
    prefix = agent_id.split("-", 1)[0]
    return ROLES.get(prefix) or ROLE_ALIASES.get(prefix.lower())


def id_chars_ok(agent_id):
    # ID: Chinese / letters / digits / _ . - (filename-safe); the prefix must be a role abbreviation
    return all(c.isalnum() or c in "_.-" for c in agent_id)


# ID naming (ROLES.md § ID naming, D41): the identifier may be a bare number (01 / 1 are both fine)
# or a name — anything non-empty and filename-safe. There is no numeric-only rejection.


# ---------------------------------------------------------------- Task books

def parse_header(lines):
    hdr = {}
    body_start = len(lines)
    for i, l in enumerate(lines):
        if l.strip() == "---":
            body_start = i + 1
            break
        if not l.strip():
            continue
        k, sep, v = l.partition(":")
        if sep and not l.startswith((" ", "\t")):
            key = HDR_ALIAS.get(k.strip(), k.strip())
            val = v.strip()
            if key == "Status":
                val = STATE_ALIAS.get(val, val)
            hdr[key] = val
    return hdr, "\n".join(lines[body_start:])


def section(body, name):
    names = {name}
    if name in SECTIONS:
        names.add(SECTIONS[name])
    else:
        names.update(en for en, zh in SECTIONS.items() if zh == name)
    lines = body.split("\n")
    out = []
    on = False
    for l in lines:
        s = l.strip()
        if s.startswith("## "):
            on = s[3:].strip() in names
            continue
        if on:
            out.append(l)
    return "\n".join(out).strip()


def is_placeholder(text):
    t = text.strip()
    if not t:
        return True
    lines = [re.sub(r"^[-*\s]+", "", l.strip()) for l in t.splitlines()]
    lines = [l for l in lines if l and not l.startswith("```")]
    if not lines:
        return True
    return bool(re.fullmatch(r"<.*>", lines[0]))


def set_fields(path, updates):
    lines = read_lines(path)
    out = []
    in_hdr = True
    seen = set()
    for l in lines:
        if in_hdr and l.strip() == "---":
            for k in HEADER_KEYS:
                if k not in seen:
                    out.append(f"{k}: {updates.get(k, 'none')}")
            in_hdr = False
            out.append(l)
            continue
        if in_hdr:
            k, sep, _ = l.partition(":")
            if sep and l.strip() and not l.startswith((" ", "\t")):
                key = HDR_ALIAS.get(k.strip(), k.strip())
                seen.add(key)
                if key in updates:
                    out.append(f"{key}: {updates[key]}")
                    continue
            out.append(l)
            continue
        out.append(l)
    write_lines(path, out)


def scan_tasks(root):
    out = []
    tdir = root / "tasks"
    if tdir.is_dir():
        for d in sorted(tdir.iterdir()):
            f = d / "task.md"
            if d.is_dir() and f.is_file():
                hdr, body = parse_header(read_lines(f))
                out.append({"dir": d, "path": f, "hdr": hdr, "body": body, "id": d.name})
    return out


def task_by_id(tasks, tid):
    for t in tasks:
        if t["id"] == tid:
            return t
    return None


def parse_log(path):
    rows = []
    for l in read_lines(path):
        s = l.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) != 5:
            return rows, f"log row is not 5 columns: {s}"
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if cells[0] in ("Time", "时间"):
            continue
        rows.append(dict(zip(("time", "id", "stage", "note", "sign"), cells)))
        rows[-1]["stage"] = STAGE_ALIAS.get(rows[-1]["stage"], rows[-1]["stage"])
    return rows, None


def ensure_log(tdir, tid):
    p = tdir / "log.md"
    if not p.exists():
        write_lines(p, [f"# Log · {tid}", "",
                        "| Time | ID | Stage | Note | Sign |", "|---|---|---|---|---|"])
    return p


def append_log(tdir, tid, ident, stage, note):
    p = ensure_log(tdir, tid)
    note = " ".join(str(note).replace("|", "/").split())
    row = f"| {now_iso()} | {ident} | {stage} | {note} | {SIGN_LABEL}:{ident} |"
    data = p.read_text(encoding="utf-8")
    prefix = "" if (not data or data.endswith("\n")) else "\n"
    with p.open("a", encoding="utf-8") as f:
        f.write(prefix + row + "\n")


# ---------------------------------------------------------------- Agent files

def parse_machine(line):
    fields = {}
    order = []
    for part in line.split("｜"):
        k, sep, v = part.partition("=")
        if not sep:
            return None, []
        k = AGENT_ALIAS.get(k.strip(), k.strip())
        v = AGENT_VALUE_ALIAS.get(v.strip(), v.strip())
        fields[k] = v
        order.append(k)
    return fields, order


def read_agent(path):
    lines = read_lines(path)
    fields, order = None, []
    for l in lines:
        s = l.strip()
        if s and not s.startswith("#") and "｜" in s and "ID=" in s:
            fields, order = parse_machine(s)
            break
    events = []
    i = 0
    while i < len(lines):
        if lines[i].strip() in ("## Events", "## 事件"):
            j = i + 1
            while j < len(lines):
                s = lines[j].strip()
                if s.startswith("## "):
                    break
                if s.startswith("|"):
                    cells = [c.strip() for c in s.strip("|").split("|")]
                    if len(cells) == 3 and cells[0] not in ("Date", "日期") \
                            and not all(set(c) <= set("-: ") for c in cells):
                        events.append(dict(date=cells[0], text=cells[1], sign=cells[2]))
                j += 1
            break
        i += 1
    return fields or {}, order, events


def write_agent(path, fields, events):
    lines = [f"# {fields['ID']} ({fields.get('Role', '')})", "",
             "｜".join(f"{k}={fields.get(k, '-')}" for k in AGENT_KEYS), "",
             "## Events", "", "| Date | Entry | Sign |", "|---|---|---|"]
    for e in events:
        lines.append(f"| {e['date']} | {e['text']} | {e['sign']} |")
    write_lines(path, lines)


def append_agent_event(path, text, signer):
    fields, _, events = read_agent(path)
    events.append(dict(date=today(), text=text, sign=f"{SIGN_LABEL}:{signer}"))
    write_agent(path, fields, events)


def all_agents(root):
    out = []
    d = root / "agents"
    if d.is_dir():
        for f in sorted(d.glob("*.md")):
            fields, order, events = read_agent(f)
            out.append({"path": f, "id": f.stem, "fields": fields,
                        "order": order, "events": events})
    return out


def holder_agent(root):
    for a in all_agents(root):
        if a["fields"].get("Dispatch-Right") == "Holder":
            return a
    return None


def rel_cmd():
    script = Path(sys.argv[0]).resolve()
    try:
        r = str(script)
        if r.endswith(".py"):
            return f"python3 {r}"
        return f"sh {r}"
    except Exception:
        return "python3 tools/collab.py"


# ---------------------------------------------------------------- Views

def fmt_task(t):
    h = t["hdr"]
    return (f"{t['id']}  {h.get('Status', '?')}  exec={h.get('Executor-ID', '?')}"
            f"  verify={h.get('Verifier-ID', '?')}  {h.get('Title', '')}")


def run_status(root, cfg, opts):
    tasks = scan_tasks(root)
    tid = opts.get("task")
    if tid:
        tasks = [t for t in tasks if t["id"] == tid]
    h = holder_agent(root)
    print(f"[Dispatch right] {h['id'] if h else '(none! holder missing)'}")
    print(f"[Collab root] {root}")
    print("[Tasks]")
    for t in tasks:
        print("  " + fmt_task(t))
    queue = [t["id"] for t in tasks if t["hdr"].get("Status") == "Pending"]
    deps = [(t["id"], t["hdr"].get("Depends-On")) for t in tasks
            if t["hdr"].get("Depends-On") not in (None, "", "none")]
    print(f"[Pending dispatch] {', '.join(queue) or 'none'}")
    print(f"[Dependencies] {', '.join(f'{a}<-{b}' for a, b in deps) or 'none'}")
    pend = []
    ddir = root / "decisions"
    if ddir.is_dir():
        for f in sorted(ddir.glob("*.md")):
            on = False
            for l in read_lines(f):
                s = l.strip()
                if s.startswith("## "):
                    on = s[3:].strip() in ("Pending Attestation", "待追认")
                    continue
                if on and s.startswith("|"):
                    cells = [c.strip() for c in s.strip("|").split("|")]
                    if len(cells) >= 6 and cells[0] not in ("Item", "事项") \
                            and cells[4] in ("Pending", "待追认"):
                        pend.append(f"{f.stem}: {cells[0]}")
    print(f"[Pending attestation] {'; '.join(pend) or 'none'}")
    live = []
    for t in tasks:
        if t["hdr"].get("Status") in ("Dispatched", "In Progress", "Awaiting Review", "Blocked"):
            live.append(f"{t['hdr'].get('Executor-ID')}->{t['id']}（{t['hdr'].get('Status')}）")
    print(f"[In flight] {', '.join(live) or 'none'}")
    return 0


# ---------------------------------------------------------------- Self-discovery

def find_bound(tasks, ident):
    bound = [t for t in tasks
             if t["hdr"].get("Executor-ID") == ident or t["hdr"].get("Verifier-ID") == ident]
    active = [t for t in bound if t["hdr"].get("Status") not in TERMINAL]
    return bound, active


def find_actionable(tasks, ident):
    # An executor's own "Awaiting Review" task is not new work; a rejection (In Progress) wakes it.
    out = []
    for t in tasks:
        hdr = t["hdr"]
        st = hdr.get("Status")
        if st in TERMINAL:
            continue
        is_exec = hdr.get("Executor-ID") == ident
        is_verify = hdr.get("Verifier-ID") == ident
        if not (is_exec or is_verify):
            continue
        if is_exec and st == "Awaiting Review":
            continue
        out.append(t)
    return out


def cmd_wait(root, cfg, opts, pos):
    if not pos:
        raise Fail("--wait needs <ID>")
    ident = pos[0]
    if role_of(ident) is None:
        raise Fail(f"No such ID: {ident} (prefix must be a role abbrev from ROLES.md: {', '.join(ROLES)})", 1)
    if not id_chars_ok(ident):
        raise Fail(f"No such ID: {ident} (only Chinese / letters / digits / _ . - allowed)", 1)
    try:
        interval = float(opts.get("interval", 30))
        timeout = float(opts.get("timeout", 1800))
    except ValueError:
        raise Fail("--interval / --timeout must be numbers (seconds)")
    if interval <= 0 or timeout < 0:
        raise Fail("--interval must be > 0; --timeout must be >= 0 (0 = single check)")

    tasks = scan_tasks(root)
    bound, _ = find_bound(tasks, ident)
    pending = [t["id"] for t in bound
               if t["hdr"].get("Executor-ID") == ident and t["hdr"].get("Status") == "Awaiting Review"]
    extra = f"; {'/'.join(pending)} awaiting review, a rejection wakes this wait" if pending else ""
    print(f"[Wait] {ident} has no actionable task{extra}; checking every {interval:g}s, "
          f"up to {timeout:g}s (Ctrl-C to exit).")

    started = time.monotonic()
    while True:
        tasks = scan_tasks(root)
        actionable = sorted(find_actionable(tasks, ident), key=lambda t: t["id"])
        if actionable:
            t = actionable[0]
            role = "verify" if t["hdr"].get("Verifier-ID") == ident and \
                t["hdr"].get("Executor-ID") != ident else "execute"
            print(f"[New task] {t['id']} ({t['hdr'].get('Status')}, {role}) "
                  f"{t['hdr'].get('Title', '')}")
            print(f"  Next: --whoami {ident}, then follow the task book.")
            return 0
        elapsed = time.monotonic() - started
        if elapsed >= timeout:
            print(f"[Wait over] {ident} still has no task (waited {elapsed:.0f}s); start another --wait.")
            return 3
        time.sleep(min(interval, timeout - elapsed))


def deps_ready(tasks, t):
    dep = (t["hdr"].get("Depends-On") or "none").strip()
    if dep in ("", "none"):
        return True
    for d in re.split(r"[,，\s]+", dep):
        if not d or d == "none":
            continue
        dt = task_by_id(tasks, d)
        if not dt or dt["hdr"].get("Status") != "Done":
            return False
    return True


def cmd_whoami(proj, root, cfg, opts, pos):
    if not pos:
        raise Fail("--whoami needs <ID>")
    ident = pos[0]
    role = role_of(ident)
    if role is None:
        raise Fail(f"No such ID: {ident} (prefix must be a role abbrev from ROLES.md: {', '.join(ROLES)})", 1)
    if not id_chars_ok(ident):
        raise Fail(f"No such ID: {ident} (only Chinese / letters / digits / _ . - allowed)", 1)
    tasks = scan_tasks(root)
    apath = root / "agents" / f"{ident}.md"
    fields, order, events = read_agent(apath) if apath.is_file() else ({}, [], [])
    bound, active = find_bound(tasks, ident)
    holder = holder_agent(root)
    is_holder = bool(holder and holder["id"] == ident)

    print(f"[Identity] {role} {ident} (dispatch right: {'holder' if is_holder else 'none'})")
    print(f"[Workspace] {fields.get('Workspace') or opts.get('workspace') or '-'}")
    print(f"[Binding] {fields.get('Binding') if fields else 'TBD (tool·model·session)'}")

    task = active[0] if active else None
    if task:
        print(f"[Task] {task['id']} ({task['hdr'].get('Status')})")
    elif bound:
        print(f"[Task] none (previous task {bound[0]['id']} closed out; treat as waiting)")
    else:
        print("[Task] none (waiting)")

    def show(label, key):
        lines = section(task["body"], key).splitlines() or ["(none)"]
        print(f"  {label}:")
        print("\n".join("    " + l for l in lines))

    if task:
        print(f"[Constraints (from task book {task['id']})]")
        show("Red lines", "Red Lines")
        show("Required reading", "Required Reading")
        show("Acceptance commands", "Acceptance Commands")
        show("Acceptance form", "Acceptance Form")

    print("[Hard rules summary]")
    print("  1. Task book is the sole authority: no task book, no work.")
    print("  2. Signature = milestone: state changes / verdicts are signed by the tool.")
    print("  3. Red blocks: never report completion while the full check is red.")
    print("  4. No self-verification: verifier != executor; the verifier runs the acceptance form "
          "once (the executor only smoke-checks); never sign for others.")
    print("  5. Record files are write-only: use --log / --accept / --register; do not read ledgers in full.")
    print("  6. Do not change IDs / role / dependencies / verifier in the task book; do not expand scope.")

    if is_holder and not task:
        print("[Conclusion] Dispatcher (manager): dispatch with --dispatch; track with --status; "
              "cleanup dead tasks via /iam-config.")

    registered = apath.is_file()
    if not registered:
        machine = {
            "Role": role, "ID": ident,
            "Duty": "Active" if task and task["hdr"].get("Status") == "In Progress" else "Standby",
            "Workspace": opts.get("workspace") or (task["hdr"].get("Workspace") if task else "-") or "-",
            "Binding": opts.get("binding") or "TBD (tool·model·session)",
            "Dispatch-Right": "Holder" if is_holder else "None",
            "Current-Task": task["id"] if task else "none",
            "Task-File": rel(task["path"], proj) if task else "-",
            "Prereq": "Ready" if (not task or deps_ready(tasks, task)) else "Not-Ready",
            "Close-Command": rel_cmd(),
        }
        print("[Self-register] This ID is not in the roster; persist this line with your own tool:")
        print("  " + "｜".join(f"{k}={machine[k]}" for k in AGENT_KEYS))
        print(f"  Command: <tool> --whoami {ident} --register --binding '<tool·model·session>'")
    else:
        print("[Registered] " + str(apath))

    want_register = bool(opts.get("register"))
    if want_register:
        machine = dict(fields) if fields else {}
        machine.update({
            "Role": role, "ID": ident,
            "Duty": "Active" if task and task["hdr"].get("Status") == "In Progress" else "Standby",
            "Workspace": fields.get("Workspace") if fields.get("Workspace") else (opts.get("workspace") or (task["hdr"].get("Workspace") if task else "-")),
            "Binding": opts.get("binding") or fields.get("Binding") or "TBD (tool·model·session)",
            "Dispatch-Right": fields.get("Dispatch-Right") or ("Holder" if is_holder else "None"),
            "Current-Task": task["id"] if task else "none",
            "Task-File": rel(task["path"], proj) if task else "-",
            "Prereq": "Ready" if (not task or deps_ready(tasks, task)) else "Not-Ready",
            "Close-Command": rel_cmd(),
        })
        if not registered:
            events = [dict(date=today(), text="Registered in roster", sign=f"{SIGN_LABEL}:{ident}")]
        write_agent(apath, machine, events)
        print("[Written] " + str(apath))

    if task:
        if task["hdr"].get("Executor-ID") == ident:
            print("[Conclusion] Ready to start: read the task book (brief for background), work by red lines; "
                  "run a local smoke check on the touched path; close with --state 'Awaiting Review'. "
                  "The verifier runs the acceptance form once — do not duplicate it.")
            print("[Steps] Start: 1) read task book 2) build 3) smoke check 4) --state 'Awaiting Review'")
        elif task["hdr"].get("Verifier-ID") == ident:
            print("[Conclusion] Ready to verify: run the acceptance form once -> check the form "
                  "item by item -> --accept with verdict and evidence.")
            print("[Steps] Verify: 1) run acceptance commands 2) check the form 3) --accept 4) full check")
    elif not is_holder:
        print("[Conclusion] Waiting: no task bound. Rerun --whoami on every message; never invent tasks.")
    return 0



def cmd_log(proj, root, cfg, opts, pos):
    if len(pos) < 3:
        raise Fail("Usage: --log <ID> <stage> <note>")
    ident, stage, note = pos[0], STAGE_ALIAS.get(pos[1], pos[1]), " ".join(pos[2:])
    if stage not in STAGES:
        raise Fail(f"Stage must be one of: {' / '.join(STAGES)}", 1)
    tasks = scan_tasks(root)
    _, active = find_bound(tasks, ident)
    if not active:
        raise Fail(f"{ident} has no active task; cannot log (run --whoami to see the binding)", 1)
    if len(active) > 1:
        raise Fail(f"{ident} has multiple tasks: {', '.join(t['id'] for t in active)}; "
                   "use --state / --accept to target one", 1)
    t = active[0]
    append_log(t["dir"], t["id"], ident, stage, note)
    print(f"OK {rel(t['dir'] / 'log.md', proj)}: {ident} · {stage}")
    return 0


def cmd_state(root, cfg, opts, pos):
    if len(pos) < 2:
        raise Fail("Usage: --state <task> <new-state> --by <ID> [--note <text>]")
    tid, new = pos[0], STATE_ALIAS.get(pos[1], pos[1])
    by = opts.get("by")
    if not by:
        raise Fail("--state needs --by <ID>")
    if new not in STATES:
        raise Fail(f"State must be one of: {' / '.join(STATES)}", 1)
    tasks = scan_tasks(root)
    t = task_by_id(tasks, tid)
    if not t:
        raise Fail(f"Task not found: {tid}", 1)
    old = t["hdr"].get("Status", "?")
    if new == "Dispatched":
        raise Fail("Pending -> Dispatched is only allowed via --dispatch", 1)
    if new == "Done":
        raise Fail("Done can only be set by the verifier via --accept", 1)
    if new not in LEGAL.get(old, set()):
        raise Fail(f"Illegal state transition: {old} -> {new}", 1)
    holder = holder_agent(root)
    holder_id = holder["id"] if holder else None
    executor = t["hdr"].get("Executor-ID")
    verifier = t["hdr"].get("Verifier-ID")
    if new == "Awaiting Review" and by != executor:
        raise Fail("Only the executor can move their task to Awaiting Review", 1)
    if old == "Awaiting Review" and new == "In Progress" and by != verifier:
        raise Fail("Only the verifier can send Awaiting Review back to In Progress", 1)
    if new == "Cancelled" and by not in (holder_id, executor):
        raise Fail("Only the dispatch-right holder or the executor can cancel", 1)
    if new == "Blocked" and by not in (holder_id, executor, verifier):
        raise Fail("Only the dispatcher / executor / verifier can mark Blocked", 1)
    note = opts.get("note") or f"{old} -> {new}"
    set_fields(t["path"], {"Status": new})
    append_log(t["dir"], tid, by, new, note)
    print(f"OK {tid}: {old} -> {new} (signed {by})")
    if new == "Awaiting Review" and not re.search(
            r"verif|test|case|typecheck|guard|e2e|probe|check|command|exit|smoke|验证|测试|检查|命令|退出码",
            note, re.I):
        print("[Hint] No check info in the hand-off: include artifacts, the local smoke check "
              "(command + result) and leftovers in --note; the verifier runs the acceptance form once.")
    return 0


def cmd_dispatch(root, cfg, opts, pos):
    if not pos:
        raise Fail("Usage: --dispatch <task> --to <executor-ID> --verify <verifier-ID>")
    tid = pos[0]
    to = opts.get("to")
    verify = opts.get("verify")
    if not to or not verify:
        raise Fail("--dispatch needs --to <executor-ID> and --verify <verifier-ID>")
    tasks = scan_tasks(root)
    t = task_by_id(tasks, tid)
    if not t:
        raise Fail(f"Task not found: {tid}", 1)
    state = t["hdr"].get("Status")
    if state != "Pending":
        raise Fail(f"{tid} is {state}; only Pending tasks can be dispatched", 1)
    missing = [s for s in ("Goal", "Scope", "Acceptance Commands", "Acceptance Form")
               if is_placeholder(section(t["body"], s))]
    if missing:
        raise Fail(f"Task book is missing key sections: {' / '.join(missing)} "
                   "(drafts may leave them empty; fill them before dispatch)", 1)
    if role_of(to) is None or not id_chars_ok(to):
        raise Fail(f"Invalid --to ID: {to} (format: role-name, letters / digits / Chinese, e.g. dev-xiaozhu)", 1)
    if verify != "human" and (role_of(verify) is None or not id_chars_ok(verify)):  # human = the user themselves accepts (D44)
        raise Fail(f"Invalid --verify ID: {verify} (same format; or 'human' for the user themselves)", 1)
    holder = holder_agent(root)
    if not holder:
        raise Fail("No dispatch-right holder (exactly one agent must have Dispatch-Right=Holder)", 1)
    by = opts.get("by") or holder["id"]
    if by != holder["id"]:
        raise Fail(f"Dispatch right belongs to {holder['id']}; --by {by} is not allowed", 1)
    if to == verify:
        raise Fail("Executor = verifier (self-verification is not allowed)", 1)
    if to == holder["id"] or verify == holder["id"]:
        raise Fail("The dispatcher cannot also be executor / verifier", 1)
    workspace = opts.get("workspace") or t["hdr"].get("Workspace") or "-"
    set_fields(t["path"], {"Executor-ID": to, "Verifier-ID": verify,
                           "Workspace": workspace, "Status": "Dispatched"})
    append_log(t["dir"], tid, by, "Dispatched", f"Dispatched to {to}, verifier {verify}")
    print(f"OK {tid} dispatched: executor {to}, verifier {verify} (signed {by})")
    print(f"  Next: /iam-worker init {to}")
    return 0


def cmd_accept(root, cfg, opts, pos):
    if not pos:
        raise Fail("Usage: --accept <task> --by <verifier-ID> --verdict <pass|fail>")
    tid = pos[0]
    by = opts.get("by")
    verdict = {"通过": "pass", "不通过": "fail"}.get(opts.get("verdict"), opts.get("verdict"))
    if not by or verdict not in ("pass", "fail"):
        raise Fail("--accept needs --by <verifier-ID> and --verdict <pass|fail>")
    tasks = scan_tasks(root)
    t = task_by_id(tasks, tid)
    if not t:
        raise Fail(f"Task not found: {tid}", 1)
    state = t["hdr"].get("Status")
    if state != "Awaiting Review":
        raise Fail(f"{tid} is {state}; only Awaiting Review tasks can be accepted", 1)
    verifier = t["hdr"].get("Verifier-ID")
    executor = t["hdr"].get("Executor-ID")
    if by != verifier:
        raise Fail(f"Verifier-ID is {verifier}; {by} cannot accept (no self-verification / signing for others)", 1)
    if by == executor:
        raise Fail("Verifier = executor (self-verification is not allowed)", 1)
    form = section(t["body"], "Acceptance Form").strip().splitlines()
    form = form[0].lstrip("- ").strip() if form else "-"
    evidence = " ".join((opts.get("evidence") or "-").split())
    leftover = " ".join((opts.get("leftover") or "none").split())
    apath = t["dir"] / "acceptance.md"
    if not apath.exists():
        write_lines(apath, [f"# Acceptance · {tid}"])
    block = ["", f"### {tid} {t['hdr'].get('Title', '')}", "",
             f"- Acceptance form: {form}", f"- Verdict: {verdict}",
             f"- Evidence: {evidence}", f"- Leftovers: {leftover}", "",
             f"{SIGN_LABEL}:{by}"]
    with apath.open("a", encoding="utf-8") as f:
        f.write("\n".join(block) + "\n")
    new_state = "Done" if verdict == "pass" else "In Progress"
    set_fields(t["path"], {"Status": new_state})
    append_log(t["dir"], tid, by, new_state,
               f"Acceptance {verdict}" + (f": {evidence}" if evidence != "-" else ""))
    print(f"OK {tid} acceptance {verdict} -> {new_state} (signed {by})")
    if evidence in ("-", ""):
        print("[Hint] Acceptance evidence is empty: list the command + result per item, plus failed / "
              "doubtful items.")
    if verdict == "pass":
        print(f"  After close-out, the lead archives it: --archive {tid}")
    return 0


def cmd_archive(proj, root, cfg, opts, pos):
    if not pos:
        raise Fail("Usage: --archive <task>")
    tid = pos[0]
    tasks = scan_tasks(root)
    t = task_by_id(tasks, tid)
    if not t:
        raise Fail(f"Task not found: {tid}", 1)
    state = t["hdr"].get("Status")
    if state not in TERMINAL:
        raise Fail(f"{tid} is {state}; only Done / Cancelled tasks can be archived", 1)
    by = opts.get("by") or (holder_agent(root) or {}).get("id") or "-"
    dest = root / "archive" / this_month() / tid
    if dest.exists():
        raise Fail(f"Archive target exists: {dest}", 1)
    append_log(t["dir"], tid, by, "Note", f"Archived to {rel(dest, proj)}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(t["dir"]), str(dest))
    print(f"OK {tid} archived: {rel(dest, proj)}")
    return 0


def decisions_file(root, user=None):
    d = root / "decisions"
    d.mkdir(parents=True, exist_ok=True)
    if user:
        return d / f"{user}.md"
    files = sorted(d.glob("*.md"))
    if len(files) == 1:
        return files[0]
    raise Fail("decisions/ must contain exactly one user file; select it with --user <name>", 1)


TABLE_HEADERS = {
    "Authorizations": "| Date | Item | Authorizer | Effective | Sign |",
    "Handover": "| Date | From | To | Authorizer | Note | Sign |",
    "Pending Attestation": "| Item | Decider | Time | Basis | Status | Sign |",
}


def append_table_row(path, heading, row):
    header = TABLE_HEADERS.get(heading, "| Date | Item | Authorizer | Effective | Sign |")
    sep = "|" + "---|" * (header.count("|") - 1)
    if not path.exists():
        write_lines(path, [f"# User decision book · {path.stem}", "", f"## {heading}", "",
                           header, sep])
    lines = read_lines(path)
    hi = None
    for i, l in enumerate(lines):
        if l.strip() == f"## {heading}":
            hi = i
            break
    if hi is None:
        lines += ["", f"## {heading}", "", header, sep]
        hi = len(lines) - 5
    last = None
    for j in range(hi + 1, len(lines)):
        s = lines[j].strip()
        if s.startswith("## ") and s != f"## {heading}":
            break
        if s.startswith("|"):
            last = j
    if last is None:
        last = hi + 1
        lines.insert(last + 1, sep)
        last += 1
    lines.insert(last + 1, row)
    write_lines(path, lines)


def cmd_handover(proj, root, cfg, opts, pos):
    frm = opts.get("from")
    to = opts.get("to")
    if not frm or not to:
        raise Fail("Usage: --handover --from <old-ID> --to <new-ID> [--user <name>] [--note <text>]")
    af = root / "agents" / f"{frm}.md"
    at = root / "agents" / f"{to}.md"
    if not af.is_file() or not at.is_file():
        raise Fail("Both sides must already be registered in agents/", 1)
    ff, _, ef = read_agent(af)
    ft, _, et = read_agent(at)
    if ff.get("Dispatch-Right") != "Holder":
        raise Fail(f"{frm} does not hold the dispatch right", 1)
    by = opts.get("by") or frm
    note = " ".join((opts.get("note") or "dispatch-right handover").split())
    ff["Dispatch-Right"] = "None"
    ft["Dispatch-Right"] = "Holder"
    write_agent(af, ff, ef)
    write_agent(at, ft, et)
    append_agent_event(af, f"Dispatch-right handover: {frm} -> {to} ({note})", by)
    append_agent_event(at, f"Dispatch-right handover: {frm} -> {to} ({note})", by)
    user = opts.get("user")
    dpath = decisions_file(root, user)
    append_table_row(dpath, "Handover",
                     f"| {today()} | {frm} | {to} | {user or '-'} | {note} | {SIGN_LABEL}:{by} |")
    print(f"OK dispatch right: {frm} -> {to} (signed {by}); recorded in {rel(dpath, proj)}")
    return 0



class Findings:
    def __init__(self):
        self.red = []
        self.warn = []

    def bad(self, msg):
        self.red.append(msg)

    def hint(self, msg):
        self.warn.append(msg)

    def report(self):
        for m in self.red:
            print(f"[RED]  {m}")
        for m in self.warn:
            print(f"[Hint] {m}")
        print(f"\nRED {len(self.red)} | Hint {len(self.warn)}")
        return 1 if self.red else 0


def machine_ok(fields, order):
    return order == AGENT_KEYS and all(k in fields for k in AGENT_KEYS)


def cmd_check(proj, root, cfg, opts, pos):
    f = Findings()
    tasks = scan_tasks(root)
    agents = all_agents(root)
    scope = pos[0] if pos else None
    if scope:
        tasks = [t for t in tasks if t["id"] == scope] or tasks
        agents = [a for a in agents if a["id"] == scope] or agents

    # manifest
    if "PROTOCOL_VERSION" not in cfg:
        f.bad(f"Manifest is missing PROTOCOL_VERSION: {proj / '.iamdb' / 'collab-files.txt'}")

    # required reading
    for p in cfg["MUST_READ"]:
        if not (proj / p).exists():
            f.bad(f"Required reading is missing: {p}")

    # agent files
    for a in agents:
        if not a["fields"]:
            f.bad(f"Agent file has no machine line: {rel(a['path'], root)}")
            continue
        if not machine_ok(a["fields"], a["order"]):
            f.bad(f"Agent machine line is missing fields or out of order: {rel(a['path'], root)} "
                  f"(expected {' | '.join(AGENT_KEYS)})")
        if a["fields"].get("ID") != a["id"]:
            f.bad(f"Agent ID does not match the file name: {rel(a['path'], root)} (ID={a['fields'].get('ID')})")
        if a["fields"].get("Dispatch-Right") not in ("Holder", "None"):
            f.bad(f"Invalid Dispatch-Right value: {rel(a['path'], root)}")
        if a["fields"].get("Duty") not in ("Active", "Standby"):
            f.bad(f"Invalid Duty value: {rel(a['path'], root)}")
        for e in a["events"]:
            if not sign_ok(cfg, e["sign"]):
                f.bad(f"Agent event is unsigned: {rel(a['path'], root)} \"{e['text']}\"")

    holders = [a for a in all_agents(root) if a["fields"].get("Dispatch-Right") == "Holder"]
    if len(holders) > 1:
        f.bad(f"More than one dispatch-right holder: {', '.join(a['id'] for a in holders)}")
    elif not holders:
        f.hint("No dispatch-right holder (a cold-start ledger should have exactly one Dispatch-Right=Holder)")
    holder_id = holders[0]["id"] if len(holders) == 1 else None

    # tasks
    for t in tasks:
        h = t["hdr"]
        for k in HEADER_KEYS:
            if k not in h:
                f.bad(f"Task book is missing header field: {t['id']} lacks {k}")
        if h.get("Task-ID") != t["id"]:
            f.bad(f"Task-ID does not match the directory name: {t['id']} vs {h.get('Task-ID')}")
        state = h.get("Status")
        if state not in STATES:
            f.bad(f"Illegal task status: {t['id']} -> {state}")
        ex, ve = h.get("Executor-ID", "none"), h.get("Verifier-ID", "none")
        if state in ("Dispatched", "In Progress", "Awaiting Review"):
            if ex in ("none", "", None) or ve in ("none", "", None):
                f.bad(f"{state} tasks need both executor and verifier: {t['id']}")
        if ex not in ("none", "", None) and ve not in ("none", "", None):
            if ex == ve:
                f.bad(f"Executor = verifier: {t['id']}")
            if holder_id and holder_id in (ex, ve):
                f.bad(f"Dispatcher also acts as executor / verifier: {t['id']} ({holder_id})")

        # log
        lp = t["dir"] / "log.md"
        if not lp.exists():
            (f.hint if state == "Pending" else f.bad)(
                f"Missing task log: {rel(t['dir'], root)}/log.md")
            rows = []
        else:
            rows, err = parse_log(lp)
            if err:
                f.bad(f"{rel(lp, root)}: {err}")
            for r in rows:
                if r["stage"] not in STAGES:
                    f.bad(f"Illegal log stage: {rel(lp, root)} \"{r['stage']}\"")
                if not sign_ok(cfg, r["sign"]):
                    f.bad(f"Log row is unsigned: {rel(lp, root)} {r['time']} {r['id']}")
            times = [r["time"] for r in rows]
            if times != sorted(times):
                f.hint(f"Log timestamps go backwards (interleaved writes?): {rel(lp, root)}")

        # acceptance
        ap = t["dir"] / "acceptance.md"
        if state == "Done":
            if not ap.exists():
                f.bad(f"Done but no acceptance record: {rel(t['dir'], root)}/acceptance.md")
            else:
                blocks = []
                cur = None
                for l in read_lines(ap):
                    if l.strip().startswith("### "):
                        cur = []
                        blocks.append(cur)
                    elif cur is not None:
                        cur.append(l)
                for b in blocks or [[]]:
                    body = "\n".join(b)
                    if not sign_ok(cfg, body):
                        f.bad(f"Acceptance block is unsigned: {rel(ap, root)}")
                last_done = [r for r in rows if r["stage"] == "Done"]
                if last_done:
                    m = re.search(SIGN_ID_RE, last_done[-1]["sign"])
                    if not m or m.group(1) != ve:
                        f.bad(f"Done log row is not signed by the verifier: {rel(lp, root)} (verifier {ve})")
                else:
                    f.bad(f"Task is Done but the log has no Done row: {rel(lp, root)}")
        elif ap.exists():
            f.hint(f"Unfinished task already has an acceptance record (review notes?): {rel(ap, root)}")

        # brief (not a criterion)
        bp = t["dir"] / "brief.md"
        if not bp.exists():
            f.hint(f"Missing dispatch context (does not block work): {rel(t['dir'], root)}/brief.md")
        else:
            btext = read_text(bp)
            m = re.search(r"(?:Task book fingerprint|任务书指纹): cksum=(\d+) size=(\d+)", btext)
            if m:
                crc, size = cksum(t["path"].read_bytes())
                if int(m.group(1)) != crc or int(m.group(2)) != size:
                    f.hint(f"brief fingerprint is stale (task book changed; dispatcher should re-check): "
                           f"{rel(bp, root)} (brief cksum={m.group(1)} size={m.group(2)}; "
                           f"now cksum={crc} size={size})")
            else:
                f.hint(f"brief has no task-book fingerprint: {rel(bp, root)}")
            for w in ("必须", "不得", "禁止", "MUST", "MUST NOT", "PROHIBITED"):
                if w in btext:
                    f.hint(f"brief contains a criterion word \"{w}\" (criteria belong in the task book): "
                           f"{rel(bp, root)}")

    # agent cache pointers (finished tasks may be archived)
    for a in agents:
        cur = a["fields"].get("Current-Task")
        if cur and cur != "none":
            tt = task_by_id(scan_tasks(root), cur)
            if not tt:
                archived = sorted((root / "archive").glob(f"*/{cur}/task.md"))
                if archived:
                    f.hint(f"Current task is archived (next --whoami treats it as waiting): "
                           f"{rel(a['path'], root)} -> {cur}")
                else:
                    f.bad(f"Current task points to a nonexistent task: {rel(a['path'], root)} -> {cur}")
            elif tt["hdr"].get("Status") in TERMINAL:
                f.hint(f"Current task is closed (next --whoami treats it as waiting): "
                       f"{rel(a['path'], root)} -> {cur}")

    # decision book
    ddir = root / "decisions"
    if not ddir.is_dir():
        f.bad("Missing decisions/ directory (user decision book)")
    else:
        for fpath in sorted(ddir.glob("*.md")):
            on = False
            for l in read_lines(fpath):
                s = l.strip()
                if s.startswith("## "):
                    on = True
                    continue
                if on and s.startswith("|"):
                    cells = [c.strip() for c in s.strip("|").split("|")]
                    if all(set(c) <= set("-: ") for c in cells) \
                            or cells[0] in ("Date", "Item", "日期", "事项"):
                        continue
                    if not sign_ok(cfg, cells[-1]):
                        f.bad(f"Decision row is unsigned: {rel(fpath, root)} \"{cells[0]}\"")

    # copy ban (no agents/ or tasks/ outside the collab root)
    for dirpath, dirnames, filenames in os.walk(proj):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "dist")]
        cur = Path(dirpath)
        if cur == root or root in cur.parents:
            continue
        for d in list(dirnames):
            if d in ("agents", "tasks"):
                f.bad(f"Found {d}/ outside the collab root (copy ban): {rel(cur / d, proj)}")

    # size
    max_lines = int(cfg.get("MAX_LINES") or 300)
    for p in sorted(root.rglob("*.md")):
        if any(x in p.parts for x in ("archive",)):
            continue
        try:
            n = len(read_lines(p))
        except OSError:
            continue
        if n > max_lines:
            f.hint(f"File too long (>{max_lines} lines); archive or externalize evidence: "
                   f"{rel(p, root)} ({n} lines)")

    # cold zone (optional)
    if opts.get("archive_check"):
        for ad in sorted((root / "archive").glob("*/*")) if (root / "archive").is_dir() else []:
            if not (ad / "task.md").is_file():
                f.hint(f"Archived directory has no task.md: {rel(ad, root)}")

    print(f"Project root: {proj}")
    print(f"Collab root:  {root}")
    return f.report()


# ---------------------------------------------------------------- Init

def cmd_init(opts, pos):
    proj = Path(opts.get("project_root") or os.getcwd()).resolve()
    if not proj.is_dir():
        raise Fail(f"Project root does not exist: {proj}")
    mpath = proj / ".iamdb" / "collab-files.txt"
    if mpath.exists():
        raise Fail(f"Already exists, refusing to overwrite: {mpath}", 1)
    coord = opts.get("coord") or "GM-lead"
    authorizer = opts.get("authorizer")
    if not authorizer:
        raise Fail("--init needs --authorizer <name> (recorded in the user decision book)")
    role = role_of(coord)
    if role is None:
        raise Fail(f"Invalid --coord ID: {coord}", 1)
    tpl = Path(__file__).resolve().parent.parent / "templates" / "collab-files.txt"
    manifest = read_text(tpl) if tpl.is_file() else DEFAULT_MANIFEST
    mpath.parent.mkdir(parents=True, exist_ok=True)
    mpath.write_text(manifest, encoding="utf-8")
    cfg = load_manifest(mpath)
    root = resolve_root(proj, cfg, opts)
    for sub in ("agents", "tasks", "decisions", "archive"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    userfile = root / "decisions" / f"{authorizer}.md"
    if not userfile.exists():
        write_lines(userfile, [
            f"# User decision book · {authorizer}", "",
            "## Authorizations", "",
            "| Date | Item | Authorizer | Effective | Sign |", "|---|---|---|---|---|",
            f"| {today()} | Cold start: authorizes {coord} as the first dispatcher | {authorizer} | "
            f"{today()} | {SIGN_LABEL}:{coord} |",
            "", "## Handover", "",
            "| Date | From | To | Authorizer | Note | Sign |", "|---|---|---|---|---|---|",
            "", "## Pending Attestation", "",
            "| Item | Decider | Time | Basis | Status | Sign |", "|---|---|---|---|---|---|"])
    apath = root / "agents" / f"{coord}.md"
    if not apath.exists():
        write_agent(apath, {
            "Role": role, "ID": coord, "Duty": "Standby",
            "Workspace": opts.get("workspace") or "-",
            "Binding": opts.get("binding") or "TBD (tool · model · session)",
            "Dispatch-Right": "Holder", "Current-Task": "none", "Task-File": "-",
            "Prereq": "Ready", "Close-Command": rel_cmd(),
        }, [dict(date=today(), text=f"Cold start: authorized by {authorizer} as the first dispatcher",
                 sign=f"{SIGN_LABEL}:{coord}")])
    print(f"OK cold start complete: {proj}")
    print(f"  Manifest:     {rel(mpath, proj)}")
    print(f"  Collab root:  {rel(root, proj)} (agents/ tasks/ decisions/ archive/)")
    print(f"  Dispatcher:   {coord} ({role}), Dispatch-Right=Holder")
    print(f"  Decision book: {rel(userfile, proj)}")
    return 0


# ---------------------------------------------------------------- Selftest

def selftest():
    tmp = Path(tempfile.mkdtemp(prefix="collab-v2-"))
    proj = tmp / "proj"
    (proj / "tools").mkdir(parents=True)
    (proj / "AGENTS.md").write_text("# selftest project\n", encoding="utf-8")
    me = str(Path(__file__).resolve())
    results = []

    def run(*args, expect=0, base=None):
        p = subprocess.run([sys.executable, me, "--project-root", str(base or proj), *args],
                           capture_output=True, text=True)
        ok = p.returncode == expect
        results.append((ok, " ".join(args), expect, p.returncode,
                        (p.stdout + p.stderr)[-800:]))
        return p

    def task_text(tid, state="Pending", accept="echo ok"):
        return f"""Task-ID:      {tid}
Title:        selftest task
Executor-ID:  none
Role:         Developer
Verifier-ID:  none
Workspace:    selftest
Depends-On:   none
Due:          none
Status:       {state}
Protocol-Version: 0.2

---

## Goal

Selftest fixture

## Scope

- In scope: none
- Out of scope: none

## Red Lines

- none

## Required Reading

- AGENTS.md

## Acceptance Commands

```
{accept}
```

## Acceptance Form

- Mechanical: exit code 0

## Handover Notes

- none
"""

    run("--init", "--coord", "GM-xiaoli", "--authorizer", "tester-user")
    root = proj / ".iamdb"
    assert (root / "agents" / "GM-xiaoli.md").is_file()
    assert (root / "decisions" / "tester-user.md").is_file()
    run("--check")
    run("--status")

    # ID format: role prefix + identifier; missing prefix or spaces still rejected
    run("--whoami", "ux-小李")
    run("--whoami", "dev-小猪")
    run("--whoami", "小猪", expect=1)
    run("--whoami", "dev-小 猪", expect=1)
    # ID naming (D41): a bare number is a legal identifier — dev-01 self-registers, then waits
    run("--whoami", "dev-01", expect=0)
    run("--wait", "dev-01", "--timeout", "0", expect=3)
    # verifier prefix (D42): QA is canonical, verify stays as a legacy alias
    run("--whoami", "qa-小张", expect=0)
    run("--whoami", "verify-zhang", expect=0)

    tid = "T-20261208-01"
    tdir = root / "tasks" / tid
    tdir.mkdir(parents=True)
    # 1) placeholder acceptance command -> dispatch refuses (dev-01 passes ID checks: D41, numbers legal)
    (tdir / "task.md").write_text(task_text(tid, accept="<acceptance command>"), encoding="utf-8")
    p = run("--dispatch", tid, "--to", "dev-01", "--verify", "verify-zhang", expect=1)
    assert "missing key sections" in (p.stdout + p.stderr)
    # 2) real content -> dispatch succeeds
    (tdir / "task.md").write_text(task_text(tid), encoding="utf-8")
    run("--dispatch", tid, "--to", "dev-yihao", "--verify", "verify-zhang")
    # 3) self-discovery: --wait sees the task; no task -> exit 3
    p = run("--wait", "dev-yihao", "--interval", "1", "--timeout", "5")
    assert "selftest task" in p.stdout, p.stdout
    run("--wait", "dev-sandao", "--timeout", "0", expect=3)
    run("--whoami", "dev-yihao")
    run("--whoami", "dev-yihao", "--register", "--binding", "Qoder·selftest·-")
    # 4) state progression (Chinese input alias accepted); self-verify refused
    run("--state", tid, "进行中", "--by", "dev-yihao")
    run("--state", tid, "Awaiting Review", "--by", "dev-yihao")
    # executor --wait is not actionable at Awaiting Review; verifier's is
    run("--wait", "dev-yihao", "--timeout", "0", expect=3)
    p = run("--wait", "verify-zhang", "--timeout", "0")
    assert tid in p.stdout, p.stdout
    run("--accept", tid, "--by", "dev-yihao", "--verdict", "pass", expect=1)
    run("--whoami", "verify-zhang", "--register")
    run("--accept", tid, "--by", "verify-zhang", "--verdict", "pass", "--evidence", "selftest")
    # 5) Done task cannot be dispatched again
    run("--dispatch", tid, "--to", "dev-xiaozhu", "--verify", "verify-zhang", expect=1)
    # 6) brief fingerprint (hint only, never red)
    (tdir / "brief.md").write_text(
        f"Task-ID: {tid}\nTask book: tasks/{tid}/task.md\n"
        f"Task book fingerprint: cksum=1 size=1\nAuthor: GM-xiaoli\n",
        encoding="utf-8")
    p = run("--check")
    assert "fingerprint is stale" in (p.stdout + p.stderr)
    # 7) bad log stage -> red
    lp = tdir / "log.md"
    saved = read_text(lp)
    with lp.open("a", encoding="utf-8") as fh:
        fh.write("| 2026-12-08T00:00:00+08:00 | dev-yihao | bogus | x | "
                 "Implementer / Verifier:dev-yihao |\n")
    run("--check", expect=1)
    lp.write_text(saved, encoding="utf-8")
    # 8) archive -> moved into archive/, check stays green
    run("--archive", tid)
    assert (root / "archive" / this_month() / tid / "task.md").is_file()
    run("--check")
    # 9) second dispatch-right holder -> red
    (root / "agents" / "GM-lisi.md").write_text(
        "# GM-lisi (Project Manager)\n\n"
        "角色=项目经理｜ID=GM-lisi｜在岗=待命｜工作区=-｜绑定=-｜派发权=持有｜"
        "当前任务=none｜任务书=-｜前置=就绪｜收尾命令=-\n",
        encoding="utf-8")
    run("--check", expect=1)
    (root / "agents" / "GM-lisi.md").unlink()
    # 10) dispatch-right handover
    (root / "agents" / "GM-lisi.md").write_text(
        "# GM-lisi (Project Manager)\n\n"
        "Role=Project Manager｜ID=GM-lisi｜Duty=Standby｜Workspace=-｜Binding=-｜"
        "Dispatch-Right=None｜Current-Task=none｜Task-File=-｜Prereq=Ready｜Close-Command=-\n\n"
        "## Events\n\n| Date | Entry | Sign |\n|---|---|---|\n",
        encoding="utf-8")
    run("--handover", "--from", "GM-xiaoli", "--to", "GM-lisi", "--user", "tester-user", "--note", "selftest handover")
    run("--check")

    # 11) legacy Chinese ledger still reads green (bilingual parse, Chinese write untouched)
    p2 = tmp / "legacy"
    (p2 / "tools").mkdir(parents=True)
    (p2 / "AGENTS.md").write_text("# legacy project\n", encoding="utf-8")
    run("--init", "--coord", "GM-old", "--authorizer", "legacy-user", base=p2)
    r2 = p2 / ".iamdb"
    ltid = "T-20260101-01"
    ltdir = r2 / "tasks" / ltid
    ltdir.mkdir(parents=True)
    (ltdir / "task.md").write_text(f"""任务号:     {ltid}
标题:       旧账本任务
执行者ID:   dev-old
角色:       开发者
验收者ID:   verify-old
工作区:     旧窝
前置依赖:   none
截止时间:   none
状态:       已完成
协议版本:   0.2

---

## 目标

旧账本

## 改动范围

- 允许改：无

## 红线

- 无

## 必读文件

- AGENTS.md

## 验收命令

```
echo ok
```

## 验收形态

- 机械型

## 交接注意事项

- 无
""", encoding="utf-8")
    (ltdir / "log.md").write_text(
        "# 日志 · " + ltid + "\n\n| 时间 | ID | 阶段 | 备注 | 署名 |\n|---|---|---|---|---|\n"
        "| 2026-01-01T00:00:00+08:00 | GM-old | 已派发 | 派发 | 完成者 / 实施者:GM-old |\n"
        "| 2026-01-01T01:00:00+08:00 | verify-old | 已完成 | 验收通过 | 完成者 / 实施者:verify-old |\n",
        encoding="utf-8")
    (ltdir / "acceptance.md").write_text(
        f"# 验收 · {ltid}\n\n### {ltid} 旧账本任务\n\n- 验收形态：机械型\n- 结论：通过\n"
        "- 证据：自测\n- 遗留项：无\n\n完成者 / 实施者:verify-old\n", encoding="utf-8")
    for aid, duty, right in (("dev-old", "进行中", "无"), ("verify-old", "待命", "无")):
        (r2 / "agents" / f"{aid}.md").write_text(
            f"# {aid}（开发者）\n\n角色=开发者｜ID={aid}｜在岗={duty}｜工作区=-｜绑定=-｜"
            f"派发权={right}｜当前任务=none｜任务书=-｜前置=就绪｜收尾命令=-\n\n"
            "## 事件\n\n| 日期 | 内容 | 署名 |\n|---|---|---|\n"
            f"| 2026-01-01 | 冷启动 | 完成者 / 实施者:{aid} |\n", encoding="utf-8")
    run("--check", base=p2)

    total = len(results)
    passed = sum(1 for r in results if r[0])
    for ok, cmd, exp, got, out in results:
        if not ok:
            print(f"[FAIL] {cmd}\n  expected exit {exp}, got {got}\n{out}")
    print(f"\nselftest: {passed}/{total} passed")
    return 0 if passed == total else 1


# ---------------------------------------------------------------- Entry

# Windows consoles may default to a legacy codepage (cp936/cp1252); the tools
# print Chinese, so force UTF-8 on both streams (no-op elsewhere).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

def main(argv):
    try:
        opts, pos = parse_args(argv)
        if opts.get("help") or not opts:
            print(__doc__)
            return 0
        if opts.get("init"):
            return cmd_init(opts, pos)
        if opts.get("selftest"):
            return selftest()
        if opts.get("migrate"):
            raise Fail("--migrate (v1 -> v2 ledger migration) is not implemented yet; "
                       "it ships with the real collab-root cutover")
        proj, cfg, root = load_ctx(opts)
        if opts.get("whoami"):
            return cmd_whoami(proj, root, cfg, opts, pos)
        if opts.get("wait"):
            return cmd_wait(root, cfg, opts, pos)
        if opts.get("log"):
            return cmd_log(proj, root, cfg, opts, pos)
        if opts.get("state"):
            return cmd_state(root, cfg, opts, pos)
        if opts.get("dispatch"):
            return cmd_dispatch(root, cfg, opts, pos)
        if opts.get("accept"):
            return cmd_accept(root, cfg, opts, pos)
        if opts.get("archive"):
            return cmd_archive(proj, root, cfg, opts, pos)
        if opts.get("handover"):
            return cmd_handover(proj, root, cfg, opts, pos)
        if opts.get("status"):
            return run_status(root, cfg, opts)
        if opts.get("check"):
            return cmd_check(proj, root, cfg, opts, pos)
        raise Fail("No mode selected (--init / --whoami / --wait / --log / --state / --dispatch / "
                   "--accept / --archive / --handover / --status / --check / --selftest)")
    except Fail as e:
        print(f"X {e}")
        return e.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
