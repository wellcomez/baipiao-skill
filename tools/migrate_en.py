#!/usr/bin/env python3
"""migrate_en.py — one-time migration of a v0.2 ledger to the English schema.

Reads legacy Chinese keys / states / headings and rewrites them to the canonical English
schema. Dry-run by default (prints planned edits, writes nothing); pass --write to apply.

Usage (from the project root, after locating the collab root via the manifest):
  python3 <unit>/tools/migrate_en.py [--root <collab-root>] [--manifest <path>] [--write]

The tool only rewrites schema tokens (header keys, section headings, state/stage values,
table headers, signature labels, agent machine lines). Prose values are untouched.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collab as C


def convert_sign(text):
    return re.sub(r"完成者\s*/\s*实施者\s*:", f"{C.SIGN_LABEL}:", text)


EXTRA_HEADER = {"署名要求": "Signature-Requirement"}


def convert_header(text):
    lines = text.split("\n")
    out = []
    in_hdr = True
    for l in lines:
        if in_hdr:
            if l.strip() == "---":
                in_hdr = False
                out.append(l)
                continue
            k, sep, v = l.partition(":")
            raw = k.strip()
            key = C.HDR_ALIAS.get(raw, EXTRA_HEADER.get(raw, raw))
            if sep and (raw in C.HDR_ALIAS or raw in EXTRA_HEADER):
                val = v.strip()
                if key == "Status":
                    val = C.STATE_ALIAS.get(val, val)
                elif key == "Role":
                    val = C.AGENT_VALUE_ALIAS.get(val, val)
                else:
                    val = convert_sign(val)
                out.append(f"{key}: {val}")
                continue
        out.append(l)
    return "\n".join(out)


def convert_sections(text):
    for en, zh in C.SECTIONS.items():
        text = re.sub(rf"(?m)^## {re.escape(zh)}\s*$", f"## {en}", text)
    return text


def convert_brief(text):
    pairs = {"任务号": "Task-ID", "任务书": "Task book",
             "任务书指纹": "Task book fingerprint", "撰写者": "Author"}
    return re.sub(rf"(?m)^({'|'.join(map(re.escape, pairs))}):", lambda m: pairs[m.group(1)] + ":", text)


def convert_log(text):
    text = convert_header(text)
    text = re.sub(r"(?m)^# 日志 · ", "# Log · ", text)
    text = re.sub(r"(?m)^\| 时间 \| ID \| 阶段 \| (?:备注|说明) \| 署名 \|$",
                  "| Time | ID | Stage | Note | Sign |", text)
    out = []
    for l in text.split("\n"):
        if l.startswith("|") and l.count("|") >= 5 and "---" not in l:
            cells = l.strip().strip("|").split("|")
            if len(cells) == 5 and cells[0].strip() not in ("Time", "时间"):
                cells[2] = " " + C.STAGE_ALIAS.get(cells[2].strip(), cells[2].strip()) + " "
                cells[4] = " " + convert_sign(cells[4].strip()) + " "
                l = "|" + "|".join(cells) + "|"
        out.append(l)
    return "\n".join(out)


def convert_acceptance(text):
    text = re.sub(r"(?m)^# 验收 · ", "# Acceptance · ", text)
    labels = {"验收形态": "Acceptance form", "结论": "Verdict", "证据": "Evidence", "遗留项": "Leftovers"}
    text = re.sub(r"(?m)^- (验收形态|结论|证据|遗留项)\s*[：:][ \t]*",
                  lambda m: f"- {labels[m.group(1)]}: ", text)
    text = re.sub(r"(?m)^(- Verdict: .*?)(不通过|通过)", lambda m: m.group(1) +
                  ("fail" if m.group(2) == "不通过" else "pass"), text)
    return convert_sign(text)


def convert_agent(text):
    lines = text.split("\n")
    out = []
    for l in lines:
        if l.startswith("# ") and "（" in l:
            l = l.replace("（", " (").replace("）", ")")
            out.append(l)
            continue
        s = l.strip()
        if s and not s.startswith("#") and "｜" in s and "ID=" in s:
            fields, _ = C.parse_machine(s)
            if fields:
                out.append("｜".join(f"{k}={fields.get(k, '-')}" for k in C.AGENT_KEYS))
                continue
        if s in ("## 事件",):
            out.append("## Events")
            continue
        if s == "| 日期 | 内容 | 署名 |":
            out.append("| Date | Entry | Sign |")
            continue
        if l.startswith("|") and l.count("|") == 4 and "---" not in l:
            cells = l.strip().strip("|").split("|")
            if cells[0].strip() not in ("Date", "日期"):
                cells[2] = " " + convert_sign(cells[2].strip()) + " "
                l = "|" + "|".join(cells) + "|"
        out.append(l)
    return "\n".join(out).rstrip("\n") + "\n"


def convert_decisions(text):
    heads = {"授权": "Authorizations", "派发权交接": "Handover", "待追认": "Pending Attestation"}
    text = re.sub(r"(?m)^# 用户裁决簿 · ", "# User decision book · ", text)
    text = re.sub(r"(?m)^## (授权|派发权交接|待追认)\s*$", lambda m: f"## {heads[m.group(1)]}", text)
    text = text.replace("| 日期 | 事项 | 授权人 | 生效时间 | 署名 |",
                        "| Date | Item | Authorizer | Effective | Sign |")
    text = text.replace("| 日期 | 原持有者 | 新持有者 | 授权人 | 说明 | 署名 |",
                        "| Date | From | To | Authorizer | Note | Sign |")
    text = text.replace("| 事项 | 裁决人 | 时间 | 依据 | 状态 | 署名 |",
                        "| Item | Decider | Time | Basis | Status | Sign |")
    return convert_sign(text)


def convert_manifest(text):
    text = text.replace("#日志=", "#Log=").replace("#事件=", "#Events=")
    text = re.sub(r"(?m)^SIGN_RE:.*$",
                  f"SIGN_RE: {C.DEFAULT_SIGN_RE}", text)
    return text


def plan(root):
    jobs = []
    for p in sorted((root / "tasks").glob("*/task.md")):
        jobs.append((p, lambda t: convert_sections(convert_header(t))))
    for p in sorted((root / "tasks").glob("*/brief.md")):
        jobs.append((p, convert_brief))
    for p in sorted((root / "tasks").glob("*/log.md")):
        jobs.append((p, convert_log))
    for p in sorted((root / "tasks").glob("*/acceptance.md")):
        jobs.append((p, convert_acceptance))
    for p in sorted((root / "agents").glob("*.md")):
        jobs.append((p, convert_agent))
    for p in sorted((root / "decisions").glob("*.md")):
        jobs.append((p, convert_decisions))
    return jobs


def main(argv):
    opts, pos = C.parse_args(argv)
    if opts.get("help") or not opts:
        print(__doc__)
        return 0
    write = bool(opts.get("write"))
    if opts.get("root"):
        root = Path(opts["root"]).resolve()
    else:
        proj, cfg, root = C.load_ctx(opts)
    if not root.is_dir():
        print(f"X collab root not found: {root}")
        return 2
    mpath = Path(opts["manifest"]) if opts.get("manifest") else \
        (Path(opts.get("project_root") or ".").resolve() / ".iamdb" / "collab-files.txt")
    jobs = plan(root)
    if mpath.is_file():
        jobs.append((mpath, convert_manifest))
    changed = 0
    for p, fn in jobs:
        old = p.read_text(encoding="utf-8")
        new = fn(old)
        if new != old:
            changed += 1
            print(f"{'MIGRATE' if write else 'WOULD MIGRATE'}: {p}")
            if write:
                p.write_text(new, encoding="utf-8")
    print(f"\n{changed} file(s) {'migrated' if write else 'would change'}; "
          f"{'dry run, nothing written (pass --write to apply)' if not write else 'done'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
