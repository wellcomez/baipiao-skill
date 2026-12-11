# 在任意项目里启用 iam 协作

这份说明解决一件事：**让任何 Agent 都能在自己的项目里用上 iam 多智能体协作**，
而不依赖安装器支持它的客户端。

现有 `tools/install.py` 是**用户级**安装：它把协议放到 `~/.iam/protocol`，
只探测写死的 6 个 host 目录（`~/.claude`、`~/.gemini`…），并且明确"不碰项目目录"。
WorkBuddy、Trae、CodeBuddy 或任何新 Agent 都覆盖不到。

正解是**项目级部署**：协议自包含地放进目标项目，并在**项目根 `AGENTS.md`** 写一段受管指针。
`AGENTS.md` 是几乎所有编程 Agent 都会读的唯一公约数，因此从这里出发的能力对任意 Agent 都可用。

---

## 两条主路径，任选其一

部署由 Agent 主导。**两条主路径结果相同**——协议单元落到 `docs/agent-collab/`、账本建好、
入口写进指令文件、各 Agent 都能用。区别只在怎么触发。

| 路径 | 你怎么操作 | 前提 | 适合 |
|---|---|---|---|
| **① 纯提示词** | 复制一段提示词给目标项目里的任意 Agent | 无；Agent 能读写文件（会跑命令更好） | 什么都没装、想让 Agent 全程自己干 |
| **② Skill** | 对已识别 iam skill 的 Agent 说"在这个项目里启用 iam" | Agent 已加载 `iam/SKILL.md` | 装过 iam 技能、最省事 |

两条路径都由 Agent 自己完成：探测本机有没有 git/gh、没有就 clone 协议仓库在本地部署一套、
建**指向唯一副本的符号链接**给各 Agent 的 skills 目录、按语义把入口写进各家指令文件、最后自查报告。

> `tools/deploy.py` **不是部署的必经之路**。它是一个**可选辅助工具**，定位见下面「可选工具」一节。

---

## 路径一：纯提示词（零安装，最通用）

把 [`PROMPT.md`](./PROMPT.md) 里的整段提示词**原样复制**给**目标项目里的任意 Agent** 即可，
**不用填任何占位符**。它自包含：让 Agent 自己探测 git/gh、必要时 clone 协议仓库、部署协议单元、
建唯一副本的符号链接、按语义把入口写进 `AGENTS.md` / `CLAUDE.md` / `.cursorrules` 等、
各自查报告。

想让提示词带上项目的现场信息（已有哪些指令文件、哪些配置目录）？工具可以帮你生成一份定制版：

```sh
cd <目标项目>
python3 <协议仓库>/tools/deploy.py --prompt
```

打印出的提示词已按现场定制，直接复制给 Agent。`--json` 可拿到结构化的现场快照 + 提示词正文。
这仍是"纯提示词模式"——只是提示词由工具代写，喂给 Agent 后由 Agent 全程完成。

---

## 路径二：Skill（Agent 已识别 iam）

如果 Agent **已经识别了 iam skill**（加载了 `iam/SKILL.md`），不必复制长提示词——
直接对它说「**在这个项目里启用 iam** / **初始化项目**」，它会进入 **Project Init** 状态
（斜杠命令 `/iam-init-project`），自己完成：

1. 定位协议源（它加载的 `SKILL.md` 的父目录；不在本机就 clone）；
2. 把协议单元和账本部署到项目里；
3. 给各 Agent 的 skills 目录建指向唯一副本的符号链接；
4. 读 `AGENTS.md` / `CLAUDE.md` 等指令文件，在语义合适的位置写 iam 入口段
   （带 `iam:deploy:begin/end` 标记），按需铺开到其他 Agent；
5. selftest / whoami 自查并报告，不替人立任务或派发。

这是 skill 内的正式入口：`SKILL.md` 的 opening step 0 默认禁止无账本时建账，
**Project Init 是唯一被允许的例外**，初始化完成后回到正常流程。
该命令随技能分发；装技能见主 `README.md`。

---

## 可选工具：deploy.py

`tools/deploy.py` **不是部署主路径**——Agent 靠上面两条路径就能完成全部部署。
它存在的理由是三件"Agent 做不如脚本可靠"的事：

| 用途 | 命令 | 为什么用脚本 |
|---|---|---|
| **精确卸载** | `python3 <协议仓库>/tools/deploy.py --uninstall --target <项目>` | 靠 `.deploy-manifest.json` 精确记着"我建了哪些符号链接和受管块"，只删自己创建的，不误删项目数据 |
| **状态查询** | `... --status` | 确定性报告部署状态，不靠临场读文件判断 |
| **批量 / CI** | `... --dry-run` / `--json` / `--force` | 可重复、幂等，能 foreign-skip 保护别人的文件 |

它也能一次性完成整个部署（在目标项目根目录执行）：

```sh
python3 <协议仓库>/tools/deploy.py
```

产物：

| 路径 | 作用 |
|---|---|
| `docs/agent-collab/` | 协议单元副本（`iam/`、`tools/`、`templates/`、`commands/`、`AGENTS.md`…） |
| `AGENTS.md`（追加受管块） | 通用入口：告诉任何 Agent 读 `SKILL.md`、`--whoami`、说人话进状态 |
| `tools/collab-files.txt` | 项目清单（由协议自带 `collab.py --init` 生成） |
| `docs/collab/` | 账本骨架（agents / tasks / decisions / archive） |
| `.claude/` / `.gemini/` / `.workbuddy/` … | 已存在配置目录的 Agent，生成**指向唯一副本的符号链接** + 原生命令入口 |

常用开关：`--only claude,workbuddy`（只给选中的 Agent 建原生入口，未选中的一律不碰，选中的缺目录也会建）、
`--dry-run`（只看计划）、`--status`（看状态，含每个 Skill 入口是 symlink 还是 dir）、
`--no-native`（只做 AGENTS.md 方案）、`--no-pointer`（不碰 AGENTS.md，交给 Agent）、
`--uninstall`（只删自己装的，保留账本）、`--json`、`--force`、`--prompt`（生成提示词）、
`--verify` / `--no-verify`。

---

## 两条路径共用的底座

部署是两类活，两条主路径都遵循同样的分工：

| 活 | 特点 | 谁做 |
|---|---|---|
| 探测 git/gh、clone 源、复制协议单元、建账本、建符号链接 | 确定性强、位置固定 | Agent 自己判断（可借 `deploy.py` 代劳） |
| 改 `AGENTS.md` / `CLAUDE.md` 等指令文件 | 要读懂结构、找合适位置 | Agent（语义判断，比脚本硬插更可靠） |

脚本用固定标记 append 配置常常位置不对；强 Agent 能理解语义，把入口放在最合适处。
所以部署主路径交给 Agent，工具退为可选的确定性助手与回滚入口。

- **通用层**：项目根 `AGENTS.md` + `docs/agent-collab/` 自包含单元。任何 Agent 读 AGENTS.md 即获得入口。
- **语义层**：配置文件由 Agent 按语义改写，位置更准；脚本不硬插，避免错位。
- **增强层**：各 Agent 的 skills 目录放**指向唯一副本的符号链接**（symlink / junction / 等价指针），
  不复制多份；只有链接确实建不了才回退复制并在报告里说明。原生命令入口布局见 `tools/deploy.py` 的 `NATIVE` 表。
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

用可选工具做精确回滚：`python3 <协议仓库>/tools/deploy.py --uninstall --target <项目>`。
它只删部署器创建的内容（靠 manifest 记账），`docs/collab/` 与 `tools/collab-files.txt`
是项目数据，永不删除。
