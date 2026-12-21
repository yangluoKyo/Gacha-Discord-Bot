# inudoge — SQL 与数据架构

## 文档信息

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 2026.12.21（与数据库版本分开编号） |
| 最后更新 | 2026-12-21 |
| 本文档负责 | SQLite 表结构与事务、迁移、静态 JSON 结构、卡片编号分配、卡片生成工具与数据验收 |
| 不负责的内容 · 游戏与运维 | 游戏规则、概率、时间、命名、术语、内容发布、日志、部署、权限与备份恢复见《核心设计、日志与部署》§2.1、§3.1、§5.2、§5.3、§5.4、§6.7、§7.1、§8.2、§8.4、§8.9。 |
| 不负责的内容 · 引擎接口 | 协议、操作（action）、请求与配置校验、错误码、引擎测试见《C++ 引擎》§3.7、§4.1、§6.1、§11.2、§12.1–12.3。 |
| 不负责的内容 · Discord 交互 | 命令、展示、分页、交互权限、用户文案与 Bot 测试见《Discord.js》§5.1、§6.1、§7.1、§8.2、§9.1、§10.1。 |

## 目录

- [1 数据归属（Data Ownership）](#sql-1)
  - [1.1 数据来源（Source of Truth）](#sql-1-1)
  - [1.2 存储路径（Storage Paths）](#sql-1-2)
- [2 SQLite 数据库（SQLite Database）](#sql-2)
  - [2.1 初始结构（Initial Schema）](#sql-2-1)
  - [2.2 玩家状态（`users`）](#sql-2-2)
  - [2.3 背包（`inventory`）](#sql-2-3)
  - [2.4 抽卡历史（`draw_history`）](#sql-2-4)
  - [2.5 索引与约束（Indexes and Constraints）](#sql-2-5)
  - [2.6 连接设置（SQLite PRAGMA）](#sql-2-6)
- [3 抽卡事务（Draw Transaction）](#sql-3)
  - [3.1 写入顺序（Write Order）](#sql-3-1)
  - [3.2 并发与当日结果（Concurrency and Daily Result）](#sql-3-2)
- [4 数据库迁移（Database Migration）](#sql-4)
  - [4.1 迁移记录（`schema_migrations`）](#sql-4-1)
  - [4.2 迁移文件（Migration Files）](#sql-4-2)
  - [4.3 版本与校验和（Version and Checksum）](#sql-4-3)
  - [4.4 单版本事务与表重建（Migration Transaction and Table Rebuild）](#sql-4-4)
  - [4.5 首次安装与升级（Initial Installation and Upgrade）](#sql-4-5)
- [5 静态 JSON 结构（Static JSON Schema）](#sql-5)
  - [5.1 文件位置（File Locations）](#sql-5-1)
  - [5.2 卡片定义（`cards.json`）](#sql-5-2)
  - [5.3 卡池状态（`pool.json`）](#sql-5-3)
  - [5.4 游戏设置（`settings.json`）](#sql-5-4)
- [6 数据表示（Data Representation）](#sql-6)
  - [6.1 标识符（Identifiers）](#sql-6-1)
  - [6.2 概率单位（Probability Units）](#sql-6-2)
  - [6.3 日期与时间戳（Dates and Timestamps）](#sql-6-3)
- [7 卡片编号分配（Card ID Allocation）](#sql-7)
  - [7.1 号段登记（Card Range Registry）](#sql-7-1)
  - [7.2 号段边界（Reserved Range）](#sql-7-2)
  - [7.3 已发行卡片（Published Cards）](#sql-7-3)
  - [7.4 确定性分配（Deterministic Allocation）](#sql-7-4)
  - [7.5 冲突与错误码（Conflicts and Error Codes）](#sql-7-5)
- [8 卡片生成工具（`build_cards_json.py`）](#sql-8)
  - [8.1 输入与调用（Input and Invocation）](#sql-8-1)
  - [8.2 文件名与图片（Filenames and Images）](#sql-8-2)
  - [8.3 生成步骤（Generation）](#sql-8-3)
  - [8.4 写入前校验（Pre-write Validation）](#sql-8-4)
  - [8.5 原子写入与发布（Atomic Write and Publication）](#sql-8-5)
- [9 数据验收与恢复（Data Acceptance and Recovery）](#sql-9)
  - [9.1 数据测试（Data Tests）](#sql-9-1)
  - [9.2 备份与恢复边界（Backup and Restore Scope）](#sql-9-2)

<a id="sql-1"></a>

## 1 数据归属（Data Ownership）

本章说明玩家状态、卡片定义和游戏配置分别存在哪里，以及谁能修改它们。

<a id="sql-1-1"></a>

### 1.1 数据来源（Source of Truth）

下表区分运行时数据和生成工具使用的仓库登记文件。手动调试副本、测试夹具（Test Fixtures）及生产暂存内容的使用边界见 §1.2。

| 数据 | 唯一数据源 | 读取方式 |
| --- | --- | --- |
| 玩家状态、背包、抽卡历史 | `DB_PATH` 指向的 SQLite 数据库 | 按 `user_id` 查询 |
| 卡片定义与图片 | `DATA_DIR/cards/<series>/cards.json` 及同目录图片 | 按 `card_id` 解析卡片 |
| 当前卡池 | 运行时 `DATA_DIR/config/pool.json` | 读取各系列的 `active` 状态 |
| 游戏参数 | 运行时 `DATA_DIR/config/settings.json` | 读取重置时间、基础概率和保底参数 |
| 系列编号区间 | 仓库中的 `tools/card_ranges.json` | 生成工具按系列名查找区间 |

仓库模板仅用于安装时新建 `data/` 并补齐暂存区缺少的配置文件，重装和更新必须保留已存在的 `data/`，见《核心设计、日志与部署》§4.4、§8.4、§8.6。

<a id="sql-1-2"></a>

### 1.2 存储路径（Storage Paths）

| 环境变量 | 生产路径 | 用途 |
| --- | --- | --- |
| `DB_PATH` | `/var/lib/inudoge/db/inudoge.db` | 数据库文件，同目录存放 `inudoge.db-wal` 和 `inudoge.db-shm` |
| `DATA_DIR` | `/var/lib/inudoge/data` | 存放 `cards/` 和 `config/` |
| `MIGRATION_DIR` | `/opt/inudoge/sql` | 存放已安装的迁移文件 |

运行账户 `inudoge` 必须可读写 `db/`，对管理员拥有的 `data/` 和同一文件系统内的 `staging/` 仅有读取和遍历权限，目录布局与权限见《核心设计、日志与部署》§4.2、§8.2。

下表相对路径只用于定位文件。调用方须按《C++ 引擎》§1.2、§2.2、§2.3 显式传入当前操作所需的绝对路径（Absolute Paths），不得从当前工作目录或其他环境补齐缺失值。

| 场景 | `DB_PATH` | `DATA_DIR` | `MIGRATION_DIR` |
| --- | --- | --- | --- |
| 手动调试 | `local/db/` 下的开发库 | `local/data/` | 开发用迁移目录，如仓库 `engine/sql/` |
| 自动化测试 | 当前用例临时库 | 当前用例临时内容目录 | 当前用例临时迁移目录 |
| 生产内容发布预检 | 生产库 | `/var/lib/inudoge/staging/data` | `/opt/inudoge/sql` |
| 生产服务 | 上表生产库 | `/var/lib/inudoge/data` | `/opt/inudoge/sql` |

手动调试的暂存目录位于 `local/staging/`。测试夹具（Test Fixtures）取自 `tests/fixtures/`，按 §9.1 复制后使用。生产发布预检通过 `health` 核对候选内容与已有玩家记录的引用关系，见《核心设计、日志与部署》§4.6、§6.7。

<a id="sql-2"></a>

## 2 SQLite 数据库（SQLite Database）

本章定义三张业务表、索引和连接设置，说明数据库能直接保证哪些约束。

<a id="sql-2-1"></a>

### 2.1 初始结构（Initial Schema）

初始迁移 `001_initial.sql` 包含 §2.2 至 §2.5 的表和索引，迁移框架单独维护 §4.1 的版本表。

- 应用执行 SQL 时必须使用预处理语句（prepared statements）。
- 外部输入必须通过参数绑定传入，禁止拼接到 SQL 字符串中。

<a id="sql-2-2"></a>

### 2.2 玩家状态（`users`）

```sql
CREATE TABLE IF NOT EXISTS users (
    user_id        TEXT PRIMARY KEY,
    total_draws    INTEGER NOT NULL DEFAULT 0 CHECK (total_draws >= 0),
    non_ur_streak  INTEGER NOT NULL DEFAULT 0 CHECK (non_ur_streak >= 0),
    last_draw_day  TEXT,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);
```

| 字段 | 含义 |
| --- | --- |
| `user_id` | Discord 用户标识，见 §6.1 |
| `total_draws` | 成功抽卡总数，含重复卡 |
| `non_ur_streak` | 当前连续未抽到 UR 的次数 |
| `last_draw_day` | 最近一次成功抽卡所属的游戏日，首次成功前可为 `NULL` |
| `created_at`、`updated_at` | 玩家记录的创建时间和最后更新时间 |

- 自动创建玩家记录的操作必须限定为 `draw`。
- 未建档玩家查询 `profile` 或 `inventory` 时禁止写入 `users`，零计数、基础 UR 概率和空背包的响应见《C++ 引擎》§4.2、§4.3。

<a id="sql-2-3"></a>

### 2.3 背包（`inventory`）

```sql
CREATE TABLE IF NOT EXISTS inventory (
    user_id            TEXT NOT NULL,
    card_id            TEXT NOT NULL,
    first_obtained_at  TEXT NOT NULL,
    PRIMARY KEY (user_id, card_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);
```

- 同一玩家的同一张卡禁止重复入库。
- 重复获得同一张卡时，必须保留首次获得时间 `first_obtained_at`。
- 卡片名称、展示名、稀有度、系列和图片路径必须通过 `card_id` 从卡片定义解析，见 §5.2。

> 背包只记录玩家拥有哪张卡。卡片定义保留在 JSON 中，修改展示名时无需批量改写玩家记录。

<a id="sql-2-4"></a>

### 2.4 抽卡历史（`draw_history`）

```sql
CREATE TABLE IF NOT EXISTS draw_history (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id               TEXT NOT NULL,
    card_id               TEXT NOT NULL,
    card_name             TEXT NOT NULL,
    series                TEXT NOT NULL,
    rarity                TEXT NOT NULL,
    draw_day              TEXT NOT NULL,
    drawn_at              TEXT NOT NULL,
    ur_rate_bp            INTEGER NOT NULL CHECK (ur_rate_bp BETWEEN 0 AND 10000),
    non_ur_streak_before  INTEGER NOT NULL CHECK (non_ur_streak_before >= 0),
    is_new                INTEGER NOT NULL CHECK (is_new IN (0, 1)),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);
```

| 字段 | 含义 |
| --- | --- |
| `id` | 自增的抽卡事件编号 |
| `user_id` | 抽卡玩家，删除玩家时级联删除其背包与历史 |
| `card_id`、`card_name`、`series`、`rarity` | 抽卡当时的卡片标识与元数据快照 |
| `draw_day`、`drawn_at` | 所属游戏日与实际抽卡时间，见 §6.3 |
| `ur_rate_bp` | 本次抽卡实际使用的 UR 概率，按整数万分比保存，见 §6.2 |
| `non_ur_streak_before` | 抽卡前连续未获得 UR 的次数 |
| `is_new` | 首次获得为 `1`，重复获得为 `0` |

- 每次成功抽卡必须写入一条历史，包括抽到重复卡的情况。
- 禁止用抽卡时的历史快照覆盖当前卡片定义。

以下查询用于运行时 `health` 的 `card_refs` 检查，必须读取两张表中所有不重复的卡片编号，前置条件和错误码见《C++ 引擎》§4.4。

```sql
SELECT card_id FROM inventory
UNION
SELECT card_id FROM draw_history;
```

> 只检查背包会漏掉仅由历史记录引用的编号。两张表的并集覆盖全部玩家，无需按当前卡池筛选。

<a id="sql-2-5"></a>

### 2.5 索引与约束（Indexes and Constraints）

```sql
CREATE INDEX IF NOT EXISTS idx_draw_history_user_time
ON draw_history(user_id, drawn_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_draw_history_user_day
ON draw_history(user_id, draw_day);
```

| 数据库约束或索引 | 作用 |
| --- | --- |
| `idx_draw_history_user_time` | 按用户从新到旧查询历史 |
| `idx_draw_history_user_day` | 限制每位玩家每个游戏日至多成功一次，同时支持查找当天的结果 |
| `inventory` 的复合主键 | 限制每位玩家对同一张卡只保留一条收藏记录 |

> 每日一次由唯一索引（unique index）直接保证。调整 JSON 无法改变这项约束，因此游戏设置中没有每日次数开关。

<a id="sql-2-6"></a>

### 2.6 连接设置（SQLite PRAGMA）

只有 `migrate` 可以使用 `SQLITE_OPEN_CREATE`，其他操作禁止创建数据库，打开方式与 `health` 写权限探测见《C++ 引擎》§5.6、§4.4。

每个连接必须启用外键并将锁等待上限设为 5,000 毫秒，重建表时的外键处理见 §4.4。

```sql
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
```

数据库必须使用预写日志（write-ahead logging，WAL）。初始化和业务连接按下列语句启用该模式，并确认返回值为 `wal`。

```sql
PRAGMA journal_mode = WAL;
```

`health` 必须只查询模式并核对结果，禁止借检查改变日志模式，见《C++ 引擎》§4.4。

```sql
PRAGMA journal_mode;
```

> [SQLite 的 WAL 设置](https://www.sqlite.org/pragma.html#pragma_journal_mode) 会跨连接保留。查询当前值可以验证配置，同时让 `health` 保持只检查、不修复的语义。

<a id="sql-3"></a>

## 3 抽卡事务（Draw Transaction）

本章说明一次抽卡如何同时更新三张表，以及同一玩家同时发出两次请求时如何处理。

<a id="sql-3-1"></a>

### 3.1 写入顺序（Write Order）

请求与游戏设置校验见《C++ 引擎》§6.1、§6.2，以下顺序规定写事务内各步的边界。

1. 执行 `BEGIN IMMEDIATE`，取得写事务。
2. 由引擎计算当前 `draw_day`，再读取或创建玩家记录。
3. 比较 `last_draw_day` 与 `draw_day`。若当天已抽，必须立即按 §3.2 取回结果并结束事务，禁止先校验启用卡池。
4. 仅在需要新抽卡时校验启用卡池及其中卡片的图片，失败时必须回滚，包括撤销本次新建的玩家记录，见《C++ 引擎》§6.4、§6.5。
5. 根据抽卡前的 `non_ur_streak` 计算保底（pity），先抽稀有度，再按权重抽卡，见《核心设计、日志与部署》§2.3、§3.1。
6. 更新 `users` 中的 `total_draws`、`last_draw_day`、`non_ur_streak` 和 `updated_at`。
7. 执行下方背包插入语句，根据是否新增记录确定 `is_new`。
8. 写入 `draw_history`，保存抽卡前的连续未命中次数和本次实际使用的 `ur_rate_bp`。
9. 执行 `COMMIT`，提交成功后才返回成功结果。

```sql
INSERT OR IGNORE INTO inventory (user_id, card_id, first_obtained_at)
VALUES (:user_id, :card_id, :drawn_at);
```

- 背包插入未新增记录时，必须确认该玩家已拥有该卡，禁止把其他写入错误当作重复卡。
- 事务内任何数据库操作失败时，必须回滚尚未提交的更改并返回 `DB_ERROR`，见《C++ 引擎》§11.2。

<a id="sql-3-2"></a>

### 3.2 并发与当日结果（Concurrency and Daily Result）

同一玩家在同一游戏日再次请求时，必须按该玩家与游戏日查找已经提交的结果。

```sql
SELECT card_id
FROM draw_history
WHERE user_id = :user_id AND draw_day = :draw_day;
```

1. 读取当天的 `card_id`，结束未产生新抽卡的事务（`ROLLBACK`）。
2. 按 §5.2 从卡片仓库解析卡片，无需读取 `pool.json`。返回含 `today_card` 和 `next_draw_at` 的 `ALREADY_DREW_TODAY` 响应，见《C++ 引擎》§4.1。

- 重复请求禁止重新抽卡、增加总次数、改变保底或新增历史。

> `BEGIN IMMEDIATE` 让写请求依次检查玩家状态。即使应用漏掉了当日检查，§2.5 的唯一索引仍会拒绝第二条历史，随后由引擎回滚整笔事务。

<a id="sql-4"></a>

## 4 数据库迁移（Database Migration）

本章说明如何创建数据库、识别已执行的迁移，并在升级失败时保持表结构和版本记录一致。

<a id="sql-4-1"></a>

### 4.1 迁移记录（`schema_migrations`）

仅在显式 `migrate` 中，由 `migration.cpp` 通过 `db.cpp` 先建立版本表，再读取迁移历史。`db.cpp` 封装版本表的初始化、查询与更新，禁止由 `001_initial.sql` 创建这张表。职责边界见《C++ 引擎》§5.6、§5.12。

```sql
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL,
    checksum    TEXT NOT NULL
);
```

| 字段 | 含义 |
| --- | --- |
| `version` | 迁移文件名中的数字版本，每个版本只记录一次 |
| `applied_at` | 该版本成功应用时的 UTC 时间戳 |
| `checksum` | 本次执行的迁移文件的校验和（checksum），供迁移时核对。格式为 64 个小写十六进制字符，算法见 §4.3 |

> 版本号只能说明曾经执行过哪个迁移。保存执行时的校验和，才能识别同一版本的文件后来是否被修改。

<a id="sql-4-2"></a>

### 4.2 迁移文件（Migration Files）

源文件保存在仓库的 `engine/sql/` 目录。安装时将该目录的迁移文件复制到 `/opt/inudoge/sql/`，生产 `MIGRATION_DIR` 指向后者。

```text
engine/sql/
├── 001_initial.sql
├── 002_xxx.sql
└── …
```

SQL 迁移文件统一使用 UTF-8 编码和 LF 换行符（Line Feed）。仓库的 `.editorconfig` 规定编辑格式，`.gitattributes` 对 `*.sql` 指定 `eol=lf`。跨平台核对见 §4.3。

- 生产引擎必须只从 `MIGRATION_DIR` 读取迁移文件，禁止依赖当前工作目录、`./sql/` 或仓库路径。
- 已发布的迁移文件禁止修改，结构变更必须新增更高版本的文件。
- 已执行的版本禁止重复执行。
- 需要重建表或删除表的迁移，第一行必须是重建标记 `-- inudoge:rebuild-tables`。该行必须单独成行，从文件第一个字节开始，到第一个 LF 结束，不得有其他字符。只有第一行与该标记完全相同的文件才视为重建迁移，按 §4.4 处理。标记属于文件内容，受 §4.3 的校验和保护，发布后不得增删。
- 安装与更新必须先成功安装迁移文件，再调用 `migrate`，见《核心设计、日志与部署》§8.4、§8.6。

<a id="sql-4-3"></a>

### 4.3 版本与校验和（Version and Checksum）

`actions/migrate.cpp` 只处理请求与响应。`migration.cpp` 负责扫描文件、核对校验和（Checksum）、确定顺序和编排执行，底层 SQLite 操作统一经过 `db.cpp`。业务操作与 `health` 在检查结构版本时不触发迁移，见《C++ 引擎》§4.4、§4.5、§5.6、§5.12、§6.6。

1. 打开 `DB_PATH` 指定的数据库，首次安装时创建数据库，应用 §2.6 的连接设置。
2. 初始化 §4.1 的版本表，扫描 `MIGRATION_DIR`，读取全部已执行版本和校验和。
3. 对照引擎编译时内置的 `EXPECTED_SCHEMA_VERSION` 检查数据库版本。数据库高于目标版本时，必须停止并返回 `SCHEMA_TOO_NEW`。
4. 逐一核对已执行版本对应的迁移文件及其校验和，再检查全部尚未执行的迁移文件：开头不得有 UTF-8 BOM（`EF BB BF`），全文不得含 CR 字节（`0x0D`）。文件缺失、校验和不一致或新文件不符合上述要求时，必须在执行新迁移前停止并返回 `MIGRATION_ERROR`。
5. 按数字版本升序逐个应用尚未执行的迁移，直至达到目标版本。每个版本按 §4.4 单独提交。
6. 重新核对数据库版本，成功后返回当前版本和本次实际应用的迁移数量，响应结构见《C++ 引擎》§4.5。

- `checksum` 必须是迁移文件原始字节的 SHA-256 摘要（[FIPS 180-4](https://csrc.nist.gov/pubs/fips/180-4/upd1/final)），写作 64 个小写十六进制字符，不带前缀或文件名。参与计算的字节从文件第一个字节到最后一个字节，禁止去除 BOM、转换换行、做 Unicode 规范化或去除首尾空白。
- 核对时必须按字符串精确比较，历史记录中的值格式不符时同样按校验和不一致处理。
- 迁移校验和只用于核对迁移文件，保存在 `schema_migrations`。它与《核心设计、日志与部署》§8.9 备份归档旁的 `.sha256` 文件对象不同、由不同流程核对，两者禁止互相替代。
- 跨平台验证时，在 Windows、WSL2 和目标 Raspberry Pi 上对照同一版本的仓库文件与安装副本，核对 UTF-8 编码、LF 换行及文件字节是否一致。可用 `sha256sum <文件>`（WSL2、Pi）或 `(Get-FileHash <文件> -Algorithm SHA256).Hash.ToLower()`（Windows PowerShell）复算，结果必须与 `schema_migrations.checksum` 相同。发现差异时检查检出、传输及安装环节，禁止为通过校验改写已发布文件或历史记录。
- 新记录的 `checksum` 必须对应实际执行的 SQL 文件内容。
- 禁止用当前文件重新计算的值覆盖历史校验和来消除不一致。
- 低于目标版本的数据库必须通过 `migrate` 升级，普通操作遇到旧版本时返回 `SCHEMA_OUTDATED`，见《C++ 引擎》§11.2。

<a id="sql-4-4"></a>

### 4.4 单版本事务与表重建（Migration Transaction and Table Rebuild）

`migration.cpp` 按版本编排下列步骤，通过 `db.cpp` 执行 SQL、管理事务（Transaction）及写入版本记录。每个版本必须在独立事务中执行，表结构变更与该版本的迁移记录必须同时提交。

1. 仅对带有 §4.2 重建标记的迁移，必须在事务外执行 `PRAGMA foreign_keys = OFF;`。
2. 执行 `BEGIN`。
3. 执行当前版本的 SQL。重建表时，依次创建新表、复制数据、删除旧表、将新表改回原名，并恢复相关索引、触发器与视图。
4. 对重建表的迁移执行 `PRAGMA foreign_key_check;`，返回任何违规记录时必须按失败处理。
5. 使用本节末尾的 SQL 语句写入版本、应用时间和校验和。
6. 执行 `COMMIT`。任一步骤失败时，必须回滚仍然打开的事务并停止执行其余迁移。
7. 若步骤 1 关闭了外键，无论迁移成功或失败，都必须在事务外执行 `PRAGMA foreign_keys = ON;` 并确认已恢复。

```sql
INSERT INTO schema_migrations (version, applied_at, checksum)
VALUES (:version, :applied_at, :checksum);
```

- 未带重建标记的迁移在第 3 步删除表（`DROP TABLE`）时，必须按迁移执行失败处理，回滚该版本并返回 `MIGRATION_ERROR`。外键开启时，删除父表会按 §2.3、§2.4 的 `ON DELETE CASCADE` 级联清空子表，而 `PRAGMA foreign_key_check;` 已无记录可查，所以漏标会静默丢失玩家数据。

> 在事务中切换 `foreign_keys` 不生效。先关闭、提交前检查、事务结束后恢复的顺序遵循 [SQLite 表重建说明](https://www.sqlite.org/lang_altertable.html#making_other_kinds_of_table_schema_changes) 和 [外键设置说明](https://www.sqlite.org/pragma.html#pragma_foreign_keys)。

> 每个版本独立提交。若版本 2 已成功、版本 3 失败，回滚版本 3 后，数据库仍处于版本 2。此时数据库已经改变，部署回滚需要恢复升级前的备份。

<a id="sql-4-5"></a>

### 4.5 首次安装与升级（Initial Installation and Upgrade）

只有 `migrate` 可以创建数据库或升级旧库。安装与更新脚本显式调用该操作，按《C++ 引擎》§4.5 核对结果，禁止直接执行迁移文件绕过 §4.3。

| 场景 | 数据库处理 | 部署约定 |
| --- | --- | --- |
| 首次安装 | `migrate` 创建数据库并按顺序应用全部待执行迁移，无需手动建库 | 见《核心设计、日志与部署》§8.4 |
| 正常升级 | 更新前备份数据库，该备份同时作为迁移前备份，再按 §4.3 升级并检查目标版本 | 见《核心设计、日志与部署》§8.6 |
| 执行失败 | 禁止启动新版本，必须保留已提交版本的真实记录 | 见《核心设计、日志与部署》§8.8 |

- 迁移只支持向前升级（forward migration），禁止自动执行降级迁移（down migration）。
- 安装仅以三张业务表是否全部为空辅助判断首次发行资格，更新仅比较迁移前后 `schema_migrations` 的记录数，成功时还要核对 `applied_count`。按《核心设计、日志与部署》§8.1 切换身份只读查询，无法确认时禁止假定空库或没有迁移提交。

<a id="sql-5"></a>

## 5 静态 JSON 结构（Static JSON Schema）

本章定义运行时三个 JSON 文件的字段、类型和示例，供内容生成工具与引擎共用。

<a id="sql-5-1"></a>

### 5.1 文件位置（File Locations）

下表相对于 §1.2 中选定的内容根目录。仓库 `config/` 存放首次安装模板，手动调试读取 `local/data/config/`。测试读取用例临时副本。生产发布预检读取 `staging/data/` 下的候选内容，生产服务只读取正式 `data/` 下的内容。

| 相对 `DATA_DIR` 的路径 | 内容 | 结构 |
| --- | --- | --- |
| `cards/<series>/cards.json` | 一个系列的全部卡片 | §5.2 |
| `cards/issued_series.json` | 已分配过卡号的系列（发号记录），生成工具维护，发布流程只读核对，引擎不读取 | §7.3 |
| `config/pool.json` | 参与抽卡的系列及其启用状态 | §5.3 |
| `config/settings.json` | 游戏日重置、基础概率和 UR 保底参数 | §5.4 |

JSON 编码和跨组件命名见《核心设计、日志与部署》§5.3，运行时校验与错误码见《C++ 引擎》§6.2 至 §6.5。

<a id="sql-5-2"></a>

### 5.2 卡片定义（`cards.json`）

```json
{
  "series": "dragonmaid",
  "cards": [
    {
      "id": "1002",
      "name": "kanna",
      "display_name": "Kanna",
      "rarity": "SSR",
      "image_path": "[SSR]kanna.png",
      "weight": 1
    },
    {
      "id": "1001",
      "name": "tohru",
      "rarity": "SR",
      "image_path": "[SR]tohru.jpg",
      "weight": 1
    }
  ]
}
```

| 字段 | JSON 类型 | 必填 | 含义与取值 |
| --- | --- | --- | --- |
| `series` | string | 是 | 系列标识，与目录名一致 |
| `cards` | array | 是 | 本系列的卡片对象列表 |
| `cards[].id` | string | 是 | 对应数据库里的 `card_id`，格式见 §6.1 |
| `cards[].name` | string | 是 | 从图片文件名提取的非空卡名，同一系列内按 NFC 规范化后唯一，见 §8.2 |
| `cards[].display_name` | string | 否 | 可选展示名，存在时优先展示，缺省时使用 `name`，见《Discord.js》§6.1 |
| `cards[].rarity` | string | 是 | `N`、`R`、`SR`、`SSR` 或 `UR` |
| `cards[].image_path` | string | 是 | 相对于当前系列目录的图片路径，扩展名见 §8.2 |
| `cards[].weight` | integer | 是 | 同稀有度内的相对权重，必须为 1 至 10000 的整数，新卡默认为 `1` |

- 图片路径必须以 `DATA_DIR/cards/<series>/` 为基准，禁止在 JSON 中保存绝对路径或包含 `..` 的路径。
- 引擎返回的卡片对象使用解析后的绝对图片路径，见《C++ 引擎》§4.1。
- 背包解析必须覆盖 `DATA_DIR/cards/` 下所有系列目录，包括已下架和已从 `pool.json` 移除的系列，见《C++ 引擎》§5.7。

<a id="sql-5-3"></a>

### 5.3 卡池状态（`pool.json`）

```json
{
  "series": {
    "dragonmaid": { "active": true },
    "frieren": { "active": true },
    "old_series": { "active": false }
  }
}
```

| 字段 | JSON 类型 | 必填 | 含义与取值 |
| --- | --- | --- | --- |
| `series` | object | 是 | 以系列标识为键的对象 |
| `series.<series>` | object | 是 | 每个已列出系列的配置 |
| `series.<series>.active` | boolean | 是 | `true` 表示启用或返场，`false` 表示下架 |

> 卡池决定哪些卡能被抽到。下架系列仍可能出现在玩家背包里，因此必须保留已发行卡片的定义和图片。

只要某个稀有度在任一保底状态下的概率可能大于零，启用的卡池中就必须至少有一张该稀有度的卡片，校验见《C++ 引擎》§5.13、§6.5。

<a id="sql-5-4"></a>

### 5.4 游戏设置（`settings.json`）

```json
{
  "daily_reset_utc_hour": 9,
  "rarity_rates_bp": {
    "N": 4000,
    "R": 3600,
    "SR": 1800,
    "SSR": 400,
    "UR": 200
  },
  "ur_pity": {
    "start_after_misses": 50,
    "increase_per_miss_bp": 200,
    "max_rate_bp": 10000
  }
}
```

| 字段 | JSON 类型 | 含义与取值 |
| --- | --- | --- |
| `daily_reset_utc_hour` | integer | UTC 重置小时，范围 0 至 23 |
| `rarity_rates_bp` | object | 五项基础概率，键为 `N`、`R`、`SR`、`SSR`、`UR` |
| `rarity_rates_bp.<rarity>` | integer | 对应稀有度的基础概率，范围 0 至 10000 |
| `ur_pity` | object | UR 保底参数 |
| `ur_pity.start_after_misses` | integer | 开始提高概率前的连续未命中次数，最小为 0 |
| `ur_pity.increase_per_miss_bp` | integer | 每次符合保底条件的未命中增加的万分比，范围 1 至 10000 |
| `ur_pity.max_rate_bp` | integer | UR 概率上限，必须不低于 `rarity_rates_bp.UR` 且不超过 10000 |

- 上表字段必须全部提供，所有数值必须为整数。
- 五项基础概率之和必须等于 10000。
- 四项非 UR 基础概率之和必须大于 0。
- 每页条数 `page_size` 只作为 `inventory` 请求参数，禁止写入游戏设置，见《C++ 引擎》§4.3。
- 调整重置时间必须遵守维护窗口和公告要求，见《核心设计、日志与部署》§6.5。

运行时配置校验及失败处理见《C++ 引擎》§6.2。

<a id="sql-6"></a>

## 6 数据表示（Data Representation）

本章说明 JSON 字段如何对应 SQLite 列，避免标识符、概率和时间在转换时失真。

<a id="sql-6-1"></a>

### 6.1 标识符（Identifiers）

跨组件命名与 Discord 用户标识规则见《核心设计、日志与部署》§5.1、§5.3。

| 标识符 | 存储与用途 | 合法示例 |
| --- | --- | --- |
| `user_id` | Discord Snowflake 在 SQLite 中保存为 `TEXT`，在 JSON 中保存为字符串 | `"123456789012345678"` |
| `card_id` | `cards[].id` 对应 `inventory.card_id` 和 `draw_history.card_id`，均为十进制字符串 | `"1"`、`"1000"`、`"17001"` |
| `series` | 同时用作目录名、JSON 标识、卡池引用和背包筛选键 | `dragonmaid`、`frieren`、`series_01` |

- `card_id` 必须匹配 `^[1-9][0-9]*$`，禁止使用 `"0"`、`"001"`、`"-1"`、`"10.5"` 或 `"abc"` 等值。
- `series` 必须全局唯一且匹配 `^[a-z0-9_-]{1,32}$`，已发布的系列标识禁止修改。
- `user_id` 和 `card_id` 必须按字符串传递，禁止转换成 JavaScript `Number`。

<a id="sql-6-2"></a>

### 6.2 概率单位（Probability Units）

配置、引擎协议和数据库中的概率必须统一使用整数万分比（basis points，bp），范围为 0 至 10000。

- 写入 `draw_history.ur_rate_bp` 时必须校验并绑定本次抽卡使用的整数 `ur_rate_bp`，禁止写入下一抽的 `next_ur_rate_bp`。
- 玩家资料中的 `current_ur_rate_bp` 由引擎计算，禁止将它作为玩家状态的另一份副本写入 `users`。
- `weight` 必须按 §5.2 保存为相对权重，禁止将其当作概率或要求同档权重之和为 10000。

> SQLite 的 [INTEGER 类型亲和性（type affinity）](https://www.sqlite.org/datatype3.html#type_affinity) 和列的范围检查不能单独保证输入为整数。引擎必须在绑定参数前检查类型。

保底与概率分配见《核心设计、日志与部署》§2.3、§3.2，概率响应见《C++ 引擎》§4.1、§4.2，百分数展示见《Discord.js》§5.2。

<a id="sql-6-3"></a>

### 6.3 日期与时间戳（Dates and Timestamps）

| SQLite 列 | 存储类型 | 示例 |
| --- | --- | --- |
| `last_draw_day`、`draw_day` | `TEXT`，游戏日 | `2026-08-16` |
| `created_at`、`updated_at`、`first_obtained_at`、`drawn_at`、`applied_at` | `TEXT`，UTC 事件时间戳 | `2026-08-16T02:15:31Z` |

游戏日、`next_draw_at` 和时区转换的职责见《核心设计、日志与部署》§5.2，数据库禁止自行进行本地时区或夏令时转换。

<a id="sql-7"></a>

## 7 卡片编号分配（Card ID Allocation）

本章说明生成工具如何给新卡分配全局唯一的编号，并保持已发行卡片与玩家背包的对应关系。

<a id="sql-7-1"></a>

### 7.1 号段登记（Card Range Registry）

仓库根目录下的 `tools/card_ranges.json` 是系列预留号段的唯一数据源。登记文件规定可用范围，已发行编号与图片的对应关系由 §7.3 的原清单保留。 正式登记值按《核心设计、日志与部署》§4.4 由用户确认。阶段一可在每例独立的临时仓库副本中使用样例登记，禁止据此确定正式号段。

```json
{
  "dragonmaid": {
    "start_id": 1000,
    "reserved_count": 100
  },
  "frieren": {
    "start_id": 1100,
    "reserved_count": 100
  }
}
```

| 字段 | JSON 类型 | 规则 |
| --- | --- | --- |
| 顶层系列名 | string | 必须唯一，格式见 §6.1 |
| `start_id` | integer | 必须为正整数，表示首个可用编号 |
| `reserved_count` | integer | 必须为正整数，表示预留编号数量 |

- 新系列必须先登记号段，再运行生成工具。
- 生成工具必须按目录名查找号段，禁止通过命令行传入 `start_id`。
- 所有系列的预留号段必须互不重叠。

<a id="sql-7-2"></a>

### 7.2 号段边界（Reserved Range）

号段包含首尾两个编号，末尾编号按下式计算。

```text
e = s + n - 1
```

| 变量 | 含义 |
| --- | --- |
| `s` | 首个编号，对应 `start_id` |
| `n` | 预留数量，对应 `reserved_count` |
| `e` | 本系列最后一个可用编号 |

> 起始编号已经占用一个位置。从 1000 开始预留 100 个编号，最后一个是 1099，下一个系列可从 1100 开始。

| 系列 | 首个编号 | 预留数量 | 可用闭区间 |
| --- | ---: | ---: | --- |
| `dragonmaid` | 1000 | 100 | 1000–1099 |
| `frieren` | 1100 | 100 | 1100–1199 |
| `series_c`（新增示例） | 1200 | 100 | 1200–1299 |

- 每张卡的编号必须位于其所属系列的预留号段内。号段边界取自 §7.1，已占用编号取自 §8.1 的完整暂存副本。
- 号段不足以容纳新增卡片时必须停止，禁止自动扩容或借用其他系列的号段。

<a id="sql-7-3"></a>

### 7.3 已发行卡片（Published Cards）

更新已有系列时，生成工具必须先读取暂存区的 `staging/data/cards/<series>/cards.json`，再按系列和原始图片文件名匹配已有卡片。系列是否已发行只按下述发号记录判断，确认已发行的系列缺少清单时，停止生成并按本节恢复原映射。

**发号记录（Issued Series Record）**

`DATA_DIR/cards/issued_series.json` 记录已经分配过卡号的系列，是判断系列是否已发行的唯一依据。号段登记在首次生成前就已存在，图片也无法证明系列尚未发行，两者都禁止用作判断依据。

```json
{
  "series": ["dragonmaid", "frieren"]
}
```

- `series` 必须是字符串数组，元素符合 §6.1、互不重复，并按字节升序排列。
- 记录只增不减。禁止删除或改名已记录的系列，下架或移出卡池的系列同样保留。
- 记录只由生成工具在暂存区追加，随完整的 `data/` 一起发布、撤回和打包进内容版本，见《核心设计、日志与部署》§6.7、§8.9。管理员禁止手动编辑。
- 引擎不读取发号记录，`health` 也不核对它。引擎只枚举系列目录，见《C++ 引擎》§5.7。
- 发布流程须独立只读核对生产与候选两侧的记录及全部映射，见《核心设计、日志与部署》§6.6、§6.7。生成工具只对暂存输入负责，无法单凭系列记录识别输入前已发生的合法编号互换或同时删除定义和图片。

| 目标系列已记录 | 目标目录有 `cards.json` | 生成工具的处理 |
| --- | --- | --- |
| 否 | 否 | 首次发行。按 §7.4 分配编号，按 §8.5 先追加记录、再写入清单 |
| 是 | 是 | 更新已有系列，按下表保留已有卡片 |
| 是 | 否 | 清单丢失。以 `PUBLISHED_MANIFEST_MISSING` 停止，按下方规则处理，禁止重新编号 |
| 否 | 是 | 记录与清单矛盾。以 `ISSUE_RECORD_MISMATCH` 停止 |

- 生成工具必须核对 `staging/data/cards/` 下的全部系列。任一已记录系列缺少目录或 `cards.json` 时，必须以 `PUBLISHED_MANIFEST_MISSING` 停止。任一系列有清单却未记录时，必须以 `ISSUE_RECORD_MISMATCH` 停止。
- 记录文件缺失或格式非法且已有任何清单时，以 `ISSUE_RECORD_MISMATCH` 停止。无清单时仅对首次安装的全新输入创建记录。有效记录中已有系列却缺少清单时始终按上一条停止，即使当前无任何清单。首次安装资格由安装流程确认，不能据文件缺失推断生产历史。
- 发生上述错误时，禁止手改记录或补造清单。已有正式内容时从《核心设计、日志与部署》§6.7 第 1 步重新复制，生产内容同样不一致时按 §8.9 恢复最新已验证版本。首次安装中断时仅可由管理员按该文档 §8.4 核实后整体废弃未发行的失败副本并重新准备。历史不明时停止，生成工具不得自动清空或从其他目录补齐。

| 数据 | 重新生成时的处理 |
| --- | --- |
| `id` | 必须保留原值，禁止修改、重新分配或复用 |
| `series`、`rarity` | 禁止自动迁移到其他系列或修改稀有度 |
| 图片文件名 | 必须精确匹配，禁止自动改名或猜测替代文件 |
| `weight` | 必须保留现有权重，禁止重置为新卡默认值 |
| `display_name` | 已设置时必须原样保留，未设置时应当保持缺省 |

- 旧清单中的图片消失时必须报告 `PUBLISHED_CARD_MISSING`，禁止自动删除卡片定义。
- 禁止通过卡名或 `display_name` 生成编号。
- 已发布系列丢失 `cards.json` 时必须从最新的已验证内容版本恢复映射，禁止按新系列重新编号，见《核心设计、日志与部署》§8.9。

> 假设玩家背包中的 `"1001"` 原来代表卡片 A。后来加入一张排序更靠前的卡片 B，如果只凭图片从头生成清单，`"1001"` 就可能改为代表 B。数据库中的编号仍然有效，但所有持有该编号的玩家都会看到错误的卡。即使图片齐全，也无法据此可靠还原历史分配顺序、手动权重和展示名。

<a id="sql-7-4"></a>

### 7.4 确定性分配（Deterministic Allocation）

1. 先按 §7.3 保留暂存清单中所有已有卡片的编号，仅将新增卡片加入待分配列表。
2. 按 `N` → `R` → `SR` → `SSR` → `UR` 的顺序排列新增卡片。
3. 在同一稀有度内，按经过 Unicode NFC 规范化的文件名升序排列。
4. 依次取所属号段内尚未使用的最小编号，将其写为十进制字符串。
5. 检查所有新旧编号，确认没有越界、重复或跨系列冲突。

- 同一份旧清单、号段登记和输入图片必须得到相同结果。
- 禁止依赖文件系统枚举文件的原始顺序。
- 排序使用的规范化文件名禁止替代已发行卡片的原始文件名。

<a id="sql-7-5"></a>

### 7.5 冲突与错误码（Conflicts and Error Codes）

以下错误码属于 `build_cards_json.py`，引擎协议错误码见《C++ 引擎》§11.2。

| 生成工具错误码 | 触发条件 |
| --- | --- |
| `CARD_RANGE_NOT_FOUND` | 当前系列没有登记号段 |
| `CARD_ID_RANGE_OVERLAP` | 两个系列的预留号段存在交集 |
| `CARD_ID_RANGE_EXHAUSTED` | 剩余编号不足以分配给本次新增卡片 |
| `PUBLISHED_CARD_MISSING` | 原清单中已发行卡片的图片消失或被改名 |
| `PUBLISHED_MANIFEST_MISSING` | 发号记录中的系列在暂存区缺少目录或 `cards.json`，见 §7.3 |
| `ISSUE_RECORD_MISMATCH` | 发号记录缺失、格式非法或与暂存区的清单不一致，见 §7.3 |
| `INVALID_CARD_ID` | 编号格式非法、超出所属号段、系列内重复或与其他系列冲突 |

- 生成工具必须在写入前核对仓库登记的全部预留号段，并按 §8.1 在同一暂存副本中核对本系列与其他系列已占用的编号。
- 发现冲突时必须停止，禁止修改其他系列的数据来消除冲突。

<a id="sql-8"></a>

## 8 卡片生成工具（`build_cards_json.py`）

本章说明管理员如何在暂存目录（staging）生成完整的系列清单，并在校验失败时保留输入清单。

<a id="sql-8-1"></a>

### 8.1 输入与调用（Input and Invocation）

`tools/build_cards_json.py` 只接收一个参数，即暂存区内目标系列的目录路径。管理员从仓库根目录对每个有改动的系列分别执行一次，下例更新 `dragonmaid`。

```bash
python3 tools/build_cards_json.py \
  /var/lib/inudoge/staging/data/cards/dragonmaid
```

- 发布时必须在完整的 `staging/data/` 副本中操作，生成期间只持发布准备锁（Publication Lock），不持运维锁（Operations Lock），准备、持锁范围与切换流程见《核心设计、日志与部署》§6.7。
- 新建系列必须先按 §7.1 注册号段。
- 更新已有系列时，目标目录必须包含已发布的 `cards.json`、现有图片和准备新增的图片。
- 生成工具必须读取 `staging/data/cards/issued_series.json`，按 §7.3 判断目标系列是首次发行还是已发行，禁止仅凭号段登记或图片判断。
- 管理员修改 `weight` 或 `display_name` 时必须先编辑暂存清单，再运行生成工具。
- 全局编号检查必须读取 `staging/data/cards/` 下全部系列的清单，包括已下架或未列入 `pool.json` 的系列。
- 生成工具必须以本次生成结果替代目标系列的输入清单参与全局比较，禁止把同一系列的输入与输出计为两份。
- 生成工具从仓库读取 `tools/card_ranges.json`，从目标系列目录的上一级 `staging/data/cards/` 查找其他系列。禁止写入生产目录，禁止从生产 `data/`、本机调试数据或测试夹具补齐缺失的暂存映射或参与跨系列比较。

<a id="sql-8-2"></a>

### 8.2 文件名与图片（Filenames and Images）

图片名采用 `[RARITY]card_name.ext` 格式。

| 部分 | 规则 | 示例 |
| --- | --- | --- |
| `[RARITY]` | 必须保留方括号，稀有度必须为 §5.2 规定的大写值 | `[N]card_a.png` |
| `card_name` | 必须非空，用作 `name` | `[SR]tohru.jpg` |
| `.ext` | 必须为小写的 `.png`、`.jpg` 或 `.jpeg` | `[SSR]kanna.jpeg` |

- 扩展名含大写字母时，生成工具必须报错并列出文件名，提示将扩展名改为小写，禁止自动改名。例如 `[SR]tohru.JPG` 应当提示改为 `[SR]tohru.jpg`。
- 同一系列内的 `card_name` 必须在 Unicode NFC 规范化后唯一，比较时禁止包含稀有度前缀、扩展名或 `display_name`。
- 卡名冲突时必须停止生成，并列出全部冲突文件的完整文件名，包括稀有度和卡名。例如 `[SR]tohru.jpg` 与 `[UR]tohru.jpg` 位于同一系列时，两者都必须出现在错误信息中。
- 卡片标题 `[RARITY] 展示文本` 必须不超过 256 个 UTF-16 码元，展示文本为 `display_name`，缺省时为 `name`。该上限即 Discord 嵌入标题的长度上限，见《Discord.js》§6.1。超出时生成工具必须停止生成，报告 `CARD_TITLE_TOO_LONG` 及卡片编号和文件名，禁止截断或改写名称。

> NFC 规范化让同一字符的不同 Unicode 编码形式参与同一次比较。查重使用规范化后的卡名，已发行卡片的身份匹配仍按 §7.3 使用原始文件名。

生成工具按单个文件的字节数检查图片大小，常量以 [Discord 当前默认单文件限制](https://docs.discord.com/developers/reference#uploading-files) 为准。截至 2026-12-17，该值为 20 MiB。

```python
MAX_CARD_IMAGE_BYTES = 20 * 1024 * 1024
```

- 所有新旧图片必须逐一校验，超过 `MAX_CARD_IMAGE_BYTES` 时必须停止生成。
- 图片超过 2 MiB 时，生成工具必须输出警告，禁止因此报错或停止生成。硬上限 `MAX_CARD_IMAGE_BYTES` 保持不变。
- `MAX_CARD_IMAGE_BYTES` 及其边界测试必须与 Discord 默认单文件限制保持同步。
- 实际上传必须遵守当次交互的 [`attachment_size_limit`](https://docs.discord.com/developers/interactions/receiving-and-responding#interaction-object)，附件命名与上传见《Discord.js》§6.2。

> 背包每次翻页都会重新上传一张卡图，图片越大，每次翻页等待上传的时间越长。警告提醒管理员留意这类图片，发布上限仍由 `MAX_CARD_IMAGE_BYTES` 决定。

<a id="sql-8-3"></a>

### 8.3 生成步骤（Generation）

1. 按 §6.1 核对目录名 `series`，查找登记号段，按 §8.1 读取暂存区中的发号记录和系列清单，再按 §7.3 判断发行状态。
2. 扫描图片，按 §8.2 检查文件名、扩展名、稀有度、卡名唯一性和大小。
3. 将文件名解析为 `name`、`rarity` 和相对路径 `image_path`，按 §7.3 匹配已有卡片。
4. 保留已有卡片的 `id` 以及暂存清单中设置的 `weight` 和可选 `display_name`。
5. 按 §7.4 为新卡分配 `id`，将新卡 `weight` 初始化为 `1`。
6. 在内存中构造符合 §5.2 的完整结果，执行 §8.4 的全部检查。
7. 全部检查通过后，按 §8.5 写入暂存区。

<a id="sql-8-4"></a>

### 8.4 写入前校验（Pre-write Validation）

| 对象 | 必须拒绝的情况 |
| --- | --- |
| 输入图片 | 文件名非法、扩展名不支持、稀有度错误、卡名为空或图片超限 |
| 卡名 | 同一系列内 NFC 规范化后重名，包括跨稀有度重名 |
| 系列与号段 | 标识不符合 §6.1、未注册、号段重叠或剩余容量不足 |
| 新旧编号 | 非法、越界、重复或与其他系列冲突 |
| 已发行卡片 | 相对暂存输入发现图片消失、原始文件名被替换，或生成结果改变已有编号、系列及稀有度。跨版本的身份核对由正式发布负责，见 §7.3 |
| 权重 | `weight` 不是整数或超出 1 至 10000 的范围 |
| 发号记录 | 缺失或格式非法但暂存区已有清单、已记录系列缺少清单，或有清单的系列未记录 |
| 输出清单 | 不符合 §5.2 的字段结构，或已有编号、权重、展示名未按 §7.3 保留 |

- 任一项失败时，生成工具必须以非零退出码结束。
- 校验失败时禁止改写已有 `cards.json` 或留下半成品清单。

<a id="sql-8-5"></a>

### 8.5 原子写入与发布（Atomic Write and Publication）

步骤 1 至 3 只更新暂存区（Staging）的发号记录（Issued Series Record）和目标清单。步骤 4 至 5 属于正式发布流程，必须按《核心设计、日志与部署》§6.7 执行。已发行映射缺失时须先按 §7.3 恢复，不能以重新分配的编号继续发布。

1. 在暂存区的目标系列目录内创建临时文件。
2. 将完整 JSON 写入临时文件并检查写入是否成功。
3. 只有写入成功后，才可通过原子重命名（atomic rename）替换暂存区的 `cards.json`。
4. 全部改动系列生成成功后，由发布流程按《核心设计、日志与部署》§6.6、§6.7 在持锁状态核对起点和两侧身份，再以 `inudoge` 身份用暂存 `DATA_DIR` 和生产 `DB_PATH`、`MIGRATION_DIR` 执行 `health`，检查项见《C++ 引擎》§4.4。
5. 所有检查通过后才可停服并整体切换 `data/`。按《核心设计、日志与部署》§6.7 在开放玩家操作前完成生产复查和归档验证，按内容提交点（Commit Point）区分失败处理。

- 禁止直接覆盖写入 `cards.json`。
- 临时文件写入失败时必须保留输入清单，禁止继续发布。
- 生成工具禁止切换生产目录或改写其他系列的清单。
- 首次发行时，必须先在 `staging/data/cards/` 内创建同目录临时文件，按步骤 1 至 3 原子写入追加了目标系列的 `issued_series.json`，成功后再在目标系列目录内写入 `cards.json`。中断后最多留下「已记录但无清单」，下次生成按 §7.3 停止，禁止因中断而重新编号或手动删除记录项。

> 单文件原子写入保护暂存清单。生产发布以完整的 `data/` 为单位，确保所有系列、图片与配置来自同一份已验证的内容。

<a id="sql-9"></a>

## 9 数据验收与恢复（Data Acceptance and Recovery）

本章给出可在隔离环境中验证的数据结果，以及恢复后必须核对的卡片映射。

<a id="sql-9-1"></a>

### 9.1 数据测试（Data Tests）

测试必须使用独立的临时数据库、配置和卡片目录，禁止访问生产数据。

| 执行位置 | 负责验证 |
| --- | --- |
| `tests/tools/` | 用 Python 验证号段、编号、图片、已发行映射、重复生成与原子写入（Atomic Write），见《核心设计、日志与部署》§11.5 |
| `tests/engine_integration/` | 用 Python 调用实际引擎，使用临时 SQLite 验证事务、并发、版本与迁移、引用及检查结果，见《C++ 引擎》§12.2 |
| `tests/deploy/` | 在目标设备的隔离环境演练完整发布、撤回与 §9.2 的恢复场景，见《核心设计、日志与部署》§11.4 |

共享测试夹具（Test Fixtures）位于 `tests/fixtures/`，先复制到用例独立的临时目录再修改。默认本地测试与目标环境演练的范围见《核心设计、日志与部署》§11.6。

| 测试场景 | 必须满足的结果 |
| --- | --- |
| 数据库文件缺失 | 只有 `migrate` 能建库，其他操作失败后路径下仍无数据库文件 |
| 写权限检查 | `health` 只探测事务并回滚，检查前后玩家数据、迁移记录和日志模式均不变 |
| 空库首次迁移，随后再次执行 | 首次建表和索引成功，每个版本都有校验和，再次执行不重复应用 |
| 旧库、目标版本库、超前版本库 | 普通操作分别得到 `SCHEMA_OUTDATED`、兼容通过、`SCHEMA_TOO_NEW` |
| 已执行迁移被改动 | `migrate` 返回 `MIGRATION_ERROR`，其余迁移未执行 |
| 跨平台迁移文件 | 按 §4.2、§4.3 核对同一版本的编码、换行、文件字节和校验结果，测试改动只作用于临时副本 |
| 迁移校验和格式 | 写入的 `checksum` 为文件原始字节的 SHA-256 小写十六进制，与 `sha256sum` 结果一致。尚未执行的文件带 BOM 或含 CR 时返回 `MIGRATION_ERROR` 且不执行任何新迁移，已执行版本只按校验和核对 |
| 当前迁移中途失败 | 本版本的结构与版本记录一并回滚，先前已提交版本保留 |
| 重建表成功或失败 | 带重建标记的迁移在事务外切换外键，提交前检查引用，结束后外键恢复开启。未带标记的迁移删除表时返回 `MIGRATION_ERROR`，玩家数据与版本记录不变 |
| 卡片标题长度 | `[RARITY] 展示文本` 恰为 256 个 UTF-16 码元时生成成功，多 1 个码元（含代理对字符）时停止生成并报告 `CARD_TITLE_TOO_LONG`，暂存文件不变 |
| 未建档查询 | `profile` 计数为零、`drew_today` 为 `false`，默认设置下 `current_ur_rate_bp` 为 `200`，`inventory` 为空，均不创建玩家 |
| 同一玩家同日并发抽卡 | 正常锁等待范围内仅一次成功，另一请求取得当日卡片，历史只有一条 |
| 跨游戏日抽到重复卡 | 背包行数和首次获得时间不变，历史与总次数各增加一次，保底按实际结果更新 |
| 写历史失败 | 玩家状态与背包改动一并回滚 |
| 卡池无效或系列已下架、移除 | 卡片定义完整且其他依赖有效时，背包仍能解析已有卡片，个人资料仍可查询 |
| 当日已抽后损坏卡池 | 清单有效时取回相同的 `today_card`，三张业务表不变，未抽玩家的新请求失败且无部分写入 |
| 图片检查范围 | 下架系列图片缺失时新抽卡不受影响，`health` 报错。启用系列缺图时新抽卡失败并回滚 |
| 历史概率 | `001_initial.sql` 中 `ur_rate_bp` 为非空整数列。`0`、`200`、`10000` 可写，`-1`、`10001` 和 `NULL` 被拒绝。应用绑定前拒绝非整数 |
| 抽卡快照 | 默认设置下抽前连续未中 49 次，本次未中时历史与响应的 `ur_rate_bp` 均为 `200`，`next_ur_rate_bp` 为 `400` |
| 游戏设置 | §5.4 示例通过。拒绝缺字段、非整数、概率越界、五项之和不为 10000、非 UR 合计为零、增量为零或上限低于基础 UR 的输入 |
| 卡片权重 | 新卡默认为 `1`，`1` 和 `10000` 通过，`0`、`10001` 和非整数被拒绝。同档权重 `1`、`1`、`3` 按原值保留 |
| 系列标识 | 1 和 32 个合法字符通过，空串、33 个字符、大写字母或非法符号被拒绝 |
| 重复构建与新增卡片 | 打乱文件枚举顺序不改变结果，原编号、权重和可选展示名保留 |
| 号段冲突、旧卡缺失或非法输入 | 按 §7.5、§8.4 拒绝，旧清单和生产目录不变 |
| 暂存区全局编号 | 仅在暂存区的下架系列中制造编号冲突，生成必须失败，禁止回退读取生产清单 |
| 手动修改后重建 | 暂存清单中的新权重及 `display_name` 保留，缺省展示名保持缺省，编号不变 |
| 首次发行与清单丢失 | 在两个独立副本中分别验证。两个系列均已登记号段、有图片、无清单。未记录的系列首次发行并追加记录，已记录的系列以 `PUBLISHED_MANIFEST_MISSING` 失败，记录和暂存清单不变 |
| 发号记录不一致 | 记录缺失或格式非法但已有清单、有清单的系列未记录时以 `ISSUE_RECORD_MISMATCH` 失败。首次安装的全新输入无任何清单时创建记录。追加记录后写清单失败，再次生成被拒绝 |
| 图片扩展名 | 三种小写扩展名通过，大写或混合大小写必须报错并提示改名，不支持的格式被拒绝 |
| 系列内重名 | 跨稀有度、跨扩展名及 NFC 等价卡名均报错，列出全部冲突文件。不同系列同名不冲突 |
| 图片大小边界 | 其他条件合法时，等于上限通过，比上限多 1 字节即拒绝 |
| 图片大小警告 | 其他条件合法时，等于 2 MiB 不输出警告，比 2 MiB 多 1 字节输出警告且生成成功 |
| 写入中断与发布 | 校验失败不改文件。两次写入间中断时遵守 §8.5。发布预检失败不切换，提交前失败按实际进度撤回，提交后故障停服并保留已验证的新内容和玩家记录 |
| 跨版本身份 | 由发布流程验证合法编号互换、旧卡定义与图片同时消失、下架系列改名均被拒绝。仅调整权重和展示名可通过身份核对 |

<a id="sql-9-2"></a>

### 9.2 备份与恢复边界（Backup and Restore Scope）

数据库快照与完整的 `data/` 内容版本必须分开保存，生成时机、校验和、保留数量、互斥锁、异机副本与恢复顺序见《核心设计、日志与部署》§8.9。

`tests/deploy/` 中的恢复演练必须分别验证以下场景，`card_refs` 检查的返回结构见《C++ 引擎》§4.4。

| 场景 | 必须满足的结果 |
| --- | --- |
| 备份与互斥 | 数据库快照和内容归档各自有可核验的 `.sha256`，备份、更新、发布和恢复不能并发修改同一份数据 |
| 数据库访问身份 | 由 `root` 调度的脚本必须以 `inudoge` 身份打开数据库，快照先写入 `db/`，归档归 `root` 所有，运行账户仍能写入 WAL 和 SHM |
| 生产内容完好 | 恢复选定的数据库快照时保持 `data/` 不变，禁止用较旧内容覆盖现有映射 |
| 生产内容损坏或丢失 | 在独占空目录恢复最新已验证内容版本，保留正在准备的发布副本与 `data.base` 原样，核对 `issued_series.json`、清单、图片、配置、权重及可选展示名与该版本一致 |
| 较早数据库与最新内容 | 背包及历史中的每个编号仍能解析到对应系列、卡片和图片，包括下架或移出卡池的系列，禁止重新编号 |
| 较新数据库与缺卡内容 | 分别构造仅背包引用、仅历史引用的缺失编号，其他前置项通过时 `checks.card_refs` 为 `CARD_NOT_FOUND`，禁止启动服务 |
| 完整性与数据边界 | 旧 WAL 和 SHM 已隔离，`PRAGMA quick_check` 返回 `ok`，启动前后 `health` 均通过。恢复结果仅包含快照时已提交的数据，快照之后的抽卡记录会丢失 |
