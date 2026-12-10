# 协作协议发布单元（v0.2）

跨工具、跨语言、跨仓库的多 agent 协作协议：**任务书落盘才算派发、署名才算里程碑、红灯即阻塞**。
本目录是协议的**独立目录树**，可整份原样拷进任何仓库使用。

> 规则正文只有一份：[`AGENTS.md`](./AGENTS.md)（机制）｜[`ROLES.md`](./ROLES.md)（角色卡）｜
> [`docs/需求.md`](./docs/需求.md)（全部条款 FR / NFR / D）。
> 本 README 只讲**怎么用**，不复述规则。**执行者 / 验收者运行时不读 AGENTS.md**：判据由 `--whoami` 注入。

## 目录

```
AGENTS.md            机制正文（唯一副本）：硬纪律 / 冲突裁决 / 状态机 / ID / 命令 / 落点
ROLES.md             13 张角色卡：ID 缩写、职责、必读、产出物、验收命令、署名落点、禁止事项
VERSION              协议版本（0.2）；与清单 / 任务书不一致时检查器报「需迁移」而不判红
templates/           task.md 任务书｜brief.md 派发上下文｜agent.md 人文件｜decisions.md 用户裁决簿
                     acceptance.md 验收｜collab-files.txt 受约束文件清单
tools/collab.py      v2 工具（python3 标准库，零依赖）：init / whoami / log / state / dispatch / accept /
                     archive / handover / status / check / selftest；写入原子追加 + 文件锁
tools/collab-*       v1 工具（check / dispatch / init / board + selftest 素材）：迁移期保留，切换后退役
skill/SKILL.md       入口指针（引导与命令封装，不是权威）
docs/需求.md         需求与全部条款（随单元发布的副本）
docs/冷启动流程设计.md   端到端流程 + 序列图 + 指令清单；§10 为 v2 存储模型与拍板结论
```

## 五分钟接入（冷启动）

1. **放单元**：整份拷进仓库（本仓库在 `docs/agent-collab/collab-protocol/`）。
2. **加指针**：项目根 `AGENTS.md` 加一行指向本目录，**不要复制机制正文**。
3. **建协作根 + 清单 + 授权首个派发者**：
   `python3 <协议单元>/tools/collab.py --init --coord GM-01 --authorizer <名字>`
   —— 建好 `<COLLAB_ROOT>/{agents,tasks,decisions,archive}/`、项目侧 `tools/collab-files.txt`、
   首个派发者的人文件（`派发权=持有`）与该用户的裁决簿。
4. **改清单**：按项目改 `COLLAB_ROOT` / `SIGN`（署名落点）/ `SIGN_RE` / `MUST_READ` / `MAX_LINES`。
5. **派发**（人只说「派发吧」）：管理者先 `/iam-gm` 把任务书写实并回显任务号，
   再 `/iam-kickoff <执行者ID>` 调 `--dispatch` **只落账**（补 ID / 工作区 / 状态 + 日志行），跑 `--check` 到绿。
6. **开工**：执行者 `--whoami <ID> --register` 自注册；ID 用 `<角色缩写>-<名字>`（中文 / 字母，如 `dev-小猪`、`ux-小李`），
   **不用纯序号**（多窗口并行会混；文中 `dev-01` 只是示例简写）；输出即约束，读任务书与 brief 后动手。
   无任务时可选是否等待：`/iam-worker init <ID> 等`（缺省）空闲自动挂 `--wait` 接活，`不等` 只回待命。
7. **收尾 / 验收 / 归档**：执行者 `--state <号> 待验收 --by <自己>`；验收者 `--accept …`；
   主管 `--archive <号>` 把收口任务整目录移入 `archive/<YYYY-MM>/`。

## 让各工具看到它（指针式接入）

规则正文只有一份，各工具只放**指针**，不要复制机制正文：

| 工具 | 会自动读到的入口 | 指针放哪 | 斜杠命令 |
|---|---|---|---|
| Qoder | 项目根 `AGENTS.md`；技能根 `<项目>/.agents/skills` | 根 `AGENTS.md` 一行 + `.agents/skills/iam/SKILL.md` | `.qoder/commands/iam-*.md`（支持 `$ARGUMENTS`） |
| Zcode | 项目根 `AGENTS.md`；技能根 `<工作区>/.agents/skills` | 同上（与 Qoder 共用） | `.zcode/commands/iam-*.md` |
| WorkBuddy | 项目根 `AGENTS.md`；技能根 `<项目>/.workbuddy/skills` | `.workbuddy/skills/iam/SKILL.md` | `.codebuddy/commands/iam-*.md`（项目命令目录是 `.codebuddy`） |
| Trae | 技能根 `<项目>/.trae/skills`（项目须在可信目录） | `.trae/skills/iam/SKILL.md` | 无内置斜杠命令：按入口表口令进入，步骤读宿主命令文件 |
| OpenCode | 项目根 `AGENTS.md`；项目技能根 `.opencode/skills`（全局为 `~/.config/opencode/skills`，外部兼容只自动加载全局 `~/.agents/skills`） | `.opencode/skills/iam/SKILL.md`（逐字一致；1.18.x 不自动读项目 `.agents/skills`） | `.opencode/commands/iam-*.md`（复数 `commands`；单数 `command/` 已弃用但仍兼容） |
| Claude Code | 项目根 `CLAUDE.md` | `CLAUDE.md` 一行指针 + `.claude/skills/iam/SKILL.md`（逐字一致） | `.claude/commands/iam-*.md`（`$ARGUMENTS`；技能也可 `/iam` 直接调） |
| Codex CLI | 项目 / 上级 `AGENTS.md`；项目技能 `.agents/skills`（0.147 实测） | 复用根 `AGENTS.md` + `.agents/skills/iam/SKILL.md`（无需另拷） | 无项目级自定义命令（自定义 prompts 只在 `~/.codex/prompts`），用技能触发或口令进入 |
| Gemini CLI | 项目根 `GEMINI.md`；技能根 `.gemini/skills`（workspace 范围须信任目录） | `GEMINI.md` 一行指针 + `.gemini/skills/iam` 相对软链指向 `.agents/skills` | `.gemini/commands/iam-*.toml`（`description` + `prompt`，占位符 `{{args}}`） |
| VS Code / Copilot | `.github/copilot-instructions.md` | `.github/copilot-instructions.md` | `.github/prompts/iam-*.prompt.md` |

技能文件多份**逐字一致**（`.agents` / `.workbuddy` / `.trae` / `.opencode/skills` / `.claude`；Gemini 用相对软链复用 `.agents`）；
命令文件六端**逐字一致**（Qoder / Zcode / WorkBuddy / Copilot / OpenCode / Claude Code），Gemini 用 TOML 包装同源正文（`$ARGUMENTS` → `{{args}}`）。入口只给身份与任务，判据由 `--whoami` 打印。

> **命令更名（2026-12-08，v0.2）**：`/collab-new → /iam-gm`、`/collab-issue → /iam-kickoff`、
> `/collab-worker → /iam-worker`、`/collab-review → /iam-review`、`/collab-status → /iam-status`、
> `/collab-manager → /iam-config`。老一套 `/collab-*` 保持原样不再变更。

## token 预算（按角色）

| 场景 | v1 | v0.2 |
|---|---|---|
| 执行者开工 | 命令 3.2 KB + 协议正文 8.7 KB + SKILL 6.3 KB + 任务书 6.7 KB + brief 4.5 KB + 账本 ≈ **30 KB** | 命令 + `--whoami` 输出 ≈2 KB + 任务书 6.7 KB + brief 4.5 KB ≈ **16 KB**（brief 按需可再降） |
| 验收者 | 读四份账本 + 协议正文 | 任务书目标 / 范围 + `--whoami` 打印的验收命令 / 形态 / 红线 |
| 主管跟踪 | 读 plan + dispatch + status.log + acceptance | 一条 `--status` |

实现手段：`--whoami` 注入判据；记录类文件只写不读（日志 / 验收 / 人文件由工具代写）；
状态表 / 变更记录 / 队列 / 依赖图等**派生视图不落盘**。

## 命令

| 用途 | 命令 |
|---|---|
| 冷启动（一次性） | `python3 tools/collab.py --init --coord <ID> --authorizer <名字>` |
| 自发现 / 自注册 | `python3 tools/collab.py --whoami <ID> [--register] [--binding <工具·模型·会话>]` |
| 空闲等新任务 | `--wait <ID> [--interval 30] [--timeout 1800]`：有新任务即返回（0），到点无任务退出码 3，`--timeout 0` = 只查一次 |
| 记日志 / 改状态 | `--log <ID> <阶段> <说明>`｜`--state <号> <新状态> --by <ID> [--note …]` |
| 派发 / 验收 | `--dispatch <号> --to <ID> --verify <ID>`｜`--accept <号> --by <ID> --verdict 通过\|不通过 --evidence …` |
| 归档 / 交接 | `--archive <号>`｜`--handover --from <A> --to <B>` |
| 只读视图 / 检查 | `--status [--task <号>] [--id <ID>]`｜`--check [<ID>\|<任务号>]` |
| 自测 | `--selftest` |

退出码：`0` 绿 / 成功｜`1` 红 / 拒绝｜`2` 用法或环境错误。
输出：`[红]` 附文件与修复动作（阻塞）；`[提示]` 需人工判断（不阻塞）；末行 `红 N ｜ 提示 M`。
内部工具，不是人的界面：人不敲命令、不给路径；任务号由 Agent 扫描分配并回显。

## 检查器覆盖什么（13 条断言）

状态单源（只认 `task.md`）｜派发权唯一｜三者互斥（执行者 ≠ 验收者 ≠ 持牌派发者）｜
已完成闭环（验收表署名 + 日志末条 `已完成` 署名 = 验收者）｜日志格式 / 阶段枚举 / 署名 / 时间戳 |
人文件机器行完整且顺序正确｜brief 指纹同步与判据词（提示）｜必读文件存在｜副本禁令｜
体积上限与归档提示（提示）｜冷区默认不扫（`--archive-check` 可选）｜红线条目不得降级｜
派发完整性（缺目标 / 改动范围 / 验收命令 / 验收形态 → 拒绝，退出码 1）。

它**不读业务代码、不跑项目测试**：验收命令写在任务书里，由执行者与验收者执行。

## 自测

```sh
python3 tools/collab.py --selftest
```

在临时项目里跑完整链路（init → 空壳派发被拒 → 派发 → 自注册 → 状态推进 → 自验被拒 → 验收 →
指纹提示 → 坏日志变红 → 归档 → 派发权唯一 → 交接），当前 **20/20 通过**，不依赖 `sh`。
改断言必须同步补 selftest 用例。

## 测试报告（2026-12-08 · v0.2 首批）

> 命名说明：本报告实测时斜杠命令名为 `/collab-*`；同日 v0.2 已更名为 `/iam-*`（映射见上）。
> 下表为改名前的实测证据，宿主命令文件需在切换批次按新名重测。

环境：Linux x86_64 ｜ Python 3.12.3（纯标准库，零第三方依赖）｜ 分支 `token-slim`（基于 master `e3d19a3`，worktree 隔离，master 未动）。

### 自动

| 项 | 命令 | 结果 |
|---|---|---|
| 内置自测 | `python3 tools/collab.py --selftest` | **20/20 通过**，退出码 0 |
| POSIX 校验和与系统 `cksum` 逐位一致 | `cd collab-protocol && python3 -c 'import sys; sys.path.insert(0,"tools"); import collab; print(collab.cksum(b"abc"))'` ↔ `printf 'abc' \| cksum` | `(1219131554, 3)` ↔ `1219131554 3` |

selftest 覆盖：空壳任务书拒派（缺 目标 / 改动范围 / 验收命令 / 验收形态 任一项即退出码 1）、
派发 → 自注册 → 状态推进、自验被拒、验收推进与退回、brief 指纹提示、坏日志阶段 / 重复派发权变红、
归档后检查仍绿、派发权交接、归档任务指针降级为提示。

### 手动全流程（拷进空项目跑真链路）

把本目录整份拷到空项目的 `docs/agent-collab/collab-protocol/`，根 `AGENTS.md` 只放一行指针，然后：

```sh
C() { python3 docs/agent-collab/collab-protocol/tools/collab.py "$@"; }
C --init --coord GM-01 --authorizer <名字>
# 手写 tasks/T-20261208-01/task.md（目标 / 改动范围 / 验收命令 / 验收形态 / 执行者 dev-01 / 验收者 verify-01）
C --dispatch T-20261208-01 --to dev-01 --verify verify-01
C --wait dev-01 --timeout 0          # 空闲自查：有任务退出码 0；没有退出码 3，不靠人通知
C --whoami dev-01                    # 看执行者约束输出与体积
C --whoami dev-01 --register         # 自注册
C --state T-20261208-01 进行中 --by dev-01
C --state T-20261208-01 待验收 --by dev-01
C --accept T-20261208-01 --by dev-01 --verdict 通过      # 预期被拒
C --whoami verify-01 --register
C --accept T-20261208-01 --by verify-01 --verdict 通过
C --check
C --archive T-20261208-01
C --status
```

| 断言 | 实测 |
|---|---|
| `--whoami` 输出即约束（身份 / 任务 / 红线 / 必读 / 验收命令 / 验收形态 / 步骤 / 硬纪律摘要） | **1576 B**，执行者无需读协议正文 |
| 执行者自验 | `✗ 验收者ID 是 verify-01，dev-01 不能验收（不得自验 / 替他人署名）`，退出码 1 |
| 全量检查 | `红 0 ｜ 提示 3`（缺 brief / 已收口指针），退出码 0 |
| 归档 | 整目录移入 `archive/2026-12/T-20261208-01/`，`--status` 不再列出 |

演示全程在临时目录进行，脚本结束即清理，不污染工作区；复现按上表命令，不需要额外脚本。

### 体积（同分支实测，v1 = master）

| 文件 | v1 | v0.2 | 说明 |
|---|---|---|---|
| `AGENTS.md` | 8698 B | 5758 B | 执行者 / 验收者不读，判据改由 `--whoami` 注入 |
| `skill/SKILL.md` | 6305 B | 2611 B | 纯入口指针，不再复述判据 |
| `README.md` | 16537 B | 7464 B* | 只给接入者读，不进运行时链路 |
| `--whoami` 单次输出 | — | 1576 B | 取代「正文 + SKILL + 账本」 |

\* 本报告加入前的测量值。执行者开工必读量：v1 ≈ 30 KB（命令 + 正文 8.7 + SKILL 6.3 + 任务书 + brief + 账本）→
v0.2 ≈ 16 KB（命令 + whoami 1.6 + 任务书 + brief）。

> 技能在 2026-12-08 由 `collab-protocol` 更名为 `iam`；下文路径已按现名。

### 宿主接入验证（OpenCode 1.18.32）

- 命令：`opencode debug config` 的 `command` 节解析出 6 条 `collab-*`（`collab-new/issue/worker/review/status/manager`），
  来源 `.opencode/commands/collab-*.md`，与四端命令文件逐字一致。
- 技能：项目级放 `.opencode/skills/iam/SKILL.md`（第四份逐字一致）；headless 实测
  `opencode run --model opencode/flint-40b-free "List the exact skill IDs you have available…"` → 输出含 `collab-protocol`。
- 坑一：`opencode debug skill` 只列全局 / 外部技能，**不列项目技能**（最小测试技能也不列），不能拿它验证项目技能，以真实会话为准。
- 坑二：1.18.x 的项目级技能只认 `.opencode/skills`；项目内 `.agents/skills` 不自动加载
  （外部兼容路径只作用于全局 `~/.claude/skills` / `~/.agents/skills`），所以技能需在 `.opencode/skills` 放副本。

### 厂商客户端实测（Codex / Gemini / Claude，2026-12-08）

- **Codex CLI 0.147.0**：`codex debug prompt-input`（不调用模型）→ 根 `AGENTS.md` 已注入，
  可用技能列表含 `collab-protocol`，source 为项目 `.agents/skills/iam/SKILL.md`，**无需新增文件**。
  自定义斜杠 prompts 只支持用户级 `~/.codex/prompts`，不进仓库。
- **Gemini CLI 0.54.4**：`gemini skills link .agents/skills/iam --scope workspace --consent`
  生成 `.gemini/skills/iam` 软链（已改为相对路径，随仓库迁移）；6 个 `.gemini/commands/collab-*.toml`
  经 `tomllib` 解析通过，正文由 `.qoder/commands` 生成（`$ARGUMENTS` → `{{args}}`）。
  坑：workspace 技能只在信任本目录后生效，未信任时 `gemini skills list` 不显示。
- **Claude Code 2.1.327**：`.claude/commands` 与 `.claude/skills` 按官方目录放置（副本与 `.agents` / 命令源 md5 一致）；
  `claude --help` 证实技能与命令共用斜杠命名空间（Skills resolve via `/skill-name`，`--disable-slash-commands` 同时禁用两者）。
  未跑真实会话（不产生 API 费用），属「按安装版本自述 + 文档」。

### 未覆盖（属下一批切换，不算 v0.2 判定项）

- 宿主四端（Qoder / Zcode / WorkBuddy / Trae / Copilot）的 24 个命令文件与 skill 副本仍是 v1 口径：
  v2 切换（合并、账本迁移、`tools/collab-files.txt` 切换）同批做、同批测。
- sh 孪生实现未写：当前只有 python3 一份，跨实现输出对照未做。
- `--migrate` 未实现：存量账本迁移按设计文档 §10.9 手动步骤执行。

## 边界

- 副本禁令：协作根外不得有 `agents/` / `tasks/` 或同名协作文件；协议单元 `templates/` 自动豁免。
- 归档是整目录移动，不删除历史；`archive/**` 默认不参与断言。
- `skill/SKILL.md` 是入口指针，不是权威；判据以任务书 + 清单 + `--whoami` 输出为准。
