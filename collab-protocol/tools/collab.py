#!/usr/bin/env python3
"""collab.py — 多 agent 协作协议工具（协议 v0.2，v2 存储模型）。

零依赖：Python 3.8+ 标准库。所有判定都从 <项目根>/tools/collab-files.txt 读，不硬编码项目路径。

用法（在仓库根执行；--project-root 可指定别的项目）：
  collab.py --init --coord <ID> --authorizer <名字> [--workspace <工作区>]
  collab.py --whoami <ID> [--register] [--binding <工具·模型·会话>]
  collab.py --wait <ID> [--interval 秒] [--timeout 秒]   # 自发现：轮询名下任务，有新任务即返回
  collab.py --log <ID> <阶段> <说明>
  collab.py --state <任务号> <新状态> --by <ID> [--note <说明>]
  collab.py --dispatch <任务号> --to <执行者ID> --verify <验收者ID> [--by <派发者ID>] [--workspace <工作区>]
  collab.py --accept <任务号> --by <验收者ID> --verdict <通过|不通过> [--evidence <文本>] [--leftover <文本>]
  collab.py --archive <任务号> [--by <ID>]
  collab.py --handover --from <原ID> --to <新ID> [--user <用户名>] [--note <说明>] [--by <记录人ID>]
  collab.py --status [--task <任务号>] [--id <ID>]
  collab.py --check [<ID>|<任务号>] [--archive-check]
  collab.py --selftest

退出码：0 绿 / 成功｜1 红 / 拒绝｜2 用法或环境错误｜3 等待超时（--wait 到点仍无任务）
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

STATES = ["待派发", "已派发", "进行中", "待验收", "已完成", "阻塞", "已取消"]
STAGES = ["已派发", "进行中", "待验收", "已完成", "阻塞", "已取消", "备注"]
TERMINAL = ("已完成", "已取消")

ROLES = {
    "GM": "项目经理",
    "PD": "产品经理",
    "arch": "软件架构师",
    "ux": "UX 设计者",
    "dev": "开发者",
    "intern": "实习生",
    "contract": "合同工",
    "verify": "验证者",
    "review": "评审者",
}

HEADER_KEYS = ["任务号", "标题", "执行者ID", "角色", "验收者ID",
               "工作区", "前置依赖", "截止时间", "状态", "协议版本"]
AGENT_KEYS = ["角色", "ID", "在岗", "工作区", "绑定", "派发权",
              "当前任务", "任务书", "前置", "收尾命令"]

LEGAL = {
    "待派发": {"已派发", "已取消"},
    "已派发": {"进行中", "阻塞", "已取消"},
    "进行中": {"待验收", "阻塞", "已取消"},
    "待验收": {"已完成", "进行中", "阻塞", "已取消"},
    "阻塞": {"进行中", "待验收", "已取消"},
    "已完成": set(),
    "已取消": set(),
}

DEFAULT_MANIFEST = """# 受约束文件清单（协议 v0.2，由 collab.py --init 生成）
PROTOCOL_VERSION: 0.2
COLLAB_ROOT: docs/collab

FILE: decisions/*.md
FILE: agents/*.md
FILE: tasks/*/task.md
FILE: tasks/*/log.md
FILE: tasks/*/acceptance.md
NONJUDGE: tasks/*/brief.md
ARCHIVE: archive/*/*

SIGN: tasks/*/log.md#日志=rows-all
SIGN: tasks/*/acceptance.md#*=blocks-h3
SIGN: agents/*.md#事件=rows-all
SIGN: decisions/*.md#*=rows-all

SIGN_RE: 完成者 */ *实施者: *[A-Za-z0-9_.-]+

MUST_READ: AGENTS.md
MUST_READ: tools/collab-files.txt

MAX_LINES: 300
"""


class Fail(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


# ---------------------------------------------------------------- 基础读写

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


# ---------------------------------------------------------------- 参数与根

VALUE_FLAGS = {"manifest", "project_root", "root", "to", "verify", "by", "note",
               "evidence", "leftover", "user", "binding", "coord", "authorizer",
               "workspace", "from", "verdict", "interval", "timeout"}
MODE_FLAGS = {"init", "selftest", "register", "archive_check", "status", "check",
              "handover", "migrate", "whoami", "wait", "log", "state", "dispatch",
              "accept", "archive", "help"}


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
                    raise Fail(f"参数 {a} 缺值")
                if key in opts:
                    raise Fail(f"参数 {a} 重复")
                opts[key] = argv[i + 1]
                i += 2
                continue
            raise Fail(f"未知参数 {a}")
        pos.append(a)
        i += 1
    return opts, pos


def find_project_root(start):
    d = Path(start).resolve()
    for p in [d] + list(d.parents):
        if (p / "tools" / "collab-files.txt").is_file():
            return p
    return None


def load_manifest(path):
    cfg = {"FILE": [], "NONJUDGE": [], "SIGN": [], "MUST_READ": [],
           "IGNORE_COPY": [], "ARCHIVE": []}
    for raw in read_lines(path):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        k, sep, v = s.partition(":")
        if not sep:
            continue
        k = k.strip()
        v = v.strip()
        if k in ("FILE", "NONJUDGE", "SIGN", "MUST_READ", "IGNORE_COPY", "ARCHIVE"):
            cfg[k].append(v)
        else:
            cfg[k] = v
    return cfg


def resolve_root(proj, cfg, opts):
    cand = opts.get("root") or os.environ.get("COLLAB_ROOT") or cfg.get("COLLAB_ROOT")
    if cand:
        p = Path(cand)
        return (p if p.is_absolute() else proj / p).resolve()
    gd = subprocess.run(["git", "-C", str(proj), "rev-parse", "--git-common-dir"],
                        capture_output=True, text=True)
    if gd.returncode == 0 and gd.stdout.strip():
        d = Path(gd.stdout.strip())
        return (d / "collab").resolve() if d.is_absolute() else (proj / d / "collab").resolve()
    return (proj / ".git" / "collab").resolve()


def load_ctx(opts):
    start = opts.get("project_root") or os.getcwd()
    proj = find_project_root(start)
    if proj is None:
        raise Fail(f"找不到项目根（从 {start} 向上没有 tools/collab-files.txt）")
    mpath = Path(opts["manifest"]) if opts.get("manifest") else proj / "tools" / "collab-files.txt"
    if not mpath.is_file():
        raise Fail(f"清单不存在：{mpath}")
    cfg = load_manifest(mpath)
    return proj, cfg, resolve_root(proj, cfg, opts)


def sign_re(cfg):
    return re.compile(cfg.get("SIGN_RE") or r"完成者 */ *实施者: *[A-Za-z0-9_.-]+")


def rel(p, proj):
    try:
        return str(Path(p).resolve().relative_to(proj))
    except ValueError:
        return str(p)


def role_of(agent_id):
    if "-" not in agent_id:
        return None
    return ROLES.get(agent_id.split("-", 1)[0])


def id_chars_ok(agent_id):
    # 标识可用中文 / 字母 / 数字 / _ . -（文件名安全），前缀必须是角色缩写
    return all(c.isalnum() or c in "_.-" for c in agent_id)


# ---------------------------------------------------------------- 任务书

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
            hdr[k.strip()] = v.strip()
    return hdr, "\n".join(lines[body_start:])


def section(body, name):
    lines = body.split("\n")
    out = []
    on = False
    for l in lines:
        s = l.strip()
        if s.startswith("## "):
            on = s[3:].strip() == name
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
                key = k.strip()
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
            return rows, f"日志行不是 5 列：{s}"
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if cells[0] == "时间":
            continue
        rows.append(dict(zip(("time", "id", "stage", "note", "sign"), cells)))
    return rows, None


def ensure_log(tdir, tid):
    p = tdir / "log.md"
    if not p.exists():
        write_lines(p, [f"# 日志 · {tid}", "",
                        "| 时间 | ID | 阶段 | 说明 | 署名 |", "|---|---|---|---|---|"])
    return p


def append_log(tdir, tid, ident, stage, note):
    p = ensure_log(tdir, tid)
    note = " ".join(str(note).replace("|", "／").split())
    row = f"| {now_iso()} | {ident} | {stage} | {note} | 完成者 / 实施者:{ident} |"
    data = p.read_text(encoding="utf-8")
    prefix = "" if (not data or data.endswith("\n")) else "\n"
    with p.open("a", encoding="utf-8") as f:
        f.write(prefix + row + "\n")


# ---------------------------------------------------------------- 人文件

def parse_machine(line):
    fields = {}
    order = []
    for part in line.split("｜"):
        k, sep, v = part.partition("=")
        if not sep:
            return None, []
        k = k.strip()
        fields[k] = v.strip()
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
        if lines[i].strip() == "## 事件":
            j = i + 1
            while j < len(lines):
                s = lines[j].strip()
                if s.startswith("## "):
                    break
                if s.startswith("|"):
                    cells = [c.strip() for c in s.strip("|").split("|")]
                    if len(cells) == 3 and cells[0] != "日期" and not all(set(c) <= set("-: ") for c in cells):
                        events.append(dict(date=cells[0], text=cells[1], sign=cells[2]))
                j += 1
            break
        i += 1
    return fields or {}, order, events


def write_agent(path, fields, events):
    lines = [f"# {fields['ID']}（{fields['角色']}）", "",
             "｜".join(f"{k}={fields.get(k, '-')}" for k in AGENT_KEYS), "",
             "## 事件", "", "| 日期 | 内容 | 署名 |", "|---|---|---|"]
    for e in events:
        lines.append(f"| {e['date']} | {e['text']} | {e['sign']} |")
    write_lines(path, lines)


def append_agent_event(path, text, signer):
    fields, _, events = read_agent(path)
    events.append(dict(date=today(), text=text, sign=f"完成者 / 实施者:{signer}"))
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
        if a["fields"].get("派发权") == "持有":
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


# ---------------------------------------------------------------- 视图

def fmt_task(t):
    h = t["hdr"]
    return (f"{t['id']}  {h.get('状态', '?')}  执行={h.get('执行者ID', '?')}"
            f"  验收={h.get('验收者ID', '?')}  {h.get('标题', '')}")


def run_status(root, cfg, opts):
    tasks = scan_tasks(root)
    tid = opts.get("task")
    if tid:
        tasks = [t for t in tasks if t["id"] == tid]
    h = holder_agent(root)
    print(f"【派发权】{h['id'] if h else '（无人持有！）'}")
    print(f"【协作根】{root}")
    print("【任务】")
    for t in tasks:
        print("  " + fmt_task(t))
    queue = [t["id"] for t in tasks if t["hdr"].get("状态") == "待派发"]
    deps = [(t["id"], t["hdr"].get("前置依赖")) for t in tasks
            if t["hdr"].get("前置依赖") not in (None, "", "none")]
    print(f"【待派发】{', '.join(queue) or '无'}")
    print(f"【依赖】{', '.join(f'{a}←{b}' for a, b in deps) or '无'}")
    pend = []
    ddir = root / "decisions"
    if ddir.is_dir():
        for f in sorted(ddir.glob("*.md")):
            on = False
            for l in read_lines(f):
                s = l.strip()
                if s.startswith("## "):
                    on = s[3:].strip() == "待追认"
                    continue
                if on and s.startswith("|"):
                    cells = [c.strip() for c in s.strip("|").split("|")]
                    if len(cells) >= 5 and cells[0] != "事项" and cells[4] == "待追认":
                        pend.append(f"{f.stem}：{cells[0]}")
    print(f"【待追认】{'; '.join(pend) or '无'}")
    live = []
    for t in tasks:
        if t["hdr"].get("状态") in ("已派发", "进行中", "待验收", "阻塞"):
            live.append(f"{t['hdr'].get('执行者ID')}→{t['id']}（{t['hdr'].get('状态')}）")
    print(f"【在飞】{', '.join(live) or '无'}")
    return 0


# ---------------------------------------------------------------- 身份自发现

def find_bound(tasks, ident):
    bound = [t for t in tasks
             if t["hdr"].get("执行者ID") == ident or t["hdr"].get("验收者ID") == ident]
    active = [t for t in bound if t["hdr"].get("状态") not in TERMINAL]
    return bound, active


def find_actionable(tasks, ident):
    # 执行者自己的「待验收」不是新任务，等验收者裁决；被打回（进行中）时才算要动的活
    out = []
    for t in tasks:
        hdr = t["hdr"]
        st = hdr.get("状态")
        if st in TERMINAL:
            continue
        is_exec = hdr.get("执行者ID") == ident
        is_verify = hdr.get("验收者ID") == ident
        if not (is_exec or is_verify):
            continue
        if is_exec and st == "待验收":
            continue
        out.append(t)
    return out


def cmd_wait(root, cfg, opts, pos):
    if not pos:
        raise Fail("--wait 需要 <ID>")
    ident = pos[0]
    if role_of(ident) is None:
        raise Fail(f"没有 ID：{ident}（前缀必须是 ROLES.md 的角色缩写：{', '.join(ROLES)}）", 1)
    if not id_chars_ok(ident):
        raise Fail(f"没有 ID：{ident}（只允许中文 / 字母 / 数字 / _ . -）", 1)
    try:
        interval = float(opts.get("interval", 30))
        timeout = float(opts.get("timeout", 1800))
    except ValueError:
        raise Fail("--interval / --timeout 必须是数字（秒）")
    if interval <= 0 or timeout < 0:
        raise Fail("--interval 必须 > 0；--timeout 必须 >= 0（0 = 只查一次）")

    tasks = scan_tasks(root)
    bound, _ = find_bound(tasks, ident)
    pending = [t["id"] for t in bound
               if t["hdr"].get("执行者ID") == ident and t["hdr"].get("状态") == "待验收"]
    extra = f"；{'/'.join(pending)} 待验收中，被打回会自动唤醒" if pending else ""
    print(f"【等待】{ident} 名下暂无要动的任务{extra}；每 {interval:g}s 查一次，"
          f"最多 {timeout:g}s（Ctrl-C 退出）。")

    started = time.monotonic()
    while True:
        tasks = scan_tasks(root)
        actionable = sorted(find_actionable(tasks, ident), key=lambda t: t["id"])
        if actionable:
            t = actionable[0]
            role = "验收" if t["hdr"].get("验收者ID") == ident and \
                t["hdr"].get("执行者ID") != ident else "执行"
            print(f"【有新任务】{t['id']}（{t['hdr'].get('状态')}，{role}）"
                  f"{t['hdr'].get('标题', '')}")
            print(f"  下一步：--whoami {ident}，按任务书施工。")
            return 0
        elapsed = time.monotonic() - started
        if elapsed >= timeout:
            print(f"【等待结束】{ident} 名下仍无任务（已等 {elapsed:.0f}s）；可再起一轮 --wait。")
            return 3
        time.sleep(min(interval, timeout - elapsed))


def deps_ready(tasks, t):
    dep = (t["hdr"].get("前置依赖") or "none").strip()
    if dep in ("", "none"):
        return True
    for d in re.split(r"[,，\s]+", dep):
        if not d or d == "none":
            continue
        dt = task_by_id(tasks, d)
        if not dt or dt["hdr"].get("状态") != "已完成":
            return False
    return True


def cmd_whoami(root, cfg, opts, pos):
    if not pos:
        raise Fail("--whoami 需要 <ID>")
    ident = pos[0]
    role = role_of(ident)
    if role is None:
        raise Fail(f"没有 ID：{ident}（前缀必须是 ROLES.md 的角色缩写：{', '.join(ROLES)}）", 1)
    if not id_chars_ok(ident):
        raise Fail(f"没有 ID：{ident}（只允许中文 / 字母 / 数字 / _ . -）", 1)
    if re.fullmatch(r"\d+", ident.split("-", 1)[1]):
        print("[提示] 纯序号 ID 在多窗口并行时容易混：建议改用名字标识（如 dev-小猪、ux-小李），"
              "改名用 --handover 交接。")

    tasks = scan_tasks(root)
    apath = root / "agents" / f"{ident}.md"
    fields, order, events = read_agent(apath) if apath.is_file() else ({}, [], [])
    bound, active = find_bound(tasks, ident)
    holder = holder_agent(root)
    is_holder = bool(holder and holder["id"] == ident)

    print(f"【身份】{role} {ident}（派发权：{'持有' if is_holder else '无'}）")
    print(f"【工作区】{fields.get('工作区') or opts.get('workspace') or '-'}")
    print(f"【绑定】{fields.get('绑定') if fields else '待填（工具·模型·会话）'}")

    task = active[0] if active else None
    if task:
        print(f"【任务】{task['id']}（{task['hdr'].get('状态')}）")
    elif bound:
        print(f"【任务】none（上一任务 {bound[0]['id']} 已收口，按等待处理）")
    else:
        print("【任务】none（等待）")

    for t in active:
        print(f"【约束（来自任务书 {t['id']}）】")
        print("  红线：")
        print("\n".join("    " + l for l in (section(t["body"], "红线").splitlines() or ["（无）"])))
        print("  必读文件：")
        print("\n".join("    " + l for l in (section(t["body"], "必读文件").splitlines() or ["（无）"])))
        print("  验收命令：")
        print("\n".join("    " + l for l in (section(t["body"], "验收命令").splitlines() or ["（无）"])))
        print("  验收形态：")
        print("\n".join("    " + l for l in (section(t["body"], "验收形态").splitlines() or ["（无）"])))

    print("【硬纪律摘要】")
    print("  1. 任务书唯一权威：没有任务书不得开工。")
    print("  2. 署名才算里程碑：状态变更 / 验收结论都必须带署名，由工具代写。")
    print("  3. 红即阻塞：全量检查红，不得汇报完成。")
    print("  4. 不得自验：验收者 ≠ 执行者；不得替他人署名。")
    print("  5. 记录类文件只写不读：日志 / 验收 / 人文件用 --log / --accept / --register 写，别整读账本。")
    print("  6. 不改任务书里的 ID / 角色 / 前置 / 验收者ID；不扩范围。")

    if is_holder and not task:
        print("【结论】派发者（管理者）：派发用 --dispatch；跟踪用 --status；清理死任务先 /iam-config。")

    registered = apath.is_file()
    if not registered:
        machine = {
            "角色": role, "ID": ident,
            "在岗": "进行中" if task and task["hdr"].get("状态") == "进行中" else "待命",
            "工作区": opts.get("workspace") or (task["hdr"].get("工作区") if task else "-") or "-",
            "绑定": opts.get("binding") or "待填（工具·模型·会话）",
            "派发权": "持有" if is_holder else "无",
            "当前任务": task["id"] if task else "none",
            "任务书": rel(task["path"], root.parent.parent) if task else "-",
            "前置": "就绪" if (not task or deps_ready(tasks, task)) else "未就绪",
            "收尾命令": rel_cmd(),
        }
        print("【自注册】名册里没有你这个 ID，把下面这行用自己的工具落盘：")
        print("  " + "｜".join(f"{k}={machine[k]}" for k in AGENT_KEYS))
        print(f"  命令：<工具> --whoami {ident} --register --binding '<工具·模型·会话>'")
    else:
        print("【已注册】" + str(apath))

    want_register = bool(opts.get("register"))
    if want_register:
        machine = dict(fields) if fields else {}
        machine.update({
            "角色": role, "ID": ident,
            "在岗": "进行中" if task and task["hdr"].get("状态") == "进行中" else "待命",
            "工作区": fields.get("工作区") if fields.get("工作区") else (opts.get("workspace") or (task["hdr"].get("工作区") if task else "-")),
            "绑定": opts.get("binding") or fields.get("绑定") or "待填（工具·模型·会话）",
            "派发权": fields.get("派发权") or ("持有" if is_holder else "无"),
            "当前任务": task["id"] if task else "none",
            "任务书": rel(task["path"], root.parent.parent) if task else "-",
            "前置": "就绪" if (not task or deps_ready(tasks, task)) else "未就绪",
            "收尾命令": rel_cmd(),
        })
        if not registered:
            events = [dict(date=today(), text="自注册进名册", sign=f"完成者 / 实施者:{ident}")]
        write_agent(apath, machine, events)
        print("【已写入】" + str(apath))

    if task:
        if task["hdr"].get("执行者ID") == ident:
            print("【结论】可开工：先读任务书（背景读 brief），按红线与验收命令施工；收尾用 --state 待验收。")
        elif task["hdr"].get("验收者ID") == ident:
            print("【结论】可验收：跑任务书验收命令 → 逐条核对验收形态 → --accept 写结论与证据。")
        print("【步骤】" + ("开工：1) 读任务书 2) 施工 3) 全量检查 4) --state 待验收" if task["hdr"].get("执行者ID") == ident
                           else "验收：1) 跑验收命令 2) 核对形态 3) --accept 4) 全量检查"))
    elif not is_holder:
        print("【结论】等待：名下无任务。每次收到消息先重跑 --whoami，别造任务。")

    return 0


# ---------------------------------------------------------------- 写命令

def cmd_log(root, cfg, opts, pos):
    if len(pos) < 3:
        raise Fail("用法：--log <ID> <阶段> <说明>")
    ident, stage, note = pos[0], pos[1], " ".join(pos[2:])
    if stage not in STAGES:
        raise Fail(f"阶段必须是：{' / '.join(STAGES)}", 1)
    tasks = scan_tasks(root)
    _, active = find_bound(tasks, ident)
    if not active:
        raise Fail(f"{ident} 名下没有进行中的任务，无法记日志（先 --whoami 看绑定）", 1)
    if len(active) > 1:
        raise Fail(f"{ident} 名下有多个任务：{', '.join(t['id'] for t in active)}；请用 --state / --accept 指定任务", 1)
    t = active[0]
    append_log(t["dir"], t["id"], ident, stage, note)
    print(f"✓ 已写入 {rel(t['dir'] / 'log.md', root.parent.parent)}：{ident} · {stage}")
    return 0


def cmd_state(root, cfg, opts, pos):
    if len(pos) < 2:
        raise Fail("用法：--state <任务号> <新状态> --by <ID> [--note <说明>]")
    tid, new = pos[0], pos[1]
    by = opts.get("by")
    if not by:
        raise Fail("--state 需要 --by <ID>")
    if new not in STATES:
        raise Fail(f"状态必须是：{' / '.join(STATES)}", 1)
    tasks = scan_tasks(root)
    t = task_by_id(tasks, tid)
    if not t:
        raise Fail(f"任务不存在：{tid}", 1)
    old = t["hdr"].get("状态", "?")
    if new == "已派发":
        raise Fail("待派发 → 已派发 只能用 --dispatch", 1)
    if new == "已完成":
        raise Fail("已完成 只能由验收者用 --accept 推动", 1)
    if new not in LEGAL.get(old, set()):
        raise Fail(f"非法状态迁移：{old} → {new}", 1)
    holder = holder_agent(root)
    holder_id = holder["id"] if holder else None
    executor = t["hdr"].get("执行者ID")
    verifier = t["hdr"].get("验收者ID")
    if new == "待验收" and by != executor:
        raise Fail("待验收 只能由执行者本人推动", 1)
    if old == "待验收" and new == "进行中" and by != verifier:
        raise Fail("待验收 → 进行中（退回）只能由验收者推动", 1)
    if new == "已取消" and by not in (holder_id, executor):
        raise Fail("已取消 只能由派发权持有者或执行者推动", 1)
    if new == "阻塞" and by not in (holder_id, executor, verifier):
        raise Fail("阻塞 只能由派发者 / 执行者 / 验收者推动", 1)
    note = opts.get("note") or f"{old} → {new}"
    set_fields(t["path"], {"状态": new})
    append_log(t["dir"], tid, by, new, note)
    print(f"✓ {tid}：{old} → {new}（署名 {by}）")
    if new == "待验收" and not re.search(
            r"验证|测试|case|typecheck|guard|e2e|probe|检查|命令|退出码", note, re.I):
        print("[提示] 签单未见验证信息：在 --note 里写清产出物、验证命令 / case、执行时间与结果，"
              "验收者会沿用，不必重复跑。")
    return 0


def cmd_dispatch(root, cfg, opts, pos):
    if not pos:
        raise Fail("用法：--dispatch <任务号> --to <执行者ID> --verify <验收者ID>")
    tid = pos[0]
    to = opts.get("to")
    verify = opts.get("verify")
    if not to or not verify:
        raise Fail("--dispatch 需要 --to <执行者ID> 与 --verify <验收者ID>")
    tasks = scan_tasks(root)
    t = task_by_id(tasks, tid)
    if not t:
        raise Fail(f"任务不存在：{tid}", 1)
    state = t["hdr"].get("状态")
    if state != "待派发":
        raise Fail(f"{tid} 当前状态是 {state}，只有 待派发 才能派发", 1)
    missing = [s for s in ("目标", "改动范围", "验收命令", "验收形态")
               if is_placeholder(section(t["body"], s))]
    if missing:
        raise Fail(f"任务书缺关键项：{' / '.join(missing)}（草案阶段可先留空，派发前必须写实）", 1)
    if role_of(to) is None or not id_chars_ok(to):
        raise Fail(f"--to 的 ID 无效：{to}（格式：角色缩写-标识，标识可用中文 / 字母 / 数字，如 dev-01、ux-小李）", 1)
    if verify != "user" and (role_of(verify) is None or not id_chars_ok(verify)):
        raise Fail(f"--verify 的 ID 无效：{verify}（同上；或用 user 交给用户验收）", 1)
    holder = holder_agent(root)
    if not holder:
        raise Fail("没有派发权持有者（agents/*.md 里恰好要有一个 派发权=持有）", 1)
    by = opts.get("by") or holder["id"]
    if by != holder["id"]:
        raise Fail(f"派发权在 {holder['id']} 手里，--by {by} 无权派发", 1)
    if to == verify:
        raise Fail("执行者 = 验收者（不得自验）", 1)
    if to == holder["id"] or verify == holder["id"]:
        raise Fail("派发者不得兼任执行者 / 验收者", 1)
    workspace = opts.get("workspace") or t["hdr"].get("工作区") or "-"
    set_fields(t["path"], {"执行者ID": to, "验收者ID": verify,
                           "工作区": workspace, "状态": "已派发"})
    append_log(t["dir"], tid, by, "已派发", f"派发给 {to}，验收者 {verify}")
    print(f"✓ {tid} 已派发：执行者 {to}，验收者 {verify}（署名 {by}）")
    print(f"  下一步：/iam-worker init {to}")
    return 0


def cmd_accept(root, cfg, opts, pos):
    if not pos:
        raise Fail("用法：--accept <任务号> --by <验收者ID> --verdict <通过|不通过>")
    tid = pos[0]
    by = opts.get("by")
    verdict = opts.get("verdict")
    if not by or verdict not in ("通过", "不通过"):
        raise Fail("--accept 需要 --by <验收者ID> 与 --verdict <通过|不通过>")
    tasks = scan_tasks(root)
    t = task_by_id(tasks, tid)
    if not t:
        raise Fail(f"任务不存在：{tid}", 1)
    state = t["hdr"].get("状态")
    if state != "待验收":
        raise Fail(f"{tid} 当前状态是 {state}，只有 待验收 才能验收", 1)
    verifier = t["hdr"].get("验收者ID")
    executor = t["hdr"].get("执行者ID")
    if by != verifier:
        raise Fail(f"验收者ID 是 {verifier}，{by} 不能验收（不得自验 / 替他人署名）", 1)
    if by == executor:
        raise Fail("验收者 = 执行者（不得自验）", 1)
    form = section(t["body"], "验收形态").strip().splitlines()
    form = form[0].lstrip("- ").strip() if form else "-"
    evidence = " ".join((opts.get("evidence") or "-").split())
    leftover = " ".join((opts.get("leftover") or "无").split())
    apath = t["dir"] / "acceptance.md"
    if not apath.exists():
        write_lines(apath, [f"# 验收 · {tid}"])
    block = ["", f"### {tid} {t['hdr'].get('标题', '')}", "",
             f"- 验收形态：{form}", f"- 结论：{verdict}",
             f"- 证据：{evidence}", f"- 遗留项：{leftover}", "",
             f"完成者 / 实施者:{by}"]
    with apath.open("a", encoding="utf-8") as f:
        f.write("\n".join(block) + "\n")
    new_state = "已完成" if verdict == "通过" else "进行中"
    set_fields(t["path"], {"状态": new_state})
    append_log(t["dir"], tid, by, new_state,
               f"验收{verdict}" + (f"：{evidence}" if evidence != "-" else ""))
    print(f"✓ {tid} 验收{verdict} → {new_state}（署名 {by}）")
    if evidence in ("-", ""):
        print("[提示] 验收证据为空：写明「沿用（不重跑）」与「补跑 / 抽查」的 case 及结果。")
    if verdict == "通过":
        print(f"  收口后由主管归档：--archive {tid}")
    return 0


def cmd_archive(root, cfg, opts, pos):
    if not pos:
        raise Fail("用法：--archive <任务号>")
    tid = pos[0]
    tasks = scan_tasks(root)
    t = task_by_id(tasks, tid)
    if not t:
        raise Fail(f"任务不存在：{tid}", 1)
    state = t["hdr"].get("状态")
    if state not in TERMINAL:
        raise Fail(f"{tid} 状态是 {state}，只有 已完成 / 已取消 才能归档", 1)
    by = opts.get("by") or (holder_agent(root) or {}).get("id") or "-"
    dest = root / "archive" / this_month() / tid
    if dest.exists():
        raise Fail(f"归档目标已存在：{dest}", 1)
    append_log(t["dir"], tid, by, "备注", f"归档到 {rel(dest, root.parent.parent)}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(t["dir"]), str(dest))
    print(f"✓ {tid} 已归档：{rel(dest, root.parent.parent)}")
    return 0


def decisions_file(root, user=None):
    d = root / "decisions"
    d.mkdir(parents=True, exist_ok=True)
    if user:
        return d / f"{user}.md"
    files = sorted(d.glob("*.md"))
    if len(files) == 1:
        return files[0]
    raise Fail("decisions/ 下用户文件不是恰好一个；用 --user <用户名> 指定", 1)


def append_table_row(path, heading, row):
    if not path.exists():
        write_lines(path, [f"# 用户裁决簿 · {path.stem}", "", f"## {heading}", "",
                           "| 日期 | 事项 | 授权人 | 生效时间 | 署名 |", "|---|---|---|---|---|"])
    lines = read_lines(path)
    hi = None
    for i, l in enumerate(lines):
        if l.strip() == f"## {heading}":
            hi = i
            break
    if hi is None:
        lines += ["", f"## {heading}", "", "|---|---|"]
        hi = len(lines) - 4
    last = None
    for j in range(hi + 1, len(lines)):
        s = lines[j].strip()
        if s.startswith("## ") and s != f"## {heading}":
            break
        if s.startswith("|"):
            last = j
    if last is None:
        last = hi + 1
        lines.insert(last + 1, "|---|---|")
        last += 1
    lines.insert(last + 1, row)
    write_lines(path, lines)


def cmd_handover(root, cfg, opts, pos):
    frm = opts.get("from")
    to = opts.get("to")
    if not frm or not to:
        raise Fail("用法：--handover --from <原ID> --to <新ID> [--user <用户名>] [--note <说明>]")
    af = root / "agents" / f"{frm}.md"
    at = root / "agents" / f"{to}.md"
    if not af.is_file() or not at.is_file():
        raise Fail("交接双方都必须在 agents/ 里已注册", 1)
    ff, _, ef = read_agent(af)
    ft, _, et = read_agent(at)
    if ff.get("派发权") != "持有":
        raise Fail(f"{frm} 当前不持有派发权", 1)
    by = opts.get("by") or frm
    note = " ".join((opts.get("note") or "派发权交接").split())
    ff["派发权"] = "无"
    ft["派发权"] = "持有"
    write_agent(af, ff, ef)
    write_agent(at, ft, et)
    append_agent_event(af, f"派发权交接：{frm} → {to}（{note}）", by)
    append_agent_event(at, f"派发权交接：{frm} → {to}（{note}）", by)
    user = opts.get("user")
    dpath = decisions_file(root, user)
    append_table_row(dpath, "派发权交接",
                     f"| {today()} | {frm} | {to} | {user or '-'} | {note} | 完成者 / 实施者:{by} |")
    print(f"✓ 派发权：{frm} → {to}（署名 {by}）；已记入 {rel(dpath, root.parent.parent)}")
    return 0


# ---------------------------------------------------------------- 检查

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
            print(f"[红]   {m}")
        for m in self.warn:
            print(f"[提示] {m}")
        print(f"\n红 {len(self.red)} ｜ 提示 {len(self.warn)}")
        return 1 if self.red else 0


def machine_ok(fields, order):
    return order == AGENT_KEYS and all(k in fields for k in AGENT_KEYS)


def cmd_check(root, cfg, opts, pos):
    f = Findings()
    tasks = scan_tasks(root)
    agents = all_agents(root)
    scope = pos[0] if pos else None
    if scope:
        tasks = [t for t in tasks if t["id"] == scope] or tasks
        agents = [a for a in agents if a["id"] == scope] or agents

    # 清单
    if "PROTOCOL_VERSION" not in cfg:
        f.bad(f"清单缺 PROTOCOL_VERSION：{root.parent / 'tools' / 'collab-files.txt'}")

    # 必读
    proj = root.parent.parent
    for p in cfg["MUST_READ"]:
        if not (proj / p).exists():
            f.bad(f"必读文件不存在：{p}")

    # 人文件
    for a in agents:
        if not a["fields"]:
            f.bad(f"人文件缺机器行：{rel(a['path'], root)}")
            continue
        if not machine_ok(a["fields"], a["order"]):
            f.bad(f"人文件机器行字段缺失或顺序不对：{rel(a['path'], root)}（要求 {'｜'.join(AGENT_KEYS)}）")
        if a["fields"].get("ID") != a["id"]:
            f.bad(f"人文件 ID 与文件名不一致：{rel(a['path'], root)}（ID={a['fields'].get('ID')}）")
        if a["fields"].get("派发权") not in ("持有", "无"):
            f.bad(f"派发权取值非法：{rel(a['path'], root)}")
        if a["fields"].get("在岗") not in ("进行中", "待命"):
            f.bad(f"在岗取值非法：{rel(a['path'], root)}")
        for e in a["events"]:
            if not sign_re(cfg).search(e["sign"]):
                f.bad(f"人文件事件缺署名：{rel(a['path'], root)}「{e['text']}」")

    holders = [a for a in all_agents(root) if a["fields"].get("派发权") == "持有"]
    if len(holders) > 1:
        f.bad(f"派发权持有者不唯一：{', '.join(a['id'] for a in holders)}")
    elif not holders:
        f.hint("没有派发权持有者（冷启动应有一人 派发权=持有）")
    holder_id = holders[0]["id"] if len(holders) == 1 else None

    # 任务
    for t in tasks:
        h = t["hdr"]
        for k in HEADER_KEYS:
            if k not in h:
                f.bad(f"任务书缺头信息字段：{t['id']} 缺 {k}")
        if h.get("任务号") != t["id"]:
            f.bad(f"任务书任务号与目录名不一致：{t['id']} vs {h.get('任务号')}")
        state = h.get("状态")
        if state not in STATES:
            f.bad(f"任务状态非法：{t['id']} → {state}")
        ex, ve = h.get("执行者ID", "none"), h.get("验收者ID", "none")
        if state in ("已派发", "进行中", "待验收"):
            if ex in ("none", "", None) or ve in ("none", "", None):
                f.bad(f"{state} 的任务必须有执行者与验收者：{t['id']}")
        if ex not in ("none", "", None) and ve not in ("none", "", None):
            if ex == ve:
                f.bad(f"执行者 = 验收者：{t['id']}")
            if holder_id and holder_id in (ex, ve):
                f.bad(f"派发者兼任执行者 / 验收者：{t['id']}（{holder_id}）")

        # 日志
        lp = t["dir"] / "log.md"
        if not lp.exists():
            (f.hint if state == "待派发" else f.bad)(
                f"缺任务日志：{rel(t['dir'], root)}/log.md")
            rows = []
        else:
            rows, err = parse_log(lp)
            if err:
                f.bad(f"{rel(lp, root)}：{err}")
            for r in rows:
                if r["stage"] not in STAGES:
                    f.bad(f"日志阶段非法：{rel(lp, root)}「{r['stage']}」")
                if not sign_re(cfg).search(r["sign"]):
                    f.bad(f"日志行缺署名：{rel(lp, root)} {r['time']} {r['id']}")
            times = [r["time"] for r in rows]
            if times != sorted(times):
                f.hint(f"日志时间戳倒退（并发交错？）：{rel(lp, root)}")

        # 验收
        ap = t["dir"] / "acceptance.md"
        if state == "已完成":
            if not ap.exists():
                f.bad(f"已完成但没有验收表：{rel(t['dir'], root)}/acceptance.md")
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
                    text = "\n".join(b)
                    if not sign_re(cfg).search(text):
                        f.bad(f"验收小节缺署名：{rel(ap, root)}")
                last_done = [r for r in rows if r["stage"] == "已完成"]
                if last_done:
                    m = re.search(r"完成者 */ *实施者: *([A-Za-z0-9_.-]+)", last_done[-1]["sign"])
                    if not m or m.group(1) != ve:
                        f.bad(f"已完成日志的署名不是验收者：{rel(lp, root)}（验收者 {ve}）")
                else:
                    f.bad(f"任务已完成但日志没有 已完成 行：{rel(lp, root)}")
        elif ap.exists():
            f.hint(f"未完成的任务已有验收表（复核记录？）：{rel(ap, root)}")

        # brief（非判据）
        bp = t["dir"] / "brief.md"
        if not bp.exists():
            f.hint(f"缺派发上下文（不阻塞开工）：{rel(t['dir'], root)}/brief.md")
        else:
            btext = read_text(bp)
            m = re.search(r"任务书指纹: cksum=(\d+) size=(\d+)", btext)
            if m:
                crc, size = cksum(t["path"].read_bytes())
                if int(m.group(1)) != crc or int(m.group(2)) != size:
                    f.hint(f"brief 指纹过期（任务书改过，需派发者复核）：{rel(bp, root)}"
                           f"（brief cksum={m.group(1)} size={m.group(2)}；现 cksum={crc} size={size}）")
            else:
                f.hint(f"brief 缺任务书指纹：{rel(bp, root)}")
            for w in ("必须", "不得", "禁止"):
                if w in btext:
                    f.hint(f"brief 出现判据词「{w}」（判据只放任务书）：{rel(bp, root)}")

    # 人文件缓存指针（已完成任务可能已归档）
    for a in agents:
        cur = a["fields"].get("当前任务")
        if cur and cur != "none":
            tt = task_by_id(scan_tasks(root), cur)
            if not tt:
                archived = sorted((root / "archive").glob(f"*/{cur}/task.md"))
                if archived:
                    f.hint(f"当前任务已归档（下次 --whoami 会按等待处理）：{rel(a['path'], root)} → {cur}")
                else:
                    f.bad(f"当前任务指向不存在的任务：{rel(a['path'], root)} → {cur}")
            elif tt["hdr"].get("状态") in TERMINAL:
                f.hint(f"当前任务已收口（下次 --whoami 会按等待处理）：{rel(a['path'], root)} → {cur}")

    # 裁决簿
    ddir = root / "decisions"
    if not ddir.is_dir():
        f.bad("缺 decisions/ 目录（用户裁决簿）")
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
                    if all(set(c) <= set("-: ") for c in cells) or cells[0] in ("日期", "事项"):
                        continue
                    if not sign_re(cfg).search(cells[-1]):
                        f.bad(f"裁决簿行缺署名：{rel(fpath, root)}「{cells[0]}」")

    # 副本禁令（协作根外不得有 agents/ tasks/）
    for dirpath, dirnames, filenames in os.walk(proj):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "dist")]
        cur = Path(dirpath)
        if cur == root or root in cur.parents:
            continue
        for d in list(dirnames):
            if d in ("agents", "tasks"):
                f.bad(f"协作根外出现 {d}/ 目录（副本禁令）：{rel(cur / d, proj)}")
        for fn in filenames:
            if fn in ("plan.md", "dispatch.md", "status.log") and not re.search(r"web/docs", rel(cur, proj)):
                f.hint(f"v1 账本残留（迁移后应不存在）：{rel(cur / fn, proj)}")

    # 体积
    max_lines = int(cfg.get("MAX_LINES") or 300)
    for p in sorted(root.rglob("*.md")):
        if any(x in p.parts for x in ("archive",)):
            continue
        try:
            n = len(read_lines(p))
        except OSError:
            continue
        if n > max_lines:
            f.hint(f"文件过长（>{max_lines} 行），考虑归档或外置证据：{rel(p, root)}（{n} 行）")

    # 冷区（可选）
    if opts.get("archive_check"):
        for ad in sorted((root / "archive").glob("*/*")) if (root / "archive").is_dir() else []:
            if not (ad / "task.md").is_file():
                f.hint(f"归档目录缺 task.md：{rel(ad, root)}")

    print(f"项目根：{proj}")
    print(f"协作根：{root}")
    return f.report()


# ---------------------------------------------------------------- 初始化

def cmd_init(opts, pos):
    proj = Path(opts.get("project_root") or os.getcwd()).resolve()
    if not proj.is_dir():
        raise Fail(f"项目根不存在：{proj}")
    mpath = proj / "tools" / "collab-files.txt"
    if mpath.exists():
        raise Fail(f"已存在，拒绝覆盖：{mpath}", 1)
    coord = opts.get("coord") or "GM-01"
    authorizer = opts.get("authorizer")
    if not authorizer:
        raise Fail("--init 需要 --authorizer <名字>（授权人，写进用户裁决簿）")
    role = role_of(coord)
    if role is None:
        raise Fail(f"--coord 的 ID 无效：{coord}", 1)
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
            f"# 用户裁决簿 · {authorizer}", "",
            "## 授权", "",
            "| 日期 | 事项 | 授权人 | 生效时间 | 署名 |", "|---|---|---|---|---|",
            f"| {today()} | 冷启动：授权 {coord} 为首个派发者 | {authorizer} | {today()} | 完成者 / 实施者:{coord} |",
            "", "## 派发权交接", "",
            "| 日期 | 原持有者 | 新持有者 | 授权人 | 说明 | 署名 |", "|---|---|---|---|---|---|",
            "", "## 待追认", "",
            "| 事项 | 裁决人 | 时间 | 依据 | 状态 | 署名 |", "|---|---|---|---|---|---|"])
    apath = root / "agents" / f"{coord}.md"
    if not apath.exists():
        write_agent(apath, {
            "角色": role, "ID": coord, "在岗": "待命",
            "工作区": opts.get("workspace") or "-",
            "绑定": opts.get("binding") or "待填（工具·模型·会话）",
            "派发权": "持有", "当前任务": "none", "任务书": "-",
            "前置": "就绪", "收尾命令": rel_cmd(),
        }, [dict(date=today(), text=f"冷启动：{authorizer} 授权为首个派发者",
                 sign=f"完成者 / 实施者:{coord}")])
    print(f"✓ 冷启动完成：{proj}")
    print(f"  清单：{rel(mpath, proj)}")
    print(f"  协作根：{rel(root, proj)}（agents/ tasks/ decisions/ archive/）")
    print(f"  派发者：{coord}（{role}），派发权=持有")
    print(f"  裁决簿：{rel(userfile, proj)}")
    return 0


# ---------------------------------------------------------------- 自测

def selftest():
    tmp = Path(tempfile.mkdtemp(prefix="collab-v2-"))
    proj = tmp / "proj"
    (proj / "tools").mkdir(parents=True)
    (proj / "AGENTS.md").write_text("# 自测项目\n", encoding="utf-8")
    me = str(Path(__file__).resolve())
    results = []

    def run(*args, expect=0):
        p = subprocess.run([sys.executable, me, "--project-root", str(proj), *args],
                           capture_output=True, text=True)
        ok = p.returncode == expect
        results.append((ok, " ".join(args), expect, p.returncode,
                        (p.stdout + p.stderr)[-800:]))
        return p

    def task_text(tid, state="待派发", accept="echo ok"):
        return f"""任务号:     {tid}
标题:       自测任务
执行者ID:   none
角色:       开发者
验收者ID:   none
工作区:     自测
前置依赖:   none
截止时间:   none
状态:       {state}
协议版本:   0.2

---

## 目标

自测用任务

## 改动范围

- 允许改：无
- 不在范围：无

## 红线

- 无

## 必读文件

- AGENTS.md

## 验收命令

```
{accept}
```

## 验收形态

- 机械型：退出码 0

## 交接注意事项

- 无
"""

    run("--init", "--coord", "GM-01", "--authorizer", "测试用户")
    root = proj / "docs" / "collab"
    assert (root / "agents" / "GM-01.md").is_file()
    assert (root / "decisions" / "测试用户.md").is_file()
    run("--check")
    run("--status")

    # ID 格式：角色前缀 + 中文 / 字母 / 数字标识；缺前缀或出现空格等字符仍拒绝
    run("--whoami", "ux-小李")
    run("--whoami", "dev-小猪")
    run("--whoami", "小猪", expect=1)
    run("--whoami", "dev-小 猪", expect=1)

    tid = "T-20261208-01"
    tdir = root / "tasks" / tid
    tdir.mkdir(parents=True)
    # 1) 空壳：验收命令留占位 → 派发拒绝
    (tdir / "task.md").write_text(task_text(tid, accept="<验收命令>"), encoding="utf-8")
    p = run("--dispatch", tid, "--to", "dev-01", "--verify", "verify-01", expect=1)
    assert "缺关键项" in (p.stdout + p.stderr)
    # 2) 写实 → 派发成功
    (tdir / "task.md").write_text(task_text(tid), encoding="utf-8")
    run("--dispatch", tid, "--to", "dev-01", "--verify", "verify-01")
    # 3) 自发现：--wait 立刻看到已派发任务；无任务时到点退出码 3
    p = run("--wait", "dev-01", "--interval", "1", "--timeout", "5")
    assert "自测任务" in p.stdout, p.stdout
    run("--wait", "dev-03", "--timeout", "0", expect=3)
    # 3) 未注册 ID 自发现 + 自注册
    run("--whoami", "dev-01")
    run("--whoami", "dev-01", "--register", "--binding", "Qoder·自测·-")
    # 4) 状态推进；自验被拒
    run("--state", tid, "进行中", "--by", "dev-01")
    run("--state", tid, "待验收", "--by", "dev-01")
    # 4) 待验收：执行者的 --wait 不算新任务；验收者的 --wait 立即返回
    run("--wait", "dev-01", "--timeout", "0", expect=3)
    p = run("--wait", "verify-01", "--timeout", "0")
    assert tid in p.stdout, p.stdout
    run("--accept", tid, "--by", "dev-01", "--verdict", "通过", expect=1)
    run("--whoami", "verify-01", "--register")
    run("--accept", tid, "--by", "verify-01", "--verdict", "通过", "--evidence", "自测")
    # 5) 已完成不能再派发
    run("--dispatch", tid, "--to", "dev-02", "--verify", "verify-01", expect=1)
    # 6) brief 指纹（可提示不判红）
    (tdir / "brief.md").write_text(
        f"任务号: {tid}\n任务书: tasks/{tid}/task.md\n任务书指纹: cksum=1 size=1\n撰写者: GM-01\n",
        encoding="utf-8")
    p = run("--check")
    assert "指纹过期" in (p.stdout + p.stderr)
    # 7) 坏日志阶段 → 红
    lp = tdir / "log.md"
    saved = read_text(lp)
    with lp.open("a", encoding="utf-8") as fh:
        fh.write("| 2026-12-08T00:00:00+08:00 | dev-01 | 瞎写 | x | 完成者 / 实施者:dev-01 |\n")
    run("--check", expect=1)
    lp.write_text(saved, encoding="utf-8")
    # 8) 归档 → 目录搬进 archive，检查仍绿
    run("--archive", tid)
    assert (root / "archive" / this_month() / tid / "task.md").is_file()
    run("--check")
    # 9) 第二个派发权 → 红
    (root / "agents" / "GM-02.md").write_text(
        f"# GM-02（项目经理）\n\n角色=项目经理｜ID=GM-02｜在岗=待命｜工作区=-｜绑定=-｜派发权=持有｜当前任务=none｜任务书=-｜前置=就绪｜收尾命令=-\n\n## 事件\n\n| 日期 | 内容 | 署名 |\n|---|---|---|\n",
        encoding="utf-8")
    run("--check", expect=1)
    (root / "agents" / "GM-02.md").unlink()
    # 10) 派发权交接
    (root / "agents" / "GM-02.md").write_text(
        f"# GM-02（项目经理）\n\n角色=项目经理｜ID=GM-02｜在岗=待命｜工作区=-｜绑定=-｜派发权=无｜当前任务=none｜任务书=-｜前置=就绪｜收尾命令=-\n\n## 事件\n\n| 日期 | 内容 | 署名 |\n|---|---|---|\n",
        encoding="utf-8")
    run("--handover", "--from", "GM-01", "--to", "GM-02", "--user", "测试用户", "--note", "自测交接")
    run("--check")

    total = len(results)
    passed = sum(1 for r in results if r[0])
    for ok, cmd, exp, got, out in results:
        if not ok:
            print(f"[FAIL] {cmd}\n  期望退出码 {exp}，实际 {got}\n{out}")
    print(f"\n自测：{passed}/{total} 通过")
    return 0 if passed == total else 1


# ---------------------------------------------------------------- 入口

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
            raise Fail("--migrate（v1 → v2 账本迁移）尚未实现：下一批随真实协作根切换一起交付")
        proj, cfg, root = load_ctx(opts)
        if opts.get("whoami"):
            return cmd_whoami(root, cfg, opts, pos)
        if opts.get("wait"):
            return cmd_wait(root, cfg, opts, pos)
        if opts.get("log"):
            return cmd_log(root, cfg, opts, pos)
        if opts.get("state"):
            return cmd_state(root, cfg, opts, pos)
        if opts.get("dispatch"):
            return cmd_dispatch(root, cfg, opts, pos)
        if opts.get("accept"):
            return cmd_accept(root, cfg, opts, pos)
        if opts.get("archive"):
            return cmd_archive(root, cfg, opts, pos)
        if opts.get("handover"):
            return cmd_handover(root, cfg, opts, pos)
        if opts.get("status"):
            return run_status(root, cfg, opts)
        if opts.get("check"):
            return cmd_check(root, cfg, opts, pos)
        raise Fail("没有指定模式（--init / --whoami / --wait / --log / --state / --dispatch / --accept / --archive / --handover / --status / --check / --selftest）")
    except Fail as e:
        print(f"✗ {e}")
        return e.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
