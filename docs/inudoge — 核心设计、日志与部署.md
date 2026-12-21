# inudoge — 核心设计、日志与部署

## 文档信息

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 2026.12.21 |
| 最后更新 | 2026-12-21 |
| 本文档负责 | 游戏规则、概率模型、共享术语、时间与命名、内容发布、日志与运维通知、权限、部署、备份恢复、验收与路线图 |
| 不负责的内容 · 引擎 | 协议、操作、校验、错误码与引擎测试见《C++ 引擎》§3.7、§4.1、§6.1、§11.2、§12.1–12.3。 |
| 不负责的内容 · 数据 | 表结构、事务、迁移、静态 JSON、编号和生成工具见《SQL 与数据架构》§2.1、§3.1、§4.1、§5.1、§7.1、§8.1。 |
| 不负责的内容 · 交互 | 命令、卡片展示、分页、交互权限、用户提示与 Bot 测试见《Discord.js》§5.1、§6.1、§7.1、§8.1、§9.1、§10.1。 |

## 目录

- [1 项目概述（Project Overview）](#core-1)
  - [1.1 项目目标（Project Goals）](#core-1-1)
- [2 游戏规则（Game Rules）](#core-2)
  - [2.1 每日抽卡（Daily Draw）](#core-2-1)
  - [2.2 稀有度（Rarity）](#core-2-2)
  - [2.3 UR 保底（UR Pity）](#core-2-3)
  - [2.4 卡片（Card）](#core-2-4)
  - [2.5 重复卡（Duplicate Card）](#core-2-5)
  - [2.6 系列与卡池（Series and Pool）](#core-2-6)
- [3 概率模型（Probability Model）](#core-3)
  - [3.1 两阶段抽卡（Two-stage Draw）](#core-3-1)
  - [3.2 稀有度概率（Rarity Probability）](#core-3-2)
  - [3.3 卡片权重（Card Weight）](#core-3-3)
  - [3.4 多系列合并（Multiple Series）](#core-3-4)
- [4 系统架构（System Architecture）](#core-4)
  - [4.1 仓库结构（Repository Layout）](#core-4-1)
  - [4.2 运行时目录（Runtime Architecture）](#core-4-2)
  - [4.3 环境变量（Environment Variables）](#core-4-3)
  - [4.4 数据源（Source of Truth）](#core-4-4)
  - [4.5 组件职责（Component Responsibility）](#core-4-5)
  - [4.6 环境与数据隔离（Environment and Data Isolation）](#core-4-6)
- [5 共享约定（Shared Contracts）](#core-5)
  - [5.1 Discord 标识符（Snowflake）](#core-5-1)
  - [5.2 时间语义（Time Semantics）](#core-5-2)
  - [5.3 跨组件命名（Cross-component Naming）](#core-5-3)
  - [5.4 术语表（Glossary）](#core-5-4)
- [6 内容管理（Content Management）](#core-6)
  - [6.1 添加系列（Add a Series）](#core-6-1)
  - [6.2 下架系列（Retire a Series）](#core-6-2)
  - [6.3 系列返场（Return a Series）](#core-6-3)
  - [6.4 修改权重（Change Weight）](#core-6-4)
  - [6.5 修改游戏设置（Change Game Settings）](#core-6-5)
  - [6.6 已发行卡片生命周期（Published Card Lifecycle）](#core-6-6)
  - [6.7 内容准备与发布（Content Provisioning）](#core-6-7)
  - [6.8 修改展示名（Change Display Name）](#core-6-8)
- [7 日志与可观测性（Logging and Observability）](#core-7)
  - [7.1 日志字段与保留（Log Fields and Retention）](#core-7-1)
  - [7.2 运维通知（Operational Notifications）](#core-7-2)
- [8 部署（Deployment）](#core-8)
  - [8.1 管理员与运行用户（Administrator and Runtime User）](#core-8-1)
  - [8.2 文件权限（File Permissions）](#core-8-2)
  - [8.3 服务单元（systemd Units）](#core-8-3)
  - [8.4 安装程序（install.sh）](#core-8-4)
  - [8.5 启停服务（start.sh / stop.sh）](#core-8-5)
  - [8.6 更新程序（update.sh）](#core-8-6)
  - [8.7 查询日志（logs.sh）](#core-8-7)
  - [8.8 回滚策略（Rollback）](#core-8-8)
  - [8.9 备份与恢复（Backup and Restore）](#core-8-9)
- [9 稳定版完成标准（Definition of Done）](#core-9)
  - [9.1 游戏规则（Game Rules）](#core-9-1)
  - [9.2 引擎（Engine）](#core-9-2)
  - [9.3 交互层（Discord.js）](#core-9-3)
  - [9.4 数据（Data）](#core-9-4)
  - [9.5 部署（Deployment）](#core-9-5)
  - [9.6 测试（Tests）](#core-9-6)
- [10 实现路线图（Implementation Roadmap）](#core-10)
  - [10.1 阶段一 · 静态数据与内容工具（Static Data and Content Tooling）](#core-10-1)
  - [10.2 阶段二 · 数据库基础（Database Foundation）](#core-10-2)
  - [10.3 阶段三 · 引擎核心（Engine Core）](#core-10-3)
  - [10.4 阶段四 · 查询与运维操作（Read and Operational Actions）](#core-10-4)
  - [10.5 阶段五 · 交互层（Discord Bot）](#core-10-5)
  - [10.6 阶段六 · 生产部署（Production Deployment）](#core-10-6)
  - [10.7 阶段七 · 验收（Acceptance Tests）](#core-10-7)
- [11 测试架构（Test Architecture）](#core-11)
  - [11.1 引擎单元测试（Engine Unit Tests）](#core-11-1)
  - [11.2 引擎集成测试（Engine Integration Tests）](#core-11-2)
  - [11.3 交互测试（Bot Tests）](#core-11-3)
  - [11.4 部署演练（Deployment Rehearsal）](#core-11-4)
  - [11.5 内容工具测试（Content Tool Tests）](#core-11-5)
  - [11.6 测试入口与共享样例（Test Runner and Fixtures）](#core-11-6)

<a id="core-1"></a>

## 1 项目概述（Project Overview）

本章说明玩家每天可以做什么，以及项目长期遵循的设计原则。

<a id="core-1-1"></a>

### 1.1 项目目标（Project Goals）

`inudoge` 是一款每日抽卡小游戏。玩家可以每天抽一张卡、查看个人资料和浏览背包。Bot 部署在 Raspberry Pi 上，由 `systemd` 管理，全天运行。

- 项目必须保持轻量。
- Bot 必须只服务 `GUILD_ID` 指定的一个 Discord 服务器，权限见《Discord.js》§8.1。
- 禁止引入货币、碎片、强化、升星或同一卡片的持有数量。
- 禁止提供 Discord 管理面板。
- 管理员必须通过文件系统、JSON 和内容工具维护内容。

<a id="core-2"></a>

## 2 游戏规则（Game Rules）

本章规定一次抽卡何时可用、抽到什么，以及结果如何影响收藏和保底。

<a id="core-2-1"></a>

### 2.1 每日抽卡（Daily Draw）

- 每个 Discord 用户每个游戏日最多成功抽卡一次，禁止重复发卡。
- 引擎必须按 §5.2 计算 `draw_day` 并与 `last_draw_day` 比较，成功后记录该游戏日。
- 同一游戏日再次请求时必须先取回当日卡片及下次可抽时间，禁止重新抽取或因当前卡池失效而阻断取回，见《C++ 引擎》§4.1、§9.1。
- 每日一次由数据库唯一索引保障，见《SQL 与数据架构》§2.5。

<a id="core-2-2"></a>

### 2.2 稀有度（Rarity）

概率必须以整数万分比（basis points，bp）表示，范围为 0 至 10000。下表为默认配置，五档合计 10000 bp。百分数仅用于展示，显示颜色见《Discord.js》§6.3。

| 稀有度 | N | R | SR | SSR | UR |
| --- | ---: | ---: | ---: | ---: | ---: |
| 百分数展示 | 40% | 36% | 18% | 4% | 2% |
| 整数万分比 | 4000 | 3600 | 1800 | 400 | 200 |

<a id="core-2-3"></a>

### 2.3 UR 保底（UR Pity）

`non_ur_streak` 记录本次抽卡**之前**连续未获得 UR 的成功抽数。默认前 50 抽的 UR 概率均为 200 bp。连续 50 次未中后，第 51 抽升至 400 bp，每再未中一次增加 200 bp，直到达到上限。

| 本次抽卡序号 | 抽前连续未中次数 | 本次 UR 万分比 | 百分数展示 |
| ---: | ---: | ---: | ---: |
| 1 | 0 | 200 | 2% |
| 50 | 49 | 200 | 2% |
| 51 | 50 | 400 | 4% |
| 52 | 51 | 600 | 6% |
| 99 | 98 | 10000 | 100% |

```text
u(s) = min(m, b + d × max(0, s − t + 1))
```

| 符号 | 含义 | 默认设置 |
| --- | --- | ---: |
| `s` | 抽前的 `non_ur_streak` | 随抽卡结果变化 |
| `t` | 加成门槛 `ur_pity.start_after_misses` | 50 |
| `b` | 基础 UR 万分比 `rarity_rates_bp.UR` | 200 |
| `d` | 每次加成 `ur_pity.increase_per_miss_bp` | 200 |
| `m` | 上限 `ur_pity.max_rate_bp` | 10000 |
| `u(s)` | 本次抽卡实际使用的 `ur_rate_bp` | 取决于 `s` |

> 达到门槛的那次未命中已触发第一次加成，因此括号中加 1。`max` 使门槛前的加成次数保持为零，`min` 限制最终概率。默认连续 98 次未中时已累积 49 次加成，第 99 抽达到 10000 bp。

- 抽到 UR 后必须将连续次数归零，包括重复 UR。
- 成功抽到非 UR 时必须将连续次数增加 1。
- 计算必须使用整数万分比并限制在配置上限内，禁止用浮点舍入调整保底边界。
- 第 99 抽必出 UR 是默认设置的结果，禁止将抽数写死在引擎中。

<a id="core-2-4"></a>

### 2.4 卡片（Card）

每张卡有全局唯一编号、名称、稀有度、所属系列、图片路径和权重，可另设展示名。字段结构见《SQL 与数据架构》§5.2。

- 玩家获得卡片后必须沿用全局 `card_id`，禁止另行分配个人卡片编号。

<a id="core-2-5"></a>

### 2.5 重复卡（Duplicate Card）

- 同一玩家的同一张卡必须只保留一条收藏记录及首次获得时间。
- 重复卡必须正常计入 `draw_history`、`total_draws` 和保底变化。
- 重复卡禁止增加持有数量、发放补偿或转换资源。

<a id="core-2-6"></a>

### 2.6 系列与卡池（Series and Pool）

- 游戏必须使用一个总卡池，管理员按系列添加内容。
- 启用系列参与抽卡，下架系列必须退出抽卡范围，已有收藏和历史必须保留。
- 返场时必须重新启用原系列，禁止重新分配已发行卡片的编号。

<a id="core-3"></a>

## 3 概率模型（Probability Model）

本章解释基础概率、保底和卡片权重如何共同决定某张卡的最终概率。

<a id="core-3-1"></a>

### 3.1 两阶段抽卡（Two-stage Draw）

1. 按游戏设置与当前保底确定稀有度。
2. 在该稀有度的全部启用卡片中按相对权重选一张。

- 卡片权重必须只影响第二阶段，禁止用它改变稀有度概率。
- 卡池必须为所有可达保底状态下可能出现的稀有度准备卡片，见《C++ 引擎》§5.13、§6.5。

<a id="core-3-2"></a>

### 3.2 稀有度概率（Rarity Probability）

先判断是否命中 UR。若未命中，再在四个非 UR 档位中按基础权重抽取。两次判断都使用均匀整数，抽样实现见《C++ 引擎》§8.1。

```text
u = u(s)
B = b_N + b_R + b_SR + b_SSR
0 ≤ x < 10000
x < u  → UR
x ≥ u  → 另取 0 ≤ y < B，选择第一个满足 y < C_r 的档位 r
C_r = 从 N 到 r 的基础权重之和
```

| 符号 | 含义 |
| --- | --- |
| `u` | §2.3 计算的本次 UR 万分比 |
| `r`、`b_r` | 按 N、R、SR、SSR 排列的非 UR 档位及其 `rarity_rates_bp` 值 |
| `B` | 四档非 UR 基础权重总和，必须大于 0 |
| `x`、`y` | 第一次判断和非 UR 分支中分别独立抽取的均匀整数 |
| `C_r` | 截至档位 `r` 的累积权重 |

默认四档权重为 4000、3600、1800、400，合计 9800，比例等同于 40、36、18、4。当 UR 为 400 bp 时，第一次判断有 9600 个整数进入非 UR 分支。第二次判断中 N 占 9800 份中的 4000 份，即 98 份中的 40 份。

> 两次独立取整数使非 UR 四档保持相对比例，无需把 9600 逐档分配并舍入。四档合计为零时没有可抽取的区间，错误处理见《C++ 引擎》§6.2。

<a id="core-3-3"></a>

### 3.3 卡片权重（Card Weight）

确定稀有度后，同档的每张启用卡按权重占据相应数量的整数位置。落在某张卡区间内的整数越多，它越容易被抽中。

```text
W = w_1 + … + w_n
A_0 = 0
A_i = A_(i−1) + w_i
0 ≤ z < W
A_(i−1) ≤ z < A_i  → 选中卡片 i
```

| 符号 | 含义 |
| --- | --- |
| `n`、`i` | 该档启用卡片总数与候选卡序号，序号从 1 开始 |
| `w_i` | 第 `i` 张卡的整数权重 `weight` |
| `W`、`A_i` | 同档权重总和与前 `i` 张卡的累积权重 |
| `z` | 在全部整数位置中均匀抽取的一个值 |

- `weight` 必须为 1 至 10000 的正整数，新卡默认为 1。
- 同一稀有度内权重相同的卡必须等概率，禁止把权重直接作为万分比。
- 计算单卡的理论概率时，必须将该档出现概率与此卡在同档中的权重占比相乘，抽样时禁止逐卡舍入。

例如，5 张等权 UR 分享 200 bp 的基础概率，每张为 40 bp，展示为 0.4%。三张同档卡权重为 1、1、3 时，前两张各占 5 份中的 1 份，第三张占 3 份，抽中机会是第一张的 3 倍。

<a id="core-3-4"></a>

### 3.4 多系列合并（Multiple Series）

同一稀有度下，所有启用系列的卡片必须合并计算权重，禁止先等概率抽系列。

例如 `dragonmaid` 有 3 张 SR，`frieren` 有 2 张 SR。全部等权时，抽到 SR 后每张卡各占 20%，这两个系列分别占 60% 和 40%。

<a id="core-4"></a>

## 4 系统架构（System Architecture）

本章区分开发仓库、已安装程序和持久化数据，并明确每类数据由谁维护。

<a id="core-4-1"></a>

### 4.1 仓库结构（Repository Layout）

项目采用单一仓库（Monorepo），从 `main` 建立短期功能分支（Feature Branch）。下图用 `inudoge/` 表示仓库根目录，列出目标结构。实际工作副本的位置见 §4.2。

```text
inudoge/
├── AGENTS.md
├── INDEX.md
├── PROJECT_STATE.md
├── README.md
├── .env.example
├── .editorconfig
├── .gitattributes
├── .gitignore
├── docs/
├── bot/
├── engine/
├── tools/
│   ├── build_cards_json.py
│   └── card_ranges.json
├── config/
│   ├── settings.json
│   └── pool.json
├── deploy/
│   ├── install.sh
│   ├── start.sh
│   ├── stop.sh
│   ├── update.sh
│   ├── logs.sh
│   ├── backup.sh
│   ├── notify.sh
│   ├── check.sh
│   ├── lib/
│   └── systemd/
│       ├── inudoge.service
│       ├── inudoge-backup.service
│       ├── inudoge-backup.timer
│       ├── inudoge-notify@.service
│       ├── inudoge-check.service
│       └── inudoge-check.timer
├── tasks/
│   └── TEMPLATE.md
└── tests/
```

四份设计文档位于 `docs/`。根目录的 `AGENTS.md` 说明协作规则，`INDEX.md` 提供章节导航，`PROJECT_STATE.md` 记录进度、任务看板与交接事项。

| 目录 | 职责与详细结构 |
| --- | --- |
| `bot/` | Discord 交互层（Interaction Layer），见《Discord.js》§2.1 |
| `engine/` | 游戏引擎（Game Engine），见《C++ 引擎》§5.1。迁移文件（Migration Files）见《SQL 与数据架构》§4.2 |
| `tools/` | 系列号段登记与卡片生成，见《SQL 与数据架构》§7.1、§8.1 |
| `config/` | 首次安装模板，使用条件见 §4.4，字段见《SQL 与数据架构》§5.3、§5.4 |
| `deploy/` | 运维脚本、共享函数目录 `lib/` 与服务单元（systemd Units），安装范围见 §8.4 |
| `tasks/` | 开发任务的规格与记录，每个任务一个 `TASK-XXXX.md`，格式见 `TEMPLATE.md`。仅用于开发协作，不随程序安装，不能覆盖四份设计文档 |
| `tests/` | 隔离测试，见 §11 |

以下目录由 Git 忽略，单独列出。

- `local/` 存放本机手动调试数据，见 §4.6。
- `engine/build/` 存放本机构建产物（Build Artifacts），见《C++ 引擎》§2.1。

<a id="core-4-2"></a>

### 4.2 运行时目录（Runtime Architecture）

| 名称 | 路径 | 职责 |
| --- | --- | --- |
| `REPO_ROOT` | `~/inudoge`（示例） | 管理员维护的 Git 工作副本（Working Copy）。脚本以实际 `REPO_ROOT` 为准 |
| `APP_DIR` | `/opt/inudoge` | 已安装的程序 |
| 候选版本 | `/opt/inudoge.new` | 停服前组装并设置权限的新程序 |
| 上一版本 | `/opt/inudoge.prev` | 本次切换时移出的完整程序及其服务单元 |
| 失败版本 | `/opt/inudoge.failed` | 回滚时保留的故障现场 |
| `STATE_DIR` | `/var/lib/inudoge` | 独立于程序的持久化状态 |
| `SERVICE_SRC` | `/opt/inudoge/systemd/inudoge.service` | 已安装程序中的主服务单元 |
| `SERVICE_DST` | `/etc/systemd/system/inudoge.service` | 系统加载的主服务单元 |
| `ENV_FILE` | `/etc/inudoge.env` | Bot 运行环境 |
| 运维环境文件 | `/etc/inudoge-admin.env` | 仅供通知脚本读取的 webhook 地址 |
| 运维锁 | `/run/lock/inudoge.lock` | 备份、更新、发布和恢复共用的排他锁 |
| 发布准备锁（Publication Lock） | `/run/lock/inudoge-publish.lock` | 串行化发布副本的使用，见 §6.7 |

所有单元文件必须按 `REPO_ROOT/deploy/systemd/` → `/opt/inudoge/systemd/` → `/etc/systemd/system/` 的顺序安装。更新组装时先写入 `inudoge.new/`，切换程序后再安装系统副本。

```text
/opt/inudoge/
├── bin/inudoge-engine
├── bot/
├── sql/
├── deploy/
│   ├── backup.sh
│   ├── notify.sh
│   ├── check.sh
│   └── lib/
│       ├── common.sh
│       ├── engine.sh
│       └── lock.sh
└── systemd/
    ├── inudoge.service
    ├── inudoge-backup.service
    ├── inudoge-backup.timer
    ├── inudoge-notify@.service
    ├── inudoge-check.service
    └── inudoge-check.timer

/var/lib/inudoge/
├── db/
│   ├── inudoge.db
│   ├── inudoge.db-wal
│   └── inudoge.db-shm
├── data/
│   ├── cards/
│   │   ├── dragonmaid/
│   │   │   ├── cards.json
│   │   │   ├── [SSR]kanna.png
│   │   │   └── [SR]tohru.jpg
│   │   ├── frieren/
│   │   │   └── cards.json
│   │   └── issued_series.json
│   └── config/
│       ├── settings.json
│       └── pool.json
├── data.prev/
├── staging/
│   ├── data/
│   │   ├── cards/
│   │   └── config/
│   ├── data.base
│   ├── data.failed/
│   └── restore-<id>/data/
├── logs/
├── monitor/
└── backups/
    ├── db/
    └── content/
```

- `data/` 与 `staging/` 必须在同一文件系统内，两个路径均位于 `/var/lib/inudoge/`。
- `staging/restore-<id>/` 是每次恢复独占的新建空目录，`<id>` 代表本次唯一标识。恢复与发布的 `staging/data/`、`staging/data.base` 相互隔离。
- `data.prev/`、`staging/data/` 和 `staging/data.failed/` 只在对应操作产生后存在，禁止把候选目录当作生产内容读取。
- `-wal` 和 `-shm` 是 SQLite 按需创建的辅助文件，禁止要求管理员预先创建。
- 生产服务必须从 `APP_DIR` 加载程序，禁止直接运行仓库中的程序或配置。
- 更新或重装程序时禁止删除数据库、内容、配置和备份。

> 程序可以重新安装，玩家记录和已发行卡片映射必须跨版本保留。将两者分开后，替换程序目录不会同时覆盖玩家数据。

<a id="core-4-3"></a>

### 4.3 环境变量（Environment Variables）

本地手动调试时，Bot 启动配置入口 `bot/config/env.js` 从仓库根目录下的 `local/.env` 加载变量，示例见 `.env.example`。生产服务由 systemd 从 `/etc/inudoge.env` 注入变量，见《Discord.js》§3.1。

调用引擎时，按操作显式传入所需的 `DATA_DIR`、`DB_PATH`、`MIGRATION_DIR`，取值均为绝对路径（Absolute Paths）。各环境的取值范围见 §4.6，操作依赖和路径校验见《C++ 引擎》§1.2、§2.2。下表列出生产环境的取值。

| 变量 | 生产值或来源 | 用途 |
| --- | --- | --- |
| `DISCORD_TOKEN` | 由管理员注入 | 登录与注册命令 |
| `DISCORD_CLIENT_ID`、`GUILD_ID` | 应用和目标服务器的字符串 ID | 确定命令与服务范围 |
| `DATA_DIR` | `/var/lib/inudoge/data` | 运行时内容根目录 |
| `DB_PATH` | `/var/lib/inudoge/db/inudoge.db` | SQLite 文件 |
| `LOG_DIR` | `/var/lib/inudoge/logs` | 文件日志目录 |
| `ENGINE_BIN` | `/opt/inudoge/bin/inudoge-engine` | 已安装引擎 |
| `MIGRATION_DIR` | `/opt/inudoge/sql` | 已安装迁移 |
| `NODE_ENV` | `production` | Bot 运行环境 |

运维脚本单独使用以下变量，禁止将运维凭据注入 Bot 或引擎。

| 变量 | 来源或取值 | 使用方 |
| --- | --- | --- |
| `CONFIG_DIR`、`CARDS_DIR` | `DATA_DIR/config`、`DATA_DIR/cards` | 内容维护脚本 |
| `BACKUP_DIR` | `/var/lib/inudoge/backups` | `backup.sh`、`check.sh`、更新与恢复流程 |
| `ADMIN_WEBHOOK_URL` | 仅存于 `/etc/inudoge-admin.env` | `notify.sh`，由 `inudoge-notify@.service` 或运维脚本调用 |

`inudoge-check.timer` 触发 `inudoge-check.service`，由 `check.sh` 按 §7.2 检查状态。引擎子进程的路径白名单见《C++ 引擎》§2.3。

<a id="core-4-4"></a>

### 4.4 数据源（Source of Truth）

下表中的路径以当前环境显式指定的值为准，见 §4.6。引擎不得回退读取仓库模板或其他环境的数据，见《C++ 引擎》§2.2。

| 数据 | 唯一运行时来源 |
| --- | --- |
| 玩家状态、收藏和历史 | `DB_PATH` 指向的 SQLite 数据库 |
| 卡片定义 | `DATA_DIR/cards/<series>/cards.json` |
| 卡图 | 相应系列目录中的图片 |
| 启用系列 | `DATA_DIR/config/pool.json` |
| 游戏参数 | `DATA_DIR/config/settings.json` |

- 仅当安装时不存在 `data/`，`install.sh` 才可用仓库 `config/` 模板逐个补齐暂存区缺少的文件，见 §8.4。
- D5 的正式系列、预留号段和启用状态须由用户在首次正式内容准备前确认，分别写入 `tools/card_ranges.json` 与 `config/pool.json` 并复核一致性。阶段一可用隔离样例完成开发和验收，禁止将样例、未填值或空占位当作获批内容安装。
- `update.sh` 禁止改动 `data/` 和运行时配置，禁止在配置无效时自动还原模板。
- 内容发布禁止改动 `/opt/` 下的程序及服务单元。
- 管理员修改配置必须按 §6.7 发布，禁止依赖仓库中的配置变更自动生效。
- SQLite 中的历史快照只记录抽卡时的事实，禁止用它覆盖当前卡片定义。

<a id="core-4-5"></a>

### 4.5 组件职责（Component Responsibility）

| 组件 | 职责与归属 |
| --- | --- |
| Discord.js | 接收命令、确认交互、展示卡图、控制翻页与权限，见《Discord.js》§1.1 |
| C++ 引擎 | 执行游戏规则、保底、随机抽样、查询与校验，见《C++ 引擎》§1.1 |
| SQLite | 持久化玩家记录、保证事务和唯一性，见《SQL 与数据架构》§2.5、§3.1 |
| JSON 与图片 | 管理员维护静态内容，生成工具保留已发行卡片标识，见《SQL 与数据架构》§7.3 |

**版本管理范围（Version Control Scope）**

- Git 保留 `config/` 中的安装模板、`tools/card_ranges.json` 号段登记、`bot/package-lock.json` 依赖锁文件（Dependency Lockfile）及 `engine/sql/` 迁移历史（Migration History）。详见《Discord.js》§2.2 和《SQL 与数据架构》§4.2、§7.1。
- Git 忽略真实凭据、本机运行数据、依赖安装目录（如 `bot/node_modules/`）与构建产物（Build Artifacts）。仓库只保留不含凭据的 `.env.example` 作为环境变量示例。

<a id="core-4-6"></a>

### 4.6 环境与数据隔离（Environment and Data Isolation）

| 使用场景 | 数据位置与访问边界 |
| --- | --- |
| 本地开发（Development） | 在 Windows 与 WSL2 下手动调试。`local/db/` 存放开发库，`local/data/` 存放卡片和配置，`local/staging/` 用于本地暂存，`local/logs/` 存放日志。不得使用生产数据。 |
| 自动化测试（Automated Testing） | 每个需要文件数据的用例使用独立临时目录，按需准备数据库、配置、卡片及迁移文件。不得读写手动调试副本或生产数据，见 §11.2、§11.5、§11.6 和《C++ 引擎》§12.2。 |
| 生产暂存（Staging） | 按 §6.7 发布前执行 `health` 时，仅将 `DATA_DIR` 指向 `/var/lib/inudoge/staging/data`。`DB_PATH` 和 `MIGRATION_DIR` 保持生产值，以核对已有收藏和历史引用。 |
| 生产运行（Production） | 服务使用 §4.2 的已安装程序与 §4.3 的生产路径。运行内容取自 `/var/lib/inudoge/data`，不读取暂存副本或本机调试数据。 |

<a id="core-5"></a>

## 5 共享约定（Shared Contracts）

本章统一各组件传递的标识符、日期、时间戳和字段名称。

<a id="core-5-1"></a>

### 5.1 Discord 标识符（Snowflake）

- `user_id`、服务器 ID 和应用 ID 必须始终作为十进制字符串处理，禁止转换为 JavaScript `Number`。

> Discord 标识符可能超出 JavaScript 安全整数范围。字符串能保留每一位数字。

<a id="core-5-2"></a>

### 5.2 时间语义（Time Semantics）

游戏日决定是否还有抽卡机会，实际时间戳记录事件发生的时刻。

```text
draw_day = date_UTC(T − h 小时)
```

| 符号 | 含义 |
| --- | --- |
| `T` | 当前 UTC 时刻，抽卡时取获得写事务后的时钟读数 |
| `h` | 重置小时 `daily_reset_utc_hour` |
| `date_UTC` | 取调整后时刻的 UTC 日期 |
| `draw_day` | 当前抽卡所属的游戏日 |

> 将 UTC 时间减去指定小时数，重置时刻就对应调整后的午夜。按调整后的日期分组，无需每天批量清空玩家状态。

| UTC 时刻 | 默认重置小时 | `draw_day` | `next_draw_at` |
| --- | ---: | --- | --- |
| `2026-08-15T08:59:59Z` | 9 | `2026-08-14` | `2026-08-15T09:00:00Z` |
| `2026-08-15T09:00:00Z` | 9 | `2026-08-15` | `2026-08-16T09:00:00Z` |

- 生产默认每天 09:00 UTC 重置，配置范围为 0 至 23，变更见 §6.5。
- `draw_day` 和 `last_draw_day` 必须使用 `YYYY-MM-DD`。
- 事件时间及 `next_draw_at` 必须用 UTC ISO 8601 格式并以 `Z` 结尾，例如 `2026-08-16T02:15:31Z`。
- `next_draw_at` 必须指向下一个重置时刻，禁止返回本地偏移量。
- 时间判断必须集中在引擎 `game_time.cpp`，禁止按本地时区或夏令时（DST）调整游戏日。
- Discord.js 只负责本地化展示，见《Discord.js》§5.1。蒙特利尔等地区的本地重置时间可能随季节变化。

<a id="core-5-3"></a>

### 5.3 跨组件命名（Cross-component Naming）

| 类别 | 共享字段或格式 |
| --- | --- |
| 身份与内容 | `user_id`、`card_id`、`series`、`rarity`、`image_path`、`weight`、`display_name` |
| 游戏状态 | `draw_day`、`last_draw_day`、`next_draw_at`、`total_draws`、`non_ur_streak` |
| 概率字段 | `ur_rate_bp`、`next_ur_rate_bp`、`current_ur_rate_bp` |
| 概率设置 | `rarity_rates_bp`、`ur_pity.start_after_misses`、`ur_pity.increase_per_miss_bp`、`ur_pity.max_rate_bp` |
| 背包 | `page`、`page_size`、`sort`、`order` |
| 事件 | `created_at`、`updated_at`、`first_obtained_at`、`drawn_at`、`applied_at` |
| 协议 | `action`、`ok`、`error_code`、`protocol_version` |
| 标识符 | `card_id` 为无前导零的正十进制字符串，`series` 匹配 `^[a-z0-9_-]{1,32}$` |
| 稀有度与概率 | `N`、`R`、`SR`、`SSR`、`UR`，概率字段为 0 至 10000 的整数万分比 |

- 跨组件传输和持久化字段必须用 `snake_case`，环境变量必须用 `UPPER_SNAKE_CASE`。
- JSON 必须使用 UTF-8 编码，内部局部变量的风格禁止改变协议、表结构或 JSON 中的名称。
- 卡片对象的 `id` 对应数据库的 `card_id`，禁止与历史事件的 `id` 混用，见《SQL 与数据架构》§6.1。
- 协议版本和兼容规则见《C++ 引擎》§3.6。

<a id="core-5-4"></a>

### 5.4 术语表（Glossary）

| 术语 | 本项目中的含义 |
| --- | --- |
| 游戏日（game day） | 两次相邻重置之间的一段时间，以 `draw_day` 标记 |
| 稀有度（rarity） | 第一阶段确定的卡片等级 |
| 保底（pity） | 根据连续未获得 UR 的抽数提高下一抽概率的机制 |
| 权重（weight） | 同档候选卡之间的相对抽取比例 |
| 系列（series） | 共同发布、下架和返场的一组卡片 |
| 启用卡池（active pool） | 当前可被抽到的全部卡片 |
| 背包（inventory） | 玩家已获得的不同卡片集合 |
| 抽卡历史（draw history） | 每次成功抽卡的事件记录，包含重复卡 |
| 暂存区（staging） | 管理员构建并验证候选内容的独立目录 |
| 迁移（migration） | 显式执行并记录版本的数据库结构升级 |
| 健康检查（health check） | 检查运行依赖、写权限与卡片引用，不提交玩家数据变更 |
| 回滚（rollback） | 在部署失败后恢复上一个可运行版本及其匹配数据 |
| 万分比（basis point，bp） | 每 10000 份中的 1 份，100 bp 显示为 1% |
| 数据库快照（database snapshot） | 某一时点的一致性玩家数据及数据库结构 |
| 内容版本（content version） | 同一次发布的完整 `data/`，包含清单、卡图与配置 |
| 稳定版（stable release） | 达到第 9 章全部验收条件的版本 |

<a id="core-6"></a>

## 6 内容管理（Content Management）

本章说明管理员如何在完整的暂存副本上修改卡片与配置，并在验证通过后整体发布。

<a id="core-6-1"></a>

### 6.1 添加系列（Add a Series）

1. 按 §6.7 第 1 步复制生产内容，只释放运维锁（Operations Lock），在 `staging/data/cards/<series>/` 创建目录并放入图片。
2. 在 `tools/card_ranges.json` 登记预留号段，核对系列标识、号段范围与全局冲突，见《SQL 与数据架构》§6.1、§7.1、§7.2。
3. 在暂存的 `config/pool.json` 加入系列并设为 `active=true`。
4. 继续执行 §6.7 的生成、检查、切换和备份步骤。

- 号段登记不代表系列已发行。新系列首次生成时，生成工具在暂存区的 `cards/issued_series.json` 追加该系列，判定规则见《SQL 与数据架构》§7.3。

<a id="core-6-2"></a>

### 6.2 下架系列（Retire a Series）

- 必须按 §6.7 在暂存的 `config/pool.json` 中仅将目标系列改为 `active=false` 并发布。
- 禁止删除图片、清单、玩家收藏或历史记录。

<a id="core-6-3"></a>

### 6.3 系列返场（Return a Series）

- 必须按 §6.7 在暂存的 `config/pool.json` 中将该系列改回 `active=true` 并发布。
- 必须沿用已发行的编号与图片映射。

<a id="core-6-4"></a>

### 6.4 修改权重（Change Weight）

- 管理员必须按 §6.7 在暂存的 `cards.json` 修改目标卡的 `weight`，例如改为 `2`，范围见 §3.3。
- 必须重新运行生成工具，并在卡池校验通过后发布。

<a id="core-6-5"></a>

### 6.5 修改游戏设置（Change Game Settings）

- 必须按 §6.7 修改暂存的 `config/settings.json`，完成校验、切换与备份。
- 修改 `daily_reset_utc_hour` 必须提前公告，并在维护窗口内操作。

> 重置时刻改变后，同一时刻可能对应不同的 `draw_day`。玩家在切换当天可能多抽或少抽一次。设置变更不涉及玩家表结构，无需数据库迁移。

<a id="core-6-6"></a>

### 6.6 已发行卡片生命周期（Published Card Lifecycle）

- 已发行卡片的编号、系列与图片文件名必须保持稳定，禁止删除定义、复用编号或自动匹配改名文件。
- 已发行卡片原则上应当保持原稀有度，历史收藏必须始终能解析图片和元数据。
- 例如将 `[SR]tohru.jpg` 改为 `[SR]Tohru.jpg` 会使旧文件消失，生成工具必须以 `PUBLISHED_CARD_MISSING` 失败。
- 生成工具必须保留已有 `id`、`weight` 和可选 `display_name`，只给新增卡分配编号，完整规则见《SQL 与数据架构》§7.3、§8.3。
- 生成工具只保护输入清单中的映射。发布流程在 §6.7 第 4 步独立只读比较生产与候选两份完整内容，包括下架、移出卡池的系列和仅修改配置的发布。两侧须分别核对《SQL 与数据架构》§7.3 的发号记录（Issued Series Record）与清单一致性，禁止套用首次安装例外。
- 每个原系列须保留。每个原 `id` 必须仍唯一对应相同的 `series`、原始 `image_path` 和 `rarity`，按原值精确比较。允许新增合法卡片和调整 `weight`、`display_name`。删除旧卡、交换编号、替换原文件名或无法可靠比较时必须中止，报告涉及的系列和编号。`health.card_refs` 只验证编号可解析，不能代替此比较。

<a id="core-6-7"></a>

### 6.7 内容准备与发布（Content Provisioning）

以下目录操作以 `/var/lib/inudoge/` 为工作目录。`lock.sh` 管理两把锁，`engine.sh` 负责调用和校验 `health`，内容备份复用外层已持有的运维锁（Operations Lock）。

- 同一发布会话在第 1 步前用独立文件描述符执行非阻塞 `flock` 取得发布准备锁（Publication Lock），持续持有至成功、取消或失败处理结束。取锁失败时拒绝第二次发布，禁止触碰原候选和 `data.base`。退出或失锁的旧会话禁止继续切换。新会话遇到遗留副本时须先由管理员核实、另存或明确废弃，禁止自动覆盖。
- 运维锁（Operations Lock）按 §8.9 在第 1 步短暂持有，第 2、3 步释放，第 4 步重新取得并持有至第 8 步或失败处理结束。固定先取发布准备锁（Publication Lock）再取运维锁（Operations Lock），逆序释放。备份与恢复只取后者。

1. 取得运维锁（Operations Lock），确认 `staging/` 与 `data/` 在同一文件系统。执行 `cp -a data staging/data` 完整复制生产内容。复制成功后按本节方法计算生产 `data/` 的内容指纹（Content Fingerprint），写入 `staging/data.base`，再释放运维锁（Operations Lock）。
2. 只在 `staging/data/` 内准备变更。新增或更新图片，按需编辑 `weight`、`display_name`、`config/pool.json` 或 `config/settings.json`。
3. 从仓库根目录对每个改动系列运行下方生成命令。全局编号检查必须读取 `staging/data/cards/` 下的所有系列。仅调整配置时跳过生成，保留完整检查，见《SQL 与数据架构》§8.1、§8.5。
4. 停止编辑，确保候选在预检至切换期间不再变化。重新获取运维锁（Operations Lock），先重新计算生产 `data/` 的内容指纹并与 `staging/data.base` 比较，不一致或 `data.base` 缺失、格式非法时中止发布并提示从第 1 步重做。按 §6.6 核对两份内容的已发行身份，再核对暂存权限，以 `inudoge` 身份执行 `health`。`DATA_DIR` 指向 `/var/lib/inudoge/staging/data`，`DB_PATH` 指向生产库，`MIGRATION_DIR` 保持生产值。包括 `card_refs` 和 `active_pool` 在内的全部检查都必须通过。
5. 先按 §8.3 阻止未验证内容被启动，再停止 `inudoge.service` 并确认停止，删除旧的 `data.prev`，依次执行 `mv data data.prev` 和 `mv staging/data data`。
6. 保持停服，将 `DATA_DIR` 切回生产路径，以运行账户执行完整 `health`。全部通过后按 §8.9 从新 `data/` 生成内容归档和 `.sha256`，核对可读性、完整性及校验和（Checksum）。验证成功并将该对文件确认为最新可恢复版本，才到达内容提交点（Commit Point）。
7. 仅在第 6 步提交后启动服务，确认运行状态并执行最终 `health`。在此之前禁止玩家操作，包括手动启动或重启后自动开放。
8. 最终检查通过后记录成功，按 §8.9 保留已验证版本，释放两把锁。任一步失败均按下述边界处理，禁止继续成功分支。

**失败与中断（Failure and Interruption）**

- 停服前失败时保留原生产目录与运行状态。停服后、内容提交点（Commit Point）前失败，包括检查、归档或校验失败，确认停服后按实际移动进度撤回。已完整切换时先执行 `mv data staging/data.failed`，再执行 `mv data.prev data`。隔离本次未提交归档，在恢复的内容上执行 `health`，通过后才可启动并执行最终检查。
- 内容提交点（Commit Point）后即使启动或最终检查失败，也必须停服、保留新内容及已验证归档，禁止自动换回旧目录或还原旧数据库。修复后核对完整映射和引用，`health` 通过再启动并复查。后续内容修正仍须遵守 §6.6。
- 中断后先核实实际切换进度、归档提交状态及是否可能已开放玩家操作。状态不明时保持停服并保留现场，禁止猜测撤回。按 §7.2 通知失败及实际撤回结果，处理完毕后释放持有的锁。

```bash
python3 tools/build_cards_json.py /var/lib/inudoge/staging/data/cards/dragonmaid
```

**内容指纹（Content Fingerprint）**

内容指纹由 `common.sh` 的共享函数计算：以 `data/` 为起点，对其中全部普通文件按相对路径在 `LC_ALL=C` 下排序，逐个计算 SHA-256，得到 `sha256sum` 格式的「摘要和相对路径」清单，再对整份清单计算 SHA-256，写作 64 个小写十六进制字符。`data.base` 只保存这一个值。

```bash
content_fingerprint() {
  test -z "$(cd "$1" && find . ! -type f ! -type d -print -quit)" || return 1
  (cd "$1" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum) |
    sha256sum | cut -d ' ' -f 1
}
```

- `data/` 中出现符号链接或其他非普通、非目录的条目，或任一文件读取失败时，计算必须失败，发布在当前步骤中止。调用方必须启用 `set -o pipefail`，禁止把部分清单的摘要当作指纹。
- 指纹只用于核对发布起点，禁止替代 §8.9 内容版本的 `.sha256` 校验文件，也禁止写入 `data/` 或备份目录。

**切换保护（Switch Safeguards）**

- 确认尚未到达内容提交点（Commit Point）且切换中断时必须依据本次实际完成的移动操作撤回。若仅移出了旧目录，必须直接将本次 `data.prev` 放回，禁止把未完成的候选版本当作生产内容。
- 故障现场目录已有内容时必须先另存该现场，禁止将本次失败目录嵌套移入同名目录。
- 撤回后检查仍失败时必须保持停服并报告失败，禁止跳过检查启动。

> 管理员手动修改内容可能耗时很长，期间不应阻塞备份，因此第 2、3 步仅持发布准备锁（Publication Lock）。`staging/data.base` 记录暂存副本起点的内容指纹。重新持锁后复算生产内容的指纹，可以发现这段时间里的内容恢复或意外改动，防止本次发布覆盖它们。恢复出与起点完全相同的内容时指纹不变，此时暂存副本的起点仍与生产一致，可以继续发布。

> 停服并确保没有读取方后，在同一文件系统内用两次重命名（rename）即可让卡片和配置作为一个整体切换，撤回时反向移动即可。每次重命名单独具有原子性，两次操作之间仍有短暂空档，读取方必须避开这个时段。

<a id="core-6-8"></a>

### 6.8 修改展示名（Change Display Name）

1. 按 §6.7 第 1 步准备完整副本，在 staging/data/cards/<series>/cards.json 为目标卡设置 display_name。
2. 重新运行该系列的生成工具，确认编号、权重和展示名均已保留，禁止通过重命名图片修改展示名。
3. 继续按 §6.7 检查、发布并备份。展示优先级见《Discord.js》§6.1。

<a id="core-7"></a>

## 7 日志与可观测性（Logging and Observability）

本章规定请求日志、凭据隔离和异常通知的范围，帮助管理员定位故障并确认恢复。

<a id="core-7-1"></a>

### 7.1 日志字段与保留（Log Fields and Retention）

| 范围 | 记录内容 |
| --- | --- |
| 每次请求 | 时间戳、`action`、处理结果、执行耗时、有错误时的 `error_code` |
| 抽卡可选字段 | `user_id`、`card_id`、`rarity`、`is_new` |
| 禁止记录 | `DISCORD_TOKEN`、`ADMIN_WEBHOOK_URL`、完整环境文件、密钥及其他凭据 |

- 生产环境应当优先使用 `systemd journal` 收集服务的标准输出和标准错误，查询见 §8.7。
- 必须限制日志占用，若额外保留 `LOG_DIR/bot.log` 或 `LOG_DIR/engine.log`，必须配置 `logrotate`。

> Raspberry Pi 长期运行时，重复保存且不轮转的日志可能耗尽数据库所需的磁盘空间。

<a id="core-7-2"></a>

### 7.2 运维通知（Operational Notifications）

**通知通道与凭据**

- 管理员必须将 Discord 管理频道的 webhook 地址单独保存在 `/etc/inudoge-admin.env`，变量名为 `ADMIN_WEBHOOK_URL`，权限见 §8.2。
- 禁止将该变量写入 `/etc/inudoge.env`、仓库、日志或传给 Bot 和引擎。
- `deploy/notify.sh <标题> <内容>` 必须以 `root` 身份运行，读取独立环境文件，由 `curl` 发送至管理频道。
- 标题和正文禁止包含凭据、环境文件内容或未脱敏的命令输出。
- 通知脚本必须检查网络和 HTTP 结果，使用 [Discord webhook 的发送确认](https://docs.discord.com/developers/resources/webhook#execute-webhook) 判断请求是否成功。
- 发送失败时必须只向 `journal` 写入脱敏诊断，禁止输出 webhook 地址或改变调用方的结果。
- `notify.sh` 复用 `common.sh` 的通用错误处理。通知凭据仍只由 `notify.sh` 读取。`check.sh` 通过 `lock.sh` 非阻塞取锁，取得锁后通过 `engine.sh` 执行 `health`，按下述状态变化规则调用 `notify.sh`。

**通知来源**

| 事件 | 触发方式 | 通知内容 |
| --- | --- | --- |
| 主服务反复崩溃，进入 `failed` | `inudoge.service` 的 `OnFailure=` | 失败单元与状态 |
| 数据库备份任务失败 | `inudoge-backup.service` 的 `OnFailure=` | 失败单元与备份异常 |
| 每小时检查出现异常或恢复 | `inudoge-check.timer` → `inudoge-check.service` → `check.sh` | 发生变化的检查项及当前状态 |
| `install.sh`、`update.sh` 或内容发布失败 | 失败处理路径调用 `notify.sh` | 操作、失败阶段及脱敏摘要 |
| 程序或内容回滚 | 回滚处理路径调用 `notify.sh` | 回滚对象、结果和当前服务状态 |

**每小时检查**

| 检查项 | 判定方法 |
| --- | --- |
| 引擎健康状态 | 以 `inudoge` 身份执行生产 `health`，进程异常、响应无效或检查未通过均为异常 |
| 剩余磁盘空间 | 检查 `/var/lib/inudoge` 所在文件系统，可用比例低于 10% 或可用空间低于 1 GiB 时告警，任一条件成立即可 |
| 数据库备份时效 | 最近成功的数据库备份距检查时刻超过 36 小时即告警，禁止用内容版本的时间代替 |

1. `check.sh` 运行时必须先用 `flock -n` 尝试获取 `/run/lock/inudoge.lock`。获取失败时必须跳过本轮，禁止更新 `monitor/` 中的状态，也禁止发送通知，只向 `journal` 写入一条「跳过」记录。
2. 取得锁后，`check.sh` 必须逐项读取状态并与 `/var/lib/inudoge/monitor/` 中保存的上次结果比较。首次运行、还没有历史状态时，各检查项的上次状态必须按「正常」处理。
3. 仅在某项由正常变为异常或由异常恢复正常时发送对应通知，持续处于同一状态时禁止每小时重复发送。
4. 必须以 `root` 身份持久化各项状态，使服务重启后仍可比较。

> 按检查项分别记录状态，可以在磁盘空间仍不足时报告新的备份故障，也能单独报告已经恢复的检查项。

<a id="core-8"></a>

## 8 部署（Deployment）

本章规定 Raspberry Pi 上的账户权限、服务管理、程序切换以及数据库和内容的恢复顺序。

<a id="core-8-1"></a>

### 8.1 管理员与运行用户（Administrator and Runtime User）

- 管理员（administrator）是负责安装、发布和运维的人类账户，必须通过 `sudo` 执行需要 `root` 权限的操作。
- Bot 和引擎必须使用专用运行账户 `inudoge`，禁止以 `root` 身份运行。
- 运行账户禁止拥有 `sudo` 权限、特权终端或程序与内容的所有权。
- 管理员必须负责权限管理，禁止使用任何用户均可写的生产目录。
- 所有以 `root` 运行的脚本只要需要通过 SQLite 打开数据库，就必须先切换到 `inudoge` 身份，见 §8.9。
- 除 §8.9 的备份和完整性检查外，仅允许安装核实三张业务表是否为空、更新核实迁移记录数。以运行账户用 `mode=ro` 打开既有库，只取汇总结果，禁止读取玩家明细或修改数据，见《SQL 与数据架构》§4.5。

<a id="core-8-2"></a>

### 8.2 文件权限（File Permissions）

除绝对路径外，表中的状态目录均相对于 `/var/lib/inudoge/`。

| 目录或文件 | 所有者及权限 | `inudoge` 权限 |
| --- | --- | --- |
| `/opt/inudoge/` 下的 `bot/`、`bin/`、`sql/`、`systemd/` | `root:root` | 读取，按需执行，禁止改写 |
| `/opt/inudoge/deploy/` 下的 `backup.sh`、`notify.sh`、`check.sh` | `root:root`，仅供特权运维任务执行 | 禁止改写或以特权执行 |
| `/opt/inudoge/deploy/lib/` 及所含共享脚本（Shared Scripts） | `root:root`，与调用脚本配套安装 | 禁止改写或替换 |
| `/etc/systemd/system/` 下的主服务、备份服务与计时器、`inudoge-notify@.service`、`inudoge-check.service`、`inudoge-check.timer` | `root:root` | 禁止改写 |
| `/var/lib/inudoge/`、`data/`、`staging/` | 管理员 | 读取和遍历，禁止替换子目录 |
| `data/config/`、`data/cards/` 和 `staging/data/` 的内容 | 管理员 | 文件只读，目录可遍历，禁止改写 |
| `staging/restore-<id>/` | 特权恢复流程独占，切入前按生产内容权限核对其 `data/` | 禁止写入和替换 |
| `db/` 和 `inudoge.db` | `inudoge:inudoge` | 读写，可创建和修改 `-wal`、`-shm` |
| `logs/` | `inudoge:inudoge` | 读写 |
| `backups/` | `root:root`，模式 `0700`，归档归 `root` 所有 | 禁止访问或修改 |
| `monitor/` | `root:root`，仅运维检查任务写入 | 禁止修改检查状态 |
| `/etc/inudoge.env` | `root:root`，模式 `0600` | 由主服务管理器注入，禁止直接读取 |
| `/etc/inudoge-admin.env` | `root:root`，模式 `0600` | 禁止读取或注入 |

> SQLite 的[预写日志（WAL）](https://sqlite.org/wal.html)要求进程能在数据库目录创建辅助文件。如果数据库与 `config/` 共用可写父目录，运行用户即使不能修改配置文件，也能重命名并替换整个配置目录。因此数据库必须独占可写目录。

<a id="core-8-3"></a>

### 8.3 服务单元（systemd Units）

六个单元文件必须按 §4.2 随程序安装。每次复制到 `/etc/systemd/system/` 后必须执行 `sudo systemctl daemon-reload`。单元的启动频率限制和失败通知见 [systemd 单元配置](https://man7.org/linux/man-pages/man5/systemd.unit.5.html)。

**主服务 `inudoge.service`**

首次准备或切换生产内容前须阻止主服务提前启动，限制须在意外重启后仍有效。仅在 §6.7 或 §8.4 规定的检查和归档验证完成后，或提交前撤回且已验证原内容后，才可解除限制。不得仅凭进程持锁判断内容已提交。

```ini
[Unit]
Description=inudoge Discord Gacha Bot
StartLimitIntervalSec=300
StartLimitBurst=5
OnFailure=inudoge-notify@%n.service
After=network-online.target
Wants=network-online.target
After=time-sync.target
Wants=time-sync.target

[Service]
Type=simple
User=inudoge
Group=inudoge
WorkingDirectory=/opt/inudoge/bot
EnvironmentFile=/etc/inudoge.env
ExecStart=/usr/bin/node /opt/inudoge/bot/index.js
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=/var/lib/inudoge/db /var/lib/inudoge/logs
PrivateTmp=yes
ProtectHome=yes

[Install]
WantedBy=multi-user.target
```

> 目标 Pi 没有可靠的实时时钟（RTC），断电后时间可能偏移，进而算错 `draw_day`。配合 `systemd-timesyncd` 启用[时间同步等待服务](https://man7.org/linux/man-pages/man8/systemd-time-wait-sync.service.8.html)，让启动顺序真正等待网络校时。系统目录只读，持久化写入仅开放数据库和日志目录。

**备份服务 `inudoge-backup.service`**

```ini
[Unit]
Description=inudoge database backup
OnFailure=inudoge-notify@%n.service

[Service]
Type=oneshot
ExecStart=/opt/inudoge/deploy/backup.sh
```

**每日备份 `inudoge-backup.timer`**

```ini
[Unit]
Description=Daily inudoge database backup

[Timer]
OnCalendar=daily
Persistent=true
Unit=inudoge-backup.service

[Install]
WantedBy=timers.target
```

**通知模板 `inudoge-notify@.service`**

```ini
[Unit]
Description=Notify administrators of failure in %i

[Service]
Type=oneshot
ExecStart=/opt/inudoge/deploy/notify.sh "Service failed" "%i"
```

**检查服务 `inudoge-check.service`**

```ini
[Unit]
Description=Check inudoge health, disk space and backup age

[Service]
Type=oneshot
ExecStart=/opt/inudoge/deploy/check.sh
```

**每小时检查 `inudoge-check.timer`**

```ini
[Unit]
Description=Hourly inudoge checks

[Timer]
OnCalendar=hourly
Unit=inudoge-check.service

[Install]
WantedBy=timers.target
```

- `inudoge-backup.service` 必须以 `root` 运行，禁止设置 `User=`。数据库快照必须按 §8.9 切换账户。
- 通知和检查服务必须以 `root` 运行，只有 `notify.sh` 读取运维通知凭据，`check.sh` 调用引擎时必须切换账户。
- `check.sh` 必须按 §7.2 先用 `flock -n` 尝试取锁，取锁失败时跳过本轮，取得锁后再判断状态变化，禁止对持续异常另行触发重复通知。
- 备份和检查的[计时器（timer）](https://man7.org/linux/man-pages/man5/systemd.timer.5.html)必须分别启用，禁止将定时任务放入 Bot 进程。

<a id="core-8-4"></a>

### 8.4 安装程序（install.sh）

**程序组装与检查约定**

- 必须将构建产物装入 `bin/inudoge-engine`，将仓库 `bot/`、`engine/sql/`、`deploy/systemd/` 分别装入版本目录的 `bot/`、`sql/`、`systemd/`。
- 将 `backup.sh`、`notify.sh`、`check.sh` 装入该版本的 `deploy/`，将配套的 `deploy/lib/common.sh`、`engine.sh`、`lock.sh` 装入同一版本的 `deploy/lib/`，按 §8.2 设置权限。
- 已安装脚本必须按自身所在目录定位 `lib/`。切换后实际路径为 `/opt/inudoge/deploy/lib/`，禁止依赖当前工作目录或从管理员工作副本加载共享函数。
- 必须在对应版本的 `bot/` 执行 `npm ci --omit=dev`，命令注册另按《Discord.js》§2.3 执行。
- 安装与更新脚本必须通过 `sudo -u inudoge /usr/bin/env -i` 显式传入 `DB_PATH`、`MIGRATION_DIR`，执行 `health` 时另传 `DATA_DIR`，调用示例见《C++ 引擎》§2.3。
- 所有运维调用必须检查退出状态、协议、操作名与 `ok=true`，失败时核对 `error_code` 及可用的 `checks`，见《C++ 引擎》§3.5、§4.4、§4.5。
- 最终检查（final health）必须确认 `inudoge.service` 处于运行状态，并以运行账户对生产路径再执行一次完整 `health`。

**共享函数与调用方**

| 文件 | 职责与调用方 |
| --- | --- |
| `common.sh` | 安装、更新和运维脚本共用的路径、权限检查与错误处理，通知边界见 §7.2 |
| `engine.sh` | 安装与更新调用 `migrate` 和 `health`。内容发布、定时检查、回滚及恢复调用 `health`。统一执行上述身份、路径与响应检查 |
| `lock.sh` | 发布准备锁（Publication Lock）独立管理。更新、备份、发布、恢复与定时检查共用的取锁、继承及释放逻辑。各调用方的等待方式见 §6.7、§7.2、§8.9 |

**安装步骤**

1. 检查并安装系统依赖，配置网络校时，执行 `sudo systemctl enable --now systemd-time-wait-sync.service`，确认时间同步。
2. 创建 `inudoge` 用户和 §4.2 的必要目录，包括 `db/`、`logs/`、`staging/`、`backups/db/`、`backups/content/` 和 `monitor/`。由管理员配置 `/etc/inudoge.env` 和 `/etc/inudoge-admin.env`，按 §8.2 设置权限。禁止预先创建空的生产 `data/` 来代替内容准备。
3. 构建 C++ 引擎并运行 §11.6 的全部本地自动化测试，在 `/opt/inudoge/` 按上述约定组装完整程序、运维脚本及配套的 `deploy/lib/`。
4. 从 `/opt/inudoge/systemd/` 安装 §8.3 的六个单元，包括 `inudoge-notify@.service`、`inudoge-check.service`、`inudoge-check.timer`，执行 `sudo systemctl daemon-reload`。
5. 已有数据库时先按 §8.9 做迁移前备份。以 `inudoge` 身份执行 `migrate`，数据库不存在时由该操作建库。
6. 正式内容须先按 §4.4 确认 D5。独占 §6.7 的发布准备锁（Publication Lock），在全新 `staging/data/` 准备完整的 `cards/` 和 `config/`，仅用仓库模板补齐缺失配置。对各系列依次运行卡片生成工具，核对 `cards/issued_series.json` 与全部清单一致，以运行账户对暂存内容和已迁移的数据库执行 `health`，见《SQL 与数据架构》§8.1 和《C++ 引擎》§2.3。
7. 暂存检查全部通过后，在 `STATE_DIR` 执行 `mv staging/data data`，设置权限并对生产内容执行 `health`。
8. 在 `/opt/inudoge/bot/` 执行 `npm run deploy-commands`。
9. 新建内容时，在开放玩家操作前按 §8.9 生成并验证首个内容版本及校验文件，成功后释放发布准备锁（Publication Lock）。重装保留既有内容及归档，禁止将未完成的首次安装当作已验证的重装跳过检查。
10. 启用并启动 `inudoge-backup.timer` 与 `inudoge-check.timer`，再启用并启动 `inudoge.service`，完成最终检查。新安装按 §8.9 生成并验证第一份数据库备份。

- 安装前已存在 `data/` 时必须跳过第 6、7 步，禁止覆盖内容、修改配置或补入模板。
- **首次安装中断（Interrupted Initial Installation）**　只有管理员依据本次安装记录及现存内容、归档和玩家数据确认从未成功发行、尚未建立生产内容且没有须保护的身份，才可在持有发布准备锁（Publication Lock）时整体废弃本次失败的暂存副本，从原始素材重新执行第 6 步。不得仅凭目录缺失作此判断，不得单删或手改记录和清单。生成工具仍须按《SQL 与数据架构》§7.3 报错并停止，不能自动重置。
- 若第 7 步已经移入生产目录，须保留现场，核实原映射、重新检查并完成首份归档验证后才可开放。已发行或历史不明时禁止重新编号，按 §8.9 核实并恢复，缺少可靠依据时停服待核。异常结束时释放持有的锁。
- 必须以实际运行账户验证程序可执行、数据库目录可写、配置和卡图可读且不可改写。
- 任一步骤失败时必须中止并按 §7.2 通知，禁止将安装标为成功。
- 启动后最终检查失败时必须停服。

<a id="core-8-5"></a>

### 8.5 启停服务（start.sh / stop.sh）

两个脚本分别执行以下命令。

```bash
sudo systemctl start inudoge.service
```

```bash
sudo systemctl stop inudoge.service
```

<a id="core-8-6"></a>

### 8.6 更新程序（update.sh）

更新前必须记录已部署版本和拉取前的 Git 提交号。程序更新禁止改动 `data/`。以下步骤必须按顺序执行。

安装与更新在使用工作副本和候选目录前先独占组装锁，持有至流程结束。第 4 步运维锁顺序不变。第 5 步停服前创建持久标记 `STATE_DIR/update-in-progress`，运行账户只读。新旧 Bot 按《Discord.js》§5.1 拒绝抽卡，确认停服后才可备份。仅当最终检查及完成记录写入均成功后才解除限制，解除后禁止自动回退到本次快照。

1. 在管理员工作副本执行 `git pull`。
2. 构建 C++ 引擎，运行 §11.6 的全部本地自动化测试。
3. 删除残留的 `/opt/inudoge.new`。按 §8.4 在该目录组装 `bin/`、`bot/`、`sql/`、`systemd/` 和配套运维脚本（含 `deploy/lib/`），在候选 `bot/` 执行 `npm ci --omit=dev` 并设置权限。
4. 获取 §8.9 的排他锁，持续持有到更新完成或回滚结束。
5. 停止 `inudoge.service` 并确认停止。
6. 执行更新前数据库备份，核对校验和，将本次备份路径与版本记录关联，作为 §8.8 的恢复依据。
7. 删除旧的 `/opt/inudoge.prev`，依次执行 `mv /opt/inudoge /opt/inudoge.prev` 和 `mv /opt/inudoge.new /opt/inudoge`。运维脚本及其 `deploy/lib/` 随整个版本目录一同切换。
8. 从 `/opt/inudoge/systemd/` 重新安装全部单元文件，执行 `sudo systemctl daemon-reload`。
9. 以 `inudoge` 身份执行 `migrate`，记录是否有迁移提交。第 6 步的更新前备份同时作为迁移前备份。
10. 对生产路径执行启动前 `health`。
11. 在 `/opt/inudoge/bot/` 执行 `npm run deploy-commands`。
12. 启动 `inudoge.service`。
13. 执行最终检查，成功后释放锁。

- 第 1 至 3 步失败时必须让旧版本继续运行并通知管理员。
- 获取锁失败时必须报告失败，禁止无锁切换或回滚。
- 第 4 步取得锁后任一步骤失败，必须按 §8.8 回滚并按 §7.2 发送失败及回滚通知。
- 注册凭据必须只提供给需要它的 Bot 和命令注册进程，禁止传给引擎。

<a id="core-8-7"></a>

### 8.7 查询日志（logs.sh）

`logs.sh` 持续跟踪服务日志。启动异常时应当先检查状态及最近 100 条日志。

```bash
journalctl -u inudoge.service -f
```

```bash
systemctl status inudoge.service
journalctl -u inudoge.service -n 100 --no-pager
```

<a id="core-8-8"></a>

### 8.8 回滚策略（Rollback）

1. 在本次更新的锁内先停服并确认，再发送失败通知，核对版本、已完成的切换步骤和迁移提交情况。保留 §8.6 的抽卡限制，直至旧服务最终检查、所需的计时器恢复及结果记录全部成功。状态不明时保持限制，停服待核。
2. 已完成程序切换时，执行 `mv /opt/inudoge /opt/inudoge.failed`，再执行 `mv /opt/inudoge.prev /opt/inudoge`。已有故障现场必须先另存，禁止现场重新编译。恢复后的运维脚本必须加载一同恢复的 `deploy/lib/`，不得混用失败版本的共享函数。
3. 从恢复后的 `/opt/inudoge/systemd/` 重新安装所有单元并执行 `sudo systemctl daemon-reload`。
4. 只要有新迁移提交，包括仅部分迁移成功，必须用 §8.6 第 6 步的数据库备份执行 §8.9 恢复流程。保持停服，完成恢复步骤 1 至 6 后进入下一步。确认没有迁移提交时保持数据库不变。
5. 使用恢复后的 Bot 执行 `npm run deploy-commands`。无论失败发生在注册命令之前还是之后，都必须执行。
6. 执行 `health` → 启动服务 → 最终检查。若执行过数据库恢复，本步同时完成 §8.9 恢复步骤 7，随后按恢复步骤 8 恢复计时器。发送回滚结果并释放锁。

- 若第 2 步所需的程序切换只完成一部分，必须仅反向执行本次已完成的移动。当前版本尚未移出时禁止用更早的 `.prev` 覆盖它。
- 迁移提交状态不明或恢复检查失败时必须保持停服并报告，禁止直接启动旧版。
- 禁止执行自动降级迁移，见《SQL 与数据架构》§4.4、§4.5。

> 迁移按版本独立提交。即使最后一次迁移失败，前面已提交的结构仍可能与旧程序不兼容。恢复更新前快照并重新注册匹配版本的命令，才能使程序、数据库和 Discord 命令一致。

<a id="core-8-9"></a>

### 8.9 备份与恢复（Backup and Restore）

**互斥与身份**

`lock.sh` 按调用方式区分外层取锁、嵌套复用、定时备份限时等待和定时检查立即返回。发布的两段持锁范围见 §6.7，定时检查跳过时的行为见 §7.2。

- `backup.sh`、`update.sh`、内容发布和恢复必须通过 `flock` 对 `/run/lock/inudoge.lock` 取得同一把排他锁。释放时点为当前操作及其失败处理全部结束后，内容发布的分段持锁范围见 §6.7。
- 外层脚本必须用 `exec 9>/run/lock/inudoge.lock` 和 `flock 9` 获取锁，并导出 `INUDOGE_LOCK_HELD=1`。
- `backup.sh` 和恢复流程检测到 `INUDOGE_LOCK_HELD=1` 时，必须跳过加锁，沿用外层已持有的锁，禁止自行释放。其他情况一律自行加锁，禁止在没有持锁的情况下切换或恢复。
- `inudoge-backup.timer` 触发的 `backup.sh` 必须用 `flock -w 3600` 等待锁。超时必须以失败退出，由 `inudoge-backup.service` 的 `OnFailure=` 发送通知。
- 定时检查必须按 §7.2 用 `flock -n` 尝试取锁，取锁失败时跳过本轮。
- `inudoge-backup.service` 必须由 `root` 调度，`backups/` 必须归 `root:root` 所有，权限为 `0700`。
- 所有以 `root` 运行的脚本必须以 `inudoge` 身份打开 SQLite 数据库，包括源库、待验证的快照和恢复后的数据库。

> [`flock`](https://man7.org/linux/man-pages/man1/flock.1.html) 不会自动检测死锁。嵌套调用共用已持有的锁，既能防止并发切换，也能避免进程等待自己。若 `root` 直接打开 WAL 数据库，可能创建归 `root` 所有的 `-wal`、`-shm`，导致 Bot 无法继续写库。

**备份对象和保留规则**

下表路径相对于 `STATE_DIR`。每份文件必须附带同名的 `.sha256` 校验文件，校验记录使用归档的文件名，便于移至其他目录复核。

| 对象 | 生成时机 | 文件 | 必须保留 |
| --- | --- | --- | --- |
| 数据库快照 | `inudoge-backup.timer` 每日执行。每次程序更新前执行一次，同时作为迁移前备份。`install.sh` 遇到已有数据库时在迁移前执行一次。新安装完成后生成第一份 | `backups/db/inudoge-db-<UTC时间戳>.sqlite.gz` | 最近 7 份日备份和 4 份周备份 |
| 内容版本 | 首次安装 §8.4 第 9 步、发布 §6.7 第 6 步，均在开放玩家操作前 | `backups/content/inudoge-content-<UTC时间戳>.tar.gz` | 最近 3 个版本 |

- 周备份指每个 ISO 周中最早的一份日备份。
- 仅在定时日备份中选择七份日备份和四份周备份，安装、手动和更新快照不得挤占这些名额。
- 同一次更新只生成一份数据库备份，它同时作为迁移前备份和本次回滚的恢复依据，禁止覆盖或提前清理。
- 新归档及其校验和验证成功后才能按保留规则清理，必须同时保留对应的校验文件。

> 已发行卡片只增不减，编号永不复用。因此在卡片映射上，任一数据库快照都能安全配合最新的完整内容版本使用。反过来，较新的数据库可能引用较早内容中没有的卡片。此规则只保证卡片映射，数据库结构仍须与运行程序兼容。

**数据库快照**

1. 持锁确认生产库存在且运行账户可访问。以 `inudoge` 身份在 `/var/lib/inudoge/db/` 创建本次专用临时文件。
2. 以 `inudoge` 身份用 SQLite `.backup` 或 [Backup API](https://www.sqlite.org/backup.html) 生成一致性快照，禁止直接复制正在运行的主库文件。
3. 以 `inudoge` 身份验证快照可打开、内容可读，关闭连接后由 `root` 将临时文件移入 `backups/db/` 并改为 `root:root` 所有。
4. 由 `root` 按上表压缩命名并生成 SHA-256 校验文件，确认压缩包和校验和有效。

下例仅展示持锁后的快照创建和验证。`snapshot` 必须指向本次新建的临时文件，检查结果必须为 `ok` 才能移交给 `root`。

```bash
set -eu
db=/var/lib/inudoge/db/inudoge.db
test -f "$db"
snapshot=$(runuser -u inudoge -- mktemp /var/lib/inudoge/db/snapshot.XXXXXXXX)
runuser -u inudoge -- sqlite3 -bail "file:$db?mode=rw" ".backup '$snapshot'"
test "$(runuser -u inudoge -- sqlite3 -bail "$snapshot" 'PRAGMA quick_check;')" = ok
```

> 已提交的记录可能仍在 WAL 中。SQLite 的一致性备份会生成可独立恢复的数据库快照，禁止将生产库的旧辅助文件附加到快照中。

**内容版本**

- 必须从 `STATE_DIR` 打包整个 `data/`，包含全部已启用、下架或移出卡池的系列清单和图片，以及 `config/` 下的全部配置。
- 必须验证归档可读取且包含上述内容，生成并复核 `.sha256`。禁止把暂存内容或 `data.prev/` 当作最新成功版本。
- 已发行清单丢失时禁止仅凭图片重新分配编号，原因见《SQL 与数据架构》§7.3。
- 发号记录 `cards/issued_series.json` 随整个 `data/` 打包和恢复，禁止单独重建、手动补写或从其他来源合并。
- 归档和校验文件须成对验证后才可标为已提交，未提交或状态不明的文件不得参与恢复选择、异机复制或旧版本清理。已提交后即使服务启动失败也须保留该版本，见 §6.7。

**手动异机备份**

1. 定期将独立 USB 盘挂载到专用挂载点，核对设备标识，确认与系统盘不同。挂载检查失败时必须停止。
2. 选择最新的已验证数据库备份和最新的已验证内容版本，将两份文件及各自的 `.sha256` 复制到 USB 盘。
3. 在目标盘上分别核对校验和，通过后同步写入、卸载 USB 盘并与生产设备分开保管。
4. 定期从该盘取回文件，在隔离环境完成恢复演练。

下例以 `root` 执行文件复制，两个示例文件名必须分别替换为对应类别的最新有效文件。

```bash
set -eu
cd /var/lib/inudoge/backups
usb=/mnt/inudoge-usb
mountpoint -q "$usb"
db=inudoge-db-20261217T090000Z.sqlite.gz
content=inudoge-content-20261216T183000Z.tar.gz
cp "db/$db" "db/$db.sha256" "$usb/"
cp "content/$content" "content/$content.sha256" "$usb/"
(cd "$usb" && sha256sum -c "$db.sha256" && sha256sum -c "$content.sha256")
sync
umount "$usb"
```

**恢复流程**

**恢复会丢失所选数据库备份之后的所有抽卡记录。** 管理员必须先核对快照时间、程序兼容性和预计丢失的时间范围。

1. 获取运维锁，停止 `inudoge.service`，暂停 `inudoge-backup.timer` 与 `inudoge-check.timer`，确认没有仍在访问数据库或内容目录的任务。
2. 选定一份数据库备份并验证 `.sha256`，校验不通过时必须停止。程序回滚时必须选择 §8.6 第 6 步的备份。
3. 生产 `data/` 完好时保持不动。损坏或丢失时，校验最新已提交内容版本的 `.sha256`，在同一文件系统新建本次独占的空目录 `staging/restore-<id>/`，解包为其下的 `data/`，核对完整内容、发号记录（Issued Series Record）及权限。先将损坏的生产目录另存到独立现场，再将 `staging/restore-<id>/data` 移为 `data`。原目录缺失时只执行后一次移动。失败时保留现场并停服，禁止混入、覆盖、移动或清理发布用的 `staging/data/`、`staging/data.base` 和 `staging/data.failed/`。
4. 将现有 `db/inudoge.db` 及存在的 `db/inudoge.db-wal`、`db/inudoge.db-shm` 一起移入独立的故障现场目录，禁止让旧辅助文件与恢复的数据库混用。
5. 由 `root` 打开已校验的压缩文件作为标准输入，以 `inudoge` 身份解压到 `db/` 的临时文件，成功后放入 `DB_PATH`。按 §8.2 恢复数据库、内容及目录权限。
6. 以 `inudoge` 身份执行 `PRAGMA quick_check;`，结果必须为 `ok`，否则禁止启动。
7. 以 `inudoge` 身份执行生产 `health`，包括 `card_refs`。全部通过后启动服务并执行最终 `health`，核对收藏、历史及下架系列映射。与 §8.8 联动时必须在本步前完成命令注册。
8. 恢复两个计时器，确认已启用并运行，释放锁。未通过实际恢复演练的备份禁止视为可靠备份。

- 恢复不生成新的内容版本，不更新发布基线（Publication Baseline）。恢复与发布准备可同时进行，§6.7 第 4 步按生产内容指纹（Content Fingerprint）决定是否继续，恢复出相同内容时保留原候选修改。

> `backups/` 只允许 `root` 访问。由 `root` 提供压缩输入流、由 `inudoge` 执行解压和数据库检查，可以保持备份目录权限不变，同时让数据库文件归运行账户所有。

<a id="core-9"></a>

## 9 稳定版完成标准（Definition of Done）

本章列出稳定版交付前必须逐项验证的结果，未勾选项表示尚未验收。

<a id="core-9-1"></a>

### 9.1 游戏规则（Game Rules）

- [ ] 仅服务 `GUILD_ID` 指定的服务器，功能和管理方式符合 §1.1 的长期原则。
- [ ] 每位玩家每个游戏日最多成功一次，默认 09:00 UTC 和自定义重置边界均正确。
- [ ] 默认保底符合 §2.3 的全部边界，最迟第 99 抽获得 UR，命中后归零。
- [ ] 重复卡不增加背包行数，仍更新历史、总抽数和保底。
- [ ] 下架系列退出卡池，返场后可抽，卡片权重只影响同档分布。

<a id="core-9-2"></a>

### 9.2 引擎（Engine）

- [ ] CMake 目标 `inudoge_engine` 输出 `inudoge-engine`，安装后 `ENGINE_BIN` 指向 `/opt/inudoge/bin/inudoge-engine`，见《C++ 引擎》§2.1。
- [ ] `draw`、`profile`、`inventory`、`health`、`migrate` 的协议、校验顺序及结构化错误均通过测试。
- [ ] 卡池无效时仍能查询资料和背包，移出卡池的系列仍可解析。
- [ ] 整数万分比、保底上限、所有可达稀有度的覆盖和非法配置均经过验证。
- [ ] 未建档玩家查询不写库，计数为零、当天未抽，显示配置中的基础 UR 概率。
- [ ] 仅 `migrate` 可建库，数据库结构过旧与过新均可识别，健康检查的写权限探测不提交变更。
- [ ] `health` 成功和失败都返回八项检查与结构版本，失败时保留首个错误码，`card_refs` 覆盖背包和历史。
- [ ] 取得写事务后确定游戏日，卡池损坏时仍可取回当日结果，禁止重复写入。
- [ ] 新抽卡只检查启用卡片的图片，`health` 检查全部系列的图片。

<a id="core-9-3"></a>

### 9.3 交互层（Discord.js）

- [ ] 交互测试使用模拟对象，不依赖真实令牌或生产数据库，见 §11.3。
- [ ] `/draw`、`/inudoge profile`、`/inudoge inventory` 可用，已抽时显示今日卡片和两种时间格式。
- [ ] 个人资料的整数万分比格式化正确，未建档用户看到基础概率。
- [ ] 背包每页一张，展示名、编号、首次获得日期、稀有度颜色、卡图、页脚及四按钮边界符合《Discord.js》§6.1、§7.2。
- [ ] `customId` 同消息内唯一且不超过 100 字符，保留筛选、所有者和明确排序方向，重启后按钮仍可用。
- [ ] 校验操作人并确认交互后才查询，同一消息防止重复点击，换图清除旧附件，空结果无按钮。
- [ ] 回复与错误提示公开，只有非所有者的翻页权限提示仅本人可见。
- [ ] 输入管道 `EPIPE`、引擎超时或崩溃均能回收进程，已知和未知错误均有文案，子进程环境无凭据。

<a id="core-9-4"></a>

### 9.4 数据（Data）

- [ ] 内容生成和数据库用例均在独立临时目录运行，共享样例保持原样，见 §11.5、§11.6。
- [ ] `users`、`inventory`、`draw_history` 持久化正常，事务失败无部分写入，用户与游戏日组合唯一。
- [ ] 编号全局唯一，重复构建保留已有编号、权重及展示名，禁止自动复用或删除已发行卡片。
- [ ] `001_initial.sql` 保存 `ur_rate_bp` 整数，配置、协议和历史使用同一单位，权重为 1 至 10000 的整数。
- [ ] 系列标识长度、图片大小、相对路径和小写扩展名校验正确，同系列 NFC 重名列出冲突文件，构建失败不污染生产内容。
- [ ] 迁移校验和、表重建时的外键处理及失败回滚均有验证，见《SQL 与数据架构》§4.3、§4.4 和《C++ 引擎》§5.12、§12.2。

<a id="core-9-5"></a>

### 9.5 部署（Deployment）

- [ ] 在目标 Raspberry Pi 上验证安装、更新及回滚后的 `deploy/lib/` 完整、权限正确，已安装脚本在管理员工作副本不可用时仍能独立运行。
- [ ] 全新 Pi 能安装完整程序和六个单元，已有 `data/` 时重装及程序更新不改动内容和配置。
- [ ] 暂存全量复制、独占准备、身份比较、预检、整体切换、开放前备份验证、提交前撤回和提交后故障保护均通过，发布不改动 `/opt/`。
- [ ] 服务随系统启动并等待校时，加固设置生效，运行账户和管理员权限分离。
- [ ] 运行账户可写数据库及辅助文件，禁止改写程序、配置、图片、监控状态或备份。
- [ ] 按 §8.6 验证候选版本组装、互斥、更新前数据库备份、服务单元切换、迁移、命令注册及启动前后检查。
- [ ] 发生故障时能恢复程序、单元及命令，已提交迁移时能恢复更新前数据库。
- [ ] 数据库和内容分开备份，保留数量、校验和、USB 副本及两种内容恢复路径通过实际演练。
- [ ] `notify.sh`、`check.sh`、`inudoge-notify@.service`、`inudoge-check.service` 与 `inudoge-check.timer` 正常工作，通知凭据隔离且仅在规定事件触发。
- [ ] 重启后数据和监控状态保留，`journalctl` 能定位故障且无凭据泄露。

<a id="core-9-6"></a>

### 9.6 测试（Tests）

- [ ] 分别核对 §11.6 的本地自动化测试结果与 §11.4 的目标 Raspberry Pi 部署演练记录，二者均通过。
- [ ] 保底、重置、重复卡、并发抽卡、卡池校验及抽样分布测试通过。
- [ ] 数据迁移、内容生成及已发行卡片兼容测试通过。
- [ ] Bot 协议、错误映射和交互测试通过。
- [ ] 真实运行权限、内容切换、更新失败、备份、恢复、回滚、通知及状态变化演练通过。

<a id="core-10"></a>

## 10 实现路线图（Implementation Roadmap）

本章按依赖顺序安排七个阶段，每一阶段都给出进入下一阶段前应当得到的结果。

<a id="core-10-1"></a>

### 10.1 阶段一 · 静态数据与内容工具（Static Data and Content Tooling）

卡片与系列约定 → `card_ranges.json` → `build_cards_json.py` → `cards.json` → `pool.json` → `settings.json` → 静态校验 → 完整暂存布局。

必须验证系列标识、编号与已发行身份、首次发行与清单丢失判定、完整暂存布局、整数权重与概率设置、展示名保留、小写图片扩展名、大小限制及 NFC 重名检测。本阶段按 §11.5 独立验证清单生成和暂存布局。完整内容发布另在 §10.6 验收。

D5 未确定时，使用隔离样例验证登记、配置模板结构、默认设置和完整暂存布局，即可按相应任务验收并进入阶段二。正式取值另按 §4.4 确认，阶段一结果不代表正式内容已交付。

<a id="core-10-2"></a>

### 10.2 阶段二 · 数据库基础（Database Foundation）

SQLite 封装 → 带校验和的迁移 → 玩家、背包和历史表 → 约束与索引 → 事务辅助函数。

必须验证数据库打开方式、迁移、外键、整数概率历史和写事务，再实现游戏操作。

<a id="core-10-3"></a>

### 10.3 阶段三 · 引擎核心（Engine Core）

解析 → 规范化 → 校验 → 游戏时钟 → 随机数生成器（RNG）→ 卡片仓库 → 启用卡池 → 抽卡。

必须用独立命令行与 JSON 协议跑通 `draw`，验证整数保底、加权抽样、写锁后的日期判断、卡池校验前取回当日结果及图片检查范围。

<a id="core-10-4"></a>

### 10.4 阶段四 · 查询与运维操作（Read and Operational Actions）

`profile` → `inventory` → 筛选、排序与分页 → `health` → `migrate`。

必须验证未建档查询、依赖隔离、结构版本、配置、写权限、卡片引用及八项检查的成功和失败响应。按 §11.2 使用隔离数据库分别检查暂存与运行内容副本，验证 `health` 能识别缺失引用。正式发布的检查条件仍按 §6.7 执行。

<a id="core-10-5"></a>

### 10.5 阶段五 · 交互层（Discord Bot）

`engineRunner` → `/draw` → `/inudoge profile` → `/inudoge inventory` → 按钮与附件 → 权限 → 引擎故障处理。

必须验证单服务器权限、回复可见性、延迟确认、百分数、展示名、时间戳、单卡无状态分页、附件替换、环境白名单、输入管道错误及错误提示，禁止在 Bot 重写游戏规则。

<a id="core-10-6"></a>

### 10.6 阶段六 · 生产部署（Production Deployment）

权限与校时 → 程序和服务单元组装 → 安装、迁移与内容校验 → 通知与定时检查 → 分开备份及异机副本 → 更新、命令注册与回滚恢复演练。

必须在目标环境按 §6.7、§8.4、§8.6 的实际顺序演练完整内容切换、安装与更新，验证运维锁、加固设置、重启持久性和 §11.4 的故障场景。正式发布时必须使用暂存内容和可用的生产数据库执行 `health`，全部检查通过后才可切换。阶段一的静态校验不能替代该检查。 开放玩家操作前须完成 §6.6 身份比较及 §6.7 的生产复查与归档验证，分别验证内容提交点（Commit Point）前后的失败处理。

<a id="core-10-7"></a>

### 10.7 阶段七 · 验收（Acceptance Tests）

游戏规则 → 引擎 → 数据 → Discord.js → 部署与通知 → 备份与恢复。

必须在第 9 章全部通过后才将稳定版标记为完成。验收时分别核对构建输出名称、共享脚本的版本与权限、隔离测试结果，以及目标 Raspberry Pi 上的实际演练记录。

<a id="core-11"></a>

## 11 测试架构（Test Architecture）

本地自动化测试（Automated Tests）覆盖引擎、交互和内容工具。目标 Raspberry Pi 上的部署演练（Deployment Rehearsal）单独执行。统一入口与共享样例见 §11.6。

<a id="core-11-1"></a>

### 11.1 引擎单元测试（Engine Unit Tests）

`tests/engine_unit/` 使用 doctest 编写用例，由 CTest 运行。用例覆盖解析、规范化、校验、游戏日、保底、整数万分比、权重边界、加权选卡和分页计算。必须注入可返回指定值的时钟与随机数实现，并使用固定种子复现抽样，见《C++ 引擎》§12.1、§12.3。

<a id="core-11-2"></a>

### 11.2 引擎集成测试（Engine Integration Tests）

`tests/engine_integration/` 使用 Python `subprocess` 启动实际引擎，执行黑盒集成测试（Black-box Integration Tests），核对请求、响应、退出状态及数据库结果。必须为每例创建独立的临时 SQLite 数据库、配置、卡片及迁移目录，详见《C++ 引擎》§12.2 和《SQL 与数据架构》§9.1。

| 场景 | 通过条件 |
| --- | --- |
| 保底与重置 | 逐行核对 §2.3 和 §5.2 的边界示例，补测自定义设置及命中后归零 |
| 重复卡 | `is_new=false`，背包不增行，历史和总抽数各加一，保底正常变化 |
| 同日并发 | 两进程一成功、一返回 `ALREADY_DREW_TODAY`，卡片相同，仅一条当日历史 |
| 结果取回 | 卡池损坏时仍可取回当日结果，未抽玩家的新抽卡失败且无部分提交 |
| 未建档查询 | 个人资料返回零计数和基础 UR 万分比，背包为空，禁止新增玩家记录 |
| 无效内容 | 空池、缺档、清单损坏、编号冲突、非法权重、缺图、非法相对路径、系列不存在均被识别 |
| 静态内容 | 生成阶段的号段冲突、系列长度、小写扩展名和跨稀有度 NFC 重名检测见 §11.5。此处验证引擎读取生成清单的结果 |
| 图片与引用 | 下架系列缺图不阻止新抽卡，完整检查可识别缺图。分别验证仅由背包或仅由历史引用的编号缺失 |
| 检查协议 | 缺库不建库、只读及锁冲突能识别，核对八项检查、结构版本、跳过条件、首错与无数据变更 |
| 版本与迁移 | 空库建库、旧库升级、过新拒绝、校验和不符、事务失败回滚及部分迁移已提交均可区分 |

<a id="core-11-3"></a>

### 11.3 交互测试（Bot Tests）

`tests/bot/` 使用 Node.js 的 `node:test`，按《Discord.js》§10.1 模拟引擎调用、子进程与交互对象。必须验证服务范围、请求与错误映射、`EPIPE`、概率显示、权限、回复可见性、无状态按钮、排序、重启和附件替换，见《Discord.js》§10.2、§10.3。

<a id="core-11-4"></a>

### 11.4 部署演练（Deployment Rehearsal）

在目标 Raspberry Pi 的隔离环境单独执行 `tests/deploy/` 中的演练，保留实际执行步骤、观察结果及通过或失败的记录，供 §10.7 验收。

1. 在隔离环境按 §8.4 从空目录安装，核对网络校时等待、环境文件、程序、六个单元、命令及首批备份。使用自定义配置重装，确认已有 `data/` 完全保留。 模拟首次发号后写清单中断，核对仅在从未发行且证据齐全时允许整体重建。模拟生产目录丢失、历史不明及已移入生产后的归档失败，均禁止按首次生成处理。核对首份内容归档通过前无法抽卡。
2. 以运行账户验证程序只读可执行、内容与暂存只读、数据库可写，逐项撤销必要权限并核对 `health`。确认任何特权脚本打开 SQLite 时均切换到 `inudoge`，检查 `-wal`、`-shm` 的所有者。
3. 按 §6.1 至 §6.8 演练新增、下架、返场、权重、展示名与设置。模拟编号冲突、缺图、缺引用、合法编号互换、同时删除旧定义与图片、仅改配置时发号记录缺失，确认切换前拒绝并通知。分别在两次移动之间、切换后复查、归档及校验处注入故障，确认提交前不开放抽卡且按进度撤回。提交后分别模拟启动失败及玩家抽到新增卡后最终检查失败，核对停服、通知、保留新内容及归档，修复后新卡仍可解析、玩家记录未丢失，`/opt/` 始终不变。
4. 并发触发备份、更新、发布与恢复，验证同一时刻只有一项持锁修改数据。嵌套备份与恢复禁止自锁。在锁被占用时触发检查任务，确认本轮跳过、`monitor/` 状态不变且不发送通知，`journal` 只记录一条「跳过」。
5. 按 §8.6 在拉取、构建、测试、候选组装、停服、备份、切换、安装单元、迁移、注册、启动和最终检查处逐项注入故障，核对旧服务运行状态、更新前快照及数据目录完整性。
6. 分别演练未迁移、部分提交和全部提交后的回滚，核对程序与单元配套、`daemon-reload`、§8.6 第 6 步快照选择、旧版命令重注册、启动和最终检查顺序。
   在新旧版本启动至最终检查期间并发请求抽卡，确认不会写入，检查失败或重启后限制仍有效。仅在更新或回滚完整成功后放行。
7. 验证数据库日备份、周备份和内容版本的保留数量及校验文件。模拟 USB 未挂载、校验失败及文件损坏，确认流程停止并保留有效副本。
8. 从 USB 取回较早快照，分别保留完好内容或恢复最新内容。验证旧 WAL 和 SHM 已隔离、`quick_check` 通过、`card_refs` 覆盖下架系列及历史引用。换用缺卡内容时必须阻止启动，核对快照之后记录丢失的范围。
9. 让主服务反复崩溃至 `failed`，模拟备份、安装、更新、发布失败及回滚，通过测试接收端核对 `inudoge-notify@.service` 与 `notify.sh` 的通知。模拟发送失败，确认仅记录脱敏日志，调用结果不变。
10. 由 `inudoge-check.timer` 触发 `inudoge-check.service` 和 `check.sh`，分别模拟健康检查失败、空间低于任一阈值及备份超过 36 小时。验证恰好等于阈值时不触发对应条件，连续异常不重复通知，恢复时只通知一次。
11. 重启并复核玩家数据、下架卡片、监控状态、两个计时器和服务自启动，确认日志、Bot 和引擎均未泄露运维凭据。

发布第 2、3 步期间，确认每日备份正常，第二次发布在改写候选或 `data.base` 前被拒绝。保留未发布的新图，分别恢复不同内容和相同内容，核对恢复目录无新图、候选和 `data.base` 逐字节不变。第 4 步遇不同内容、基线缺失或非法时中止，相同内容或无变化时继续。模拟发布会话中断，验证不会自动覆盖遗留修改。让运维锁（Operations Lock）被占用超过 1 小时，确认定时备份超时失败并通知。

在安装、更新切换与回滚后，逐次核对 §4.2 的三个共享脚本及 §8.2 的权限。让管理员工作副本在演练中不可访问，从其他工作目录运行已安装的备份、检查与通知脚本，确认加载对应版本的共享函数。核对嵌套调用不重复取锁或提前释放外层锁，定时检查立即跳过，定时备份按 §8.9 限时等待。检查测试接收端与日志，确认通知和失败诊断均已脱敏。

<a id="core-11-5"></a>

### 11.5 内容工具测试（Content Tool Tests）

`tests/tools/` 使用 Python 在独立临时目录构造完整暂存布局，按《SQL 与数据架构》§9.1 验证号段与全局编号、已发行卡片映射、发号记录（Issued Series Record）的全局判定、先记录后清单的中断与重试、权重和展示名保留、图片格式与大小、系列内 NFC 重名，以及原子写入（Atomic Write）失败时原清单不变。阶段一可独立运行这些用例，不依赖生产数据库或服务切换。

<a id="core-11-6"></a>

### 11.6 测试入口与共享样例（Test Runner and Fixtures）

- `tests/run_all.py` 默认运行 §11.1–11.3 和 §11.5 的全部本地自动化测试。§11.4 的目标环境演练独立执行，禁止以默认入口通过代替实际部署验收。
- `tests/fixtures/` 保存共享测试夹具（Test Fixtures）。需要改动样例时，先复制到用例独立的临时目录，仅修改副本。测试数据与开发及生产数据的边界见 §4.6。
