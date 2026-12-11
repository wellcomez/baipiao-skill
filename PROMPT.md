# 纯提示词模式 · 让任意 Agent 给项目装上 iam 协作能力

把下面引用块里的**整段**复制给目标项目里的**任意 Agent**——**不用填任何占位符**，也不要求它装过什么技能或斜杠命令。
它不假设 Agent 会跑哪种工具、用哪个 IDE、在哪个系统：只要求它能理解意图、能浏览和改动项目文件。
能跑代码的 Agent 可以做到完整，只能读写文件的 Agent 至少能把"约定"落地。

> 请让这个项目具备 iam 多智能体协作能力。具体怎么做，你自己判断，不用问我技术细节。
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
> **你要达成的状态（三件事，缺一不可）**：
> - 项目里有一份协议副本，内容自包含（不依赖本机某个全局安装，换台机器也能用）；
> - 项目里**所有"Agent 会读的指令文件"**都有一小段 iam 入口，让之后打开项目的任何 Agent 都知道
>   协议在哪、怎么用；
> - 项目里**每一种 Agent 都要有 iam 的原生 Skill 入口**——即在它自己的 skills 目录里放一份
>   `iam/SKILL.md`。光在指令文件里写一段说明只是"让它知道"，放了这个 Skill 入口它才能真的把
>   iam 当技能加载调用。
>
> **哪些文件要改（这是协议整理的知识，供你对照；不是每个项目都全有）**：
> - `AGENTS.md`：通用入口，多数编码 Agent 都会读；没有就建一个。
> - `CLAUDE.md`：Claude Code 读；`.claude/` 目录里的规则文件也算。
> - `GEMINI.md`：Gemini CLI 读；`.gemini/` 目录同理。
> - `.cursorrules`：Cursor 读。
> - `.github/copilot-instructions.md`：GitHub Copilot 读。
> - 其它：`.workbuddy/` 等工作区配置目录里的规则文件；项目里任何看起来是"给 Agent 看的约定"的文件。
>
> **怎么发现并落地**：扫一遍项目根目录和上述隐藏目录，凡命中的都纳入；逐个读文件，理解它的结构
> 和语气，把那一小段入口放在**语义上最合适的位置**（通常靠近现有的"约定 / 工作流 / 规则"章节，
> 别机械贴到末尾）。用 `<!-- iam:deploy:begin --> ... <!-- iam:deploy:end -->` 包住你加的内容，方便日后定位。
> 这段入口要讲清：协议自包含在 `docs/agent-collab/`，入口是它的 `iam/SKILL.md`，做任何任务前先跑
> `python3 docs/agent-collab/tools/collab.py --whoami <ID>`（`<ID>` 形如 `GM-01`、`dev-piggy`），
> 判据一律以 `--whoami` 输出为准、不得自行编造；并说人话就能进状态：「我们要做 X」→ 定任务，
> 「派发吧」→ 派发，「你是 dev-01」→ 执行，「验收一下」→ 验收，「现在什么情况」→ 查状态。
> 保留每个文件原有内容与语气，不要粘贴整份协议。
>
> **原生 Skill 入口放哪（协议整理的知识，按项目里实际存在的 Agent 配置目录来）**：协议正文全项目
> **只此一份**（`docs/agent-collab/iam/`）。你的目标是让每个 Agent 的 skills 目录都指向这一份——
> **主动想办法创建符号链接**（symlink；Windows 上可用 junction，或该 Agent 支持的等价指针机制），
> **不要把 `iam/` 复制成多份**——那是浪费，也违背"唯一副本"原则，而且日后协议更新时多份副本会各改各的、
> 互不同步。符号链接让所有 Agent 共用同一份正文，改一处全部生效。按项目里实际存在的 Agent 配置
> 目录来，目录不存在就跳过，不要凭空造一套没人用的配置：
> - Claude Code → `.claude/skills/iam/`
> - WorkBuddy → `.workbuddy/skills/iam/`
> - Gemini CLI → `.gemini/skills/iam/`
> - OpenCode → `.config/opencode/skills/iam/`
> - 通用 `.agents/` → `.agents/skills/iam/`
> - Qoder → `.qoder/`、Zcode → `.zcode/skills/iam/`（按各自约定放）
> - CodeBuddy → `.codebuddy/`、Cursor → `.cursor/`、Copilot → `.github/`（这些用命令/提示词入口，
>   命令原文在协议副本的 `commands/`，布局见 `tools/deploy.py` 的 `NATIVE` 表）
>
> **怎么达成，你自己定**：
> - 能跑代码的 Agent：协议仓库自带的 `tools/deploy.py` 会一次性把协议副本、账本、以及上面这些
>   原生 Skill 入口都装好——而且它装的是指向唯一副本的**相对符号链接**，不是复制。它只对项目里
>   已存在的配置目录动手，不会乱造。优先用它，然后你自己再按语义把指令文件里那段入口写到合适
>   位置——能不能跑、怎么跑，你判断。
> - 不能跑代码的 Agent：手工在每一个 skills 目录里建一个指向 `docs/agent-collab/iam/` 的**符号链接**
>   （或该 Agent 支持的等价指针），而不是复制 `iam/` 的内容。若确实无法建链接，才退而求其次放一份
>   副本，并在报告里说明原因。
> - 无论哪种方式，都优先复用项目已有的东西，不要推倒重来，也不要覆盖别人已有的 Skill。
>
> **约束**：
> - 保留项目现有的文件、规则和数据，不覆盖、不破坏；
> - 你只是把"协作能力"装好，不要真的替我去创建任务、派发、执行或验收；
> - 做不到的部分如实说明，不要编造。
>
> **完成后报告**：你改了哪些路径、为什么这么放、用了什么方式、哪些没做成。

想让提示词带上项目的现场信息（已有哪些说明文件、哪些 Agent 配置目录）？在项目目录跑：

```sh
python3 <协议源>/tools/deploy.py --prompt
```

它会生成一份按现场定制的版本。两条主路径与可选工具的完整对照见 [`DEPLOY-README.md`](./DEPLOY-README.md)。
