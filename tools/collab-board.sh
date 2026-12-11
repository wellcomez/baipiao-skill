#!/bin/sh
# collab-board.sh —— 只读派生看板（协议 v1.0.0，旁路）
#
# 只读：只读协作根里的文件，不改任何东西；产物不入库、不参与完成判定。
# 默认打印 HTML 到标准输出；--out 写文件；--serve 起本地只读静态服务（只绑 127.0.0.1）。
#
# 用法：
#   sh collab-board.sh > /tmp/board.html
#   sh collab-board.sh --out /tmp/board.html
#   sh collab-board.sh --serve 8765
#   可选：--project-root <路径>  --manifest <路径>

set -u

PROTO_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P) || exit 2
PROTO_VERSION=$(tr -d ' \t\r\n' < "$PROTO_DIR/VERSION" 2>/dev/null || printf 'unknown')

OUT=""
SERVE=""
MANIFEST=""
PROJECT_ROOT=""

usage() {
  cat <<'USAGE'
用法：
  sh collab-board.sh                      打印 HTML 到标准输出
  sh collab-board.sh --out <文件>          写 HTML 到文件（不得落在协作根内）
  sh collab-board.sh --serve <端口>        起只读本地服务（只绑 127.0.0.1）
  可选：--project-root <路径>  --manifest <路径>
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --out) OUT=${2:-}; shift 2 ;;
    --serve) SERVE=${2:-}; shift 2 ;;
    --project-root) PROJECT_ROOT=${2:-}; shift 2 ;;
    --manifest) MANIFEST=${2:-}; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) printf '✗ 未知参数：%s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done

TAB=$(printf '\t')

command -v awk >/dev/null 2>&1 || {
  printf '✗ 看板需要 awk（只读旁路产物，缺了不影响判定，可直接看 plan.md）\n' >&2
  exit 2
}

if [ -z "$PROJECT_ROOT" ]; then
  PROJECT_ROOT=$(git rev-parse --show-toplevel 2>/dev/null || printf '')
  [ -n "$PROJECT_ROOT" ] || { printf '✗ 无法定位项目根（不在 git 仓库内）；请传 --project-root\n' >&2; exit 2; }
fi
PROJECT_ROOT=$(CDPATH= cd -- "$PROJECT_ROOT" && pwd -P) || exit 2
[ -n "$MANIFEST" ] || MANIFEST="$PROJECT_ROOT/.iamdb/collab-files.txt"
[ -f "$MANIFEST" ] || { printf '✗ 清单不存在：%s\n' "$MANIFEST" >&2; exit 2; }

TMP=$(mktemp -d 2>/dev/null) || TMP="${TMPDIR:-/tmp}/collab-board.$$"
mkdir -p "$TMP" || exit 2
trap 'rm -rf "$TMP"' EXIT
trap 'exit 2' INT TERM

AWK_ALL='
function trim(s){ gsub(/^[ \t]+|[ \t]+$/,"",s); return s }
function hlevel(s,   i,n){ if (substr(s,1,1)!="#") return 0; n=0; for(i=1;i<=length(s);i++){ if (substr(s,i,1)=="#") n++; else break } return n }
function htext(s){ s=trim(s); sub(/^#+[ \t]*/,"",s); return s }
function cell(c,name){ return (name in COL) ? c[COL[name]] : "" }
function esc(s){ gsub(/&/,"\\&amp;",s); gsub(/</,"\\&lt;",s); gsub(/>/,"\\&gt;",s); gsub(/"/,"\\&quot;",s); return s }
FNR==1{ if (substr($0,1,3)=="\357\273\277") $0=substr($0,4) }
{ sub(/\r$/,"") }
'

# ---- 清单 → 协作根
MROOT=$(awk "$AWK_ALL"'
  /^[ \t]*#/ { next }
  /^[A-Za-z_][A-Za-z_]*[ \t]*:/ { line=trim($0); i=index(line,":"); k=trim(substr(line,1,i-1)); v=trim(substr(line,i+1)); if (k=="COLLAB_ROOT") { print v; exit } }' "$MANIFEST")
MVER=$(awk "$AWK_ALL"'
  /^[ \t]*#/ { next }
  /^[A-Za-z_][A-Za-z_]*[ \t]*:/ { line=trim($0); i=index(line,":"); k=trim(substr(line,1,i-1)); v=trim(substr(line,i+1)); if (k=="PROTOCOL_VERSION") { print v; exit } }' "$MANIFEST")

if [ -n "${COLLAB_ROOT:-}" ]; then CAND="$COLLAB_ROOT"
elif [ -n "$MROOT" ]; then CAND="$MROOT"
else
  GD=$(git -C "$PROJECT_ROOT" rev-parse --git-common-dir 2>/dev/null || printf '')
  [ -n "$GD" ] || GD="$PROJECT_ROOT/.git"
  case "$GD" in /*) CAND="$GD/collab" ;; *) CAND="$PROJECT_ROOT/$GD/collab" ;; esac
fi
case "$CAND" in /*) ABS="$CAND" ;; *) ABS="$PROJECT_ROOT/$CAND" ;; esac
[ -d "$ABS" ] || { printf '✗ 协作根不存在：%s\n' "$ABS" >&2; exit 2; }
COLLAB_REAL=$(CDPATH= cd -- "$ABS" && pwd -P)

# ---- 找文件
PLAN="$COLLAB_REAL/plan.md"
ACCEPT="$COLLAB_REAL/acceptance.md"
DISPATCH="$COLLAB_REAL/dispatch.md"
STATUSLOG="$COLLAB_REAL/status.log"
: > "$TMP/tasks.txt"
for f in "$COLLAB_REAL"/tasks/*.md; do
  [ -e "$f" ] || continue
  case "$f" in *.brief.md) continue ;; esac
  printf '%s\n' "$f" >> "$TMP/tasks.txt"
done

# ---- 采集
{
  printf '#S\n'
  [ -f "$PLAN" ] && awk "$AWK_ALL"'
    { l=hlevel($0); if (l>0) { inb=(index(htext($0),"状态表")>0); hdr=0; next }
      if (inb && $0 ~ /^[ \t]*\|/) { n=split($0,c,"|"); if (n<3) next
        for(i=2;i<n;i++) c[i]=trim(c[i])
        if (c[2] ~ /^[-: ]+$/) next
        if (!hdr) { for(i=2;i<n;i++) COL[c[i]]=i; hdr=1; next }
        printf "S\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n", cell(c,"任务号"), cell(c,"状态"), cell(c,"执行者ID"), cell(c,"角色"), cell(c,"验收者ID"), cell(c,"日期"), cell(c,"署名") } }' "$PLAN"
  printf '#R\n'
  [ -f "$PLAN" ] && awk "$AWK_ALL"'
    BEGIN{ inb=0 }
    { l=hlevel($0); if (l>0) { inb=(index(htext($0),"名册登记")>0); next }
      if (!inb) next
      line=trim($0); if (substr(line,1,3)!="角色=") next
      gsub(/｜/,"|",line); n=split(line,f,"|"); delete V
      for(i=1;i<=n;i++){ p=index(f[i],"="); if (p>0) { k=trim(substr(f[i],1,p-1)); V[k]=trim(substr(f[i],p+1)) } }
      printf "R\t%s\t%s\t%s\t%s\t%s\t%s\n", V["角色"], V["ID"], V["任务"], V["工作区"], V["在岗"], V["绑定"] }' "$PLAN"
  printf '#T\n'
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    awk -v path="$f" "$AWK_ALL"'
    BEGIN{ n=split("任务号 标题 执行者ID 角色 验收者ID 前置依赖 截止时间 状态",F," "); for(i=1;i<=n;i++) K[F[i]]=1 }
    { line=trim($0); i=index(line,":"); j=index(line,"："); if (i==0 || (j>0 && j<i)) i=j
      if (i>1) { k=trim(substr(line,1,i-1)); if ((k in K) && !(k in S)) { S[k]=1; V[k]=trim(substr(line,i+1)) } } }
    END{ printf "T\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n", V["任务号"], V["标题"], V["执行者ID"], V["角色"], V["验收者ID"], V["前置依赖"], V["截止时间"] }' "$f"
  done < "$TMP/tasks.txt"
  printf '#A\n'
  [ -f "$ACCEPT" ] && awk "$AWK_ALL"'
    { l=hlevel($0); if (l>0) { inb=(index(htext($0),"待追认")>0); hdr=0; next }
      if (inb && $0 ~ /^[ \t]*\|/) { n=split($0,c,"|"); if (n<3) next
        for(i=2;i<n;i++) c[i]=trim(c[i])
        if (c[2] ~ /^[-: ]+$/) next
        if (!hdr) { for(i=2;i<n;i++) COL[c[i]]=i; hdr=1; next }
        printf "A\t%s\t%s\t%s\t%s\t%s\n", cell(c,"事项"), cell(c,"裁决人"), cell(c,"时间"), cell(c,"依据"), cell(c,"状态") } }' "$ACCEPT"
  printf '#L\n'
  [ -f "$STATUSLOG" ] && tail -n 30 "$STATUSLOG" | awk "$AWK_ALL"'{ line=trim($0); if (line=="") next; n=split(line,f,"|"); for(i=1;i<=n;i++) f[i]=trim(f[i]); printf "L\t%s\t%s\t%s\t%s\t%s\t%s\n", f[1], f[2], f[3], f[4], f[5], f[6] }'
  printf '#E\n'
} > "$TMP/board.tsv"

NOW=$(date '+%Y-%m-%d %H:%M:%S' 2>/dev/null || printf 'unknown')

# ---- 渲染
render() {
  awk -v ver="$PROTO_VERSION" -v mver="$MVER" -v root="$COLLAB_REAL" -v now="$NOW" "$AWK_ALL"'
  function cls(st){ if (st=="已完成") return "done"; if (st=="待验收") return "review"; if (st=="进行中") return "run"; if (st=="阻塞") return "block"; if (st=="已取消") return "cancel"; return "idle" }
  BEGIN{
    sec=""; ns=0; nr=0; nt=0; na=0; nl=0
    print "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
    print "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
    print "<title>协作看板</title><style>"
    print "body{margin:0;padding:24px;font:14px/1.6 -apple-system,BlinkMacSystemFont,\"Segoe UI\",sans-serif;background:#0f1115;color:#e6e8ee}"
    print "h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:28px 0 8px;color:#9aa4b2}"
    print ".meta{color:#7c8696;font-size:12px;margin-bottom:8px}"
    print "table{width:100%;border-collapse:collapse;margin:0 0 8px;background:#161a21;border-radius:8px;overflow:hidden}"
    print "th,td{padding:8px 10px;text-align:left;border-bottom:1px solid #232833;vertical-align:top}"
    print "th{background:#1c212b;color:#9aa4b2;font-weight:600;font-size:12px}"
    print "tr:last-child td{border-bottom:none}"
    print ".pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px}"
    print ".done{background:#123524;color:#5fe0a0}.review{background:#12304a;color:#7cc4ff}.run{background:#3a2e10;color:#f2c14e}"
    print ".block{background:#3d1418;color:#ff8080}.cancel{background:#262a33;color:#8b93a1}.idle{background:#262a33;color:#b8c0cc}"
    print ".cards{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}"
    print ".card{background:#161a21;border:1px solid #232833;border-radius:8px;padding:8px 14px;min-width:86px}"
    print ".card b{display:block;font-size:20px}"
    print ".foot{margin-top:28px;color:#6b7484;font-size:12px}"
    print "code{background:#1c212b;padding:1px 5px;border-radius:4px}"
    print "</style></head><body>"
    print "<h1>协作看板</h1>"
    printf "<div class=\"meta\">协议 v%s ｜ 清单声明版本 %s ｜ 协作根 <code>%s</code> ｜ 生成于 %s</div>\n", esc(ver), esc(mver), esc(root), esc(now)
  }
  /^#S$/ { sec="S"; next } /^#R$/ { sec="R"; next } /^#T$/ { sec="T"; next }
  /^#A$/ { sec="A"; next } /^#L$/ { sec="L"; next } /^#E$/ { sec="E"; next }
  sec=="S" { n=split($0,f,"\t"); s=++ns; SN[s]=f[2]; SSTAT[s]=f[3]; SEID[s]=f[4]; SROLE[s]=f[5]; SVID[s]=f[6]; SDATE[s]=f[7]; SSIGN[s]=f[8]; CNT[f[3]]++; next }
  sec=="R" { n=split($0,f,"\t"); r=++nr; RR[r]=f[3]; RROLE[r]=f[2]; RTASK[r]=f[4]; RWT[r]=f[5]; RON[r]=f[6]; RBIND[r]=f[7]; next }
  sec=="T" { n=split($0,f,"\t"); t=++nt; TNUM[t]=f[2]; TTITLE[t]=f[3]; TDEP[t]=f[7]; TDL[t]=f[8]; TIDX[f[2]]=t; next }
  sec=="A" { n=split($0,f,"\t"); a=++na; AITEM[a]=f[2]; AWHO[a]=f[3]; AWHEN[a]=f[4]; AWHERE[a]=f[5]; ASTAT[a]=f[6]; next }
  sec=="L" { n=split($0,f,"\t"); l=++nl; LT[l]=f[2]; LID[l]=f[3]; LTASK[l]=f[4]; LSTAGE[l]=f[5]; LPROG[l]=f[6]; LBLOCK[l]=f[7]; next }
  END{
    print "<div class=\"cards\">"
    split("待派发 已派发 进行中 待验收 已完成 阻塞 已取消", order, " ")
    for (i=1;i<=7;i++) printf "<div class=\"card\"><b>%d</b>%s</div>\n", CNT[order[i]]+0, order[i]
    printf "<div class=\"card\"><b>%d</b>任务书</div>\n", nt
    print "</div>"

    print "<h2>状态表</h2>"
    if (ns==0) print "<div class=\"meta\">状态表为空</div>"
    else { print "<table><tr><th>任务号</th><th>标题</th><th>状态</th><th>执行者ID</th><th>角色</th><th>验收者ID</th><th>日期</th><th>署名</th></tr>"
      for (s=1;s<=ns;s++) { t=(SN[s] in TIDX)?TIDX[SN[s]]:0
        printf "<tr><td>%s</td><td>%s</td><td><span class=\"pill %s\">%s</span></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>\n",
          esc(SN[s]), esc(t?TTITLE[t]:""), cls(SSTAT[s]), esc(SSTAT[s]), esc(SEID[s]), esc(SROLE[s]), esc(SVID[s]), esc(SDATE[s]), esc(SSIGN[s]) }
      print "</table>" }

    print "<h2>名册登记</h2>"
    if (nr==0) print "<div class=\"meta\">名册为空</div>"
    else { print "<table><tr><th>ID</th><th>角色</th><th>任务</th><th>工作区</th><th>在岗</th><th>绑定</th></tr>"
      for (r=1;r<=nr;r++) printf "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>\n",
        esc(RR[r]), esc(RROLE[r]), esc(RTASK[r]), esc(RWT[r]), esc(RON[r]), esc(RBIND[r])
      print "</table>" }

    print "<h2>任务书</h2>"
    if (nt==0) print "<div class=\"meta\">没有任务书</div>"
    else { print "<table><tr><th>任务号</th><th>标题</th><th>前置依赖</th><th>截止时间</th></tr>"
      for (t=1;t<=nt;t++) printf "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>\n", esc(TNUM[t]), esc(TTITLE[t]), esc(TDEP[t]), esc(TDL[t])
      print "</table>" }

    print "<h2>待追认清单</h2>"
    if (na==0) print "<div class=\"meta\">无待追认事项</div>"
    else { print "<table><tr><th>事项</th><th>裁决人</th><th>时间</th><th>依据</th><th>状态</th></tr>"
      for (a=1;a<=na;a++) printf "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>\n",
        esc(AITEM[a]), esc(AWHO[a]), esc(AWHEN[a]), esc(AWHERE[a]), esc(ASTAT[a])
      print "</table>" }

    print "<h2>最近上报（status.log 末 30 行）</h2>"
    if (nl==0) print "<div class=\"meta\">无上报记录</div>"
    else { print "<table><tr><th>时间</th><th>ID</th><th>任务号</th><th>阶段</th><th>进度 / 说明</th><th>阻塞原因</th></tr>"
      for (l=nl;l>=1;l--) printf "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>\n",
        esc(LT[l]), esc(LID[l]), esc(LTASK[l]), esc(LSTAGE[l]), esc(LPROG[l]), esc(LBLOCK[l])
      print "</table>" }

    print "<div class=\"foot\">只读派生产物：不写任何文件、不入库、不参与完成判定；判定以 <code>collab-check.sh</code> 为准。</div>"
    print "</body></html>"
  }' "$TMP/board.tsv"
}

if [ -n "$SERVE" ]; then
  command -v python3 >/dev/null 2>&1 || { printf '✗ --serve 需要 python3（仅用于本地静态服务；看板本身不依赖它）\n' >&2; exit 2; }
  mkdir -p "$TMP/www"
  render > "$TMP/www/index.html" || exit 2
  printf '看板已生成，只读本地服务：http://127.0.0.1:%s/ （Ctrl+C 结束）\n' "$SERVE"
  python3 -m http.server "$SERVE" --bind 127.0.0.1 --directory "$TMP/www"
  exit $?
fi

if [ -n "$OUT" ]; then
  case "$OUT" in
    "$COLLAB_REAL"/*) printf '✗ 看板是派生产物，不得写进协作根：%s\n' "$OUT" >&2; exit 2 ;;
  esac
  render > "$OUT" || exit 2
  printf '已写入 %s\n' "$OUT"
  exit 0
fi

render
