#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""collab-check.py —— 协作协议检查器（协议 v1.0.0，纯 Python 实现）

只用 python3 标准库，不依赖 sh / awk / sed，也不依赖第三方库 —— Windows 可直接运行。
自测的 fixture 构建与 mutation 执行同样为纯 Python（见 collab-fixture.py）。

用法：
  python3 collab-check.py                      全量（收尾自检）
  python3 collab-check.py --whoami <执行者ID>   开场自发现（执行者 / 验收者 / 派发者分支）
  python3 collab-check.py --ids                 列当前派发者 / 名册 / 任务状态
  python3 collab-check.py --selftest           检查器自测（纯 Python fixture + 用例表）
  可选：--manifest <路径>  --project-root <路径>  --root <协作根>

退出码：0 绿（可含提示 / 需迁移）｜1 红｜2 用法或环境错误
"""

import fnmatch
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile


PROTO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_version():
    try:
        with open(os.path.join(PROTO_DIR, "VERSION"), encoding="utf-8-sig") as f:
            return f.read().strip()
    except OSError:
        return "unknown"


PROTO_VERSION = read_version()

ROLE_BY_PREFIX = {"coord": "协调者", "pm": "产品经理", "arch": "软件架构师", "ux": "UX 设计者",
                  "dev": "开发者", "verify": "验证者", "review": "评审者", "ops": "运维部署",
                  "chore": "打杂", "doc": "文档", "user": "用户代表 / 客服", "cs": "用户代表 / 客服"}
KNOWN_FIELDS = ["任务号", "标题", "执行者ID", "角色", "验收者ID", "工作区", "前置依赖",
                "截止时间", "状态", "协议版本", "署名要求",
                "发布环境", "发布窗口", "回滚方式"]
REQUIRED_FIELDS = KNOWN_FIELDS[:11]
ROSTER_REQUIRED = ["角色", "ID", "任务", "任务书", "工作区", "前置", "收尾命令", "署名"]
STATE_COLUMNS = ["任务号", "状态", "执行者ID", "角色", "验收者ID", "日期", "署名"]
LEGAL_STATES = ["待派发", "已派发", "进行中", "待验收", "已完成", "阻塞", "已取消"]
LOG_STAGES = ["已派发", "进行中", "待验收", "已完成", "阻塞", "已取消"]
COPY_NAMES = ("plan.md", "acceptance.md", "status.log", "dispatch.md")


class Findings:
    def __init__(self):
        self.items = []

    def hdr(self, msg):
        self.items.append(("HDR", msg))

    def ok(self, msg):
        self.items.append(("OK", msg))

    def bad(self, msg):
        self.items.append(("BAD", msg))

    def warn(self, msg):
        self.items.append(("WARN", msg))

    def mig(self, msg):
        self.items.append(("MIG", msg))

    def report(self):
        red = warn = mig = 0
        for kind, msg in self.items:
            if kind == "HDR":
                print("\n== %s ==" % msg)
            elif kind == "OK":
                print("✓ %s" % msg)
            elif kind == "BAD":
                print("✗ %s" % msg)
                red += 1
            elif kind == "WARN":
                print("! %s" % msg)
                warn += 1
            elif kind == "MIG":
                print("→ 需迁移：%s" % msg)
                mig += 1
        print("\n== 结论 ==")
        print("红 %d ｜ 提示 %d ｜ 需迁移 %d" % (red, warn, mig))
        if red == 0:
            print("绿灯：可以进入「待验收」（提示与需迁移不阻塞）")
            return 0
        print("红灯：不得汇报完成，按上面每条 ✗ 的修复动作改到绿（D1 + D11）")
        return 1


# ---------------------------------------------------------------- 基础解析

def read_lines(path):
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return [ln.rstrip("\r\n") for ln in f.read().split("\n")]
    except OSError:
        return []


def hlevel(line):
    n = 0
    for ch in line:
        if ch == "#":
            n += 1
        else:
            break
    return n if line[:1] == "#" else 0


def htext(line):
    return line.strip().lstrip("#").strip()


def table_cells(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def is_separator_row(cells):
    return bool(cells) and re.fullmatch(r"[-: ]+", cells[0]) is not None


def section_table(lines, key):
    """标题含 key 的小节里的第一张表 → (表头, 数据行[(cells, 原始行)])；没有表返回 (None, [])"""
    inb = False
    started = False
    header = None
    rows = []
    for ln in lines:
        if hlevel(ln) > 0:
            if inb and started:
                break
            inb = key in htext(ln)
            continue
        if inb and ln.strip().startswith("|"):
            cells = table_cells(ln)
            if is_separator_row(cells):
                continue
            if header is None:
                header = cells
                started = True
                continue
            rows.append((cells, ln))
    return header, rows


def section_lines(lines, key):
    inb = False
    out = []
    for ln in lines:
        if hlevel(ln) > 0:
            inb = key in htext(ln)
            continue
        if inb:
            out.append(ln)
    return out


def parse_manifest(path):
    m = {"version": "", "root": "", "sign_re": "", "max_lines": "2000",
         "files": [], "nonjudge": [], "must_read": [], "ignore_copy": [], "signs": []}
    for ln in read_lines(path):
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        mt = re.match(r"^([A-Za-z_][A-Za-z_]*)\s*:\s*(.*)$", s)
        if not mt:
            continue
        k, v = mt.group(1), mt.group(2).strip()
        if k == "SIGN":
            if "#" in v:
                f, rest = v.split("#", 1)
            else:
                f, rest = v, "*"
            typ = "block"
            if "=" in rest:
                rest, typ = rest.split("=", 1)
            m["signs"].append((f.strip(), rest.strip(), typ.strip()))
        elif k == "PROTOCOL_VERSION":
            m["version"] = v
        elif k == "COLLAB_ROOT":
            m["root"] = v
        elif k == "SIGN_RE":
            m["sign_re"] = v
        elif k == "MAX_LINES":
            m["max_lines"] = v
        elif k == "FILE":
            m["files"].append(v)
        elif k == "NONJUDGE":
            m["nonjudge"].append(v)
        elif k == "MUST_READ":
            m["must_read"].append(v)
        elif k == "IGNORE_COPY":
            m["ignore_copy"].append(v)
    return m


def parse_task_header(path):
    vals = {}
    for ln in read_lines(path):
        s = ln.strip()
        i = s.find(":")
        j = s.find("：")
        if i < 0 or (0 <= j < i):
            i = j
        if i <= 0:
            continue
        key = s[:i].strip()
        if key in KNOWN_FIELDS and key not in vals:
            vals[key] = s[i + 1:].strip()
    return vals


def parse_state_table(path):
    header, rows = section_table(read_lines(path), "状态表")
    if header is None:
        return None, []
    col = {name: idx for idx, name in enumerate(header)}

    def cell(cells, name):
        idx = col.get(name)
        return cells[idx] if idx is not None and idx < len(cells) else ""

    out = []
    for cells, raw in rows:
        out.append({
            "任务号": cell(cells, "任务号"), "状态": cell(cells, "状态"),
            "执行者ID": cell(cells, "执行者ID"), "角色": cell(cells, "角色"),
            "验收者ID": cell(cells, "验收者ID"), "日期": cell(cells, "日期"),
            "署名": cell(cells, "署名"), "raw": raw,
        })
    return header, out


def parse_roster(path):
    inb = False
    good, bad = [], []
    for ln in read_lines(path):
        if hlevel(ln) > 0:
            inb = "名册登记" in htext(ln)
            continue
        if not inb:
            continue
        s = ln.strip()
        if not s.startswith("角色="):
            continue
        vals = {}
        for part in s.replace("｜", "|").split("|"):
            if "=" in part:
                k, v = part.split("=", 1)
                vals[k.strip()] = v.strip()
        miss = [k for k in ROSTER_REQUIRED if k not in vals]
        if miss:
            bad.append((s, miss))
        else:
            good.append(vals)
    return good, bad


def parse_dispatch(path):
    header, rows = section_table(read_lines(path), "派发记录")
    if header is None or "任务号" not in header:
        return set()
    idx = header.index("任务号")
    out = set()
    for cells, _raw in rows:
        if idx < len(cells):
            out.add(cells[idx])
    return out


def signid(cell, sre):
    if not cell or not sre:
        return ""
    mt = re.search(sre, cell)
    if not mt:
        return ""
    return re.sub(r"[ \t]", "", re.split(r"[:：]", mt.group(0))[-1])


def posix_cksum(data):
    """POSIX cksum 的 CRC（多项式 0x04C11DB7，初值 0，长度按 LSB 追加，末尾取补）"""
    mask = 0xFFFFFFFF
    poly = 0x04C11DB7
    crc = 0
    for byte in data:
        crc ^= byte << 24
        crc &= mask
        for _ in range(8):
            crc = ((crc << 1) ^ poly) & mask if crc & 0x80000000 else (crc << 1) & mask
    n = len(data)
    while n:
        crc ^= (n & 0xFF) << 24
        crc &= mask
        for _ in range(8):
            crc = ((crc << 1) ^ poly) & mask if crc & 0x80000000 else (crc << 1) & mask
        n >>= 8
    return crc ^ mask, len(data)


# ---------------------------------------------------------------- 检查

class Checker:
    def __init__(self, project_root, manifest, root_override):
        self.project_root = project_root
        self.manifest = manifest
        self.root_override = root_override
        self.m = None
        self.collab = ""
        self.plan = ""
        self.accept = ""
        self.dispatch = ""
        self.statuslog = ""
        self.tasks = []
        self.briefs = []
        self.find = Findings()

    # ---- 清单
    def load_manifest(self):
        f = self.find
        if not os.path.isfile(self.manifest):
            f.bad("受约束文件清单不存在：%s（协议要求项目侧 .iamdb/collab-files.txt；模板见 %s）"
                  % (self.manifest, os.path.join(PROTO_DIR, "templates", "collab-files.txt")))
            return False
        self.m = parse_manifest(self.manifest)
        m = self.m
        if m["version"]:
            f.ok("清单声明 PROTOCOL_VERSION=%s" % m["version"])
        else:
            f.bad("清单缺 PROTOCOL_VERSION（补：PROTOCOL_VERSION: %s）" % PROTO_VERSION)
        if m["sign_re"]:
            f.ok("清单声明署名正则 SIGN_RE")
        else:
            f.bad("清单缺 SIGN_RE（补：SIGN_RE: 完成者 */ *实施者: *[A-Za-z0-9_.-]+）")
        if m["root"]:
            f.ok("清单声明 COLLAB_ROOT=%s" % m["root"])
        else:
            f.warn("清单未声明 COLLAB_ROOT，将走兜底 <git common dir>/collab")
        if len(m["signs"]) >= 3:
            f.ok("署名落点 %d 处（要求最少 3 处）" % len(m["signs"]))
        else:
            f.bad("署名落点只有 %d 处，少于 3 处（plan 状态表 / plan 变更记录 / 验收表小节）" % len(m["signs"]))
        if m["version"] and m["version"] != PROTO_VERSION:
            f.mig("清单 PROTOCOL_VERSION=%s ≠ 协议单元 VERSION=%s；迁移动作：把清单与全部任务书头信息的 协议版本 改为 %s，并在 plan 变更记录追加署名事件"
                  % (m["version"], PROTO_VERSION, PROTO_VERSION))
        return True

    # ---- 协作根
    def resolve_root(self, quiet=False):
        m = self.m or {}
        if self.root_override:
            src, cand = "--root 参数", self.root_override
        elif os.environ.get("COLLAB_ROOT"):
            src, cand = "环境变量 COLLAB_ROOT", os.environ["COLLAB_ROOT"]
        elif m.get("root"):
            src, cand = "清单声明", m["root"]
        else:
            src = "兜底 <git common dir>/collab"
            gd = ""
            if shutil.which("git"):
                try:
                    gd = subprocess.run(["git", "-C", self.project_root, "rev-parse", "--git-common-dir"],
                                        capture_output=True, text=True).stdout.strip()
                except OSError:
                    gd = ""
            if not gd:
                gd = os.path.join(self.project_root, ".git")
            cand = gd if os.path.isabs(gd) else os.path.join(self.project_root, gd)
            cand = os.path.join(cand, "collab")
        abs_cand = cand if os.path.isabs(cand) else os.path.join(self.project_root, cand)
        if os.path.isdir(abs_cand):
            self.collab = os.path.realpath(abs_cand)
            if not quiet:
                self.find.ok("协作根 = %s（来源：%s）" % (self.collab, src))
        else:
            self.collab = ""
            if not quiet:
                self.find.bad("协作根不存在：%s（来源：%s）；按 FR28 冷启动建协作根骨架" % (abs_cand, src))

    def check_copies(self):
        if not self.collab:
            return
        hits = []
        for dirpath, dirnames, filenames in os.walk(self.project_root):
            keep = []
            for d in dirnames:
                full = os.path.join(dirpath, d)
                if d in (".git", "node_modules"):
                    continue
                real = os.path.realpath(full)
                # 协作根本身与协议单元自带的 templates/*.md（模板源）都不是副本
                if real in (self.collab, PROTO_DIR):
                    continue
                keep.append(d)
            dirnames[:] = keep
            for d in dirnames:
                if d == "tasks":
                    hits.append(os.path.join(dirpath, d))
            for name in filenames:
                if name in COPY_NAMES:
                    hits.append(os.path.join(dirpath, name))
        if not hits:
            self.find.ok("协作根外无协作文件副本")
            return
        for p in sorted(hits):
            rel = os.path.relpath(p, self.project_root)
            if any(fnmatch.fnmatch(rel, g) for g in self.m["ignore_copy"]):
                continue
            self.find.bad("协作根外存在协作文件副本：%s（副本禁令 FR20；删掉它，或在清单加 IGNORE_COPY: %s）" % (rel, rel))

    def check_worktrees(self):
        if not shutil.which("git"):
            return
        try:
            r = subprocess.run(["git", "-C", self.project_root, "rev-parse", "--git-common-dir"],
                               capture_output=True, text=True)
        except OSError:
            return
        if r.returncode != 0:
            return
        try:
            wts = subprocess.run(["git", "-C", self.project_root, "worktree", "list", "--porcelain"],
                                 capture_output=True, text=True).stdout
        except OSError:
            return
        paths = [ln[len("worktree "):] for ln in wts.split("\n") if ln.startswith("worktree ")]
        for wt in paths:
            if not wt or os.path.realpath(wt) == os.path.realpath(self.project_root):
                continue
            mf = os.path.join(wt, ".iamdb", "collab-files.txt")
            if not os.path.isfile(mf):
                self.find.warn("worktree %s 没有 .iamdb/collab-files.txt，无法核对协作根一致性" % wt)
                continue
            root = parse_manifest(mf)["root"]
            if not root:
                self.find.warn("worktree %s 的清单未声明 COLLAB_ROOT" % wt)
                continue
            a = root if os.path.isabs(root) else os.path.join(wt, root)
            real = os.path.realpath(a) if os.path.isdir(a) else "<不存在:%s>" % a
            if real != self.collab:
                self.find.bad("worktree %s 解析到的协作根是 %s，与本窝 %s 不一致（有人在某窝自建了副本）"
                              % (wt, real, self.collab))
            else:
                self.find.ok("worktree %s 解析到同一协作根" % wt)

    # ---- 受约束文件
    def expand_and_classify(self):
        expanded = []
        for g in self.m["files"]:
            expanded.extend(sorted(glob.glob(os.path.join(self.collab, g))))
        for p in expanded:
            b = os.path.basename(p)
            if b.endswith(".brief.md"):
                self.briefs.append(p)
            elif b == "plan.md":
                self.plan = p
            elif b == "acceptance.md":
                self.accept = p
            elif b == "dispatch.md":
                self.dispatch = p
            elif b == "status.log":
                self.statuslog = p
            elif b.endswith(".md") and os.sep + "tasks" + os.sep in p:
                self.tasks.append(p)
        return expanded

    def rel(self, path):
        return os.path.relpath(path, self.collab) if self.collab else path

    def check_files(self):
        f = self.find
        if self.plan:
            f.ok("状态文件：%s" % self.rel(self.plan))
        else:
            f.bad("找不到 plan.md（清单 FILE 声明；骨架见 %s）" % os.path.join(PROTO_DIR, "templates", "plan.md"))
        if self.accept:
            f.ok("验收表：%s" % self.rel(self.accept))
        else:
            f.bad("找不到 acceptance.md（骨架见 %s）" % os.path.join(PROTO_DIR, "templates", "acceptance.md"))
        if self.dispatch:
            f.ok("派发账本：%s" % self.rel(self.dispatch))
        else:
            f.warn("找不到 dispatch.md（FR23 派发账本；缺了无法追溯派发记录）")
        if self.statuslog:
            f.ok("上报日志：%s" % self.rel(self.statuslog))
        f.ok("任务书 %d 份" % len(self.tasks))
        if not self.m["must_read"]:
            f.warn("清单未声明任何 MUST_READ（FR9 要求必读清单且必须存在）")
        for p in self.m["must_read"]:
            if os.path.exists(os.path.join(self.project_root, p)):
                f.ok("必读文件存在：%s" % p)
            else:
                f.bad("必读文件不存在：%s（清单 MUST_READ 声明；补文件或从清单删掉该行）" % p)

    # ---- 三方一致
    def collect(self):
        roster, roster_bad = parse_roster(self.plan) if self.plan else ([], [])
        tasks = []
        for p in self.tasks:
            vals = parse_task_header(p)
            tasks.append({"path": p, "vals": vals,
                          "miss": [k for k in REQUIRED_FIELDS if k not in vals]})
        header, states = parse_state_table(self.plan) if self.plan else (None, [])
        disp = parse_dispatch(self.dispatch) if self.dispatch else set()
        return roster, roster_bad, tasks, header, states, disp

    def check_join(self):
        f = self.find
        m = self.m
        sre = m["sign_re"]
        roster, roster_bad, tasks, header, states, disp = self.collect()
        out = []

        for line, miss in roster_bad:
            out.append(("BAD", "名册登记行格式不符（缺字段：%s）：%s" % (" ".join(miss), line)))

        for t in tasks:
            v = t["vals"]
            if t["miss"]:
                out.append(("BAD", "任务书头信息缺字段（%s）：%s" % (t["path"], " ".join(t["miss"]))))
            if v.get("角色") == "运维部署":
                dm = [k for k in ("发布环境", "发布窗口", "回滚方式") if not v.get(k)]
                if dm:
                    out.append(("BAD", "部署类任务缺头信息（%s）：%s" % (t["path"], " ".join(dm))))

        if header is None:
            out.append(("BAD", "状态表缺列：%s（列名一字不差）" % " ".join(STATE_COLUMNS)))
        else:
            miss = [c for c in STATE_COLUMNS if c not in header]
            if miss:
                out.append(("BAD", "状态表缺列：%s（列名一字不差）" % " ".join(miss)))
            else:
                out.append(("OK", "状态表列齐全"))

        ridx = {r["ID"]: r for r in roster}
        sidx = {s["任务号"]: s for s in states}
        tnum = {t["vals"].get("任务号", ""): t for t in tasks}

        for t in tasks:
            v = t["vals"]
            num = v.get("任务号", "")
            eid = v.get("执行者ID", "")
            vid = v.get("验收者ID", "")
            st = v.get("状态", "")
            if eid not in ridx:
                if st in ("待派发", "已派发"):
                    out.append(("WARN", "任务书 %s 的执行者ID %s 尚未登记：等该 worker 首次 init 自注册（开工后仍未登记即红）" % (num, eid)))
                else:
                    out.append(("BAD", "任务书 %s 的执行者ID %s 不在名册登记里（已开工的任务必须已自注册）" % (num, eid)))
            elif st not in ("待派发", "已派发"):
                r = ridx[eid]
                if r.get("角色", "") != v.get("角色", ""):
                    out.append(("BAD", "角色不一致：任务书 %s 写 %s，名册登记 %s 写 %s"
                                % (num, v.get("角色", ""), eid, r.get("角色", ""))))
                if r.get("工作区", "") != v.get("工作区", ""):
                    out.append(("BAD", "工作区不一致：任务书 %s 写「%s」，名册登记 %s 写「%s」"
                                % (num, v.get("工作区", ""), eid, r.get("工作区", ""))))
            if vid == eid:
                out.append(("BAD", "自验：任务书 %s 的验收者ID 与执行者ID 都是 %s" % (num, eid)))
            elif vid != "user" and vid not in ridx:
                if st == "已完成":
                    out.append(("BAD", "任务书 %s 的验收者ID %s 不在名册（已完成的任务必须已自注册）" % (num, vid)))
                else:
                    out.append(("WARN", "任务书 %s 的验收者ID %s 尚未登记：等验收者首次 init 自注册" % (num, vid)))
            if num not in sidx:
                out.append(("BAD", "任务书 %s 在状态表里没有对应行" % num))
            else:
                s = sidx[num]
                if s["状态"] != v.get("状态", ""):
                    out.append(("BAD", "状态不一致：任务书 %s 写 %s，状态表写 %s" % (num, v.get("状态", ""), s["状态"])))
                if s["执行者ID"] != eid:
                    out.append(("BAD", "执行者ID 不一致：任务书 %s 写 %s，状态表写 %s" % (num, eid, s["执行者ID"])))
                if s["角色"] != v.get("角色", ""):
                    out.append(("BAD", "角色不一致：任务书 %s 写 %s，状态表写 %s" % (num, v.get("角色", ""), s["角色"])))
                if s["验收者ID"] != vid:
                    out.append(("BAD", "验收者ID 不一致：任务书 %s 写 %s，状态表写 %s" % (num, vid, s["验收者ID"])))
            if not self.deps_ready(v.get("前置依赖", ""), sidx, sre):
                if v.get("状态", "") in ("进行中", "待验收"):
                    out.append(("BAD", "前置依赖未就绪却已开工：%s（前置：%s）" % (num, v.get("前置依赖", ""))))
                else:
                    out.append(("WARN", "前置依赖未就绪：%s（前置：%s），开工前必须就绪" % (num, v.get("前置依赖", ""))))
            if v.get("协议版本", "") != m["version"]:
                out.append(("MIG", "任务书 %s 协议版本 %s ≠ 清单 %s；迁移动作：把头信息 协议版本 改为 %s 并在 plan 变更记录追加署名事件"
                            % (num, v.get("协议版本", ""), m["version"], m["version"])))
            if self.dispatch and v.get("状态", "") != "待派发" and num not in disp:
                out.append(("BAD", "任务书 %s 在派发账本「派发记录」里没有对应行（FR12 要求可追溯）" % num))

        seen = {}
        for s in states:
            num = s["任务号"]
            if num not in tnum:
                out.append(("BAD", "状态表有 %s 但没有对应任务书文件（口头派发不算派发，FR4）" % num))
            if s["状态"] not in LEGAL_STATES:
                out.append(("BAD", "非法状态：%s = %s" % (num, s["状态"])))
            if s["状态"] == "已完成":
                sid = signid(s["署名"], sre)
                if not sid:
                    out.append(("BAD", "已完成行缺署名：%s" % num))
                elif sid != s["验收者ID"]:
                    out.append(("BAD", "已完成行的署名 ID %s ≠ 验收者ID %s：%s" % (sid, s["验收者ID"], num)))
            if s["状态"] in ("进行中", "待验收"):
                eid = s["执行者ID"]
                if eid not in ridx:
                    out.append(("BAD", "在跑的 ID %s 没有名册登记行（%s）" % (eid, num)))
                elif ridx[eid].get("任务", "") != num:
                    out.append(("BAD", "名册登记的任务 %s 与状态表 %s 不一致（ID %s 在岗）"
                                % (ridx[eid].get("任务", ""), num, eid)))
            key = "%s|%s|%s" % (s["日期"], num, s["执行者ID"])
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > 1:
                out.append(("WARN", "状态表疑似重复行（同日期+同任务+同ID）：%s" % key))

        oncnt = {}
        for r in roster:
            if r.get("在岗", "") in ("进行中", "待验收"):
                oncnt[r["ID"]] = oncnt.get(r["ID"], 0) + 1
        for rid, n in oncnt.items():
            if n > 1:
                out.append(("BAD", "ID %s 同时有 %d 条在岗登记（唯一在岗，FR31）" % (rid, n)))

        if not tasks:
            out.append(("BAD", "没有任何任务书文件（FR4：所有任务都必须落成任务书）"))
        if not states:
            out.append(("BAD", "状态表没有任何任务行"))

        if not any(k == "BAD" for k, _ in out):
            f.ok("任务书 %d 份 / 状态表 %d 行 / 名册 %d 行：三方一致，无冲突" % (len(tasks), len(states), len(roster)))
        for kind, msg in out:
            f.items.append((kind, msg))

    def deps_ready(self, dep, sidx, sre):
        if not dep or dep == "none":
            return True
        for d in [x for x in re.split(r"[ ,，、]+", dep) if x]:
            s = sidx.get(d)
            if s is None or s["状态"] != "已完成":
                return False
            if signid(s["署名"], sre) != s["验收者ID"]:
                return False
        return True

    # ---- 署名落点
    def check_sign_points(self):
        f = self.find
        sre = self.m["sign_re"]
        for file, blk, typ in self.m["signs"]:
            path = os.path.join(self.collab, file)
            if not os.path.isfile(path):
                f.bad("署名落点文件不存在：%s（清单 SIGN: %s#%s=%s）" % (file, file, blk, typ))
                continue
            lines = read_lines(path)
            if typ in ("rows-done", "rows-all"):
                header, rows = section_table(lines, blk)
                bad = 0
                if header is not None and typ == "rows-done" and "状态" not in header:
                    f.bad("%s：标题含「%s」的表格缺「状态」列" % (file, blk))
                    bad += 1
                col = {n: i for i, n in enumerate(header or [])}
                for cells, raw in rows:
                    if typ == "rows-all":
                        if not re.search(sre, raw):
                            f.bad("%s：变更记录行缺署名（应补 %s）：%s" % (file, sre, raw.strip()))
                            bad += 1
                    else:
                        st = cells[col["状态"]] if "状态" in col and col["状态"] < len(cells) else ""
                        if st in ("已完成", "待验收") and not re.search(sre, raw):
                            f.bad("%s：状态为「%s」的行缺署名（应补 %s）：%s" % (file, st, sre, raw.strip()))
                            bad += 1
                if not rows:
                    f.bad("%s：找不到标题含「%s」的表格行" % (file, blk))
                elif bad == 0:
                    f.ok("%s#%s（%s）%d 行全部合规" % (file, blk, typ, len(rows)))
            elif typ in ("blocks-h3", "blocks-h2"):
                want = 3 if typ == "blocks-h3" else 2
                blocks = []
                cur = None
                for ln in lines:
                    lv = hlevel(ln)
                    if lv > 0:
                        if cur is not None:
                            blocks.append(cur)
                            cur = None
                        if lv == want:
                            cur = (htext(ln), [])
                        continue
                    if cur is not None:
                        cur[1].append(ln)
                if cur is not None:
                    blocks.append(cur)
                bad = 0
                for title, body in blocks:
                    if not any(re.search(sre, ln) for ln in body):
                        f.bad("%s：小节「%s」内缺署名（应补 %s）" % (file, title, sre))
                        bad += 1
                if not blocks:
                    f.warn("%s：没有 h%d 小节，署名落点无对象" % (file, want))
                elif bad == 0:
                    f.ok("%s（%s）%d 个小节全部含署名" % (file, typ, len(blocks)))
            else:
                f.warn("未知署名断言类型：%s（清单 SIGN: %s#%s=%s；支持 rows-done / rows-all / blocks-h3 / blocks-h2）"
                       % (typ, file, blk, typ))

    # ---- 上报日志
    def check_status_log(self):
        f = self.find
        if not self.statuslog:
            f.warn("没有 status.log（上报日志，FR19 旁路；缺了不阻塞完成判定）")
            return
        ok = 0
        seen = set()
        for n, ln in enumerate(read_lines(self.statuslog), 1):
            s = ln.strip()
            if not s:
                continue
            parts = [p.strip() for p in s.split("|")]
            if len(parts) != 6:
                f.bad("status.log 第 %d 行字段数=%d（应为 6：<ISO时间> | <执行者ID> | <任务号> | <阶段> | <进度或说明> | <阻塞原因或 ->）：%s"
                      % (n, len(parts), s))
                continue
            if not re.match(r"^[0-9]{4}-", parts[0]):
                f.bad("status.log 第 %d 行时间不是 ISO 格式：%s" % (n, parts[0]))
            if parts[3] not in LOG_STAGES:
                f.warn("status.log 第 %d 行阶段「%s」不在状态机取值内（已派发/进行中/待验收/已完成/阻塞/已取消）" % (n, parts[3]))
            if s in seen:
                f.warn("status.log 重复上报行（幂等友好，不报错）：%s" % s)
            seen.add(s)
            ok += 1
        if ok:
            f.ok("status.log %d 行格式合规" % ok)

    # ---- 派发上下文
    def check_briefs(self):
        f = self.find
        if not self.briefs:
            f.warn("没有任何派发上下文（tasks/*.brief.md）；非判据文件，缺了不阻塞开工")
            return
        for b in self.briefs:
            task = b[:-len(".brief.md")] + ".md"
            if not os.path.isfile(task):
                f.warn("派发上下文 %s 没有对应的任务书 %s（brief 不承载判据，缺了不阻塞）" % (b, task))
                continue
            with open(task, "rb") as fh:
                crc, size = posix_cksum(fh.read())
            want = "cksum=%d size=%d" % (crc, size)
            want_cmp = re.sub(r"[ \t]", "", want)
            got = ""
            for ln in read_lines(b):
                s = ln.strip()
                i = s.find(":")
                j = s.find("：")
                if i < 0 or (0 <= j < i):
                    i = j
                if i > 0 and s[:i].strip() == "任务书指纹":
                    got = re.sub(r"[ \t]", "", s[i + 1:].strip())
                    break
            if not got:
                f.warn("派发上下文 %s 缺「任务书指纹」行（应写：任务书指纹: %s）" % (b, want))
            elif got != want_cmp:
                f.warn("派发上下文可能过期：%s 的指纹 %s ≠ 任务书当前指纹 %s；需派发者复核（不判红）" % (b, got, want))
            else:
                f.ok("派发上下文指纹与任务书同步：%s" % os.path.basename(b))
            hits = sum(1 for ln in read_lines(b) if re.search(r"必须|不得|禁止", ln))
            if hits:
                f.warn("派发上下文 %s 出现 %d 行判据类语句（必须 / 不得 / 禁止）；请人工核对是否已在任务书有出处 —— brief 不得新增判据" % (b, hits))

    def check_volume(self, expanded):
        try:
            limit = int(self.m["max_lines"])
        except ValueError:
            limit = 2000
        for p in expanded:
            if not os.path.isfile(p):
                continue
            n = len(read_lines(p))
            if n > limit:
                self.find.warn("文件超长（%d 行 > MAX_LINES=%d）：%s；大证据请外置到协作根外，共享文件只留路径 + 摘要 + 生成命令（FR34）"
                               % (n, limit, self.rel(p)))

    # ---- 全量
    def run_full(self):
        print("== 协作协议检查 v%s ==" % PROTO_VERSION)
        print("协议单元：%s" % PROTO_DIR)
        print("项目根：%s" % self.project_root)
        print("清单：%s" % self.manifest)

        self.find.hdr("清单与环境")
        if not self.load_manifest():
            return self.find.report()

        self.find.hdr("协作根")
        self.resolve_root()
        self.check_copies()
        self.check_worktrees()
        if not self.collab:
            return self.find.report()

        self.find.hdr("受约束文件")
        expanded = self.expand_and_classify()
        self.check_files()

        self.find.hdr("任务书 / 状态表 / 名册（三方一致）")
        self.check_join()

        self.find.hdr("署名落点")
        self.check_sign_points()

        self.find.hdr("上报日志")
        self.check_status_log()

        self.find.hdr("派发上下文（非判据）")
        self.check_briefs()

        self.find.hdr("体积")
        self.check_volume(expanded)

        return self.find.report()

    # ---- whoami
    def _whoami_verifier(self, who, task, roster, states, newid):
        """Verifier branch of --whoami: acceptance view for an ID that verifies but does not execute."""
        v = task["vals"]
        num = v.get("任务号", "")
        book = task["path"]
        eid = v.get("执行者ID", "")
        dep = v.get("前置依赖", "")
        stat = v.get("状态", "")
        relc = os.path.relpath(self.collab, self.project_root) if self.collab else ""
        cmd = "python3 %s" % os.path.join(PROTO_DIR, "tools", "collab-check.py")
        if PROTO_DIR.startswith(self.project_root + os.sep):
            cmd = "python3 %s" % os.path.join(os.path.relpath(PROTO_DIR, self.project_root), "tools", "collab-check.py")
        sidx = {s["任务号"]: s for s in states}
        ready = self.deps_ready(dep, sidx, self.m["sign_re"])
        ready_txt = "就绪" if ready else "未就绪"
        signs = ",".join("%s#%s" % (a, b) for a, b, _t in self.m["signs"])
        role = next((rr.get("角色", "") for rr in roster if rr.get("ID") == who), "") \
            or ROLE_BY_PREFIX.get(who.rsplit("-", 1)[0], "") or "验证者"

        if newid:
            print("\n【自注册】该 ID 尚未在名册：把下面复述行原样落盘到 plan.md 的「名册登记」节 = 完成登记；同一 ID 只能有一行。")
        print("\n【权威复述行 —— 原样落盘到 plan.md 的「名册登记」节】")
        print("角色=%s｜ID=%s｜任务=%s｜任务书=%s｜工作区=%s｜前置=%s｜收尾命令=%s｜署名=%s" % (
            role, who, num, os.path.relpath(book, self.project_root), v.get("工作区", ""),
            ready_txt, cmd, signs))

        print("\n【你是验收者，不是执行者】")
        print("被验收任务：%s ｜ 执行者：%s ｜ 当前状态：%s" % (num, eid, stat))
        tb = book
        if os.path.isfile(tb):
            lines = read_lines(tb)
            for title, key in (("验收命令", "验收命令"), ("验收形态", "验收形态"), ("红线", "红线")):
                print("-- %s --" % title)
                for ln in section_lines(lines, key):
                    if ln.strip():
                        print("   " + ln)
            print("\n【验收步骤】")
            print("   1) 独立跑上面的验收命令（不得替执行者署名；不得验收自己执行的任务）")
            print("   2) 在 %s/acceptance.md 写「### %s」小节：结论 / 证据（路径 + 摘要 + 生成命令）/ 遗留项，" % (relc, num))
            print("      并署名 完成者 / 实施者:%s" % who)
            print("   3) plan.md 状态表把 %s 状态改「已完成」、署名列填 完成者 / 实施者:%s；变更记录追加一条署名事件" % (num, who))
            print("   4) 跑全量检查到绿：%s" % cmd)

        print("\n【自检】")
        red = 0
        if not ready:
            print("✗ 前置依赖未就绪（%s）：停在「阻塞」，回报派发者" % dep)
            red += 1
        else:
            print("✓ 前置依赖就绪")
        if eid == who:
            print("✗ 自验：%s 既是执行者又是验收者" % who)
            red += 1
        else:
            print("✓ 执行者 %s ≠ 验收者 %s" % (eid, who))
        for p in self.m["must_read"]:
            if os.path.exists(os.path.join(self.project_root, p)):
                print("✓ 清单必读文件存在：%s" % p)
            else:
                print("✗ 清单必读文件不存在：%s（补文件，或让派发者改清单）" % p)
                red += 1
        print("✓ 任务状态：%s（只有你的署名能推动「已完成」）" % stat)

        print("\n【结论】")
        if red == 0:
            print("可验收：按上面四步走")
            return 0
        print("不可验收：按上面 ✗ 逐条处理")
        return 1

    def run_whoami(self, who):
        print("== whoami：%s ==" % who)
        if not os.path.isfile(self.manifest):
            print("✗ 清单不存在：%s" % self.manifest)
            return 1
        self.m = parse_manifest(self.manifest)
        self.resolve_root(quiet=True)
        if not self.collab:
            print("✗ 协作根不存在，无法自发现")
            return 1
        self.expand_and_classify()

        roster, _bad, tasks, _header, states, _disp = self.collect()
        r = next((x for x in roster if x.get("ID") == who), None)
        newid = r is None
        if newid:
            r = {"ID": who, "角色": "", "任务": "", "任务书": "", "工作区": ""}

        # 验收者判定先于 stale 处理：即便名下任务已完成，验收者视角仍要给出。
        # ID 是某任务书的「验收者ID」且不是该任务执行者 → 验收者分支。
        ver_task = next((x for x in tasks if x["vals"].get("验收者ID") == who
                         and x["vals"].get("执行者ID") != who), None)
        if ver_task is None and r.get("角色") in ("验证者", "验收者", "verify"):
            bound = next((x for x in tasks if x["vals"].get("任务号") == rtask), None)
            if bound and bound["vals"].get("执行者ID") != who:
                ver_task = bound
        # 执行者分支也要命中才让位给验收者：若该 ID 同时是当前某进行中任务的执行者，
        # 优先按执行者看待。
        as_executor = next((x for x in tasks if x["vals"].get("执行者ID") == who
                            and x["vals"].get("状态") not in ("已完成", "已取消")), None)
        if ver_task is not None and as_executor is None:
            return self._whoami_verifier(who, ver_task, roster, states, newid)

        rtask = r.get("任务", "")
        # 名册的「任务」优先：同一执行者残留多份任务书时不串号；名册没写任务才按执行者ID取第一份
        if rtask and rtask != "none":
            t = next((x for x in tasks if x["vals"].get("任务号") == rtask and x["vals"].get("执行者ID") == who), None)
            if t is None:
                t = next((x for x in tasks if x["vals"].get("任务号") == rtask), None)
        else:
            t = next((x for x in tasks if x["vals"].get("执行者ID") == who), None)

        # 绑定到已完成 / 已取消的任务 = 旧绑定，按「无任务」进入等待；名册指向它时才提示上一任务
        stale = ""
        if t is not None and t["vals"].get("状态") in ("已完成", "已取消"):
            if rtask and rtask != "none":
                stale = "%s（%s）" % (t["vals"].get("任务号", ""), t["vals"].get("状态", ""))
            t = None

        if t is None:
            role = r.get("角色", "")
            # 未登记 ID 允许自注册：角色由 ID 前缀推断；前缀无效才拒绝（ID 必须由人指定）
            if newid and not role:
                role = ROLE_BY_PREFIX.get(who.rsplit("-", 1)[0], "")
            if newid and not role:
                print("✗ 名册里没有 ID「%s」，且「%s」不是有效角色缩写——不得自封 ID；用 <角色缩写>-<序号>（见 ROLES.md），或找派发者确认"
                      % (who, who.rsplit("-", 1)[0]))
                return 1
            wt = r.get("工作区", "") or "-"
            signs = ",".join("%s#%s" % (a, b) for a, b, _t in self.m["signs"])
            cmd = "python3 %s" % os.path.join(PROTO_DIR, "tools", "collab-check.py")
            if PROTO_DIR.startswith(self.project_root + os.sep):
                cmd = "python3 %s" % os.path.join(os.path.relpath(PROTO_DIR, self.project_root), "tools", "collab-check.py")
            if newid:
                print("\n【自注册】该 ID 尚未在名册：把下面复述行原样落盘到 plan.md 的「名册登记」节 = 完成登记；同一 ID 只能有一行（重复登记会红）。")
            print("\n【权威复述行 —— 原样落盘到 plan.md 的「名册登记」节】")
            print("角色=%s｜ID=%s｜任务=none｜任务书=-｜工作区=%s｜前置=就绪｜收尾命令=%s｜署名=%s"
                  % (role, who, wt, cmd, signs))
            print("\n【身份说明】")
            print("该 ID 名下没有任务书：它是派发者 / 协调者，或执行者处于等待态（无任务时轮询任务表）。")
            if stale:
                print("上一任务 %s 已收口，不再开工；等待新任务。" % stale)
            print("-- 派发者下一步 --")
            print("   1) 写任务书 <协作根>/tasks/<任务号>.md（照 templates/task.md 填全 11 个头信息字段）")
            print("   2) plan.md 状态表加一行；dispatch.md 派发记录记一行；执行者 / 验收者首次 init 时自注册（派发者不登记 worker）")
            print("   3) 需要背景引导时另写 tasks/<任务号>.brief.md（不承载判据）")
            print("收尾自检：%s" % cmd)
            return 0

        v = t["vals"]
        sidx = {s["任务号"]: s for s in states}
        role = v.get("角色") or r.get("角色", "")
        num = v.get("任务号") or rtask
        book = t["path"] if t else r.get("任务书", "")
        wt = v.get("工作区") or r.get("工作区", "")
        dep = v.get("前置依赖", "")
        stat = v.get("状态", "")
        vid = v.get("验收者ID", "")

        bads = []
        s = sidx.get(num)
        if s is None:
            bads.append("状态表里没有 %s 的行" % num)
        else:
            if s["执行者ID"] != who:
                bads.append("执行者ID 不一致：状态表写 %s" % s["执行者ID"])
            if s["角色"] != v.get("角色", ""):
                bads.append("角色不一致：任务书写 %s，状态表写 %s" % (v.get("角色", ""), s["角色"]))
            if s["验收者ID"] != vid:
                bads.append("验收者ID 不一致：任务书写 %s，状态表写 %s" % (vid, s["验收者ID"]))
            if s["状态"] != stat:
                bads.append("状态不一致：任务书写 %s，状态表写 %s" % (stat, s["状态"]))
        if not newid and r.get("角色", "") != v.get("角色", ""):
            bads.append("角色不一致：名册登记写 %s，任务书写 %s" % (r.get("角色", ""), v.get("角色", "")))
        if not newid and r.get("工作区", "") != v.get("工作区", ""):
            bads.append("工作区不一致：名册登记写「%s」，任务书写「%s」" % (r.get("工作区", ""), v.get("工作区", "")))

        if book and os.path.isabs(book):
            book = os.path.relpath(book, self.project_root) if book.startswith(self.project_root + os.sep) else book
        tb = os.path.join(self.project_root, book) if book else ""
        if not book or not os.path.isfile(tb):
            print("✗ 任务书文件不存在：%s —— 没有任务书文件不算派发，不得开工（FR4）" % book)
            return 1

        ready = self.deps_ready(dep, sidx, self.m["sign_re"])
        ready_txt = "就绪" if ready else "未就绪"
        signs = ",".join("%s#%s" % (a, b) for a, b, _t in self.m["signs"])
        cmd = "python3 %s" % os.path.join(PROTO_DIR, "tools", "collab-check.py")
        if PROTO_DIR.startswith(self.project_root + os.sep):
            cmd = "python3 %s" % os.path.join(os.path.relpath(PROTO_DIR, self.project_root), "tools", "collab-check.py")

        if newid:
            print("\n【自注册】该 ID 尚未在名册：把下面复述行原样落盘到 plan.md 的「名册登记」节 = 完成登记；同一 ID 只能有一行。")
        print("\n【权威复述行 —— 原样落盘到 plan.md 的「名册登记」节】")
        print("角色=%s｜ID=%s｜任务=%s｜任务书=%s｜工作区=%s｜前置=%s｜收尾命令=%s｜署名=%s"
              % (role, who, num, book, wt, ready_txt, cmd, signs))

        print("\n【约束（来自任务书）】")
        lines = read_lines(tb)
        for title, key in (("红线", "红线"), ("必读文件", "必读文件"), ("验收命令", "验收命令"), ("验收形态", "验收形态")):
            print("-- %s --" % title)
            for ln in section_lines(lines, key):
                if ln.strip():
                    print("   " + ln)

        red = 0
        print("\n【自检】")
        if not ready:
            print("✗ 前置依赖未就绪（%s）：停在「阻塞」，上报并回报派发者，不得抢跑（FR15）" % dep)
            red += 1
        else:
            print("✓ 前置依赖就绪")
        for msg in bads:
            print("✗ %s" % msg)
            red += 1
        for p in self.m["must_read"]:
            if os.path.exists(os.path.join(self.project_root, p)):
                print("✓ 清单必读文件存在：%s" % p)
            else:
                print("✗ 清单必读文件不存在：%s（补文件，或让派发者改清单）" % p)
                red += 1
        print("✓ 任务状态：%s ｜ 验收者ID：%s" % (stat, vid))

        print("\n【结论】")
        if red == 0:
            print("可开工：先把上面那行复述落盘到 plan.md 名册登记节，再动手（§4.3）")
            print("收尾：%s" % cmd)
            return 0
        print("不可开工：按上面 ✗ 逐条处理（缺文件找派发者、前置未就绪转阻塞、三方不一致回报派发者）")
        return 1


    def run_ids(self):
        """List current dispatcher / roster / task states — pure Python port of --ids."""
        print("== 当前身份与任务 ==")
        if not os.path.isfile(self.manifest):
            print("✗ 项目清单不存在：%s" % self.manifest)
            print("  冷启动：python3 %s/tools/collab-init.py" % PROTO_DIR)
            return 1
        self.m = parse_manifest(self.manifest)
        self.resolve_root(quiet=True)
        if not self.collab:
            print("✗ 协作根不存在（清单 COLLAB_ROOT=%s）" % self.m.get("root", ""))
            print("  冷启动：python3 %s/tools/collab-init.py" % PROTO_DIR)
            return 1
        self.expand_and_classify()
        roster, roster_bad, tasks, header, states, disp = self.collect()

        cmd = "python3 %s" % os.path.join(PROTO_DIR, "tools", "collab-check.py")
        if PROTO_DIR.startswith(self.project_root + os.sep):
            cmd = "python3 %s" % os.path.join(os.path.relpath(PROTO_DIR, self.project_root),
                                              "tools", "collab-check.py")

        # 当前派发者：dispatch.md 的「当前派发者」声明 > 继任表 > 派发记录最后一行
        print("\n-- 当前派发者（主 Agent）--")
        dispatcher = ""
        if self.dispatch and os.path.isfile(self.dispatch):
            lines = read_lines(self.dispatch)
            for ln in lines:
                m = re.match(r"^当前派发者[：:]\s*(.+)$", ln.strip())
                if m and m.group(1).strip():
                    dispatcher = m.group(1).strip()
                    break
            if not dispatcher:
                # 派发记录表最后一行的「派发者」列
                _h, rows = section_table(lines, "派发记录")
                if rows and _h and "派发者" in _h:
                    idx = _h.index("派发者")
                    last = rows[-1][0]
                    if idx < len(last) and last[idx] not in ("", "none"):
                        dispatcher = last[idx]
            if not dispatcher:
                _h, rows = section_table(lines, "派发者继任")
                if rows and _h and "新派发者" in _h:
                    idx = _h.index("新派发者")
                    last = rows[-1][0]
                    if idx < len(last) and last[idx] not in ("", "none"):
                        dispatcher = last[idx]
        if dispatcher:
            print("  %s" % dispatcher)
        else:
            print("  （还没有派发记录：需要用户授权首个派发者）")

        print("\n-- 名册登记（可选身份）--")
        if roster:
            for r in roster:
                print("  %-12s 角色=%-8s 任务=%-16s 在岗=%-6s 工作区=%s" % (
                    r.get("ID", ""), r.get("角色", ""), r.get("任务", ""),
                    r.get("在岗") or "-", r.get("工作区", "")))
        else:
            print("  （名册为空：还没有任何身份）")
        for bad, _miss in roster_bad:
            print("  （格式不符：%s）" % bad)

        print("\n-- 任务与状态 --")
        if states:
            titles = {t["vals"].get("任务号"): t["vals"].get("标题", "") for t in tasks}
            for s in states:
                print("  %-16s %-8s 执行者=%-10s 验收者=%s 标题=%s" % (
                    s.get("任务号", ""), s.get("状态", ""), s.get("执行者ID", ""),
                    s.get("验收者ID", ""), titles.get(s.get("任务号"), "")))
        else:
            print("  （状态表为空：还没有任务）")

        print("\n-- 怎么用 --")
        print("  以某个身份开工：%s --whoami <ID>（把输出的复述行原样落盘到 plan.md 名册登记）" % cmd)
        print("  派发新任务：用上面那位派发者的身份写任务书 <协作根>/tasks/<任务号>.md")
        print("  收尾自检：%s" % cmd)
        return 0


# ---------------------------------------------------------------- 自测

def run_selftest():
    """Checker self-test — pure Python: fixture + mutations need no sh/awk/sed."""
    print("== 检查器自测（内置 fixture + 用例表，纯 Python）==")
    cases_path = os.path.join(PROTO_DIR, "tools", "selftest-cases.tsv")
    fixture_py = os.path.join(PROTO_DIR, "tools", "collab-fixture.py")
    if not os.path.isfile(cases_path) or not os.path.isfile(fixture_py):
        print("✗ 缺自测素材：%s / %s" % (cases_path, fixture_py))
        return 2

    base = os.path.join(tempfile.mkdtemp(prefix="collab-check-py"), "fx")
    good = os.path.join(base, "good")
    os.makedirs(base, exist_ok=True)
    r = subprocess.run([sys.executable, fixture_py, good], capture_output=True, text=True)
    if r.returncode != 0:
        print("✗ fixture 构建失败：%s\n%s" % (fixture_py, r.stderr))
        return 1
    # 指纹由本实现自己算一遍，避免依赖宿主的 cksum
    task = os.path.join(good, "docs", "collab", "tasks", "T-20261207-01.md")
    brief = task[:-3] + ".brief.md"
    with open(task, "rb") as fh:
        crc, size = posix_cksum(fh.read())
    body = read_lines(brief)
    body = [("任务书指纹: cksum=%d size=%d" % (crc, size)) if ln.strip().startswith("任务书指纹") else ln
            for ln in body]
    with open(brief, "w", encoding="utf-8") as fh:
        fh.write("\n".join(body) + "\n")

    def apply_mutation(fx_dir, expr):
        """Run a selftest-cases mutation via the pure-Python fixture helper."""
        return subprocess.run([sys.executable, fixture_py, "--apply", fx_dir, expr],
                              capture_output=True, text=True)

    fails = 0
    with open(cases_path, encoding="utf-8-sig") as fh:
        rows = [ln.rstrip("\r\n").split("\t") for ln in fh.read().split("\n")]
    for row in rows:
        if not row or not row[0].strip() or row[0].strip().startswith("#"):
            continue
        row = row + [""] * (5 - len(row))
        name, args, want, needle, mutation = row[0], row[1], row[2], row[3], row[4]
        fx = os.path.join(base, name)
        if os.path.realpath(fx) != os.path.realpath(good):
            shutil.rmtree(fx, ignore_errors=True)
            shutil.copytree(good, fx)
        if mutation:
            mr = apply_mutation(fx, mutation)
            if mr.returncode != 0:
                print("✗ %s：改坏动作执行失败\n%s" % (name, mr.stderr))
                fails += 1
                continue
        argv = [sys.executable, os.path.abspath(__file__),
                "--project-root", fx, "--manifest", os.path.join(fx, ".iamdb", "collab-files.txt")]
        if args:
            argv += args.split()
        pr = subprocess.run(argv, capture_output=True, text=True)
        out = pr.stdout + pr.stderr
        ok = str(pr.returncode) == want
        if needle:
            if needle.startswith("!"):
                ok = ok and needle[1:] not in out
            else:
                ok = ok and needle in out
        if ok:
            print("✓ %s（退出码 %s）" % (name, pr.returncode))
        else:
            print("✗ %s：期望退出码 %s%s，实际 %s" % (name, want, (" 且输出含「%s」" % needle) if needle else "", pr.returncode))
            for ln in out.split("\n"):
                print("    | %s" % ln)
            fails += 1

    print("\n自测结论：%s" % ("全部通过（检查器未被改坏）" if fails == 0 else "失败 %d 项" % fails))
    return 0 if fails == 0 else 1


# ---------------------------------------------------------------- 入口

# Windows consoles may default to a legacy codepage (cp936/cp1252); the tools
# print Chinese, so force UTF-8 on both streams (no-op elsewhere).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

def main(argv):
    mode = "full"
    who = ""
    manifest = ""
    project_root = ""
    root_override = ""
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--whoami":
            if i + 1 >= len(argv):
                sys.stderr.write("✗ --whoami 需要执行者ID\n")
                return 2
            mode, who = "whoami", argv[i + 1]
            i += 2
        elif a == "--selftest":
            mode = "selftest"
            i += 1
        elif a == "--ids":
            mode = "ids"
            i += 1
        elif a in ("--manifest", "--project-root", "--root"):
            if i + 1 >= len(argv):
                sys.stderr.write("✗ %s 需要取值\n" % a)
                return 2
            if a == "--manifest":
                manifest = argv[i + 1]
            elif a == "--project-root":
                project_root = argv[i + 1]
            else:
                root_override = argv[i + 1]
            i += 2
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            sys.stderr.write("✗ 未知参数：%s\n" % a)
            return 2

    if mode == "selftest":
        return run_selftest()

    if not project_root:
        if shutil.which("git"):
            try:
                project_root = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                                              capture_output=True, text=True).stdout.strip()
            except OSError:
                project_root = ""
        if not project_root:
            sys.stderr.write("✗ 无法定位项目根（不在 git 仓库内）；请传 --project-root\n")
            return 2
    project_root = os.path.realpath(project_root)
    if not manifest:
        manifest = os.path.join(project_root, ".iamdb", "collab-files.txt")

    ck = Checker(project_root, manifest, root_override)
    if mode == "ids":
        return ck.run_ids()
    if mode == "whoami":
        return ck.run_whoami(who)
    return ck.run_full()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
