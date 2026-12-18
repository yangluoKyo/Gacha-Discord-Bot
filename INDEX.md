# inudoge · 任务导航

先查 [当前进度](PROJECT_STATE.md)，按 [工作规范](AGENTS.md) 选择一行。主读列定位实现依据，右列按受影响的接口补读。验证用例在末表。阶段目标见 C§10.1–10.7。

| 代号 | 原文件 | 原文章节锚点（Anchor）前缀 |
| --- | --- | --- |
| C | [inudoge — 核心设计、日志与部署.md](<docs/inudoge — 核心设计、日志与部署.md>) | `core` |
| S | [inudoge — SQL 与数据架构.md](<docs/inudoge — SQL 与数据架构.md>) | `sql` |
| E | [inudoge — C++ 引擎.md](<docs/inudoge — C++ 引擎.md>) | `engine` |
| B | [inudoge — Discord.js.md](<docs/inudoge — Discord.js.md>) | `bot` |

例如 [S§7.3](<docs/inudoge — SQL 与数据架构.md#sql-7-3>) 对应 `<a id="sql-7-3"></a>`。精确搜索该标记，从后面的标题读到下一同级或更高级标题，避开目录。范围含两端。找不到时检查原文目录和版本，勿猜测节号。

## 架构调整导航（Repository Changes）

查阅 [待修订清单](docs/DESIGN_CHANGE_SUMMARY.md) 对照原文与计划路径。以下为目标分工，完成度见状态文件。

| 入口 | 相关章节 | 计划验证位置 |
| --- | --- | --- |
| `tools/`、`config/` | S§7.1–7.5、S§8.1–8.5、S§5.1–5.4 | `tests/tools/` |
| `engine/CMakeLists.txt`、`engine/third_party/` | E§2.1、E§5.1 | `tests/engine_unit/` |
| `probability.cpp`、`rng.cpp` | E§5.9、E§8.1–8.4 | `tests/engine_unit/` |
| `migration.cpp`、`db.cpp` | E§5.6、S§4.1–4.5 | `tests/engine_integration/` |
| `bot/services/`、`bot/presentation/` | B§4.1–4.6、B§6.1–6.3、B§9.1–9.2 | `tests/bot/` |
| `deploy/lib/`、`deploy/systemd/` | C§8.2–8.4、C§8.6、C§8.8–8.9 | `tests/deploy/` |

## 项目与共享约定（Shared Contracts）

| 任务或入口 | 主读 | 关联依赖 |
| --- | --- | --- |
| 目标、范围、组件分工 | C§1.1、C§4.5 | E§1.1–1.2、B§1.1、S§1.1 |
| 开发目录与安装路径 | C§4.1–4.2 | E§5.1、B§2.1、S§1.2、S§4.2 |
| 环境变量（Environment Variables）、运行时来源 | C§4.3–4.4 | E§2.2–2.3、B§3.1、S§1.1 |
| ID、命名、概率单位、术语 | C§5.1、C§5.3–5.4 | S§6.1–6.2、E§3.7、B§5.2 |
| 游戏日（Game Day）、重置、`game_time.cpp` | C§5.2、E§7.1–7.2 | E§5.10、S§6.3、B§5.1、C§6.5 |

## 静态数据与内容工具（Static Data and Content Tooling）

| 任务或入口 | 主读 | 关联依赖 |
| --- | --- | --- |
| 系列、卡片身份、`tools/card_ranges.json` | S§6.1、S§7.1–7.2 | C§2.4、C§2.6、C§6.1、S§7.5 |
| 已发行卡、增量分配、编号冲突 | S§7.3–7.5 | C§6.6、S§8.1、S§8.4，清单丢失见 C§8.9 |
| `build_cards_json.py`、`cards.json` | S§5.1–5.2、S§8.1–8.5 | S§7.3–7.5、E§6.4、C§6.7 |
| 图片命名、NFC 重名、大小与附件 | S§8.2、B§6.2 | E§5.7、E§6.4、B§10.3 |
| `pool.json`、`settings.json` 与静态校验 | S§5.3–5.4、E§6.2–6.5 | C§2.2–2.3、C§3.1–3.4、E§5.8 |
| 新增、下架、返场、改权重、设置或展示名 | C§6.1–6.6、C§6.8 | S§7.3、S§8.3、B§6.1，整体发布见 C§6.7 |

## 数据库与引擎（Database and Engine）

| 任务或入口 | 主读 | 关联依赖 |
| --- | --- | --- |
| CMake 构建、`db.cpp`、连接与锁等待 | E§2.1、E§5.6、S§2.6 | E§2.2、B§4.3 |
| `001_initial.sql`、三张业务表、索引 | S§2.1–2.5 | S§4.1、S§6.1–6.3、E§5.6 |
| 迁移（Migration）、版本校验、表重建 | S§4.1–4.5、E§6.6 | `migrate` 接口 E§4.5，失败恢复 C§8.8–8.9 |
| 进程协议（Process Protocol）、版本与响应 | E§3.1–3.7 | B§4.1–4.5、C§8.4 |
| `main.cpp`、`parser.cpp`、`normalize.cpp`、`validator.cpp` | E§5.2–5.5、E§6.1 | E§1.2、E§5.11，字段按 E§4.1–4.5 选对应操作 |
| `card_repository.cpp`、`pool.cpp`、缺图与下架 | E§5.7–5.8、E§6.3–6.5 | E§1.2、S§5.2–5.3、C§2.6 |
| UR 保底（Pity）、加权抽样（Weighted Sampling）、`rng.cpp` | C§2.2–2.3、C§3.1–3.4、E§8.1–8.4 | E§5.9、E§6.2、S§6.2、E§12.3 |
| `draw` 新抽卡与跨日重复卡 | E§4.1、E§9.1–9.2、S§3.1 | C§2.1、C§2.5、E§7.1、E§6.5、B§5.1 |
| 同日并发、取回当日结果、卡池损坏 | S§3.2、E§9.2 | S§2.5、E§1.2、E§4.1、B§4.4、B§5.1 |
| `profile`、未建档统计 | E§4.2、S§2.2–2.4 | E§1.2、S§6.2、B§5.2 |
| `inventory`、筛选、数值排序与分页 | E§4.3、E§10.1–10.4 | S§2.3、E§5.7、B§5.3、B§7.1 |
| `health` 八项检查、首错、`card_refs` | E§4.4、E§6.6 | E§2.2、S§2.4、S§2.6、C§6.7、C§7.2 |

## Discord 交互（Discord Interactions）

| 任务或入口 | 主读 | 关联依赖 |
| --- | --- | --- |
| Node.js、依赖、命令注册、`env.js`、`constants.js` | B§2.1–2.3、B§3.1–3.2 | B§8.1、C§4.3、C§8.4、C§8.6、C§8.8 |
| `engineRunner.js`、`EPIPE`、超时、队列、输出限制 | B§4.1–4.6 | B§3.2、E§2.3、E§3.5–3.7、S§2.6 |
| `/draw`、`/inudoge profile`、`/inudoge inventory` | 分别读 B§5.1、B§5.2、B§5.3 | 分别对应 E§4.1、E§4.2、E§4.3，共用 B§1.1、B§4.4、B§8.1 |
| 卡片消息、附件替换、颜色 | B§6.1–6.3、B§7.3 | S§5.2、S§8.2、E§4.1、E§4.3 |
| `inventoryPagination.js`、`customId`、按钮并发 | B§7.1–7.3 | B§5.3、B§8.2、S§6.1、E§10.3 |
| `permissionService.js`、可见性、所有者检查 | B§8.1–8.2、B§1.1 | B§7.3、B§9.1 |
| 错误码（Error Codes）、玩家文案、诊断 | E§11.1–11.3、B§4.5、B§9.1–9.2 | E§3.5、B§4.4、C§7.1。生成工具另见 S§7.5 |

## 发布、部署与运维（Release and Operations）

| 任务或入口 | 主读 | 关联依赖 |
| --- | --- | --- |
| 暂存、`data.base`、内容切换与撤回 | C§6.7、S§8.5 | E§4.4、C§7.2、C§8.2、C§8.9 |
| 账户权限、校时、systemd、安装与启停 | C§8.1–8.5 | E§2.1–2.3、E§4.4–4.5、S§4.5、B§2.3 |
| 日志、`logs.sh`、`notify.sh`、`check.sh` | C§7.1–7.2、C§8.7 | B§9.2、C§8.3、C§8.9、E§4.4 |
| `update.sh`、故障回滚（Rollback） | C§8.6、C§8.8 | C§8.4、C§8.9、S§4.4–4.5、B§2.3 |
| 运维锁、`backup.sh`、快照与内容恢复 | C§8.9、S§9.2 | C§6.7、C§8.2、E§4.4、S§7.3 |

## 验证与验收（Verification and Acceptance）

| 验证对象 | 用例与方法 | 稳定版对照 |
| --- | --- | --- |
| 内容工具、数据一致性与恢复 | S§9.1–9.2、C§11.2 | C§9.4 |
| 引擎单元测试（Unit Tests）与分布检验 | C§11.1、E§12.1、E§12.3 | C§9.1–9.2 |
| 引擎集成测试（Integration Tests） | C§11.2、E§12.2、S§9.1 | C§9.1–9.2、C§9.4 |
| Bot 调用、命令与交互 | C§11.3、B§10.1–10.3 | C§9.3 |
| 部署演练（Deployment Rehearsal） | C§11.4、S§9.2 | C§9.5 |
| 最终验收（Acceptance Tests） | C§10.7 | C§9.1–9.6 全部 |
