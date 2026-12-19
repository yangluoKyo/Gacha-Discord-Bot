# inudoge · 项目状态

**更新于 2026-12-18 · v2.2 共 51 项有效任务，阶段一尚未开始。** 仓库结构与原始设计文档的提交（Commit）为 `ef16c95`。已有空占位文件和第三方头文件，业务实现、项目测试与部署均尚未开始。

新会话先读 [AGENTS.md](AGENTS.md)，再用 [INDEX.md](INDEX.md) 定位下述代号和章节。下表列的是计划交付物，不能据此推断目录或文件已经存在。

## 设计基线（Design Baseline）

《Discord.js》为 `2026.12.19` 版（TASK-0503，PR #2 已合并）。《SQL 与数据架构》《核心设计、日志与部署》由 TASK-0102 升为 `2026.12.19`（PR #3 已合并），《C++ 引擎》在 TASK-0203 分支上升为 `2026.12.19`（待合并）。C 管理核心规则与运维，S 管理数据，E 管理引擎，B 管理 Discord 交互。引擎协议版本（Protocol Version）为 `1`（E§3.6）。数据库结构版本（Schema Version）独立管理，目前尚未建库。E§4.4–4.5 中的示例数字不代表已应用版本。

## 阶段与模块（Roadmap and Modules）

| 阶段与依据 | 范围 | 代码实现 | 测试与验收 |
| --- | --- | --- | --- |
| 一 · [静态数据与内容工具（Static Data and Content Tooling）](<docs/inudoge — 核心设计、日志与部署.md#core-10-1>) | 系列号段、生成工具、清单、配置结构与整数类型、完整暂存布局 | 尚未开始 | 尚未开始 |
| 二 · [数据库基础（Database Foundation）](<docs/inudoge — 核心设计、日志与部署.md#core-10-2>) | SQLite 封装、迁移机制、表、约束、索引和事务辅助函数 | 尚未开始 | 尚未开始 |
| 三 · [引擎核心（Engine Core）](<docs/inudoge — 核心设计、日志与部署.md#core-10-3>) | 请求处理、时钟、随机抽样、卡片仓库、卡池、`draw` | 尚未开始 | 尚未开始 |
| 四 · [查询与运维操作（Read and Operational Actions）](<docs/inudoge — 核心设计、日志与部署.md#core-10-4>) | `profile`、`inventory`、`health`、`migrate` 操作入口 | 尚未开始 | 尚未开始 |
| 五 · [交互层（Discord Bot）](<docs/inudoge — 核心设计、日志与部署.md#core-10-5>) | Discord.js 调用、命令、卡片、翻页、权限及错误处理 | 尚未开始 | 尚未开始 |
| 六 · [生产部署（Production Deployment）](<docs/inudoge — 核心设计、日志与部署.md#core-10-6>) | Pi、systemd、安装更新、完整内容发布演练、日志通知、备份、恢复与回滚 | 尚未开始 | 尚未开始 |
| 七 · [验收（Acceptance Tests）](<docs/inudoge — 核心设计、日志与部署.md#core-10-7>) | 按 C§9.1–9.6 逐项核验稳定版 | 尚未开始 | 尚未开始 |

所有测试的编写与执行均尚未开始，包括内容与数据检查、引擎单元测试（Unit Tests）与集成测试（Integration Tests）、统计分布检验（Goodness-of-fit Test）、Bot 测试及部署演练。暂无通过或失败记录。

## 任务看板（Task Board）

**TASK-0503 已合并，TASK-0101 可以开始。TASK-0102 已合并（PR #3）。TASK-0203、TASK-0510 已获批，待依次合并。** TASK-0613 可以讨论。★ 任务仅做设计决定（Design Decision），须列出原文冲突或缺口、影响、可选方案和建议，由用户明确批准后再同步权威章节。AI 不得自行定案或写代码。

阶段一至六共 50 项，阶段七仅 TASK-0701。已取消的 2 项及协作准备 TASK-0100 不计入 51 项。任务拆分本身记录在 [TASK-0001](tasks/TASK-0001.md)。编号按所属阶段保留，执行顺序看前置列。阶段一已有详细规格，后续按 [TEMPLATE.md](tasks/TEMPLATE.md) 逐步补齐。

| 编号 | 标题 | 状态 | 前置 | 分支 / PR |
| --- | --- | --- | --- | --- |
| [TASK-0100](tasks/TASK-0100.md) | 仓库结构加入 `tasks/` | 已完成 | — | #1 |
| [TASK-0101](tasks/TASK-0101.md) | 号段登记与测试基础 | 待开始 | TASK-0503 | — |
| [TASK-0102](tasks/TASK-0102.md) | ★ 首次发行与清单丢失判定 | 已完成 | — | #3 |
| [TASK-0103](tasks/TASK-0103.md) | 图片解析与增量编号生成 | 待开始 | TASK-0101、TASK-0102 | — |
| [TASK-0104](tasks/TASK-0104.md) | 全局校验与原子写入（Atomic Write） | 待开始 | TASK-0103 | — |
| [TASK-0105](tasks/TASK-0105.md) | 卡池与游戏设置模板 | 待开始 | TASK-0101 | — |
| [TASK-0106](tasks/TASK-0106.md) | 完整暂存布局与生成验证 | 待开始 | TASK-0104、TASK-0105 | — |
| TASK-0201 | C++ 构建系统（Build System） | 待开始 | TASK-0106 | — |
| TASK-0202 | SQLite 连接与事务封装（Transaction Management） | 待开始 | TASK-0201 | — |
| [TASK-0203](tasks/TASK-0203.md) | ★ 迁移校验和（Migration Checksum）规则 | 待审查 | — | `task/TASK-0203-migration-checksum` |
| TASK-0204 | 数据库迁移机制与表重建（Table Rebuild） | 待开始 | TASK-0202、TASK-0203 | — |
| TASK-0205 | 初始数据库结构（Initial Schema） | 待开始 | TASK-0204 | — |
| TASK-0206 | 数据库完整性与迁移验证 | 待开始 | TASK-0204、TASK-0205 | — |
| TASK-0301 | 请求解析与规范化（Parsing and Normalization） | 待开始 | TASK-0206 | — |
| TASK-0302 | 引擎协议（Engine Protocol）与集成测试框架（Integration Test Framework） | 待开始 | TASK-0301 | — |
| TASK-0303 | 游戏时钟（Game Clock） | 待开始 | TASK-0206 | — |
| TASK-0304 | 游戏设置加载与完整校验 | 待开始 | TASK-0206 | — |
| TASK-0305 | 概率、保底（Pity）与随机抽样（Random Sampling） | 待开始 | TASK-0303、TASK-0304 | — |
| TASK-0306 | 卡片仓库（Card Repository）与启用卡池（Active Pool） | 待开始 | TASK-0305 | — |
| TASK-0307 | 抽卡数据库操作 | 待开始 | TASK-0206 | — |
| TASK-0308 | 抽卡资格与当日结果取回 | 待开始 | TASK-0302、TASK-0303、TASK-0304、TASK-0306、TASK-0307 | — |
| TASK-0309 | 新抽卡完整流程 `draw` | 待开始 | TASK-0305、TASK-0306、TASK-0308 | — |
| TASK-0310 | 抽卡集成测试（Integration Tests） | 待开始 | TASK-0309 | — |
| TASK-0401 | 个人资料 `profile` | 待开始 | TASK-0302、TASK-0306、TASK-0307、TASK-0309 | — |
| TASK-0402 | 背包查询 `inventory` | 待开始 | TASK-0302、TASK-0306、TASK-0307、TASK-0309 | — |
| TASK-0403 | `health` 底层检查项 | 待开始 | TASK-0302、TASK-0306、TASK-0307、TASK-0309 | — |
| TASK-0404 | `health` 编排与完整验证 | 待开始 | TASK-0403 | — |
| TASK-0406 | `migrate` 操作接入与迁移验证 | 待开始 | TASK-0401、TASK-0402、TASK-0404 | — |
| TASK-0407 | 五操作协议与依赖矩阵（Dependency Matrix）综合验证 | 待开始 | TASK-0310、TASK-0401、TASK-0402、TASK-0404、TASK-0406 | — |
| TASK-0501 | 机器人（Bot）基础、环境与权限 | 待开始 | TASK-0407 | — |
| TASK-0502 | 响应协议（Response Protocol）、错误映射（Error Mapping）与日志（Logging） | 待开始 | TASK-0501 | — |
| [TASK-0503](tasks/TASK-0503.md) | ★ 系列标识与 `customId` 编码决定 | 已完成 | — | #2 |
| TASK-0504 | 引擎调用器 `engineRunner.js` | 待开始 | TASK-0502 | — |
| TASK-0505 | 卡片展示、附件与全部格式化函数 | 待开始 | TASK-0501、TASK-0510 | — |
| TASK-0506 | `/draw` 命令 | 待开始 | TASK-0504、TASK-0505 | — |
| TASK-0507 | `/inudoge profile` 命令 | 待开始 | TASK-0504、TASK-0505 | — |
| TASK-0508 | `/inudoge inventory` 与无状态分页（Stateless Pagination） | 待开始 | TASK-0503、TASK-0504、TASK-0505、TASK-0507 | — |
| TASK-0509 | 交互分派与完整模拟测试（Mock Tests） | 待开始 | TASK-0506、TASK-0507、TASK-0508 | — |
| [TASK-0510](tasks/TASK-0510.md) | ★ 卡图缺失与附件超限的展示决定 | 待审查 | — | `task/TASK-0510-image-fallback` |
| TASK-0611 | 本地 · 共享函数、运维锁、启停与日志 | 待开始 | TASK-0509 | — |
| TASK-0612 | 本地 · 通知、定时检查与六个 systemd 单元（systemd Units） | 待开始 | TASK-0611 | — |
| [TASK-0613](tasks/TASK-0613.md) | ★ 内容恢复与 `data.base` 基线判定 | 待开始 | — | — |
| TASK-0602 | 本地 · 备份与恢复（Backup and Restore） | 待开始 | TASK-0611、TASK-0613 | — |
| TASK-0603 | 本地 · 版本组装与安装流程 | 待开始 | TASK-0602、TASK-0612 | — |
| TASK-0604 | 本地 · 内容发布（Content Publication） | 待开始 | TASK-0602、TASK-0603 | — |
| TASK-0605 | 本地 · 程序更新与回滚（Update and Rollback） | 待开始 | TASK-0603 | — |
| TASK-0606 | Pi · 安装、权限与系统加固（System Hardening）演练 | 待开始 | TASK-0603、TASK-0604、TASK-0605 | — |
| TASK-0607 | Pi · 备份与恢复（Backup and Restore）演练 | 待开始 | TASK-0606 | — |
| TASK-0608 | Pi · 内容发布与撤回演练 | 待开始 | TASK-0606 | — |
| TASK-0609 | Pi · 更新与程序回滚（Rollback）演练 | 待开始 | TASK-0606 | — |
| TASK-0610 | Pi · 运维互斥、通知、监控与重启演练 | 待开始 | TASK-0607、TASK-0608、TASK-0609 | — |

### 阶段七 · 验收（Acceptance Tests）

| 编号 | 标题 | 状态 | 前置 | 分支 / PR |
| --- | --- | --- | --- | --- |
| TASK-0701 | 稳定版完整验收（Stable Release Acceptance） | 待开始 | TASK-0610 | — |

TASK-0701 按 C§10.7 的顺序复核游戏规则、引擎、数据、Discord.js、部署与通知、备份与恢复，分别核对以下证据，逐项记录 C§9.1–9.6 的 43 项结论。缺少证据、未执行或失败的必需项目均不得记为通过。全部通过后由用户确认稳定版。

- **AC1–AC2**　核对 `inudoge_core`、`inudoge_engine`、`inudoge_engine_tests`，其中 `inudoge_engine` 的正式输出为 `inudoge-engine`，安装后 `ENGINE_BIN` 指向 `/opt/inudoge/bin/inudoge-engine`（E§2.1、C§4.3、B§3.1）。
- **AC3**　逐次核对安装、更新、回滚后的 `common.sh`、`engine.sh` 和 `lock.sh` 与调用脚本的配套版本、权限，以及管理员工作副本不可用时的运行记录（C§8.2、C§8.4、C§11.4）。
- **AC4–AC5**　分别核对 C§11.6 本地隔离测试结果（含 E§12.3 分布检验）及 C§11.4 用户在目标树莓派（Raspberry Pi）上实际执行的记录。
- **AC6–AC11**　按 C§9.1 至 C§9.6 顺序分别核对 5、9、8、6、10、5 条。**AC12** 汇总全部通过情况，保留失败和未执行项供复测。

### 已取消的历史任务

| 编号 | 原标题 | 状态 | 替代任务 |
| --- | --- | --- | --- |
| TASK-0405 | `migrate` 与五操作综合验证 | 已取消 | TASK-0406、TASK-0407 |
| TASK-0601 | 本地 · 运维基础设施（Operations Infrastructure） | 已取消 | TASK-0611、TASK-0612 |

### 实施与验证边界

各阶段的任务分工、本地与 Pi 验证边界及 C§9.1–9.6 任务对应表见 [TASK-0001](tasks/TASK-0001.md)。

## 待决事项（Open Decisions）

D4 有一项 ★ 任务（D3、D1 已分别由 TASK-0503、TASK-0102 决定并合并，D2、D6 已分别由 TASK-0203、TASK-0510 决定、待合并），须在被影响的任务开始前获批。D5 在对应任务中确认。下表仅记录问题，具体规则以获批后的权威章节为准。

| 编号与涉及任务 | 待确认问题 | 依据 |
| --- | --- | --- |
| D4 · TASK-0613 ★，先于 0602，影响 0604、0607、0608、0610 | C§8.9 恢复最新内容版本时不生成新版本文件。若恢复使用同名的最新归档，如何让 `data.base` 检出暂存期间发生过恢复？ | C§6.7、8.9、11.4 |
| D5 · 0101、0105、0106、0606 | 首批正式系列、预留号段和首次安装的卡池模板采用哪些值？示例仅供隔离测试。 | S§5.3、7.1–7.2，C§4.4、8.4 |

## 下一步与交接（Next Steps and Handoff）

1. [TASK-0503](tasks/TASK-0503.md)（D3）已按方案 A 合并（PR #2）。[TASK-0102](tasks/TASK-0102.md)（D1）已按方案 B 合并（PR #3）：内容内新增发号记录 `cards/issued_series.json`。[TASK-0203](tasks/TASK-0203.md)（D2）已获批方案 A：迁移校验和为原始字节的 SHA-256 小写十六进制，引擎自带实现，待用户审查合并。[TASK-0510](tasks/TASK-0510.md)（D6）已获批方案 A：卡图缺失、不可读或超过当次附件上限时展示无图卡片并记录诊断，分支基于 0203，须在 0203 之后合并。[TASK-0613](tasks/TASK-0613.md)（D4）无代码前置，获批并同步原文后解除 0602 的阻塞。
2. 可以启动 [TASK-0101](tasks/TASK-0101.md)。D5 未确认时仅用隔离样例。0101 完成后可开始 0105 和 0103。
3. 0103 完成后开始 0104，0104 与 0105 均完成后再做 0106。实际内容发布演练留到 0608。

**最近交接（2026-12-19）**　TASK-0503（PR #2）、TASK-0102（PR #3）已合并。TASK-0203（D2）获用户批准方案 A，在 `task/TASK-0203-migration-checksum` 修订 S§4.1（`checksum` 格式）、S§4.3（第 4 步拒绝待执行文件的 BOM 与 CR；SHA-256、原始字节、小写十六进制、精确比较、与 C§8.9 `.sha256` 的区分、跨平台复算命令）、S§9.1，以及 E§5.1 目录树（`sha256.h`、`sha256.cpp`）、E§5.12、E§11.2 两处 `MIGRATION_ERROR` 说明、E§12.1 标准向量用例，《C++ 引擎》升为 `2026.12.19`，INDEX.md 迁移行同步。E§2.1 依赖不变。仅文档改动，未运行项目测试。另外 TASK-0510（D6）获用户批准方案 A，在 `task/TASK-0510-image-fallback`（基于 0203 分支）修订《Discord.js》B§6.1、B§6.2（上传前检查、卡图降级小节与示例代码）、B§7.3、B§9.1、B§9.2、B§10.3，INDEX.md `cardMessage.js` 行同步；E 未改。下一项：用户依次合并 0203、0510 后处理 ★ TASK-0613。
