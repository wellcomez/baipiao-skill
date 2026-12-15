# 在任意项目里启用 iam 协作

这份说明解决一件事：**让任何 Agent 都能在自己的项目里用上 iam 多智能体协作**，
而不依赖用户级安装器认识它的客户端。

`tools/install.py` 是**用户级**安装：本机放一份 `~/.iam/protocol`，链到写死的 6 个 host 目录，
明确“不碰项目目录”。项目级部署补足的是另一半：**项目根 `AGENTS.md` 指针 + 原生 skill 符号链接**。

---

## 核心口径（FR37）

- 项目里**不放协议副本**；所有原生 skill 入口都是指向已安装技能 `iam/` 的**绝对路径符号链接**。
- `AGENTS.md` 是通用入口，几乎所有编程 Agent 都会读；没有原生 skills 布局的 Agent 只靠它即可。
- 账本 `.iamdb/` 由 `/iam-init-project` 或纯提示词路径创建，**不由 `deploy.py` 创建**。
- `deploy.py` **不写命令文件 / prompt 文件、不做卸载**。

符号链接支持的 host（原生 `skills/` 布局）：

| host key | Agent | 项目内入口 |
|---|---|---|
| `claude` | Claude Code | `.claude/skills/iam` |
| `workbuddy` | WorkBuddy | `.workbuddy/skills/iam` |
| `gemini` | Gemini CLI | `.gemini/skills/iam` |
| `opencode` | OpenCode | `.config/opencode/skills/iam` |
| `shared` | 通用 `.agents/` 约定 | `.agents/skills/iam` |
| `zcode` | Zcode | `.zcode/skills/iam` |

仅靠 `AGENTS.md` 支持、不写目录/文件引用的 Agent：CodeBuddy、Qoder、GitHub Copilot、Cursor。

---

## 两条主路径，任选其一

部署由 Agent 主导。两条路径结果相同：**`AGENTS.md` 指针 + 选中的原生 skill 符号链接 + 账本**；
区别只在怎么触发。

| 路径 | 你怎么操作 | 前提 | 入口 |
|---|---|---|---|
| **① 纯提示词** | 打开对应语言那份提示词，整份复制给目标项目里的任意 Agent | Agent 能读写文件（会跑命令更好） | [中文版 PROMPT.zh-CN.md](./PROMPT.zh-CN.md) / [英文版 PROMPT.en.md](./PROMPT.en.md) |
| **② Skill** | 对已识别 iam skill 的 Agent 说“在这个项目里启用 iam” | Agent 已加载 `iam/SKILL.md` | `/iam-init-project` |

两条路径都由 Agent 自己完成：先问你要支持哪些 Agent（当前 Agent 必选）、定位协议源
（本机没有就探测 git/gh 并 clone）、写 `AGENTS.md`、让 `deploy.py` 建选中 host 的符号链接、
初始化账本、最后自查报告。

想让提示词带上项目现场信息（已有哪些入口、哪些 host 目录），在项目根跑：

```sh
python3 <协议仓库>/tools/deploy.py --prompt
```

打印出的提示词已按现场定制，直接复制给 Agent。

---

## 可选工具：deploy.py

`tools/deploy.py` **不是部署主路径**，只做“接线”：

| 用途 | 命令 | 说明 |
|---|---|---|
| 写指针 + 建链接 | `python3 <协议仓库>/tools/deploy.py --target <项目> [--only <keys>]` | 写 `AGENTS.md` 受管块；给选中的符号链接 host 建 `skills/iam` 绝对路径链接 |
| 状态查询 | `... --status --json` | 报告每个 host 的 `skill` 状态与 `not-selected` / `no-native-layout`；`agents_md.pointer_kind` 区分指针块是 `managed`（工具写）还是 `agent-authored`（Agent 手写） |
| 批量 / CI | `... --dry-run` / `--json` / `--force` | 可重复、幂等；`--force` 可把已有副本替换为链接 |
| 临时指定技能源 | `... --source . --target <项目> [--only <keys>]` | 把“已安装技能源”指向当前目录，方便本地测试；当前目录需有 `iam/SKILL.md` |

常用开关：

- `--only claude,workbuddy`：只给选中的 host 建符号链接；未选中的一律不碰，选中的缺目录也会建。
- `--source .`：把“已安装技能源”临时指向当前目录；默认指向 `deploy.py` 所在协议单元。`--status` 会从 manifest 回读本次部署记录的 source。
- `--no-pointer`：不碰 `AGENTS.md`，交给 Agent 按语义写。Agent 写完的块用 `(agent-authored)` 标记，
  `--status` 会认（`pointer: true` + `pointer_kind: "agent-authored"`）；之后不带 `--no-pointer` 重跑
  也不会覆盖或重复它，只在报告里标 `kept (agent-authored)`。
- `--no-native`：只写 `AGENTS.md`，不建符号链接。
- `--prompt`：生成按现场定制的提示词。
- `--verify` / `--no-verify`：部署后是否跑本地 smoke 检查。
- `--status`、`--dry-run`、`--json`、`--force`。

### Codex Cloud（云容器）怎么用

Codex Cloud 的每个环境 = 仓库克隆 + 可缓存的 Setup Script，容器内读仓库根 `AGENTS.md`；
**本机的用户级安装对它无效**。两步即可用上 iam：

1. 项目根保留 AGENTS.md 指针块（两条主路径都会写；指针里的绝对路径在容器内不存在时，
   `SKILL.md` 的定位流程会兜底到 `$IAM_HOME` / `~/.iam/protocol`）。
2. 环境的 Setup Script 加一行，把公开协议仓 clone 进容器约定位置：

   ```sh
   git clone --depth 1 https://github.com/wellcomez/baipiao-skill ~/.iam/protocol
   ```

之后容器里的 Codex 照常 `--whoami <ID>` 进状态；账本仍在项目仓库的 `.iamdb/`（随克隆存在）。

## 更新已安装的技能：update.py / `/iam-update`

`tools/update.py` 更新的是**用户级协议副本**（`~/.iam/protocol`），不是某个项目。
在 Agent 里说「检查更新 / 更新 Skill」或敲 `/iam-update`，它会按下面两步走（FR38 / D38）：

| 用途 | 命令 | 说明 |
|---|---|---|
| 只读检查 | `python3 <协议源>/tools/update.py --check --json` | 不改任何文件；报告当前版本 / 最新版本 / 差异（git 仓库走 `ls-remote`，非 git 退回 gh） |
| 确认后更新 | `python3 <协议源>/tools/update.py --apply --json` | git 仓库 `fetch` + `--ff-only` 快进；非 git 走 `gh skill update --all`；随后刷新复制到各 host 的 `iam-*` 命令文件 |

- **先报告后确认**：`--check` 只读、零写入；用户确认后才 `--apply`。工具自己不弹确认、不猜版本。
- **两种安装都支持**：git clone（`git pull` / `--ff-only`）与 `gh skill install`（`gh skill update`）。
- **保护现场**：本地有未提交改动（`dirty: true`）时 `--apply` 拒绝执行，不 stash、不 force-reset。
- **幂等**：已是最新版时 `--check` 报 `update_available: false`，`--apply` 以退出码 3 拒绝空跑。
- skill 入口是符号链接，协议源一更新就自动生效；命令文件是复制件，由 `--apply` 单独刷新。

### deploy.py 写入的产物

| 路径 | 作用 |
|---|---|
| `AGENTS.md`（追加受管块） | 通用入口：告诉任何 Agent 读 `SKILL.md`、跑 `--whoami`、说人话进状态 |
| `<host>/skills/iam` | 选中 host 的绝对路径符号链接，指向已安装技能的 `iam/` |
| `.deploy-manifest.json` | 记账：版本、来源、建了什么 |

**不写入**：协议副本、`.iamdb/` 账本、`iam-*` 命令文件、agent 专属指令文件。

---

## 部署后用起来

人只说人话，不记命令。在同一个项目开多个窗口（每个窗口一个角色）：

| 你说 | Agent 进入 |
|---|---|
| 我们要做 X / 开始一个任务 | 调度者：写任务书 |
| 派发吧 / 交给 dev-yihao | 调度者：记录谁干活谁验收 |
| 你是 dev-yihao | 执行者：认领身份、开工或等待 |
| 验收一下 | 验收者：跑验收命令、签字 |
| 现在什么情况 | 只读看进度 |

判据始终来自 `python3 <协议单元>/tools/collab.py --whoami <ID>`，不在提示词里复述。
账本由 `/iam-init-project` 或纯提示词路径初始化；`deploy.py` 只负责让各 Agent 能找到技能。

**命令的生效时机**：slash 命令在**会话打开时**扫描——安装 / 刷新后要**新开会话**才会出现在 `/`
菜单；已经打开的会话用带参调用 `/iam init dev-yihao`（SKILL.md 参数路由；`$` 前缀的 Zcode / Codex
写作 `$iam init dev-yihao`）或直接说人话，完全等价。
