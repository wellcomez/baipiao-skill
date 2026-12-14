#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""collab-dispatch.py —— 一条命令完成派发（协议 v1.0.0，python3 标准库实现）

纯 Python 实现，不依赖 sh / awk / sed —— Windows 可直接运行。
用户侧只需要一句话需求；任务号、执行者ID、验收者ID、任务书格式、四处登记、
上报日志、派发后自检全部由本脚本兜住。

用法：
  python3 collab-dispatch.py --title "<一句话需求>"
  python3 collab-dispatch.py --title "<一句话需求>" --goal "<完成态>" --dev dev-xiaozhu --verify verify-zhang \\
      --allow <允许改的文件> --out-scope "<不做什么>" --redline "<红线>" \\
      --must-read <必读文件> --accept-cmd "<项目自己的验收命令>" --accept-form 机械型
  可选：--by <派发者ID>  --workspace <仓库/分支/端口>  --dep <任务号|none>  --due <ISO|none>
        --handover <文本>  --brief <背景说明>  --role <角色名>  --no-check
        --project-root <路径>  --manifest <路径>  --root <协作根>

退出码：0 派发成功且全量自检绿｜1 拒绝派发或自检红｜2 用法或环境错误
"""

import datetime
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROTO_DIR = os.path.dirname(HERE)

USAGE = """用法：python3 collab-dispatch.py --title "<一句话需求>" [选项]

必填：
  --title <文本>        任务标题（一句话）
可选（不填走默认，并在输出里标 ! 提示）：
  --goal <文本>         完成态（默认 = 标题）
  --role <角色名>       执行者角色（默认 开发者；取值见 ROLES.md）
  --dev <ID>            执行者ID（默认自动分配下一个空闲 dev-NN）
  --verify <ID>         验收者ID（默认自动分配下一个空闲 verify-NN；可填 user）
  --by <ID>             派发者ID（默认取 dispatch.md 的「当前派发者」；不一致则拒绝）
  --workspace <文本>    工作区（默认取派发者名册行的工作区）
  --dep <任务号|none>   前置依赖（默认 none）
  --due <ISO|none>      截止时间（默认 none）
  --allow <路径>        改动范围·允许改（可重复）
  --out-scope <文本>    改动范围·不在范围（可重复）
  --redline <文本>      红线（可重复；不填用角色卡默认禁止事项）
  --must-read <路径>    必读文件（可重复；不填用清单 MUST_READ）
  --accept-cmd <命令>   验收命令（不填占位 true，并标 ! 提示）
  --accept-form <形态>  机械型 | 清单型（给了 --accept-cmd 默认机械型，否则清单型）
  --handover <文本>     交接注意事项（默认 无）
  --brief <文本>        另写 tasks/<任务号>.brief.md 派发上下文（非判据）
  --deploy-env/--deploy-window/--rollback  角色=运维部署 时必填
  --no-check            派发后不跑全量自检
  --project-root <路径>  --manifest <路径>  --root <协作根>"""

ROLE_PREFIX = [
    ("协调者", "coord"), ("产品经理", "pm"), ("软件架构师", "arch"), ("UX", "ux"),
    ("开发者", "dev"), ("验证者", "verify"), ("评审者", "review"), ("运维部署", "ops"),
    ("打杂", "chore"), ("文档", "doc"), ("用户代表", "user"), ("客服", "cs"),
]


def role_prefix(role):
    for key, pfx in ROLE_PREFIX:
        if role.startswith(key):
            return pfx
    return ""


def manifest_signs(text):
    out = []
    for ln in text.splitlines():
        if not re.match(r"^SIGN[ \t]*:", ln):
            continue
        line = re.sub(r"^SIGN[ \t]*:[ \t]*", "", ln)
        if "#" not in line:
            continue
        f, r = line.split("#", 1)
        b = r.split("=", 1)[0] if "=" in r else r
        out.append("%s#%s" % (f, b))
    return ",".join(out)


def manifest_value(text, key):
    m = re.search(r"(?m)^%s[ \t]*:[ \t]*(.*)$" % re.escape(key), text)
    return m.group(1).strip() if m else ""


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


def rel_cmd(project_root, script):
    p = os.path.join(PROTO_DIR, "tools", script)
    try:
        rel = os.path.relpath(p, project_root)
        if not rel.startswith(".."):
            p = rel
    except ValueError:
        pass
    return "python3 %s" % p.replace(os.sep, "/")


def parse_roster(plan_path):
    rows = []
    sec = False
    with open(plan_path, encoding="utf-8-sig") as f:
        for ln in f:
            s = ln.strip()
            if s.startswith("#"):
                sec = "名册登记" in s.lstrip("#").strip()
                continue
            if not sec:
                continue
            line = s.replace("｜", "|")
            if not line.startswith("角色="):
                continue
            v = {}
            for part in line.split("|"):
                p = part.find("=")
                if p > 0:
                    v[part[:p].strip()] = part[p + 1:].strip()
            rows.append((v.get("ID", ""), v.get("角色", ""), v.get("工作区", "")))
    return rows


def task_header_ids(path):
    out = []
    seen = set()
    with open(path, encoding="utf-8-sig") as f:
        for ln in f:
            line = ln.rstrip("\n")
            i = line.find(":")
            j = line.find("：")
            if i == -1:
                i = j
            elif j != -1 and j < i:
                i = j
            if i <= 1:
                continue
            k = line[:i].strip()
            if k in ("执行者ID", "验收者ID") and k not in seen:
                seen.add(k)
                out.append(line[i + 1:].strip())
    return out


def find_insert_index(lines, key, pred):
    sec = False
    head = None
    last = None
    for idx, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith("#"):
            t = s.lstrip("#").strip()
            if key in t:
                sec = True
                head = idx
                last = None
            else:
                sec = False
            continue
        if sec and pred(ln):
            last = idx
    if head is None:
        return None
    return last if last is not None else head


def is_table(ln):
    return ln.strip().startswith("|")


def is_roster_row(ln):
    s = ln.strip()
    return s.startswith("角色=") or s.startswith("|")


def main(argv):
    title = goal = ""
    role = "开发者"
    dev = verify = by = ws = ""
    dep = "none"
    due = "none"
    accept_cmd = accept_form = handover = brief = ""
    deploy_env = deploy_window = rollback = ""
    project_root = manifest = root_override = ""
    run_check = True
    allow, outscope, redline, mustread = [], [], [], []

    single = {"--title": "title", "--goal": "goal", "--role": "role", "--dev": "dev",
              "--verify": "verify", "--by": "by", "--workspace": "ws", "--dep": "dep",
              "--due": "due", "--accept-cmd": "accept_cmd", "--accept-form": "accept_form",
              "--handover": "handover", "--brief": "brief", "--deploy-env": "deploy_env",
              "--deploy-window": "deploy_window", "--rollback": "rollback",
              "--project-root": "project_root", "--manifest": "manifest", "--root": "root_override"}
    multi = {"--allow": allow, "--out-scope": outscope, "--redline": redline, "--must-read": mustread}

    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            print(USAGE)
            return 0
        if a == "--no-check":
            run_check = False
            i += 1
            continue
        if a in single or a in multi:
            if i + 1 >= len(argv):
                sys.stderr.write("✗ %s 需要取值\n" % a)
                return 2
            v = argv[i + 1]
            if a in single:
                if a == "--title":
                    title = v
                elif a == "--goal":
                    goal = v
                elif a == "--role":
                    role = v
                elif a == "--dev":
                    dev = v
                elif a == "--verify":
                    verify = v
                elif a == "--by":
                    by = v
                elif a == "--workspace":
                    ws = v
                elif a == "--dep":
                    dep = v
                elif a == "--due":
                    due = v
                elif a == "--accept-cmd":
                    accept_cmd = v
                elif a == "--accept-form":
                    accept_form = v
                elif a == "--handover":
                    handover = v
                elif a == "--brief":
                    brief = v
                elif a == "--deploy-env":
                    deploy_env = v
                elif a == "--deploy-window":
                    deploy_window = v
                elif a == "--rollback":
                    rollback = v
                elif a == "--project-root":
                    project_root = v
                elif a == "--manifest":
                    manifest = v
                else:
                    root_override = v
            else:
                multi[a].append("- " + v)
            i += 2
            continue
        sys.stderr.write("✗ 未知参数：%s\n" % a)
        sys.stderr.write(USAGE + "\n")
        return 2

    if not title:
        sys.stderr.write("✗ 缺 --title（一句话需求）\n")
        sys.stderr.write(USAGE + "\n")
        return 2

    prefix = role_prefix(role)
    if not prefix:
        sys.stderr.write("✗ 角色「%s」不在 ROLES.md 里（可用：协调者/产品经理/软件架构师/UX 设计者/开发者/"
                         "验证者/评审者/运维部署/打杂/文档/用户代表/客服）\n" % role)
        return 1
    if role == "运维部署" and not (deploy_env and deploy_window and rollback):
        sys.stderr.write("✗ 角色=运维部署 必须给 --deploy-env / --deploy-window / --rollback（缺一即红）\n")
        return 1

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
    if not os.path.isfile(manifest):
        sys.stderr.write("✗ 项目清单不存在：%s\n  冷启动：python3 %s\n"
                         % (manifest, os.path.join(PROTO_DIR, "tools", "collab-init.py")))
        return 1

    with open(manifest, encoding="utf-8-sig") as f:
        mtext = f.read()
    mver = manifest_value(mtext, "PROTOCOL_VERSION")
    mroot = manifest_value(mtext, "COLLAB_ROOT")
    signs = manifest_signs(mtext)
    manifest_mustread = [m.group(1).strip() for m in
                         re.finditer(r"(?m)^MUST_READ[ \t]*:[ \t]*(.*)$", mtext)]

    cand = root_override or os.environ.get("COLLAB_ROOT") or mroot
    if not cand:
        sys.stderr.write("✗ 清单未声明 COLLAB_ROOT，也未传 --root\n")
        return 1
    abs_root = cand if os.path.isabs(cand) else os.path.join(project_root, cand)
    if not os.path.isdir(abs_root):
        sys.stderr.write("✗ 协作根不存在：%s\n  冷启动：python3 %s\n"
                         % (abs_root, os.path.join(PROTO_DIR, "tools", "collab-init.py")))
        return 1
    abs_root = os.path.realpath(abs_root)
    if abs_root.startswith(project_root + os.sep):
        rel_root = os.path.relpath(abs_root, project_root).replace(os.sep, "/")
    else:
        rel_root = abs_root.replace(os.sep, "/")

    plan = os.path.join(abs_root, "plan.md")
    dispatch = os.path.join(abs_root, "dispatch.md")
    statuslog = os.path.join(abs_root, "status.log")
    if not os.path.isfile(plan):
        sys.stderr.write("✗ 缺 %s（先跑 collab-init）\n" % plan)
        return 1
    if not os.path.isfile(dispatch):
        sys.stderr.write("✗ 缺 %s（先跑 collab-init）\n" % dispatch)
        return 1
    os.makedirs(os.path.join(abs_root, "tasks"), exist_ok=True)
    if not os.path.isfile(statuslog):
        open(statuslog, "w", encoding="utf-8").close()

    cmd = rel_cmd(project_root, "collab-check.py")

    with open(dispatch, encoding="utf-8-sig") as f:
        dtext = f.read()
    m = re.search(r"(?m)^当前派发者[：:][ \t]*(.*)$", dtext)
    cur = ""
    if m:
        cur = re.split(r"[｜|]", m.group(1))[0].strip()
    if not cur:
        sys.stderr.write("✗ dispatch.md 没有「当前派发者: <ID>」声明：需要用户先授权派发者\n")
        sys.stderr.write("  重新冷启动授权：python3 %s --coord <ID> --authorizer <名字>\n"
                         % os.path.join(PROTO_DIR, "tools", "collab-init.py"))
        return 1
    if not by:
        by = cur
    if by != cur:
        sys.stderr.write("✗ 派发者身份不符：当前派发者是 %s，你传了 --by %s（只有当前派发者能开派）\n" % (cur, by))
        return 1

    roster = parse_roster(plan)
    existing = set(r[0] for r in roster if r[0])
    tasks_dir = os.path.join(abs_root, "tasks")
    for name in sorted(os.listdir(tasks_dir)):
        if name.endswith(".md"):
            for v in task_header_ids(os.path.join(tasks_dir, name)):
                existing.add(v)

    def next_id(pfx):
        # ID naming (ROLES.md § ID naming): a name is required, never a bare number, so the
        # auto-allocated placeholder carries the word "auto" instead of `-01`.
        for n in range(1, 100):
            c = "%s-auto%02d" % (pfx, n)
            if c not in existing:
                return c
        return ""

    if not dev:
        dev = next_id(prefix)
        if not dev:
            sys.stderr.write("✗ 无法为角色「%s」分配空闲 ID（%s-auto01..99 已用完）\n" % (role, prefix))
            return 1
    if not verify:
        verify = next_id("verify")
        if not verify:
            sys.stderr.write("✗ 无法分配空闲验收者 ID（verify-auto01..99 已用完）\n")
            return 1
    if dev == verify:
        sys.stderr.write("✗ 执行者与验收者不能是同一个 ID（%s）：不得自验收\n" % dev)
        return 1

    def roster_field(rid, col):
        for r in roster:
            if r[0] == rid:
                return r[1] if col == 1 else r[2]
        return ""

    dev_role = roster_field(dev, 1)
    dev_ws = roster_field(dev, 2)
    ver_role = roster_field(verify, 1)

    if not ws:
        ws = roster_field(by, 2)
    if not ws:
        branch = "-"
        if shutil.which("git"):
            try:
                b = subprocess.run(["git", "-C", project_root, "branch", "--show-current"],
                                   capture_output=True, text=True).stdout.strip()
                branch = b or "-"
            except OSError:
                branch = "-"
        ws = "%s/%s/-" % (os.path.basename(project_root), branch)

    if dev_role and dev_role != role:
        sys.stderr.write("✗ %s 已在名册里，角色是「%s」，与本次任务角色「%s」冲突：换一个 ID，或先在 plan.md 改它的角色\n"
                         % (dev, dev_role, role))
        return 1
    if dev_ws and dev_ws != ws:
        sys.stderr.write("✗ %s 已在名册里，工作区是「%s」，与本次任务工作区「%s」冲突：加 --workspace 对齐，或换一个 ID\n"
                         % (dev, dev_ws, ws))
        return 1

    now = datetime.datetime.now()
    date = now.strftime("%Y-%m-%d")
    stamp = now.strftime("%Y%m%d")
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%S")

    with open(plan, encoding="utf-8-sig") as f:
        plan_text = f.read()
    haystack = "\n".join(sorted(os.listdir(tasks_dir))) + "\n" + plan_text + "\n" + dtext
    nums = [int(x) for x in re.findall(r"T-%s-(\d+)" % stamp, haystack)]
    maxn = max(nums) if nums else 0
    tnum = "T-%s-%02d" % (stamp, maxn + 1)
    tbook = os.path.join(tasks_dir, tnum + ".md")
    tbook_rel = "%s/tasks/%s.md" % (rel_root, tnum)
    if os.path.exists(tbook):
        sys.stderr.write("✗ 任务书已存在：%s\n" % tbook)
        return 1

    title_safe = title.replace("|", "｜").replace("\n", " ")
    if not goal:
        goal = title
    allow_txt = "\n".join(allow) if allow else "- 待补（派发者未给 --allow）"
    outscope_txt = "\n".join(outscope) if outscope else "- 待补（派发者未给 --out-scope）"
    redline_txt = "\n".join(redline) if redline else (
        "- 不得改任务书头信息的 ID / 角色 / 前置依赖 / 验收者ID；不得自验收；"
        "不得改检查器与 .iamdb/collab-files.txt；不得自行扩范围")
    if mustread:
        mustread_txt = "\n".join(mustread)
    elif manifest_mustread:
        mustread_txt = "\n".join("- " + p for p in manifest_mustread)
    else:
        mustread_txt = "- AGENTS.md"
    if not accept_cmd:
        accept_cmd = "true"
    if not accept_form:
        accept_form = "清单型" if accept_cmd == "true" else "机械型"
    if not handover:
        handover = "无"

    body = []
    body.append("任务号:     %s" % tnum)
    body.append("标题:       %s" % title_safe)
    body.append("执行者ID:   %s" % dev)
    body.append("角色:       %s" % role)
    body.append("验收者ID:   %s" % verify)
    body.append("工作区:     %s" % ws)
    body.append("前置依赖:   %s" % dep)
    body.append("截止时间:   %s" % due)
    body.append("状态:       已派发")
    body.append("协议版本:   %s" % mver)
    body.append("署名要求:   完成者 / 实施者:%s（落点：见 .iamdb/collab-files.txt 的 SIGN 声明）" % dev)
    if role == "运维部署":
        body.append("发布环境:   %s" % deploy_env)
        body.append("发布窗口:   %s" % deploy_window)
        body.append("回滚方式:   %s" % rollback)
    body.append("")
    body.append("## 目标")
    body.append("")
    body.append(goal)
    body.append("")
    body.append("## 改动范围")
    body.append("")
    body.append("允许改：")
    body.append(allow_txt)
    body.append("")
    body.append("不在范围：")
    body.append(outscope_txt)
    body.append("")
    body.append("## 红线")
    body.append("")
    body.append(redline_txt)
    body.append("")
    body.append("## 必读文件")
    body.append("")
    body.append(mustread_txt)
    body.append("")
    body.append("## 验收命令")
    body.append("")
    body.append("```")
    body.append(accept_cmd)
    body.append("```")
    body.append("")
    body.append("## 验收形态")
    body.append("")
    body.append(accept_form)
    if accept_form == "清单型":
        body.append("")
        body.append("检查项（验收者逐条勾选并署名，不得写无据结论）：")
        body.append("")
        body.append("- [ ] 待补（派发者未给检查项）")
    else:
        body.append("")
        body.append("通过判据：上面的验收命令退出码 0。")
    body.append("")
    body.append("## 交接注意事项")
    body.append("")
    body.append(handover)
    with open(tbook, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(body) + "\n")

    state_row = "| %s | 已派发 | %s | %s | %s | %s |  |" % (tnum, dev, role, verify, date)
    chg_row = "| %s | 派发 %s 给 %s（角色 %s，验收者 %s）：%s | 完成者 / 实施者:%s |" % (
        date, tnum, dev, role, verify, title_safe, by)
    roster_dev = ""
    if not dev_role:
        roster_dev = ("角色=%s｜ID=%s｜任务=%s｜任务书=%s｜工作区=%s｜前置=就绪｜收尾命令=%s｜署名=%s｜"
                      "在岗=待命｜绑定=待填（工具·模型·会话）"
                      % (role, dev, tnum, tbook_rel, ws, cmd, signs))
    roster_ver = ""
    if verify != "user" and not ver_role:
        roster_ver = ("角色=验证者｜ID=%s｜任务=%s｜任务书=%s｜工作区=%s｜前置=就绪｜收尾命令=%s｜署名=%s｜"
                      "在岗=待命｜绑定=待填（工具·模型·会话）"
                      % (verify, tnum, tbook_rel, ws, cmd, signs))

    lines = plan_text.splitlines()
    s_ins = find_insert_index(lines, "状态表", is_table)
    r_ins = find_insert_index(lines, "名册登记", is_roster_row)
    c_ins = find_insert_index(lines, "变更记录", is_table)
    if s_ins is None or r_ins is None or c_ins is None:
        sys.stderr.write("✗ plan.md 缺「状态表 / 名册登记 / 变更记录」小节，无法登记\n")
        return 1
    inserts = {s_ins: [state_row], r_ins: [x for x in (roster_dev, roster_ver) if x], c_ins: [chg_row]}
    out = []
    for idx, ln in enumerate(lines):
        out.append(ln)
        if idx in inserts:
            out.extend(inserts[idx])
    with open(plan, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")

    drow = "| %s | %s | %s | %s | %s | %s | %s |" % (date, tnum, dev, role, verify, ws, by)
    dlines = dtext.splitlines()
    d_ins = find_insert_index(dlines, "派发记录", is_table)
    if d_ins is None:
        sys.stderr.write("✗ dispatch.md 缺「派发记录」小节，无法登记\n")
        return 1
    dout = []
    for idx, ln in enumerate(dlines):
        dout.append(ln)
        if idx == d_ins:
            dout.append(drow)
    with open(dispatch, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(dout) + "\n")

    with open(statuslog, "a", encoding="utf-8", newline="\n") as f:
        f.write("%s | %s | %s | 已派发 | 派发：%s | -\n" % (now_iso, dev, tnum, title_safe))

    if brief:
        with open(tbook, "rb") as f:
            crc, size = posix_cksum(f.read())
        with open(os.path.join(tasks_dir, tnum + ".brief.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("任务号:     %s\n任务书:     %s\n任务书指纹: cksum=%d size=%d\n撰写者:     %s\n\n"
                    "## 为什么做这件事\n\n%s\n" % (tnum, tbook_rel, crc, size, by, brief))

    print("== 派发完成 ==")
    print("任务号：%s" % tnum)
    print("派发者：%s（dispatch.md 声明的当前派发者）" % by)
    print("执行者：%s（角色 %s）" % (dev, role))
    print("验收者：%s" % verify)
    print("工作区：%s" % ws)
    print("✓ 任务书：%s" % tbook_rel)
    print("✓ plan.md：状态表 +1 行（已派发）、名册登记 %s%s、变更记录 +1 行（完成者 / 实施者:%s）"
          % ("+%s " % dev if roster_dev else "（%s 已在册，未新增）" % dev,
             "+%s" % verify if roster_ver else "（%s 无需新增）" % verify, by))
    print("✓ dispatch.md：派发记录 +1 行")
    print("✓ status.log：上报一行（阶段 已派发）")
    if brief:
        print("✓ 派发上下文：%s/tasks/%s.brief.md（非判据）" % (rel_root, tnum))

    print("\n占位提示（派发者应补齐后重新派发或直接改任务书）：")
    if not allow:
        print("  ! 改动范围·允许改 未给（--allow）")
    if not outscope:
        print("  ! 改动范围·不在范围 未给（--out-scope）")
    if not redline:
        print("  ! 红线 用了角色卡默认禁止事项（--redline 可覆盖）")
    if accept_cmd == "true":
        print("  ! 验收命令是占位 true（--accept-cmd 给真实命令）")
    if accept_form == "清单型":
        print("  ! 验收形态清单型的检查项是占位（派发者需在任务书里补可核对项）")

    print("\n下一步：")
    print("  执行者开工：%s --whoami %s" % (cmd, dev))
    print("  看全局：%s --ids" % cmd)

    if run_check:
        print("\n== 派发后全量自检 ==")
        sys.stdout.flush()
        args = [sys.executable, os.path.join(PROTO_DIR, "tools", "collab-check.py"),
                "--project-root", project_root, "--manifest", manifest]
        if root_override:
            args += ["--root", root_override]
        return subprocess.run(args).returncode
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
