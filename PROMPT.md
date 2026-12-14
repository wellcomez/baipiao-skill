# 纯提示词模式 · 选一份语言 / Plain-prompt mode · pick one language

这是纯提示词模式的入口。中英文已拆成两份独立文件——**打开对应语言那份，整份复制粘贴给项目里的任意 Agent 即可**，不用填任何占位符，也不要求它装过技能或斜杠命令。

This is the entry point for plain-prompt mode. Chinese and English live in two separate files — **open the one in your language and copy the whole file to any Agent in your project**. No placeholders, no installed skill or slash command required.

- **中文版**：[PROMPT.zh-CN.md](./PROMPT.zh-CN.md)
- **English version**: [PROMPT.en.md](./PROMPT.en.md)

两版内容逐条对应，修改时请同步维护；都含最新的绝对路径、指针作者注与自检口径。
The two versions correspond item by item — keep them in sync when editing. Both carry the current absolute-link, pointer-author-note and self-check rules.

想让提示词带上项目的现场信息（已有哪些入口、哪些 host 目录）？在项目目录跑 `python3 <协议源>/tools/deploy.py --prompt` 会生成一份按现场定制的**英文**提示词。

Want a version pre-filled with the project's current state? Run `python3 <protocol-source>/tools/deploy.py --prompt` in the project directory to generate a site-specific **English** prompt.

两条主路径与可选工具的完整对照见 [`DEPLOY-README.md`](./DEPLOY-README.md)。
See [`DEPLOY-README.md`](./DEPLOY-README.md) for the full comparison of both paths and the optional tools.
