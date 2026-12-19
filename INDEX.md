# inudoge · 任务导航

先查 [当前进度](PROJECT_STATE.md)，按 [工作规范](AGENTS.md) 选择一行。主读列定位实现依据，右列按受影响的接口补读。验证用例在末表。阶段目标见 C§10.1–10.7。

| 代号 | 原文件 | 原文章节锚点（Anchor）前缀 |
| --- | --- | --- |
| C | [inudoge — 核心设计、日志与部署.md](<docs/inudoge — 核心设计、日志与部署.md>) | `core` |
| S | [inudoge — SQL 与数据架构.md](<docs/inudoge — SQL 与数据架构.md>) | `sql` |
| E | [inudoge — C++ 引擎.md](<docs/inudoge — C++ 引擎.md>) | `engine` |
| B | [inudoge — Discord.js.md](<docs/inudoge — Discord.js.md>) | `bot` |

例如 [S§7.3](<docs/inudoge — SQL 与数据架构.md#sql-7-3>) 对应 `<a id="sql-7-3"></a>`。精确搜索该标记，从后面的标题读到下一同级或更高级标题，避开目录。范围含两端。找不到时检查原文目录和版本，勿猜测节号。

## 项目与共享约定（Shared Contracts）

| 任务或入口 | 主读 | 关联依赖 |
| --- | --- | --- |
| 目标、范围、组件分工 | C§1.1、C§4.5 | E§1.1–1.2、B§1.1、S§1.1 |
| 仓库结构、Git 管理与安装路径 | C§4.1–4.2、C§4.5 | E§5.1、B§2.1、S§1.2、S§4.2 |
| 任务规格、`tasks/TEMPLATE.md`、任务看板 | C§4.1、[AGENTS.md](AGENTS.md) | [PROJECT_STATE.md](PROJECT_STATE.md)、[tasks/](tasks/) |
| `local/.env`、环境变量（Environment Variables）与数据隔离 | C§4.3–4.4、C§4.6 | E§2.2–2.3、B§3.1、S§1.1–1.2 |
| ID、命名、概率单位、术语 | C§5.1、C§5.3–5.4 | S§6.1–6.2、E§3.7、B§5.2 |
| 游戏日（Game Day）、重置、`game_time.cpp` | C§5.2、E§7.1–7.2 | E§5.10、S§6.3、B§5.1、C§6.5 |

## 静态数据与内容工具（Static Data and Content Tooling）

| 任务或入口 | 主读 | 关联依赖 |
| --- | --- | --- |
| 系列、卡片身份、`tools/card_ranges.json` | S§6.1、S§7.1–7.2 | C§2.4、C§2.6、C§6.1、S§7.5 |
| 已发行卡、增量分配、编号冲突、跨版本身份比较 | S§7.3–7.5、C§6.6–6.7 | S§8.1、S§8.4，首次中断见 C§8.4，生产恢复见 C§8.9 |
| `tools/build_cards_json.py`、`cards.json`、发号记录 `issued_series.json` | S§5.1–5.2、S§7.3、S§8.1–8.5 | S§7.4–7.5、E§6.4、C§6.1、C§6.7、C§8.9 |
| 图片命名、NFC 重名、大小与附件 | S§8.2、B§6.2 | E§5.7、E§6.4、B§10.3 |
| `config/`、`pool.json`、`settings.json` 与静态校验、D5 正式取值 | S§5.3–5.4、E§6.2–6.5 | C§4.4、C§10.1、C§2.2–2.3、C§3.1–3.4、E§5.8 |
| 新增、下架、返场、改权重、设置或展示名 | C§6.1–6.6、C§6.8 | S§7.3、S§8.3、B§6.1，整体发布见 C§6.7 |

## 数据库与引擎（Database and Engine）

| 任务或入口 | 主读 | 关联依赖 |
| --- | --- | --- |
| 构建、`engine/CMakeLists.txt`、`engine/third_party/`、`inudoge_core`、`inudoge_engine` | E§2.1、E§5.1 | E§12.1、C§8.4、C§9.2 |
| `db.cpp`、连接与锁等待 | E§5.6、S§2.6 | E§2.2、B§4.3 |
| `001_initial.sql`、三张业务表、索引 | S§2.1–2.5 | S§4.1、S§6.1–6.3、E§5.6 |
| 迁移（Migration）、`migration.cpp`、`actions/migrate.cpp`、`sha256.cpp`、版本校验、迁移校验和与表重建 | E§5.12、S§4.1–4.5 | E§4.5、E§5.6、E§6.6、E§12.1，失败恢复 C§8.8–8.9 |
| 进程协议（Process Protocol）、版本与响应 | E§3.1–3.7 | B§4.1–4.5、C§8.4 |
| `main.cpp`、`parser.cpp`、`normalize.cpp`、`validator.cpp`、`actions.h` | E§5.2–5.5、E§6.1 | E§1.2、E§5.11，字段按 E§4.1–4.5 选对应操作 |
| `card_repository.cpp`、`pool.cpp`、缺图与下架 | E§5.7–5.8、E§6.3–6.5 | E§1.2、S§5.2–5.3、C§2.6 |
| UR 保底（Pity）、加权抽样（Weighted Sampling）、`probability.cpp`、`rng.cpp` | E§5.9、E§5.13、E§8.1–8.4 | C§2.2–2.3、C§3.1–3.4、E§6.2、E§6.5、S§6.2、E§12.3 |
| `draw` 新抽卡与跨日重复卡 | E§4.1、E§9.1–9.2、S§3.1 | C§2.1、C§2.5、E§7.1、E§6.5、B§5.1 |
| 同日并发、取回当日结果、卡池损坏 | S§3.2、E§9.2 | S§2.5、E§1.2、E§4.1、B§4.4、B§5.1 |
| `profile`、未建档统计 | E§4.2、S§2.2–2.4 | E§1.2、E§5.13、S§6.2、B§5.2 |
| `inventory`、筛选、数值排序与分页 | E§4.3、E§10.1–10.4 | S§2.3、E§5.7、B§5.3、B§7.1 |
| `health` 八项检查、首错、`card_refs` | E§4.4、E§6.6 | E§2.2、S§2.4、S§2.6、C§6.7、C§7.2 |

## Discord 交互（Discord Interactions）

| 任务或入口 | 主读 | 关联依赖 |
| --- | --- | --- |
| Node.js、依赖、命令注册、`env.js`、`constants.js` | B§2.1–2.3、B§3.1–3.2 | B§8.1、C§4.3、C§8.4、C§8.6、C§8.8 |
| `bot/services/`、`engineRunner.js`、`engineProtocol.js`、`EPIPE`、超时、队列、输出限制 | B§4.1–4.6 | B§3.2、E§2.3、E§3.5–3.7、S§2.6 |
| `/draw`、`/inudoge profile`、`/inudoge inventory` | 分别读 B§5.1、B§5.2、B§5.3 | 分别对应 E§4.1、E§4.2、E§4.3，共用 B§1.1、B§4.4、B§8.1 |
| `bot/presentation/`、`profileMessage.js`、`formatters.js` | B§5.1–5.2、B§6.1 | E§3.7、E§4.2、S§6.2–6.3 |
| `cardMessage.js` 卡片消息、附件替换、卡图降级、颜色 | B§6.1–6.3、B§7.3 | S§5.2、S§8.2、E§1.2、E§4.1、E§4.3、E§6.4、B§9.2 |
| `inventoryPagination.js`、`customId`、按钮并发 | B§7.1–7.3 | B§5.3、B§8.2、S§6.1、E§10.3 |
| `permissionService.js`、可见性、所有者检查 | B§8.1–8.2、B§1.1 | B§7.3、B§9.1 |
| 错误码（Error Codes）、`errorMessages.js` 玩家文案、`logger.js` 诊断 | E§11.1–11.3、B§4.5、B§9.1–9.2 | E§3.5、B§4.4、C§7.1。生成工具另见 S§7.5 |

## 发布、部署与运维（Release and Operations）

| 任务或入口 | 主读 | 关联依赖 |
| --- | --- | --- |
| 发布准备锁（Publication Lock）、`data.base`、身份比较、内容提交点（Commit Point）与撤回 | C§6.6–6.7、S§8.5 | E§4.4、C§7.2、C§8.2、C§8.9、C§11.4 |
| 账户权限、校时、`deploy/systemd/`、安装与启停 | C§8.1–8.5 | E§2.1–2.3、E§4.4–4.5、S§4.5、B§2.3 |
| 日志、`logs.sh`、`notify.sh`、`check.sh` | C§7.1–7.2、C§8.7 | B§9.2、C§8.3、C§8.9、E§4.4 |
| `update.sh`、故障回滚（Rollback） | C§8.6、C§8.8 | C§8.4、C§8.9、S§4.4–4.5、B§2.3 |
| `deploy/lib/`、`common.sh`、`engine.sh`、`lock.sh` | C§8.2、C§8.4、C§8.6、C§8.8 | C§6.7、C§7.2、C§8.9、C§11.4 |
| 运维锁、`backup.sh`、快照与独立恢复目录 | C§8.9、S§9.2 | C§4.2、C§6.7、C§8.2、E§4.4、S§7.3 |

## 验证与验收（Verification and Acceptance）

| 验证对象 | 用例与方法 | 稳定版对照 |
| --- | --- | --- |
| `tests/run_all.py`、`tests/fixtures/` 与隔离范围 | C§11.6、C§4.6、S§9.1 | C§9.6 |
| `tests/tools/` 内容工具与暂存布局 | C§11.5、S§9.1、C§10.1 | C§9.4 |
| `tests/engine_unit/`、`inudoge_engine_tests` 单元测试（Unit Tests）与分布检验 | C§11.1、E§12.1、E§12.3 | C§9.1–9.2 |
| `tests/engine_integration/` 引擎集成测试（Integration Tests） | C§11.2、E§12.2、S§9.1 | C§9.1–9.2、C§9.4 |
| `tests/bot/`、`npm test`、命令与交互 | C§11.3、B§10.1–10.3 | C§9.3 |
| `tests/deploy/` 部署演练（Deployment Rehearsal）与恢复 | C§11.4、S§9.2 | C§9.4–9.5 |
| 最终验收（Acceptance Tests） | C§10.7 | C§9.1–9.6 全部 |
