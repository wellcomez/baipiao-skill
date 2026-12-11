#!/bin/sh
# collab-dispatch.sh —— 一条命令完成派发（协议 v1.0.0）
#
# 用户侧只需要一句话需求；任务号、执行者ID、验收者ID、任务书格式、四处登记、
# 上报日志、派发后自检全部由本脚本兜住 —— 用的人不需要知道任何 ID，也不需要知道任务书长什么样。
#
# 用法：
#   sh collab-dispatch.sh --title "<一句话需求>"
#   sh collab-dispatch.sh --title "<一句话需求>" --goal "<完成态>" --dev dev-02 --verify verify-01 \
#        --allow <允许改的文件> --out-scope "<不做什么>" --redline "<红线>" \
#        --must-read <必读文件> --accept-cmd "<项目自己的验收命令>" --accept-form 机械型
#   可选：--by <派发者ID>  --workspace <仓库/分支/端口>  --dep <任务号|none>  --due <ISO|none>
#         --handover <文本>  --brief <背景说明>  --role <角色名>  --no-check
#         --project-root <路径>  --manifest <路径>  --root <协作根>
#
# 退出码：0 派发成功且全量自检绿｜1 拒绝派发或自检红｜2 用法或环境错误

set -u

PROTO_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P) || exit 2
PROTO_VERSION=$(tr -d ' \t\r\n' < "$PROTO_DIR/VERSION" 2>/dev/null || printf 'unknown')

TITLE=""; GOAL=""; ROLE="开发者"; DEV=""; VERIFY=""; BY=""; WS=""
DEP="none"; DUE="none"; ACCEPT_CMD=""; ACCEPT_FORM=""; HANDOVER=""; BRIEF=""
DEPLOY_ENV=""; DEPLOY_WINDOW=""; ROLLBACK=""
PROJECT_ROOT=""; MANIFEST=""; ROOT_OVERRIDE=""
RUN_CHECK=1

TMPD=$(mktemp -d 2>/dev/null) || TMPD="${TMPDIR:-/tmp}/collab-dispatch.$$"
mkdir -p "$TMPD" || exit 2
trap 'rm -rf "$TMPD"' EXIT
: > "$TMPD/allow"; : > "$TMPD/outscope"; : > "$TMPD/redline"; : > "$TMPD/mustread"

usage() {
  cat <<'USAGE'
用法：sh collab-dispatch.sh --title "<一句话需求>" [选项]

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
  --project-root <路径>  --manifest <路径>  --root <协作根>
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --title) TITLE=${2:-}; shift 2 ;;
    --goal) GOAL=${2:-}; shift 2 ;;
    --role) ROLE=${2:-}; shift 2 ;;
    --dev) DEV=${2:-}; shift 2 ;;
    --verify) VERIFY=${2:-}; shift 2 ;;
    --by) BY=${2:-}; shift 2 ;;
    --workspace) WS=${2:-}; shift 2 ;;
    --dep) DEP=${2:-}; shift 2 ;;
    --due) DUE=${2:-}; shift 2 ;;
    --allow) printf -- '- %s\n' "${2:-}" >> "$TMPD/allow"; shift 2 ;;
    --out-scope) printf -- '- %s\n' "${2:-}" >> "$TMPD/outscope"; shift 2 ;;
    --redline) printf -- '- %s\n' "${2:-}" >> "$TMPD/redline"; shift 2 ;;
    --must-read) printf -- '- %s\n' "${2:-}" >> "$TMPD/mustread"; shift 2 ;;
    --accept-cmd) ACCEPT_CMD=${2:-}; shift 2 ;;
    --accept-form) ACCEPT_FORM=${2:-}; shift 2 ;;
    --handover) HANDOVER=${2:-}; shift 2 ;;
    --brief) BRIEF=${2:-}; shift 2 ;;
    --deploy-env) DEPLOY_ENV=${2:-}; shift 2 ;;
    --deploy-window) DEPLOY_WINDOW=${2:-}; shift 2 ;;
    --rollback) ROLLBACK=${2:-}; shift 2 ;;
    --no-check) RUN_CHECK=0; shift ;;
    --project-root) PROJECT_ROOT=${2:-}; shift 2 ;;
    --manifest) MANIFEST=${2:-}; shift 2 ;;
    --root) ROOT_OVERRIDE=${2:-}; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) printf '✗ 未知参数：%s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done

[ -n "$TITLE" ] || { printf '✗ 缺 --title（一句话需求）\n' >&2; usage >&2; exit 2; }

role_prefix() {
  case "$1" in
    协调者*) printf 'coord' ;;
    产品经理) printf 'pm' ;;
    软件架构师) printf 'arch' ;;
    UX*) printf 'ux' ;;
    开发者) printf 'dev' ;;
    验证者) printf 'verify' ;;
    评审者) printf 'review' ;;
    运维部署) printf 'ops' ;;
    打杂) printf 'chore' ;;
    文档) printf 'doc' ;;
    用户代表) printf 'user' ;;
    客服) printf 'cs' ;;
    *) printf '' ;;
  esac
}

PREFIX=$(role_prefix "$ROLE")
[ -n "$PREFIX" ] || { printf '✗ 角色「%s」不在 ROLES.md 里（可用：协调者/产品经理/软件架构师/UX 设计者/开发者/验证者/评审者/运维部署/打杂/文档/用户代表/客服）\n' "$ROLE" >&2; exit 1; }
if [ "$ROLE" = "运维部署" ]; then
  [ -n "$DEPLOY_ENV" ] && [ -n "$DEPLOY_WINDOW" ] && [ -n "$ROLLBACK" ] \
    || { printf '✗ 角色=运维部署 必须给 --deploy-env / --deploy-window / --rollback（缺一即红）\n' >&2; exit 1; }
fi

if [ -z "$PROJECT_ROOT" ]; then
  PROJECT_ROOT=$(git rev-parse --show-toplevel 2>/dev/null || printf '')
  [ -n "$PROJECT_ROOT" ] || { printf '✗ 无法定位项目根（不在 git 仓库内）；请传 --project-root\n' >&2; exit 2; }
fi
PROJECT_ROOT=$(CDPATH= cd -- "$PROJECT_ROOT" && pwd -P) || exit 2
[ -n "$MANIFEST" ] || MANIFEST="$PROJECT_ROOT/.iamdb/collab-files.txt"
[ -f "$MANIFEST" ] || { printf '✗ 项目清单不存在：%s\n  冷启动：sh %s/tools/collab-init.sh\n' "$MANIFEST" "$PROTO_DIR" >&2; exit 1; }

MVER=$(awk -F: '/^PROTOCOL_VERSION[ \t]*:/{sub(/^[^:]*:[ \t]*/,""); gsub(/[ \t]/,""); print; exit}' "$MANIFEST")
MROOT=$(awk -F: '/^COLLAB_ROOT[ \t]*:/{sub(/^[^:]*:[ \t]*/,""); gsub(/^[ \t]+|[ \t]+$/,""); print; exit}' "$MANIFEST")
SIGNS=$(awk '/^SIGN[ \t]*:/{
  line=$0; sub(/^SIGN[ \t]*:[ \t]*/,"",line);
  i=index(line,"#"); if (i==0) next
  f=substr(line,1,i-1); r=substr(line,i+1);
  j=index(r,"="); b=(j>0 ? substr(r,1,j-1) : r);
  printf "%s#%s,", f, b }' "$MANIFEST" | sed 's/,$//')
awk -F: '/^MUST_READ[ \t]*:/{sub(/^[^:]*:[ \t]*/,""); gsub(/^[ \t]+|[ \t]+$/,""); print}' "$MANIFEST" > "$TMPD/manifest-mustread"

CAND=${ROOT_OVERRIDE:-${COLLAB_ROOT:-$MROOT}}
[ -n "$CAND" ] || { printf '✗ 清单未声明 COLLAB_ROOT，也未传 --root\n' >&2; exit 1; }
case "$CAND" in /*) ABS_ROOT="$CAND" ;; *) ABS_ROOT="$PROJECT_ROOT/$CAND" ;; esac
[ -d "$ABS_ROOT" ] || { printf '✗ 协作根不存在：%s\n  冷启动：sh %s/tools/collab-init.sh\n' "$ABS_ROOT" "$PROTO_DIR" >&2; exit 1; }
ABS_ROOT=$(CDPATH= cd -- "$ABS_ROOT" && pwd -P)
case "$ABS_ROOT" in "$PROJECT_ROOT"/*) REL_ROOT="${ABS_ROOT#"$PROJECT_ROOT"/}" ;; *) REL_ROOT="$ABS_ROOT" ;; esac

PLAN="$ABS_ROOT/plan.md"; DISPATCH="$ABS_ROOT/dispatch.md"; STATUSLOG="$ABS_ROOT/status.log"
[ -f "$PLAN" ] || { printf '✗ 缺 %s（先跑 collab-init.sh）\n' "$PLAN" >&2; exit 1; }
[ -f "$DISPATCH" ] || { printf '✗ 缺 %s（先跑 collab-init.sh）\n' "$DISPATCH" >&2; exit 1; }
mkdir -p "$ABS_ROOT/tasks" || exit 2
[ -f "$STATUSLOG" ] || : > "$STATUSLOG"

CMD="sh $PROTO_DIR/tools/collab-check.sh"
case "$PROTO_DIR" in "$PROJECT_ROOT"/*) CMD="sh ${PROTO_DIR#"$PROJECT_ROOT"/}/tools/collab-check.sh" ;; esac

# ---- 派发者身份：必须是 dispatch.md 声明的「当前派发者」
CUR=$(awk '{ if (match($0,/^当前派发者[：:][ \t]*/)) { v=substr($0,RSTART+RLENGTH); sub(/[｜|].*$/,"",v); gsub(/^[ \t]+|[ \t]+$/,"",v); print v; exit } }' "$DISPATCH")
if [ -z "$CUR" ]; then
  printf '✗ dispatch.md 没有「当前派发者: <ID>」声明：需要用户先授权派发者\n' >&2
  printf '  重新冷启动授权：sh %s/tools/collab-init.sh --coord <ID> --authorizer <名字>\n' "$PROTO_DIR" >&2
  exit 1
fi
[ -n "$BY" ] || BY="$CUR"
if [ "$BY" != "$CUR" ]; then
  printf '✗ 派发者身份不符：当前派发者是 %s，你传了 --by %s（只有当前派发者能开派）\n' "$CUR" "$BY" >&2
  exit 1
fi

# ---- 名册与既有 ID
awk '
BEGIN{ sec="" }
{
  if ($0 ~ /^[ \t]*#+[ \t]*/) {
    t=$0; sub(/^[ \t]*#+[ \t]*/,"",t); gsub(/^[ \t]+|[ \t]+$/,"",t)
    sec=(index(t,"名册登记")>0 ? "R" : ""); next
  }
  if (sec!="R") next
  line=$0; gsub(/｜/,"|",line)
  if (line !~ /^[ \t]*角色=/) next
  n=split(line,f,"|"); delete V
  for(i=1;i<=n;i++){ p=index(f[i],"="); if (p>0) { k=substr(f[i],1,p-1); v=substr(f[i],p+1); gsub(/^[ \t]+|[ \t]+$/,"",k); gsub(/^[ \t]+|[ \t]+$/,"",v); V[k]=v } }
  printf "%s\t%s\t%s\n", V["ID"], V["角色"], V["工作区"]
}' "$PLAN" > "$TMPD/roster.tsv"

: > "$TMPD/ids.txt"
cut -f1 "$TMPD/roster.tsv" >> "$TMPD/ids.txt"
for f in "$ABS_ROOT"/tasks/*.md; do
  [ -e "$f" ] || continue
  awk '{ line=$0; i=index(line,":"); j=index(line,"："); if (i==0 || (j>0 && j<i)) i=j
    if (i>1) { k=substr(line,1,i-1); gsub(/^[ \t]+|[ \t]+$/,"",k)
      if (k=="执行者ID" || k=="验收者ID") { v=substr(line,i+1); gsub(/^[ \t]+|[ \t]+$/,"",v); print v } } }' "$f" >> "$TMPD/ids.txt"
done
sort -u "$TMPD/ids.txt" -o "$TMPD/ids.txt"

next_id() {
  p=$1; n=1
  while [ "$n" -le 99 ]; do
    cand=$(printf '%s-%02d' "$p" "$n")
    if ! grep -qxF "$cand" "$TMPD/ids.txt"; then printf '%s' "$cand"; return 0; fi
    n=$((n+1))
  done
  printf ''
}

[ -n "$DEV" ] || DEV=$(next_id "$PREFIX")
[ -n "$DEV" ] || { printf '✗ 无法为角色「%s」分配空闲 ID（%s-01..99 已用完）\n' "$ROLE" "$PREFIX" >&2; exit 1; }
if [ -z "$VERIFY" ]; then
  VERIFY=$(next_id verify)
  [ -n "$VERIFY" ] || { printf '✗ 无法分配空闲验收者 ID（verify-01..99 已用完）\n' >&2; exit 1; }
fi
if [ "$DEV" = "$VERIFY" ]; then
  printf '✗ 执行者与验收者不能是同一个 ID（%s）：不得自验收\n' "$DEV" >&2
  exit 1
fi

roster_field() { awk -F'\t' -v id="$1" -v col="$2" '$1==id{print (col==2 ? $2 : $3); exit}' "$TMPD/roster.tsv"; }
DEV_ROLE=$(roster_field "$DEV" 2); DEV_WS=$(roster_field "$DEV" 3)
VER_ROLE=$(roster_field "$VERIFY" 2)

# ---- 工作区
[ -n "$WS" ] || WS=$(roster_field "$BY" 3)
[ -n "$WS" ] || WS="$(basename "$PROJECT_ROOT")/$(git -C "$PROJECT_ROOT" branch --show-current 2>/dev/null || printf '-')/-"

if [ -n "$DEV_ROLE" ] && [ "$DEV_ROLE" != "$ROLE" ]; then
  printf '✗ %s 已在名册里，角色是「%s」，与本次任务角色「%s」冲突：换一个 ID，或先在 plan.md 改它的角色\n' "$DEV" "$DEV_ROLE" "$ROLE" >&2
  exit 1
fi
if [ -n "$DEV_WS" ] && [ "$DEV_WS" != "$WS" ]; then
  printf '✗ %s 已在名册里，工作区是「%s」，与本次任务工作区「%s」冲突：加 --workspace 对齐，或换一个 ID\n' "$DEV" "$DEV_WS" "$WS" >&2
  exit 1
fi

# ---- 任务号
DATE=$(date +%Y-%m-%d)
STAMP=$(date +%Y%m%d)
NOW=$(date +%Y-%m-%dT%H:%M:%S)
MAXN=$( { for f in "$ABS_ROOT"/tasks/*.md; do [ -e "$f" ] && basename "$f"; done
          cat "$PLAN" "$DISPATCH" 2>/dev/null
        } | sed -n "s/.*T-$STAMP-\([0-9][0-9]*\).*/\1/p" | sort -n | tail -n 1 )
[ -n "$MAXN" ] || MAXN=0
TNUM="T-$STAMP-$(printf '%02d' $((MAXN+1)))"
TBOOK="$ABS_ROOT/tasks/$TNUM.md"
TBOOK_REL="$REL_ROOT/tasks/$TNUM.md"
[ -e "$TBOOK" ] && { printf '✗ 任务书已存在：%s\n' "$TBOOK" >&2; exit 1; }

# ---- 任务书正文
TITLE_SAFE=$(printf '%s' "$TITLE" | tr '|' '｜' | tr '\n' ' ')
[ -n "$GOAL" ] || GOAL="$TITLE"
if [ -s "$TMPD/allow" ]; then ALLOW=$(cat "$TMPD/allow"); else ALLOW="- 待补（派发者未给 --allow）"; fi
if [ -s "$TMPD/outscope" ]; then OUTSCOPE=$(cat "$TMPD/outscope"); else OUTSCOPE="- 待补（派发者未给 --out-scope）"; fi
if [ -s "$TMPD/redline" ]; then REDLINE=$(cat "$TMPD/redline")
else REDLINE="- 不得改任务书头信息的 ID / 角色 / 前置依赖 / 验收者ID；不得自验收；不得改检查器与 .iamdb/collab-files.txt；不得自行扩范围"; fi
if [ -s "$TMPD/mustread" ]; then MUSTREAD=$(cat "$TMPD/mustread")
elif [ -s "$TMPD/manifest-mustread" ]; then MUSTREAD=$(sed 's/^/- /' "$TMPD/manifest-mustread")
else MUSTREAD="- AGENTS.md"; fi
[ -n "$ACCEPT_CMD" ] || ACCEPT_CMD="true"
if [ -z "$ACCEPT_FORM" ]; then
  if [ "$ACCEPT_CMD" = "true" ]; then ACCEPT_FORM="清单型"; else ACCEPT_FORM="机械型"; fi
fi
[ -n "$HANDOVER" ] || HANDOVER="无"

{
  printf '任务号:     %s\n' "$TNUM"
  printf '标题:       %s\n' "$TITLE_SAFE"
  printf '执行者ID:   %s\n' "$DEV"
  printf '角色:       %s\n' "$ROLE"
  printf '验收者ID:   %s\n' "$VERIFY"
  printf '工作区:     %s\n' "$WS"
  printf '前置依赖:   %s\n' "$DEP"
  printf '截止时间:   %s\n' "$DUE"
  printf '状态:       已派发\n'
  printf '协议版本:   %s\n' "$MVER"
  printf '署名要求:   完成者 / 实施者:%s（落点：见 .iamdb/collab-files.txt 的 SIGN 声明）\n' "$DEV"
  if [ "$ROLE" = "运维部署" ]; then
    printf '发布环境:   %s\n' "$DEPLOY_ENV"
    printf '发布窗口:   %s\n' "$DEPLOY_WINDOW"
    printf '回滚方式:   %s\n' "$ROLLBACK"
  fi
  printf '\n## 目标\n\n%s\n' "$GOAL"
  printf '\n## 改动范围\n\n允许改：\n%s\n\n不在范围：\n%s\n' "$ALLOW" "$OUTSCOPE"
  printf '\n## 红线\n\n%s\n' "$REDLINE"
  printf '\n## 必读文件\n\n%s\n' "$MUSTREAD"
  printf '\n## 验收命令\n\n```\n%s\n```\n' "$ACCEPT_CMD"
  printf '\n## 验收形态\n\n%s\n' "$ACCEPT_FORM"
  if [ "$ACCEPT_FORM" = "清单型" ]; then
    printf '\n检查项（验收者逐条勾选并署名，不得写无据结论）：\n\n- [ ] 待补（派发者未给检查项）\n'
  else
    printf '\n通过判据：上面的验收命令退出码 0。\n'
  fi
  printf '\n## 交接注意事项\n\n%s\n' "$HANDOVER"
} > "$TBOOK" || { printf '✗ 写任务书失败：%s\n' "$TBOOK" >&2; exit 2; }

# ---- plan.md：状态表 +1、名册 +2、变更记录 +1
STATE_ROW="| $TNUM | 已派发 | $DEV | $ROLE | $VERIFY | $DATE |  |"
CHG_ROW="| $DATE | 派发 $TNUM 给 $DEV（角色 $ROLE，验收者 $VERIFY）：$TITLE_SAFE | 完成者 / 实施者:$BY |"
ROSTER_DEV=""
[ -n "$DEV_ROLE" ] || ROSTER_DEV="角色=$ROLE｜ID=$DEV｜任务=$TNUM｜任务书=$TBOOK_REL｜工作区=$WS｜前置=就绪｜收尾命令=$CMD｜署名=$SIGNS｜在岗=待命｜绑定=待填（工具·模型·会话）"
ROSTER_VER=""
if [ "$VERIFY" != "user" ] && [ -z "$VER_ROLE" ]; then
  ROSTER_VER="角色=验证者｜ID=$VERIFY｜任务=$TNUM｜任务书=$TBOOK_REL｜工作区=$WS｜前置=就绪｜收尾命令=$CMD｜署名=$SIGNS｜在岗=待命｜绑定=待填（工具·模型·会话）"
fi

INS=$(awk '
BEGIN{ sec=""; hs=0; hr=0; hc=0; ls=0; lr=0; lc=0 }
{
  if ($0 ~ /^[ \t]*#+[ \t]*/) {
    t=$0; sub(/^[ \t]*#+[ \t]*/,"",t); gsub(/^[ \t]+|[ \t]+$/,"",t)
    sec=""
    if (index(t,"状态表")>0)   { sec="S"; hs=NR; ls=0 }
    else if (index(t,"名册登记")>0) { sec="R"; hr=NR; lr=0 }
    else if (index(t,"变更记录")>0) { sec="C"; hc=NR; lc=0 }
    next
  }
  if (sec=="S" && $0 ~ /^[ \t]*\|/) ls=NR
  else if (sec=="R" && ($0 ~ /^[ \t]*角色=/ || $0 ~ /^[ \t]*\|/)) lr=NR
  else if (sec=="C" && $0 ~ /^[ \t]*\|/) lc=NR
}
END{ printf "%s\t%s\t%s\n", (ls>0?ls:hs), (lr>0?lr:hr), (lc>0?lc:hc) }' "$PLAN")
S_INS=$(printf '%s' "$INS" | cut -f1)
R_INS=$(printf '%s' "$INS" | cut -f2)
C_INS=$(printf '%s' "$INS" | cut -f3)
[ -n "$S_INS" ] && [ -n "$R_INS" ] && [ -n "$C_INS" ] \
  || { printf '✗ plan.md 缺「状态表 / 名册登记 / 变更记录」小节，无法登记\n' >&2; exit 1; }

SROW="$STATE_ROW" R1="$ROSTER_DEV" R2="$ROSTER_VER" CROW="$CHG_ROW" \
awk -v a="$S_INS" -v b="$R_INS" -v c="$C_INS" '
BEGIN{ srow=ENVIRON["SROW"]; r1=ENVIRON["R1"]; r2=ENVIRON["R2"]; crow=ENVIRON["CROW"] }
{ print }
NR==a { if (srow!="") print srow }
NR==b { if (r1!="") print r1; if (r2!="") print r2 }
NR==c { if (crow!="") print crow }
' "$PLAN" > "$PLAN.new" && mv "$PLAN.new" "$PLAN" \
  || { printf '✗ 写 plan.md 失败\n' >&2; exit 2; }

# ---- dispatch.md：派发记录 +1
DROW="| $DATE | $TNUM | $DEV | $ROLE | $VERIFY | $WS | $BY |"
D_INS=$(awk '
BEGIN{ sec=""; hd=0; ld=0 }
{
  if ($0 ~ /^[ \t]*#+[ \t]*/) {
    t=$0; sub(/^[ \t]*#+[ \t]*/,"",t); gsub(/^[ \t]+|[ \t]+$/,"",t)
    sec=(index(t,"派发记录")>0 ? "D" : ""); if (sec=="D") { hd=NR; ld=0 }
    next
  }
  if (sec=="D" && $0 ~ /^[ \t]*\|/) ld=NR
}
END{ printf "%s\n", (ld>0?ld:hd) }' "$DISPATCH")
[ -n "$D_INS" ] || { printf '✗ dispatch.md 缺「派发记录」小节，无法登记\n' >&2; exit 1; }
DROWV="$DROW" awk -v a="$D_INS" 'BEGIN{ row=ENVIRON["DROWV"] } { print } NR==a { print row }' "$DISPATCH" > "$DISPATCH.new" \
  && mv "$DISPATCH.new" "$DISPATCH" || { printf '✗ 写 dispatch.md 失败\n' >&2; exit 2; }

# ---- status.log：上报一行（六段）
printf '%s | %s | %s | 已派发 | 派发：%s | -\n' "$NOW" "$DEV" "$TNUM" "$TITLE_SAFE" >> "$STATUSLOG"

# ---- 可选 brief（非判据）
if [ -n "$BRIEF" ]; then
  FP=$(cksum "$TBOOK" | awk '{printf "cksum=%s size=%s", $1, $2}')
  FP=$(printf '%s' "$FP" | tr -d ' \t')
  {
    printf '任务号:     %s\n' "$TNUM"
    printf '任务书:     %s\n' "$TBOOK_REL"
    printf '任务书指纹: %s\n' "$FP"
    printf '撰写者:     %s\n' "$BY"
    printf '\n## 为什么做这件事\n\n%s\n' "$BRIEF"
  } > "$ABS_ROOT/tasks/$TNUM.brief.md"
fi

# ---- 汇报
printf '== 派发完成 ==\n'
printf '任务号：%s\n' "$TNUM"
printf '派发者：%s（dispatch.md 声明的当前派发者）\n' "$BY"
printf '执行者：%s（角色 %s）\n' "$DEV" "$ROLE"
printf '验收者：%s\n' "$VERIFY"
printf '工作区：%s\n' "$WS"
printf '✓ 任务书：%s\n' "$TBOOK_REL"
printf '✓ plan.md：状态表 +1 行（已派发）、名册登记 %s、变更记录 +1 行（完成者 / 实施者:%s）\n' \
  "$( [ -n "$ROSTER_DEV" ] && printf '+%s ' "$DEV" || printf '（%s 已在册，未新增）' "$DEV" )$( [ -n "$ROSTER_VER" ] && printf '+%s' "$VERIFY" || printf '（%s 无需新增）' "$VERIFY" )" "$BY"
printf '✓ dispatch.md：派发记录 +1 行\n'
printf '✓ status.log：上报一行（阶段 已派发）\n'
[ -n "$BRIEF" ] && printf '✓ 派发上下文：%s/tasks/%s.brief.md（非判据）\n' "$REL_ROOT" "$TNUM"

printf '\n占位提示（派发者应补齐后重新派发或直接改任务书）：\n'
[ -s "$TMPD/allow" ] || printf '  ! 改动范围·允许改 未给（--allow）\n'
[ -s "$TMPD/outscope" ] || printf '  ! 改动范围·不在范围 未给（--out-scope）\n'
[ -s "$TMPD/redline" ] || printf '  ! 红线 用了角色卡默认禁止事项（--redline 可覆盖）\n'
[ "$ACCEPT_CMD" = "true" ] && printf '  ! 验收命令是占位 true（--accept-cmd 给真实命令）\n'
[ "$ACCEPT_FORM" = "清单型" ] && printf '  ! 验收形态清单型的检查项是占位（派发者需在任务书里补可核对项）\n'

printf '\n下一步：\n'
printf '  执行者开工：%s --whoami %s\n' "$CMD" "$DEV"
printf '  看全局：%s --ids\n' "$CMD"

if [ "$RUN_CHECK" -eq 1 ]; then
  printf '\n== 派发后全量自检 ==\n'
  set -- --project-root "$PROJECT_ROOT" --manifest "$MANIFEST"
  [ -n "$ROOT_OVERRIDE" ] && set -- "$@" --root "$ROOT_OVERRIDE"
  sh "$PROTO_DIR/tools/collab-check.sh" "$@"
  exit $?
fi
exit 0
