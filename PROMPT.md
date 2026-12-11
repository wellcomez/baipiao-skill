# 纯提示词模式 · 一键启用 iam 协作

把下面引用块里的**整段**复制给目标项目里的**任意 Agent**，把两处 `{{...}}` 占位符替换掉即可。
它不依赖任何客户端的斜杠命令、技能安装或host 探测——只依赖 Agent 能跑 Python 3、读写文件、理解语义。

需要替换的占位符：
- `{{协议源路径}}`：本机上 iam 协议仓库的绝对路径；没有就让它 clone `wellcomez/baipiao-skill`。
- `{{项目路径}}`：目标项目的绝对路径。

> 请在本项目启用 iam 多智能体协作协议。你全程自己完成，不要问我技术细节。步骤：
>
> 1. 协议源在 `{{协议源路径}}`。如果那里没有 `tools/deploy.py`，先 clone
>    `https://github.com/wellcomez/baipiao-skill.git` 到一个临时目录，用它作为协议源。
>    阅读协议源的 `tools/deploy.py` 顶部说明和 `iam/SKILL.md`，理解它在做什么。
>
> 2. 确定性部分交给工具（复制协议单元 + 建账本，别手工做）：
>    ```
>    python3 <协议源>/tools/deploy.py --target {{项目路径}} --no-pointer --no-native --verify
>    ```
>    `--no-pointer --no-native` 是刻意的：配置文件改写留给你自己做。若输出显示 `reused` /
>    `unchanged`，保留现状，不要覆盖项目已有数据。完成后协议单元在 `{{项目路径}}/docs/agent-collab/`。
>
> 3. 语义部分由你做。先自己读本项目已有的 `AGENTS.md`、`CLAUDE.md`、`GEMINI.md`、`.cursorrules`、
>    `.github/copilot-instructions.md` 等指令文件（没有 `AGENTS.md` 就建一个），理解各自结构后，
>    在**语义上最合适的位置**（通常靠近现有的"约定 / 工作流 / 规则"章节，而不是机械地贴到文件末尾）
>    插入一段简短的 iam 协作说明，并用如下标记包裹，便于日后定位：
>    ```
>    <!-- iam:deploy:begin (agent-authored) -->
>    ... 你写的说明 ...
>    <!-- iam:deploy:end -->
>    ```
>    这段说明必须讲清：协议自包含在 `docs/agent-collab/`，入口是 `docs/agent-collab/iam/SKILL.md`，
>    做任何任务前先跑 `python3 docs/agent-collab/tools/collab.py --whoami <ID>`（`<ID>` 形如
>    `GM-01`、`dev-piggy`、`verify-01`），判据一律以 `--whoami` 输出为准、不得自行编造，
>    而且说人话就能进状态：「我们要做 X」→ 定任务，「派发吧」→ 派发，「你是 dev-01」→ 执行，
>    「验收一下」→ 验收，「现在什么情况」→ 查状态。保留每个文件原有内容与语气，不要粘贴整份协议。
>
> 4. 按需为本项目里已存在的 Agent 配置目录（`.claude`、`.gemini`、`.workbuddy` 等）生成原生
>    skills / commands 入口；命令原文在协议源 `commands/`，目录布局参考 `tools/deploy.py` 的 `NATIVE` 表。
>    没把握的就跳过，不要乱写。
>
> 5. 自查（只做本地冒烟，不要替我立任务、派发或验收）：
>    - `python3 docs/agent-collab/tools/collab.py --selftest`（应全部通过）
>    - `python3 docs/agent-collab/tools/collab.py --project-root {{项目路径}} --whoami GM-01`（应退出 0）
>    - 重读你改过的每个指令文件，确认插入位置合理、与既有规则不冲突。
>
> 6. 完成后报告：新建/修改了哪些路径（每个指令文件说明插入位置与理由）、跑了哪些命令及退出码、
>    还有哪些遗留事项。

---

想省掉手填占位符？工具可以生成一份带现场信息的定制提示词：

```sh
cd <目标项目>
python3 <协议源>/tools/deploy.py --prompt
```

它会只读扫描项目里已有的指令文件和配置目录，生成同样自包含、但按现场定制的提示词（加 `--json`
拿到结构化输出）。把它整段复制给 Agent 即可——本质仍是纯提示词模式，只是提示词由工具代写。

三种工作模式的完整对照见 [`DEPLOY-README.md`](./DEPLOY-README.md)。
