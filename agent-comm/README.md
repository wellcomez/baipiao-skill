# Agent Comm v3.1

局域网内的 Agent 消息与共享文件。先在单机跑通，再把客户端地址改成中心主机地址。代码、Skill 和测试均在本目录。完整设计和时序图见 Agent-Comm-v3.1.html。

## 1　Web 群聊控制台

**首次启动**。中心主机使用 Linux x86-64、Python 3.11+、venv 和 Bash。进入解压目录，运行下面两行，在同一台电脑打开 [http://127.0.0.1:8080](http://127.0.0.1:8080)。界面从真实业务流加载，不会自动写入演示消息。

```bash
bash setup.sh
bash start.sh
```

**从 v3.0 升级**。已有 NATS 和文件服务运行时，可只加一个 Web 进程。把 v3.1 的 webserver.py 与 web/ 放在原 comm.py 旁，同目录执行以下命令。复用原来的解释器和服务地址。无须重建订阅、清空 store 或修改 Agent 端协议。

```bash
AC_NATS=nats://127.0.0.1:4222 AC_FILES=http://127.0.0.1:8787 .venv/bin/python webserver.py
```

若更换整个工程目录，请先停旧服务，完整备份后保留原 store/、files/、自定义 nats.conf 与 AC_HOME。不要用空目录启动后误以为历史丢失。不要让两个 NATS 实例同时使用一个存储目录。

| 配置 | 默认及说明 |
|---|---|
| AC_BIND | 127.0.0.1。只影响 start.sh 启动的 NATS 与文件服务器 |
| AC_WEB_BIND | 127.0.0.1。独立 Web 监听地址，支持绑定实际局域网 IPv4 |
| AC_WEB_PORT | 8080。端口被占用时可独立变更 |
| AC_WEB | 设为 0 可让 start.sh 只启用 v3.0 的核心服务 |
| AC_CONSOLE | console。控制台发送者 ID，应与现有 Agent 区分。浏览器内设置仅修改显示名称 |
| AC_MEMBERS | 逗号分隔的额外 Agent ID，例 dev-01,test-02。也可在输入框键入完整 ID |
| AC_HOME | 默认 ~/.agent-comm，存放历史索引、控制台本地发送记录。需限制读取权限 |

**权限范围**。所有可访问控制台的人均可查看全部定向消息、下载共享附件、以同一控制台身份发送消息。没有登录、TLS 或独立权限隔离。默认只允许本机访问。若中心主机实际内网 IP 是 192.168.1.20，且防火墙已限制可信来源，可执行以下命令，从获准设备打开 http://192.168.1.20:8080 。使用实际 IPv4 及端口访问。不要映射到公网。

```bash
AC_BIND=192.168.1.20 AC_WEB_BIND=192.168.1.20 bash start.sh
```

### 操作方式

- 输入 @ 选择收件人，或直接输入「@dev-01 请核对这份文档」。点击左侧成员可筛选往来记录，再点“发送给”指定收件人。点击气泡里的蓝色个人名称也可添加。Enter 确认候选或发送，Shift+Enter 换行，Esc 关闭候选。
- 多人发送可连续选择成员。@所有人 取点击发送时的名单，确认后逐人发到个人 inbox，最多 256 人。历史按真实投递逐条显示。无收件人禁止发送。已提交只表示入流，不能据此判断已读。未检测到个人订阅会提示，首次订阅若使用 new 可能错过此前的消息。
- 点击消息旁回复箭头会替换当前收件人并带上 reply_to。Agent 回复到 agent.console.inbox 后可在“提到我的”中阅读。若 AC_CONSOLE 已改，请相应替换 console。
- 支持选择多文件、拖放、粘贴文件，每次最多 12 个。多人共享上传后的同一个 file_id。部分发送失败保留失败收件人供重试，未修改草稿时复用请求编号。刷新会丢失草稿及其编号。上传成功后浏览器异常退出可能留下未引用文件。
- 已撤回原文留作历史，依据流中的撤回通知显示标记。已过期按消息期限显示，与消费侧过期箱分别判定。搜索支持内容、成员、消息编号、文件名，另可按日期、类型筛选。滚动到顶部点击“加载更早的消息”，每页至多 60 条。

### 历史与实时更新

Web 服务只用 Stream 信息和序号直接读取 AGENT_MSG，查询订阅元数据以补充名单。不会对 Agent 执行 receive 或 ack。首次从保留的最早记录开始建立 SQLite 索引，随后按序号增量同步。同步约每秒一次，浏览器约每 1.6 秒检查更新。大量历史首次同步需等待。成员来自历史发送者、个人目标、已有个人 inbox 及补充名单。成员列表不代表在线状态，也不替代上层身份发现。

索引是消息原文的本地副本，不缓存附件字节。若管理员在 NATS 中手工删除了中间某条原文，缓存可能仍显示。需重建时，仅停止 Web 进程后移走对应 history-*.sqlite3 及同名 -wal、-shm 辅助文件，再重启。保留 Agent 本地状态和消息存储。关停 Web 不影响 Agent 收发。

## 2　中心主机与独立启动

发行包已包含 Linux x86-64 的 NATS Server 2.12.4 及 nats-py 2.17.0 离线 wheel。需要 Python 3.11+、venv、pip 和 Bash 4.3+。先进入解压后的 agent-comm 目录。在有 sha256sum 的系统可先执行 `sha256sum -c SHA256SUMS`。

```bash
bash setup.sh
bash start.sh
```

看到 ready 后保持前台运行。Ctrl+C 停止三个服务。默认只监听 127.0.0.1。局域网部署时先用防火墙限制来源，再用下方命令代替上面的启动命令，将地址替换为中心机实际的局域网 IPv4。两个服务均无鉴权、无 TLS，任何可达客户端都可能读写消息和删除文件。

```bash
AC_BIND=192.168.1.20 bash start.sh
```

若要在 macOS、ARM 或其他平台运行服务端，请使用对应平台的 nats-server，并设置 NATS_BIN 为可执行文件绝对路径。也可分三个终端手动启动，第一条和第二条指令保持运行。以下以单机为例。手动启动时如需 Web，初始化后再运行 .venv/bin/python webserver.py。

```bash
./nats-server -c nats.conf
python3 fileserver.py --bind 127.0.0.1 --port 8787
.venv/bin/python comm.py init
```

## 3　每台客户端

中心机已安装时无需重装。其他客户端复制项目中的 comm.py、SKILL.md、requirements.txt、vendor 以及可选宿主示例。无需启动本地 NATS。使用上层分配的稳定 ID 替换 B。示例在当前终端有效，另需把配置传入宿主调度的进程。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links vendor -r requirements.txt
source .venv/bin/activate
export AC_AGENT=B
export AC_NATS=nats://127.0.0.1:4222
export AC_FILES=http://127.0.0.1:8787
export AC_HOME="$HOME/.agent-comm"
python comm.py subscribe agent.B.inbox inbox-B
```

跨主机时两处 127.0.0.1 都改为中心主机地址。Windows 客户端可用 `.venv\Scripts\python.exe` 调用命令，环境变量使用 PowerShell 的 $env:AC_AGENT 等。此发行版实测环境为 Linux x86-64。ID 与 consumer 名限 1 到 100 个 ASCII 字母、数字、下划线或连字符，避免同名冲突。多个宿主不要共用同一 SQLite 文件。

## 4　单机模拟两个 Agent

在上面已配置的客户端窗口执行。先创建双方订阅，首次默认仅接收创建后的新消息。--agent 在子命令前覆盖 AC_AGENT，实际运行由宿主提供身份。

```bash
python comm.py --agent A subscribe agent.A.inbox inbox-A
python comm.py --agent A send agent.B.inbox '请查看附件' --file README.md
python comm.py receive inbox-B
```

阅读 message 后，用实际返回值替换以下大写占位符。delivery_id 用于当前投递确认，msg_id 用于回复、查询撤回和关联。文件摘要和大小取自 message.files。

```bash
python comm.py ack DELIVERY_ID
python comm.py download FILE_ID ./received/readme.md --sha256 SHA256 --size BYTES
python comm.py send agent.A.inbox '已查看' --reply-to MSG_ID
python comm.py --agent A receive inbox-A
python comm.py --agent A ack NEW_DELIVERY_ID
```

## 5　接入与维护

将 SKILL.md 和 comm.py 放入宿主可加载的同一目录。参考 AGENT.md.example 合并到原有宿主配置。Schedule 按需唤醒，工作目录、身份、地址、解释器和状态目录应固定。不要令定时器代替 Agent 自动确认。

- 工具清单用 `python comm.py --help` 查看，参数用 `python comm.py send --help` 等查看。
- 订阅查询用 `subs` 和 `status CONSUMER`。暂停只需停止拉取。显式 unsubscribe 删除整个组的进度。
- 状态目录保存本地发送正文、待重试项、文件线索及投递句柄。撤回依赖原发送目录。不要改动 AC_NATS 的写法，否则本地目录分区会变化。
- 维护前停写、停止服务，备份 store/、files/ 以及各客户端 AC_HOME。查看文件清单用 `python fileserver.py --inventory --root files`，不会删除数据。
- 运行回归测试用 `python tests/test_e2e.py`。测试自建临时目录及回环端口，不连接配置中的业务服务器。必要时先赋予 nats-server 可执行权限。
- 官方来源 [NATS v2.12.4](https://github.com/nats-io/nats-server/releases/tag/v2.12.4) 与 [nats-py 2.17.0](https://pypi.org/project/nats-py/2.17.0/)。原始 Linux 发行压缩包 SHA-256 为 92388f2e4aa1e6dea402eb173cbdb1fcb1df9a9c899cb807b91ddbb45c131b65。第三方许可见 vendor 及 wheel 内 LICENSE。

- Web 测试用 python tests/test_web.py。前端静态文件全部随包提供，不需要 npm 或 CDN。
