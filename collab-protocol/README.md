# 协作协议发布单元（v1.0.0）

跨工具、跨语言、跨仓库的多 agent 协作协议：**任务书落盘才算派发、署名才算里程碑、红灯即阻塞**。
本目录是协议的**独立目录树**，可整份原样拷进任何仓库使用。

> 规则正文只有一份：[`AGENTS.md`](./AGENTS.md)（机制）｜[`ROLES.md`](./ROLES.md)（角色卡）｜
> [`docs/需求.md`](./docs/需求.md)（全部条款 FR / NFR / D）。
> 本 README 只讲**怎么用**，不复述规则 —— 规则以那三份为准。

## 目录

```
AGENTS.md            机制正文（唯一副本）：硬纪律 / 冲突裁决 / 状态机 / ID / 命令 / 落点
ROLES.md             11 张角色卡：ID 缩写、职责、必读、产出物、验收命令、署名落点、禁止事项
VERSION              协议版本（1.0.0）；与清单 / 任务书不一致时检查器报「需迁移」而不判红
templates/           task.md 任务书｜brief.md 派发上下文｜collab-files.txt 受约束文件清单
                     plan.md 状态文件｜acceptance.md 验收表｜dispatch.md 派发账本
tools/collab-init.sh     冷启动：建协作根骨架 + 项目清单 + 授权首个派发者
tools/collab-init.py     同上（python3 标准库，无 sh 环境用）
tools/collab-dispatch.sh 旧流程派发（会生成任务书正文）；新流程派发只落账、不调用本脚本，待改
tools/collab-dispatch.py 同上（python3 标准库，无 sh 环境用）
tools/collab-check.sh    检查器（POSIX sh + awk）：全量 / --ids / --whoami（执行者·验收者·派发者三分支）/ --selftest
tools/collab-check.py    无 awk 环境的备选实现（python3 标准库）；全量与执行者 --whoami 与 sh 版一致，--ids / 验收者 / 派发者分支尚未补
tools/collab-board.sh    只读派生 HTML 看板（旁路，不入库、不参与判定；仅 sh）
tools/selftest-fixture.sh + selftest-cases.tsv   两个实现共用的自测素材（执行需要 sh）
skill/SKILL.md       执行向导（引导与命令封装，**不是权威、不是唯一入口**）
docs/需求.md         需求与全部条款（随单元发布的副本）
docs/冷启动流程设计.md   端到端流程 + 序列图（每步带实际指令）+ 全部指令清单 + 已知缺口
```

## 五分钟接入（冷启动）

1. **放单元**：整份拷进仓库（本仓库已在 `docs/agent-collab/collab-protocol/`）。
2. **加指针**：项目根 `AGENTS.md` 加一行指向本目录，**不要复制机制正文**。
3. **建协作根 + 清单 + 授权首个派发者**：跑
   `sh <协议单元>/tools/collab-init.sh --coord coord-01 --authorizer <名字>`
   （一步建好 `docs/collab/` 骨架、项目侧清单、`dispatch.md` 的「当前派发者」声明；
   手工做法见 `templates/`）。协作根位置由清单的 `COLLAB_ROOT` 声明。
4. **写清单**：把 `templates/collab-files.txt` 拷到项目侧 `tools/collab-files.txt`，按项目改
   `COLLAB_ROOT` / `SIGN`（署名落点）/ `SIGN_RE` / `MUST_READ` / `IGNORE_COPY` / `MAX_LINES`。
5. **派发**（人只说「派发吧」）：管理者先走 `/collab-new` 把任务书写实（任务号由 Agent 扫描分配并回显），
   再走 `/collab-issue <执行者ID>` **只落账**：状态表 / 名册 / 派发记录 / 变更记录 / 上报日志；
   跑全量自检到绿。不知道有哪些身份时先跑 `collab-check.sh --ids`。
   （`collab-dispatch.sh` 会重写任务书正文，**新流程不使用**；待改成只落账。）
6. **开工**：执行者跑 `--whoami`，把输出的**权威复述行原样落盘**到「名册登记」，再动手。
7. **收尾**：在清单声明的每一处署名落点补 `完成者 / 实施者:<执行者ID>`，状态置 `待验收`，
   跑全量检查修到绿；验收者跑 `--whoami`（验收者分支）并署名后才推 `已完成`。

## 让各工具看到它（指针式接入）

规则正文只有一份，各工具只放**指针**，不要复制机制正文：

| 工具 | 会自动读到的入口 | 指针放哪 | 斜杠命令 |
|---|---|---|---|
| Qoder | 项目根 `AGENTS.md`；技能根 `<项目>/.qoder/skills`、`<项目>/.agents/skills` | 根 `AGENTS.md` 一行 + `.agents/skills/iam/SKILL.md` | `.qoder/commands/collab-{new,issue,worker,review,status}.md`（支持 `$ARGUMENTS`） |
| Zcode | 项目根 `AGENTS.md`；技能根 `<工作区>/.zcode/skills`、`<工作区>/.agents/skills` | 同上（`.agents/skills` 与 Qoder 共用） | `.zcode/commands/collab-*.md` |
| OpenCode | 项目根 `AGENTS.md`；项目技能根 `.opencode/skills`（外部兼容只自动加载全局 `~/.agents/skills`） | `.opencode/skills/iam/SKILL.md`（与另几份逐字一致；1.18.x 不自动读项目 `.agents/skills`） | `.opencode/commands/collab-*.md`（复数 `commands`；单数 `command/` 已弃用但仍兼容） |
| Claude Code | 项目根 `CLAUDE.md` | `CLAUDE.md` 一行指针 + `.claude/skills/iam/SKILL.md`（逐字一致） | `.claude/commands/collab-*.md`（`$ARGUMENTS`；技能也可 `/collab-protocol` 直接调） |
| Codex CLI | 项目 / 上级 `AGENTS.md`；项目技能 `.agents/skills`（0.147 实测） | 复用根 `AGENTS.md` + `.agents/skills/iam/SKILL.md`（无需另拷） | 无项目级自定义命令（自定义 prompts 只在 `~/.codex/prompts`），用技能触发或口令进入 |
| Gemini CLI | 项目根 `GEMINI.md`；技能根 `.gemini/skills`（workspace 范围须信任目录） | `GEMINI.md` 一行指针 + `.gemini/skills/iam` 相对软链指向 `.agents/skills` | `.gemini/commands/collab-*.toml`（`description` + `prompt`，占位符 `{{args}}`） |
| WorkBuddy | 项目根 `AGENTS.md`；技能根 `<项目>/.workbuddy/skills` | 根 `AGENTS.md` 一行 + `.workbuddy/skills/iam/SKILL.md` | `.codebuddy/commands/collab-*.md`（项目命令目录是 `.codebuddy`，不是 `.workbuddy`） |
| Trae | 技能根 `<项目>/.trae/skills`（项目目录须在 Trae 可信目录里；`SKILL.md` 需带 `name`/`description` frontmatter） | `.trae/skills/iam/SKILL.md`（与另两份逐字一致） | 无内置斜杠命令：按入口表「用户说 → 状态」进入，状态步骤读 `.qoder/commands/collab-*.md` |
| VS Code / Copilot | `.github/copilot-instructions.md`、`.github/instructions/*.instructions.md` | `.github/copilot-instructions.md` | `.github/prompts/collab-*.prompt.md` |

本仓库**已经放好**的入口文件（相对仓库根）：

| 文件 | 谁加载 | 怎么触发 |
|---|---|---|
| `.agents/skills/iam/SKILL.md` | Qoder + Zcode 共用项目技能根 | 自动触发：说「开始一个新任务 / 派发吧 / 你是 dev-01 / 验收一下 / 现在什么情况」 |
| `.workbuddy/skills/iam/SKILL.md` | WorkBuddy 项目技能根 | 同上（`.agents` / `.workbuddy` / `.trae` 三份逐字一致） |
| `.trae/skills/iam/SKILL.md` | Trae 项目技能根（需目录信任） | 同上；Trae 无斜杠命令，按入口表进入状态 |
| `.qoder/commands/collab-{new,issue,worker,review,status,manager}.md` | Qoder 项目命令（支持 `$ARGUMENTS`） | 敲 `/collab-new` 等（6 条） |
| `.zcode/commands/collab-*.md` | Zcode 项目命令（带 `argument-hint`） | 同上 |
| `.codebuddy/commands/collab-*.md` | WorkBuddy 项目命令（目录是 `.codebuddy`） | 同上 |
| `.github/prompts/collab-*.prompt.md` | VS Code / Copilot 提示文件 | 同上（提示文件形式） |
| `.github/copilot-instructions.md` | VS Code / Copilot 仓库级说明 | 提到协议关键词时自动进上下文 |
| `AGENTS.md`（项目根） | Qoder / Zcode / WorkBuddy 自动注入 | 只有一行指针，指向协议单元 |

命令 → 进入的状态（6 条平铺；完整交互图见 `docs/冷启动流程设计.md` §4）：

| 命令 | 进入的状态 | 驱动的工具 |
|---|---|---|
| `/collab-new` | 管理者：Plan + 验收（定任务、写任务书草案；分配并回显任务号） | `collab-init.sh`（根缺失时）、`collab-check.sh --ids` |
| `/collab-issue [执行者ID]` | 管理者：派发（只落账，不改任务书正文；名册由 worker 自注册） | 写状态表 / 派发记录 / 变更记录；全量检查到绿 |
| `/collab-worker init <执行者ID>` | 执行者：开工；名下无任务 = 等待并重查 | `collab-check.sh --whoami`、全量检查 |
| `/collab-review [任务号]` | 验收者：跑验收命令、写验收表、署名推 `已完成` | `collab-check.sh --whoami <验收者ID>`、全量检查 |
| `/collab-status` | 只读 | `collab-check.sh --ids`、`collab-board.sh` |
| `/collab-manager [任务号或执行者ID]` | 管理者·清理：死任务 → `已取消` + 释放名册（软删除，不物理删审计行） | 改任务书状态 / 状态表 / 变更记录 / status.log / 名册；全量检查到绿 |

没有 `sh` 的环境把 `sh …sh` 换成 `python3 …py`（`--ids` / 验收者·派发者分支 / `--selftest` / 看板仍只有 sh 实现）。

## 怎么用

三种入口，任选其一 —— 指向的是同一份规则正文：

| 入口 | 怎么触发 | 适合 |
|---|---|---|
| 斜杠命令 | `/collab-new` → `/collab-issue [执行者ID]` → `/collab-worker init <执行者ID>` → `/collab-review`；只看状态用 `/collab-status`，清理死任务用 `/collab-manager` | 按状态走完整流程 |
| 技能自动触发 | 直接说「开始一个新任务 / 派发吧 / 你是 dev-01 / 验收一下 / 现在什么情况 / 清理死任务」 | 顺带提到时 |
| 直接读正文 | 自己读 `AGENTS.md` + `skill/SKILL.md`，手动跑检查器 | 不想依赖工具注入 |

不管走哪个入口，流程都是这五步（细节以 `skill/SKILL.md` 与 `docs/冷启动流程设计.md` 为准）：

0. 管理者定任务：`/collab-new` —— 扫任务表分配任务号并回显，写任务书草案（`待派发`），
   同批写派发上下文 `tasks/<任务号>.brief.md`（背景 / 关键文档 / 项目口径索引 / 坑 / 建议顺序，非判据）；
   逐轮讨论把书与 brief 写实。不写业务代码，不派发。
1. 派发：`/collab-issue <执行者ID>` —— **只落账**（状态表 / 派发记录 / 变更记录 / 上报日志），
   名册行由 worker 首次 `--whoami` 自注册，派发者不代登；任务书正文一字不改；校验 brief 指纹并补齐；
   跑全量检查到绿。旧 `collab-dispatch.sh` 会重写任务书，新流程不调用。
2. 开工：执行者 `/collab-worker init <执行者ID>` → `--whoami`；有任务时把**权威复述行原样落盘**到
   「名册登记」，再读任务书与 brief，然后动手；**名下无任务输出 `任务=none` = 等待**，之后重查任务表。
3. 施工 → 收尾：没有 `tasks/<任务号>.md` 就不算派发，**不得开工**；收尾在每处署名落点署名，
   状态置 `待验收`，跑全量检查到绿。
4. 验收：`/collab-review` —— 跑验收命令、写 `acceptance.md` 并署名后才推 `已完成`。
   若任务书有 `来源:` 行，派发者顺手回填来源表（`✅ 已完成 T-号`；验收者不是派发者则留回填记号）；回填非判据，不影响绿灯。

验证：新开一个会话问「有哪些技能」，应能看到 `collab-protocol`；敲 `/collab-new` 应进入管理者状态；
`/collab-worker init dev-01` 在名册已有该 ID 且无任务时应进入等待（`--whoami` 退出 0、`任务=none`）。

常见问题：

- 敲 `/` 看不到 `collab-protocol`：命令列表在会话启动时构建，**新开一个会话**（必要时重启应用）即可。
- 技能列表里没有：确认指针在 `.agents/skills/iam/SKILL.md`（Qoder + Zcode 共用）
  或 `.workbuddy/skills/iam/SKILL.md`；别在项目级与用户级同时放同名技能。
- WorkBuddy 的项目命令目录是 `.codebuddy/commands`，不是 `.workbuddy/commands`（技能才是 `.workbuddy/skills`）。
- 检查器报「无法定位项目根」：它用 `git rev-parse` 找项目根，不在 git 仓库内要显式传 `--project-root <路径>`。

跨仓库（可选，用户级）：把同一份指针放进用户级技能根、路径改绝对路径 ——
`~/.agents/skills/iam/SKILL.md`（Qoder + Zcode 共用）、`~/.workbuddy/skills/iam/SKILL.md`；
命令同理放 `~/.qoder-cn/commands/`、`~/.zcode/commands/`、`~/.workbuddy/commands/`。**不要**与项目级同名并存。

某个工具没列出该技能时：把同一份指针改放到它自己的技能根（`.qoder/skills/` 或 `.zcode/skills/`），
并删掉 `.agents/skills/iam/`，避免重名。

## 命令

| 用途 | 命令 |
|---|---|
| 冷启动（一次性） | `sh tools/collab-init.sh [--coord <派发者ID>] [--authorizer <名字>] [--root <协作根>] [--workspace <仓库/分支/端口>]`｜无 sh：`python3 tools/collab-init.py …` |
| 认身份（不知道 ID 时先用） | `sh tools/collab-check.sh --ids`（仅 sh） |
| **派发**（旧流程；会重写任务书正文，新流程只落账、不调用） | `sh tools/collab-dispatch.sh --title "<一句话>" [选项…]`｜无 sh：`python3 tools/collab-dispatch.py …` |
| 开场自发现（执行者 / 验收者 / 派发者三分支；执行者无任务 = 等待，退出 0） | `sh tools/collab-check.sh --whoami <执行者ID>`（py 版只有执行者分支） |
| 收尾全量 | `sh tools/collab-check.sh`｜无 sh：`python3 tools/collab-check.py` |
| 检查器自测 | `sh tools/collab-check.sh --selftest`（或 `python3 tools/collab-check.py --selftest`，两者都需要 sh） |
| 只读看板 | `sh tools/collab-board.sh --out /tmp/board.html`（或 `--serve 8765`，只绑 127.0.0.1；仅 sh） |
| 显式指定 | 两者都支持 `--project-root <路径>` `--manifest <路径>`；检查器另有 `--root <协作根>` |

本节是速查；完整参数、sh / python3 覆盖、入口命令以 [`docs/冷启动流程设计.md`](./docs/冷启动流程设计.md) §6「命令总表」为准。

没有 `awk` 的环境（Windows 等）不用换命令：`collab-check.sh` 检测到缺 awk 会自动转交
`collab-check.py`；也可以直接 `python3 tools/collab-check.py …`。

**连 `sh` 都没有的环境**：冷启动 / 派发 / 全量检查 / 执行者开场各有 python3 实现，参数、输出、退出码与 sh 版一致
（已逐字比对）：`python3 tools/collab-init.py …`、`python3 tools/collab-dispatch.py …`、`python3 tools/collab-check.py …`。
仍然只有 sh 实现的：`--ids`、验收者 / 派发者 `--whoami` 分支、`--selftest`、`collab-board.sh`。

## 读检查器输出

| 符号 | 含义 | 是否阻塞 |
|---|---|---|
| `✓` | 该项合规 | 否 |
| `✗` | 红：附「哪个文件 / 哪一行 / 缺什么 / 该补什么格式」 | **是，不得汇报完成** |
| `!` | 提示：需人工判断（如 brief 可能过期、文件超长） | 否 |
| `→ 需迁移` | 协议版本不一致，给出迁移动作 | 否 |

退出码：`0` 绿（可含提示 / 需迁移）｜`1` 红｜`2` 用法或环境错误。
每条 `✗` 都自带修复动作 —— 照着改到绿即可，不需要猜。

常见红灯与动作：

- `任务书 <X> 在状态表里没有对应行` / `状态表有 <X> 但没有对应任务书文件` → 补齐缺的那一半（口头派发不算派发）。
- `前置依赖未就绪却已开工` → 状态退回 `阻塞`，回报派发者。
- `自验：验收者ID 与执行者ID 都是 <ID>` → 换验收者。
- `已完成行的署名 ID <A> ≠ 验收者ID <B>` → 只能由验收者署名推动。
- `协作根外存在协作文件副本` → 删副本，或在清单加 `IGNORE_COPY`。
- `ID <X> 同时有 N 条在岗登记` → 名册只留一条在岗。

## 检查器覆盖什么

任务书头信息完整性（含部署类额外三字段）｜任务书 ↔ 状态表 ↔ 名册三方一致｜前置依赖就绪门｜
署名落点（`rows-done` / `rows-all` / `blocks-h3` / `blocks-h2`）｜状态机合法性与唯一在岗｜
`status.log` 六段格式｜派发账本可追溯｜协作根唯一性与副本禁令｜多 worktree 协作根一致｜
必读文件存在性｜brief 指纹同步（非判据，只提示）｜文件体积上限。

它**不读业务代码、不跑项目测试**：项目自身的验收命令写在任务书里，由执行者与验收者执行。

## 自测

```sh
sh tools/collab-check.sh --selftest        # sh 实现
python3 tools/collab-check.py --selftest   # python3 备选实现
```

两个实现共用 `tools/selftest-fixture.sh`（一份「全绿」fixture）与 `tools/selftest-cases.tsv`
（改坏哪一处、期望红还是绿）。**改断言必须两边同时过自测**；新增用例只改用例表。
当前 13 项全绿，并已验证跨 cwd 运行与无 awk PATH 自动转交。
自测本身需要 `sh`（素材与改坏动作都由 sh 执行）—— 没有 sh 的环境跑不了 `--selftest`。

## 边界

- 副本禁令扫描项目根里的 `plan.md` / `acceptance.md` / `dispatch.md` / `status.log` / `tasks/`；
  **协议单元自身目录（含 `templates/`）自动豁免** —— 那是模板源，不是副本。
- 看板是只读派生产物：不写协作根、不入库、不参与完成判定（`--out` 指向协作根会被拒绝）。
- `skill/SKILL.md` 是向导，不是权威；任何会话都应直接读 `AGENTS.md`。
- 不得自改检查器与项目清单 `tools/collab-files.txt` —— 改了外部证据就没了。
- 协议版本升级时，清单与任务书头信息的 `协议版本` 要一起改，检查器只报「需迁移」不判红。
