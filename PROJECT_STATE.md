# inudoge · 项目状态

**更新于 2026-12-18 · 47 项任务规划已确认，阶段一尚未开始。** 仓库结构与原始设计文档的提交（Commit）为 `ef16c95`。已有空占位文件和第三方头文件，业务实现、项目测试与部署均尚未开始。

新会话先读 [AGENTS.md](AGENTS.md)，再用 [INDEX.md](INDEX.md) 定位下述代号和章节。下表列的是计划交付物，不能据此推断目录或文件已经存在。

## 设计基线（Design Baseline）

四份权威文档均为 `2026.12.18` 版，最后更新于 2026-12-18。C 管理核心规则与运维，S 管理数据，E 管理引擎，B 管理 Discord 交互。引擎协议版本（Protocol Version）为 `1`（E§3.6）。数据库结构版本（Schema Version）独立管理，目前尚未建库。E§4.4–4.5 中的示例数字不代表已应用版本。

## 阶段与模块（Roadmap and Modules）

| 阶段与依据 | 范围 | 代码实现 | 测试与验收 |
| --- | --- | --- | --- |
| 一 · [静态数据与内容工具（Static Data and Content Tooling）](<docs/inudoge — 核心设计、日志与部署.md#core-10-1>) | 系列号段、生成工具、清单、配置、静态校验与完整暂存布局 | 尚未开始 | 尚未开始 |
| 二 · [数据库基础（Database Foundation）](<docs/inudoge — 核心设计、日志与部署.md#core-10-2>) | SQLite 封装、迁移机制、表、约束、索引和事务辅助函数 | 尚未开始 | 尚未开始 |
| 三 · [引擎核心（Engine Core）](<docs/inudoge — 核心设计、日志与部署.md#core-10-3>) | 请求处理、时钟、随机抽样、卡片仓库、卡池、`draw` | 尚未开始 | 尚未开始 |
| 四 · [查询与运维操作（Read and Operational Actions）](<docs/inudoge — 核心设计、日志与部署.md#core-10-4>) | `profile`、`inventory`、`health`、`migrate` 操作入口 | 尚未开始 | 尚未开始 |
| 五 · [交互层（Discord Bot）](<docs/inudoge — 核心设计、日志与部署.md#core-10-5>) | Discord.js 调用、命令、卡片、翻页、权限及错误处理 | 尚未开始 | 尚未开始 |
| 六 · [生产部署（Production Deployment）](<docs/inudoge — 核心设计、日志与部署.md#core-10-6>) | Pi、systemd、安装更新、完整内容发布演练、日志通知、备份、恢复与回滚 | 尚未开始 | 尚未开始 |
| 七 · [验收（Acceptance Tests）](<docs/inudoge — 核心设计、日志与部署.md#core-10-7>) | 按 C§9.1–9.6 逐项核验稳定版 | 尚未开始 | 尚未开始 |

所有测试的编写与执行均尚未开始，包括内容与数据检查、引擎单元测试（Unit Tests）与集成测试（Integration Tests）、统计分布检验（Goodness-of-fit Test）、Bot 测试及部署演练。暂无通过或失败记录。

## 任务看板（Task Board）

阶段一至六共 46 项，另保留阶段七的单项验收。阶段一的编号链接到详细规格，后续阶段按 [TEMPLATE.md](tasks/TEMPLATE.md) 逐步补齐。★ 表示设计决定（Design Decision），只处理获批的设计变更。前置列列出直接依赖，满足前置且互不依赖的任务可并行准备。

| 编号 | 标题 | 状态 | 前置 | 分支 / PR |
| --- | --- | --- | --- | --- |
| [TASK-0100](tasks/TASK-0100.md) | 仓库结构加入 `tasks/` | 已完成 | — | #1 |
| [TASK-0101](tasks/TASK-0101.md) | 号段登记与测试基础 | 待开始 | — | — |
| [TASK-0102](tasks/TASK-0102.md) | ★ 首次发行与清单丢失判定 | 待开始 | — | — |
| [TASK-0103](tasks/TASK-0103.md) | 图片解析与增量编号生成 | 待开始 | TASK-0101、TASK-0102 | — |
| [TASK-0104](tasks/TASK-0104.md) | 全局校验与原子写入（Atomic Write） | 待开始 | TASK-0103 | — |
| [TASK-0105](tasks/TASK-0105.md) | 卡池与游戏设置模板 | 待开始 | TASK-0101 | — |
| [TASK-0106](tasks/TASK-0106.md) | 完整暂存布局与静态验证 | 待开始 | TASK-0104、TASK-0105 | — |
| TASK-0201 | C++ 构建系统（Build System） | 待开始 | TASK-0106 | — |
| TASK-0202 | SQLite 连接与事务封装（Transaction Management） | 待开始 | TASK-0201 | — |
| TASK-0203 | ★ 迁移校验和（Migration Checksum）规则 | 待开始 | TASK-0106 | — |
| TASK-0204 | 数据库迁移机制（Database Migration） | 待开始 | TASK-0202、TASK-0203 | — |
| TASK-0205 | 初始数据库结构（Initial Schema） | 待开始 | TASK-0204 | — |
| TASK-0206 | 数据库完整性与迁移恢复验证 | 待开始 | TASK-0204、TASK-0205 | — |
| TASK-0301 | 请求解析与规范化（Parsing and Normalization） | 待开始 | TASK-0206 | — |
| TASK-0302 | 引擎协议（Engine Protocol）与集成测试框架（Integration Test Framework） | 待开始 | TASK-0301 | — |
| TASK-0303 | 游戏时钟（Game Clock） | 待开始 | TASK-0206 | — |
| TASK-0304 | 游戏设置加载与校验 | 待开始 | TASK-0206 | — |
| TASK-0305 | 概率、保底（Pity）与随机抽样（Random Sampling） | 待开始 | TASK-0303、TASK-0304 | — |
| TASK-0306 | 卡片仓库（Card Repository）与启用卡池（Active Pool） | 待开始 | TASK-0305 | — |
| TASK-0307 | 抽卡数据库操作 | 待开始 | TASK-0206 | — |
| TASK-0308 | 抽卡资格与当日结果取回 | 待开始 | TASK-0302、TASK-0303、TASK-0304、TASK-0306、TASK-0307 | — |
| TASK-0309 | 新抽卡完整流程 `draw` | 待开始 | TASK-0305、TASK-0306、TASK-0308 | — |
| TASK-0310 | 抽卡集成测试（Integration Tests） | 待开始 | TASK-0309 | — |
| TASK-0401 | 个人资料 `profile` | 待开始 | TASK-0310 | — |
| TASK-0402 | 背包查询 `inventory` | 待开始 | TASK-0310 | — |
| TASK-0403 | `health` 底层检查项 | 待开始 | TASK-0310 | — |
| TASK-0404 | `health` 编排与完整验证 | 待开始 | TASK-0403 | — |
| TASK-0405 | `migrate` 与五操作综合验证 | 待开始 | TASK-0401、TASK-0402、TASK-0404 | — |
| TASK-0501 | 机器人（Bot）基础、环境与权限 | 待开始 | TASK-0405 | — |
| TASK-0502 | 响应协议（Response Protocol）、错误映射（Error Mapping）与日志（Logging） | 待开始 | TASK-0501 | — |
| TASK-0503 | ★ `customId` 筛选编码决定 | 待开始 | TASK-0405 | — |
| TASK-0504 | 引擎调用器 `engineRunner.js` | 待开始 | TASK-0502 | — |
| TASK-0505 | 卡片展示与附件（Attachments） | 待开始 | TASK-0501 | — |
| TASK-0506 | `/draw` 命令 | 待开始 | TASK-0504、TASK-0505 | — |
| TASK-0507 | `/inudoge profile` 命令 | 待开始 | TASK-0504 | — |
| TASK-0508 | `/inudoge inventory` 与无状态分页（Stateless Pagination） | 待开始 | TASK-0503、TASK-0504、TASK-0505 | — |
| TASK-0509 | 交互分派与完整模拟测试（Mock Tests） | 待开始 | TASK-0506、TASK-0507、TASK-0508 | — |
| TASK-0601 | 本地 · 运维基础设施（Operations Infrastructure） | 待开始 | TASK-0509 | — |
| TASK-0602 | 本地 · 备份与恢复（Backup and Restore） | 待开始 | TASK-0601 | — |
| TASK-0603 | 本地 · 安装流程（Installation） | 待开始 | TASK-0602 | — |
| TASK-0604 | 本地 · 内容发布（Content Publication） | 待开始 | TASK-0602 | — |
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

按 C§10.7 逐条核对 C§9.1–9.6 的 43 项要求。分别核对 C§11.6 的本地自动化测试（Automated Tests）和 C§11.4 的树莓派（Raspberry Pi）部署演练（Deployment Rehearsal）记录，全部通过后才可确认稳定版。

## 待决事项（Open Decisions）

前三项各有一项 ★ 任务。其余问题在对应任务中确认。下表仅记录问题，具体规则以获批后的权威章节为准。

| 编号与涉及任务 | 待确认问题 | 依据 |
| --- | --- | --- |
| D1 · TASK-0102 ★，影响 0103、0104、0106、0604、0608 | 已登记号段但缺少 `cards.json` 时，如何核实首次建清单与已发行清单丢失？禁止默认重新编号。 | S§7.1、7.3、8.1，C§8.9 |
| D2 · TASK-0203 ★，影响 0204–0206、0405、0606 | 迁移文件（Migration Files）已规定 UTF-8 和 LF。校验和（Checksum）使用什么算法、哪些精确字节？备份归档另有规定。 | S§4.2–4.3，E§5.12，C§8.9 |
| D3 · TASK-0503 ★，影响 0508、0509 | 合法系列 `-` 与未筛选如何在 `customId` 中区分？保留合法系列范围。 | S§6.1，E§6.1，B§5.3、7.1 |
| D4 · 0602、0604、0607、0608、0610 | 若恢复使用同名的最新归档，如何让 `data.base` 检出暂存期间发生过恢复？ | C§6.7、8.9、11.4 |
| D5 · 0101、0105、0106、0606 | 首批正式系列、预留号段和首次安装的卡池模板采用哪些值？示例仅供隔离测试。 | S§5.3、7.1–7.2，C§4.4、8.4 |
| D6 · 0505、0506、0508、0509 | 卡片元数据有效但图片缺失、不可读或超过当次附件上限时，如何向玩家展示并记录错误？ | E§1.2、6.4，B§6.2、7.3、9.1 |

## 下一步与交接（Next Steps and Handoff）

1. 从 [TASK-0101](tasks/TASK-0101.md) 开始，用隔离样例验证号段与测试入口。D5 未确认时先完成与正式取值无关的工作。
2. [TASK-0102](tasks/TASK-0102.md) 可并行讨论。确认 D1 并同步原文后，连同 TASK-0101 一起解除 TASK-0103 的前置依赖。
3. TASK-0101 完成后可并行推进 TASK-0105。TASK-0104 和 TASK-0105 完成后再执行 TASK-0106。正式内容发布仍须按 C§6.7、C§11.4 在阶段六演练。

**最近交接（2026-12-18）**　PR #1 已合入 `main`（`8a368b4`），按用户确认将 TASK-0100 标为已完成。TASK-0001 在 `task/TASK-0001-split-tasks` 上更新本看板和 `tasks/TASK-0100.md`，新增 `tasks/TASK-0101.md` 至 `tasks/TASK-0106.md`。已核对 47 个编号与 67 条前置关系，无缺失或循环。六份规格按模板列出 32 条验收标准，均附原文依据和验证方法。D1–D6 尚未决定。本次未运行项目测试或部署演练，未修改四份权威文档。
