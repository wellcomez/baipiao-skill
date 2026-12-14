#!/usr/bin/env python3
"""Build the all-green selftest fixture for the checker — pure Python, no sh/awk/sed.

Builds the all-green checker fixture purely with the standard library, and
interprets the fixed sed/printf/mkdir mutation subset in selftest-cases.tsv
(column 5) in Python. Nothing here shells out, so the whole checker selftest
runs on Windows without sh/awk/sed.

Usage:
  python3 tools/collab-fixture.py <target-dir>
  python3 tools/collab-fixture.py --apply <fx-dir> <mutation>
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

VERSION = "1.0.0"

MANIFEST = """PROTOCOL_VERSION: 1.0.0
COLLAB_ROOT: docs/collab
FILE: plan.md
FILE: acceptance.md
FILE: dispatch.md
FILE: status.log
FILE: tasks/*.md
NONJUDGE: tasks/*.brief.md
SIGN: plan.md#状态表=rows-done
SIGN: plan.md#变更记录=rows-all
SIGN: acceptance.md#*=blocks-h3
SIGN_RE: 完成者 */ *实施者: *[A-Za-z0-9_.-]+
MUST_READ: AGENTS.md
MUST_READ: .iamdb/collab-files.txt
MAX_LINES: 2000
"""

PLAN = """# 状态文件（fixture）

当前在做什么：fixture 自测

## 状态表

| 任务号 | 状态 | 执行者ID | 角色 | 验收者ID | 日期 | 署名 |
|---|---|---|---|---|---|---|
| T-20261207-01 | 已完成 | dev-yihao | 开发者 | verify-zhang | 2026-12-07 | 完成者 / 实施者:verify-zhang |
| T-20261207-02 | 进行中 | dev-xiaozhu | 开发者 | verify-zhang | 2026-12-07 |  |

## 名册登记

角色=开发者｜ID=dev-yihao｜任务=T-20261207-01｜任务书=docs/collab/tasks/T-20261207-01.md｜工作区=fx/main/5248｜前置=就绪｜收尾命令=python3 tools/collab-check.py｜署名=plan.md#状态表,plan.md#变更记录,acceptance.md#*｜在岗=已收工｜绑定=cli/model/s1
角色=开发者｜ID=dev-xiaozhu｜任务=T-20261207-02｜任务书=docs/collab/tasks/T-20261207-02.md｜工作区=fx/main/5248｜前置=就绪｜收尾命令=python3 tools/collab-check.py｜署名=plan.md#状态表,plan.md#变更记录,acceptance.md#*｜在岗=进行中｜绑定=cli/model/s2
角色=验证者｜ID=verify-zhang｜任务=T-20261207-01｜任务书=docs/collab/tasks/T-20261207-01.md｜工作区=fx/main/5248｜前置=就绪｜收尾命令=python3 tools/collab-check.py｜署名=acceptance.md#*｜在岗=已收工｜绑定=cli/model/s3

## 变更记录

| 日期 | 内容 | 完成者 / 实施者 |
|---|---|---|
| 2026-12-07 | T-20261207-01 状态 进行中 → 待验收 | 完成者 / 实施者:dev-yihao |
| 2026-12-07 | T-20261207-01 验收通过，状态 待验收 → 已完成 | 完成者 / 实施者:verify-zhang |
"""

ACCEPTANCE = """# 验收表（fixture）

## 待追认清单

| 事项 | 裁决人 | 时间 | 依据 | 状态 |
|---|---|---|---|---|
| none | | | | |

### T-20261207-01 fixture 任务

- 验收形态：机械型
- 结论：通过
- 证据：`docs/collab/status.log` + 摘要（生成命令：`python3 tools/collab-check.py`）

完成者 / 实施者:verify-zhang
"""

DISPATCH = """# 派发账本（fixture）

## 派发记录

| 日期 | 任务号 | 执行者ID | 角色 | 验收者ID | 工作区 | 派发者 |
|---|---|---|---|---|---|---|
| 2026-12-07 | T-20261207-01 | dev-yihao | 开发者 | verify-zhang | fx/main/5248 | coord-01 |
| 2026-12-07 | T-20261207-02 | dev-xiaozhu | 开发者 | verify-zhang | fx/main/5248 | coord-01 |
"""

STATUS_LOG = """2026-12-07T10:00:00 | dev-yihao | T-20261207-01 | 进行中 | 开发完成 | -
2026-12-07T11:00:00 | dev-xiaozhu | T-20261207-02 | 进行中 | 开工 | -
"""

TASK_01 = """任务号:     T-20261207-01
标题:       fixture 任务一
执行者ID:   dev-yihao
角色:       开发者
验收者ID:   verify-zhang
工作区:     fx/main/5248
前置依赖:   none
截止时间:   none
状态:       已完成
协议版本:   1.0.0
署名要求:   完成者 / 实施者:dev-yihao（落点：见 .iamdb/collab-files.txt 的 SIGN 声明）

## 目标

fixture

## 红线

- 不得改 fixture 之外的文件

## 必读文件

- AGENTS.md

## 验收命令

```
true
```

## 验收形态

机械型
"""

TASK_02 = TASK_01.replace("T-20261207-01", "T-20261207-02").replace("任务一", "任务二") \
    .replace("执行者ID:   dev-yihao", "执行者ID:   dev-xiaozhu") \
    .replace("状态:       已完成", "状态:       进行中") \
    .replace("前置依赖:   none", "前置依赖:   T-20261207-01") \
    .replace("实施者:dev-yihao", "实施者:dev-xiaozhu")


def build(fx: Path) -> None:
    root = fx / "docs" / "collab"
    (fx / ".iamdb").mkdir(parents=True, exist_ok=True)
    (root / "tasks").mkdir(parents=True, exist_ok=True)
    files = {
        fx / "AGENTS.md": "# fixture AGENTS.md\n",
        fx / ".iamdb" / "collab-files.txt": MANIFEST,
        root / "plan.md": PLAN,
        root / "acceptance.md": ACCEPTANCE,
        root / "dispatch.md": DISPATCH,
        root / "status.log": STATUS_LOG,
        root / "tasks" / "T-20261207-01.md": TASK_01,
        root / "tasks" / "T-20261207-02.md": TASK_02,
    }
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    # Fingerprint of task 01, matching the shell fixture's `cksum` output.
    # BRIEF_FP env var can override the computed fingerprint.
    fp = os.environ.get("BRIEF_FP")
    if not fp:
        crc, size = posix_cksum(TASK_01.encode("utf-8"))
        fp = "cksum=%d size=%d" % (crc, size)
    brief = ("任务号:     T-20261207-01\n"
             "任务书:     docs/collab/tasks/T-20261207-01.md\n"
             "任务书指纹: %s\n"
             "撰写者:     coord-01\n\n"
             "## 为什么做这件事\n\n"
             "fixture 背景说明。\n" % fp)
    (root / "tasks" / "T-20261207-01.brief.md").write_text(brief, encoding="utf-8", newline="\n")


def posix_cksum(data: bytes) -> tuple[int, int]:
    """POSIX cksum — byte-for-byte identical to collab-check.py's implementation."""
    mask, poly, crc = 0xFFFFFFFF, 0x04C11DB7, 0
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


# ---- mutation interpreter -------------------------------------------------
# selftest-cases.tsv column 5 holds a shell snippet in the fixed subset:
#   sed -i 's/OLD/NEW/' FILE         -> substitute (literal, all occurrences)
#   sed -i '/PATTERN/d' FILE         -> delete lines matching regex
#   printf '%s\n' 'TEXT' >> FILE     -> append line
#   mkdir -p DIR && printf 'TEXT' > FILE  -> write a file (create parent dirs)
# Everything is resolved under $FX. No shell is involved.

def _split_cmds(expr: str) -> list[str]:
    parts, cur, quote, esc = [], "", None, False
    for ch in expr:
        if esc:
            cur += ch
            esc = False
            continue
        if ch == "\\":
            cur += ch
            esc = True
            continue
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            cur += ch
            quote = ch
            continue
        if ch in (";", "&"):
            if cur.strip():
                parts.append(cur.strip())
            cur = ""
            continue
        cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def _unquote(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        return s[1:-1]
    return s


def _resolve(fx: Path, token: str) -> Path:
    """Resolve a mutation path token like "$FX/docs/collab/plan.md" or '"$FX/..."'."""
    token = token.strip()
    # Strip surrounding double quotes first, then the $FX prefix.
    token = _unquote(token) if token.startswith('"') else token
    if token == "$FX" or token == "":
        return fx
    if token.startswith("$FX/"):
        token = token[len("$FX/"):]
    return fx / token


def apply_mutation(fx: Path, expr: str) -> None:
    """Apply a shell-style mutation snippet from selftest-cases.tsv, in Python."""
    for cmd in _split_cmds(expr):
        cmd = cmd.strip()
        if not cmd or cmd == "true":
            continue
        # mkdir -p "$FX/other" (may be joined with && printf ... > file)
        m = re.match(r"^mkdir\s+-p\s+(\S+)$", cmd)
        if m:
            _resolve(fx, m.group(1)).mkdir(parents=True, exist_ok=True)
            continue
        # printf '%s\n' 'TEXT' >> "$FX/file"   (append)
        # printf 'TEXT\n'   > "$FX/file"        (write)
        m = re.match(r"^printf\s+(.+?)\s*(>>|>)\s*(\S+)$", cmd)
        if m:
            fmt, op, dest_tok = m.group(1), m.group(2), m.group(3)
            # Take the last single-quoted segment as the text (skip '%s\n').
            quoted = re.findall(r"'((?:[^'\\]|\\.)*)'", fmt)
            text = quoted[-1] if quoted else fmt.strip()
            text = text.replace("\\n", "\n")
            dest = _resolve(fx, dest_tok)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if op == ">>":
                with dest.open("a", encoding="utf-8", newline="\n") as fh:
                    fh.write(text if text.endswith("\n") else text + "\n")
            else:
                dest.write_text(text, encoding="utf-8", newline="\n")
            continue
        # sed -i 's/OLD/NEW/' "$FX/file"   (regex, first match per line, like sed)
        m = re.match(r"^sed\s+-i\s+'(s/.*/.*/)'\s+(\S+)$", cmd)
        if m:
            body, dest = m.group(1), _resolve(fx, m.group(2))
            # split s/OLD/NEW/ on unescaped '/'
            parts, cur, esc = [], "", False
            for ch in body[2:]:  # drop leading 's/'
                if esc:
                    cur += ch; esc = False; continue
                if ch == "\\":
                    cur += ch; esc = True; continue
                if ch == "/":
                    parts.append(cur); cur = ""; continue
                cur += ch
            if cur or parts:
                parts.append(cur)
            pattern, new = _sed_pattern(parts[0]), (parts[1] if len(parts) > 1 else "")
            lines = dest.read_text(encoding="utf-8").splitlines(True)
            out = []
            for ln in lines:
                text = ln.rstrip("\r\n")
                replaced = re.sub(pattern, lambda mo: new.replace("\\1", mo.group(1) if mo.groups() else ""),
                                  text, count=1)
                out.append(replaced + ("\n" if ln.endswith("\n") else ""))
            dest.write_text("".join(out), encoding="utf-8", newline="\n")
            continue
        # sed -i '/PATTERN/d' "$FX/file"
        m = re.match(r"^sed\s+-i\s+'/(.*?)/d'\s+(\S+)$", cmd)
        if m:
            pat, dest = _sed_pattern(m.group(1)), _resolve(fx, m.group(2))
            lines = dest.read_text(encoding="utf-8").splitlines(True)
            dest.write_text("".join(ln for ln in lines if not re.search(pat, ln.rstrip("\r\n"))),
                            encoding="utf-8", newline="\n")
            continue
        raise ValueError("unsupported mutation command: %s" % cmd)


def _sed_pattern(s: str) -> str:
    """Translate a sed BRE pattern (from selftest-cases.tsv) to a Python regex.

    In sed BRE, `|` is a literal; in Python re it is alternation, so escape it.
    `\\(...\\)` is a capture group in both, `^ $ . *` keep their special meaning.
    """
    out, i = [], 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            nxt = s[i + 1]
            if nxt in ("(", ")"):
                out.append(nxt)  # \( -> ( , \) -> )
            elif nxt == "|":
                out.append("\\|")  # escaped literal pipe stays escaped
            else:
                out.append(re.escape(nxt))  # \1 etc -> escape for safety
            i += 2
            continue
        if ch == "|":
            out.append("\\|")  # BRE literal pipe -> Python literal
        else:
            out.append(ch)  # ^ $ . * pass through as regex metacharacters
        i += 1
    return "".join(out)


def _unquote_sed(s: str) -> str:
    # Used only for the replacement side: keep \( \) generic, unescape \| to |
    return s.replace("\\(", "(").replace("\\)", ")").replace("\\|", "|")


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[0] == "--apply":
        fx, expr = Path(argv[1]).resolve(), argv[2]
        try:
            apply_mutation(fx, expr)
            return 0
        except (OSError, ValueError) as exc:
            print("✗ mutation 执行失败：%s" % exc, file=sys.stderr)
            return 1
    if len(argv) == 1 and argv[0] not in ("-h", "--help"):
        build(Path(argv[0]).resolve())
        return 0
    print("用法：python3 collab-fixture.py <目标目录>\n"
          "      python3 collab-fixture.py --apply <fixture目录> <mutation>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
