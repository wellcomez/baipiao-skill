# 纯提示词模式 · 让任意 Agent 给项目装上 iam 协作能力

把下面引用块里的**整段**复制给目标项目里的**任意 Agent**——**不用填任何占位符**，也不要求它装过什么技能或斜杠命令。
它不假设 Agent 会跑哪种工具、用哪个 IDE、在哪个系统：只要求它能理解意图、能浏览和改动项目文件。

> 请让这个项目具备 iam 多智能体协作能力。具体怎么落地，你自己判断，不用问我技术细节——
> 但有一件事必须先问我：**这个项目要支持哪些 Agent**（见第一步）。
>
> **第一步 · 先问清楚范围：要支持哪些 Agent（这是需求决策，务必让我选，别自己定）**：
> 动手之前，先把下面的候选清单列给我，让我勾选要支持哪些。候选（括号里是后面要用的 host key）：
> - Claude Code（`claude`）、WorkBuddy（`workbuddy`）、Gemini CLI（`gemini`）、
>   OpenCode（`opencode`）、通用 `.agents/`（`shared`）
> - Qoder（`qoder`）、Zcode（`zcode`）、CodeBuddy（`codebuddy`）、GitHub Copilot（`copilot`）
> - Cursor（没有原生 skills 目录，只认 `.cursorrules` / `.cursor/rules`，所以没有 host key）
> - **全部支持**（勾这一项等于把上面所有带 key 的全选）
>
> **一条硬规则：你自己必然在名单里。** 判断一下你此刻正运行在哪个 Agent 里（你最清楚自己是谁），
> 把对应那项默认勾上，而且不许我取消——因为我就在通过这个 Agent 使用这套能力，它必须能用。
> 其余的由我勾选；我没勾的，一律不要动。
>
> **范围纪律**：只给"你 + 我勾选"的这些 Agent 建目录、写指令文件入口、建 Skill 链接。
> 没选中的，哪怕项目里已经有它的配置目录，也别去改；更不要为了"看起来全都支持了"而凭空造一堆
> 没人用的目录和文件——那样项目目录会很脏。反过来，选中的 Agent 即便目前没有配置目录，
> 也要按它的约定建最小的一套。
>
> **iam 是什么**：一套公开、自包含的多智能体协作协议，源码在
> `https://github.com/wellcomez/baipiao-skill`（公开仓库，可自行获取和阅读）。它的作用是让这个项目
> 之后被任何 Agent 打开时，都能发现一套共同约定：有哪些角色、怎么定任务 / 派发 / 执行 / 验收 /
> 查状态，以及判据从哪里来——而不是每个 Agent 各做一套。
>
> **协议源怎么拿（先探测，再用 Git 拉一套到本地）**：你手上不一定有协议源目录。按这个顺序自己搞定，
> 不要因为本地没有就停下来问我：
> - 先探测本机：有没有 `git` 或 `gh` 命令；本机是不是已经有一份协议副本（`~/.iam/protocol`、某个
>   已 clone 的 `baipiao-skill` 仓库，或任何你能找到、带 `tools/deploy.py` 的目录）。有就直接用它。
> - 没有现成副本，就以 **Git 克隆为主**：用 `git clone https://github.com/wellcomez/baipiao-skill.git`
>   把仓库拉到本地一个临时或合适的位置，作为协议源——这就是"在本地把这套协议系统部署起来"。
>   有 `gh` 也可以用 `gh repo clone wellcomez/baipiao-skill`，本质一样。
> - 只有在 git/gh 都不可用时，才退而求其次用别的办法（如下载 zip 解压）把仓库内容弄到本地。
> - 拿到后先确认那里有 `tools/deploy.py` 和 `iam/SKILL.md`，再往下做。
>
> **第二步 · 把确定性的事交给工具做（尤其"建链接"这一步）**：协议源里有
> `tools/deploy.py`，它能一次把协议副本、账本、以及每个选中 Agent 的 Skill 入口都装好。
> 在项目根目录跑（把 `<keys>` 换成第一步勾选的 host key，逗号分隔）：
>
> ```sh
> python3 <协议源>/tools/deploy.py --target <项目路径> --only <keys> --no-pointer --verify
> ```
>
> - `--only <keys>` 让工具**只动选中的这几个 Agent**：选中的即使还没有配置目录，它也会建最小的一套；
>   没选中的，哪怕目录已经存在也完全不碰。这就是第二步的范围纪律落地方式。
> - `--no-pointer` 让工具不去改指令文件——那是你第三步的活（要按语义挑位置，脚本硬插不准）。
> - **不要加 `--no-native`**。加了它就跳过 Skill 入口，逼你自己补；而这一步恰恰最容易走样。
> - 一个 Agent 都不想漏：如果第一步选了"全部支持"，就写全部 key。
>
> **第三步（你亲手做）· 把入口写进指令文件**：这是需要判断力、工具替不了的部分。
>
> 哪些文件算"指令文件"（协议整理的知识，供你对照；不是每个项目都全有）：
> - `AGENTS.md`：通用入口，多数编码 Agent 都会读；**没有就建一个，这是唯一必做的通用入口**。
> - `CLAUDE.md`：Claude Code 读；`.claude/` 目录里的规则文件也算。
> - `GEMINI.md`：Gemini CLI 读；`.gemini/` 目录同理。
> - `.cursorrules` / `.cursor/rules`：Cursor 读。
> - `.github/copilot-instructions.md`：GitHub Copilot 读。
> - 其它：`.workbuddy/` 等工作区配置目录里的规则文件；项目里任何看起来是"给 Agent 看的约定"的文件。
>
> 怎么落地：
> - 扫一遍项目根目录和上述隐藏目录，凡命中的都纳入；也留意判断力发现的名字不标准的同类文件。
> - 逐个读文件，理解它的结构和语气，把那一小段入口放在**语义上最合适的位置**（通常靠近现有的
>   "约定 / 工作流 / 规则"章节，别机械贴到末尾）。用 `<!-- iam:deploy:begin --> ... <!-- iam:deploy:end -->`
>   包住你加的内容，方便日后定位。
> - 专属指令文件（`CLAUDE.md`、`GEMINI.md` 等）只为第一步选中的 Agent 建或改；`AGENTS.md` 始终要有。
> - 这段入口要讲清：协议自包含在 `docs/agent-collab/`，入口是它的 `iam/SKILL.md`，做任何任务前先跑
>   `python3 docs/agent-collab/tools/collab.py --whoami <ID>`（`<ID>` 形如 `GM-01`、`dev-piggy`），
>   判据一律以 `--whoami` 输出为准、不得自行编造；并说人话就能进状态：「我们要做 X」→ 定任务，
>   「派发吧」→ 派发，「你是 dev-01」→ 执行，「验收一下」→ 验收，「现在什么情况」→ 查状态。
> - 保留每个文件原有内容与语气，不要粘贴整份协议。
>
> **第四步 · 链接自检（硬要求，必须做，结果写进报告）**：协议正文全项目**只有一份**，就在
> `docs/agent-collab/iam/`；每个选中 Agent 的 skills 目录里放的必须是**指向它的相对符号链接**，
> **不是复制出来的 `iam/` 目录、也不是往目录里写一个 `SKILL.md` 文件**。跑：
>
> ```sh
> python3 <协议源>/tools/deploy.py --target <项目路径> --status --json
> ```
>
> 逐个看选中 Agent 的 `"skill"` 字段，必须是 `"symlink"`：
> - 报 `"missing"` → 补一个相对符号链接，例如 `ln -s ../../docs/agent-collab/iam .claude/skills/iam`
>   （相对路径按目录深度算准；Windows 用 `mklink /D` 或 junction）。
> - 报 `"dir"` → 那是**复制出来的副本**，删掉它，重建为链接；也可以重跑第二步的命令并加 `--force`，
>   让工具把副本替换成链接。
>
> 也可以直接查：
>
> ```sh
> find . -maxdepth 4 -type d -name iam -not -path './docs/*'   # 应该没有任何输出
> find . -maxdepth 4 -type l -name iam -not -path './docs/*'   # 每个选中的 Agent 一行
> ```
>
> 各 Agent 的落点：Claude Code → `.claude/skills/iam`、WorkBuddy → `.workbuddy/skills/iam`、
> Gemini CLI → `.gemini/skills/iam`、OpenCode → `.config/opencode/skills/iam`、通用 → `.agents/skills/iam`、
> Zcode → `.zcode/skills/iam`。CodeBuddy / Copilot / Qoder 用命令入口（`iam-*` 文件，由工具写进
> `commands/`，这些本来就是文件、不是链接）；Cursor 只有指令文件入口。布局明细见 `tools/deploy.py`
> 的 `NATIVE` 表。只为选中的 Agent 建，不要覆盖别人已有的 Skill。
>
> 如果你确实连符号链接都创建不了（权限/文件系统限制），才退而复制一份，并**在报告里明确说明**
> 哪几个是副本、为什么。
>
> **约束**：
> - 保留项目现有的文件、规则和数据，不覆盖、不破坏；
> - 你只是把"协作能力"装好，不要真的替我去创建任务、派发、执行或验收；
> - 做不到的部分如实说明，不要编造。
>
> **完成后报告**：你改了哪些路径、为什么这么放、用了什么方式、**最终支持了哪些 Agent（含你自己）**、
> **每个 Skill 入口是链接还是副本（贴 `--status --json` 的关键输出）**、哪些没做成。

想让提示词带上项目的现场信息（已有哪些说明文件、哪些 Agent 配置目录）？在项目目录跑：

```sh
python3 <协议源>/tools/deploy.py --prompt
```

它会生成一份按现场定制的版本。两条主路径与可选工具的完整对照见 [`DEPLOY-README.md`](./DEPLOY-README.md)。
