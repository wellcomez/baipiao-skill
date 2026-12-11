# 在任意项目里启用 iam 协作（三种工作模式）

这份说明解决一件事：**让任何 Agent 都能在自己的项目里用上 iam 多智能体协作**，
而不依赖安装器支持它的客户端。

现有 `tools/install.py` 是**用户级**安装：它把协议放到 `~/.iam/protocol`，
只探测写死的 6 个 host 目录（`~/.claude`、`~/.gemini`…），并且明确"不碰项目目录"。
WorkBuddy、Trae、CodeBuddy 或任何新 Agent 都覆盖不到。

正解是**项目级部署**：协议自包含地放进目标项目，并在**项目根 `AGENTS.md`** 写一段受管指针。
`AGENTS.md` 是几乎所有编程 Agent 都会读的唯一公约数，因此从这里出发的能力对任意 Agent 都可用。

---

## 三种工作模式，选一个

| 模式 | 你怎么操作 | 前提 | 适合 |
|---|---|---|---|
| **① 纯提示词** | 复制一段提示词给目标项目里的任意 Agent | 无；Agent 能跑 Python 3、读写文件 | 什么都没装、想让 Agent 全程自己干 |
| **② Skill** | 对已识别 iam skill 的 Agent 说"在这个项目里启用 iam" | Agent 已加载 `iam/SKILL.md` | 装过 iam 技能、最省事 |
| **③ 命令行** | 自己在终端跑一条 `deploy.py` 命令 | 有 Python 3 | 想要确定性、可脚本化 |

三种模式的**结果相同**：协议单元落到 `docs/agent-collab/`、账本建好、入口写进指令文件、
各 Agent 都能用。区别只在"谁触发、谁改配置文件"。

---

## 模式一：纯提示词（零安装，最通用）

把 [`PROMPT.md`](./PROMPT.md) 里的整段提示词复制给**目标项目里的任意 Agent** 即可。
它自包含：告诉 Agent 协议源在哪（本地路径或 GitHub）、怎么建账本、怎么按语义把入口写进
`AGENTS.md` / `CLAUDE.md`，怎么自查报告。替换里面的三处占位符（协议仓库路径、项目路径、你的名字）。

不带现场信息也能用的通用版提示词：

> 请在本项目启用 iam 多智能体协作协议。步骤：
> 1. 协议源在 `<协议仓库绝对路径>`（没有就 clone `wellcomez/baipiao-skill`）。阅读其
>    `tools/deploy.py` 顶部说明和 `iam/SKILL.md`。
> 2. 跑 `python3 <协议仓库>/tools/deploy.py --target <本项目绝对路径> --no-pointer --no-native --verify`
>    完成确定性的复制单元 + 建账本。
> 3. 自己读 `AGENTS.md` / `CLAUDE.md` 等指令文件，在语义上最合适的位置插入 iam 入口段
>    （协议单元在 `docs/agent-collab/`、入口 `iam/SKILL.md`、开工前跑 `collab.py --whoami <ID>`、
>    判据以 `--whoami` 为准、说人话即可进状态），用 `iam:deploy:begin/end` 标记包裹。
> 4. 按需为其他 Agent 生成/改写配置文件，把能力铺开。
> 5. 只做本地冒烟，不要替我立任务、派发或验收。完成后报告改动路径、插入位置与理由、命令退出码。

**想让提示词带上现场信息？** 工具可以帮你生成——它会只读扫描项目里已有的指令文件和配置目录：

```sh
cd <目标项目>
python3 <协议仓库>/tools/deploy.py --prompt
```

打印出的提示词已按现场定制，直接复制给 Agent。`--json` 可拿到结构化的现场快照 + 提示词正文。
这仍是"纯提示词模式"——只是提示词由工具代写，喂给 Agent 后由 Agent 全程完成。

---

## 模式二：Skill（Agent 已识别 iam）

如果 Agent **已经识别了 iam skill**（加载了 `iam/SKILL.md`），不必复制长提示词——
直接对它说「**在这个项目里启用 iam** / **初始化项目**」，它会进入 **Project Init** 状态
（斜杠命令 `/iam-init-project`），自己完成：

1. 定位协议单元（它加载的 `SKILL.md` 的父目录）；
2. `deploy.py --no-pointer --no-native --verify` 复制单元 + 建账本（确定性部分交给工具）；
3. `deploy.py --prompt` 拿现场快照，自己读 `AGENTS.md` / `CLAUDE.md` 等，
   在语义合适的位置写 iam 入口段（带 `iam:deploy:begin/end` 标记），按需铺开到其他 Agent；
4. selftest / whoami 自查并报告，不替人立任务或派发。

这是 skill 内的正式入口：`SKILL.md` 的 opening step 0 默认禁止无账本时建账，
**Project Init 是唯一被允许的例外**，初始化完成后回到正常流程。
该命令随技能分发；装技能见主 `README.md`。

---

## 模式三：命令行（全自动）

```sh
# 在目标项目根目录执行；源仓库路径指向本协议所在目录
python3 <协议仓库>/tools/deploy.py
```

产物：

| 路径 | 作用 |
|---|---|
| `docs/agent-collab/` | 协议单元副本（`iam/`、`tools/`、`templates/`、`commands/`、`AGENTS.md`…） |
| `AGENTS.md`（追加受管块） | 通用入口：告诉任何 Agent 读 `SKILL.md`、`--whoami`、说人话进状态 |
| `tools/collab-files.txt` | 项目清单（由协议自带 `collab.py --init` 生成） |
| `docs/collab/` | 账本骨架（agents / tasks / decisions / archive） |
| `.claude/` / `.gemini/` / `.workbuddy/` … | 已存在配置目录的 Agent，额外生成原生 skills / commands |

常用开关：`--dry-run`（只看计划）、`--status`（看状态）、`--no-native`（只做 AGENTS.md 方案）、
`--no-pointer`（不碰 AGENTS.md，交给 Agent）、`--uninstall`（只删自己装的，保留账本）、
`--json`、`--force`、`--prompt`（生成提示词）、`--verify` / `--no-verify`。

---

## 三种模式共用的底座

部署是两类活，三种模式都遵循同样的分工：

| 活 | 特点 | 谁做 |
|---|---|---|
| 复制协议单元、建账本骨架 | 确定性强、位置固定 | 工具（`deploy.py`） |
| 改 `AGENTS.md` / `CLAUDE.md` 等指令文件 | 要读懂结构、找合适位置 | Agent（语义判断，比脚本硬插更可靠） |

脚本用固定标记 append 配置常常位置不对；强 Agent 能理解语义，把入口放在最合适处。
所以命令行模式默认连配置文件一起写（简单项目够用），而提示词 / skill 模式让 Agent 做语义部分。

- **通用层**：项目根 `AGENTS.md` + `docs/agent-collab/` 自包含单元。任何 Agent 读 AGENTS.md 即获得入口。
- **语义层**：配置文件由 Agent 按语义改写，位置更准；脚本只做确定性复制，避免硬插错位。
- **增强层**：需要时，为项目里已存在的 Agent 配置目录生成原生 skills / commands（`.claude`、
  `.gemini`、`.config/opencode`、`.workbuddy`、`.codebuddy`、`.qoder`、`.zcode`、`.github`、`.agents`）。
  目录不存在就跳过，不猜测、不污染。
- **判据层**：规则不在提示词里复述，统一由 `collab.py --whoami <ID>` 注入，避免口径漂移。

---

## 部署后用起来

人只说人话，不记命令。在同一个项目开多个窗口（每个窗口一个角色）：

| 你说 | Agent 进入 |
|---|---|
| 我们要做 X / 开始一个任务 | 调度者：写任务书 |
| 派发吧 / 交给 dev-01 | 调度者：记录谁干活谁验收 |
| 你是 dev-01 | 执行者：认领身份、开工或等待 |
| 验收一下 | 验收者：跑验收命令、签字 |
| 现在什么情况 | 只读看进度 |

没有斜杠命令的 Agent 靠这些触发词进入状态；有 commands 的客户端还能用
`/iam-gm`、`/iam-kickoff`、`/iam-worker`、`/iam-review`、`/iam-status`、`/iam-config`。
各窗口读写仓库里同一份账本，互不干扰。

---

## 卸载

`python3 <协议仓库>/tools/deploy.py --uninstall --target <项目>`，只删部署器 / Agent 创建的内容，
`docs/collab/` 与 `tools/collab-files.txt` 是项目数据，永不删除。
