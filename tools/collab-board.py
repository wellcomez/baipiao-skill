#!/usr/bin/env python3
"""Read-only derived status board — pure Python, no awk/sh/sed dependencies.

Reads only the collaboration root files; writes no ledger data and never takes
part in acceptance. Emits HTML to stdout, --out <file>, or serves it read-only
on 127.0.0.1 via --serve <port>. No awk/sh/sed required — runs on Windows.

Usage:
  python3 tools/collab-board.py
  python3 tools/collab-board.py --out <file>
  python3 tools/collab-board.py --serve <port>
  optional: --project-root <path>  --manifest <path>
"""

from __future__ import annotations

import argparse
import html
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


PROTO_DIR = Path(__file__).resolve().parent.parent

STATUS_ORDER = ["待派发", "已派发", "进行中", "待验收", "已完成", "阻塞", "已取消"]


def read_lines(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return []
    return [ln.rstrip("\r") for ln in text.split("\n")]


def hlevel(line: str) -> int:
    s = line.lstrip()
    n = 0
    for ch in s:
        if ch == "#":
            n += 1
        else:
            break
    return n


def htext(line: str) -> str:
    return re.sub(r"^#+\s*", "", line.strip())


def table_cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r"[-: ]+", c) for c in cells)


def section_table(lines: list[str], key: str):
    inb = False
    header: list[str] | None = None
    rows: list[list[str]] = []
    for ln in lines:
        if hlevel(ln) > 0:
            if inb:
                break  # reached the next section; stop collecting
            inb = key in htext(ln)
            continue
        if not inb or not ln.strip().startswith("|"):
            continue
        cells = table_cells(ln)
        if is_separator(cells):
            continue
        if header is None:
            header = cells
            continue
        rows.append(cells)
    return header or None, rows


def cell(cells: list[str], header: list[str] | None, name: str) -> str:
    if not header or name not in header:
        return ""
    idx = header.index(name)
    return cells[idx] if idx < len(cells) else ""


def section_lines(lines: list[str], key: str) -> list[str]:
    inb = False
    out: list[str] = []
    for ln in lines:
        if hlevel(ln) > 0:
            inb = key in htext(ln)
            continue
        if inb:
            out.append(ln)
    return out


def parse_manifest(path: Path) -> dict:
    out = {"version": "", "root": ""}
    for ln in read_lines(path):
        s = ln.strip()
        if not s or s.startswith("#") or ":" not in s:
            continue
        k, v = s.split(":", 1)
        k, v = k.strip(), v.strip()
        if k == "PROTOCOL_VERSION":
            out["version"] = v
        elif k == "COLLAB_ROOT":
            out["root"] = v
    return out


def resolve_root(project_root: Path, manifest_root: str) -> Path:
    if manifest_root:
        cand = manifest_root
    else:
        gd = ""
        if os.name != "nt":
            try:
                gd = subprocess.run(["git", "-C", str(project_root), "rev-parse", "--git-common-dir"],
                                    capture_output=True, text=True).stdout.strip()
            except OSError:
                gd = ""
        if not gd:
            gd = str(project_root / ".git")
        cand = str(Path(gd) / "collab")
    p = Path(cand)
    return (p if p.is_absolute() else project_root / p).resolve()


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def collect(project_root: Path, root: Path) -> dict:
    plan = root / "plan.md"
    accept = root / "acceptance.md"
    statuslog = root / "status.log"
    plan_lines = read_lines(plan)

    # status table
    hdr, rows = section_table(plan_lines, "状态表")
    states = []
    for r in rows:
        states.append({
            "任务号": cell(r, hdr, "任务号"), "状态": cell(r, hdr, "状态"),
            "执行者ID": cell(r, hdr, "执行者ID"), "角色": cell(r, hdr, "角色"),
            "验收者ID": cell(r, hdr, "验收者ID"), "日期": cell(r, hdr, "日期"),
            "署名": cell(r, hdr, "署名"),
        })

    # roster
    roster = []
    inb = False
    for ln in plan_lines:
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
        roster.append(vals)

    # tasks (headers)
    tasks = []
    for p in sorted((root / "tasks").glob("*.md")):
        if p.name.endswith(".brief.md"):
            continue
        vals = {}
        for ln in read_lines(p):
            s = ln.strip()
            m = re.split(r"[:：]", s, maxsplit=1)
            if len(m) == 2 and m[0] in ("任务号", "标题", "执行者ID", "角色", "验收者ID", "前置依赖", "截止时间"):
                k = m[0].strip()
                if k not in vals:
                    vals[k] = m[1].strip()
        tasks.append(vals)

    # acceptance "待追认"
    ahdr, arows = section_table(read_lines(accept), "待追认")
    acc = []
    for r in arows:
        acc.append({"事项": cell(r, ahdr, "事项"), "裁决人": cell(r, ahdr, "裁决人"),
                    "时间": cell(r, ahdr, "时间"), "依据": cell(r, ahdr, "依据"),
                    "状态": cell(r, ahdr, "状态")})

    # status.log last 30 non-empty lines
    log = []
    for ln in read_lines(statuslog)[-30:]:
        if not ln.strip():
            continue
        parts = [c.strip() for c in ln.split("|")]
        parts += [""] * (6 - len(parts))
        log.append(parts[:6])

    # dispatcher declaration
    dispatcher = ""
    for ln in read_lines(root / "dispatch.md"):
        m = re.match(r"^当前派发者[：:]\s*(.+)$", ln.strip())
        if m and m.group(1).strip():
            dispatcher = m.group(1).strip()
            break
    if not dispatcher:
        dhdr, drows = section_table(read_lines(root / "dispatch.md"), "派发记录")
        if dhdr and "派发者" in dhdr and drows:
            idx = dhdr.index("派发者")
            last = drows[-1]
            if idx < len(last) and last[idx] not in ("", "none"):
                dispatcher = last[idx]

    return {"states": states, "roster": roster, "tasks": tasks, "acc": acc,
            "log": log, "dispatcher": dispatcher, "root": root}


def cls(st: str) -> str:
    return {"已完成": "done", "待验收": "review", "进行中": "run", "阻塞": "block",
            "已取消": "cancel"}.get(st, "idle")


def render(data: dict, proto_ver: str, manifest_ver: str, now: str) -> str:
    title_by_num = {t.get("任务号"): t.get("标题", "") for t in data["tasks"]}
    counts = {s: 0 for s in STATUS_ORDER}
    for st in data["states"]:
        if st["状态"] in counts:
            counts[st["状态"]] += 1

    out = []
    a = out.append
    a("<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">")
    a("<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">")
    a("<title>协作看板</title><style>")
    a("body{margin:0;padding:24px;font:14px/1.6 -apple-system,BlinkMacSystemFont,\"Segoe UI\",sans-serif;background:#0f1115;color:#e6e8ee}")
    a("h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:28px 0 8px;color:#9aa4b2}")
    a(".meta{color:#7c8696;font-size:12px;margin-bottom:8px}")
    a("table{width:100%;border-collapse:collapse;margin:0 0 8px;background:#161a21;border-radius:8px;overflow:hidden}")
    a("th,td{padding:8px 10px;text-align:left;border-bottom:1px solid #232833;vertical-align:top}")
    a("th{background:#1c212b;color:#9aa4b2;font-weight:600;font-size:12px}")
    a("tr:last-child td{border-bottom:none}")
    a(".pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px}")
    a(".done{background:#123524;color:#5fe0a0}.review{background:#12304a;color:#7cc4ff}.run{background:#3a2e10;color:#f2c14e}")
    a(".block{background:#3d1418;color:#ff8080}.cancel{background:#262a33;color:#8b93a1}.idle{background:#262a33;color:#b8c0cc}")
    a(".cards{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}")
    a(".card{background:#161a21;border:1px solid #232833;border-radius:8px;padding:8px 14px;min-width:86px}")
    a(".card b{display:block;font-size:20px}")
    a(".foot{margin-top:28px;color:#6b7484;font-size:12px}")
    a("code{background:#1c212b;padding:1px 5px;border-radius:4px}")
    a("</style></head><body>")
    a("<h1>协作看板</h1>")
    a("<div class=\"meta\">协议 v%s ｜ 清单声明版本 %s ｜ 协作根 <code>%s</code> ｜ 生成于 %s ｜ 当前派发者 %s</div>" %
      (esc(proto_ver), esc(manifest_ver), esc(data["root"]), esc(now), esc(data["dispatcher"] or "（未授权）")))

    a("<div class=\"cards\">")
    for s in STATUS_ORDER:
        a("<div class=\"card\"><b>%d</b>%s</div>" % (counts[s], esc(s)))
    a("<div class=\"card\"><b>%d</b>任务书</div>" % len(data["tasks"]))
    a("</div>")

    a("<h2>状态表</h2>")
    if not data["states"]:
        a("<div class=\"meta\">状态表为空</div>")
    else:
        a("<table><tr><th>任务号</th><th>标题</th><th>状态</th><th>执行者ID</th><th>角色</th><th>验收者ID</th><th>日期</th><th>署名</th></tr>")
        for st in data["states"]:
            a("<tr><td>%s</td><td>%s</td><td><span class=\"pill %s\">%s</span></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                esc(st["任务号"]), esc(title_by_num.get(st["任务号"], "")), cls(st["状态"]), esc(st["状态"]),
                esc(st["执行者ID"]), esc(st["角色"]), esc(st["验收者ID"]), esc(st["日期"]), esc(st["署名"])))
        a("</table>")

    a("<h2>名册登记</h2>")
    if not data["roster"]:
        a("<div class=\"meta\">名册为空</div>")
    else:
        a("<table><tr><th>ID</th><th>角色</th><th>任务</th><th>工作区</th><th>在岗</th><th>绑定</th></tr>")
        for r in data["roster"]:
            a("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                esc(r.get("ID", "")), esc(r.get("角色", "")), esc(r.get("任务", "")),
                esc(r.get("工作区", "")), esc(r.get("在岗", "")), esc(r.get("绑定", ""))))
        a("</table>")

    a("<h2>任务书</h2>")
    if not data["tasks"]:
        a("<div class=\"meta\">没有任务书</div>")
    else:
        a("<table><tr><th>任务号</th><th>标题</th><th>前置依赖</th><th>截止时间</th></tr>")
        for t in data["tasks"]:
            a("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                esc(t.get("任务号", "")), esc(t.get("标题", "")),
                esc(t.get("前置依赖", "")), esc(t.get("截止时间", ""))))
        a("</table>")

    a("<h2>待追认清单</h2>")
    if not data["acc"]:
        a("<div class=\"meta\">无待追认事项</div>")
    else:
        a("<table><tr><th>事项</th><th>裁决人</th><th>时间</th><th>依据</th><th>状态</th></tr>")
        for x in data["acc"]:
            a("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                esc(x["事项"]), esc(x["裁决人"]), esc(x["时间"]), esc(x["依据"]), esc(x["状态"])))
        a("</table>")

    a("<h2>最近上报（status.log 末 30 行）</h2>")
    if not data["log"]:
        a("<div class=\"meta\">无上报记录</div>")
    else:
        a("<table><tr><th>时间</th><th>ID</th><th>任务号</th><th>阶段</th><th>进度 / 说明</th><th>阻塞原因</th></tr>")
        for parts in reversed(data["log"]):
            a("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" %
              tuple(esc(p) for p in parts))
        a("</table>")

    a("<div class=\"foot\">只读派生产物：不写任何文件、不入库、不参与完成判定；判定以 <code>collab-check.py</code> 为准。</div>")
    a("</body></html>")
    return "\n".join(out) + "\n"


# Windows consoles may default to a legacy codepage (cp936/cp1252); the tools
# print Chinese, so force UTF-8 on both streams (no-op elsewhere).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Read-only collaboration status board (pure Python).")
    ap.add_argument("--out", help="write HTML to file (must not be inside the collab root)")
    ap.add_argument("--serve", metavar="PORT", help="serve read-only on 127.0.0.1:<port>")
    ap.add_argument("--project-root", default=os.getcwd())
    ap.add_argument("--manifest")
    args = ap.parse_args(argv)

    project_root = Path(args.project_root).expanduser().resolve()
    manifest = Path(args.manifest).resolve() if args.manifest else project_root / ".iamdb" / "collab-files.txt"
    if not manifest.is_file():
        print("✗ 清单不存在：%s" % manifest, file=sys.stderr)
        return 2
    m = parse_manifest(manifest)
    root = resolve_root(project_root, m["root"])
    if not root.is_dir():
        print("✗ 协作根不存在：%s" % root, file=sys.stderr)
        return 2

    try:
        proto_ver = (PROTO_DIR / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        proto_ver = "unknown"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    page = render(collect(project_root, root), proto_ver, m["version"], now)

    if args.serve:
        try:
            port = int(args.serve)
        except ValueError:
            print("✗ --serve 需要端口数字", file=sys.stderr)
            return 2
        with tempfile.TemporaryDirectory(prefix="collab-board-") as td:
            Path(td, "index.html").write_text(page, encoding="utf-8")
            handler = lambda *a, **kw: SimpleHTTPRequestHandler(*a, directory=td, **kw)
            srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
            print("看板已生成，只读本地服务：http://127.0.0.1:%d/ （Ctrl+C 结束）" % port)
            try:
                srv.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                srv.server_close()
        return 0

    if args.out:
        out = Path(args.out).expanduser().resolve()
        try:
            out.relative_to(root.resolve())
        except ValueError:
            pass
        else:
            print("✗ 看板是派生产物，不得写进协作根：%s" % out, file=sys.stderr)
            return 2
        out.write_text(page, encoding="utf-8")
        print("已写入 %s" % out)
        return 0

    sys.stdout.write(page)
    return 0


if __name__ == "__main__":
    sys.exit(main())
