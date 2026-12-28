请让这个项目具备 iam 多智能体协作能力。具体怎么落地，你自己判断，不用问我技术细节——
但有一件事必须先问我：**这个项目要支持哪些 Agent**（见第一步）。

**第一步 · 先问清楚范围：要支持哪些 Agent（这是需求决策，务必让我选，别自己定）**：
动手之前，把下面的候选清单列给我，让我勾选。能拿到原生 skill 符号链接的候选是：
- Claude Code、WorkBuddy、Gemini CLI、OpenCode、通用 `.agents/` 约定、Zcode；
- **全部支持**（勾这一项等于把上面全选）。

在同一轮选择中提供一个独立的可选项「同时部署 Agent-Comm（点对点聊天和文件传输）」，默认不勾选。「全部支持」只表示宿主范围。已有明确选择时直接沿用。仅在选中聊天时，给第二步部署命令追加 `--with-agent-comm`，采用相同的宿主范围。若旧版工具不支持此选项，使用 https://github.com/wellcomez/agent-comm 的独立安装器 tools/deploy.py，传相同 --target、--only 和 --no-pointer。
安装成功后，在第三步的 IAM 标记区块外单独提示「已安装时可加载 ~/.agent-comm/client/SKILL.md 进行点对点通信」，避免重复。运行 `python3 ~/.agent-comm/client/tools/doctor.py`，仅在用户提供可信服务地址时使用同目录的 configure.py 配置。区分安装、配置和注册，报告待配置项。不要代替其他窗口注册。聊天失败时继续 IAM 流程。

CodeBuddy、Qoder、GitHub Copilot、Cursor 不需要额外目录或文件引用——只要项目根有
`AGENTS.md`，它们就能用；不要为它们创建 `.codebuddy/`、`.qoder/`、`.github/`、`.cursor/`
目录，也不要写 `iam-*` 命令文件。

**一条硬规则：你自己必然在名单里。** 判断一下你此刻正运行在哪个 Agent 里，把对应那项默认勾上，
而且不许我取消——因为我就在通过这个 Agent 使用这套能力，它必须能用。其余的由我勾选；
我没勾的，一律不要动。

**范围纪律**：只给"你 + 我勾选"且支持符号链接的 Agent 建最小目录和链接。没选中的，
哪怕项目里已经有它的配置目录，也别去改；更不要凭空造一堆没人用的目录和文件。

**iam 是什么**：一套公开的多智能体协作协议，源码在
`https://github.com/wellcomez/baipiao-skill`（公开仓库，可自行获取和阅读）。它让这个项目
之后被任何 Agent 打开时，都能发现一套共同约定：有哪些角色、怎么定任务 / 派发 / 执行 / 验收 /
查状态，以及判据从哪里来——而不是每个 Agent 各做一套。

**协议源是什么、怎么拿（关键，别拿错）**：协议源就是这台机器上"已安装的 iam skill 本体"，
全机只有一份，规范位置是 `~/.iam/protocol/`（由 `gh skill install wellcomez/baipiao-skill`
或协议自带的 `tools/install.py` 安装）。按这个顺序确定：
- 如果你此刻已经加载了 iam skill：解析你读到的 `iam/SKILL.md`（它通常是符号链接），
  它真正指向的那份就是协议源，直接用它。
- 否则若 `~/.iam/protocol/` 存在、且里面有 `tools/collab.py` 和 `iam/SKILL.md`：用它。
- 都没有，就以 **Git 克隆为主**：
  `git clone https://github.com/wellcomez/baipiao-skill.git ~/.iam/protocol`
  （有 `gh` 也可以 `gh repo clone wellcomez/baipiao-skill ~/.iam/protocol`）。
  **固定装到 `~/.iam/protocol/`**：不要装进当前项目，也不要装到临时目录——这份副本要长期稳定存在，
  所有链接都指向它。
- 只有 git/gh 都不可用时，才退而求其次用别的办法把仓库内容放到 `~/.iam/protocol/`。
- **不要**把本机随便一个"带 `tools/deploy.py` 的目录"当协议源——那可能是过期的旧副本。
  也**不要**把协议复制进当前项目：项目里只允许符号链接和 `.iamdb/` 账本。
- 拿到后确认那里有 `tools/deploy.py` 和 `iam/SKILL.md`，再往下做。

**第二步 · 把确定性的事交给工具做（尤其"建链接"这一步）**：用上面确定的协议源里的
`tools/deploy.py`，对当前项目跑下面这条命令（尖括号里的内容你自己替换成实际值）：

```
python3 <协议源>/tools/deploy.py --target <项目根> --only <keys> --no-pointer --no-verify
```

- `<keys>` = 第一步选中的 host key，逗号分隔：`shared`、`claude`、`workbuddy`、`gemini`、
  `opencode`、`zcode`。勾了"全部支持"就把这 6 个**全部列上**——**不要省略 `--only`**：
  省略只会处理项目里已经存在的 host 目录，可能一个链接都不建。
- `--no-pointer`：`AGENTS.md` 那段你亲手写（见第三步）。
- `--no-verify`：账本这轮不动，而工具的 `--verify` 会跑需要账本的 whoami；自检按第四步自己做。
- **不要**加 `--no-native`：建链接这件事必须交给工具，手工建的往往是副本不是链接。

工具只做三件事：写 `AGENTS.md` 指针（你跳过这条）、给选中的 host 建**指向协议源 `iam/` 的
绝对路径符号链接**、写 `.deploy-manifest.json` 记账。它**不复制协议、不建账本、不写命令文件、
不做卸载**。

**账本这次不要动**：账本是项目里的 `.iamdb/collab-files.txt` 加 `.iamdb/` 目录。
- 如果 `.iamdb/collab-files.txt` 已经存在（哪怕看起来是旧布局）：**什么都不做**，保留原状；
  不要把旧清单 `cp` 到别处、不要重新初始化、不要 hand-edit、也不要顺手迁移布局。
  在报告里如实说明"账本已存在，未改动"。
- 只有清单确实不存在、且你判断需要初始化时，才走协议自带的初始化：

```
python3 <协议源>/tools/collab.py --project-root <项目根> --init --coord <调度者ID> --authorizer <授权人名字>
```

  并且**必须先问我**调度者 ID 和授权人名字——这两个是身份 / 授权参数，**禁止自己编造**。
  ID 走 `ROLES.md` § ID naming：`<角色前缀>-<标识符>`（如 `GM-wang`、`dev-yihao`、`dev-01`），编号或
  名字都可以，非空、不含空格即可。工具会拒绝重复初始化已存在清单的项目，别绕开它。
  **只问一次**：我拒答或说"你定"，就是授权给你——用 `GM-lead` 作调度者 ID、系统用户名（去掉空格等
  非法字符）作授权人，直接初始化，并在报告里写明这两个默认值（之后可改）。问一次是必须，问第二轮
  是缺陷，不要停在那里反复解释。
- 给项目"装协作能力"（写 `AGENTS.md` + 建链接）和"初始化账本"是两件事；前者不需要动账本。

**第三步（你亲手做）· 只写项目根 `AGENTS.md`**：这是需要判断力、工具替不了的部分。
- 没有 `AGENTS.md` 就建一个；有的话先读完整内容，把那一小段入口放在**语义上最合适的位置**
  （通常靠近现有的"约定 / 工作流 / 规则"章节，别机械贴到末尾）。
- 用下面这两行 HTML 注释标记把内容包住（原样写，别改里面的字；渲染后它们不可见，只用于日后定位）：

```
<!-- iam:deploy:begin (agent-authored) -->
（你写的入口段）
<!-- iam:deploy:end -->
```

  如果你复制这段提示词时这两行注释被渲染器吞掉了（有些工具会剥掉 HTML 注释），就按标记文本
  `iam:deploy:begin (agent-authored)` 和 `iam:deploy:end` 自己补成 `<!--` … `-->` 的形式。
  注意作者注必须正好是 `(agent-authored)`——工具自己写的块是 `(managed by tools/deploy.py)`，
  `--status` 靠这两个注区分是谁写的。
- **不要创建或编辑** `CLAUDE.md`、`GEMINI.md`、`.cursorrules`、`.github/copilot-instructions.md`、
  `.windsurfrules`、`.trae/` 规则或任何 Agent 专属指令文件。如果这些文件已经存在，保持原样。
- 这段入口要讲清：协议技能入口是协议源里的 `iam/SKILL.md`；协议源的绝对路径可能因机器而异，
  能解析符号链接就从你已加载的 skill 解析，**不要写死一个机器路径**。做任何任务前先按协议自带
  方式跑 `--whoami`，判据一律以它的输出为准、不得自行编造；并说人话就能进状态：
  「我们要做 X」→ 定任务，「派发吧」→ 派发，「你是 dev-yihao」→ 执行，「验收一下」→ 验收，
  「现在什么情况」→ 查状态。
- 保留文件原有内容与语气，不要粘贴整份协议。

**第四步 · 链接自检（硬要求，必须做，结果写进报告）**：协议技能在机器上只有一份；每个选中的
host 的 skills 目录里放的必须是**指向协议源 `iam/` 的绝对路径符号链接**，不是复制出来的 `iam/` 目录。
先跑：

```
python3 <协议源>/tools/deploy.py --target <项目根> --status --json
```

逐个看选中 host 的四个字段：
- `"skill"` 必须是 `"symlink"`；报 `"missing"` → 重跑第二步命令；
  报 `"dir"` → 那是副本，重跑并加 `--force` 让工具替换成链接。
- **`"symlink"` 还不够**，必须同时满足：`"target_exists": true`（链接目标真的存在、
  里面有 `SKILL.md`）、`"on_target": true`（目标正是这次确定的协议源 `iam/`）、
  `"target"` 等于 `<协议源>/iam`。三者任一不满足（断链、指向旧目录/别的副本）都算失败：
  重跑第二步命令——工具会自动把指向旧源的链接重接到当前协议源，不需要 `--force`。
- 不放心也可以对每个选中 host 再解析一次实际目标交叉验证：

```
readlink -f <项目根>/<host>/skills/iam
```

  输出必须等于 `<协议源>/iam`。
- 再用不带 `-f` 的 `readlink <项目根>/<host>/skills/iam` 看**原始目标**：必须以 `/` 开头。
  如果看到的是一串 `../..` 阶梯，说明那是旧工具写的相对链接——重跑第二步命令，工具会就地把它
  换成绝对路径（同一目标，不需要 `--force`）。
- 另外，项目里 `find . -maxdepth 4 -type d -name iam -not -path './docs/*'` 应该没有输出——
  有就说明复制出了第二份，删掉副本、用 `--force` 重跑；
  `find . -maxdepth 4 -type l -name iam` 至少要列出**全部选中的入口**。多出来的链接只要不是你建的
  就不算失败：项目里可能本来就有未选中 host 的 iam 链接，或指向旧路径的遗留断链。**别去删它们**，
  在报告里点名说明即可。
- `--status` 里还要看 `"agents_md"`：应为 `"pointer": true` 且 `"pointer_kind": "agent-authored"`
  （因为第三步是你手写的）。若是 `"pointer_kind": "none"`，说明标记没写进去，回第三步补，别当成链接故障。
- 链接路径分别是：Claude Code 的 `.claude/skills/iam`、WorkBuddy 的 `.workbuddy/skills/iam`、
  Gemini CLI 的 `.gemini/skills/iam`、OpenCode 的 `.config/opencode/skills/iam`、通用
  `.agents/skills/iam`、Zcode 的 `.zcode/skills/iam`。只为选中的 Agent 建，不要覆盖别人已有的
  Skill。符号链接建不了就如实报失败，不要改成复制。

本地自检另外跑 `python3 <协议源>/tools/collab.py --selftest`（应全绿）。
`--whoami` 那条只在账本存在时才跑；账本这轮没动或本来就没有，就跳过，别把它失败当成部署失败。

**约束**：
- 保留项目现有的文件、规则和数据，不覆盖、不破坏；
- 你只是把"协作能力"装好，不要真的替我去创建任务、派发、执行或验收；
- 账本按上面说的处理，不要 hand-edit、不要 cp 旧清单、不要迁移旧布局；
- 做不到的部分如实说明，不要编造。

**完成后报告**：你改了哪些路径、为什么这么放、用了什么方式、**最终支持了哪些 Agent（含你自己）**、
**每个 Skill 入口是链接还是副本（贴 `--status --json` 的关键输出，并说明 `readlink -f` 的解析结果）**、
**账本状态（已存在未动 / 本次未初始化 / 已初始化并注明我问到的 ID）**、哪些没做成。
