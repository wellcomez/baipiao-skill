# 纯提示词模式 · 让任意 Agent 给项目装上 iam 协作能力
# Plain-prompt mode · make any Agent able to use iam collaboration in a project

选一份语言，把该语言的引用块**整段**复制给目标项目里的**任意 Agent**——不用填任何占位符，也不要求它装过什么技能或斜杠命令。
Pick one language and copy that language's **entire** blockquote to **any Agent** in the target project — no placeholders to fill in, no installed skill or slash command required.
它不假设 Agent 会跑哪种工具、用哪个 IDE、在哪个系统：只要求它能理解意图、能浏览和改动项目文件。
It makes no assumptions about tools, IDE or OS: the Agent only needs to understand intent and be able to read and edit project files.

两版内容逐条对应，修改时请同步维护。两份都包含最新的绝对路径、指针作者注与自检口径。
The two versions correspond item by item — keep them in sync when editing. Both carry the current absolute-link, pointer-author-note and self-check rules.

## 中文版

> 请让这个项目具备 iam 多智能体协作能力。具体怎么落地，你自己判断，不用问我技术细节——
> 但有一件事必须先问我：**这个项目要支持哪些 Agent**（见第一步）。
>
> **第一步 · 先问清楚范围：要支持哪些 Agent（这是需求决策，务必让我选，别自己定）**：
> 动手之前，把下面的候选清单列给我，让我勾选。能拿到原生 skill 符号链接的候选是：
> - Claude Code、WorkBuddy、Gemini CLI、OpenCode、通用 `.agents/` 约定、Zcode；
> - **全部支持**（勾这一项等于把上面全选）。
>
> CodeBuddy、Qoder、GitHub Copilot、Cursor 不需要额外目录或文件引用——只要项目根有
> `AGENTS.md`，它们就能用；不要为它们创建 `.codebuddy/`、`.qoder/`、`.github/`、`.cursor/`
> 目录，也不要写 `iam-*` 命令文件。
>
> **一条硬规则：你自己必然在名单里。** 判断一下你此刻正运行在哪个 Agent 里，把对应那项默认勾上，
> 而且不许我取消——因为我就在通过这个 Agent 使用这套能力，它必须能用。其余的由我勾选；
> 我没勾的，一律不要动。
>
> **范围纪律**：只给"你 + 我勾选"且支持符号链接的 Agent 建最小目录和链接。没选中的，
> 哪怕项目里已经有它的配置目录，也别去改；更不要凭空造一堆没人用的目录和文件。
>
> **iam 是什么**：一套公开的多智能体协作协议，源码在
> `https://github.com/wellcomez/baipiao-skill`（公开仓库，可自行获取和阅读）。它让这个项目
> 之后被任何 Agent 打开时，都能发现一套共同约定：有哪些角色、怎么定任务 / 派发 / 执行 / 验收 /
> 查状态，以及判据从哪里来——而不是每个 Agent 各做一套。
>
> **协议源是什么、怎么拿（关键，别拿错）**：协议源就是这台机器上"已安装的 iam skill 本体"，
> 全机只有一份，规范位置是 `~/.iam/protocol/`（由 `gh skill install wellcomez/baipiao-skill`
> 或协议自带的 `tools/install.py` 安装）。按这个顺序确定：
> - 如果你此刻已经加载了 iam skill：解析你读到的 `iam/SKILL.md`（它通常是符号链接），
>   它真正指向的那份就是协议源，直接用它。
> - 否则若 `~/.iam/protocol/` 存在、且里面有 `tools/collab.py` 和 `iam/SKILL.md`：用它。
> - 都没有，就以 **Git 克隆为主**：
>   `git clone https://github.com/wellcomez/baipiao-skill.git ~/.iam/protocol`
>   （有 `gh` 也可以 `gh repo clone wellcomez/baipiao-skill ~/.iam/protocol`）。
>   **固定装到 `~/.iam/protocol/`**：不要装进当前项目，也不要装到临时目录——这份副本要长期稳定存在，
>   所有链接都指向它。
> - 只有 git/gh 都不可用时，才退而求其次用别的办法把仓库内容放到 `~/.iam/protocol/`。
> - **不要**把本机随便一个"带 `tools/deploy.py` 的目录"当协议源——那可能是过期的旧副本。
>   也**不要**把协议复制进当前项目：项目里只允许符号链接和 `.iamdb/` 账本。
> - 拿到后确认那里有 `tools/deploy.py` 和 `iam/SKILL.md`，再往下做。
>
> **第二步 · 把确定性的事交给工具做（尤其"建链接"这一步）**：用上面确定的协议源里的
> `tools/deploy.py`，对当前项目跑下面这条命令（尖括号里的内容你自己替换成实际值）：
>
> ```
> python3 <协议源>/tools/deploy.py --target <项目根> --only <keys> --no-pointer --no-verify
> ```
>
> - `<keys>` = 第一步选中的 host key，逗号分隔：`shared`、`claude`、`workbuddy`、`gemini`、
>   `opencode`、`zcode`。勾了"全部支持"就把这 6 个**全部列上**——**不要省略 `--only`**：
>   省略只会处理项目里已经存在的 host 目录，可能一个链接都不建。
> - `--no-pointer`：`AGENTS.md` 那段你亲手写（见第三步）。
> - `--no-verify`：账本这轮不动，而工具的 `--verify` 会跑需要账本的 whoami；自检按第四步自己做。
> - **不要**加 `--no-native`：建链接这件事必须交给工具，手工建的往往是副本不是链接。
>
> 工具只做三件事：写 `AGENTS.md` 指针（你跳过这条）、给选中的 host 建**指向协议源 `iam/` 的
> 绝对路径符号链接**、写 `.deploy-manifest.json` 记账。它**不复制协议、不建账本、不写命令文件、
> 不做卸载**。
>
> **账本这次不要动**：账本是项目里的 `.iamdb/collab-files.txt` 加 `.iamdb/` 目录。
> - 如果 `.iamdb/collab-files.txt` 已经存在（哪怕看起来是旧布局）：**什么都不做**，保留原状；
>   不要把旧清单 `cp` 到别处、不要重新初始化、不要 hand-edit、也不要顺手迁移布局。
>   在报告里如实说明"账本已存在，未改动"。
> - 只有清单确实不存在、且你判断需要初始化时，才走协议自带的初始化：
>
> ```
> python3 <协议源>/tools/collab.py --project-root <项目根> --init --coord <调度者ID> --authorizer <授权人名字>
> ```
>
>   并且**必须先问我**调度者 ID（`<role-prefix>-<name>`，如 `GM-wang`）和授权人名字——这两个是身份 /
>   授权参数，**禁止自己编造**。工具会拒绝重复初始化已存在清单的项目，别绕开它。
> - 给项目"装协作能力"（写 `AGENTS.md` + 建链接）和"初始化账本"是两件事；前者不需要动账本。
>
> **第三步（你亲手做）· 只写项目根 `AGENTS.md`**：这是需要判断力、工具替不了的部分。
> - 没有 `AGENTS.md` 就建一个；有的话先读完整内容，把那一小段入口放在**语义上最合适的位置**
>   （通常靠近现有的"约定 / 工作流 / 规则"章节，别机械贴到末尾）。
> - 用下面这两行 HTML 注释标记把内容包住（原样写，别改里面的字；渲染后它们不可见，只用于日后定位）：
>
> ```
> <!-- iam:deploy:begin (agent-authored) -->
> （你写的入口段）
> <!-- iam:deploy:end -->
> ```
>
>   如果你复制这段提示词时这两行注释被渲染器吞掉了（有些工具会剥掉 HTML 注释），就按标记文本
>   `iam:deploy:begin (agent-authored)` 和 `iam:deploy:end` 自己补成 `<!--` … `-->` 的形式。
>   注意作者注必须正好是 `(agent-authored)`——工具自己写的块是 `(managed by tools/deploy.py)`，
>   `--status` 靠这两个注区分是谁写的。
> - **不要创建或编辑** `CLAUDE.md`、`GEMINI.md`、`.cursorrules`、`.github/copilot-instructions.md`、
>   `.windsurfrules`、`.trae/` 规则或任何 Agent 专属指令文件。如果这些文件已经存在，保持原样。
> - 这段入口要讲清：协议技能入口是协议源里的 `iam/SKILL.md`；协议源的绝对路径可能因机器而异，
>   能解析符号链接就从你已加载的 skill 解析，**不要写死一个机器路径**。做任何任务前先按协议自带
>   方式跑 `--whoami`，判据一律以它的输出为准、不得自行编造；并说人话就能进状态：
>   「我们要做 X」→ 定任务，「派发吧」→ 派发，「你是 dev-01」→ 执行，「验收一下」→ 验收，
>   「现在什么情况」→ 查状态。
> - 保留文件原有内容与语气，不要粘贴整份协议。
>
> **第四步 · 链接自检（硬要求，必须做，结果写进报告）**：协议技能在机器上只有一份；每个选中的
> host 的 skills 目录里放的必须是**指向协议源 `iam/` 的绝对路径符号链接**，不是复制出来的 `iam/` 目录。
> 先跑：
>
> ```
> python3 <协议源>/tools/deploy.py --target <项目根> --status --json
> ```
>
> 逐个看选中 host 的四个字段：
> - `"skill"` 必须是 `"symlink"`；报 `"missing"` → 重跑第二步命令；
>   报 `"dir"` → 那是副本，重跑并加 `--force` 让工具替换成链接。
> - **`"symlink"` 还不够**，必须同时满足：`"target_exists": true`（链接目标真的存在、
>   里面有 `SKILL.md`）、`"on_target": true`（目标正是这次确定的协议源 `iam/`）、
>   `"target"` 等于 `<协议源>/iam`。三者任一不满足（断链、指向旧目录/别的副本）都算失败：
>   重跑第二步命令——工具会自动把指向旧源的链接重接到当前协议源，不需要 `--force`。
> - 不放心也可以对每个选中 host 再解析一次实际目标交叉验证：
>
> ```
> readlink -f <项目根>/<host>/skills/iam
> ```
>
>   输出必须等于 `<协议源>/iam`。
> - 再用不带 `-f` 的 `readlink <项目根>/<host>/skills/iam` 看**原始目标**：必须以 `/` 开头。
>   如果看到的是一串 `../..` 阶梯，说明那是旧工具写的相对链接——重跑第二步命令，工具会就地把它
>   换成绝对路径（同一目标，不需要 `--force`）。
> - 另外，项目里 `find . -maxdepth 4 -type d -name iam -not -path './docs/*'` 应该没有输出——
>   有就说明复制出了第二份，删掉副本、用 `--force` 重跑；
>   `find . -maxdepth 4 -type l -name iam` 至少要列出**全部选中的入口**。多出来的链接只要不是你建的
>   就不算失败：项目里可能本来就有未选中 host 的 iam 链接，或指向旧路径的遗留断链。**别去删它们**，
>   在报告里点名说明即可。
> - `--status` 里还要看 `"agents_md"`：应为 `"pointer": true` 且 `"pointer_kind": "agent-authored"`
>   （因为第三步是你手写的）。若是 `"pointer_kind": "none"`，说明标记没写进去，回第三步补，别当成链接故障。
> - 链接路径分别是：Claude Code 的 `.claude/skills/iam`、WorkBuddy 的 `.workbuddy/skills/iam`、
>   Gemini CLI 的 `.gemini/skills/iam`、OpenCode 的 `.config/opencode/skills/iam`、通用
>   `.agents/skills/iam`、Zcode 的 `.zcode/skills/iam`。只为选中的 Agent 建，不要覆盖别人已有的
>   Skill。符号链接建不了就如实报失败，不要改成复制。
>
> 本地自检另外跑 `python3 <协议源>/tools/collab.py --selftest`（应全绿）。
> `--whoami` 那条只在账本存在时才跑；账本这轮没动或本来就没有，就跳过，别把它失败当成部署失败。
>
> **约束**：
> - 保留项目现有的文件、规则和数据，不覆盖、不破坏；
> - 你只是把"协作能力"装好，不要真的替我去创建任务、派发、执行或验收；
> - 账本按上面说的处理，不要 hand-edit、不要 cp 旧清单、不要迁移旧布局；
> - 做不到的部分如实说明，不要编造。
>
> **完成后报告**：你改了哪些路径、为什么这么放、用了什么方式、**最终支持了哪些 Agent（含你自己）**、
> **每个 Skill 入口是链接还是副本（贴 `--status --json` 的关键输出，并说明 `readlink -f` 的解析结果）**、
> **账本状态（已存在未动 / 本次未初始化 / 已初始化并注明我问到的 ID）**、哪些没做成。

## English version

> Make this project capable of iam multi-agent collaboration. Decide the technical details yourself —
> do not ask me about them. But there is one thing you must ask me first: **which Agents should this
> project support** (see step 1).
>
> **Step 1 · Ask about scope first: which Agents to support (this is a requirement decision — make me choose, do not decide for me)**:
> Before doing anything, show me the candidate list below and let me check boxes. Candidates that can
> get a native skill symlink are:
> - Claude Code, WorkBuddy, Gemini CLI, OpenCode, generic `.agents/` convention, Zcode;
> - **Support all** (checking this means all of the above).
>
> CodeBuddy, Qoder, GitHub Copilot and Cursor need no extra directories or file references — as long
> as the project root has `AGENTS.md`, they can use it. Do not create `.codebuddy/`, `.qoder/`,
> `.github/` or `.cursor/` directories for them, and do not write any `iam-*` command files.
>
> **Hard rule: you are always on the list.** Work out which Agent you are currently running in,
> check that item by default, and do not let me uncheck it — I am using this capability through you,
> so it must work. I choose the rest; anything I did not choose, leave untouched.
>
> **Scope discipline**: create the minimum directories and links only for "you + what I selected"
> among the symlink-capable Agents. For unselected Agents, do not touch anything even if their
> config directory already exists; do not invent directories and files nobody uses.
>
> **What iam is**: a public multi-agent collaboration protocol, source at
> `https://github.com/wellcomez/baipiao-skill` (public repo — fetch and read it yourself). It lets
> any Agent that later opens this project discover one shared convention: what roles exist, how to
> define / dispatch / execute / verify / query tasks, and where the criteria come from — instead of
> every Agent inventing its own.
>
> **What the protocol source is and how to get it (critical — don't get this wrong)**: the protocol
> source is the installed iam skill itself on this machine. There is only one canonical copy, at
> `~/.iam/protocol/` (installed by `gh skill install wellcomez/baipiao-skill` or the bundled
> `tools/install.py`). Proceed in this order:
> - If you already have the iam skill loaded: resolve the `iam/SKILL.md` you read (usually a
>   symlink). Whatever it really points at is the protocol source — use that.
> - Otherwise, if `~/.iam/protocol/` exists and contains `tools/collab.py` and `iam/SKILL.md`: use it.
> - If neither, **clone from Git first**:
>   `git clone https://github.com/wellcomez/baipiao-skill.git ~/.iam/protocol`
>   (or `gh repo clone wellcomez/baipiao-skill ~/.iam/protocol` if `gh` is available). **Install it at
>   `~/.iam/protocol/`**: not inside the current project, not in a temp directory — this copy must
>   live there long term and all links must point to it.
> - Only if neither git nor gh is available, fall back to any other way of putting the repository
>   content at `~/.iam/protocol/`.
> - **Never** treat a random local directory containing `tools/deploy.py` as the protocol source —
>   it may be a stale copy. **Never** copy the protocol into the current project: only symlinks and
>   the `.iamdb/` ledger belong there.
> - Once you have it, confirm `tools/deploy.py` and `iam/SKILL.md` are present before continuing.
>
> **Step 2 · Hand the deterministic work to the tool (especially creating links)**: using the
> `tools/deploy.py` in the protocol source you determined, run this command against the current
> project (replace the angle-bracket placeholders with real values):
>
> ```
> python3 <protocol-source>/tools/deploy.py --target <project-root> --only <keys> --no-pointer --no-verify
> ```
>
> - `<keys>` = the host keys selected in step 1, comma-separated: `shared`, `claude`, `workbuddy`,
>   `gemini`, `opencode`, `zcode`. If "Support all" was checked, list **all six** — **do not omit
>   `--only`**: omitting it only processes host directories that already exist and may create no
>   links at all.
> - `--no-pointer`: you will write the `AGENTS.md` section yourself (step 3).
> - `--no-verify`: the ledger is untouched this round and `--verify` runs a whoami that needs it;
>   do the checks yourself in step 4.
> - **Do not** add `--no-native`: creating links must be done by the tool; hand-made entries are
>   usually copies, not links.
>
> The tool does only three things: write the `AGENTS.md` pointer (you skip this), create **absolute
> symlinks pointing at the protocol source's `iam/`** for selected hosts, and write
> `.deploy-manifest.json`. It does **not** copy the protocol, create the ledger, write command files
> or uninstall anything.
>
> **Do not touch the ledger this round**: the ledger is `.iamdb/collab-files.txt` plus the `.iamdb/`
> directory in the project.
> - If `.iamdb/collab-files.txt` already exists (even in an old-looking layout): **do nothing**.
>   Leave it as is; do not `cp` the old manifest anywhere, re-initialize, hand-edit or migrate its
>   layout. Report "ledger already present, left untouched".
> - Only if the manifest is genuinely missing and you judge initialization necessary, use the
>   protocol's own initializer:
>
> ```
> python3 <protocol-source>/tools/collab.py --project-root <project-root> --init --coord <dispatcher-ID> --authorizer <authorizer-name>
> ```
>
>   and **you must ask me first** for the dispatcher ID (`<role-prefix>-<name>`, e.g. `GM-wang`)
>   and the authorizer name — these are identity / authorization parameters and **must never be
>   invented**. The tool refuses to re-initialize a project that already has a manifest; do not
>   work around it.
> - Wiring a project (AGENTS.md + symlinks) and initializing the ledger are two separate things;
>   the former does not require touching the ledger.
>
> **Step 3 (you do it by hand) · write only the project-root `AGENTS.md`**: this needs judgement
> and the tool cannot do it.
> - If there is no `AGENTS.md`, create one; otherwise read all of it and place the short entry
>   section at the **semantically right place** (usually near existing "conventions / workflow /
>   rules" sections, not mechanically at the end).
> - Wrap what you add in these two HTML-comment markers (write them verbatim; they are invisible
>   once rendered and only help a later run locate the block):
>
> ```
> <!-- iam:deploy:begin (agent-authored) -->
> (your entry section)
> <!-- iam:deploy:end -->
> ```
>
>   If the two comment lines go missing while copying this prompt (some viewers strip HTML
>   comments), rebuild them from the marker text `iam:deploy:begin (agent-authored)` and
>   `iam:deploy:end`, wrapped in `<!--` and `-->`. The author note must be exactly
>   `(agent-authored)` — the tool's own block says `(managed by tools/deploy.py)`, and `--status`
>   distinguishes the two.
> - **Do not create or edit** `CLAUDE.md`, `GEMINI.md`, `.cursorrules`,
>   `.github/copilot-instructions.md`, `.windsurfrules`, `.trae/` rules or any other Agent-specific
>   instruction file. If such files already exist, leave them unchanged.
> - The section must say: the skill entry is `iam/SKILL.md` in the protocol source; its absolute
>   path can differ per machine, so resolve it from a skill you have loaded rather than hardcoding
>   a machine path. Before any task, run `--whoami` as the protocol directs; criteria come solely
>   from its output and must not be invented. Plain language enters each state: "we need X" →
>   define, "dispatch it" → dispatch, "you are dev-01" → execute, "accept it" → verify,
>   "what's the status" → status.
> - Preserve the file's existing content and tone; do not paste the whole protocol.
>
> **Step 4 · Link self-check (mandatory — put the results in the report)**: there is only one copy
> of the skill on the machine; each selected host's skills dir must contain an **absolute symlink
> pointing at the protocol source's `iam/`**, never a copied `iam/` directory. First run:
>
> ```
> python3 <protocol-source>/tools/deploy.py --target <project-root> --status --json
> ```
>
> Check four fields for every selected host:
> - `"skill"` must be `"symlink"`; `"missing"` → re-run step 2; `"dir"` → it is a COPY, re-run with
>   `--force` so the tool replaces it with a link.
> - **`"symlink"` alone is not enough**: also require `"target_exists": true` (target exists and
>   contains `SKILL.md`), `"on_target": true` (target is this run's protocol source `iam/`) and
>   `"target"` equal to `<protocol-source>/iam`. Any mismatch (dangling link, old directory,
>   another copy) is a failure: re-run step 2 — the tool automatically re-points a stale link at
>   the current source; no `--force` needed.
> - Cross-check with `readlink -f <project-root>/<host>/skills/iam`; the output must equal
>   `<protocol-source>/iam`.
> - Also use plain `readlink <project-root>/<host>/skills/iam` to see the **raw target**: it must
>   start with `/`. A `../..` ladder means an older tool wrote a relative link — re-run step 2 and
>   it will be rewritten as absolute (same target, no `--force`).
> - `find . -maxdepth 4 -type d -name iam -not -path './docs/*'` must print nothing — output means
>   a second copy; delete the copy and re-run with `--force`. `find . -maxdepth 4 -type l -name iam`
>   must list **every selected entry**. Extra links are fine as long as they are not yours: the
>   project may already have an iam link for a host the user did not select, or a stale link pointing
>   at an old path. **Do not delete those** — name them in the report instead of failing the check.
> - In `--status`, `"agents_md"` must be `"pointer": true` with `"pointer_kind": "agent-authored"`
>   (you wrote the block in step 3). `"pointer_kind": "none"` means the markers did not land — go
>   back to step 3; this is not a link failure.
> - Entry paths: Claude Code `.claude/skills/iam`, WorkBuddy `.workbuddy/skills/iam`, Gemini CLI
>   `.gemini/skills/iam`, OpenCode `.config/opencode/skills/iam`, generic `.agents/skills/iam`,
>   Zcode `.zcode/skills/iam`. Create only for selected Agents; do not overwrite someone else's
>   existing Skill. If a symlink cannot be created, report the failure — never fall back to copying.
>
> Also run `python3 <protocol-source>/tools/collab.py --selftest` locally (expect all passed).
> Run `--whoami` only if the ledger exists; this round left it untouched or it never existed — skip
> it and do not treat its failure as a deployment failure.
>
> **Boundaries**:
> - Preserve the project's existing files, rules and data; do not overwrite or break them.
> - You are only installing the "collaboration capability"; do not actually create tasks, dispatch,
>   execute or accept work on my behalf.
> - Handle the ledger as described above: no hand-edits, no copying the old manifest, no layout
>   migration.
> - Report anything you could not do truthfully; do not invent results.
>
> **Final report**: which paths you changed and why, **which Agents you ended up supporting
> (including yourself)**, **whether each Skill entry is a link or a copy (paste the key
> `--status --json` output and each `readlink -f` result)**, **ledger status (already present and
> untouched / not initialized / initialized with the ID I supplied)**, and anything left undone.

想让提示词带上项目的现场信息（已有哪些入口、哪些 host 目录）？在项目目录跑：

```sh
python3 <协议源>/tools/deploy.py --prompt
```

它会生成一份按现场定制的**英文**版本。

Want a version pre-filled with the project's current state (which entries and host dirs already exist)? Run the command above in the project directory. It generates a site-specific **English** prompt.

两条主路径与可选工具的完整对照见 [`DEPLOY-README.md`](./DEPLOY-README.md)。
See [`DEPLOY-README.md`](./DEPLOY-README.md) for the full comparison of both paths and the optional tools.
