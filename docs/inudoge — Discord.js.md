# inudoge — Discord.js

## 文档信息

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 2026.12.21 |
| 最后更新 | 2026-12-21 |
| 本文档负责 | Discord 命令、引擎子进程管理、响应校验、卡片展示、背包分页、交互权限、错误文案与 Bot 测试 |
| 不负责的内容 · 游戏与运维 | 游戏规则、概率、时间语义、跨组件命名、日志与部署见《核心设计、日志与部署》§2.1、§3.1、§5.2、§5.3、§7.1、§8.4、§8.6、§8.8。 |
| 不负责的内容 · 引擎 | 协议、操作依赖、配置校验、抽样、引擎错误码和测试见《C++ 引擎》§1.2、§3.7、§4.1、§6.1、§8.1、§11.2、§12.1–12.3。 |
| 不负责的内容 · 数据 | 数据库、静态 JSON、卡片编号和图片生成校验见《SQL 与数据架构》§2.1、§5.1、§7.1、§8.2。 |

## 目录

- [1 Bot 职责（Bot Responsibility）](#bot-1)
  - [1.1 交互边界（Interaction Boundary）](#bot-1-1)
- [2 项目结构（Project Structure）](#bot-2)
  - [2.1 目录结构（Directory Layout）](#bot-2-1)
  - [2.2 依赖与脚本（Dependencies and Scripts）](#bot-2-2)
  - [2.3 命令部署（Command Deployment）](#bot-2-3)
- [3 配置（Configuration）](#bot-3)
  - [3.1 环境变量（`env.js`）](#bot-3-1)
  - [3.2 固定常量（`constants.js`）](#bot-3-2)
- [4 引擎集成（Engine Integration）](#bot-4)
  - [4.1 调用入口与环境白名单（`engineRunner.js`）](#bot-4-1)
  - [4.2 进程生命周期（Process Lifecycle）](#bot-4-2)
  - [4.3 超时处理（Timeout）](#bot-4-3)
  - [4.4 协议校验（Protocol Validation）](#bot-4-4)
  - [4.5 调用结果分类（Failure Handling）](#bot-4-5)
  - [4.6 进程与输出限制（Process Limits）](#bot-4-6)
- [5 命令（Commands）](#bot-5)
  - [5.1 每日抽卡（`/draw`）](#bot-5-1)
  - [5.2 个人资料（`/inudoge profile`）](#bot-5-2)
  - [5.3 背包（`/inudoge inventory`）](#bot-5-3)
- [6 Discord 展示层（Presentation）](#bot-6)
  - [6.1 卡片消息（Embed）](#bot-6-1)
  - [6.2 卡图附件（Card Image Attachment）](#bot-6-2)
  - [6.3 稀有度颜色（Rarity Colors）](#bot-6-3)
- [7 背包分页（Inventory Pagination）](#bot-7)
  - [7.1 按钮标识与无状态分页（Custom ID and Stateless Pagination）](#bot-7-1)
  - [7.2 按钮状态（Buttons）](#bot-7-2)
  - [7.3 按钮交互（Button Interactions）](#bot-7-3)
- [8 交互权限（Interaction Permissions）](#bot-8)
  - [8.1 服务器限制（Guild Restriction）](#bot-8-1)
  - [8.2 操作人校验（Interaction Ownership）](#bot-8-2)
- [9 错误映射（Error Mapping）](#bot-9)
  - [9.1 错误码与用户文案（Error Messages）](#bot-9-1)
  - [9.2 内部诊断（Internal Diagnostics）](#bot-9-2)
- [10 Bot 测试（Bot Tests）](#bot-10)
  - [10.1 测试边界（Test Scope）](#bot-10-1)
  - [10.2 引擎调用与错误测试（Engine Integration Tests）](#bot-10-2)
  - [10.3 命令与交互测试（Command and Interaction Tests）](#bot-10-3)

<a id="bot-1"></a>

## 1 Bot 职责（Bot Responsibility）

本章界定 Discord 交互层负责哪些工作，以及哪些结果必须交由引擎计算。

<a id="bot-1-1"></a>

### 1.1 交互边界（Interaction Boundary）

接收斜杠命令（slash command）或按钮交互 → 校验交互与权限 → 确认交互 → 调用引擎 → 校验响应 → 更新消息。

- Bot 必须负责命令注册、交互确认、服务器与操作人权限、嵌入消息（embed）、图片附件、翻页按钮和错误文案。
- Bot 必须通过 `engineRunner.js` 调用 `draw`、`profile` 或 `inventory`，禁止向玩家开放 `health` 和 `migrate`。
- Bot 禁止自行计算每日资格、稀有度概率、保底（pity）、卡片选择或个人统计。
- Bot 必须使用引擎返回的背包页，禁止再次筛选、排序或切页。
- 命令结果、当日抽卡结果、背包消息及错误提示必须公开，唯一例外是 §8.2 规定的非所有者翻页提示。
- 三个斜杠命令必须使用 `deferReply()` 公开确认，禁止设置 `ephemeral` 或 `MessageFlags.Ephemeral`。

<a id="bot-2"></a>

## 2 项目结构（Project Structure）

本章说明命令、服务和组件分别放在哪里，以及如何安装依赖和注册命令。

<a id="bot-2-1"></a>

### 2.1 目录结构（Directory Layout）

```text
bot/
├── package.json
├── package-lock.json
├── eslint.config.js
├── index.js
├── deploy-commands.js
├── config/
│   ├── constants.js
│   └── env.js
├── commands/
│   ├── draw.js
│   └── inudoge.js
├── services/
│   ├── engineRunner.js
│   ├── engineProtocol.js
│   ├── logger.js
│   └── permissionService.js
├── presentation/
│   ├── cardMessage.js
│   ├── profileMessage.js
│   ├── formatters.js
│   └── errorMessages.js
└── components/
    └── inventoryPagination.js
```

| 文件或目录 | 职责 |
| --- | --- |
| `index.js` | 启动客户端，在 `interactionCreate` 中分派命令和背包按钮交互 |
| `deploy-commands.js` | 注册指定服务器的命令 |
| `config/` | 校验环境变量并集中定义常量 |
| `commands/draw.js` | 处理每日抽卡 |
| `commands/inudoge.js` | 处理个人资料和背包子命令 |
| `services/engineRunner.js` | 引擎唯一调用入口，管理队列、进程、超时、输入输出流、退出与清理 |
| `services/engineProtocol.js` | 校验响应版本、操作名、结果字段和特定错误的附加字段 |
| `services/logger.js` | 记录请求和脱敏后的内部诊断 |
| `services/permissionService.js` | 检查服务器与交互归属 |
| `presentation/cardMessage.js` | 为抽卡、当日结果和背包构建卡片消息及附件 |
| `presentation/profileMessage.js` | 根据引擎返回的统计值构建个人资料消息 |
| `presentation/formatters.js` | 格式化日期时间与概率 |
| `presentation/errorMessages.js` | 管理面向玩家的错误提示和兜底文案 |
| `components/inventoryPagination.js` | 生成翻页按钮，从按钮标识还原查询条件，按消息 ID 防止并发更新 |

<a id="bot-2-2"></a>

### 2.2 依赖与脚本（Dependencies and Scripts）

`bot/` 是 npm 包根目录（Package Root）。在该目录下安装依赖并执行以下脚本。

- `package.json` 应当固定 Node.js 主版本，声明运行时依赖 `discord.js` 和 `dotenv`。
- 仓库必须保留 `package-lock.json`，生产安装必须使用锁定的依赖版本。
- `package.json` 必须提供以下四个脚本。

| 命令 | 用途 |
| --- | --- |
| `npm start` | 启动 Bot |
| `npm run deploy-commands` | 注册或更新目标服务器的命令 |
| `npm test` | 显式定位仓库根目录下的 `tests/bot/`，执行 §10.2 和 §10.3 的测试 |
| `npm run lint` | 按 `eslint.config.js` 检查代码 |

<a id="bot-2-3"></a>

### 2.3 命令部署（Command Deployment）

组装程序时必须在对应版本的 `bot/` 目录执行 `npm ci --omit=dev`。命令注册必须使用已切换到运行路径的 Bot。

```bash
cd /opt/inudoge/bot
npm run deploy-commands
```

- 部署环境必须为命令注册提供 `DISCORD_TOKEN`、`DISCORD_CLIENT_ID` 和 `GUILD_ID`。
- 安装和更新必须在服务启动前注册命令，更新时必须先通过启动前的 `health`，见《核心设计、日志与部署》§8.4、§8.6。
- 回滚时必须用恢复后的 Bot 重新注册命令，无论更新是否已执行过注册，见《核心设计、日志与部署》§8.8。
- 命令注册失败时禁止将对应流程标为成功。

> 更新本地命令处理代码不会自动更新 Discord 端的命令定义。两者同步发布后，玩家看到的选项才能与 Bot 接受的参数一致。

<a id="bot-3"></a>

## 3 配置（Configuration）

本章区分 Bot 启动所需的环境变量、进程限制和界面常量。

<a id="bot-3-1"></a>

### 3.1 环境变量（`env.js`）

本地手动调试时，`bot/config/env.js` 使用 `dotenv` 显式加载仓库根目录下的 `local/.env`。`DATA_DIR`、`DB_PATH` 和 `MIGRATION_DIR` 均取绝对路径（Absolute Paths），见《核心设计、日志与部署》§4.3、§4.6。

生产服务由 systemd 通过 `EnvironmentFile=/etc/inudoge.env` 注入环境变量，不加载 `local/.env`。文件权限见《核心设计、日志与部署》§8.2。

| 环境变量 | 示例值或来源 | 用途 |
| --- | --- | --- |
| `DISCORD_TOKEN` | 由部署环境注入 | Discord 客户端认证与命令注册 |
| `DISCORD_CLIENT_ID` | 应用 ID 字符串 | 确定注册命令的应用 |
| `GUILD_ID` | 目标服务器 ID 字符串 | 限制命令注册与交互范围 |
| `DATA_DIR` | `/var/lib/inudoge/data` | 引擎读取卡片和配置 |
| `LOG_DIR` | `/var/lib/inudoge/logs` | 应用日志目录 |
| `DB_PATH` | `/var/lib/inudoge/db/inudoge.db` | 引擎数据库文件 |
| `ENGINE_BIN` | `/opt/inudoge/bin/inudoge-engine` | 启动引擎的可执行文件 |
| `MIGRATION_DIR` | `/opt/inudoge/sql` | 引擎迁移文件目录 |
| `NODE_ENV` | `production` | Node.js 运行环境 |

- `env.js` 必须在启动时一次性读取并校验上述变量，必需值缺失或无效时必须停止启动。
- Discord 标识符必须始终保留为字符串，禁止转换为 JavaScript `Number`，见《核心设计、日志与部署》§5.1。
- 禁止将令牌写入仓库、日志或引擎子进程环境。
- 禁止将 `ADMIN_WEBHOOK_URL` 注入 Bot 环境或由 Bot 读取运维通知凭据。

<a id="bot-3-2"></a>

### 3.2 固定常量（`constants.js`）

| 常量 | 值 | 用途 |
| --- | ---: | --- |
| `PROTOCOL_VERSION` | 1 | 统一注入并核对协议版本 |
| `ENGINE_TIMEOUT_MS` | 8000 | 每次引擎进程的执行时限，单位为毫秒 |
| `MAX_ENGINE_PROCESSES` | 4 | 同时运行的引擎进程上限 |
| `MAX_ENGINE_QUEUE` | 32 | 等待进程名额的请求上限 |
| `MAX_ENGINE_STDOUT_BYTES` | 1048576 | 单次标准输出上限，单位为字节 |
| `MAX_ENGINE_STDERR_BYTES` | 262144 | 单次标准错误输出上限，单位为字节 |
| `INVENTORY_PAGE_SIZE` | 1 | 首次打开背包和翻页时均固定查询一张卡片 |
| `MAX_DIAGNOSTIC_BYTES` | 2048 | §9.2 诊断摘录的 UTF-8 字节上限 |

- 进程限制、命令常量、分页常量与 §6.3 的颜色必须集中定义，禁止在各命令和组件中重复写入固定值。
- 游戏参数禁止写入 Bot 常量，配置归属见《核心设计、日志与部署》§4.4。

<a id="bot-4"></a>

## 4 引擎集成（Engine Integration）

本章规定 Bot 如何启动、限制和回收引擎进程，以及何时可以使用引擎输出。

<a id="bot-4-1"></a>

### 4.1 调用入口与环境白名单（`engineRunner.js`）

- `services/engineRunner.js` 是命令和组件调用引擎的唯一入口，禁止自行执行 `ENGINE_BIN`。
- 命令只提供 `action` 及操作参数，运行器必须统一注入 `PROTOCOL_VERSION`。
- 运行器必须使用 `spawn()` 或 `execFile()` 直接启动可执行文件，禁止通过 shell 拼接命令或用户输入。
- 子进程环境必须通过白名单（allowlist）逐项构造，仅传 `DATA_DIR`、`DB_PATH` 和 `MIGRATION_DIR`，见《C++ 引擎》§2.3。
- 禁止展开或直接继承 `process.env`，禁止传入 `DISCORD_TOKEN` 或 `ADMIN_WEBHOOK_URL`。

下例展示获得进程名额后的启动参数。输出监听和回收按 §4.2 至 §4.6 实现。

```js
import { spawn } from 'node:child_process';

const child = spawn(env.ENGINE_BIN, [], {
  shell: false,
  stdio: ['pipe', 'pipe', 'pipe'],
  env: {
    DATA_DIR: env.DATA_DIR,
    DB_PATH: env.DB_PATH,
    MIGRATION_DIR: env.MIGRATION_DIR
  }
});
```

<a id="bot-4-2"></a>

### 4.2 进程生命周期（Process Lifecycle）

1. `engineRunner.js` 接收调用参数，注入协议版本，按 §4.6 获取进程名额。
2. 启动引擎并设置计时器，监听子进程的启动错误、输出、退出状态和流关闭事件。
3. 在写入或关闭输入前，为 `child.stdin` 单独注册 `error` 事件监听器。
4. 通过 `stdin` 写入一个 UTF-8 JSON 请求并关闭输入，同时按 §3.2 的大小限制收集 `stdout` 和 `stderr`。
5. 等待子进程结束和输出流关闭，先检查超时、输入错误、输出限制与退出状态。
6. 仅在进程和输入输出均正常时，将完整的 `stdout` 和请求的 `action` 交给 `engineProtocol.js`，按 §4.4 解析并校验响应。
7. 返回已验证的响应或 §4.5 的 Bot 调用错误。
8. 在统一清理路径中取消计时器，确保每个已获取的名额只释放一次，随后调度排队请求。

- `child.stdin` 触发 `error`（例如 `EPIPE`）时必须按 `ENGINE_PROCESS_ERROR` 处理，丢弃输出并回收子进程。
- 禁止让未处理的输入流错误导致 Bot 进程退出。
- 实现必须覆盖成功、业务错误、启动失败、写入失败、异常退出、超时、输出过大、无效 JSON 和协议校验失败的清理路径。
- 使用 `spawn()` 时必须等待 `close` 后再解析完整输出，禁止仅凭 `exit` 假定输出已收完。
- 命令禁止使用原始输出、诊断信息或只通过部分校验的结果。

下面的写入函数由运行器调用。`failOnce` 必须按 §4.6 统一处理错误和进程回收，禁止在事件回调中直接释放名额。

```js
function sendRequest(child, request, failOnce) {
  child.stdin.on('error', error => {
    failOnce('ENGINE_PROCESS_ERROR', error);
  });
  child.stdin.end(JSON.stringify(request), 'utf8');
}
```

> 引擎提前关闭输入管道时，写入可能触发 [`EPIPE`](https://nodejs.org/api/errors.html#common-system-errors)。只监听子进程本身的错误会漏掉输入流事件。[Node.js 事件处理规则](https://nodejs.org/api/events.html#error-events)说明，未监听的 `error` 事件可能导致进程退出。

> [Node.js 子进程文档](https://nodejs.org/api/child_process.html#event-close)说明，进程退出时标准流可能仍然打开。过早解析可能把完整的响应误判为截断的 JSON。

<a id="bot-4-3"></a>

### 4.3 超时处理（Timeout）

- 引擎执行时限必须大于 SQLite 锁等待时限，当前分别为 8,000 毫秒和 5,000 毫秒，连接设置见《SQL 与数据架构》§2.6。
- 超时后 `engineRunner.js` 必须标记 `ENGINE_TIMEOUT`、终止子进程并丢弃该次调用的输出，禁止再解析迟到的响应。
- 运行器必须确认子进程已结束后再释放名额，禁止将发出终止信号等同于进程已经退出。

<a id="bot-4-4"></a>

### 4.4 协议校验（Protocol Validation）

协议版本、响应字段和各操作结果见《C++ 引擎》§3.6、§3.7、§4.1–4.3。`engineRunner.js` 先检查第 1 项。通过后，`services/engineProtocol.js` 依次检查第 2 至 5 项，再根据 `ok` 检查第 6 或第 7 项。

| 顺序 | 检查对象 | 通过条件 |
| ---: | --- | --- |
| 1 | 进程状态 | 输入写入成功、未超时、未超出输出限制、正常退出且退出码为 0 |
| 2 | `stdout` | 可解析为单个 JSON 对象 |
| 3 | `protocol_version` | 与 `PROTOCOL_VERSION` 严格相等 |
| 4 | `ok` | 类型为布尔值 |
| 5 | `action` | 与发出的合法操作名完全相同 |
| 6 | 成功响应 | 对应操作的必填结果完整、类型正确，存在的可选字段符合约定 |
| 7 | 失败响应 | `error_code` 和 `message` 均为字符串，特定错误的必填字段完整 |

- 第 1 项失败必须按 §4.5 的进程错误处理。
- 第 2 至 5 项及适用的第 6 或 7 项失败时，必须丢弃响应、记录诊断并返回 `ENGINE_PROTOCOL_ERROR`。
- `draw` 的 `draw.ur_rate_bp` 和 `draw.next_ur_rate_bp`、`profile` 的 `stats.current_ur_rate_bp` 必须按《C++ 引擎》§3.7 校验整数类型与范围。
- `inventory` 成功时必须核对 `page_size` 为 `1`，结果非空时 `cards` 必须恰有一张卡且 `first_obtained_at` 可解析。
- 背包结果为空时必须核对 `cards` 为空数组、`total_items` 与 `total_pages` 均为 `0`、`page` 为 `1`。
- 收到 `ALREADY_DREW_TODAY` 时必须额外校验 `today_card` 和 `next_draw_at`，缺失、结构错误或时间无法解析时禁止展示残缺结果。
- 结构合法但未识别的错误码必须使用 §9.1 的兜底文案。

<a id="bot-4-5"></a>

### 4.5 调用结果分类（Failure Handling）

`engineRunner.js` 先判定队列、超时和进程错误。退出码为 `0` 仍须通过 §4.4 的协议校验，才能按 `ok` 区分成功和引擎已处理的错误，见《C++ 引擎》§3.5。

| 结果 | 判定条件 | Bot 处理 |
| --- | --- | --- |
| 引擎成功 | 协议合法且 `ok` 为 `true` | 交给对应命令展示 |
| 引擎已处理的错误 | 协议合法且 `ok` 为 `false`，包括 `DB_ERROR` | 保留原错误码，按 §9.1 映射 |
| `ENGINE_PROTOCOL_ERROR` | 正常退出但输出不符合 §4.4，或背包按钮标识不符合 §7.1 | 拒绝使用无效数据并记录校验失败原因 |
| `ENGINE_PROCESS_ERROR` | 启动失败、`child.stdin` 写入错误、异常退出、非零退出码或任一输出超限 | 结束调用并记录进程状态 |
| `ENGINE_TIMEOUT` | 子进程执行超时 | 按 §4.3 终止并回收 |
| `ENGINE_BUSY` | 所有名额已占用且等待队列已满 | 拒绝本次调用，不启动子进程 |

<a id="bot-4-6"></a>

### 4.6 进程与输出限制（Process Limits）

1. 正在运行的进程数低于 `MAX_ENGINE_PROCESSES` 时，`engineRunner.js` 立即执行请求。
2. 所有名额均已占用且排队数低于 `MAX_ENGINE_QUEUE` 时，等待可用名额。
3. 等待队列已满时，返回 `ENGINE_BUSY`。

- 运行器必须分别按字节累计两个输出流，禁止按字符数估算。
- 任一输出超过 §3.2 对应上限时，必须终止进程并丢弃输出，按 `ENGINE_PROCESS_ERROR` 处理。
- 多个异常事件竞争时，必须只完成一次调用，禁止迟到的退出事件覆盖已确定的超时结果。

<a id="bot-5"></a>

## 5 命令（Commands）

本章定义玩家可以使用的三个命令，以及每个命令如何从引擎结果生成回复。

<a id="bot-5-1"></a>

### 5.1 每日抽卡（`/draw`）

1. 检查服务器权限，以当前交互发起人的字符串 ID 作为 `user_id`。
2. 调用并等待 `deferReply()`。生产环境每次检查《核心设计、日志与部署》§8.6 的 `STATE_DIR/update-in-progress`。标记存在或无法核实状态时，公开 `editReply()` 提示「系统正在维护，请稍后再试。」，不调用引擎。其余情况下通过 `engineRunner({ action: "draw", user_id })` 请求抽卡。此限制不改变查询、抽卡规则或引擎环境白名单。
3. `commands/draw.js` 按下表处理已验证的结果。新抽卡与当日结果均由 `presentation/cardMessage.js` 构建卡片和附件，命令调用 `editReply()` 完成回复。

| 结果 | 使用的字段 | 玩家看到的内容 |
| --- | --- | --- |
| 成功 | `card`、`draw.is_new`、`stats.total_draws` | 稀有度、卡名、系列、卡图、新卡或重复卡标记、累计抽数 |
| `ALREADY_DREW_TODAY` | `today_card`、`next_draw_at` | 今天已抽到的卡片及卡图、下一次抽卡的本地日期时间和相对时间 |
| 其他错误 | `error_code` | §9.1 的对应提示 |

- 当日重复请求必须用 `today_card` 复用 §6 的卡片展示逻辑，禁止再次调用抽卡操作。
- 当日响应没有提供的新卡标记和累计抽数禁止自行推断。
- `presentation/formatters.js` 必须将 `next_draw_at` 转为整秒 Unix 时间戳，同时渲染 `<t:unix:F>` 和 `<t:unix:R>`，禁止用毫秒值或本机时区重新计算重置时间。

以下示例使用《C++ 引擎》§4.1 返回的 `2026-08-16T09:00:00Z`，对应 Unix 秒值 `1786870800`。

```js
const unix = Math.floor(Date.parse(response.next_draw_at) / 1000);
const nextDraw = '下次可抽卡时间为 <t:' + unix + ':F>（<t:' + unix + ':R>）。';
```

> Discord 会按查看者的本地时间显示完整日期，并自动更新相对时间。两种显示指向同一时刻。

<a id="bot-5-2"></a>

### 5.2 个人资料（`/inudoge profile`）

1. 检查服务器权限，若指定可选参数 `user`，读取目标用户的 ID，否则使用发起人 ID。
2. 等待 `deferReply()`，随后调用 `engineRunner({ action: "profile", user_id })`。
3. 成功时由 `presentation/profileMessage.js` 按下表展示 `stats`，失败时使用 §9.1 的文案。`commands/inudoge.js` 调用 `editReply()` 完成回复。

| 展示项 | 引擎字段 |
| --- | --- |
| 总抽数（Total Draws） | `total_draws` |
| 不同卡片数量（Unique Cards） | `unique_cards` |
| 不同 UR 卡片数量（UR Cards） | `unique_ur_cards` |
| 连续未获得 UR 的次数（Current UR Pity） | `non_ur_streak` |
| 当前 UR 概率（Current UR Rate） | `current_ur_rate_bp`，格式化为百分数 |
| 今日是否已抽（Drew Today） | `drew_today` |

- 统计值必须直接取自引擎，禁止根据总抽数、当前卡池或本地时间重新推导，见《C++ 引擎》§4.2。
- 未建档时必须展示引擎返回的基础 UR 概率，禁止因累计抽数为零而将概率改成零。
- `profileMessage.js` 必须通过 `formatters.js` 把整数万分比（basis points，bp）格式化为百分数，去掉末尾多余的零。

| 引擎返回值 | `0` | `1` | `200` | `250` | `10000` |
| --- | ---: | ---: | ---: | ---: | ---: |
| 玩家看到的百分数 | 0% | 0.01% | 2% | 2.5% | 100% |

```js
function formatRateBp(bp) {
  if (!Number.isInteger(bp) || bp < 0 || bp > 10000) {
    throw new RangeError('ENGINE_PROTOCOL_ERROR');
  }
  return String(bp / 100) + '%';
}
```

<a id="bot-5-3"></a>

### 5.3 背包（`/inudoge inventory`）

| 可选命令参数 | 含义 | 可选值 |
| --- | --- | --- |
| `rarity` | 稀有度筛选 | `N`、`R`、`SR`、`SSR`、`UR` |
| `series` | 系列筛选 | 系列标识，字段名统一为 `series` |
| `sort` | 主排序键 | `id`、`rarity`、`obtained` |

1. 检查服务器权限，取发起人的字符串 `user_id` 并等待 `deferReply()`。
2. 玩家提供 `series` 时，调用引擎前必须先用 `^[a-z0-9_-]{1,32}$` 校验。不匹配时必须以 `editReply()` 公开回复「系列标识格式不正确。」并结束，禁止调用引擎。
3. 将初始 `page` 设为 `1`，根据玩家选择的排序键确定方向。未选择排序键时使用 `obtained`。
4. 通过 `engineRunner` 发送 `inventory` 请求，显式传入页码、每页条数、排序键、排序方向和已选择的筛选条件。
5. `commands/inudoge.js` 以 `editReply()` 公开展示 `cardMessage.js` 构建的单张卡片（§6.1）和 `inventoryPagination.js` 生成的按钮（§7.2）。空结果只显示提示，失败时按 §9.1 回复。

| `sort` | 显式发送的 `order` | 展示顺序 |
| --- | --- | --- |
| `obtained` | `desc` | 最近首次获得的卡片在前 |
| `rarity` | `desc` | 稀有度从高到低 |
| `id` | `asc` | 卡片编号从小到大 |

- 首次查询和翻页必须固定发送 `page_size: 1`，取值来自 `INVENTORY_PAGE_SIZE`，禁止从游戏设置读取。
- 未选择的筛选字段必须省略，禁止向引擎发送空字符串、`null` 或表示未筛选的占位符。
- 格式合法但不存在的系列必须按空结果显示，提示见 §6.1。
- `order` 必须由 Bot 按上表设置，斜杠命令只提供本节列出的三个可选参数。
- 筛选、排序、总条数、总页数与分页必须由引擎计算，接口见《C++ 引擎》§4.3、§10.1–10.3。

下例是查询第 4 张卡时，运行器注入协议版本后发给引擎的请求，对应 §7.1 的「下一张」按钮。

```json
{
  "protocol_version": 1,
  "action": "inventory",
  "user_id": "123456789012345678",
  "page": 4,
  "page_size": 1,
  "rarity": "SR",
  "series": "dragonmaid",
  "sort": "obtained",
  "order": "desc"
}
```

<a id="bot-6"></a>

## 6 Discord 展示层（Presentation）

本章说明如何将引擎返回的卡片对象转换为名称、颜色和可显示的 Discord 图片附件。

<a id="bot-6-1"></a>

### 6.1 卡片消息（Embed）

抽卡、当日结果和背包共用 `presentation/cardMessage.js`。日期时间由 `presentation/formatters.js` 格式化。展示层只构建消息内容，交互确认和回复由对应命令或翻页组件负责。

- 抽卡、当日结果和背包必须优先展示 `display_name`，字段缺省时使用 `name`。
- 消息标题必须包含稀有度和展示名，系列取自 `series`。标题长度由生成工具按《SQL 与数据架构》§8.2 限制在 256 个字符以内，Bot 禁止截断或改写展示名。
- 新抽卡成功时必须根据 `draw.is_new` 区分新卡与重复卡，并展示 `stats.total_draws`。

| 展示位置 | 新卡示例 | 当天再次请求示例 |
| --- | --- | --- |
| 标题 | `[SR] tohru` | `[SR] tohru` |
| 系列 | `Series: dragonmaid` | `Series: dragonmaid` |
| 状态 | `New Card!`，重复卡为 `Duplicate` | 你今天已经抽过了。 |
| 补充信息 | `Total Draws: 57` | 下次可抽卡时间为 `<t:1786870800:F>`（`<t:1786870800:R>`）。 |
| 卡图 | 使用 `card.image_path` | 使用 `today_card.image_path` |

- 卡图不可用时按 §6.2 降级为无图卡片，表中其余展示项、新卡或重复卡标记和下次抽卡时间照常展示。

**背包中的单张卡片**

背包非空时，每条回复必须用一个嵌入消息展示 `cards[0]`。以下示例展示筛选结果中的第 3 张卡，共 23 张。

| 展示位置 | 取值规则 | 示例 |
| --- | --- | --- |
| 标题 | `[稀有度] 展示名`，缺省时用卡名 | `[SR] tohru` |
| 系列字段 | `series` | `dragonmaid` |
| 卡片编号字段 | `id`，保留十进制字符串 | `1001` |
| 首次获得时间字段 | `first_obtained_at` 转为整秒 Unix 时间戳，使用 `<t:unix:D>` | `<t:1786375451:D>` |
| 大图 | §6.2 的卡图附件 | `attachment://card_1001.jpg` |
| 页脚 | 使用引擎返回的 `page` 和 `total_items` | 第 3 / 23 张 |
| 颜色 | 按 §6.3 的稀有度颜色 | 淡紫色 |

- 首次获得时间必须取自该卡的收藏记录，禁止用最近一次抽到它的时间替代。
- 结果为空时必须只显示「没有符合条件的卡片。」，禁止显示卡片、附件或按钮。

<a id="bot-6-2"></a>

### 6.2 卡图附件（Card Image Attachment）

1. `cardMessage.js` 从经过校验的卡片对象读取 `id` 和本地绝对路径 `image_path`。
2. 核对卡片编号与小写扩展名，生成安全附件名 `card_<card_id>.<ext>`。
3. 使用 `AttachmentBuilder` 指定本地图片和安全附件名。
4. 上传前检查 `image_path`：必须是存在且可读的普通文件，字节数不超过当次交互的附件上限 `attachment_size_limit`（Discord.js 中为 `interaction.attachmentSizeLimit`）。任一项不满足时跳过第 5 步，按本节的降级规则处理。
5. 将附件加入消息的 `files`，将嵌入图片地址设为使用相同附件名的 `attachment://` 地址。

```js
import { constants } from 'node:fs';
import { access, stat } from 'node:fs/promises';
import { extname } from 'node:path';
import { AttachmentBuilder, EmbedBuilder } from 'discord.js';

const IMAGE_UNAVAILABLE = '卡图暂时无法显示，请联系管理员。';

async function imageProblem(path, sizeLimit) {
  try {
    const info = await stat(path);
    if (!info.isFile()) return { reason: 'unreadable' };
    await access(path, constants.R_OK);
    if (info.size > sizeLimit) {
      return { reason: 'too_large', size: info.size, limit: sizeLimit };
    }
    return null;
  } catch (err) {
    return { reason: err.code === 'ENOENT' ? 'missing' : 'unreadable' };
  }
}

async function cardMessage(card, color, sizeLimit, logger) {
  const ext = extname(card.image_path);
  if (typeof card.id !== 'string' || !/^[1-9][0-9]*$/.test(card.id) ||
      !['.png', '.jpg', '.jpeg'].includes(ext)) {
    throw new Error('ENGINE_PROTOCOL_ERROR');
  }
  const embed = new EmbedBuilder()
    .setTitle('[' + card.rarity + '] ' + (card.display_name ?? card.name))
    .setColor(color);
  const problem = await imageProblem(card.image_path, sizeLimit);
  if (problem) {
    logger.warn({ event: 'card_image_unavailable', card_id: card.id, ...problem });
    embed.addFields({ name: '卡图', value: IMAGE_UNAVAILABLE });
    return { embeds: [embed], files: [] };
  }
  const filename = 'card_' + card.id + ext;
  const file = new AttachmentBuilder(card.image_path, { name: filename });
  embed.setImage('attachment://' + filename);
  return { embeds: [embed], files: [file] };
}
```

- 图片扩展名必须逐字匹配小写的 `.png`、`.jpg`、`.jpeg`，禁止先转为小写再接受，见《C++ 引擎》§6.4。
- 附件编号或扩展名校验失败时必须按 `ENGINE_PROTOCOL_ERROR` 处理，禁止上传。
- 例如，本地文件 `/var/lib/inudoge/data/cards/dragonmaid/[SR]tohru.jpg` 对应附件 `card_1001.jpg` 和图片地址 `attachment://card_1001.jpg`。
- 禁止将本地绝对路径直接用作图片 URL，禁止将原始卡名或展示名拼入上传文件名。
- 生成工具必须按 `MAX_CARD_IMAGE_BYTES` 校验图片，实际上传必须遵守当次交互的 `attachment_size_limit`，常量及其依据见《SQL 与数据架构》§8.2。

**卡图降级（Image Fallback）**

取回当日结果和背包查询不检查图片（《C++ 引擎》§1.2、§6.4），当次附件上限也可能小于 `MAX_CARD_IMAGE_BYTES`。第 4 步检查不通过时，Bot 必须照常展示卡片，只是不带图片。

| 内部原因 | 触发条件 |
| --- | --- |
| `missing` | `image_path` 指向的文件不存在 |
| `unreadable` | 路径不是普通文件，或运行账户无法读取 |
| `too_large` | 文件字节数超过当次交互的附件上限 |

- 降级时禁止创建附件或设置嵌入图片，必须在嵌入中加入字段「卡图」，内容为「卡图暂时无法显示，请联系管理员。」。
- 标题、系列、编号、颜色、页脚、新卡标记、累计抽数、下次抽卡时间和翻页按钮必须照常展示，禁止因此改为错误回复。
- 内部原因只用于 §9.2 的诊断日志，禁止作为引擎错误码或发给玩家。
- 降级只影响展示，禁止重新请求引擎、更换卡片或推算任何结果。
- 缺图和不可读由定时 `health` 的图片检查发现并通知（《核心设计、日志与部署》§7.2），Bot 不另发管理员通知。

<a id="bot-6-3"></a>

### 6.3 稀有度颜色（Rarity Colors）

`cardMessage.js` 使用统一保存在 `config/constants.js` 的颜色。同一稀有度在抽卡、取回当日结果和逐张浏览背包时必须使用相同颜色。

| 稀有度 | N | R | SR | SSR | UR |
| --- | --- | --- | --- | --- | --- |
| 颜色 | 白色 | 蓝色 | 淡紫色 | 金色 | 红色 |

<a id="bot-7"></a>

## 7 背包分页（Inventory Pagination）

本章说明 Bot 如何从一次按钮点击恢复查询条件、确认操作人并更新同一条背包消息。

<a id="bot-7-1"></a>

### 7.1 按钮标识与无状态分页（Custom ID and Stateless Pagination）

每个按钮的 `customId` 都携带本次查询所需的参数。Discord.js 将它作为 `interaction.customId` 交给 `interactionCreate` 处理器，Bot 必须仅凭该标识和当前交互构造查询。

字段顺序为 `inv:<操作>:<user_id>:<目标页码>:<rarity>:<series>:<sort>:<order>`。

| 位置 | 字段 | 编码与校验 |
| ---: | --- | --- |
| 1 | 前缀 | 固定为 `inv` |
| 2 | 操作 | `first`、`prev`、`next`、`last`，含义见 §7.2 |
| 3 | `user_id` | 发起背包命令的玩家 ID，必须保留为非空十进制字符串 |
| 4 | 目标页码 | 从 1 开始的正整数，解码为引擎的 `page` |
| 5 | `rarity` | §5.3 中的稀有度之一，未筛选时为空段 |
| 6 | `series` | 系列标识必须匹配 `^[a-z0-9_-]{1,32}$`，未筛选时为空段，见《SQL 与数据架构》§6.1 |
| 7 | `sort` | §5.3 的排序键 |
| 8 | `order` | 必须与 `sort` 对应，见 §5.3 |

例如，正在查看第 3 张时，「下一张」按钮使用 `inv:next:123456789012345678:4:SR:dragonmaid:obtained:desc`。若两个筛选条件都未设置，同一按钮使用 `inv:next:123456789012345678:4:::obtained:desc`。

- 每个标识必须恰好包含八段，按英文冒号分隔。解析时必须保留空段，禁止合并相邻冒号。
- 第 5、6 段为空表示未筛选，非空时必须是合法的稀有度或系列标识。系列标识至少 1 个字符，因此空段不会与任何系列混淆，单独的 `-` 表示筛选名为 `-` 的系列。
- 标识总长度禁止超过 100 个字符。
- 同一消息内的 `customId` 必须互不相同，即使两个按钮的目标页码相同，也必须保留不同的操作字段，见 [Discord 组件标识规范](https://docs.discord.com/developers/components/reference)。
- 生成和解析时必须检查长度、字段数、前缀、操作、玩家 ID、页码、筛选值和排序组合，禁止截断字段。
- 解码后必须省略未筛选的字段，重新补入固定的 `page_size: 1`，禁止把按钮操作名当作引擎 `action`。
- Bot 禁止缓存完整背包、持久化分页状态或依赖上一次交互的令牌。
- 禁止为翻页按钮设置过期时间，Bot 重启后必须能处理已发送消息上的按钮。

> 最长组合为前缀 3、七个冒号 7、操作 `first` 5、20 位 `user_id`、稀有度 `SSR` 3、32 字符系列、`obtained` 8 和 `desc` 4 个字符，共 82 个字符加目标页码的位数。页码不超过背包卡数，实际远低于 100 字符的上限，但生成时仍须检查长度。

> 无状态分页（stateless pagination）把查询条件放在按钮上。玩家点击时会产生新的交互，因此 Bot 可以在重启后重新查询当前背包。翻页期间新增的收藏可能改变排序和张数，查询语义见《C++ 引擎》§10.3。

<a id="bot-7-2"></a>

### 7.2 按钮状态（Buttons）

非空结果必须按以下顺序展示四个按钮。目标页码必须依据本次响应的 `page` 和 `total_pages` 生成。

| 按钮 | 操作 | 目标页码 |
| --- | --- | --- |
| ⏮ 首张 | `first` | 第 1 页 |
| ◀ 上一张 | `prev` | 前一页，最低为第 1 页 |
| ▶ 下一张 | `next` | 后一页，最高为最后一页 |
| ⏭ 末张 | `last` | 最后一页 |

| 当前结果 | 首张 | 上一张 | 下一张 | 末张 |
| --- | --- | --- | --- | --- |
| 仅一张 | 禁用 | 禁用 | 禁用 | 禁用 |
| 多张中的第一张 | 禁用 | 禁用 | 启用 | 启用 |
| 中间位置 | 启用 | 启用 | 启用 | 启用 |
| 多张中的最后一张 | 启用 | 启用 | 禁用 | 禁用 |

- 结果为空时必须省略整行按钮，按 §6.1 显示提示。
- 每次翻页成功后必须根据引擎实际返回的页码、总页数和当前查询条件重新生成按钮。

<a id="bot-7-3"></a>

### 7.3 按钮交互（Button Interactions）

通过 §8.1 的服务器检查后，`components/inventoryPagination.js` 从按钮标识还原查询条件，按消息 ID 防止并发更新，并按以下顺序处理交互。

1. 按 §7.1 解析并校验 `customId`。格式错误时必须按 `ENGINE_PROTOCOL_ERROR` 公开回复并结束，禁止调用引擎。
2. 按 §8.2 比较点击者 ID 与背包所有者 ID。不一致时只向点击者本人回复权限提示并结束。
3. 检查内存集合中是否已有 `interaction.message.id`。若已有，必须忽略这次翻页，只调用 `deferUpdate()` 确认点击，禁止再查询或编辑消息。否则在首次异步等待前将消息 ID 加入集合。
4. 调用并等待 `deferUpdate()`。确认失败时禁止调用引擎。
5. 按 §5.3 发送 `inventory` 请求，直接使用按钮编码的目标页码、所有者、筛选条件、排序键和方向，禁止再次增减页码。
6. 查询成功时使用本次按钮交互的 `editReply()` 编辑原消息，替换卡片、附件、页脚和按钮。查询失败时必须保留当前消息，用 `followUp()` 公开发送 §9.1 的提示。
7. 在 `finally` 中释放本次加入集合的消息 ID，确认失败、查询异常或编辑失败也必须释放。被忽略的点击禁止释放其他请求占用的 ID。

- 必须用内存集合（`Set`）记录处理中的消息 ID，同一玩家的其他消息仍可独立翻页。
- 集合只用于阻止同一消息的并发更新，禁止用它保存页码或筛选条件。
- 翻页时必须用 `attachments: []` 清空旧附件，并在 `files` 中传入新图，见 [Discord.js 消息编辑选项](https://discord.js.org/docs/packages/discord.js/main/InteractionEditReplyOptions:Interface)。
- 翻页返回空结果时必须同时清空旧嵌入、附件和按钮。
- 原消息编辑失败时必须记录脱敏诊断，禁止另发一条背包消息替代它。
- 卡图按 §6.2 降级时，同样必须传 `attachments: []` 清除旧图，`files` 为空数组，按钮照常更新。

下例在交互已确认且引擎响应已通过校验后调用。示例展开了 `formatters.js` 的日期转换，卡片与附件复用 `cardMessage.js`。`color` 为 §6.3 中当前稀有度的颜色，`components` 为按 §7.2 生成的按钮行数组。

```js
async function editInventory(interaction, result, color, components) {
  if (result.total_items === 0) {
    return interaction.editReply({
      content: '没有符合条件的卡片。',
      embeds: [], components: [], attachments: [], files: []
    });
  }

  const card = result.cards[0];
  const unix = Math.floor(Date.parse(card.first_obtained_at) / 1000);
  const { embeds, files } = await cardMessage(
    card, color, interaction.attachmentSizeLimit, logger
  );
  embeds[0].addFields(
    { name: '系列', value: card.series },
    { name: '卡片编号', value: card.id },
    { name: '首次获得时间', value: '<t:' + unix + ':D>' }
  ).setFooter({ text: '第 ' + result.page + ' / ' + result.total_items + ' 张' });

  return interaction.editReply({
    content: null, embeds, files, attachments: [], components
  });
}
```

> [Discord 要求在 3 秒内首次响应](https://docs.discord.com/developers/interactions/receiving-and-responding)。引擎调用可能需要排队，先用 [`deferUpdate()`](https://discord.js.org/docs/packages/discord.js/main/ButtonInteraction:Class#deferUpdate) 确认点击，可以避免玩家等待查询时看到交互超时。

<a id="bot-8"></a>

## 8 交互权限（Interaction Permissions）

本章规定 Bot 的唯一服务范围，以及谁能操作已发送的背包消息。

<a id="bot-8-1"></a>

### 8.1 服务器限制（Guild Restriction）

- Bot 必须只服务 `GUILD_ID` 指定的一个 Discord 服务器，禁止注册全局命令或在其他服务器处理按钮。
- 处理交互前必须核对服务器 ID，来自其他服务器或没有服务器上下文的请求禁止进入引擎。
- 命令注册与运行时许可检查必须使用同一个 `GUILD_ID`。

<a id="bot-8-2"></a>

### 8.2 操作人校验（Interaction Ownership）

- 必须以字符串比较 `interaction.user.id` 和 `customId` 中的背包所有者 `user_id`。
- 其他玩家点击时必须仅向该玩家回复「只有打开这个背包的玩家才能翻页。」，使用 [`reply({ content, flags: MessageFlags.Ephemeral })`](https://discord.js.org/docs/packages/discord.js/main/ButtonInteraction:Class#reply)。
- 无权限时禁止查询引擎、编辑背包消息或改变该消息的处理状态。
- 查看其他玩家的个人资料只改变查询目标，禁止将其作为背包按钮的操作授权。

> 背包公开展示，翻页权限属于打开背包的玩家。私下提示误点的玩家，可以避免反复点击产生大量公开提示。

<a id="bot-9"></a>

## 9 错误映射（Error Mapping）

本章将引擎和 Bot 的错误转换为玩家提示，并说明排查问题时可以记录哪些信息。

<a id="bot-9-1"></a>

### 9.1 错误码与用户文案（Error Messages）

引擎错误码定义见《C++ 引擎》§11.2，Bot 调用错误见本文 §4.5。`presentation/errorMessages.js` 按下表管理玩家文案，运维相关错误也提供兜底提示。命令和翻页组件负责发送提示并控制可见性。

| 来源 | 错误码 | 玩家提示 |
| --- | --- | --- |
| 引擎 | `INVALID_JSON` | 系统暂时无法完成操作，请稍后再试。 |
| 引擎 | `UNSUPPORTED_PROTOCOL_VERSION` | 系统暂时无法完成操作，请稍后再试。 |
| 引擎 | `INVALID_ACTION` | 系统暂时无法完成操作，请稍后再试。 |
| 引擎 | `INVALID_USER_ID` | 系统暂时无法完成操作，请稍后再试。 |
| 引擎 | `INVALID_ARGUMENT` | 系统暂时无法完成操作，请稍后再试。 |
| 引擎 | `ALREADY_DREW_TODAY` | 你今天已经抽过了。 |
| 引擎 | `PAGE_OUT_OF_RANGE` | 这张卡片已不在当前位置，请重新打开背包。 |
| 引擎 | `CONFIG_ERROR` | 当前抽卡系统配置异常，请联系管理员。 |
| 引擎 | `POOL_EMPTY` | 当前抽卡系统配置异常，请联系管理员。 |
| 引擎 | `POOL_INVALID` | 当前抽卡系统配置异常，请联系管理员。 |
| 引擎 | `CARD_NOT_FOUND` | 暂时无法找到这张卡片，请联系管理员。 |
| 引擎 | `SCHEMA_OUTDATED` | 系统暂时无法完成操作，请稍后再试。 |
| 引擎 | `SCHEMA_TOO_NEW` | 系统暂时无法完成操作，请稍后再试。 |
| 引擎 | `MIGRATION_ERROR` | 系统暂时无法完成操作，请稍后再试。 |
| 引擎 | `DB_ERROR` | 系统暂时无法完成操作，请稍后再试。 |
| 引擎 | `INTERNAL_ERROR` | 系统暂时无法完成操作，请稍后再试。 |
| Bot | `ENGINE_TIMEOUT` | 系统暂时无法完成操作，请稍后再试。 |
| Bot | `ENGINE_PROCESS_ERROR` | 系统暂时无法完成操作，请稍后再试。 |
| Bot | `ENGINE_PROTOCOL_ERROR` | 系统暂时无法完成操作，请稍后再试。 |
| Bot | `ENGINE_BUSY` | 系统暂时无法完成操作，请稍后再试。 |
| 任意来源 | 未识别的 `error_code` | 系统暂时无法完成操作，请稍后再试。 |

> `INVALID_USER_ID` 和 `INVALID_ARGUMENT` 表示 Bot 构造的请求未通过引擎校验。`INVALID_ARGUMENT` 使用通用文案的前提，是玩家输入已经在 Bot 侧校验过，例如 §5.3 的 `series`。此时玩家无法直接修改请求，因此提示稍后再试，具体原因由内部诊断记录。

- 表中所有提示必须公开发送，只有 §8.2 的翻页权限提示仅对点击者可见。
- `ALREADY_DREW_TODAY` 必须在提示之外展示 `today_card` 和两种格式的下次抽卡时间，见 §5.1。
- 错误类型必须按已验证的 `error_code` 判断，禁止将引擎 `message` 直接发送给玩家。
- 错误码缺失或类型错误时必须按 §4.4 处理，禁止把格式错误的响应当成合法的未知错误码。
- 进程或协议失败时禁止向玩家暴露原始 `stdout`、`stderr`、堆栈、路径、环境变量、配置或密钥。
- §6.2 的卡图降级不是错误，不使用本表文案。玩家看到无图卡片和「卡图暂时无法显示，请联系管理员。」。
- 交互已确认后发生未预期异常（例如 Discord 拒绝消息内容）时，`index.js` 必须公开发送「系统暂时无法完成操作，请稍后再试。」：命令用 `editReply()` 替换回复，翻页用 `followUp()` 并保留原消息。禁止因此重新调用引擎。确认本身失败时不再回复。

<a id="bot-9-2"></a>

### 9.2 内部诊断（Internal Diagnostics）

`services/logger.js` 负责记录请求并对内部诊断信息脱敏。诊断内容不得用作玩家提示。

| 记录范围 | 字段或内容 |
| --- | --- |
| 每次请求 | 必须按《核心设计、日志与部署》§7.1 记录请求字段 |
| 调用异常 | 错误类型、可用的进程退出码、经过脱敏的诊断摘要 |
| 排查需要时 | 文件路径、堆栈、协议校验失败原因 |
| 卡图降级 | 卡片编号、§6.2 的内部原因，`too_large` 时另记文件字节数和当次上限 |
| 禁止记录 | `DISCORD_TOKEN`、`ADMIN_WEBHOOK_URL`、完整环境文件、密钥、未经处理的完整配置 |

- 四类 Bot 调用错误以及 `DB_ERROR`、`INTERNAL_ERROR` 必须保留足够的内部诊断信息。除 `ENGINE_BUSY`（未启动引擎）外，这些错误必须附带诊断摘录：取引擎失败响应的 `message` 与 `stderr`，屏蔽已知令牌、凭据赋值、URL 和绝对路径后，按 UTF-8 截断至 `MAX_DIAGNOSTIC_BYTES`。摘录只写日志，禁止发给玩家，其他错误码不记录摘录。
- 未知错误码应当记录来源和错误码，禁止把原始响应整体写入日志。
- 生产日志应当优先使用 `systemd journal`，日志管理见《核心设计、日志与部署》§7.1。

<a id="bot-10"></a>

## 10 Bot 测试（Bot Tests）

本章列出 Discord.js 与引擎之间的集成验收场景，覆盖命令、进程故障、展示和分页。

<a id="bot-10-1"></a>

### 10.1 测试边界（Test Scope）

在 `bot/` 执行 `npm test`。`bot/package.json` 的测试脚本必须显式指定 `../tests/bot/` 下的测试文件，使用 `node:test` 运行，见《核心设计、日志与部署》§11.3、§11.6。

测试文件位于 npm 包外，须从测试文件所在位置核对模块格式（Module Format）和依赖解析（Dependency Resolution）。不能假定 `bot/package.json` 的模块设置适用于测试文件，测试也应避免直接导入仅在 `bot/node_modules/` 可见的包。

- `tests/bot/` 应当使用模拟的 `engineRunner`、子进程和 Discord 交互对象，禁止依赖生产数据库或真实令牌。
- 测试必须验证调用顺序、请求内容、响应处理和玩家可见结果。
- 稀有度概率、UR 保底、选卡和数据库事务由引擎测试覆盖，见《C++ 引擎》§12.1、§12.2。

<a id="bot-10-2"></a>

### 10.2 引擎调用与错误测试（Engine Integration Tests）

用模拟子进程验证 `engineRunner.js` 的调度与清理，用响应样例验证 `engineProtocol.js` 的校验顺序，并分别核对 `errorMessages.js` 的玩家文案和 `logger.js` 的脱敏记录。

| 场景 | 必须验证的结果 |
| --- | --- |
| 启动配置 | 必需变量缺失时启动失败，Bot 环境中无 `ADMIN_WEBHOOK_URL`，日志不含令牌、通知凭据或环境文件内容 |
| 正常调用 | 统一注入版本，用户 ID 保持字符串，仅写入一个 JSON 对象并关闭输入 |
| 子进程环境 | 仅传三个路径变量，模拟的 `DISCORD_TOKEN`、`ADMIN_WEBHOOK_URL` 和其他父进程变量均未传入，未启用 shell |
| 进程结束 | `exit` 后仍有输出时等待 `close`，解析完整响应 |
| 启动失败、非零退出、被信号终止 | 返回 `ENGINE_PROCESS_ERROR`，禁止继续处理输出 |
| 输入管道提前关闭 | 在写入时让 `child.stdin` 触发 `error`（`EPIPE`），确认已在写入前绑定监听器。返回 `ENGINE_PROCESS_ERROR`，Bot 仍能处理下一条请求 |
| 输入错误与退出事件竞争 | `EPIPE` 后依次收到 `exit` 和 `close` 时只完成一次调用、只释放一次名额。已判定超时时，迟到的输入错误禁止覆盖 `ENGINE_TIMEOUT` |
| 超时 | 终止子进程，丢弃迟到输出，确认结束后释放名额，错误为 `ENGINE_TIMEOUT` |
| 输出边界 | 分别测试两个流恰好达到上限和超出 1 字节的情况，按字节处理多字节字符 |
| 并发与队列 | 4 个运行、32 个等待时，再来一个请求返回 `ENGINE_BUSY`，空出名额后继续调度 |
| 清理路径 | 成功、已处理错误、超时、启动失败、异常退出和无效响应均只释放一次已取得的名额 |
| 协议异常 | 非法 JSON、错误版本、操作不匹配、非布尔 `ok`、缺少成功字段、缺少错误码或消息、字段类型错误均被拒绝 |
| 概率协议 | 对 §4.4 的三个概率字段分别测试缺失、非整数、字符串、负值和超过 10000 的值，均按 `ENGINE_PROTOCOL_ERROR` 处理 |
| 背包协议 | 每页条数错误、单张查询返回多张、首次获得时间不可解析或空结果计数矛盾时拒绝展示 |
| 文案覆盖 | 对 §9.1 每个错误码及未知值逐项验证，退出码为 0 且 `ok` 为 `false` 时保留合法引擎错误 |
| 无效请求 | `INVALID_USER_ID`、`INVALID_ARGUMENT` 均公开显示「系统暂时无法完成操作，请稍后再试。」 |
| 安全展示 | 玩家提示不包含开发者消息、原始输出、内部路径、堆栈或密钥 |
| 诊断摘录 | §9.2 的五类错误记录摘录，令牌、凭据赋值、URL 与绝对路径均被屏蔽，多字节内容截断后不超过 2048 字节且不留半个字符。成功、`ENGINE_BUSY` 和其他错误码不记录摘录 |

<a id="bot-10-3"></a>

### 10.3 命令与交互测试（Command and Interaction Tests）

用模拟交互验证命令与 `inventoryPagination.js` 的确认和回复顺序，核对 `cardMessage.js`、`profileMessage.js` 和 `formatters.js` 生成的展示内容。

| 场景 | 必须验证的结果 |
| --- | --- |
| 命令部署 | 安装、更新以及注册前后失败触发的回滚都使用相应版本的 `npm run deploy-commands`，注册失败禁止将流程标为成功 |
| 服务器权限 | 仅向 `GUILD_ID` 指定的服务器注册命令，其他服务器和私信的命令与按钮均不调用引擎 |
| 命令确认 | 三个命令均先等待公开的 `deferReply()`，再调用引擎并使用 `editReply()` |
| 回复可见性 | 成功结果、空结果、当日结果和错误提示均公开，唯一私下回复是非所有者的翻页权限提示 |
| 抽卡成功 | 展示对应稀有度颜色、系列、卡名、新卡或重复卡标记和总抽数 |
| 更新及回滚 | 标记存在、重启后或无法检查时仅确认并回复维护提示，清除标记后恢复正常调用 |
| 名称与附件 | 优先使用 `display_name`，缺省时使用 `name`。含空格、方括号或中文的本地文件名不进入附件名，附件名与图片地址一致 |
| 图片扩展名 | 仅小写 `.png`、`.jpg`、`.jpeg` 通过。大写、混合大小写、不支持的格式或非法卡片编号均禁止上传 |
| 图片大小 | 核对当次交互的附件上限，等于上限时正常上传，生成工具的边界测试见《SQL 与数据架构》§9.1 |
| 卡图降级 | 图片缺失、不可读或超过当次上限时，新抽卡、当日取回、背包首次查询和翻页均展示无图卡片与「卡图暂时无法显示，请联系管理员。」，其余内容和按钮不变。翻页清除旧附件，诊断记录对应原因，不额外调用引擎 |
| 当天已抽 | 卡池失效但引擎返回当日结果时仍展示 `today_card`，完整时间与相对时间使用相同的 Unix 秒值，只调用一次引擎 |
| 当日响应异常 | 缺少当日卡片、卡片结构错误、缺少时间或时间无效时返回 `ENGINE_PROTOCOL_ERROR` |
| 个人资料 | 默认查询自己，可选择其他用户，六项统计均来自引擎。未建档时展示返回的基础概率，`200`、`250` 分别显示为 2%、2.5%，另测 §5.2 的边界值 |
| 背包请求 | 首次请求第 1 页，所有请求均显式发送 `page_size: 1`。未筛选时省略对应字段，单项和组合筛选均保留 |
| 系列参数校验 | 大写字母、非法字符或 33 个字符的 `series` 公开回复「系列标识格式不正确。」，不调用引擎。1 和 32 个字符的合法标识正常发送，格式合法但不存在的系列按空结果显示 |
| 排序方向 | 默认和 `obtained` 使用 `desc`，`rarity` 使用 `desc`，`id` 使用 `asc`，翻页保持同一组合 |
| 单张展示 | 标题、系列、编号、首次获得日期 `<t:unix:D>`、卡图大图、稀有度颜色及「第 3 / 23 张」均符合 §6.1 |
| 按钮边界 | 空结果只有提示，单张、首张、中间张、末张的四个目标页码和禁用状态符合 §7.2 |
| 标识往返 | §7.1 两个标识分别还原出第 4 页的有筛选和无筛选请求，玩家 ID 不转为数值，同一消息内目标相同的按钮标识仍唯一 |
| 标识校验 | 系列长度 1、32 的合法样例通过，长度 33 被拒绝。系列段为空时还原为未筛选，为 `-` 时还原为筛选系列 `-`，两者生成的请求不同。标识上限为 100 个字符，超长、缺段、非法操作、页码或排序组合按协议错误公开回复，不调用引擎 |
| 翻页归属 | 非所有者只收到本人可见的权限提示，不查询引擎、不修改消息。查看他人资料不授予翻页权限 |
| 确认顺序 | 所有者点击后先等待 `deferUpdate()` 完成，再按目标页查询。确认失败时不调用引擎并释放消息 ID |
| 同一消息重复点击 | 首次操作完成前的新点击只确认，不额外查询或编辑，不能提前释放正在处理的消息 ID |
| 不同消息并发 | 相同玩家的两条背包消息可独立翻页，成功、查询失败和编辑异常后均可再次操作 |
| 翻页成功 | 只编辑原消息，`attachments: []` 清除旧图，`files` 仅含新图，卡图地址、页脚和按钮同步更新 |
| 翻页后为空 | 清空旧卡片、附件与按钮，只保留空结果提示 |
| 翻页失败 | 查询失败或越界时保留原消息并公开提示，编辑失败时记录脱敏诊断，不新增背包消息 |
| 未预期异常 | 确认后展示构建失败时，命令公开替换为兜底文案，翻页公开跟进且保留原消息，均不再调用引擎。兜底发送失败不影响后续交互 |
| 长时间未操作与重启 | 消息仍可用时，清空内存集合并重启 Bot 后点击此前发送的按钮，仍能还原所有者和查询条件并正常编辑同一消息 |
