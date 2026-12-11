#!/bin/sh
# collab-init.sh —— 协作协议冷启动：建协作根骨架 + 项目清单 + 授权首个派发者（协议 v1.0.0）
#
# 用法：
#   sh collab-init.sh                       全默认（协作根 docs/collab，派发者 coord-01，授权人「用户」）
#   sh collab-init.sh --coord coord-01 --authorizer 张三 --root docs/collab --workspace <仓库>/<分支>/<端口>
#   可选：--project-root <路径>  --manifest <路径>
#
# 退出码：0 成功（骨架已建；首个任务书尚未写，检查器仍会红，这是协议要求）｜1 已存在拒绝覆盖｜2 用法或环境错误

set -u

PROTO_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P) || exit 2
PROTO_VERSION=$(tr -d ' \t\r\n' < "$PROTO_DIR/VERSION" 2>/dev/null || printf 'unknown')

ROOT="docs/collab"
COORD="coord-01"
AUTH="用户"
WS=""
PROJECT_ROOT=""
MANIFEST=""

usage() {
  cat <<'USAGE'
用法：sh collab-init.sh [--root <协作根>] [--coord <派发者ID>] [--authorizer <授权人>]
                       [--workspace <仓库/分支/端口>] [--project-root <路径>] [--manifest <路径>]
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --root) ROOT=${2:-}; shift 2 ;;
    --coord) COORD=${2:-}; shift 2 ;;
    --authorizer) AUTH=${2:-}; shift 2 ;;
    --workspace) WS=${2:-}; shift 2 ;;
    --project-root) PROJECT_ROOT=${2:-}; shift 2 ;;
    --manifest) MANIFEST=${2:-}; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) printf '✗ 未知参数：%s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done

[ -n "$COORD" ] || { printf '✗ --coord 不能为空\n' >&2; exit 2; }
[ -n "$ROOT" ] || { printf '✗ --root 不能为空\n' >&2; exit 2; }

if [ -z "$PROJECT_ROOT" ]; then
  PROJECT_ROOT=$(git rev-parse --show-toplevel 2>/dev/null || printf '')
  [ -n "$PROJECT_ROOT" ] || { printf '✗ 无法定位项目根（不在 git 仓库内）；请传 --project-root\n' >&2; exit 2; }
fi
PROJECT_ROOT=$(CDPATH= cd -- "$PROJECT_ROOT" && pwd -P) || exit 2
[ -n "$MANIFEST" ] || MANIFEST="$PROJECT_ROOT/.iamdb/collab-files.txt"

ABS_ROOT="$PROJECT_ROOT/$ROOT"
if [ -e "$ABS_ROOT" ] && [ -n "$(ls -A "$ABS_ROOT" 2>/dev/null)" ]; then
  printf '✗ 协作根已存在且非空：%s\n' "$ABS_ROOT" >&2
  printf '  不想从头来就别重跑；要看现状用：sh %s/tools/collab-check.sh --ids\n' "$PROTO_DIR" >&2
  exit 1
fi

[ -n "$WS" ] || WS="$(basename "$PROJECT_ROOT")/$(git -C "$PROJECT_ROOT" branch --show-current 2>/dev/null || printf '-')/-"
DATE=$(date +%Y-%m-%d)
NOW=$(date +%Y-%m-%dT%H:%M:%S)

# 清单：模板 → 项目侧，按 --root / 协议版本落定
mkdir -p "$(dirname -- "$MANIFEST")" "$ABS_ROOT/tasks" || exit 2
if [ -f "$MANIFEST" ]; then
  printf '! 项目清单已存在，未覆盖：%s（请自行确认 COLLAB_ROOT=%s、PROTOCOL_VERSION=%s）\n' "$MANIFEST" "$ROOT" "$PROTO_VERSION"
else
  sed -e "s#^COLLAB_ROOT:.*#COLLAB_ROOT: $ROOT#" \
      -e "s#^PROTOCOL_VERSION:.*#PROTOCOL_VERSION: $PROTO_VERSION#" \
      "$PROTO_DIR/templates/collab-files.txt" > "$MANIFEST" || exit 2
  printf '✓ 项目清单：%s\n' "$MANIFEST"
fi

SIGN_RE=$(awk -F: '/^SIGN_RE[ \t]*:/{sub(/^[^:]*:[ \t]*/,""); print; exit}' "$MANIFEST")
SIGNS=$(awk '/^SIGN[ \t]*:/{
  line=$0; sub(/^SIGN[ \t]*:[ \t]*/,"",line);
  i=index(line,"#"); if (i==0) next
  f=substr(line,1,i-1); r=substr(line,i+1);
  j=index(r,"="); b=(j>0 ? substr(r,1,j-1) : r);
  printf "%s#%s,", f, b }' "$MANIFEST" | sed 's/,$//')
CMD="sh $PROTO_DIR/tools/collab-check.sh"
case "$PROTO_DIR" in "$PROJECT_ROOT"/*) CMD="sh ${PROTO_DIR#"$PROJECT_ROOT"/}/tools/collab-check.sh" ;; esac

cat > "$ABS_ROOT/plan.md" <<PLAN
# 状态文件（协议 $PROTO_VERSION）

当前在做什么：冷启动骨架（尚无任务）

## 状态表

| 任务号 | 状态 | 执行者ID | 角色 | 验收者ID | 日期 | 署名 |
|---|---|---|---|---|---|---|

## 名册登记

角色=协调者｜ID=$COORD｜任务=none｜任务书=-｜工作区=$WS｜前置=就绪｜收尾命令=$CMD｜署名=$SIGNS｜在岗=进行中｜绑定=待填（工具·模型·会话）

## 变更记录

| 日期 | 内容 | 完成者 / 实施者 |
|---|---|---|
| $DATE | 冷启动：$AUTH 授权 $COORD 为首个派发者 | 完成者 / 实施者:$COORD |
PLAN

cat > "$ABS_ROOT/acceptance.md" <<'ACC'
# 验收表

## 待追认清单

| 事项 | 裁决人 | 时间 | 依据 | 状态 |
|---|---|---|---|---|
| none | | | | |
ACC

cat > "$ABS_ROOT/dispatch.md" <<DIS
# 派发账本（协议 $PROTO_VERSION）

当前派发者: $COORD｜授权人=$AUTH｜生效时间=$NOW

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
DIS

: > "$ABS_ROOT/status.log"

printf '✓ 协作根骨架：%s（plan.md / acceptance.md / dispatch.md / status.log / tasks/）\n' "$ABS_ROOT"
printf '✓ 首个派发者（主 Agent）：%s，授权人：%s\n' "$COORD" "$AUTH"
printf '✓ 署名正则：%s\n' "$SIGN_RE"
DISPATCH_CMD="sh $PROTO_DIR/tools/collab-dispatch.sh"
case "$PROTO_DIR" in "$PROJECT_ROOT"/*) DISPATCH_CMD="sh ${PROTO_DIR#"$PROJECT_ROOT"/}/tools/collab-dispatch.sh" ;; esac
printf '\n下一步（用 %s 的身份派发第一个任务）：\n' "$COORD"
printf '  1) 派发：%s --title "<一句话需求>"（任务书与四处登记自动生成）\n' "$DISPATCH_CMD"
printf '  2) 执行者开工：%s --whoami <执行者ID>\n' "$CMD"
printf '\n看当前身份与任务：%s --ids\n' "$CMD"
printf '说明：协议要求「所有任务都必须落成任务书」，所以现在跑全量检查仍是红的 —— 派发第一个任务后才会转绿。\n'
exit 0
