# inudoge — C++ 引擎

## 文档信息

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 2026.12.21 |
| 最后更新 | 2026-12-21 |
| 协议版本 | `protocol_version` 为 `1`，与文档版本和数据库结构版本分别管理 |
| 本文档负责 | 引擎构建与运行配置、进程通信、五个操作（action）的接口、校验顺序、执行流程、错误码与测试 |
| 不负责的内容 · 共享规则 | 游戏规则、概率模型、时间语义、命名和术语见《核心设计、日志与部署》§2.1、§3.1、§5.2、§5.3、§5.4。 |
| 不负责的内容 · 运维 | 内容发布、日志、权限、安装、更新、回滚与备份见《核心设计、日志与部署》§6.7、§7.1、§8.2、§8.4、§8.6、§8.8、§8.9。 |
| 不负责的内容 · 数据 | 表结构、事务、迁移、静态 JSON 结构、卡片编号和生成工具见《SQL 与数据架构》§2.1、§3.1、§4.1、§5.1、§7.1、§8.1。 |
| 不负责的内容 · 交互 | 命令、图片展示、翻页交互、权限、用户文案和 Bot 测试见《Discord.js》§5.1、§6.1、§7.1、§8.2、§9.1、§10.1。 |

## 目录

- [1 引擎职责（Engine Responsibility）](#engine-1)
  - [1.1 调用边界（Invocation Boundary）](#engine-1-1)
  - [1.2 操作依赖表（Action Dependencies）](#engine-1-2)
- [2 构建与运行配置（Build and Runtime Configuration）](#engine-2)
  - [2.1 构建依赖（Build Dependencies）](#engine-2-1)
  - [2.2 引擎运行配置（Engine Runtime Configuration）](#engine-2-2)
  - [2.3 环境变量传递（Environment Passing）](#engine-2-3)
- [3 引擎协议（Engine Protocol）](#engine-3)
  - [3.1 调用模型（Invocation Model）](#engine-3-1)
  - [3.2 标准输入（stdin）](#engine-3-2)
  - [3.3 标准输出（stdout）](#engine-3-3)
  - [3.4 标准错误（stderr）](#engine-3-4)
  - [3.5 退出码（Exit Code）](#engine-3-5)
  - [3.6 协议版本（Protocol Version）](#engine-3-6)
  - [3.7 响应结构（Response Schema）](#engine-3-7)
- [4 引擎操作（Engine Actions）](#engine-4)
  - [4.1 每日抽卡（`draw`）](#engine-4-1)
  - [4.2 个人资料（`profile`）](#engine-4-2)
  - [4.3 背包查询（`inventory`）](#engine-4-3)
  - [4.4 健康检查（`health`）](#engine-4-4)
  - [4.5 数据库迁移（`migrate`）](#engine-4-5)
- [5 引擎架构（Engine Architecture）](#engine-5)
  - [5.1 目录结构（Directory Layout）](#engine-5-1)
  - [5.2 进程入口（`main.cpp`）](#engine-5-2)
  - [5.3 请求解析（`parser.cpp`）](#engine-5-3)
  - [5.4 参数规范化（`normalize.cpp`）](#engine-5-4)
  - [5.5 校验器（`validator.cpp`）](#engine-5-5)
  - [5.6 数据库访问（`db.cpp`）](#engine-5-6)
  - [5.7 卡片仓库（`card_repository.cpp`）](#engine-5-7)
  - [5.8 卡池与配置（`pool.cpp`）](#engine-5-8)
  - [5.9 随机抽样（`rng.cpp`）](#engine-5-9)
  - [5.10 游戏时间（`game_time.cpp`）](#engine-5-10)
  - [5.11 操作模块（`actions/`）](#engine-5-11)
  - [5.12 迁移编排（`migration.cpp`）](#engine-5-12)
  - [5.13 概率计算（`probability.cpp`）](#engine-5-13)
- [6 校验规则（Validation）](#engine-6)
  - [6.1 请求校验（Request Validation）](#engine-6-1)
  - [6.2 游戏设置校验（`settings.json`）](#engine-6-2)
  - [6.3 卡池清单校验（`pool.json`）](#engine-6-3)
  - [6.4 卡片清单校验（`cards.json`）](#engine-6-4)
  - [6.5 启用卡池校验（Active Pool Validation）](#engine-6-5)
  - [6.6 数据库结构兼容性（Schema Compatibility）](#engine-6-6)
- [7 时间处理（Time Handling）](#engine-7)
  - [7.1 时钟接口（Clock Interface）](#engine-7-1)
  - [7.2 时间输出（Time Output）](#engine-7-2)
- [8 随机数与概率（Randomness and Probability）](#engine-8)
  - [8.1 稀有度抽取（Rarity Roll）](#engine-8-1)
  - [8.2 UR 保底（UR Pity）](#engine-8-2)
  - [8.3 加权抽样（Weighted Sampling）](#engine-8-3)
  - [8.4 随机数接口与测试注入（RNG Interface and Test Injection）](#engine-8-4)
- [9 抽卡算法（Draw Algorithm）](#engine-9)
  - [9.1 执行顺序（Execution Order）](#engine-9-1)
  - [9.2 当日重复请求与失败（Repeat Requests and Failures）](#engine-9-2)
- [10 背包查询（Inventory Query）](#engine-10)
  - [10.1 筛选（Filter）](#engine-10-1)
  - [10.2 排序（Sort）](#engine-10-2)
  - [10.3 稳定分页（Stable Pagination）](#engine-10-3)
  - [10.4 查询执行顺序（Query Execution Order）](#engine-10-4)
- [11 错误处理（Error Handling）](#engine-11)
  - [11.1 错误响应（Error Response）](#engine-11-1)
  - [11.2 错误码（Error Codes）](#engine-11-2)
  - [11.3 致命错误（Fatal Errors）](#engine-11-3)
- [12 引擎测试（Engine Tests）](#engine-12)
  - [12.1 单元测试（Unit Tests）](#engine-12-1)
  - [12.2 集成测试（Integration Tests）](#engine-12-2)
  - [12.3 统计分布测试（Chi-square Goodness-of-fit Test）](#engine-12-3)

<a id="engine-1"></a>

## 1 引擎职责（Engine Responsibility）

本章划分引擎、Discord.js 和运维脚本的职责，说明每个操作需要哪些数据。

<a id="engine-1-1"></a>

### 1.1 调用边界（Invocation Boundary）

| 调用方 | 可用操作 | 引擎负责的结果 |
| --- | --- | --- |
| Discord.js | `draw`、`profile`、`inventory` | 抽卡资格与结果、个人统计、筛选并排序后的背包页 |
| 安装脚本、更新脚本、管理员命令行 | `health`、`migrate` | 系统检查结果、数据库结构版本与迁移数量 |
| 内容发布、恢复和定时检查脚本 | `health` | 数据库、卡片引用与指定内容目录的完整检查结果 |

- 游戏规则必须由 C++ 引擎统一执行，包括每日限制、保底（pity）、概率和选卡。
- Discord.js 必须使用引擎返回的结果，禁止重新计算统计、排序或分页。
- `health` 和 `migrate` 禁止注册为 Discord 命令。
- Bot 必须将服务范围限定为 `GUILD_ID` 指定的唯一服务器并检查交互权限，见《Discord.js》§8.1、§8.2。

<a id="engine-1-2"></a>

### 1.2 操作依赖表（Action Dependencies）

所有操作必须先通过 §6.1 的请求校验。下表按实际执行路径列出依赖，“不需要”表示该项失效时禁止阻断当前路径。

| 操作与路径 | 数据库与结构版本 | `settings.json` | `pool.json` 与启用卡池 | 卡片清单 | 图片文件检查 | 迁移目录 |
| --- | --- | --- | --- | --- | --- | --- |
| `draw` 取回当日结果 | 可写，版本一致 | 必需 | 不需要 | 全部系列，解析当日编号 | 不需要 | 不需要 |
| `draw` 新抽卡 | 可写，版本一致 | 必需 | 必需 | 全部系列 | 仅启用卡池中的卡片 | 不需要 |
| `profile` | 版本一致 | 必需 | 不需要 | 不需要 | 不需要 | 不需要 |
| `inventory` | 版本一致 | 不需要 | 不需要 | 全部系列 | 不需要 | 不需要 |
| `health` | 可写，版本一致 | 必需 | 必需 | 全部系列，并核对数据库引用 | 全部系列 | 必需 |
| `migrate` | 允许建库或升级旧库 | 不需要 | 不需要 | 不需要 | 不需要 | 必需 |

- 引擎必须按操作及实际执行路径加载依赖，禁止在分派前无条件加载全部配置。
- `draw` 必须在取得写事务后计算 `draw_day`，先判断当日是否已抽，再决定是否读取和校验卡池，见 §9.1。
- 仅卡池失效时，已抽玩家必须仍能取回 `today_card`，`profile` 和 `inventory` 也必须可用。
- 清单中的路径格式必须按 §6.4 校验，图片文件是否存在、能否读取则按上表检查。
- `migrate` 必须能在尚未部署卡片和游戏配置时独立执行。

> 卡池决定当前能抽到哪些卡。已提交的抽卡结果和历史收藏依靠卡片编号解析，即使系列已下架或卡池配置损坏，也能从完整清单中找到对应卡片。

<a id="engine-2"></a>

## 2 构建与运行配置（Build and Runtime Configuration）

本章说明如何构建可执行文件，以及引擎如何在不同调用环境中找到数据。

<a id="engine-2-1"></a>

### 2.1 构建依赖（Build Dependencies）

| 项目 | 约定 |
| --- | --- |
| 语言与构建 | C++20，使用 `engine/CMakeLists.txt` 和 CMake |
| SQLite | 链接系统提供的 `sqlite3` 库 |
| JSON | 单头文件版 `engine/third_party/nlohmann/json.hpp` 与同目录的 `LICENSE` 随仓库保留 |
| 可执行文件 | 生产安装路径为 `/opt/inudoge/bin/inudoge-engine`，调用方使用 `ENGINE_BIN` 定位 |
| 目标结构版本 | 编译时内置整数常量 `EXPECTED_SCHEMA_VERSION`，见 §6.6 |

CMake 从 `engine/include/` 查找自有头文件（Header Files），从 `engine/third_party/` 解析 `nlohmann/json.hpp`。由 `engine/CMakeLists.txt` 组织以下构建目标（Build Targets）。

| 目标 | 内容与链接关系 |
| --- | --- |
| `inudoge_core` | 核心静态库（Static Library），包含 §5.1 中除 `main.cpp` 外的引擎实现。通过 CMake 的 `SQLite::SQLite3` 链接系统 SQLite |
| `inudoge_engine` | 正式可执行目标（Executable Target），编译 `main.cpp` 并链接 `inudoge_core`。将 `OUTPUT_NAME` 设为 `inudoge-engine`，与生产安装名一致 |
| `inudoge_engine_tests` | 单元测试目标（Unit Test Target），链接 `inudoge_core`，不包含正式 `main.cpp`。测试目录与运行方式见 §12.1 |

从仓库根目录构建发布版本（Release）。

```bash
cmake -S engine -B engine/build -DCMAKE_BUILD_TYPE=Release
cmake --build engine/build -j
```

<a id="engine-2-2"></a>

### 2.2 引擎运行配置（Engine Runtime Configuration）

| 环境变量 | 生产示例值 | 用途 |
| --- | --- | --- |
| `DATA_DIR` | `/var/lib/inudoge/data` | 访问 `config/` 与 `cards/`，仅读取当前操作需要的内容 |
| `DB_PATH` | `/var/lib/inudoge/db/inudoge.db` | 指向 SQLite 文件，只有 `migrate` 可以创建缺失的数据库 |
| `MIGRATION_DIR` | `/opt/inudoge/sql` | 提供已安装的迁移文件，供 `health` 和 `migrate` 使用 |

- 对于 §1.2 要求的变量，引擎必须拒绝缺失、空值、相对路径和指向错误对象类型的路径，返回 `CONFIG_ERROR`。
- 引擎禁止回退到当前工作目录、仓库模板或隐含的生产默认路径。
- 路径配置正确后，数据库打开、读写或锁等待失败必须返回 `DB_ERROR`。
- 已指定的迁移目录不存在或无法读取时，必须返回 `MIGRATION_ERROR`。
- 所需的 `DATA_DIR` 不存在或目录本身不可访问时，必须返回 `CONFIG_ERROR`。
- 数据文件的读取和内容错误必须按 §6.2 至 §6.5 分类。
- `health` 必须把路径错误记入对应检查项，并继续检查其他独立项。

<a id="engine-2-3"></a>

### 2.3 环境变量传递（Environment Passing）

- Bot 启动子进程时必须显式构造环境变量白名单（allowlist），仅允许 §2.2 的三个路径变量，见《Discord.js》§4.1。
- 禁止把完整父进程环境、`DISCORD_TOKEN`、`ADMIN_WEBHOOK_URL` 或其他凭据传给引擎。
- `install.sh` 与 `update.sh` 必须以 `sudo -u inudoge` 调用引擎并显式传入所需路径，见《核心设计、日志与部署》§8.4、§8.6。
- 内容发布、恢复和定时检查脚本必须以 `inudoge` 身份运行引擎，禁止让 `root` 直接打开运行中的数据库，见《核心设计、日志与部署》§6.7、§8.9。

以下命令检查生产内容。检查暂存内容时必须将 `DATA_DIR` 指向 `/var/lib/inudoge/staging/data`，保持生产 `DB_PATH` 和 `MIGRATION_DIR` 不变。执行 `migrate` 时只需后两个变量。

```bash
printf '%s\n' '{"protocol_version":1,"action":"health"}' | \
  sudo -u inudoge /usr/bin/env -i \
    DATA_DIR=/var/lib/inudoge/data \
    DB_PATH=/var/lib/inudoge/db/inudoge.db \
    MIGRATION_DIR=/opt/inudoge/sql \
    /opt/inudoge/bin/inudoge-engine
```

<a id="engine-3"></a>

## 3 引擎协议（Engine Protocol）

本章定义一次进程调用的输入、输出，以及调用方如何判定结果。

<a id="engine-3-1"></a>

### 3.1 调用模型（Invocation Model）

启动独立进程 → 写入一个请求 → 关闭标准输入 → 读取一个响应 → 进程退出。

- 每个进程必须只处理一个请求，禁止作为常驻服务器复用。
- 调用方必须按 §3.5 区分进程异常和正常返回的操作错误。

<a id="engine-3-2"></a>

### 3.2 标准输入（stdin）

- 引擎必须读到输入结束（EOF）后解析完整的 UTF-8 JSON。
- 顶层必须是单个对象，空输入、语法错误、非对象或多个对象必须返回 `INVALID_JSON`。
- 每个请求必须包含 `protocol_version` 和 `action`，其余可用字段见 §4。

<a id="engine-3-3"></a>

### 3.3 标准输出（stdout）

- 正常完成协议时，标准输出必须只包含一个完整的 JSON 响应对象。
- 禁止混入启动横幅、调试输出、SQL 跟踪或堆栈信息。

<a id="engine-3-4"></a>

### 3.4 标准错误（stderr）

- 诊断信息必须写入 `stderr`，禁止作为响应正文或用户文案。
- 日志中的敏感信息处理见《核心设计、日志与部署》§7.1。

<a id="engine-3-5"></a>

### 3.5 退出码（Exit Code）

| 退出码 | 协议状态 | 调用方处理 |
| --- | --- | --- |
| `0` | 已正常输出协议响应，`ok` 可为 `true` 或 `false` | 解析并校验 JSON，再检查 `ok` 和 `error_code` |
| 非零 | 进程无法完成可信响应 | 按进程异常处理，禁止使用不完整结果 |

调用方必须依次检查超时 → 退出状态 → JSON 解析 → 协议字段与操作匹配 → `ok` 和错误码。

> 迁移失败也可能以退出码 `0` 返回。部署脚本若只检查退出码，就可能在数据库尚未升级时启动新版本。

<a id="engine-3-6"></a>

### 3.6 协议版本（Protocol Version）

- 请求和响应必须包含整数 `protocol_version`，当前支持版本为 `1`。
- 版本字段缺失或类型错误时必须返回 `INVALID_ARGUMENT`。
- 不支持的整数版本必须返回 `UNSUPPORTED_PROTOCOL_VERSION`，响应标明引擎支持的版本。
- 禁止猜测缺失版本或自动降级。
- 不兼容的协议变更必须提升版本号。

<a id="engine-3-7"></a>

### 3.7 响应结构（Response Schema）

| 字段 | 类型 | 出现条件与含义 |
| --- | --- | --- |
| `protocol_version` | integer | 所有响应，见 §3.6 |
| `ok` | boolean | 所有响应，表示操作是否成功 |
| `action` | string 或 null | 所有响应，回显可识别的操作，无法取得有效操作时为 `null` |
| `error_code` | string | 失败时必填，枚举见 §11.2 |
| `message` | string | 失败时必填，供开发者诊断 |
| 操作专有字段 | 见 §4 | 成功时返回对应结果，部分失败响应也有必填字段 |

概率字段必须使用 0 至 10000 的整数万分比（basis points，bp），存储约定见《SQL 与数据架构》§6.2，百分数展示见《Discord.js》§5.2。

| 响应字段 | 类型 | 取值时点 |
| --- | --- | --- |
| `draw.ur_rate_bp` | integer | 本次抽卡实际使用的 UR 概率 |
| `draw.next_ur_rate_bp` | integer | 本次结果更新保底后，下一抽的 UR 概率 |
| `stats.current_ur_rate_bp` | integer | 查询 `profile` 时的下一抽 UR 概率 |

- 成功响应必须包含 §4 对应示例的全部结果字段，明确标为可选的字段除外。
- 已识别的操作必须原样回显，禁止根据缺失字段让调用方猜测结果。
- 版本校验失败时应当回显可识别的 `action`，禁止改变 §6.1 的错误优先级。
- 禁止以 `message` 文本判断错误类型，用户文案见《Discord.js》§9.1。

```json
{
  "protocol_version": 1,
  "ok": false,
  "action": "draw",
  "error_code": "UNSUPPORTED_PROTOCOL_VERSION",
  "message": "Unsupported protocol version."
}
```

<a id="engine-4"></a>

## 4 引擎操作（Engine Actions）

本章按统一模板列出五个操作的请求、成功结果和错误，示例中的数据彼此独立。

<a id="engine-4-1"></a>

### 4.1 每日抽卡（`draw`）

**用途**

为指定玩家执行当日抽卡，返回卡片、本次及下次的 UR 概率和更新后的玩家状态。

**请求字段表**

| 字段 | 类型 | 必填 | 规则 |
| --- | --- | --- | --- |
| `protocol_version` | integer | 是 | `1` |
| `action` | string | 是 | `"draw"` |
| `user_id` | string | 是 | 非空十进制字符串，见 §6.1 |

```json
{
  "protocol_version": 1,
  "action": "draw",
  "user_id": "123456789"
}
```

**成功响应示例**

```json
{
  "protocol_version": 1,
  "ok": true,
  "action": "draw",
  "user_id": "123456789",
  "card": {
    "id": "1001",
    "name": "tohru",
    "series": "dragonmaid",
    "rarity": "SR",
    "image_path": "/var/lib/inudoge/data/cards/dragonmaid/[SR]tohru.jpg"
  },
  "draw": {
    "is_new": true,
    "ur_rate_bp": 200,
    "next_ur_rate_bp": 200
  },
  "stats": {
    "total_draws": 57,
    "non_ur_streak": 4
  }
}
```

**可能的错误码表**

| 错误码 | 触发条件 |
| --- | --- |
| `INVALID_JSON`、`UNSUPPORTED_PROTOCOL_VERSION`、`INVALID_ACTION`、`INVALID_ARGUMENT` | 请求不符合 §6.1 |
| `INVALID_USER_ID` | 玩家标识无效 |
| `DB_ERROR`、`INTERNAL_ERROR` | 数据库操作失败或出现内部异常 |
| `SCHEMA_OUTDATED`、`SCHEMA_TOO_NEW` | 数据库版本与引擎不兼容 |
| `CONFIG_ERROR` | 路径、游戏设置或卡片定义无效，或新抽卡所需的启用卡片图片不可读 |
| `POOL_EMPTY`、`POOL_INVALID` | 仅新抽卡时，启用卡片为空、卡池结构无效或稀有度覆盖不合格 |
| `ALREADY_DREW_TODAY` | 本游戏日已成功抽卡 |
| `CARD_NOT_FOUND` | 当日记录引用的卡片无法解析 |

**备注**

- `card` 必须包含字符串 `id`、`name`、`series`、`rarity` 和绝对路径 `image_path`。
- 定义中有 `display_name` 时，必须同时传回该字段并保留 `name`，展示优先级见《Discord.js》§6.1。
- `draw.is_new` 必须表示本次是否首次获得，`draw.ur_rate_bp` 和 `draw.next_ur_rate_bp` 必须按 §3.7 分别返回。
- `stats` 必须返回本次提交后的总抽数与连续未获得 UR 的次数。
- 当天已经抽过时，必须返回 `today_card` 和 `next_draw_at`，`today_card` 与成功响应的 `card` 共用同一结构。
- 当天重复请求禁止读取卡池、再次抽取或写入玩家数据，查询方式见《SQL 与数据架构》§3.2。

```json
{
  "protocol_version": 1,
  "ok": false,
  "action": "draw",
  "error_code": "ALREADY_DREW_TODAY",
  "message": "User already used today's draw.",
  "today_card": {
    "id": "1001",
    "name": "tohru",
    "series": "dragonmaid",
    "rarity": "SR",
    "image_path": "/var/lib/inudoge/data/cards/dragonmaid/[SR]tohru.jpg"
  },
  "next_draw_at": "2026-08-16T09:00:00Z"
}
```

<a id="engine-4-2"></a>

### 4.2 个人资料（`profile`）

**用途**

查询玩家的累计抽数、不同卡片数量、保底状态和本游戏日是否已抽卡。

**请求字段表**

| 字段 | 类型 | 必填 | 规则 |
| --- | --- | --- | --- |
| `protocol_version` | integer | 是 | `1` |
| `action` | string | 是 | `"profile"` |
| `user_id` | string | 是 | 非空十进制字符串，见 §6.1 |

```json
{
  "protocol_version": 1,
  "action": "profile",
  "user_id": "123456789"
}
```

**成功响应示例**

```json
{
  "protocol_version": 1,
  "ok": true,
  "action": "profile",
  "user_id": "123456789",
  "stats": {
    "total_draws": 57,
    "unique_cards": 31,
    "unique_ur_cards": 2,
    "non_ur_streak": 17,
    "current_ur_rate_bp": 200,
    "drew_today": true
  }
}
```

**可能的错误码表**

| 错误码 | 触发条件 |
| --- | --- |
| `INVALID_JSON`、`UNSUPPORTED_PROTOCOL_VERSION`、`INVALID_ACTION`、`INVALID_ARGUMENT` | 请求不符合 §6.1 |
| `INVALID_USER_ID` | 玩家标识无效 |
| `DB_ERROR`、`INTERNAL_ERROR` | 数据库操作失败或出现内部异常 |
| `SCHEMA_OUTDATED`、`SCHEMA_TOO_NEW` | 数据库版本与引擎不兼容 |
| `CONFIG_ERROR` | 必需路径或游戏设置无效 |

**备注**

- `total_draws` 必须包含重复卡，`unique_cards` 和 `unique_ur_cards` 必须按卡片编号去重。
- `unique_ur_cards` 应当从该玩家的 `draw_history` 中筛选 `rarity` 为 `UR` 的记录，按 `card_id` 去重计数，禁止依赖当前卡池或卡片目录。
- 已建档玩家的 `current_ur_rate_bp` 必须按当前 `non_ur_streak` 计算。
- `drew_today` 必须反映本游戏日是否已抽卡。
- 未建档玩家查询必须返回成功，禁止创建玩家记录。
- 未建档时 `total_draws`、`unique_cards`、`unique_ur_cards` 和 `non_ur_streak` 必须均为 `0`，`drew_today` 必须为 `false`。
- 未建档时 `current_ur_rate_bp` 必须返回当前设置的基础值 `rarity_rates_bp.UR`，禁止写死默认值。

下例为默认设置下未建档玩家的完整响应。

```json
{
  "protocol_version": 1,
  "ok": true,
  "action": "profile",
  "user_id": "987654321",
  "stats": {
    "total_draws": 0,
    "unique_cards": 0,
    "unique_ur_cards": 0,
    "non_ur_streak": 0,
    "current_ur_rate_bp": 200,
    "drew_today": false
  }
}
```

<a id="engine-4-3"></a>

### 4.3 背包查询（`inventory`）

**用途**

按玩家查询收藏，可组合筛选条件并指定排序、页码和每页条数。

**请求字段表**

| 字段 | 类型 | 必填 | 规则 |
| --- | --- | --- | --- |
| `protocol_version` | integer | 是 | `1` |
| `action` | string | 是 | `"inventory"` |
| `user_id` | string | 是 | 非空十进制字符串，见 §6.1 |
| `page` | integer | 否 | 从 1 开始，默认 `1` |
| `page_size` | integer | 否 | 1 至 50，默认 `10` |
| `rarity` | string | 否 | `N`、`R`、`SR`、`SSR` 或 `UR`，默认不限 |
| `series` | string | 否 | 满足 §6.1 的系列标识，默认不限 |
| `sort` | string | 否 | `id`、`rarity` 或 `obtained`，默认 `obtained` |
| `order` | string | 否 | `asc` 或 `desc`，默认 `desc` |

```json
{
  "protocol_version": 1,
  "action": "inventory",
  "user_id": "123456789",
  "page": 1,
  "page_size": 1,
  "rarity": "SR",
  "series": "dragonmaid",
  "sort": "rarity",
  "order": "desc"
}
```

**成功响应示例**

```json
{
  "protocol_version": 1,
  "ok": true,
  "action": "inventory",
  "user_id": "123456789",
  "page": 1,
  "page_size": 1,
  "total_items": 1,
  "total_pages": 1,
  "cards": [
    {
      "id": "1001",
      "name": "tohru",
      "series": "dragonmaid",
      "rarity": "SR",
      "image_path": "/var/lib/inudoge/data/cards/dragonmaid/[SR]tohru.jpg",
      "first_obtained_at": "2026-08-10T15:24:11Z"
    }
  ]
}
```

**可能的错误码表**

| 错误码 | 触发条件 |
| --- | --- |
| `INVALID_JSON`、`UNSUPPORTED_PROTOCOL_VERSION`、`INVALID_ACTION`、`INVALID_ARGUMENT` | 请求不符合 §6.1 |
| `INVALID_USER_ID` | 玩家标识无效 |
| `DB_ERROR`、`INTERNAL_ERROR` | 数据库操作失败或出现内部异常 |
| `SCHEMA_OUTDATED`、`SCHEMA_TOO_NEW` | 数据库版本与引擎不兼容 |
| `CONFIG_ERROR` | 必需路径或卡片清单无效 |
| `CARD_NOT_FOUND` | 背包中已有的卡片编号无法解析 |
| `PAGE_OUT_OF_RANGE` | 筛选结果非空，页码超过实际总页数 |

**备注**

- `cards` 中每个元素必须复用 §4.1 的卡片结构，并增加首次获得时间 `first_obtained_at`。
- 返回的 `total_items` 和 `total_pages` 必须按筛选后的结果计算。例如筛选出 23 张、每页 1 张时，总页数为 23。
- Bot 必须显式传入 `page_size: 1`、`sort` 和 `order`，见《Discord.js》§5.3。引擎的通用参数范围和缺省值见本节请求字段表。
- 未建档、背包为空或筛选无结果时，必须返回成功，禁止创建玩家记录。

```json
{
  "protocol_version": 1,
  "ok": true,
  "action": "inventory",
  "user_id": "123456789",
  "page": 1,
  "page_size": 1,
  "total_items": 0,
  "total_pages": 0,
  "cards": []
}
```

<a id="engine-4-4"></a>

### 4.4 健康检查（`health`）

**用途**

供管理员和运维脚本检查数据库、迁移目录、生产或暂存内容，以及数据库与卡片仓库的引用关系。

**请求字段表**

| 字段 | 类型 | 必填 | 规则 |
| --- | --- | --- | --- |
| `protocol_version` | integer | 是 | `1` |
| `action` | string | 是 | `"health"` |

```json
{
  "protocol_version": 1,
  "action": "health"
}
```

**成功响应示例**

```json
{
  "protocol_version": 1,
  "ok": true,
  "action": "health",
  "schema_version": 3,
  "checks": {
    "database": "ok",
    "schema": "ok",
    "migration_dir": "ok",
    "settings": "ok",
    "pool": "ok",
    "cards": "ok",
    "card_refs": "ok",
    "active_pool": "ok"
  }
}
```

**可能的错误码表**

| 错误码 | 触发条件 |
| --- | --- |
| `INVALID_JSON`、`UNSUPPORTED_PROTOCOL_VERSION`、`INVALID_ACTION`、`INVALID_ARGUMENT` | 请求不符合 §6.1 |
| `DB_ERROR`、`INTERNAL_ERROR` | 数据库操作失败或出现内部异常 |
| `SCHEMA_OUTDATED`、`SCHEMA_TOO_NEW` | 数据库版本与引擎不兼容 |
| `CONFIG_ERROR` | 路径、设置、元数据或图片检查失败 |
| `MIGRATION_ERROR` | 迁移目录不可用 |
| `CARD_NOT_FOUND` | 背包或抽卡历史引用了卡片仓库中不存在的编号 |
| `POOL_EMPTY`、`POOL_INVALID` | 没有启用卡片或卡池校验失败 |

**备注**

- `health` 必须检查既有数据库的打开状态、写权限与 WAL 模式。
- `health` 禁止建库、写入玩家数据、改变日志模式、执行迁移或自动修复。
- 检查必须复用 §6 的校验器，禁止修改配置或检查 Discord 权限。
- 进入健康检查后，无论成功或失败，响应都必须包含 `schema_version` 和列出全部八项的 `checks` 对象。
- 只要能读取数据库结构版本，`schema_version` 就必须返回实际整数版本，包括版本不兼容或其他检查失败时。版本不可读时必须返回 `null`，禁止用 `0` 代替。
- 八项全部通过时必须返回 `ok=true`，任何一项失败时必须返回 `ok=false`，并按 §3.7 附带 `error_code` 与 `message`。
- 顶层 `error_code` 必须取下表顺序中的首个失败码，禁止按 JSON 键顺序或检查完成先后选择。
- 各项必须记录 `"ok"`、对应错误码或 `"skipped"`。
- 前置条件不满足时必须将依赖项标为 `"skipped"`，禁止将跳过计为成功或首个失败。
- 独立检查必须继续执行，禁止在首个错误处提前返回。
- 协议解析或请求校验失败时，检查尚未开始，必须按 §11.1 返回普通请求错误。

| 顺序 | `checks` 键 | 检查内容 | 前置条件 |
| ---: | --- | --- | --- |
| 1 | `database` | `DB_PATH`、数据库可用性、写入权限与 WAL 模式 | 无 |
| 2 | `schema` | 当前版本与目标版本的关系 | 可读取数据库结构 |
| 3 | `migration_dir` | `MIGRATION_DIR` 及目录可读性 | 无 |
| 4 | `settings` | `DATA_DIR` 和游戏设置 | 无 |
| 5 | `pool` | `pool.json` 结构及系列引用 | `DATA_DIR` 可用 |
| 6 | `cards` | 全部系列元数据与图片 | `DATA_DIR` 可用 |
| 7 | `card_refs` | 背包与抽卡历史引用的所有卡片编号均可解析 | `database`、`schema`、`cards` 均通过 |
| 8 | `active_pool` | 是否存在启用卡片及所需稀有度是否齐全 | `settings`、`pool`、`cards` 均通过 |

**数据库写权限**

1. 按 §5.6 打开现有数据库，确认 `sqlite3_db_readonly(db, "main")` 返回 `0`。
2. 执行 `BEGIN IMMEDIATE`，取得写事务。
3. 立即执行 `ROLLBACK`，禁止在两条语句之间执行数据写入或其他检查。

路径配置错误必须按 §2.2 记为 `CONFIG_ERROR`。路径配置有效但数据库打开或写权限探测失败时，`database` 必须记录 `DB_ERROR`。锁等待和 WAL 查询见《SQL 与数据架构》§2.6。

> [SQLite 的读写打开请求](https://www.sqlite.org/c3ref/open.html)可能退回只读模式。[连接只读标志](https://www.sqlite.org/c3ref/db_readonly.html)能确认打开模式，[即时事务](https://www.sqlite.org/lang_transaction.html#deferred_immediate_and_exclusive_transactions)还能验证本次能否取得写锁。立即回滚可在检查其余内容前释放写锁。

**卡片引用**

- `card_refs` 必须检查 `inventory` 和 `draw_history` 中所有玩家引用的 `card_id`，去重查询见《SQL 与数据架构》§2.4。
- 必须按 §5.7 在指定 `DATA_DIR` 的完整卡片仓库中解析编号，禁止按当前卡池过滤。
- 任一编号缺少对应卡片时，`card_refs` 必须记录 `CARD_NOT_FOUND`。
- `card_refs` 失败时，只要 `active_pool` 自身的前置条件通过，仍必须检查启用卡池。

> 恢复数据库后、发布内容前，这项检查可以确认所选内容版本覆盖了数据库引用的全部卡片，包括已下架系列和只出现在历史记录中的卡片。

**失败响应示例**

假设引擎要求版本 `3`，但数据库版本为 `4`，且卡池引用有误。`schema` 先失败，`card_refs` 和 `active_pool` 分别因各自的前置条件不满足而跳过。

```json
{
  "protocol_version": 1,
  "ok": false,
  "action": "health",
  "error_code": "SCHEMA_TOO_NEW",
  "message": "Database schema is newer than this engine supports.",
  "schema_version": 4,
  "checks": {
    "database": "ok",
    "schema": "SCHEMA_TOO_NEW",
    "migration_dir": "ok",
    "settings": "ok",
    "pool": "POOL_INVALID",
    "cards": "ok",
    "card_refs": "skipped",
    "active_pool": "skipped"
  }
}
```

下例中清单和图片均有效，但有一个数据库引用的编号无法解析。启用卡池独立通过检查。

```json
{
  "protocol_version": 1,
  "ok": false,
  "action": "health",
  "error_code": "CARD_NOT_FOUND",
  "message": "A stored card ID is missing from the card repository.",
  "schema_version": 3,
  "checks": {
    "database": "ok",
    "schema": "ok",
    "migration_dir": "ok",
    "settings": "ok",
    "pool": "ok",
    "cards": "ok",
    "card_refs": "CARD_NOT_FOUND",
    "active_pool": "ok"
  }
}
```

<a id="engine-4-5"></a>

### 4.5 数据库迁移（`migrate`）

**用途**

首次创建数据库或将已有数据库升级到引擎支持的目标版本。

**请求字段表**

| 字段 | 类型 | 必填 | 规则 |
| --- | --- | --- | --- |
| `protocol_version` | integer | 是 | `1` |
| `action` | string | 是 | `"migrate"` |

```json
{
  "protocol_version": 1,
  "action": "migrate"
}
```

**成功响应示例**

```json
{
  "protocol_version": 1,
  "ok": true,
  "action": "migrate",
  "schema_version": 3,
  "applied_count": 2
}
```

**可能的错误码表**

| 错误码 | 触发条件 |
| --- | --- |
| `INVALID_JSON`、`UNSUPPORTED_PROTOCOL_VERSION`、`INVALID_ACTION`、`INVALID_ARGUMENT` | 请求不符合 §6.1 |
| `DB_ERROR`、`INTERNAL_ERROR` | 数据库操作失败或出现内部异常 |
| `SCHEMA_TOO_NEW` | 数据库版本高于引擎目标版本 |
| `CONFIG_ERROR` | `DB_PATH` 或 `MIGRATION_DIR` 的路径配置无效 |
| `MIGRATION_ERROR` | 迁移目录不可读、历史文件缺失、校验和不符、待执行文件含 BOM 或 CR、未带重建标记的迁移删除表，或迁移执行失败 |

**备注**

- `actions/migrate.cpp` 只处理请求与响应，委托 §5.12 编排迁移，由 §5.6 执行底层数据库操作。
- 版本表初始化、历史校验和核对、逐版本提交及重建表时的外键处理必须遵循《SQL 与数据架构》§4.1、§4.3、§4.4。
- 迁移失败时必须回滚尚未提交的事务并停止执行其余迁移，禁止自动降级或覆盖历史校验和。
- `schema_version` 必须返回最终版本，`applied_count` 必须只统计本次已应用的版本数，无待执行迁移时为 `0`。
- 业务操作和 `health` 禁止隐式调用 `migrate`。

<a id="engine-5"></a>

## 5 引擎架构（Engine Architecture）

本章说明请求从进入进程到返回响应的过程中，各源文件分别承担哪些职责。

<a id="engine-5-1"></a>

### 5.1 目录结构（Directory Layout）

```text
engine/
├── CMakeLists.txt
├── include/
│   ├── models.h
│   ├── errors.h
│   ├── actions.h
│   ├── parser.h
│   ├── normalize.h
│   ├── validator.h
│   ├── db.h
│   ├── migration.h
│   ├── sha256.h
│   ├── card_repository.h
│   ├── pool.h
│   ├── probability.h
│   ├── rng.h
│   └── game_time.h
├── third_party/
│   └── nlohmann/
│       ├── json.hpp
│       └── LICENSE
├── src/
│   ├── main.cpp
│   ├── parser.cpp
│   ├── normalize.cpp
│   ├── validator.cpp
│   ├── db.cpp
│   ├── migration.cpp
│   ├── sha256.cpp
│   ├── card_repository.cpp
│   ├── pool.cpp
│   ├── probability.cpp
│   ├── rng.cpp
│   ├── game_time.cpp
│   └── actions/
│       ├── draw.cpp
│       ├── profile.cpp
│       ├── inventory.cpp
│       ├── health.cpp
│       └── migrate.cpp
└── sql/
```

每个操作对应 `engine/src/actions/<action>.cpp`，迁移文件布局见《SQL 与数据架构》§4.2。

`models.h`、`errors.h` 分别提供共享类型与错误定义，`actions.h` 声明五个操作的入口。其余模块通过同名头文件（Header Files）只暴露跨文件接口（Interfaces），私有辅助函数保留在对应的实现文件中。

<a id="engine-5-2"></a>

### 5.2 进程入口（`main.cpp`）

读取输入 → 解析 → 规范化 → 按优先级校验 → 分派操作 → 输出响应。

`main.cpp` 依次使用 `parser.h`、`normalize.h`、`validator.h` 声明的接口，并经 `actions.h` 分派。

- 入口必须只组织调用与响应，禁止在此实现抽卡、统计或数据库逻辑。
- 最外层必须捕获未处理异常，能够可靠生成响应时返回 `INTERNAL_ERROR`，否则按 §11.3 退出。

<a id="engine-5-3"></a>

### 5.3 请求解析（`parser.cpp`）

- `parser.cpp` 通过 `parser.h` 提供解析接口，必须读取协议版本、操作及实际提供的字段，构造内部 `Command`。
- 解析器必须保留原始字段名、类型和是否出现的信息，以便区分缺失值、错误类型和未知字段。
- 解析器禁止填充业务默认值或抢先返回低优先级字段错误。

<a id="engine-5-4"></a>

### 5.4 参数规范化（`normalize.cpp`）

`normalize.h` 声明参数规范化（Normalization）入口，转换规则由 `normalize.cpp` 实现。

| 输入 | 处理 |
| --- | --- |
| 字符串形式的 `rarity` | 转为大写，再进行枚举校验 |
| 空字符串 | 规范化为 `null`，保留字段曾出现的标记 |
| 未提供的背包可选参数 | 使用 §4.3 的默认值 |
| `page` 为 `0`、`page_size` 为 `100` 或 `sort` 为 `unknown` | 保留原值，交给校验器拒绝 |

- 默认值必须只填入未提供的字段，禁止把显式无效输入改成合法默认值。
- 规范化禁止删除未知字段或把数字型用户标识转换为字符串。

<a id="engine-5-5"></a>

### 5.5 校验器（`validator.cpp`）

- `validator.cpp` 通过 `validator.h` 提供校验接口，必须按 §6.1 检查请求，并按 §1.2 选择操作实际依赖的校验项。
- 校验器禁止执行抽卡或自动修复非法配置。
- 只有完成筛选并计算总页数后才能判断页码是否越界，见 §10.3。

<a id="engine-5-6"></a>

### 5.6 数据库访问（`db.cpp`）

引擎外安装和更新脚本仅可按《核心设计、日志与部署》§8.1、《SQL 与数据架构》§4.5 执行指定的只读核实。备份与恢复另见核心文档 §8.9。

- `db.cpp` 通过 `db.h` 统一封装数据库打开与创建、连接设置、预处理语句、事务（Transaction）、SQL 执行和版本表的初始化、查询与更新。
- 操作模块和 `migration.cpp` 必须通过 `db.cpp` 访问数据库，禁止直接调用底层 SQLite API。迁移文件扫描、校验和（Checksum）核对及执行顺序由 §5.12 负责，见《SQL 与数据架构》§4.1–4.5。
- 引擎必须通过 `sqlite3_open_v2()` 打开 `DB_PATH`，只有 `migrate` 可以使用 `SQLITE_OPEN_CREATE`。

| 操作 | 打开方式 | 文件缺失时 |
| --- | --- | --- |
| `migrate` | `SQLITE_OPEN_READWRITE` 与 `SQLITE_OPEN_CREATE` 组合 | 创建数据库并执行迁移 |
| `draw`、`profile`、`inventory`、`health` | `SQLITE_OPEN_READWRITE`，禁止附加 `SQLITE_OPEN_CREATE` | 路径配置有效时报告 `DB_ERROR`，禁止创建空库 |

- `health` 必须通过 §4.4 的写权限探测，禁止仅凭打开成功认定数据库可写。
- 历史记录的 `ur_rate_bp` 必须在绑定参数前通过整数类型和范围校验，见《SQL 与数据架构》§6.2。

连接设置、抽卡事务和迁移见《SQL 与数据架构》§2.6、§3.1、§4.3。

<a id="engine-5-7"></a>

### 5.7 卡片仓库（`card_repository.cpp`）

1. 枚举 `DATA_DIR/cards/` 下的全部系列目录，读取各自的 `cards.json`。
2. 按 §6.4 校验清单及路径，检查跨系列编号冲突，将图片文件读取检查与元数据校验分开。
3. 建立从 `card_id` 到卡片对象的查找表，保留已下架及未在卡池中列出的系列。
4. 按引用的编号解析卡片，在返回响应时构造绝对图片路径。

- 清单扫描范围禁止由 `pool.json` 或 `active` 状态决定，图片读取范围必须遵循 §1.2。
- 禁止用同名新卡替换无法解析的旧编号。
- 清单有效但玩家记录引用了不存在的编号时，必须返回 `CARD_NOT_FOUND`。

<a id="engine-5-8"></a>

### 5.8 卡池与配置（`pool.cpp`）

- 必须将读取 `DATA_DIR/config/settings.json` 与读取 `DATA_DIR/config/pool.json` 分开，允许 `profile` 单独获取游戏设置。
- 构建卡池时必须只合并启用系列中的卡片，并按稀有度分组。
- 运行时配置来源和环境隔离见《核心设计、日志与部署》§4.4、§4.6。

<a id="engine-5-9"></a>

### 5.9 随机抽样（`rng.cpp`）

`rng.cpp` 通过 `rng.h` 提供均匀随机整数与抽样（Sampling）接口，使用 §5.13 算出的概率完成稀有度抽取和同档加权选卡。保底与可达概率计算见 §5.13。

<a id="engine-5-10"></a>

### 5.10 游戏时间（`game_time.cpp`）

`game_time.cpp` 通过可替换的时钟读取 UTC 时间，集中计算游戏日、下次重置时间并格式化事件时间戳，见 §7.1。

<a id="engine-5-11"></a>

### 5.11 操作模块（`actions/`）

`actions.h` 统一声明下列五个操作。每个模块接收通过解析、规范化和校验的 `Command`，调用对应模块并生成 §4 的响应。

| 源文件 | 组织的工作 |
| --- | --- |
| `draw.cpp` | 当日资格、保底、随机抽样和抽卡事务 |
| `profile.cpp` | 玩家统计与当前抽卡状态 |
| `inventory.cpp` | 卡片解析、筛选、排序与分页 |
| `health.cpp` | 组织写权限探测、卡片引用等八项检查，汇总版本和检查结果，选择首个失败码 |
| `migrate.cpp` | 接收迁移请求，调用 §5.12 并按 §4.5 返回响应 |

<a id="engine-5-12"></a>

### 5.12 迁移编排（`migration.cpp`）

`migration.h` 声明迁移入口。`migration.cpp` 扫描 `MIGRATION_DIR`，按《SQL 与数据架构》§4.3 核对目标版本、已执行文件与校验和（Checksum），按数字版本升序编排待执行迁移。每个版本通过 §5.6 的接口在独立事务内执行，结构变更与版本记录一并提交，失败时按《SQL 与数据架构》§4.4 停止并保留先前已提交的版本。只有第一行为《SQL 与数据架构》§4.2 重建标记的文件才按重建迁移处理，未带标记的迁移删除表时按失败处理。只有显式 `migrate` 可触发建库或升级。

`sha256.h`、`sha256.cpp` 提供引擎自带的 SHA-256 实现，只供 `migration.cpp` 计算迁移校验和，不引入额外的构建依赖（§2.1）。算法、参与计算的字节和输出格式见《SQL 与数据架构》§4.3。

<a id="engine-5-13"></a>

### 5.13 概率计算（`probability.cpp`）

`probability.cpp` 通过 `probability.h` 提供确定性计算（Deterministic Computation），不消耗随机数。

| 调用方 | 使用方式 |
| --- | --- |
| `draw` | 按 §8.2 计算抽前的 `ur_rate_bp` 和更新连续次数后的 `next_ur_rate_bp` |
| `profile` | 已建档时按当前连续次数计算 `current_ur_rate_bp`。未建档时按 §4.2 直接返回配置中的基础值，即使门槛为零也不套用加成 |
| 启用卡池校验 | 按 §6.5 求在任一可达保底状态下概率大于零的稀有度集合，供新抽卡和 `health` 共用 |

<a id="engine-6"></a>

## 6 校验规则（Validation）

本章规定多个错误同时出现时先返回哪个错误，以及每类运行数据必须满足哪些条件。

<a id="engine-6-1"></a>

### 6.1 请求校验（Request Validation）

引擎必须按下表顺序检查请求，命中首个错误后停止请求校验。

| 顺序 | 检查项 | 失败条件 | 错误码 |
| ---: | --- | --- | --- |
| 1 | JSON 解析 | 输入不符合 §3.2 | `INVALID_JSON` |
| 2 | `protocol_version` | 缺失或类型错误 | `INVALID_ARGUMENT` |
| 2 | `protocol_version` | 整数版本不受支持 | `UNSUPPORTED_PROTOCOL_VERSION` |
| 3 | `action` | 缺失、类型错误或不属于 §4 的五个操作 | `INVALID_ACTION` |
| 4 | `user_id` | 需要用户标识的操作中，标识缺失、为空、类型错误或含非十进制数字 | `INVALID_USER_ID` |
| 5 | 其他已声明字段 | 必填字段缺失，类型、范围、格式或枚举值不合法 | `INVALID_ARGUMENT` |
| 6 | 未知字段或当前操作禁用的字段 | 字段未列入该操作的请求表 | `INVALID_ARGUMENT` |

- 用户标识必须是非空十进制字符串，禁止作为整数解析。
- `health` 和 `migrate` 不接收 `user_id`，传入时必须在第 6 步按禁用字段处理。
- `inventory` 参数必须按 §4.3 的类型、范围和枚举校验。
- 系列标识必须匹配 `^[a-z0-9_-]{1,32}$`，同一规则适用于背包筛选、卡池键、目录名和卡片清单，见《SQL 与数据架构》§6.1。
- 请求中的 `series` 无效时必须返回 `INVALID_ARGUMENT`，卡池和卡片清单的错误分别按 §6.3、§6.4 处理。
- 所有操作完成请求校验后才能读取运行时依赖，禁止用配置错误掩盖请求错误。

> 同一个请求可能既缺少版本又带有错误用户标识。固定顺序可使响应与 JSON 字段排列无关，也让 Bot 和引擎的测试使用同一个预期结果。

<a id="engine-6-2"></a>

### 6.2 游戏设置校验（`settings.json`）

字段结构和配置示例见《SQL 与数据架构》§5.4。以下任一项不通过时必须返回 `CONFIG_ERROR`。

| 检查项 | 必须满足的条件 |
| --- | --- |
| 文件与字段 | 文件可读，JSON 合法，必填字段完整，`rarity_rates_bp` 和 `ur_pity` 均为对象 |
| 数值类型 | 所有数值必须为 JSON 整数，禁止接受字符串、布尔值或非整数类型 |
| `daily_reset_utc_hour` | 0 至 23 |
| `rarity_rates_bp` | 必须包含 `N`、`R`、`SR`、`SSR`、`UR`，每项为 0 至 10000 的整数 |
| 概率总和 | 五项基础概率之和必须等于 10000 |
| 非 UR 基础概率 | 四项合计必须大于 0 |
| `ur_pity.start_after_misses` | 非负整数 |
| `ur_pity.increase_per_miss_bp` | 大于 0 且不超过 10000 |
| `ur_pity.max_rate_bp` | 不低于 `rarity_rates_bp.UR` 且不超过 10000 |

- 必须先校验类型和范围，再求和并检查字段之间的约束。
- 非 UR 基础概率合计为零时必须在抽样前终止，禁止以零总权重调用抽样器。

<a id="engine-6-3"></a>

### 6.3 卡池清单校验（`pool.json`）

- `series` 必须为对象，每个键必须符合 §6.1 的系列标识规则，每个条目必须包含布尔型 `active`。
- 所有被引用的系列必须存在对应目录和可读的 `cards.json`，包括 `active` 为 `false` 的条目。
- 清单读取失败、JSON 语法错误、字段缺失、类型错误或系列引用无效时必须返回 `POOL_INVALID`。
- 禁止自动忽略非法系列、启用其他系列或改写清单。

静态结构见《SQL 与数据架构》§5.3。未列入清单的系列仍按本文 §5.7 加载。

<a id="engine-6-4"></a>

### 6.4 卡片清单校验（`cards.json`）

静态结构与编号格式见《SQL 与数据架构》§5.2、§6.1。引擎必须逐一检查 §5.7 扫描到的清单。

| 检查项 | 通过条件 |
| --- | --- |
| 根对象 | JSON 合法，`series` 与目录名一致且符合 §6.1，`cards` 为数组 |
| `id` | 正十进制字符串，无前导零，在全部系列中唯一 |
| `name`、`display_name` | `name` 为非空字符串，系列内的卡名约束见《SQL 与数据架构》§8.2。提供 `display_name` 时必须为字符串 |
| `rarity` | 为 §4.3 列出的五个大写值之一 |
| `weight` | 必须为 1 至 10000 的整数，新卡默认值为 `1`，清单中禁止缺失 |
| `image_path` | 必须为相对路径，禁止绝对路径和 `..`，扩展名仅允许小写的 `.png`、`.jpg` 或 `.jpeg` |

**图片文件检查范围**

- `draw` 执行新抽卡时必须检查启用卡池内所有卡片的图片是否存在且可读。
- 禁止因下架或未列入卡池的系列缺图而拒绝新抽卡。
- `draw` 取回当日结果时必须按编号解析卡片并返回图片路径，禁止依赖启用卡池或执行图片文件检查。
- `health` 必须检查全部系列的图片存在且可读，包括下架和从卡池移除的系列。
- `inventory` 必须校验清单并返回图片路径，禁止以全部图片可读作为查询前提。

**错误处理**

- 非法元数据、重复编号、危险路径或必需的图片缺失必须返回 `CONFIG_ERROR`。
- 禁止跳过非法卡片或静默修正数据。
- 卡池引用缺失属于 §6.3 的引用错误，已读取的卡片清单内部错误按本节处理。

<a id="engine-6-5"></a>

### 6.5 启用卡池校验（Active Pool Validation）

1. 汇总所有已启用系列的卡片。没有任何启用卡片时，返回 `POOL_EMPTY`。
2. 调用 §5.13 的 `probability.cpp`，根据设置求出在**至少一种可达保底状态**下概率大于零的全部稀有度。
3. 逐一检查这些稀有度。任何一档缺少启用卡片时，返回 `POOL_INVALID`。
4. 在新抽卡的写事务内，只有卡池及 §6.4 要求的图片检查全部通过后才能开始抽样。

- 校验必须覆盖所有可能的保底状态，禁止只检查当前玩家本次的概率。
- `health` 必须使用相同的覆盖规则，禁止依赖特定玩家记录。
- 新抽卡校验失败时必须回滚本次事务，禁止重抽、跳过稀有度、改动概率或保留玩家数据变更。

> 例如基础 UR 概率为零，但连续未抽中后保底会使其升至正值。此时即使第一抽不可能出现 UR，卡池也必须提前准备 UR 卡。反过来，某次保底达到 10000 bp 也不能掩盖普通抽卡所需的缺卡问题。

<a id="engine-6-6"></a>

### 6.6 数据库结构兼容性（Schema Compatibility）

`EXPECTED_SCHEMA_VERSION` 随引擎编译，运行时必须用它与已应用的数据库结构版本比较，禁止用迁移目录中的最大文件名替代目标版本。

| 数据库状态 | `draw`、`profile`、`inventory` | `health` 的 `schema` 项 | `migrate` |
| --- | --- | --- | --- |
| 低于目标版本 | `SCHEMA_OUTDATED` | `SCHEMA_OUTDATED` | 核对历史后升级 |
| 等于目标版本 | 通过 | `ok` | 仍核对历史，正常情况下应用 0 个版本 |
| 高于目标版本 | `SCHEMA_TOO_NEW` | `SCHEMA_TOO_NEW` | 返回 `SCHEMA_TOO_NEW`，禁止降级 |

- 创建缺失的数据库或初始化版本表必须通过 `migrate` 执行。
- 数据库无法打开时必须按 `DB_ERROR` 处理，禁止把无法读取的版本当作版本 `0`。
- 业务操作和 `health` 仅通过 §5.6 查询结构版本，不触发 §5.12。`migrate` 的迁移文件校验与执行顺序见《SQL 与数据架构》§4.3、§4.4。

<a id="engine-7"></a>

## 7 时间处理（Time Handling）

本章说明引擎从哪里取得当前时间，以及哪些模块可以执行游戏日判断。

<a id="engine-7-1"></a>

### 7.1 时钟接口（Clock Interface）

- `game_time.cpp` 必须通过可注入的时钟接口取得当前 UTC 时间。
- 生产环境必须使用系统时钟，测试必须能注入返回指定时刻的替身（fake）。
- 游戏日与下次重置时间必须由 `game_time.cpp` 根据运行时 `daily_reset_utc_hour` 计算，禁止在各操作中重复实现。
- `draw` 必须在取得写事务后读取时钟，同一事务的日期判断、事件时间和下次重置时间必须使用同一个读数。

<a id="engine-7-2"></a>

### 7.2 时间输出（Time Output）

游戏日 `draw_day`、事件时间戳与 `next_draw_at` 的定义、格式和固定 UTC 重置规则见《核心设计、日志与部署》§5.2。

- 引擎必须返回 UTC 时间戳，禁止附加玩家本地时区偏移或按夏令时调整游戏日。
- Discord 时间展示见《Discord.js》§5.1。

<a id="engine-8"></a>

## 8 随机数与概率（Randomness and Probability）

本章说明如何用整数实现既定概率模型，并让测试准确控制每一次抽样。

<a id="engine-8-1"></a>

### 8.1 稀有度抽取（Rarity Roll）

稀有度概率与同档卡片权重的职责见《核心设计、日志与部署》§3.1、§3.3。引擎按以下步骤实现第一阶段抽取。

1. 由 `probability.cpp` 按 §8.2 得到本次抽卡的整数 `ur_rate_bp`，交给 `rng.cpp` 抽样。
2. 在 0 至 9999 中均匀抽取一个整数。若该整数严格小于 `ur_rate_bp`，选中 UR。
3. 否则直接取 `rarity_rates_bp` 中 `N`、`R`、`SR`、`SSR` 的四个整数作为相对权重，按 §8.3 选出其中一档。
4. 稀有度确定后，只在该档启用的卡片中按 §8.3 抽取一次具体卡片。

> 例如 `ur_rate_bp` 为 `400` 时，0 至 399 命中 UR，400 至 9999 进入非 UR 分支。使用默认设置时，在第二个分支按 4000、3600、1800、400 抽取，四档共 9800 份。第二次独立取整数能保留四档比例，无需将它们逐项折算为合计 9600 的整数。

<a id="engine-8-2"></a>

### 8.2 UR 保底（UR Pity）

保底公式、起始抽数及命中后重置规则见《核心设计、日志与部署》§2.3，非 UR 概率缩放见《核心设计、日志与部署》§3.2。

- `probability.cpp` 必须使用抽卡前的 `non_ur_streak`、`rarity_rates_bp.UR` 和 `ur_pity` 中的 `start_after_misses`、`increase_per_miss_bp`、`max_rate_bp` 计算 `ur_rate_bp`。
- 计算必须全程使用整数，结果必须限制在 `max_rate_bp` 以内。
- 计算加成前必须检查整数边界，禁止先让次数、乘积或加法溢出再限制上限。
- 抽样、`draw.ur_rate_bp` 与 `draw_history.ur_rate_bp` 必须使用同一整数，存储约定见《SQL 与数据架构》§6.2。
- 更新连续次数后必须重新计算 `draw.next_ur_rate_bp`，禁止用该值覆盖本次抽卡概率。

<a id="engine-8-3"></a>

### 8.3 加权抽样（Weighted Sampling）

`rng.cpp` 的抽样器接收有确定顺序的候选项和权重，通过均匀整数与累积权重（cumulative weights）选出一个候选项。

1. 非 UR 稀有度使用基础整数万分比，零权重项不占区间。卡片使用 §6.4 校验通过的整数 `weight`。
2. 将各项权重相加，确认总权重大于零。
3. 均匀抽取一个从 0 开始、严格小于总权重的整数。
4. 按确定的候选顺序累加权重，选择第一个累积值严格大于该整数的候选项。

例如三张卡的权重分别为 1、1、3，总权重为 5。

| 候选项 | 权重 | 累积权重 | 命中的随机整数 |
| --- | ---: | ---: | --- |
| A | 1 | 1 | 0 |
| B | 1 | 2 | 1 |
| C | 3 | 5 | 2、3、4 |

- 权重求和、随机整数生成和区间比较必须使用整数，禁止整数溢出或使用会引入偏差的直接取模。
- 抽样必须由引擎使用均匀整数自行实现，禁止调用 `std::discrete_distribution` 或 `rand()`。
- 同一输入的候选顺序必须可复现，禁止依赖目录枚举顺序或无序容器的遍历顺序。

> 不同标准库的 `std::discrete_distribution` 不保证对相同随机序列给出相同结果。显式定义整数区间后，测试可以直接指定命中边界两侧的值。

<a id="engine-8-4"></a>

### 8.4 随机数接口与测试注入（RNG Interface and Test Injection）

`rng.h` 和 `game_time.h` 分别提供随机数与时钟接口。§5.13 的计算可直接用指定的设置与连续次数验证。

| 环境 | 随机数生成器（RNG） | 时钟 |
| --- | --- | --- |
| 生产 | `std::random_device` 提供种子，`std::mt19937_64` 提供随机序列，再映射为均匀整数 | 系统 UTC 时钟 |
| 确定性单元测试 | 注入按顺序返回指定整数的 fake | 注入返回指定 UTC 时刻的 fake |
| 统计分布测试 | 使用可复现的固定种子，例如 `12345`，运行真实抽样逻辑 | 固定测试时刻 |

- 随机数和时钟必须各自通过接口注入，测试替身必须能精确控制分支与边界值。
- 固定种子与替身必须仅通过测试依赖注入或测试构建启用。
- 生产 JSON 协议禁止接收种子、指定抽卡结果或覆盖当前时间的参数。

<a id="engine-9"></a>

## 9 抽卡算法（Draw Algorithm）

本章说明引擎如何把请求校验、抽样、持久化和当日结果查询组合成一次操作。

<a id="engine-9-1"></a>

### 9.1 执行顺序（Execution Order）

1. 解析并规范化请求，按 §6.1 校验协议版本、操作、玩家标识和其余字段。
2. 确认所需路径、数据库结构版本和游戏设置有效。此时禁止读取或校验 `pool.json`。
3. 取得写事务后，才由 `game_time.cpp` 读取当前时刻并计算 `draw_day`，见《SQL 与数据架构》§3.1。
4. 读取或创建玩家记录，比较 `last_draw_day` 与 `draw_day`。若当天已抽，按 §9.2 取回结果并结束请求，禁止继续执行下列步骤。
5. 仅对新抽卡读取卡池与卡片清单，按 §6.3 至 §6.5 校验系列引用、完整元数据、启用卡池内的图片和可达稀有度覆盖。
6. `probability.cpp` 使用抽卡前的连续未命中次数计算 `ur_rate_bp`，`rng.cpp` 按 §8.1 确定稀有度并在该档选卡。
7. 更新玩家统计、首次收藏和抽卡历史，按《SQL 与数据架构》§3.1 一并提交。
8. 提交成功后，按 §4.1 返回卡片、是否首次获得、本次及下次 UR 万分比和更新后的统计。

> 等待写锁期间可能跨过重置时刻。取得写事务后再读取时钟，能让资格判断和本次写入使用同一个游戏日。

<a id="engine-9-2"></a>

### 9.2 当日重复请求与失败（Repeat Requests and Failures）

- 当日已抽时必须按《SQL 与数据架构》§3.2 取得已提交的 `card_id` 并回滚本次事务。
- 必须从 §5.7 的卡片仓库解析该编号，按 §4.1 返回 `ALREADY_DREW_TODAY`、`today_card` 和 `next_draw_at`。
- 清单有效但当日编号无法解析时必须返回 `CARD_NOT_FOUND`，禁止补抽。
- 同日重复请求禁止调用抽样器或改变玩家状态。
- 抽到已拥有的卡仍属于一次成功抽卡，必须正常更新次数、历史和保底。
- 写事务内的配置、清单、图片或卡池校验失败时必须回滚，保留对应校验错误码。
- 事务内发生数据库错误时必须回滚并返回 `DB_ERROR`，禁止跳过稀有度、重新抽取或保留部分更改。

> “今天第二次请求”和“今天抽到了以前拥有的卡”是两种情况。前者只取回已有结果，后者会消耗当天的抽卡机会。

<a id="engine-10"></a>

## 10 背包查询（Inventory Query）

本章说明引擎如何计算一页收藏及其总数，按钮状态和交互生命周期见《Discord.js》§7.2、§7.3。

<a id="engine-10-1"></a>

### 10.1 筛选（Filter）

- `rarity` 和 `series` 必须分别按稀有度和系列标识筛选，两者同时提供时必须同时匹配。
- 未提供筛选条件时必须保留所有已拥有的卡片，包括已下架系列。
- 筛选无结果时必须返回 §4.3 的空背包。

<a id="engine-10-2"></a>

### 10.2 排序（Sort）

| `sort` | 主排序键 | 顺序说明 |
| --- | --- | --- |
| `obtained` | `first_obtained_at` | 降序时最近首次获得的卡在前 |
| `rarity` | 稀有度等级 | 降序为 UR、SSR、SR、R、N，升序相反 |
| `id` | `card_id` 的十进制数值 | 升序时 `"9"` 排在 `"10"` 之前 |

- 主排序方向必须遵循 `order`，默认参数见 §4.3。
- 主排序键相同时必须按 `card_id` 的数值升序打破平局，保证相同数据与请求得到固定顺序。
- 禁止按稀有度名称的字母顺序或编号字符串的字典序排序。

<a id="engine-10-3"></a>

### 10.3 稳定分页（Stable Pagination）

- `total_items` 必须取筛选后的卡片数量，`total_pages` 必须按每页条数向上取整。
- 结果为空时必须返回 `total_pages` 为 `0`、`page` 为 `1`、`cards` 为空数组的成功响应。
- 只有结果非空且请求页码大于总页数时才返回 `PAGE_OUT_OF_RANGE`。
- 每次查询必须使用当前数据，禁止跨请求保留分页快照（snapshot pagination）。

> 翻页期间新增收藏可能改变页数和排序。相同请求只有在数据相同时才保证返回同一页内容。

<a id="engine-10-4"></a>

### 10.4 查询执行顺序（Query Execution Order）

1. 读取玩家拥有的卡片编号及首次获得时间。
2. 从 §5.7 的完整卡片仓库解析元数据。
3. 先筛选，再按 §10.2 排序。
4. 计算总条数与总页数，处理空结果并检查页码。
5. 截取请求页并返回 §4.3 的响应。

- 禁止先在 SQL 中使用 `LIMIT` 或 `OFFSET` 截取一页，再解析元数据和筛选。

> 假设第一张卡为 N、第二张为 SR。若先取一张再筛选 SR，就会漏掉第二张并错误地返回空背包。

<a id="engine-11"></a>

## 11 错误处理（Error Handling）

本章列出引擎的全部错误码，并界定什么时候还能返回可信的协议响应。

<a id="engine-11-1"></a>

### 11.1 错误响应（Error Response）

失败响应必须包含 §3.7 的公共字段。若无法取得有效的操作名，`action` 必须显式为 `null`。

```json
{
  "protocol_version": 1,
  "ok": false,
  "action": null,
  "error_code": "INVALID_ACTION",
  "message": "Invalid action."
}
```

- 可识别操作的错误必须回显该操作，禁止省略 `action`。
- `ALREADY_DREW_TODAY` 必须附带 §4.1 的完整当日结果。
- 进入健康检查后的失败必须按 §4.4 附带完整的 `checks` 和 `schema_version`。
- 其他已处理错误必须使用本章定义的错误码，禁止泄露凭据或依靠消息文本表达错误类别。

<a id="engine-11-2"></a>

### 11.2 错误码（Error Codes）

| 类别 | 错误码 | 含义与触发条件 |
| --- | --- | --- |
| 协议 | `INVALID_JSON` | 请求无法解析为单个 JSON 对象 |
| 协议 | `UNSUPPORTED_PROTOCOL_VERSION` | 请求给出了不支持的整数版本 |
| 请求 | `INVALID_ACTION` | 操作缺失、类型错误或无法识别 |
| 请求 | `INVALID_USER_ID` | 必需的用户标识缺失或非法 |
| 请求 | `INVALID_ARGUMENT` | 版本缺失或类型错误、其他参数不合法、出现未知或禁用字段 |
| 抽卡 | `ALREADY_DREW_TODAY` | 同一玩家本游戏日已有成功记录 |
| 背包 | `PAGE_OUT_OF_RANGE` | 结果非空且请求页码超过总页数 |
| 配置 | `CONFIG_ERROR` | 必需环境变量、游戏设置、卡片定义或必需图片无效 |
| 卡池 | `POOL_EMPTY` | 启用的卡片总数为零 |
| 卡池 | `POOL_INVALID` | 卡池清单、系列引用或可能出现的稀有度覆盖不符合要求 |
| 卡片 | `CARD_NOT_FOUND` | 当日结果、背包或 `health` 的 `card_refs` 检查无法在有效卡片仓库中解析已保存的编号 |
| 数据库 | `SCHEMA_OUTDATED` | 当前数据库结构低于业务操作或健康检查要求的版本 |
| 数据库 | `SCHEMA_TOO_NEW` | 当前数据库结构高于引擎支持的版本 |
| 迁移 | `MIGRATION_ERROR` | 迁移目录或历史文件不可用、校验和不一致、待执行文件含 BOM 或 CR、未带重建标记的迁移删除表，或迁移执行失败 |
| 数据库 | `DB_ERROR` | 数据库打开、权限、连接、锁等待或业务事务失败 |
| 内部 | `INTERNAL_ERROR` | 出现未分类的内部异常，但仍能生成可信的失败响应 |

Bot 的响应校验、进程错误和用户文案映射见《Discord.js》§4.4、§4.5、§9.1，卡片生成工具的错误码见《SQL 与数据架构》§7.5。

<a id="engine-11-3"></a>

### 11.3 致命错误（Fatal Errors）

- 进程无法可靠完成协议时必须使用非零退出码。
- 已处理的参数错误、当日重复请求、卡池错误、`DB_ERROR` 与 `MIGRATION_ERROR` 必须遵守 §3.5 的正常响应约定。
- 超时、进程异常或无效输出必须由调用方按进程或协议错误处理，禁止伪装成引擎业务错误。

<a id="engine-12"></a>

## 12 引擎测试（Engine Tests）

本章规定如何在隔离环境下验证协议、游戏逻辑、数据库一致性和随机抽样分布。

<a id="engine-12-1"></a>

### 12.1 单元测试（Unit Tests）

从 `engine/CMakeLists.txt` 引入仓库级 `tests/engine_unit/`，为该目录指定独立构建目录（Binary Directory）。用 doctest 编写用例，由 CTest 运行 `inudoge_engine_tests`。该目标复用 §2.1 的核心静态库（Static Library），不链接正式 `main.cpp`。

`tests/engine_unit/` 必须覆盖不依赖真实数据库的纯逻辑，边界测试必须使用 §8.4 的随机数和时钟替身。

| 对象 | 输入或场景 | 预期结果 |
| --- | --- | --- |
| 请求优先级 | 非对象、缺版本且操作未知、不支持的版本且用户非法、操作未知且用户非法、非法用户且含未知字段 | 首个错误依次为 `INVALID_JSON`、`INVALID_ARGUMENT`、`UNSUPPORTED_PROTOCOL_VERSION`、`INVALID_ACTION`、`INVALID_USER_ID` |
| 请求类型 | 数字用户标识、空字符串、禁用字段、未知字段、生产请求传入种子或时间 | 按 §6.1 拒绝，字段顺序不影响结果 |
| 规范化 | 小写稀有度、缺省参数、显式空值、非法 `page`、`page_size`、`rarity`、`series`、`sort`、`order` | 按 §5.4 转换，显式无效输入禁止用默认值掩盖 |
| 设置类型与边界 | 缺失字段、非整数类型、非有限数、负计数或概率、概率超过 10000、重置小时为 24 | `CONFIG_ERROR`，禁止先转换成整数再接受 |
| 基础概率 | §6.2 合法配置，五项总和分别为 9999、10000、10001，另测非 UR 合计为零 | 仅总和为 10000 且非 UR 合计大于零时通过 |
| 增量与上限 | 增量为 0、1、10000、10001，上限低于基础 UR、等于基础 UR、等于 10000 或超过 10000 | 增量仅 1 和 10000 通过，上限仅两个等号边界通过 |
| 默认保底边界 | 抽卡前连续未中次数为 49、50、51、98 | 本次 UR 万分比分别为 `200`、`400`、`600`、`10000` |
| 自定义保底 | 修改起始次数、增量与上限，覆盖加成超过上限、极大连续次数及命中 UR | 整数运算无溢出，结果不超过 `max_rate_bp`，命中后连续次数归零 |
| 稀有度抽取 | `ur_rate_bp` 为 `400` 时指定 399 和 400，另测 0、10000 及非 UR 中的零权重档 | 399 命中 UR，400 进入非 UR 分支。两个极端分别不命中、必命中。非 UR 比例保持不变，零权重档无区间 |
| 权重范围 | 卡片权重为 0、1、10000、10001、非整数或缺失 | 仅整数 1 和 10000 两个边界样例通过 |
| 加权选卡 | 权重 1、1、3，依次注入 0、1、2、3、4 | 依次选中 A、B、C、C、C，区间无重叠或遗漏 |
| 时钟 | 默认设置下同一天的 `08:59:59 UTC` 和 `09:00:00 UTC`，另测非默认重置小时 | 游戏日正确切换，`next_draw_at` 为下次重置的 UTC 时间戳 |
| 卡池 | 空池、无效系列、缺少某一稀有度、仅保底后可能出现 UR、当前玩家已到硬保底 | 区分 `POOL_EMPTY` 与 `POOL_INVALID`，覆盖所有可达状态 |
| 系列标识 | 1、32 和 33 个字符，空串、大写或非法字符 | 合法长度边界通过，错误在请求、卡池和清单中分别按 §6.1、§6.3 和 §6.4 分类 |
| 卡片 | 重复编号、编号前导零、非法路径、权重或展示名类型错误 | `CONFIG_ERROR`，禁止静默跳过 |
| 图片路径 | 小写 `.png`、`.jpg`、`.jpeg`，以及大写、混合大小写和不支持的扩展名 | 仅三种小写扩展名通过，禁止自动改写路径 |
| 分页参数 | `page_size` 为 0、1、50、51 及未提供 | 1 和 50 通过，0 和 51 被拒绝，未提供时使用 §4.3 的引擎默认值 |
| SHA-256 | 空输入、`abc`、FIPS 180-4 的 448 位双块样例，以及长度为 55、56、64 字节的填充边界输入 | 前三项与标准向量一致，边界输入与 `sha256sum` 的结果一致，输出均为 64 个小写十六进制字符 |
| 背包 | 联合筛选、稀有度排序、编号 9 与 10、相同时间、升降序和空结果 | 排序、最后的编号升序规则和页数均符合 §10 |

<a id="engine-12-2"></a>

### 12.2 集成测试（Integration Tests）

使用 Python `subprocess` 启动实际的 `inudoge-engine` 进行黑盒集成测试（Black-box Integration Tests）。通过标准输入输出传递 §3 的请求与响应，使用临时 SQLite 数据库检查事务结果。需要指定时钟或随机数时只使用 §8.4 的测试注入方式，禁止向生产协议增加测试参数。

- `tests/engine_integration/` 中每个测试必须独立准备临时 `DB_PATH`、`DATA_DIR` 和 `MIGRATION_DIR`，按场景提供配置、清单、图片与迁移文件。
- 测试禁止访问生产数据，结束后必须清理临时环境。环境隔离与共享样例见《核心设计、日志与部署》§4.6、§11.6。
- 所有操作必须覆盖成功和失败响应，检查协议版本、操作匹配、必填字段、类型、错误码完整性、退出码及标准输出与诊断分离。

| 范围 | 必须验证的行为 |
| --- | --- |
| 运行配置 | 逐项移除必需变量、传入空值或无效路径时按 §2.2 失败，缺少无关变量时不阻断操作 |
| 数据库打开 | 数据库文件缺失时，除 `migrate` 外的四个操作均报告 `DB_ERROR`，禁止留下空库。`migrate` 可建库 |
| 写权限探测 | 只读连接必须在只读标志检查时失败。另一连接持续占用写锁超过等待上限时，`BEGIN IMMEDIATE` 失败。正常探测立即回滚，其他连接随即能取得写锁 |
| `draw` | 验证自定义重置边界、保底边界和硬上限。默认设置下抽前连续未中 49 次且本次未中时，`draw.ur_rate_bp` 与历史均为整数 `200`，`draw.next_ur_rate_bp` 为 `400`，核对实际抽样区间 |
| 跨重置等待写锁 | 让等待中的请求在重置后取得写事务，确认用取得写事务后的时间计算 `draw_day` 和事件时间 |
| 同日并发 | 同一玩家的两个进程在正常锁等待内一次成功、一次返回当日卡片，两张响应卡片一致，历史只有一条 |
| 结果取回 | 提交成功后丢弃首次响应，再次请求取回 `today_card` 与 UTC 格式的 `next_draw_at`，次数和保底不变 |
| 卡池损坏 | 保留完整卡片清单，分别删除 `pool.json`、制造无效引用和空池。已抽玩家返回 `ALREADY_DREW_TODAY` 与当日卡，不调用抽样器。新抽卡返回对应卡池错误，禁止保留新建玩家 |
| 图片文件 | 仅下架系列缺图时，新抽卡正常，`health` 的 `cards` 失败。启用卡片缺图时，新抽卡失败并回滚。两种情况下背包和当日取回仍按有效清单解析 |
| 跨日重复卡 | `is_new` 为 `false`，背包行数和首次获得时间不变，历史与总抽数各加一，保底正常更新 |
| 事务失败 | 强制历史写入失败，玩家状态、背包和历史均无部分提交 |
| `profile` 未建档 | 四个计数均为 0，`drew_today=false`，默认配置下 `current_ur_rate_bp` 为整数 `200`。将基础 UR 调为 `250` 并相应减少 N 档后返回 `250`，数据库无新增玩家 |
| `profile` 已建档 | 重复 UR 只计一种，按当前保底返回整数 `current_ur_rate_bp`，卡池无效或卡片目录不可用时仍可查询 |
| `inventory` | 未建档、空结果、组合筛选、排序、分页、越界、可选展示名和图片路径均符合 §4.3 |
| 背包逐张查询 | 以 `page_size: 1` 验证 23 张卡对应 23 页，覆盖首次获得时间降序、稀有度降序和编号升序。两次请求之间新增卡片，下一次查询反映最新结果 |
| 系列下架 | 将系列设为停用，再从 `pool.json` 移除，已有收藏仍可解析，卡池损坏也不阻断背包 |
| 配置隔离 | 无效设置阻止 `draw` 和 `profile`，无效卡池阻止新抽卡，失败不写入玩家数据。缺少游戏内容不阻止迁移，缺少迁移目录不阻止兼容版本的业务操作 |
| 结构版本 | 分别测试较旧、相同、较新的数据库，核对 §6.6 的四类调用结果 |
| `health` 结构 | 成功与失败均有八项 `checks` 和 `schema_version`，无顶层检查项。版本过新、过旧或其他项目失败时仍返回读到的版本，无法读取时返回 `null` |
| 多项故障 | 核对首个失败码、依赖跳过和独立项继续执行，确认未改变结构、日志模式、玩家数据或配置 |
| `card_refs` 引用范围 | 分别令仅背包、仅历史和两表共同引用的编号缺失，均得到 `CARD_NOT_FOUND`。下架或已从卡池移除但可解析的编号通过 |
| `card_refs` 检查顺序 | 分别让 `database`、`schema`、`cards` 失败，`card_refs` 均为 `"skipped"`。仅 `pool` 无效时仍核对引用。引用缺失且启用卡池为空时先报告 `CARD_NOT_FOUND`，`active_pool` 仍记录 `POOL_EMPTY` |
| 暂存与恢复 | 对同一临时数据库分别指定生产内容副本与暂存内容。候选版本缺少历史引用时检查失败，恢复完整清单和图片后通过，禁止回退读取其他内容目录 |
| `migrate` | 空库建库、旧库升级、重复运行、已执行文件缺失或修改、表重建外键检查、未标记迁移删除表被拒绝、失败回滚和停止执行其余迁移，见《SQL 与数据架构》§9.1 |
| 进程边界 | 核对引擎环境不含 `DISCORD_TOKEN`、`ADMIN_WEBHOOK_URL` 等凭据，脚本以运行账户显式传入路径，部署调用方能识别退出码为 `0` 且 `ok` 为 `false` 的响应 |

<a id="engine-12-3"></a>

### 12.3 统计分布测试（Chi-square Goodness-of-fit Test）

§12.1 的边界用例可逐次指定随机整数和时刻。本节使用固定种子（Fixed Seed）驱动真实抽样器，以固定测试时刻复现实验，见 §8.4。

卡方拟合优度检验（chi-square goodness-of-fit test）用于比较大量抽样的实际频数与理论频数，补充对单个区间边界的测试。

1. 固定随机种子、候选顺序、卡池和保底状态，使用实际抽样器。每次抽取后保持同一组概率，禁止让连续未命中次数随样本递增。
2. 对稀有度抽样和同稀有度内的加权选卡分别取样，按《核心设计、日志与部署》§3.2、§3.3 独立计算各档理论频数。
3. 对理论概率为零的档位单独断言实际次数为零。其余档位应当选择足够大的样本量，使每档期望频数至少为 5。
4. 在测试中预先固定样本量与显著性水平。计算检验统计量并按自由度判定结果，失败时输出种子、期望频数、实际频数与统计量。
5. 重复运行同一组测试时必须能复现结果，禁止在失败后更换种子反复尝试。

例如，权重为 1、1、3 的三张卡共占 5 份。独立抽取 10000 次时，每份期望出现 2000 次，三张卡的期望频数分别为 2000、2000、6000。各类别的偏差平方除以对应期望频数，再将各项相加，得到检验统计量。

```text
χ² = Σ(i = 1 至 k) [(O_i − E_i)² / E_i]
df = k − 1
```

| 符号 | 含义 |
| --- | --- |
| `χ²` | 卡方统计量，衡量实际频数相对理论频数的总体偏差 |
| `Σ` | 将各个有效类别的贡献相加 |
| `k` | 理论概率大于零的类别数量 |
| `i` | 类别编号，从 1 到 `k` |
| `O_i` | 第 `i` 类的实际观察次数 |
| `E_i` | 第 `i` 类的理论期望次数 |
| `df` | 在概率预先给定且未用样本拟合参数时的自由度，本例为 2 |

> 偏差相同时，期望出现次数越少的类别对统计量影响越大。分布测试用于发现系统性偏差，指定随机整数的边界测试则能直接定位某个区间端点错误。
