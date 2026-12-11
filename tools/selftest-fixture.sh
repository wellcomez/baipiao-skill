#!/bin/sh
# selftest-fixture.sh —— 构建检查器自测用的「全绿」fixture 项目
#
# sh 实现（collab-check.sh）与 python3 备选实现（collab-check.py）共用这一份 fixture，
# 保证两个实现验的是同一组文件。用例（改坏哪一处、期望红还是绿）见 selftest-cases.tsv。
#
# 用法：sh selftest-fixture.sh <目标目录>

set -u

FX=${1:-}
[ -n "$FX" ] || { printf '用法：sh selftest-fixture.sh <目标目录>\n' >&2; exit 2; }
mkdir -p "$FX/.iamdb" "$FX/docs/collab/tasks" || exit 2

printf '# fixture AGENTS.md\n' > "$FX/AGENTS.md"

cat > "$FX/.iamdb/collab-files.txt" <<'MF'
PROTOCOL_VERSION: 1.0.0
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
MF

cat > "$FX/docs/collab/plan.md" <<'PLAN'
# 状态文件（fixture）

当前在做什么：fixture 自测

## 状态表

| 任务号 | 状态 | 执行者ID | 角色 | 验收者ID | 日期 | 署名 |
|---|---|---|---|---|---|---|
| T-20261207-01 | 已完成 | dev-01 | 开发者 | verify-01 | 2026-12-07 | 完成者 / 实施者:verify-01 |
| T-20261207-02 | 进行中 | dev-02 | 开发者 | verify-01 | 2026-12-07 |  |

## 名册登记

角色=开发者｜ID=dev-01｜任务=T-20261207-01｜任务书=docs/collab/tasks/T-20261207-01.md｜工作区=fx/main/5248｜前置=就绪｜收尾命令=sh tools/collab-check.sh｜署名=plan.md#状态表,plan.md#变更记录,acceptance.md#*｜在岗=已收工｜绑定=cli/model/s1
角色=开发者｜ID=dev-02｜任务=T-20261207-02｜任务书=docs/collab/tasks/T-20261207-02.md｜工作区=fx/main/5248｜前置=就绪｜收尾命令=sh tools/collab-check.sh｜署名=plan.md#状态表,plan.md#变更记录,acceptance.md#*｜在岗=进行中｜绑定=cli/model/s2
角色=验证者｜ID=verify-01｜任务=T-20261207-01｜任务书=docs/collab/tasks/T-20261207-01.md｜工作区=fx/main/5248｜前置=就绪｜收尾命令=sh tools/collab-check.sh｜署名=acceptance.md#*｜在岗=已收工｜绑定=cli/model/s3

## 变更记录

| 日期 | 内容 | 完成者 / 实施者 |
|---|---|---|
| 2026-12-07 | T-20261207-01 状态 进行中 → 待验收 | 完成者 / 实施者:dev-01 |
| 2026-12-07 | T-20261207-01 验收通过，状态 待验收 → 已完成 | 完成者 / 实施者:verify-01 |
PLAN

cat > "$FX/docs/collab/acceptance.md" <<'ACC'
# 验收表（fixture）

## 待追认清单

| 事项 | 裁决人 | 时间 | 依据 | 状态 |
|---|---|---|---|---|
| none | | | | |

### T-20261207-01 fixture 任务

- 验收形态：机械型
- 结论：通过
- 证据：`docs/collab/status.log` + 摘要（生成命令：`sh tools/collab-check.sh`）

完成者 / 实施者:verify-01
ACC

cat > "$FX/docs/collab/dispatch.md" <<'DIS'
# 派发账本（fixture）

## 派发记录

| 日期 | 任务号 | 执行者ID | 角色 | 验收者ID | 工作区 | 派发者 |
|---|---|---|---|---|---|---|
| 2026-12-07 | T-20261207-01 | dev-01 | 开发者 | verify-01 | fx/main/5248 | coord-01 |
| 2026-12-07 | T-20261207-02 | dev-02 | 开发者 | verify-01 | fx/main/5248 | coord-01 |
DIS

cat > "$FX/docs/collab/status.log" <<'LOG'
2026-12-07T10:00:00 | dev-01 | T-20261207-01 | 进行中 | 开发完成 | -
2026-12-07T11:00:00 | dev-02 | T-20261207-02 | 进行中 | 开工 | -
LOG

cat > "$FX/docs/collab/tasks/T-20261207-01.md" <<'T1'
任务号:     T-20261207-01
标题:       fixture 任务一
执行者ID:   dev-01
角色:       开发者
验收者ID:   verify-01
工作区:     fx/main/5248
前置依赖:   none
截止时间:   none
状态:       已完成
协议版本:   1.0.0
署名要求:   完成者 / 实施者:dev-01（落点：见 .iamdb/collab-files.txt 的 SIGN 声明）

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
T1

cat > "$FX/docs/collab/tasks/T-20261207-02.md" <<'T2'
任务号:     T-20261207-02
标题:       fixture 任务二
执行者ID:   dev-02
角色:       开发者
验收者ID:   verify-01
工作区:     fx/main/5248
前置依赖:   T-20261207-01
截止时间:   none
状态:       进行中
协议版本:   1.0.0
署名要求:   完成者 / 实施者:dev-02（落点：见 .iamdb/collab-files.txt 的 SIGN 声明）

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
T2

if [ -n "${BRIEF_FP:-}" ]; then
  FP="$BRIEF_FP"
else
  set -- $(cksum "$FX/docs/collab/tasks/T-20261207-01.md")
  FP="cksum=$1 size=$2"
fi

cat > "$FX/docs/collab/tasks/T-20261207-01.brief.md" <<BRF
任务号:     T-20261207-01
任务书:     docs/collab/tasks/T-20261207-01.md
任务书指纹: $FP
撰写者:     coord-01

## 为什么做这件事

fixture 背景说明。
BRF

exit 0
