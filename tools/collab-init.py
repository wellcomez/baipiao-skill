#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""collab-init.py —— 协作协议冷启动（协议 v1.0.0，python3 标准库实现）

迁移期遗留的 v1 工具（v2 是 tools/collab.py）。**ID 命名一律以 ROLES.md § ID naming 为准**：
新项目请用名字型 ID（如 `GM-lead`、`dev-yihao`），不要再用 `coord-01` 这种纯编号。

纯 Python 实现，不依赖 sh / awk / sed —— Windows 可直接运行：
建协作根骨架 + 项目清单 + 授权首个派发者。只用 python3 标准库。

用法：
  python3 collab-init.py                       全默认（协作根 docs/collab，派发者 coord-01，授权人「用户」）
  python3 collab-init.py --coord coord-01 --authorizer 张三 --root docs/collab --workspace <仓库>/<分支>/<端口>
  可选：--project-root <路径>  --manifest <路径>

退出码：0 成功（骨架已建；首个任务书尚未写，检查器仍会红，这是协议要求）｜1 已存在拒绝覆盖｜2 用法或环境错误
"""

import datetime
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROTO_DIR = os.path.dirname(HERE)

USAGE = """用法：python3 collab-init.py [--root <协作根>] [--coord <派发者ID>] [--authorizer <授权人>]
                             [--workspace <仓库/分支/端口>] [--project-root <路径>] [--manifest <路径>]"""


def read_version():
    try:
        with open(os.path.join(PROTO_DIR, "VERSION"), encoding="utf-8-sig") as f:
            return f.read().strip()
    except OSError:
        return "unknown"


PROTO_VERSION = read_version()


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


def rel_cmd(project_root, script):
    p = os.path.join(PROTO_DIR, "tools", script)
    try:
        rel = os.path.relpath(p, project_root)
        if not rel.startswith(".."):
            p = rel
    except ValueError:
        pass
    return "python3 %s" % p.replace(os.sep, "/")


def main(argv):
    root = "docs/collab"
    coord = "coord-01"
    auth = "用户"
    ws = ""
    project_root = ""
    manifest = ""

    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            print(USAGE)
            return 0
        if a in ("--root", "--coord", "--authorizer", "--workspace", "--project-root", "--manifest"):
            if i + 1 >= len(argv):
                sys.stderr.write("✗ %s 需要取值\n" % a)
                return 2
            v = argv[i + 1]
            if a == "--root":
                root = v
            elif a == "--coord":
                coord = v
            elif a == "--authorizer":
                auth = v
            elif a == "--workspace":
                ws = v
            elif a == "--project-root":
                project_root = v
            else:
                manifest = v
            i += 2
            continue
        sys.stderr.write("✗ 未知参数：%s\n" % a)
        sys.stderr.write(USAGE + "\n")
        return 2

    if not coord:
        sys.stderr.write("✗ --coord 不能为空\n")
        return 2
    if not root:
        sys.stderr.write("✗ --root 不能为空\n")
        return 2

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

    abs_root = os.path.join(project_root, root) if not os.path.isabs(root) else root
    if os.path.isdir(abs_root) and os.listdir(abs_root):
        sys.stderr.write("✗ 协作根已存在且非空：%s\n" % abs_root)
        sys.stderr.write("  不想从头来就别重跑；要看现状用：python3 %s --ids\n"
                         % os.path.join(PROTO_DIR, "tools", "collab-check.py"))
        return 1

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

    now = datetime.datetime.now()
    date = now.strftime("%Y-%m-%d")
    stamp = now.strftime("%Y-%m-%dT%H:%M:%S")

    os.makedirs(os.path.dirname(manifest) or ".", exist_ok=True)
    os.makedirs(os.path.join(abs_root, "tasks"), exist_ok=True)

    if os.path.isfile(manifest):
        print("! 项目清单已存在，未覆盖：%s（请自行确认 COLLAB_ROOT=%s、PROTOCOL_VERSION=%s）"
              % (manifest, root, PROTO_VERSION))
    else:
        with open(os.path.join(PROTO_DIR, "templates", "collab-files.txt"), encoding="utf-8-sig") as f:
            tpl = f.read()
        tpl = re.sub(r"(?m)^COLLAB_ROOT:.*$", "COLLAB_ROOT: %s" % root, tpl)
        tpl = re.sub(r"(?m)^PROTOCOL_VERSION:.*$", "PROTOCOL_VERSION: %s" % PROTO_VERSION, tpl)
        with open(manifest, "w", encoding="utf-8", newline="\n") as f:
            f.write(tpl)
        print("✓ 项目清单：%s" % manifest)

    with open(manifest, encoding="utf-8-sig") as f:
        mtext = f.read()
    m = re.search(r"(?m)^SIGN_RE[ \t]*:[ \t]*(.*)$", mtext)
    sign_re = m.group(1).strip() if m else ""
    signs = manifest_signs(mtext)

    cmd = rel_cmd(project_root, "collab-check.py")
    dispatch_cmd = rel_cmd(project_root, "collab-dispatch.py")

    plan = """# 状态文件（协议 {ver}）

当前在做什么：冷启动骨架（尚无任务）

## 状态表

| 任务号 | 状态 | 执行者ID | 角色 | 验收者ID | 日期 | 署名 |
|---|---|---|---|---|---|---|

## 名册登记

角色=协调者｜ID={coord}｜任务=none｜任务书=-｜工作区={ws}｜前置=就绪｜收尾命令={cmd}｜署名={signs}｜在岗=进行中｜绑定=待填（工具·模型·会话）

## 变更记录

| 日期 | 内容 | 完成者 / 实施者 |
|---|---|---|
| {date} | 冷启动：{auth} 授权 {coord} 为首个派发者 | 完成者 / 实施者:{coord} |
""".format(ver=PROTO_VERSION, coord=coord, ws=ws, cmd=cmd, signs=signs, date=date, auth=auth)

    acceptance = """# 验收表

## 待追认清单

| 事项 | 裁决人 | 时间 | 依据 | 状态 |
|---|---|---|---|---|
| none | | | | |
"""

    dispatch = """# 派发账本（协议 {ver}）

当前派发者: {coord}｜授权人={auth}｜生效时间={stamp}

## 待派发队列

| 任务号 | 标题 | 拟定角色 | 拟定执行者ID | 前置依赖 | 备注 |
|---|---|---|---|---|---|
| none | | | | | |

## 依赖图

- none

## 派发记录

| 日期 | 任务号 | 执行者ID | 角色 | 验收者ID | 工作区 | 派发者 |
|---|---|---|---|---|---|---|

## 阻塞受理

| 日期 | 任务号 | 阻塞原因 | 处置（改派 / 拆分 / 取消 / 等待） | 处置人 |
|---|---|---|---|---|
| none | | | | |

## 派发者继任

| 日期 | 原派发者 | 新派发者 | 授权人 | 交接说明 |
|---|---|---|---|---|
| none | | | | |
""".format(ver=PROTO_VERSION, coord=coord, auth=auth, stamp=stamp)

    for name, body in (("plan.md", plan), ("acceptance.md", acceptance), ("dispatch.md", dispatch)):
        with open(os.path.join(abs_root, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
    open(os.path.join(abs_root, "status.log"), "w", encoding="utf-8").close()

    print("✓ 协作根骨架：%s（plan.md / acceptance.md / dispatch.md / status.log / tasks/）" % abs_root)
    print("✓ 首个派发者（主 Agent）：%s，授权人：%s" % (coord, auth))
    print("✓ 署名正则：%s" % sign_re)
    print("\n下一步（用 %s 的身份派发第一个任务）：" % coord)
    print('  1) 派发：%s --title "<一句话需求>"（任务书与四处登记自动生成）' % dispatch_cmd)
    print("  2) 执行者开工：%s --whoami <执行者ID>" % cmd)
    print("\n看当前身份与任务：%s --ids" % cmd)
    print("说明：协议要求「所有任务都必须落成任务书」，所以现在跑全量检查仍是红的 —— 派发第一个任务后才会转绿。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
