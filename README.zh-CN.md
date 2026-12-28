# iam —— 让几个 AI Agent 像小团队一样干活

> English version: [README.md](./README.md)

**官网：** https://wellcomez.github.io/baipiao-skill/

你最初可能只是冲着**白嫖**额度来的，但这套做法的意义已经不止于此。

让一个 Agent 负责指挥、分析和派发任务，其他 Agent 负责干活，再有一个 Agent 负责验收。

这算不上什么全新的概念。我想要的只是它足够轻：不用 MCP、不用服务器、不用数据库，也不用装任何依赖或
额外的软件。对我来说，哪怕是一个很小的项目，也能借此形成好的工程实践——过程可追踪、可回溯。在
vibecoding 让代码量爆发的情况下，整个项目的进度依然可控。

## 现在的 Agent 和模型足够强，但并不完美：贵、慢，各有所长

有些经验来自我很多年前的工程实践：一个项目里不是每个人都特别强。要求过高，招人就很难；让能力强的人
去做简单重复的活，双方都痛苦。只要整个研发流程是完备的，就会有可预期的输出。

把聪明的 Agent 拿来当指挥和分析，把你的需求和任务目标拆成一张张任务书，再派给合适的、甚至免费的
Agent 去做。现在多数模型在多数岗位上都是有经验的执行者——只要你给它的任务足够清楚、足够明确。

- 每个 Agent 专注于自己的业务，上下文里只放自己业务场景的信息。
- 管理者（GM）即使分析、管理大量需求，占用的上下文也远低于几个具体的开发任务；执行者（worker）同理。
- 每一步进展都由工具签字存档，每个角色的签字串成一条信任链。

## 有哪些角色

最少三个角色就能转起来：

| 角色 | 叫什么 | 干什么 |
|---|---|---|
| 调度者 | `GM-xiaoli` | 写任务书、派活、指定谁干活谁验收 |
| 执行者 | `dev-yihao` | 照任务书把活干完 |
| 验收者 | `qa-zhang` | 跑一遍验收命令，签字通过或不通过 |

每个窗口用自己的 ID（`GM-xiaoli`、`dev-yihao`、`dev-01` 都行），别重名——一个窗口一个 ID
（规则见 `ROLES.md` § ID naming）。

另外还有这些角色，需要时再认领（详细说明见 `ROLES.md`）：

| 角色 | ID 前缀 |
|---|---|
| 产品 | `PD` |
| 架构 | `arch` |
| 交互 / 视觉 | `ux` |
| 实习生 | `intern` |
| 外包 | `contract` |
| 评审 | `review` |
| 运维 | `ops` |
| 杂务 | `chore` |
| 文档 | `doc` |
| 客服 | `cs` |

## 它帮你解决什么

- 大家看同一份记录：任务书、验收结果都放在仓库的 `.iamdb/` 里，换个窗口、换台机器都接得上。
- 指挥的不干活，验收的不是干活的，谁也别既当运动员又当裁判。
- 每个 Agent 开工时只拿到跟自己有关的那部分（任务、红线、必读、验收命令），不用读完整个规则。

## 需要什么

- 一个支持 Agent Skills 的 AI 编程 Agent。
- 一个 git 仓库。
- Python 3（安装时用一次，之后不用再管）。

## 怎么装

### 方式 A：纯提示词（**推荐，AI 原生安装**）

完全不用安装，也不挑你用哪个 Agent、哪个 IDE。打开 [中文版 PROMPT.zh-CN.md](./PROMPT.zh-CN.md)（或
[英文版 PROMPT.en.md](./PROMPT.en.md)），整份复制贴给项目里打开的任意 Agent 即可——它会自己探测 git/gh、
必要时克隆协议、部署进项目、给每个 Agent 接好入口，没有占位符要填，做完还会自查报告。想要最广泛的
Agent 支持，或不想在本机全局装东西时，用这个。

### 方式 B：用 GitHub CLI（最快）

```sh
gh skill install wellcomez/baipiao-skill iam --agent claude-code --scope user
```

`--agent` 填你用的客户端（`claude-code`、`cursor`、`codex`、`gemini-cli`、`opencode`、`qoder`、`trae`、
`universal` …）；`--scope user` 表示所有项目都能用（不加就只装进当前仓库）。装完重启一次 Agent。

这个方式只装技能入口，账本工具和 `/iam-*` 命令不包含在内。要完整的一套，用方式 C。

### 方式 C：跑安装器（完整）

```sh
git clone https://github.com/wellcomez/baipiao-skill.git
cd baipiao-skill
python3 tools/install.py
```

它会在本机放一份，再给你机器上每个客户端都接上入口。更新加 `--update`，卸载加 `--uninstall`
（只删它自己装的）。装完重启一次 Agent。

### 可选组合安装

提示词会在选择宿主时一并提供聊天选项。命令行默认只装 IAM。需要点对点聊天和文件传输时，按范围选用下列一条命令。

```sh
python3 tools/install.py --host codex,claude --with-agent-comm
python3 tools/deploy.py --target /path/to/project --only shared,claude --with-agent-comm
```

可先加 `--dry-run --json` 预览。优先使用受信任的本地子模块，缺失时按 [skills.json](skills.json) 获取固定版本。需要 Python 3.11+ 和 venv。选中 Agent-Comm 后默认自动下载、校验并安装 NATS Server 和 NATS CLI，同时配置 nats-py，无需手动指定二进制路径。安装不启动服务。两个 Skill 分别管理，IAM 卸载不会移除聊天。聊天失败时命令返回非零，已完成的 IAM 部署保留。单独安装聊天或配置中转地址见 [Agent Comm](https://github.com/wellcomez/agent-comm#readme)。安装后运行 `python3 ~/.agent-comm/client/tools/doctor.py` 检查配置。每个窗口重开并确认身份后，按授权各自注册。

## 在项目里启用 iam —— 两条主路径 + 一个可选工具

上面的安装器是**用户级**安装：本机放一份 `~/.iam/protocol`，链到写死的 6 个客户端目录，
而且明确"不碰项目目录"。所以它不认识的 Agent（WorkBuddy、Trae、CodeBuddy 或任何新客户端）就用不上。

正解是**项目级部署**：在**项目根 `AGENTS.md`** 加一段受管指针——这是几乎所有编程 Agent 都会读的
唯一公约数；有原生 `skills/` 布局的 Agent 再拿一条**指向已安装技能**的绝对路径符号链接，其余 Agent
只靠 `AGENTS.md`。项目里不放协议副本；账本由 `/iam-init-project` 或纯提示词路径创建，**不由
`deploy.py` 创建**。部署由 Agent 主导，两条主路径任选，结果相同：

| 路径 | 你怎么操作 | 前提 | 入口 |
|---|---|---|---|
| ① 纯提示词 | 复制一份提示词给目标项目里的任意 Agent，它全程自己干 | Agent 能读写文件（会跑命令更好） | [PROMPT.zh-CN.md](./PROMPT.zh-CN.md) |
| ② Skill | 对已识别 iam skill 的 Agent 说「在这个项目里启用 iam」 | 已加载 iam skill | `/iam-init-project` |

- **路径一**最通用：打开 [中文版 PROMPT.zh-CN.md](./PROMPT.zh-CN.md)（或[英文版](./PROMPT.en.md)）整份复制、**不用填占位符**。Agent 自己探测 git/gh、
  必要时 clone 仓库、写好 `AGENTS.md` 指针、让工具为选中的 Agent 建原生 skill 符号链接，最后自查报告。
- **路径二**最省事：装了技能后说「在这个项目里启用 iam」，Agent 进入 Project Init。
  `SKILL.md` 的 step 0 默认禁止建账本，Project Init 是唯一例外。

**`tools/deploy.py` 是可选的接线工具，不是部署的必经之路。** 它只写 `AGENTS.md` 指针和原生 skill
符号链接，并提供状态查询与确定性脚本 / CI（`--dry-run`、`--json`、`--force`、`--status`）。
它**不复制协议、不建账本、不写命令文件、不做卸载**。

符号链接支持的 host：`claude`、`workbuddy`、`gemini`、`opencode`、`shared`（`.agents/`）、`zcode`。
CodeBuddy、Qoder、GitHub Copilot、Cursor 统一靠 `AGENTS.md` 指针支持，deploy 不为它们创建目录或文件引用。
完整说明见 [DEPLOY-README.md](./DEPLOY-README.md)。

## 怎么用

### 说人话就行，也可以敲命令

三种方式效果一样：

- **说人话**：Agent 听到「我们要做 X」「派给某某」「验收一下」这类话，会自己进入对应角色。
- **`/iam` 万能入口（最省事）**：skill 带参调用，一条路走所有状态——`/iam gm` 定任务、
  `/iam kickoff dev-01` 派发、`/iam dev-01` 当执行者（编号 `dev-01` 和名字 `dev-yihao` 都合法）、
  `/iam review` 验收、`/iam status` 查状态。已经打开的旧会话里也用它。
  **前缀随宿主而变，参数不变**：本文统一写 `/iam`；Zcode 与 Codex 的输入框里这个入口是
  `$iam`——把 `/iam` 换成 `$iam` 即可，后面跟的参数完全一样。分不清时在输入框打 `iam`，
  照自动补全给出的形式敲就行。
- **敲命令**：想明确指定角色或任务号时用，命令后面的话会原样交给 Agent。

| 角色 | 你说 / 你敲 | Agent 会做什么 | 命令 |
|---|---|---|---|
| 项目经理 |「我们要做 X」 | 调度者写任务书，告诉你任务号 | `/iam-gm <需求>` |
| 项目经理 |「派给 dev-yihao」 | 记下谁干活、谁验收 | `/iam-kickoff <执行者ID>` |
| 开发 |「看看有没有新任务」 | 执行者去看自己的任务书，开工或等着 | `/iam-worker init <执行者ID>` |
| 开发 | 开发完成，签名 | 回写账本（完成状态由工具签字） | — |
| 项目经理 |「验收一下」 | 验收者跑验收命令，签字通过或不通过 | `/iam-review [任务号]` |
| 项目经理 |「现在什么情况」 | 只读看一眼进度和卡住的地方 | `/iam-status` |
| 项目经理 |「清理死任务」 | 取消、归档、交接派活权 | `/iam-config` |
| 项目经理 |「检查更新 / 更新 Skill」 | 先只读检查版本差异，你确认后再更新 | `/iam-update` |
| 项目经理 |「这份计划表没做完的，交给别人做」 | 调度者拆成任务、指派，自己不动手 | `/iam-gm` |

表里的 `/iam-*` 命令要在装了命令面的宿主里才有 `/` 菜单条目（Claude Code / Gemini CLI / OpenCode /
Qoder / Zcode，且新会话才看得到刚装的命令）；`/iam` 带参调用在所有装了 skill 的宿主里都可用，
两者等价（`$` 前缀的 Zcode / Codex 写作 `$iam`）。

### 按窗口走一遍：你实际要敲的话

> 下面统一写 `/iam …`。Zcode / Codex 里是 `$` 前缀：把 `/iam` 换成 `$iam`，参数不变。

**第一个窗口 —— 调度者（PM）**

PM 这个窗口就做三件事：

1. 先把这个窗口定成调度者：敲 `/iam gm`（菜单条目写作 `/iam-gm`，等价）
2. 然后在这个窗口里直接说需求，比如

   > 我们要给登录页加双因素认证。验收命令是 `npm run test:auth`。做完之后在登录页能扫码登录；注册流程不要动。

   它会跟你来回确认，把任务书写出来，告诉你任务号（比如 `T-20261211-01`），然后停下来等你。
3. 觉得没问题就派活：敲 `/iam kickoff dev-01`（菜单条目 `/iam-kickoff dev-01`）

   它会记下谁干活、谁验收（验收者默认叫 `qa-zhang`，旧写法 `verify-zhang` 仍可用），并告诉你下一步去另一个窗口敲什么。

派完之后，PM 窗口还负责看进度（`/iam status` / `/iam-status`）和清理死任务（`/iam config` /
`/iam-config`）。

**第二个窗口 —— 执行者**

1. 敲 `/iam dev-01` 认领身份（等于菜单条目 `/iam-worker init dev-01`，编号 ID 和名字 ID 都合法）。名下有
   任务，它就直接开工。
2. 它说「暂无任务」的时候，说明活还没派过来。你可以直接问它：

   > 看看有没有新任务

   或者直接让它等着检查：

   > 你先在后台等着，有任务就检查

   它会再查一次；默认情况下它自己也会在后台等着。

**第三个窗口 —— 验收者**

敲 `/iam review T-012`（菜单条目 `/iam-review T-012`），或者直接说「验收一下」。它跑一遍验收命令：通过就
签字完成，不通过就退回执行者改。

这几个窗口可以同时开着 —— 它们读的是仓库里同一份记录，所以不怕各干各的。

### 一个任务怎么走完

下面这张图里，左边竖线是你，右边三条竖线是三个 Agent。**你只需要敲 / 说右边那些话**，剩下的它们自己走
（图中的 `/iam` 在 Zcode / Codex 里写作 `$iam`，参数不变）：

```mermaid
sequenceDiagram
    autonumber
    participant Y as 你
    participant D as 调度者
    participant E as 执行者
    participant V as 验收者

    Note over Y,D: 窗口一 · 调度者
    Y->>D: /iam gm
    Y->>D: 我们要给登录页加双因素认证…
    D-->>Y: 任务书写好了，任务号 T-012

    Y->>D: /iam kickoff dev-01
    D->>E: 调度者把活派下去

    Note over Y,E: 窗口二 · 执行者
    Y->>E: /iam dev-01
    E-->>Y: 照任务书干完了，等验收

    Note over Y,V: 窗口三 · 验收者
    Y->>V: /iam review T-012
    V-->>Y: 通过，签字完成
    V->>E: 不通过，退回执行者改，改完再交
```

任务书里写清四件事：要做什么、做到哪算完、什么不能碰、怎么验收。

状态一路是：`待派发 → 已派发 → 进行中 → 待验收 → 已完成`。

每个角色都可以放在不同的窗口、用不同的 Agent —— 贵的指挥，便宜的干活。它们读写的是仓库里同一份记录。

## 支持哪些客户端

装一次，所有客户端都指向同一份，不用每个项目各拷一份。`<source-root>` 是用户级安装根目录（旧文档里的 `~`）。

| 客户端 | 技能入口 | 斜杠命令 |
|---|---|---|
| 共享 `.agents` 根（Qoder、Codex 兼容宿主、GitHub Copilot、Cursor …） | `<source-root>/.agents/skills/iam` | `<source-root>/.agents/commands/iam-*.md` |
| Claude Code | `<source-root>/.claude/skills/iam` | `<source-root>/.claude/commands/iam-*.md` |
| Zcode | `<source-root>/.zcode/skills/iam` | `<source-root>/.zcode/commands/iam-*.md` |
| Gemini CLI | `<source-root>/.gemini/skills/iam` | `<source-root>/.gemini/commands/iam-*.toml` |
| OpenCode | `<source-root>/.config/opencode/skills/iam` | `<source-root>/.config/opencode/commands/iam-*.md` |
| WorkBuddy | `<source-root>/.workbuddy/skills/iam` | – |
| Qoder | 共享根（无原生 skills 布局）：`<source-root>/.agents/skills/iam` | `<source-root>/.qoder/commands/iam-*.md` |
| Codex CLI | `<source-root>/.codex/skills/iam`（另有 `AGENTS.md` 指针兜底） | – |

没有斜杠命令的客户端，说人话也能用，步骤一样；只装了 skill 的宿主还可以带参调用 skill
（`/iam init dev-yihao`），SKILL.md 会把参数路由到对应状态。

**Codex Cloud（云容器）**：它读仓库根的 `AGENTS.md`，本机的用户级安装对它无效。配方：项目根保留
AGENTS.md 指针（项目级部署已覆盖），再在环境的 Setup Script 里把公开协议仓 clone 进容器约定位置
——`git clone --depth 1 https://github.com/wellcomez/baipiao-skill ~/.iam/protocol`——指针里的
绝对路径不存在时，SKILL.md 的定位流程会兜底命中这个路径。

**提示**：slash 命令在会话打开时扫描，安装 / 刷新后要**新开会话**才会出现在 `/` 菜单；已经打开
的会话用带参调用 `/iam init dev-yihao`（更短写作 `/iam dev-yihao`，SKILL.md 参数路由）或直接
说人话，完全等价。

## 更新日志

**v1.3.9 —— 冷启动一次进角色（FR40）+ ID 命名强制（FR39）**

- Skill 单元定位一次确定：copy 安装在 `SKILL.md` 写入真实单元路径，链接安装一行 `realpath` 解析；明令禁止全盘 `find`。
- 闸门每项目只跑一次：开错目录（exit 2 / 根不可写）问一次项目根，之后固定带 `--project-root`，不再每条消息重查。
- `--init` 参数只问一次；用户拒答即视为授权（`GM-lead` + 系统用户名），并在报告里声明默认值。
- ID 前缀大小写不敏感（`gm-main` = `GM-main`）；编号 ID（`dev-01`、`dev-1`）与名字 ID（`dev-yihao`）都合法。
- 新增「我是谁」规则：ID 只由用户 / 调度者指派；无人指派时跑一次 `--status` 取唯一 `Dispatched` 执行者，禁止翻 `.iamdb/` 猜。

**v1.3.6 —— 协议自更新（`/iam-update`）**

- 说「检查更新」或敲 `/iam-update`：先只读报告版本差异，你确认后才动手。更新的是本机唯一规范副本，
  skill 链接自动生效，已安装的命令文件会一并刷新。
- 两种安装方式都支持：git clone（fetch + 快进）与 `gh skill install`（`gh skill update`）；
  本地有未提交改动时不会覆盖。

**v1.3.5 —— 中英双语提示词**

- 纯提示词模式现在提供[中文版 PROMPT.zh-CN.md](./PROMPT.zh-CN.md)和[英文版 PROMPT.en.md](./PROMPT.en.md)两份独立文件——整份复制、不用填占位符。

**v1.3.0 – v1.3.4 —— 部署加固与跨平台 CI**

- 每次发布都会部署到全新项目，并在 Linux、macOS、Windows 三平台按精确目录树和绝对路径链接逐项验证。
- 项目内 skill 入口改成指向已安装技能的**绝对路径**链接（不再有 `../..` 阶梯）；Agent 手写的
  `AGENTS.md` 指针也能被识别并保留。
- 纯提示词路径的自检口径与工具一致（同四个字段）。

**v1.0.0（协议 0.2）**

- 账本工具重写：写文件不会写一半，状态和验收结果都由工具签字。
- 每台机器装一次就行，不用每个项目拷一份；卸载只删自己装的。
- 验收集中到验收者一个人身上，只跑一遍；执行者只能自己简单试。
- Agent 开工时只拿到自己那部分规则，不用通读全文。
- 斜杠命令从 `/collab-*` 改成 `/iam-*`，技能名从 `collab-protocol` 改成 `iam`。
- 账本字段改成英文；老的中文账本可以迁移（默认先预览，不动文件）。
- 老版本的 shell 工具还留着，用来做迁移，以后会删。

## 仓库里有什么

[Agent Comm](https://github.com/wellcomez/agent-comm) 是可选的 Git 子模块。IAM 可独立使用。
已有仓库执行 `git submodule update --init -- agent-comm` 即可取回指定版本。
首次克隆可用 `git clone --recurse-submodules https://github.com/wellcomez/baipiao-skill.git`。
拉取源码不会自动安装 Skill 或启动中转服务。

```
iam/SKILL.md        Agent 读到的入口
AGENTS.md           规则正文，只有这一份
ROLES.md            角色卡：每个角色能做什么、不能做什么
templates/          任务书等模板
tools/              账本工具和安装器
commands/           八个 /iam-* 命令（含 /iam-init-project 和 /iam-update）
docs/               需求和设计文档
```

## 想深入看

- `AGENTS.md` —— 完整规则。
- `ROLES.md` —— 角色卡。
- `DEPLOY-README.md` —— 在任意项目启用 iam（两条路径 + 可选工具）及区别。
- `PROMPT.md` —— 纯提示词模式的语言选择入口；`PROMPT.zh-CN.md` / `PROMPT.en.md` —— 两份可直接整份复制的提示词。
- `docs/需求.md` —— 需求和条款。
- `docs/冷启动流程设计.md` —— 从零开始的完整流程。

## 许可证

Apache-2.0，见 [LICENSE](./LICENSE)。
