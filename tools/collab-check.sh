#!/bin/sh
# collab-check.sh —— 协作协议检查器（协议 v1.0.0）
#
# 零依赖：POSIX sh + awk。不读任何语言的项目清单，不依赖第三方库。
# 输出自解释：失败时直接打印「哪个文件 / 哪一行 / 缺什么 / 该补什么格式」。
# 红即阻塞（D1 + D11）：全量模式红 → 不得汇报完成；提示（!）与需迁移（→）不阻塞。
#
# 用法：
#   sh collab-check.sh                        全量（收尾自检）
#   sh collab-check.sh --whoami <执行者ID>     开场自发现（输出权威复述行）
#   sh collab-check.sh --selftest             检查器自测（内置 fixture，防止被改坏后永远绿）
#   可选：--manifest <路径>  --project-root <路径>  --root <协作根>
#
# 退出码：0 绿（可含提示 / 需迁移）｜1 红｜2 用法或环境错误

set -u

PROTO_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P) || exit 2
PROTO_VERSION=$(tr -d ' \t\r\n' < "$PROTO_DIR/VERSION" 2>/dev/null || printf 'unknown')

# 没有 awk 的环境（如 Windows）：转交给 python3 标准库备选实现，断言集 / 输出 / 退出码一致
if ! command -v awk >/dev/null 2>&1; then
  if command -v python3 >/dev/null 2>&1 && [ -f "$PROTO_DIR/tools/collab-check.py" ]; then
    exec python3 "$PROTO_DIR/tools/collab-check.py" "$@"
  fi
  printf '✗ 本机没有 awk，也没有 python3 备选实现（%s），无法运行检查器\n' "$PROTO_DIR/tools/collab-check.py" >&2
  exit 2
fi

MODE=full
WHOAMI_ID=""
MANIFEST=""
PROJECT_ROOT=""
ROOT_OVERRIDE=""

usage() {
  cat <<'USAGE'
用法：
  sh collab-check.sh                      全量（收尾自检）
  sh collab-check.sh --whoami <执行者ID>   开场自发现
  sh collab-check.sh --selftest           检查器自测（内置 fixture）
  sh collab-check.sh --ids               列出当前身份与任务（不知道 ID 时先用它）
  可选：--manifest <路径>  --project-root <路径>  --root <协作根>
退出码：0 绿（含提示 / 需迁移）｜1 红｜2 用法或环境错误
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --whoami)
      [ $# -ge 2 ] || { printf '✗ --whoami 需要执行者ID\n' >&2; exit 2; }
      MODE=whoami; WHOAMI_ID=$2; shift 2 ;;
    --selftest) MODE=selftest; shift ;;
    --ids) MODE=ids; shift ;;
    --manifest) MANIFEST=${2:-}; shift 2 ;;
    --project-root) PROJECT_ROOT=${2:-}; shift 2 ;;
    --root) ROOT_OVERRIDE=${2:-}; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) printf '✗ 未知参数：%s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done

TAB=$(printf '\t')
RED=0; WARN=0; MIG=0

TMP=$(mktemp -d 2>/dev/null) || TMP="${TMPDIR:-/tmp}/collab-check.$$"
mkdir -p "$TMP" || exit 2
trap 'rm -rf "$TMP"' EXIT
trap 'exit 2' INT TERM

FIND="$TMP/find.txt"
: > "$FIND"

f_hdr()  { printf 'HDR%s%s\n'  "$TAB" "$*" >> "$FIND"; }
f_ok()   { printf 'OK%s%s\n'   "$TAB" "$*" >> "$FIND"; }
f_bad()  { printf 'BAD%s%s\n'  "$TAB" "$*" >> "$FIND"; }
f_warn() { printf 'WARN%s%s\n' "$TAB" "$*" >> "$FIND"; }
f_mig()  { printf 'MIG%s%s\n'  "$TAB" "$*" >> "$FIND"; }

# 容忍编码差异：去 BOM、忽略行尾 CR（FR8）
AWK_PRE='FNR==1{ if (substr($0,1,3)=="\357\273\277") $0=substr($0,4) } { sub(/\r$/,"") }'
AWK_LIB='
function trim(s){ gsub(/^[ \t]+|[ \t]+$/,"",s); return s }
function hlevel(s,   i,n){ if (substr(s,1,1)!="#") return 0; n=0; for(i=1;i<=length(s);i++){ if (substr(s,i,1)=="#") n++; else break } return n }
function htext(s){ s=trim(s); sub(/^#+[ \t]*/,"",s); return s }
function cell(c,name){ return (name in COL) ? c[COL[name]] : "" }
function signid(s,   m,p,n,id){ if (s=="") return ""; if (match(s,SRE)){ m=substr(s,RSTART,RLENGTH); n=split(m,p,/[:：]/); id=p[n]; gsub(/[ \t]/,"",id); return id } return "" }
function ready(dep,   i,n,d,idx){ if (dep=="" || dep=="none") return 1
  n=split(dep,d,/[ ,，、]+/); for(i=1;i<=n;i++){ if (d[i]=="") continue
    idx=SIDX[d[i]]; if (idx==0) return 0
    if (SSTAT[idx]!="已完成") return 0
    if (signid(SSIGN[idx])!=SVID[idx]) return 0 }
  return 1 }
'
AWK_ALL="$AWK_PRE$AWK_LIB"

# ---------------------------------------------------------------- 清单

parse_manifest() {
  awk "$AWK_ALL"'
  /^[ \t]*#/ { next }
  /^[A-Za-z_][A-Za-z_]*[ \t]*:/ {
    line=trim($0); i=index(line,":"); k=trim(substr(line,1,i-1)); v=trim(substr(line,i+1))
    if (k=="SIGN") {
      n=split(v,a,"#"); f=a[1]; rest=(n>1 ? a[2] : "*"); t="block"
      if (index(rest,"=")>0) { m=split(rest,b,"="); rest=b[1]; t=b[2] }
      print "SIGN" "\t" f "\t" rest "\t" t
    } else print k "\t" v
  }' "$1"
}

load_manifest() {
  if [ ! -f "$MANIFEST" ]; then
    f_bad "受约束文件清单不存在：$MANIFEST（协议要求项目侧 .iamdb/collab-files.txt；模板见 $PROTO_DIR/templates/collab-files.txt）"
    return 1
  fi
  parse_manifest "$MANIFEST" > "$TMP/m.tsv" || return 1
  MVER=$(awk -F"$TAB" '$1=="PROTOCOL_VERSION"{print $2; exit}' "$TMP/m.tsv")
  MROOT=$(awk -F"$TAB" '$1=="COLLAB_ROOT"{print $2; exit}' "$TMP/m.tsv")
  SIGN_RE=$(awk -F"$TAB" '$1=="SIGN_RE"{print $2; exit}' "$TMP/m.tsv")
  MAX_LINES=$(awk -F"$TAB" '$1=="MAX_LINES"{print $2; exit}' "$TMP/m.tsv")
  [ -n "$MAX_LINES" ] || MAX_LINES=2000
  awk -F"$TAB" '$1=="FILE"{print $2}'       "$TMP/m.tsv" > "$TMP/file.globs"
  awk -F"$TAB" '$1=="NONJUDGE"{print $2}'   "$TMP/m.tsv" > "$TMP/nonjudge.globs"
  awk -F"$TAB" '$1=="MUST_READ"{print $2}'  "$TMP/m.tsv" > "$TMP/mustread.txt"
  awk -F"$TAB" '$1=="IGNORE_COPY"{print $2}' "$TMP/m.tsv" > "$TMP/ignore.globs"
  awk -F"$TAB" '$1=="SIGN"{print $2 "\t" $3 "\t" $4}' "$TMP/m.tsv" > "$TMP/sign.tsv"

  [ -n "$MVER" ]     && f_ok "清单声明 PROTOCOL_VERSION=$MVER" \
                     || f_bad "清单缺 PROTOCOL_VERSION（补：PROTOCOL_VERSION: $PROTO_VERSION）"
  [ -n "$SIGN_RE" ]  && f_ok "清单声明署名正则 SIGN_RE" \
                     || f_bad "清单缺 SIGN_RE（补：SIGN_RE: 完成者 */ *实施者: *[A-Za-z0-9_.-]+）"
  [ -n "$MROOT" ]    && f_ok "清单声明 COLLAB_ROOT=$MROOT" \
                     || f_warn "清单未声明 COLLAB_ROOT，将走兜底 <git common dir>/collab"
  nsig=$(wc -l < "$TMP/sign.tsv" | tr -d ' ')
  if [ "$nsig" -ge 3 ]; then f_ok "署名落点 $nsig 处（要求最少 3 处）"
  else f_bad "署名落点只有 $nsig 处，少于 3 处（plan 状态表 / plan 变更记录 / 验收表小节）"; fi
  if [ -n "$MVER" ] && [ "$MVER" != "$PROTO_VERSION" ]; then
    f_mig "清单 PROTOCOL_VERSION=$MVER ≠ 协议单元 VERSION=$PROTO_VERSION；迁移动作：把清单与全部任务书头信息的 协议版本 改为 $PROTO_VERSION，并在 plan 变更记录追加署名事件"
  fi
  return 0
}

# ---------------------------------------------------------------- 协作根

resolve_root() {
  if [ -n "$ROOT_OVERRIDE" ]; then SRC="--root 参数"; CAND="$ROOT_OVERRIDE"
  elif [ -n "${COLLAB_ROOT:-}" ]; then SRC="环境变量 COLLAB_ROOT"; CAND="$COLLAB_ROOT"
  elif [ -n "${MROOT:-}" ]; then SRC="清单声明"; CAND="$MROOT"
  else
    SRC="兜底 <git common dir>/collab"
    GD=$(git -C "$PROJECT_ROOT" rev-parse --git-common-dir 2>/dev/null || printf '')
    [ -n "$GD" ] || GD="$PROJECT_ROOT/.git"
    case "$GD" in /*) CAND="$GD/collab" ;; *) CAND="$PROJECT_ROOT/$GD/collab" ;; esac
  fi
  case "$CAND" in /*) ABS="$CAND" ;; *) ABS="$PROJECT_ROOT/$CAND" ;; esac
  if [ -d "$ABS" ]; then
    COLLAB_REAL=$(CDPATH= cd -- "$ABS" && pwd -P)
    f_ok "协作根 = $COLLAB_REAL（来源：$SRC）"
  else
    COLLAB_REAL=""
    f_bad "协作根不存在：$ABS（来源：$SRC）；按 FR28 冷启动建协作根骨架"
  fi
}

check_copies() {
  [ -n "$COLLAB_REAL" ] || return 0
  : > "$TMP/copies.txt"
  # 协议单元自带的 templates/*.md 是模板源，不是协作文件副本，豁免
  find "$PROJECT_ROOT" \
    \( -name .git -o -name node_modules -o -path "$COLLAB_REAL" -o -path "$PROTO_DIR" \) -prune -o \
    \( -name plan.md -o -name acceptance.md -o -name status.log -o -name dispatch.md \
       -o \( -type d -name tasks \) \) -print 2>/dev/null > "$TMP/copies.txt"
  while IFS= read -r p; do
    [ -n "$p" ] || continue
    rel=${p#"$PROJECT_ROOT"/}
    skip=0
    while IFS= read -r g; do
      [ -n "$g" ] || continue
      case "$rel" in $g) skip=1 ;; esac
    done < "$TMP/ignore.globs"
    [ "$skip" -eq 1 ] && continue
    f_bad "协作根外存在协作文件副本：$rel（副本禁令 FR20；删掉它，或在清单加 IGNORE_COPY: $rel）"
  done < "$TMP/copies.txt"
  [ -s "$TMP/copies.txt" ] || f_ok "协作根外无协作文件副本"
}

check_worktrees() {
  command -v git >/dev/null 2>&1 || return 0
  git -C "$PROJECT_ROOT" rev-parse --git-common-dir >/dev/null 2>&1 || return 0
  git -C "$PROJECT_ROOT" worktree list --porcelain 2>/dev/null \
    | awk '/^worktree /{print substr($0,10)}' > "$TMP/wt.txt"
  [ -s "$TMP/wt.txt" ] || return 0
  : > "$TMP/wtfind.txt"
  while IFS= read -r wt; do
    [ -n "$wt" ] || continue
    [ "$wt" = "$PROJECT_ROOT" ] && continue
    mf="$wt/.iamdb/collab-files.txt"
    if [ ! -f "$mf" ]; then
      printf 'WARN%s%s\n' "$TAB" "worktree $wt 没有 .iamdb/collab-files.txt，无法核对协作根一致性" >> "$TMP/wtfind.txt"
      continue
    fi
    r=$(parse_manifest "$mf" | awk -F"$TAB" '$1=="COLLAB_ROOT"{print $2; exit}')
    [ -n "$r" ] || { printf 'WARN%s%s\n' "$TAB" "worktree $wt 的清单未声明 COLLAB_ROOT" >> "$TMP/wtfind.txt"; continue; }
    case "$r" in /*) a="$r" ;; *) a="$wt/$r" ;; esac
    if [ -d "$a" ]; then real=$(CDPATH= cd -- "$a" && pwd -P); else real="<不存在:$a>"; fi
    if [ "$real" != "$COLLAB_REAL" ]; then
      printf 'BAD%s%s\n' "$TAB" "worktree $wt 解析到的协作根是 $real，与本窝 $COLLAB_REAL 不一致（有人在某窝自建了副本）" >> "$TMP/wtfind.txt"
    else
      printf 'OK%s%s\n' "$TAB" "worktree $wt 解析到同一协作根" >> "$TMP/wtfind.txt"
    fi
  done < "$TMP/wt.txt"
  cat "$TMP/wtfind.txt" >> "$FIND"
}

# ---------------------------------------------------------------- 解析

expand_globs() {
  : > "$TMP/expanded.txt"
  while IFS= read -r g; do
    [ -n "$g" ] || continue
    for f in "$1"/$g; do
      [ -e "$f" ] && printf '%s\n' "$f" >> "$TMP/expanded.txt"
    done
  done < "$2"
}

classify_files() {
  PLAN=""; ACCEPT=""; DISPATCH=""; STATUSLOG=""
  : > "$TMP/tasks.txt"; : > "$TMP/briefs.txt"
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    b=$(basename "$f")
    case "$b" in
      *.brief.md) printf '%s\n' "$f" >> "$TMP/briefs.txt" ;;
      plan.md) PLAN="$f" ;;
      acceptance.md) ACCEPT="$f" ;;
      dispatch.md) DISPATCH="$f" ;;
      status.log) STATUSLOG="$f" ;;
      *.md) case "$f" in */tasks/*) printf '%s\n' "$f" >> "$TMP/tasks.txt" ;; esac ;;
    esac
  done < "$TMP/expanded.txt"
}

parse_task_header() {
  awk -v path="$1" "$AWK_ALL"'
  BEGIN{
    n=split("任务号 标题 执行者ID 角色 验收者ID 工作区 前置依赖 截止时间 状态 协议版本 署名要求 发布环境 发布窗口 回滚方式",F," ")
    for(i=1;i<=n;i++) K[F[i]]=1
    m=split("任务号 标题 执行者ID 角色 验收者ID 工作区 前置依赖 截止时间 状态 协议版本 署名要求",R," ")
  }
  { line=trim($0); i=index(line,":"); j=index(line,"："); if (i==0 || (j>0 && j<i)) i=j
    if (i>1) { k=trim(substr(line,1,i-1))
      if ((k in K) && !(k in S)) { S[k]=1; V[k]=trim(substr(line,i+1)) } } }
  END{
    miss=""; for(i=1;i<=m;i++) if (!(R[i] in V)) miss=miss R[i] " "
    printf "T\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n", path, V["任务号"], V["标题"], V["执行者ID"], V["角色"], V["验收者ID"], V["工作区"], V["前置依赖"], V["截止时间"], V["状态"], V["协议版本"]
    dmiss=""; if (V["角色"]=="运维部署") { if (V["发布环境"]=="") dmiss=dmiss "发布环境 "; if (V["发布窗口"]=="") dmiss=dmiss "发布窗口 "; if (V["回滚方式"]=="") dmiss=dmiss "回滚方式 " }
    printf "DEPLOY\t%s\t%s\n", path, dmiss
    printf "MISS\t%s\t%s\n", path, miss
  }' "$1"
}

parse_state_table() {
  awk "$AWK_ALL"'
  { l=hlevel($0)
    if (l>0) { inb=(index(htext($0),"状态表")>0); hdr=0; next }
    if (inb && $0 ~ /^[ \t]*\|/) {
      n=split($0,c,"|"); if (n<3) next
      for(i=2;i<n;i++) c[i]=trim(c[i])
      if (c[2] ~ /^[-: ]+$/) next
      if (!hdr) { for(i=2;i<n;i++) COL[c[i]]=i; hdr=1
                  printf "SHDR"; for(i=2;i<n;i++) printf "\t%s", c[i]; printf "\n"; next }
      printf "S\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n", cell(c,"任务号"), cell(c,"状态"), cell(c,"执行者ID"), cell(c,"角色"), cell(c,"验收者ID"), cell(c,"日期"), cell(c,"署名")
    } }' "$1"
}

parse_roster() {
  awk "$AWK_ALL"'
  BEGIN{ inb=0 }
  { l=hlevel($0)
    if (l>0) { inb=(index(htext($0),"名册登记")>0); next }
    if (!inb) next
    line=trim($0); if (line=="") next
    if (substr(line,1,3)!="角色=") next
    gsub(/｜/,"|",line)
    n=split(line,f,"|"); delete V
    for(i=1;i<=n;i++){ p=index(f[i],"="); if (p>0) { k=trim(substr(f[i],1,p-1)); V[k]=trim(substr(f[i],p+1)) } }
    miss=""; split("角色 ID 任务 任务书 工作区 前置 收尾命令 署名",R," ")
    for(i=1;i<=8;i++) if (!(R[i] in V)) miss=miss R[i] " "
    if (miss!="") { printf "RBAD\t%s\t缺字段：%s\n", line, miss; next }
    printf "R\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n", V["角色"], V["ID"], V["任务"], V["任务书"], V["工作区"], V["前置"], V["收尾命令"], V["署名"], V["在岗"], V["绑定"]
  }' "$1"
}

parse_dispatch() {
  awk "$AWK_ALL"'
  { l=hlevel($0)
    if (l>0) { inb=(index(htext($0),"派发记录")>0); hdr=0; next }
    if (inb && $0 ~ /^[ \t]*\|/) {
      n=split($0,c,"|"); if (n<3) next
      for(i=2;i<n;i++) c[i]=trim(c[i])
      if (c[2] ~ /^[-: ]+$/) next
      if (!hdr) { for(i=2;i<n;i++) COL[c[i]]=i; hdr=1; next }
      printf "D\t%s\n", cell(c,"任务号")
    } }' "$1"
}

section_of() {
  awk -v key="$2" "$AWK_ALL"'
  { l=hlevel($0); if (l>0) { inb=(index(htext($0),key)>0); next } if (inb) print }' "$1"
}

# ---------------------------------------------------------------- 断言

check_must_read() {
  n=0
  while IFS= read -r p; do
    [ -n "$p" ] || continue
    n=$((n+1))
    if [ -e "$PROJECT_ROOT/$p" ]; then f_ok "必读文件存在：$p"
    else f_bad "必读文件不存在：$p（清单 MUST_READ 声明；补文件或从清单删掉该行）"; fi
  done < "$TMP/mustread.txt"
  [ "$n" -gt 0 ] || f_warn "清单未声明任何 MUST_READ（FR9 要求必读清单且必须存在）"
}

check_sign_points() {
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    file=$(printf '%s' "$line" | cut -f1)
    blk=$(printf '%s' "$line" | cut -f2)
    typ=$(printf '%s' "$line" | cut -f3)
    path="$COLLAB_REAL/$file"
    if [ ! -f "$path" ]; then f_bad "署名落点文件不存在：$file（清单 SIGN: $file#$blk=$typ）"; continue; fi
    case "$typ" in
      rows-done|rows-all)
        awk -v blk="$blk" -v typ="$typ" -v sre="$SIGN_RE" -v file="$file" "$AWK_ALL"'
        BEGIN{ inb=0; hdr=0; nrow=0; bad=0 }
        { l=hlevel($0)
          if (l>0) { inb=(index(htext($0),blk)>0); hdr=0; next }
          if (inb && $0 ~ /^[ \t]*\|/) {
            n=split($0,c,"|"); if (n<3) next
            for(i=2;i<n;i++) c[i]=trim(c[i])
            if (c[2] ~ /^[-: ]+$/) next
            if (!hdr) { for(i=2;i<n;i++) COL[c[i]]=i; hdr=1
                        if (typ=="rows-done" && !("状态" in COL)) { printf "BAD\t%s：标题含「%s」的表格缺「状态」列\n", file, blk; bad++ }
                        next }
            nrow++
            if (typ=="rows-all") { if ($0 !~ sre) { printf "BAD\t%s：变更记录行缺署名（应补 %s）：%s\n", file, sre, trim($0); bad++ } }
            else { st=cell(c,"状态"); if (st=="已完成" || st=="待验收") { if ($0 !~ sre) { printf "BAD\t%s：状态为「%s」的行缺署名（应补 %s）：%s\n", file, st, sre, trim($0); bad++ } } }
          } }
        END{ if (nrow==0) printf "BAD\t%s：找不到标题含「%s」的表格行\n", file, blk
              else if (bad==0) printf "OK\t%s#%s（%s）%d 行全部合规\n", file, blk, typ, nrow }' "$path" >> "$FIND"
        ;;
      blocks-h3|blocks-h2)
        want=3; [ "$typ" = "blocks-h2" ] && want=2
        awk -v want="$want" -v sre="$SIGN_RE" -v file="$file" "$AWK_ALL"'
        BEGIN{ open=0; has=0; n=0; bad=0; title="" }
        { l=hlevel($0)
          if (l>0) {
            if (open) { n++; if (!has) { printf "BAD\t%s：小节「%s」内缺署名（应补 %s）\n", file, title, sre; bad++ } open=0 }
            if (l==want) { open=1; has=0; title=htext($0) }
            next }
          if (open && $0 ~ sre) has=1 }
        END{ if (open) { n++; if (!has) { printf "BAD\t%s：小节「%s」内缺署名（应补 %s）\n", file, title, sre; bad++ } }
              if (n==0) printf "WARN\t%s：没有 h%d 小节，署名落点无对象\n", file, want
              else if (bad==0) printf "OK\t%s（%s）%d 个小节全部含署名\n", file, (want==3?"blocks-h3":"blocks-h2"), n }' "$path" >> "$FIND"
        ;;
      *) f_warn "未知署名断言类型：$typ（清单 SIGN: $file#$blk=$typ；支持 rows-done / rows-all / blocks-h3 / blocks-h2）" ;;
    esac
  done < "$TMP/sign.tsv"
}

check_join() {
  {
    printf '#R\n'; [ -n "$PLAN" ] && parse_roster "$PLAN"
    printf '#T\n'; while IFS= read -r f; do [ -n "$f" ] && parse_task_header "$f"; done < "$TMP/tasks.txt"
    printf '#S\n'; [ -n "$PLAN" ] && parse_state_table "$PLAN"
    printf '#D\n'; [ -n "$DISPATCH" ] && parse_dispatch "$DISPATCH"
  } > "$TMP/join.txt" 2>/dev/null

  awk -v mver="$MVER" -v sre="$SIGN_RE" -v hasdisp="$([ -n "$DISPATCH" ] && printf 1 || printf 0)" "$AWK_ALL"'
  BEGIN{ sec=""; SRE=sre; nt=0; ns=0; nr=0; bad=0 }
  /^#R$/ { sec="R"; next }
  /^#T$/ { sec="T"; next }
  /^#S$/ { sec="S"; next }
  /^#D$/ { sec="D"; next }
  sec=="R" {
    if ($1=="R") { n=split($0,f,"\t"); id=f[3]; nr++
      RID[id]=1; RROLE[id]=f[2]; RTASK[id]=f[4]; RWT[id]=f[6]; RON[id]=f[10]
      if (f[10]=="进行中" || f[10]=="待验收") RONCNT[id]++
      RCNT[id]++ }
    else if ($1=="RBAD") { n=split($0,f,"\t"); printf "BAD\t名册登记行格式不符（%s）：%s\n", f[3], f[2] }
    next }
  sec=="T" {
    if ($1=="T") { n=split($0,f,"\t"); t=++nt
      TP[t]=f[2]; TN[t]=f[3]; TEID[t]=f[5]; TROLE[t]=f[6]; TVID[t]=f[7]; TWT[t]=f[8]
      TDEP[t]=f[9]; TSTAT[t]=f[11]; TPV[t]=f[12]; TIDX[f[3]]=t }
    else if ($1=="MISS") { n=split($0,f,"\t"); if (f[3]!="") printf "BAD\t任务书头信息缺字段（%s）：%s\n", f[2], f[3] }
    else if ($1=="DEPLOY") { n=split($0,f,"\t"); if (f[3]!="") printf "BAD\t部署类任务缺头信息（%s）：%s\n", f[2], f[3] }
    next }
  sec=="S" {
    if ($1=="S") { n=split($0,f,"\t"); s=++ns
      SN[s]=f[2]; SSTAT[s]=f[3]; SEID[s]=f[4]; SROLE[s]=f[5]; SVID[s]=f[6]; SDATE[s]=f[7]; SSIGN[s]=f[8]
      SIDX[f[2]]=s }
    else if ($1=="SHDR") { n=split($0,f,"\t"); miss=""
      split("任务号 状态 执行者ID 角色 验收者ID 日期 署名",R," ")
      for(i=1;i<=7;i++){ hit=0; for(j=2;j<=n;j++) if (f[j]==R[i]) hit=1; if (!hit) miss=miss R[i] " " }
      if (miss!="") printf "BAD\t状态表缺列：%s（列名一字不差）\n", miss
      else printf "OK\t状态表列齐全\n" }
    next }
  sec=="D" { if ($1=="D") { n=split($0,f,"\t"); DISP[f[2]]=1 } next }
  END{
    for (t=1;t<=nt;t++) {
      if (!(TEID[t] in RID)) {
        if (TSTAT[t]=="待派发" || TSTAT[t]=="已派发") printf "WARN\t任务书 %s 的执行者ID %s 尚未登记：等该 worker 首次 init 自注册（开工后仍未登记即红）\n", TN[t], TEID[t]
        else printf "BAD\t任务书 %s 的执行者ID %s 不在名册登记里（已开工的任务必须已自注册）\n", TN[t], TEID[t] }
      else if (TSTAT[t]!="待派发" && TSTAT[t]!="已派发") {
             if (RROLE[TEID[t]]!=TROLE[t]) printf "BAD\t角色不一致：任务书 %s 写 %s，名册登记 %s 写 %s\n", TN[t], TROLE[t], TEID[t], RROLE[TEID[t]]
             if (RWT[TEID[t]]!=TWT[t]) printf "BAD\t工作区不一致：任务书 %s 写「%s」，名册登记 %s 写「%s」\n", TN[t], TWT[t], TEID[t], RWT[TEID[t]] }
      if (TVID[t]==TEID[t]) printf "BAD\t自验：任务书 %s 的验收者ID 与执行者ID 都是 %s\n", TN[t], TEID[t]
      else if (TVID[t]!="user" && !(TVID[t] in RID)) {
        if (TSTAT[t]=="已完成") printf "BAD\t任务书 %s 的验收者ID %s 不在名册（已完成的任务必须已自注册）\n", TN[t], TVID[t]
        else printf "WARN\t任务书 %s 的验收者ID %s 尚未登记：等验收者首次 init 自注册\n", TN[t], TVID[t] }
      if (!(TN[t] in SIDX)) printf "BAD\t任务书 %s 在状态表里没有对应行\n", TN[t]
      else { s=SIDX[TN[t]]
        if (SSTAT[s]!=TSTAT[t]) printf "BAD\t状态不一致：任务书 %s 写 %s，状态表写 %s\n", TN[t], TSTAT[t], SSTAT[s]
        if (SEID[s]!=TEID[t]) printf "BAD\t执行者ID 不一致：任务书 %s 写 %s，状态表写 %s\n", TN[t], TEID[t], SEID[s]
        if (SROLE[s]!=TROLE[t]) printf "BAD\t角色不一致：任务书 %s 写 %s，状态表写 %s\n", TN[t], TROLE[t], SROLE[s]
        if (SVID[s]!=TVID[t]) printf "BAD\t验收者ID 不一致：任务书 %s 写 %s，状态表写 %s\n", TN[t], TVID[t], SVID[s] }
      if (!ready(TDEP[t])) {
        if (TSTAT[t]=="进行中" || TSTAT[t]=="待验收") printf "BAD\t前置依赖未就绪却已开工：%s（前置：%s）\n", TN[t], TDEP[t]
        else printf "WARN\t前置依赖未就绪：%s（前置：%s），开工前必须就绪\n", TN[t], TDEP[t] }
      if (TPV[t]!=mver) printf "MIG\t任务书 %s 协议版本 %s ≠ 清单 %s；迁移动作：把头信息 协议版本 改为 %s 并在 plan 变更记录追加署名事件\n", TN[t], TPV[t], mver, mver
      if (hasdisp==1 && TSTAT[t]!="待派发" && !(TN[t] in DISP)) printf "BAD\t任务书 %s 在派发账本「派发记录」里没有对应行（FR12 要求可追溯）\n", TN[t]
    }
    for (s=1;s<=ns;s++) {
      if (!(SN[s] in TIDX)) printf "BAD\t状态表有 %s 但没有对应任务书文件（口头派发不算派发，FR4）\n", SN[s]
      if (SSTAT[s]!="待派发" && SSTAT[s]!="已派发" && SSTAT[s]!="进行中" && SSTAT[s]!="待验收" && SSTAT[s]!="已完成" && SSTAT[s]!="阻塞" && SSTAT[s]!="已取消")
        printf "BAD\t非法状态：%s = %s\n", SN[s], SSTAT[s]
      if (SSTAT[s]=="已完成") { id=signid(SSIGN[s])
        if (id=="") printf "BAD\t已完成行缺署名：%s\n", SN[s]
        else if (id!=SVID[s]) printf "BAD\t已完成行的署名 ID %s ≠ 验收者ID %s：%s\n", id, SVID[s], SN[s] }
      if (SSTAT[s]=="进行中" || SSTAT[s]=="待验收") {
        if (!(SEID[s] in RID)) printf "BAD\t在跑的 ID %s 没有名册登记行（%s）\n", SEID[s], SN[s]
        else if (RTASK[SEID[s]]!=SN[s]) printf "BAD\t名册登记的任务 %s 与状态表 %s 不一致（ID %s 在岗）\n", RTASK[SEID[s]], SN[s], SEID[s] }
      key=SDATE[s] "|" SN[s] "|" SEID[s]; if (++DUP[key]>1) printf "WARN\t状态表疑似重复行（同日期+同任务+同ID）：%s\n", key
    }
    for (id in RCNT) if (RONCNT[id]>1) printf "BAD\tID %s 同时有 %d 条在岗登记（唯一在岗，FR31）\n", id, RONCNT[id]
    if (nt==0) printf "BAD\t没有任何任务书文件（FR4：所有任务都必须落成任务书）\n"
    if (ns==0) printf "BAD\t状态表没有任何任务行\n"
    printf "STAT\t%d\t%d\t%d\n", nt, ns, nr
  }' "$TMP/join.txt" > "$TMP/join.out"

  stat=$(awk -F"$TAB" '$1=="STAT"{print $2 " " $3 " " $4; exit}' "$TMP/join.out")
  jt=$(printf '%s' "$stat" | cut -d' ' -f1)
  js=$(printf '%s' "$stat" | cut -d' ' -f2)
  jr=$(printf '%s' "$stat" | cut -d' ' -f3)
  nbad=$(awk -F"$TAB" '$1=="BAD"' "$TMP/join.out" | wc -l | tr -d ' ')
  if [ "$nbad" -eq 0 ]; then
    f_ok "任务书 $jt 份 / 状态表 $js 行 / 名册 $jr 行：三方一致，无冲突"
  fi
  awk -F"$TAB" '$1!="STAT"' "$TMP/join.out" >> "$FIND"
}

check_status_log() {
  [ -n "$STATUSLOG" ] || { f_warn "没有 status.log（上报日志，FR19 旁路；缺了不阻塞完成判定）"; return 0; }
  awk "$AWK_ALL"'
  { line=trim($0); if (line=="") next
    n=split(line,f,"|")
    if (n!=6) { printf "BAD\tstatus.log 第 %d 行字段数=%d（应为 6：<ISO时间> | <执行者ID> | <任务号> | <阶段> | <进度或说明> | <阻塞原因或 ->）：%s\n", NR, n, line; next }
    for(i=1;i<=6;i++) f[i]=trim(f[i])
    if (f[1] !~ /^[0-9][0-9][0-9][0-9]-/) printf "BAD\tstatus.log 第 %d 行时间不是 ISO 格式：%s\n", NR, f[1]
    if (f[4]!="已派发" && f[4]!="进行中" && f[4]!="待验收" && f[4]!="已完成" && f[4]!="阻塞" && f[4]!="已取消")
      printf "WARN\tstatus.log 第 %d 行阶段「%s」不在状态机取值内（已派发/进行中/待验收/已完成/阻塞/已取消）\n", NR, f[4]
    if (++D[line]>1) printf "WARN\tstatus.log 重复上报行（幂等友好，不报错）：%s\n", line
    ok++ }
  END{ if (ok>0) printf "OK\tstatus.log %d 行格式合规\n", ok }' "$STATUSLOG" >> "$FIND"
}

check_briefs() {
  n=0
  while IFS= read -r b; do
    [ -n "$b" ] || continue
    n=$((n+1))
    task="${b%.brief.md}.md"
    if [ ! -f "$task" ]; then f_warn "派发上下文 $b 没有对应的任务书 $task（brief 不承载判据，缺了不阻塞）"; continue; fi
    want=$(cksum "$task" | awk '{printf "cksum=%s size=%s", $1, $2}')
    want=$(printf '%s' "$want" | tr -d ' \t')
    got=$(awk "$AWK_ALL"'
      { line=trim($0); i=index(line,":"); j=index(line,"："); if (i==0 || (j>0 && j<i)) i=j
        if (i>1) { k=trim(substr(line,1,i-1)); if (k=="任务书指纹" && !(k in S)) { S[k]=1; v=trim(substr(line,i+1)); gsub(/[ \t]/,"",v); print v } } }' "$b")
    if [ -z "$got" ]; then
      f_warn "派发上下文 $b 缺「任务书指纹」行（应写：任务书指纹: $want）"
    elif [ "$got" != "$want" ]; then
      f_warn "派发上下文可能过期：$b 的指纹 $got ≠ 任务书当前指纹 $want；需派发者复核（不判红）"
    else
      f_ok "派发上下文指纹与任务书同步：$(basename "$b")"
    fi
    hits=$(awk "$AWK_ALL"'/必须|不得|禁止/{ n++ } END{ printf "%d", n+0 }' "$b")
    if [ "$hits" -gt 0 ]; then
      f_warn "派发上下文 $b 出现 $hits 行判据类语句（必须 / 不得 / 禁止）；请人工核对是否已在任务书有出处 —— brief 不得新增判据"
    fi
  done < "$TMP/briefs.txt"
  [ "$n" -gt 0 ] || f_warn "没有任何派发上下文（tasks/*.brief.md）；非判据文件，缺了不阻塞开工"
}

check_volume() {
  while IFS= read -r f; do
    [ -f "$f" ] || continue
    ln=$(wc -l < "$f" | tr -d ' ')
    if [ "$ln" -gt "$MAX_LINES" ]; then
      f_warn "文件超长（$ln 行 > MAX_LINES=$MAX_LINES）：${f#"$COLLAB_REAL"/}；大证据请外置到协作根外，共享文件只留路径 + 摘要 + 生成命令（FR34）"
    fi
  done < "$TMP/expanded.txt"
}

# ---------------------------------------------------------------- 报告

report() {
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    p=${line%%"$TAB"*}; msg=${line#*"$TAB"}
    case "$p" in
      HDR) printf '\n== %s ==\n' "$msg" ;;
      OK)  printf '✓ %s\n' "$msg" ;;
      BAD) printf '✗ %s\n' "$msg"; RED=$((RED+1)) ;;
      WARN) printf '! %s\n' "$msg"; WARN=$((WARN+1)) ;;
      MIG) printf '→ 需迁移：%s\n' "$msg"; MIG=$((MIG+1)) ;;
    esac
  done < "$FIND"
  printf '\n== 结论 ==\n'
  printf '红 %d ｜ 提示 %d ｜ 需迁移 %d\n' "$RED" "$WARN" "$MIG"
  if [ "$RED" -eq 0 ]; then
    printf '绿灯：可以进入「待验收」（提示与需迁移不阻塞）\n'
    return 0
  fi
  printf '红灯：不得汇报完成，按上面每条 ✗ 的修复动作改到绿（D1 + D11）\n'
  return 1
}

# ---------------------------------------------------------------- 模式

run_full() {
  printf '== 协作协议检查 v%s ==\n' "$PROTO_VERSION"
  printf '协议单元：%s\n' "$PROTO_DIR"
  printf '项目根：%s\n' "$PROJECT_ROOT"
  printf '清单：%s\n' "$MANIFEST"

  f_hdr "清单与环境"
  load_manifest || { report; return 1; }

  f_hdr "协作根"
  resolve_root
  check_copies
  check_worktrees
  [ -n "$COLLAB_REAL" ] || { report; return 1; }

  f_hdr "受约束文件"
  expand_globs "$COLLAB_REAL" "$TMP/file.globs"
  classify_files
  [ -n "$PLAN" ]   && f_ok "状态文件：${PLAN#"$COLLAB_REAL"/}"   || f_bad "找不到 plan.md（清单 FILE 声明；骨架见 $PROTO_DIR/templates/plan.md）"
  [ -n "$ACCEPT" ] && f_ok "验收表：${ACCEPT#"$COLLAB_REAL"/}"   || f_bad "找不到 acceptance.md（骨架见 $PROTO_DIR/templates/acceptance.md）"
  [ -n "$DISPATCH" ] && f_ok "派发账本：${DISPATCH#"$COLLAB_REAL"/}" || f_warn "找不到 dispatch.md（FR23 派发账本；缺了无法追溯派发记录）"
  [ -n "$STATUSLOG" ] && f_ok "上报日志：${STATUSLOG#"$COLLAB_REAL"/}"
  nt=$(wc -l < "$TMP/tasks.txt" | tr -d ' '); f_ok "任务书 $nt 份"
  check_must_read

  f_hdr "任务书 / 状态表 / 名册（三方一致）"
  check_join

  f_hdr "署名落点"
  check_sign_points

  f_hdr "上报日志"
  check_status_log

  f_hdr "派发上下文（非判据）"
  check_briefs

  f_hdr "体积"
  check_volume

  report
}

run_whoami() {
  printf '== whoami：%s ==\n' "$WHOAMI_ID"
  load_manifest >/dev/null 2>&1 || true
  [ -f "$MANIFEST" ] || { printf '✗ 清单不存在：%s\n' "$MANIFEST"; return 1; }
  parse_manifest "$MANIFEST" > "$TMP/m.tsv"
  MVER=$(awk -F"$TAB" '$1=="PROTOCOL_VERSION"{print $2; exit}' "$TMP/m.tsv")
  MROOT=$(awk -F"$TAB" '$1=="COLLAB_ROOT"{print $2; exit}' "$TMP/m.tsv")
  SIGN_RE=$(awk -F"$TAB" '$1=="SIGN_RE"{print $2; exit}' "$TMP/m.tsv")
  MAX_LINES=$(awk -F"$TAB" '$1=="MAX_LINES"{print $2; exit}' "$TMP/m.tsv"); [ -n "$MAX_LINES" ] || MAX_LINES=2000
  awk -F"$TAB" '$1=="FILE"{print $2}' "$TMP/m.tsv" > "$TMP/file.globs"
  awk -F"$TAB" '$1=="SIGN"{print $2 "\t" $3 "\t" $4}' "$TMP/m.tsv" > "$TMP/sign.tsv"
  awk -F"$TAB" '$1=="MUST_READ"{print $2}' "$TMP/m.tsv" > "$TMP/mustread.txt"
  awk -F"$TAB" '$1=="NONJUDGE"{print $2}' "$TMP/m.tsv" > "$TMP/nonjudge.globs"
  awk -F"$TAB" '$1=="IGNORE_COPY"{print $2}' "$TMP/m.tsv" > "$TMP/ignore.globs"

  RED=0
  resolve_root_quiet
  [ -n "$COLLAB_REAL" ] || { printf '✗ 协作根不存在，无法自发现\n'; return 1; }
  expand_globs "$COLLAB_REAL" "$TMP/file.globs"
  classify_files

  {
    printf '#R\n'; [ -n "$PLAN" ] && parse_roster "$PLAN"
    printf '#T\n'; while IFS= read -r f; do [ -n "$f" ] && parse_task_header "$f"; done < "$TMP/tasks.txt"
    printf '#S\n'; [ -n "$PLAN" ] && parse_state_table "$PLAN"
  } > "$TMP/join.txt" 2>/dev/null

  RES=$(awk -v id="$WHOAMI_ID" -v sre="$SIGN_RE" "$AWK_ALL"'
  BEGIN{ sec=""; SRE=sre; found=0 }
  /^#R$/ { sec="R"; next } /^#T$/ { sec="T"; next } /^#S$/ { sec="S"; next }
  sec=="R" { if ($1=="R") { n=split($0,f,"\t"); if (f[3]==id) { RROLE=f[2]; RTASK=f[4]; RBOOK=f[5]; RWT=f[6]; RON=f[10]; found=1 } } next }
  sec=="T" { if ($1=="T") { n=split($0,f,"\t")
      # 名册的「任务」优先：同一执行者残留多份任务书时不串号；名册没写任务才按执行者ID取第一份
      if (f[5]==id && (RTASK=="" || RTASK=="none" || f[3]==RTASK)) {
        if (RTASK=="" || RTASK=="none") {
          if (E_NUM=="") { E_PATH=f[2]; E_NUM=f[3]; E_ROLE=f[6]; E_VID=f[7]; E_WT=f[8]; E_DEP=f[9]; E_STAT=f[11] }
        } else { E_PATH=f[2]; E_NUM=f[3]; E_ROLE=f[6]; E_VID=f[7]; E_WT=f[8]; E_DEP=f[9]; E_STAT=f[11] }
      }
      if (f[7]==id) { V_PATH=f[2]; V_NUM=f[3]; V_ROLE=f[6]; V_EID=f[5]; V_WT=f[8]; V_DEP=f[9]; V_STAT=f[11] }
      if (f[3]==RTASK && RTASK!="" && RTASK!="none") { R_PATH=f[2]; R_NUM=f[3]; R_ROLE=f[6]; R_VID=f[7]; R_WT=f[8]; R_DEP=f[9]; R_STAT=f[11] }
    } next }
  sec=="S" { if ($1=="S") { n=split($0,f,"\t"); s=++ns; SN[s]=f[2]; SSTAT[s]=f[3]; SEID[s]=f[4]; SROLE[s]=f[5]; SVID[s]=f[6]; SSIGN[s]=f[8]; SIDX[f[2]]=s } next }
  END{
    if (!found) NEWID=1
    if (E_NUM!="")      { MODE="E"; TNUM=E_NUM; TPATH=E_PATH; TROLE=E_ROLE; TVID=E_VID; TWT=E_WT; TDEP=E_DEP; TSTAT=E_STAT; PROLE=TROLE }
    else if (V_NUM!="") { MODE="V"; TNUM=V_NUM; TPATH=V_PATH; TROLE=V_ROLE; TVID=id;     TWT=V_WT; TDEP=V_DEP; TSTAT=V_STAT; PROLE=RROLE; VEID=V_EID }
    else if (R_NUM!="") { MODE="R"; TNUM=R_NUM; TPATH=R_PATH; TROLE=R_ROLE; TVID=R_VID; TWT=R_WT; TDEP=R_DEP; TSTAT=R_STAT; PROLE=TROLE }
    else                { MODE="N"; PROLE=RROLE }
    # 绑定到已完成 / 已取消的任务 = 旧绑定，按「无任务」进入等待；名册指向它时才提示上一任务
    if (MODE!="N" && (TSTAT=="已完成" || TSTAT=="已取消")) {
      if (RTASK!="" && RTASK!="none") STALE=TNUM "（" TSTAT "）"
      MODE="N"; PROLE=RROLE }
    printf "MODE\t%s\nNEWID\t%d\n", MODE, NEWID
    printf "ROLE\t%s\nID\t%s\nTASK\t%s\nBOOK\t%s\nWT\t%s\n", PROLE, id, (MODE=="N"?RTASK:TNUM), (MODE=="N"?RBOOK:TPATH), (MODE=="N"?RWT:TWT)
    printf "DEP\t%s\nREADY\t%d\nSTAT\t%s\nVID\t%s\nSTALE\t%s\n", TDEP, ready(TDEP), TSTAT, TVID, STALE
    if (MODE=="N") { printf "NOTASK\t1\n" }
    else if (MODE=="V") { printf "VERIFY\t1\nEID\t%s\n", VEID }
    else {
      if (TNUM in SIDX) { s=SIDX[TNUM]
        printf "SSTAT\t%s\nSEID\t%s\nSROLE\t%s\nSVID\t%s\n", SSTAT[s], SEID[s], SROLE[s], SVID[s]
        if (SEID[s]!=id) printf "BAD\t执行者ID 不一致：状态表写 %s\n", SEID[s]
        if (SROLE[s]!=TROLE) printf "BAD\t角色不一致：任务书写 %s，状态表写 %s\n", TROLE, SROLE[s]
        if (SVID[s]!=TVID) printf "BAD\t验收者ID 不一致：任务书写 %s，状态表写 %s\n", TVID, SVID[s]
        if (SSTAT[s]!=TSTAT) printf "BAD\t状态不一致：任务书写 %s，状态表写 %s\n", TSTAT, SSTAT[s]
      } else printf "BAD\t状态表里没有 %s 的行\n", TNUM
      if (!NEWID && RROLE!=TROLE) printf "BAD\t角色不一致：名册登记写 %s，任务书写 %s\n", RROLE, TROLE
      if (!NEWID && RWT!=TWT) printf "BAD\t工作区不一致：名册登记写「%s」，任务书写「%s」\n", RWT, TWT
    }
  }' "$TMP/join.txt")

  g() { printf '%s' "$RES" | awk -F"$TAB" -v k="$1" '$1==k{print $2; exit}'; }
  role_of_prefix() {
    case "${1%-*}" in
      coord) printf '协调者' ;;
      pm) printf '产品经理' ;;
      arch) printf '软件架构师' ;;
      ux) printf 'UX 设计者' ;;
      dev) printf '开发者' ;;
      verify) printf '验证者' ;;
      review) printf '评审者' ;;
      ops) printf '运维部署' ;;
      chore) printf '打杂' ;;
      doc) printf '文档' ;;
      user|cs) printf '用户代表 / 客服' ;;
      *) printf '' ;;
    esac
  }
  ROLE=$(g ROLE); TASK=$(g TASK); BOOK=$(g BOOK); WT=$(g WT)
  DEP=$(g DEP); READY=$(g READY); STAT=$(g STAT); VID=$(g VID)
  NEWID=$(g NEWID); [ -n "$WT" ] || WT=-
  # 未登记 ID 允许自注册：角色由 ID 前缀推断；前缀无效才拒绝（ID 必须由人指定）
  if [ "$NEWID" = "1" ] && [ -z "$ROLE" ]; then ROLE=$(role_of_prefix "$WHOAMI_ID"); fi
  if [ "$NEWID" = "1" ] && [ -z "$ROLE" ]; then
    printf '✗ 名册里没有 ID「%s」，且「%s」不是有效角色缩写——不得自封 ID；用 <角色缩写>-<序号>（见 ROLES.md），或找派发者确认\n' \
      "$WHOAMI_ID" "${WHOAMI_ID%-*}"
    return 1
  fi

  if [ "$(g NOTASK)" = "1" ]; then
    SIGNS=$(awk -F"$TAB" '{printf "%s#%s,", $1, $2}' "$TMP/sign.tsv" | sed 's/,$//')
    CMD="sh $PROTO_DIR/tools/collab-check.sh"
    case "$PROTO_DIR" in "$PROJECT_ROOT"/*) CMD="sh ${PROTO_DIR#"$PROJECT_ROOT"/}/tools/collab-check.sh" ;; esac
    [ "$NEWID" = "1" ] && printf '\n【自注册】该 ID 尚未在名册：把下面复述行原样落盘到 plan.md 的「名册登记」节 = 完成登记；同一 ID 只能有一行（重复登记会红）。\n'
    printf '\n【权威复述行 —— 原样落盘到 plan.md 的「名册登记」节】\n'
    printf '角色=%s｜ID=%s｜任务=none｜任务书=-｜工作区=%s｜前置=就绪｜收尾命令=%s｜署名=%s\n' \
      "$ROLE" "$WHOAMI_ID" "$WT" "$CMD" "$SIGNS"
    printf '\n【身份说明】\n'
    printf '该 ID 名下没有任务书：它是派发者 / 协调者，或执行者处于等待态（无任务时轮询任务表）。\n'
    [ -n "$(g STALE)" ] && printf '上一任务 %s 已收口，不再开工；等待新任务。\n' "$(g STALE)"
    printf -- '-- 派发者下一步 --\n'
    printf '   1) 写任务书 <协作根>/tasks/<任务号>.md（照 templates/task.md 填全 11 个头信息字段）\n'
    printf '   2) plan.md 状态表加一行；dispatch.md 派发记录记一行；执行者 / 验收者首次 init 时自注册（派发者不登记 worker）\n'
    printf '   3) 需要背景引导时另写 tasks/<任务号>.brief.md（不承载判据）\n'
    printf '收尾自检：%s\n' "$CMD"
    return 0
  fi

  # 验收者分支：ID 只在任务书的「验收者ID」里出现，不是执行者
  if [ "$(g VERIFY)" = "1" ]; then
    EID=$(g EID)
    if [ ! -f "$PROJECT_ROOT/$BOOK" ] && [ ! -f "$BOOK" ]; then
      printf '✗ 任务书文件不存在：%s —— 没有任务书文件不算派发\n' "$BOOK"
      return 1
    fi
    case "$BOOK" in "$PROJECT_ROOT"/*) BOOK="${BOOK#"$PROJECT_ROOT"/}" ;; esac
    READY_TXT=未就绪; [ "$READY" = "1" ] && READY_TXT=就绪
    SIGNS=$(awk -F"$TAB" '{printf "%s#%s,", $1, $2}' "$TMP/sign.tsv" | sed 's/,$//')
    CMD="sh $PROTO_DIR/tools/collab-check.sh"
    case "$PROTO_DIR" in "$PROJECT_ROOT"/*) CMD="sh ${PROTO_DIR#"$PROJECT_ROOT"/}/tools/collab-check.sh" ;; esac
    RELC="$COLLAB_REAL"
    case "$COLLAB_REAL" in "$PROJECT_ROOT"/*) RELC="${COLLAB_REAL#"$PROJECT_ROOT"/}" ;; esac

    [ "$NEWID" = "1" ] && printf '\n【自注册】该 ID 尚未在名册：把下面复述行原样落盘到 plan.md 的「名册登记」节 = 完成登记；同一 ID 只能有一行。\n'
    printf '\n【权威复述行 —— 原样落盘到 plan.md 的「名册登记」节】\n'
    printf '角色=%s｜ID=%s｜任务=%s｜任务书=%s｜工作区=%s｜前置=%s｜收尾命令=%s｜署名=%s\n' \
      "$ROLE" "$WHOAMI_ID" "$TASK" "$BOOK" "$WT" "$READY_TXT" "$CMD" "$SIGNS"

    printf '\n【你是验收者，不是执行者】\n'
    printf '被验收任务：%s ｜ 执行者：%s ｜ 当前状态：%s\n' "$TASK" "$EID" "$STAT"

    TB="$PROJECT_ROOT/$BOOK"
    printf -- '-- 验收命令 --\n'; section_of "$TB" "验收命令" | sed '/^$/d;s/^/   /'
    printf -- '-- 验收形态 --\n'; section_of "$TB" "验收形态" | sed '/^$/d;s/^/   /'
    printf -- '-- 红线 --\n';     section_of "$TB" "红线"     | sed '/^$/d;s/^/   /'

    printf '\n【验收步骤】\n'
    printf '   1) 独立跑上面的验收命令（不得替执行者署名；不得验收自己执行的任务）\n'
    printf '   2) 在 %s/acceptance.md 写「### %s」小节：结论 / 证据（路径 + 摘要 + 生成命令）/ 遗留项，\n' "$RELC" "$TASK"
    printf '      并署名 完成者 / 实施者:%s\n' "$WHOAMI_ID"
    printf '   3) plan.md 状态表把 %s 状态改「已完成」、署名列填 完成者 / 实施者:%s；变更记录追加一条署名事件\n' "$TASK" "$WHOAMI_ID"
    printf '   4) 跑全量检查到绿：%s\n' "$CMD"

    printf '\n【自检】\n'
    RED=0
    if [ "$READY" != "1" ]; then
      printf '✗ 前置依赖未就绪（%s）：停在「阻塞」，回报派发者\n' "$DEP"; RED=$((RED+1))
    else
      printf '✓ 前置依赖就绪\n'
    fi
    if [ "$EID" = "$WHOAMI_ID" ]; then
      printf '✗ 自验：%s 既是执行者又是验收者\n' "$WHOAMI_ID"; RED=$((RED+1))
    else
      printf '✓ 执行者 %s ≠ 验收者 %s\n' "$EID" "$WHOAMI_ID"
    fi
    while IFS= read -r p; do
      [ -n "$p" ] || continue
      if [ -e "$PROJECT_ROOT/$p" ]; then printf '✓ 清单必读文件存在：%s\n' "$p"
      else printf '✗ 清单必读文件不存在：%s（补文件，或让派发者改清单）\n' "$p"; RED=$((RED+1)); fi
    done < "$TMP/mustread.txt"
    printf '✓ 任务状态：%s（只有你的署名能推动「已完成」）\n' "$STAT"

    printf '\n【结论】\n'
    if [ "$RED" -eq 0 ]; then
      printf '可验收：按上面四步走\n'
      return 0
    fi
    printf '不可验收：按上面 ✗ 逐条处理\n'
    return 1
  fi

  if [ ! -f "$PROJECT_ROOT/$BOOK" ] && [ ! -f "$BOOK" ]; then
    printf '✗ 任务书文件不存在：%s —— 没有任务书文件不算派发，不得开工（FR4）\n' "$BOOK"
    return 1
  fi
  # 统一成「相对项目根」的路径，落盘进名册登记行才与派发者写法同构
  case "$BOOK" in "$PROJECT_ROOT"/*) BOOK="${BOOK#"$PROJECT_ROOT"/}" ;; esac

  READY_TXT=未就绪; [ "$READY" = "1" ] && READY_TXT=就绪
  SIGNS=$(awk -F"$TAB" '{printf "%s#%s,", $1, $2}' "$TMP/sign.tsv" | sed 's/,$//')
  CMD="sh $PROTO_DIR/tools/collab-check.sh"
  case "$PROTO_DIR" in "$PROJECT_ROOT"/*) CMD="sh ${PROTO_DIR#"$PROJECT_ROOT"/}/tools/collab-check.sh" ;; esac

  [ "$NEWID" = "1" ] && printf '\n【自注册】该 ID 尚未在名册：把下面复述行原样落盘到 plan.md 的「名册登记」节 = 完成登记；同一 ID 只能有一行。\n'
  printf '\n【权威复述行 —— 原样落盘到 plan.md 的「名册登记」节】\n'
  printf '角色=%s｜ID=%s｜任务=%s｜任务书=%s｜工作区=%s｜前置=%s｜收尾命令=%s｜署名=%s\n' \
    "$ROLE" "$WHOAMI_ID" "$TASK" "$BOOK" "$WT" "$READY_TXT" "$CMD" "$SIGNS"

  printf '\n【约束（来自任务书）】\n'
  TB="$PROJECT_ROOT/$BOOK"
  printf -- '-- 红线 --\n';   section_of "$TB" "红线"     | sed '/^$/d;s/^/   /'
  printf -- '-- 必读文件 --\n'; section_of "$TB" "必读文件" | sed '/^$/d;s/^/   /'
  printf -- '-- 验收命令 --\n'; section_of "$TB" "验收命令" | sed '/^$/d;s/^/   /'
  printf -- '-- 验收形态 --\n'; section_of "$TB" "验收形态" | sed '/^$/d;s/^/   /'

  printf '\n【自检】\n'
  if [ "$READY" != "1" ]; then
    printf '✗ 前置依赖未就绪（%s）：停在「阻塞」，回报派发者，不得抢跑（FR15）\n' "$DEP"
    RED=$((RED+1))
  else
    printf '✓ 前置依赖就绪\n'
  fi
  printf '%s\n' "$RES" | awk -F"$TAB" '$1=="BAD"{print "✗ " $2}'
  nb=$(printf '%s\n' "$RES" | awk -F"$TAB" '$1=="BAD"' | wc -l | tr -d ' ')
  RED=$((RED+nb))
  while IFS= read -r p; do
    [ -n "$p" ] || continue
    if [ -e "$PROJECT_ROOT/$p" ]; then printf '✓ 清单必读文件存在：%s\n' "$p"
    else printf '✗ 清单必读文件不存在：%s（补文件，或让派发者改清单）\n' "$p"; RED=$((RED+1)); fi
  done < "$TMP/mustread.txt"
  printf '✓ 任务状态：%s ｜ 验收者ID：%s\n' "$STAT" "$VID"

  printf '\n【结论】\n'
  if [ "$RED" -eq 0 ]; then
    printf '可开工：先把上面那行复述落盘到 plan.md 名册登记节，再动手（§4.3）\n'
    printf '收尾：%s\n' "$CMD"
    return 0
  fi
  printf '不可开工：按上面 ✗ 逐条处理（缺文件找派发者、前置未就绪转阻塞、三方不一致回报派发者）\n'
  return 1
}

resolve_root_quiet() {
  if [ -n "$ROOT_OVERRIDE" ]; then CAND="$ROOT_OVERRIDE"
  elif [ -n "${COLLAB_ROOT:-}" ]; then CAND="$COLLAB_ROOT"
  elif [ -n "${MROOT:-}" ]; then CAND="$MROOT"
  else
    GD=$(git -C "$PROJECT_ROOT" rev-parse --git-common-dir 2>/dev/null || printf '')
    [ -n "$GD" ] || GD="$PROJECT_ROOT/.git"
    case "$GD" in /*) CAND="$GD/collab" ;; *) CAND="$PROJECT_ROOT/$GD/collab" ;; esac
  fi
  case "$CAND" in /*) ABS="$CAND" ;; *) ABS="$PROJECT_ROOT/$CAND" ;; esac
  if [ -d "$ABS" ]; then COLLAB_REAL=$(CDPATH= cd -- "$ABS" && pwd -P); else COLLAB_REAL=""; fi
}

# ---------------------------------------------------------------- 自测

run_selftest() {
  printf '== 检查器自测（内置 fixture + 用例表）==\n'
  BASE="$TMP/fx"; mkdir -p "$BASE"
  sh "$PROTO_DIR/tools/selftest-fixture.sh" "$BASE/good" \
    || { printf '✗ fixture 构建失败：%s\n' "$PROTO_DIR/tools/selftest-fixture.sh"; return 1; }
  CASES="$PROTO_DIR/tools/selftest-cases.tsv"
  [ -f "$CASES" ] || { printf '✗ 用例表不存在：%s\n' "$CASES"; return 1; }
  fails=0

  # TAB 是 IFS 空白字符，连续 TAB 会被合并成一次分隔，空字段会丢；
  # 先用 awk 转成非空白分隔符（\037）再 read，空列才保得住。
  SEP=$(printf '\037')
  awk -F'\t' -v sep="$SEP" '
    { sub(/\r$/,"") }
    /^[ \t]*#/ { next }
    NF==0 { next }
    { out=""; for (i=1;i<=5;i++) out = out (i>1 ? sep : "") (i<=NF ? $i : ""); print out }
  ' "$CASES" > "$TMP/cases.txt"

  while IFS="$SEP" read -r name args want needle mutation; do
    case "${name:-}" in ''|\#*) continue ;; esac
    fx="$BASE/$name"
    if [ "$fx" != "$BASE/good" ]; then rm -rf "$fx"; cp -R "$BASE/good" "$fx"; fi
    if [ -n "${mutation:-}" ]; then
      ( cd "$fx" && FX="$fx" sh -c "$mutation" ) \
        || { printf '✗ %s：改坏动作执行失败\n' "$name"; fails=$((fails+1)); continue; }
    fi
    if [ -n "${args:-}" ]; then
      out=$(sh "$PROTO_DIR/tools/collab-check.sh" --project-root "$fx" --manifest "$fx/.iamdb/collab-files.txt" $args 2>&1)
    else
      out=$(sh "$PROTO_DIR/tools/collab-check.sh" --project-root "$fx" --manifest "$fx/.iamdb/collab-files.txt" 2>&1)
    fi
    rc=$?
    okflag=1
    [ "$rc" = "$want" ] || okflag=0
    if [ -n "${needle:-}" ]; then
      case "$needle" in
        !*) printf '%s' "$out" | grep -q -- "${needle#!}" && okflag=0 ;;
        *)  printf '%s' "$out" | grep -q -- "$needle" || okflag=0 ;;
      esac
    fi
    if [ "$okflag" -eq 1 ]; then
      printf '✓ %s（退出码 %s）\n' "$name" "$rc"
    else
      printf '✗ %s：期望退出码 %s%s，实际 %s\n' "$name" "$want" "${needle:+ 且输出含「$needle」}" "$rc"
      printf '%s\n' "$out" | sed 's/^/    | /'
      fails=$((fails+1))
    fi
  done < "$TMP/cases.txt"

  printf '\n自测结论：%s\n' "$([ "$fails" -eq 0 ] && printf '全部通过（检查器未被改坏）' || printf "失败 $fails 项")"
  [ "$fails" -eq 0 ] || return 1
  return 0
}


run_ids() {
  printf '== 当前身份与任务 ==\n'
  load_manifest >/dev/null 2>&1 || true
  if [ ! -f "$MANIFEST" ]; then
    printf '✗ 项目清单不存在：%s\n' "$MANIFEST"
    printf '  冷启动：sh %s/tools/collab-init.sh\n' "$PROTO_DIR"
    return 1
  fi
  parse_manifest "$MANIFEST" > "$TMP/m.tsv"
  MROOT=$(awk -F"$TAB" '$1=="COLLAB_ROOT"{print $2; exit}' "$TMP/m.tsv")
  SIGN_RE=$(awk -F"$TAB" '$1=="SIGN_RE"{print $2; exit}' "$TMP/m.tsv")
  MAX_LINES=$(awk -F"$TAB" '$1=="MAX_LINES"{print $2; exit}' "$TMP/m.tsv"); [ -n "$MAX_LINES" ] || MAX_LINES=2000
  awk -F"$TAB" '$1=="FILE"{print $2}' "$TMP/m.tsv" > "$TMP/file.globs"
  awk -F"$TAB" '$1=="SIGN"{print $2 "\t" $3 "\t" $4}' "$TMP/m.tsv" > "$TMP/sign.tsv"
  awk -F"$TAB" '$1=="MUST_READ"{print $2}' "$TMP/m.tsv" > "$TMP/mustread.txt"
  awk -F"$TAB" '$1=="NONJUDGE"{print $2}' "$TMP/m.tsv" > "$TMP/nonjudge.globs"
  awk -F"$TAB" '$1=="IGNORE_COPY"{print $2}' "$TMP/m.tsv" > "$TMP/ignore.globs"
  resolve_root_quiet
  if [ -z "$COLLAB_REAL" ]; then
    printf '✗ 协作根不存在（清单 COLLAB_ROOT=%s）\n' "$MROOT"
    printf '  冷启动：sh %s/tools/collab-init.sh\n' "$PROTO_DIR"
    return 1
  fi
  expand_globs "$COLLAB_REAL" "$TMP/file.globs"
  classify_files

  CMD="sh $PROTO_DIR/tools/collab-check.sh"
  case "$PROTO_DIR" in "$PROJECT_ROOT"/*) CMD="sh ${PROTO_DIR#"$PROJECT_ROOT"/}/tools/collab-check.sh" ;; esac

  printf '\n-- 当前派发者（主 Agent）--\n'
  if [ -n "$DISPATCH" ]; then
    awk "$AWK_ALL"'
    BEGIN{ inb=0; s2=0; hdr=0; last=""; succ=""; cur="" }
    { if (match($0, /^当前派发者[：:][ \t]*/)) { cur=trim(substr($0, RSTART+RLENGTH)); if (cur!="") next }
      l=hlevel($0)
      if (l>0) { inb=(index(htext($0),"派发记录")>0); s2=(index(htext($0),"派发者继任")>0); hdr=0; delete COL; next }
      if ($0 ~ /^[ \t]*\|/) {
        n=split($0,c,"|"); if (n<3) next
        for(i=2;i<n;i++) c[i]=trim(c[i])
        if (c[2] ~ /^[-: ]+$/) next
        if (!hdr) { for(i=2;i<n;i++) COL[c[i]]=i; hdr=1; next }
        if (inb) { v=cell(c,"派发者"); if (v!="" && v!="none") last=v }
        else if (s2) { v=cell(c,"新派发者"); if (v!="" && v!="none") succ=v }
      } }
    END{ if (cur!="") printf "  %s（来自 dispatch.md 的「当前派发者」声明）\n", cur
         else if (succ!="") printf "  %s（来自「派发者继任」表）\n", succ
         else if (last!="") printf "  %s（来自「派发记录」最后一行的派发者列）\n", last
         else printf "  （还没有派发记录：需要用户授权首个派发者）\n" }' "$DISPATCH"
  else
    printf '  （没有 dispatch.md：需要用户授权首个派发者）\n'
  fi

  {
    printf '#R\n'; [ -n "$PLAN" ] && parse_roster "$PLAN"
    printf '#S\n'; [ -n "$PLAN" ] && parse_state_table "$PLAN"
  } > "$TMP/ids.txt" 2>/dev/null

  printf '\n-- 名册登记（可选身份）--\n'
  awk -F"$TAB" '
    /^#R$/ { sec="R"; next } /^#S$/ { sec="S"; next }
    sec=="R" && $1=="R" { printf "  %-12s 角色=%-8s 任务=%-16s 在岗=%-6s 工作区=%s\n", $3, $2, $4, ($10==""?"-":$10), $6; nr++; next }
    sec=="R" && $1=="RBAD" { printf "  （格式不符：%s）\n", $2; next }
    END{ if (nr==0) printf "  （名册为空：还没有任何身份）\n" }' "$TMP/ids.txt"

  printf '\n-- 任务与状态 --\n'
  awk -F"$TAB" '
    /^#R$/ { sec="R"; next } /^#S$/ { sec="S"; next }
    sec=="S" && $1=="S" { printf "  %-16s %-8s 执行者=%-10s 验收者=%s\n", $2, $3, $4, $6; ns++; next }
    END{ if (ns==0) printf "  （状态表为空：还没有任务）\n" }' "$TMP/ids.txt"

  printf '\n-- 怎么用 --\n'
  printf '  以某个身份开工：%s --whoami <ID>（把输出的复述行原样落盘到 plan.md 名册登记）\n' "$CMD"
  printf '  派发新任务：用上面那位派发者的身份写任务书 <协作根>/tasks/<任务号>.md\n'
  printf '  收尾自检：%s\n' "$CMD"
  return 0
}

# ---------------------------------------------------------------- 入口

case "$MODE" in
  selftest)
    run_selftest; exit $? ;;
  ids)
    if [ -z "$PROJECT_ROOT" ]; then
      PROJECT_ROOT=$(git rev-parse --show-toplevel 2>/dev/null || printf '')
      [ -n "$PROJECT_ROOT" ] || { printf '✗ 无法定位项目根（不在 git 仓库内）；请传 --project-root\n' >&2; exit 2; }
    fi
    PROJECT_ROOT=$(CDPATH= cd -- "$PROJECT_ROOT" && pwd -P) || exit 2
    [ -n "$MANIFEST" ] || MANIFEST="$PROJECT_ROOT/.iamdb/collab-files.txt"
    run_ids; exit $? ;;
  whoami|full)
    if [ -z "$PROJECT_ROOT" ]; then
      PROJECT_ROOT=$(git rev-parse --show-toplevel 2>/dev/null || printf '')
      [ -n "$PROJECT_ROOT" ] || { printf '✗ 无法定位项目根（不在 git 仓库内）；请传 --project-root\n' >&2; exit 2; }
    fi
    PROJECT_ROOT=$(CDPATH= cd -- "$PROJECT_ROOT" && pwd -P) || exit 2
    [ -n "$MANIFEST" ] || MANIFEST="$PROJECT_ROOT/.iamdb/collab-files.txt"
    if [ "$MODE" = "whoami" ]; then run_whoami; exit $?; fi
    run_full; exit $? ;;
esac
