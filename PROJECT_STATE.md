# inudoge · 项目状态

**更新于 2026-12-21 · v2.3 共 51 项有效任务，阶段六本地实现已合并，独立审查后 R1–R19 已修复，待复审（#57 已合并）。** TASK-0101 至 TASK-0106 已合入 `main`（#8–#12），阶段一审查修复已合并（#14）。TASK-0201 至 TASK-0206 已合并（#15–#19），阶段二独立审查结论为通过，修复已合并（#20）。TASK-0301 至 TASK-0310 已合并（#21–#30），阶段三独立审查结论为通过，R1、R8 修复已合并（#32）。TASK-0401 已合并（#33），TASK-0402 已合并（#34），TASK-0403 已合并（#35），TASK-0404 已合并（#36），TASK-0406 已合并（#37），TASK-0407 已合并（#38），阶段四独立审查通过并已合并（#39）。TASK-0501 已合并（#40），TASK-0502 已合并（#41），TASK-0504 已合并（#42），TASK-0505 已合并（#43），TASK-0506 已合并（#44），TASK-0507 已合并（#45），TASK-0508 已合并（#46），TASK-0509 已合并（#47），阶段五独立审查及 R1、R2 修复已合并（#48、#49）。TASK-0611 已合并（#50），TASK-0612 已合并（#51），TASK-0602 已合并（#52），TASK-0603 已合并（#53），TASK-0604 已合并（#54），TASK-0605 已合并（#55）。D5 正式系列与号段已获批并写入。

新会话先读 [AGENTS.md](AGENTS.md)，再用 [INDEX.md](INDEX.md) 定位下述代号和章节。下表列的是计划交付物，不能据此推断目录或文件已经存在。

## 设计基线（Design Baseline）

四份权威文档已在 `fix/phase-6` 同步至 `2026.12.21`（阶段六 Q1、Q2，原 `2026.12.19` 基线见 #2–#4）。C 管理核心规则与运维，S 管理数据，E 管理引擎，B 管理 Discord 交互。引擎协议版本（Protocol Version）为 `1`（E§3.6）。数据库结构版本（Schema Version）独立管理，编译目标为 1（`001_initial.sql`），仅在隔离测试库验证。E§4.4–4.5 中的示例数字不代表已应用版本。

## 阶段与模块（Roadmap and Modules）

| 阶段与依据 | 范围 | 代码实现 | 测试与验收 |
| --- | --- | --- | --- |
| 一 · [静态数据与内容工具（Static Data and Content Tooling）](<docs/inudoge — 核心设计、日志与部署.md#core-10-1>) | 系列号段、生成工具、清单、配置结构与整数类型、完整暂存布局 | 六项任务及审查修复（R1、R10，#14）均已合并 | 内容工具本地 68/68 通过（Windows 跳过 1 例仅限 POSIX 的用例），阶段一修复后通过 |
| 二 · [数据库基础（Database Foundation）](<docs/inudoge — 核心设计、日志与部署.md#core-10-2>) | SQLite 封装、迁移机制、表、约束、索引和事务辅助函数 | TASK-0201 CMake 三目标与 doctest 骨架已合并（#15）；TASK-0202 `db.h`/`db.cpp` 连接与事务封装已合并（#16）；TASK-0204 迁移机制已合并（#17）；TASK-0205 初始结构与目标版本 1 已合并（#18） | TASK-0206 已合并（#19），阶段二审查结论为通过。WSL 构建 0 警告，CTest 1/1（43 例、747 条断言）通过。审查修复实现 D7 重建标记，修复后 43 例、797 条断言通过 |
| 三 · [引擎核心（Engine Core）](<docs/inudoge — 核心设计、日志与部署.md#core-10-3>) | 请求处理、时钟、随机抽样、卡片仓库、卡池、`draw` | TASK-0301 至 TASK-0310 已合并（#21–#30） | CTest 1/1（92 例、2398 条断言），进程 38/38 通过。覆盖默认 99 抽、跨重置等待、同日并发、坏池取回及失败回滚。阶段三独立审查结论为通过，D8 方案 B 修复已合并（#32） |
| 四 · [查询与运维操作（Read and Operational Actions）](<docs/inudoge — 核心设计、日志与部署.md#core-10-4>) | `profile`、`inventory`、`health`、`migrate` 操作入口 | TASK-0401 `profile` 已合并（#33），TASK-0402 `inventory` 已合并（#34），TASK-0403 `health` 底层检查已合并（#35），TASK-0404 八项编排已合并（#36），TASK-0406 `migrate` 已合并（#37），TASK-0407 综合验证已合并（#38） | `profile` 进程测试 7/7 通过，覆盖六项统计、未建档、依赖隔离与错误响应；背包进程测试 10/10 通过，覆盖完整收藏、筛选、排序、分页、空结果与依赖隔离；`health` 底层 4 个单元用例、6 个数据库进程用例及 10 个编排进程用例通过，覆盖首错、跳过、独立项继续及暂存内容恢复。迁移专项 9/9 通过，覆盖建库、升级、校验、重建与部分提交。五操作综合验证新增 7 例通过，覆盖六条执行路径、请求首错、依赖隔离及结构版本。阶段四独立审查复测 CTest 96 例、2461 条断言，进程 87/87，结论为通过，R1–R6 均为 Low |
| 五 · [交互层（Discord Bot）](<docs/inudoge — 核心设计、日志与部署.md#core-10-5>) | Discord.js 调用、命令、卡片、翻页、权限及错误处理 | TASK-0501 机器人基础与权限已合并（#40），TASK-0502 响应协议、错误映射与日志已合并（#41），TASK-0504 引擎调用器已合并（#42），TASK-0505 卡片展示、附件与格式化已合并（#43），TASK-0506 `/draw` 命令已合并（#44），TASK-0507 `/inudoge profile` 已合并（#45），TASK-0508 `/inudoge inventory` 与无状态分页已合并（#46），TASK-0509 交互分派与完整模拟测试已合并（#47） | Bot 模拟测试 86/86 和 ESLint 通过，覆盖服务范围、确认顺序、回复可见性、跨用户权限、重启翻页、失败处理与共享队列。阶段五独立审查复测全量入口退出 0，结论为通过。R1–R2（Medium）修复已合并（#49），修复后 Bot 89/89，R3–R7 为 Low 未处理 |
| 六 · [生产部署（Production Deployment）](<docs/inudoge — 核心设计、日志与部署.md#core-10-6>) | Pi、systemd、安装更新、完整内容发布演练、日志通知、备份、恢复与回滚 | TASK-0611 共享函数、运维锁、启停与日志已合并（#50），TASK-0612 通知、定时检查与六个单元已合并（#51），TASK-0602 备份与恢复已合并（#52），TASK-0603 版本组装与安装已合并（#53），TASK-0604 内容发布已合并（#54），TASK-0605 程序更新与回滚已合并（#55） | #56 独立审查不通过，修复分支本地部署检查 87/87 及全量回归通过，待复审。Pi 演练未执行 |
| 七 · [验收（Acceptance Tests）](<docs/inudoge — 核心设计、日志与部署.md#core-10-7>) | 按 C§9.1–9.6 逐项核验稳定版 | 尚未开始 | 尚未开始 |

`tests/run_all.py` 默认在临时目录构建引擎，运行 CTest（含统计分布检验）、引擎集成测试（Integration Tests）、Bot 模拟测试和内容工具测试。在 `bot/` 使用 Node.js 24（`^24.2.0`）和 `npm ci` 准备依赖。目标设备部署演练（Deployment Rehearsal）单独执行。

## 任务看板（Task Board）

**五项 ★ 决定已合并（PR #2–#6）。阶段一审查修复已合并（#14）。** ★ 任务仅做设计决定（Design Decision），须列出原文冲突或缺口、影响、可选方案和建议，由用户明确批准后再同步权威章节。AI 不得自行定案或写代码。

阶段一至六共 50 项，阶段七仅 TASK-0701。已取消的 2 项及协作准备 TASK-0100 不计入 51 项。任务拆分本身记录在 [TASK-0001](tasks/TASK-0001.md)。编号按所属阶段保留，执行顺序看前置列。阶段一已有详细规格，后续按 [TEMPLATE.md](tasks/TEMPLATE.md) 逐步补齐。

| 编号 | 标题 | 状态 | 前置 | 分支 / PR |
| --- | --- | --- | --- | --- |
| [TASK-0100](tasks/TASK-0100.md) | 仓库结构加入 `tasks/` | 已完成 | — | #1 |
| [TASK-0101](tasks/TASK-0101.md) | 号段登记与测试基础 | 待审查 | TASK-0503 | [#8](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/8)（已合并，待用户标记） |
| [TASK-0102](tasks/TASK-0102.md) | ★ 首次发行与清单丢失判定 | 已完成 | — | #3 |
| [TASK-0103](tasks/TASK-0103.md) | 图片解析与增量编号生成 | 待审查 | TASK-0101、TASK-0102 | [#10](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/10)（已合并，待用户标记） |
| [TASK-0104](tasks/TASK-0104.md) | 全局校验与原子写入（Atomic Write） | 待审查 | TASK-0103 | [#11](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/11)（已合并，待用户标记） |
| [TASK-0105](tasks/TASK-0105.md) | 卡池与游戏设置模板 | 待审查 | TASK-0101 | [#9](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/9)（已合并，待用户标记） |
| [TASK-0106](tasks/TASK-0106.md) | 完整暂存布局与生成验证 | 待审查 | TASK-0104、TASK-0105 | [#12](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/12)（已合并，待用户标记） |
| [TASK-0201](tasks/TASK-0201.md) | C++ 构建系统（Build System） | 待审查 | TASK-0106 | [#15](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/15)（已合并，待用户标记） |
| [TASK-0202](tasks/TASK-0202.md) | SQLite 连接与事务封装（Transaction Management） | 待审查 | TASK-0201 | [#16](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/16)（已合并，待用户标记） |
| [TASK-0203](tasks/TASK-0203.md) | ★ 迁移校验和（Migration Checksum）规则 | 已完成 | — | #4 |
| [TASK-0204](tasks/TASK-0204.md) | 数据库迁移机制与表重建（Table Rebuild） | 待审查 | TASK-0202、TASK-0203 | [#17](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/17)（已合并，待用户标记） |
| [TASK-0205](tasks/TASK-0205.md) | 初始数据库结构（Initial Schema） | 待审查 | TASK-0204 | [#18](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/18)（已合并，待用户标记） |
| [TASK-0206](tasks/TASK-0206.md) | 数据库完整性与迁移验证 | 待审查 | TASK-0204、TASK-0205 | [#19](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/19)（已合并，待用户标记） |
| [TASK-0301](tasks/TASK-0301.md) | 请求解析与规范化（Parsing and Normalization） | 待审查 | TASK-0206 | [#21](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/21)（已合并，待用户标记） |
| [TASK-0302](tasks/TASK-0302.md) | 引擎协议（Engine Protocol）与集成测试框架（Integration Test Framework） | 待审查 | TASK-0301 | [#24](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/24)（已合并，待用户标记） |
| [TASK-0303](tasks/TASK-0303.md) | 游戏时钟（Game Clock） | 待审查 | TASK-0206 | [#22](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/22)（已合并，待用户标记） |
| [TASK-0304](tasks/TASK-0304.md) | 游戏设置加载与完整校验 | 待审查 | TASK-0206 | [#23](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/23)（已合并，待用户标记） |
| [TASK-0305](tasks/TASK-0305.md) | 概率、保底（Pity）与随机抽样（Random Sampling） | 待审查 | TASK-0303、TASK-0304 | [#25](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/25)（已合并，待用户标记） |
| [TASK-0306](tasks/TASK-0306.md) | 卡片仓库（Card Repository）与启用卡池（Active Pool） | 待审查 | TASK-0305 | [#26](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/26)（已合并，待用户标记） |
| [TASK-0307](tasks/TASK-0307.md) | 抽卡数据库操作 | 待审查 | TASK-0206 | [#27](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/27)（已合并，待用户标记） |
| [TASK-0308](tasks/TASK-0308.md) | 抽卡资格与当日结果取回 | 待审查 | TASK-0302、TASK-0303、TASK-0304、TASK-0306、TASK-0307 | [#28](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/28)（已合并，待用户标记） |
| [TASK-0309](tasks/TASK-0309.md) | 新抽卡完整流程 `draw` | 待审查 | TASK-0305、TASK-0306、TASK-0308 | [#29](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/29)（已合并，待用户标记） |
| [TASK-0310](tasks/TASK-0310.md) | 抽卡集成测试（Integration Tests） | 待审查 | TASK-0309 | [#30](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/30)（已合并，待用户标记） |
| [TASK-0401](tasks/TASK-0401.md) | 个人资料 `profile` | 待审查 | TASK-0302、TASK-0306、TASK-0307、TASK-0309 | [#33](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/33)（已合并，待用户标记） |
| [TASK-0402](tasks/TASK-0402.md) | 背包查询 `inventory` | 待审查 | TASK-0302、TASK-0306、TASK-0307、TASK-0309 | [#34](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/34)（已合并，待用户标记） |
| [TASK-0403](tasks/TASK-0403.md) | `health` 底层检查项 | 待审查 | TASK-0302、TASK-0306、TASK-0307、TASK-0309 | [#35](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/35)（已合并，待用户标记） |
| [TASK-0404](tasks/TASK-0404.md) | `health` 编排与完整验证 | 待审查 | TASK-0403 | [#36](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/36)（已合并，待用户标记） |
| [TASK-0406](tasks/TASK-0406.md) | `migrate` 操作接入与迁移验证 | 待审查 | TASK-0401、TASK-0402、TASK-0404 | [#37](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/37)（已合并，待用户标记） |
| [TASK-0407](tasks/TASK-0407.md) | 五操作协议与依赖矩阵（Dependency Matrix）综合验证 | 待审查 | TASK-0310、TASK-0401、TASK-0402、TASK-0404、TASK-0406 | [#38](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/38)（已合并，待用户标记） |
| [TASK-0501](tasks/TASK-0501.md) | 机器人（Bot）基础、环境与权限 | 待审查 | TASK-0407 | [#40](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/40)（已合并，待用户标记） |
| [TASK-0502](tasks/TASK-0502.md) | 响应协议（Response Protocol）、错误映射（Error Mapping）与日志（Logging） | 待审查 | TASK-0501 | [#41](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/41)（已合并，待用户标记） |
| [TASK-0503](tasks/TASK-0503.md) | ★ 系列标识与 `customId` 编码决定 | 已完成 | — | #2 |
| [TASK-0504](tasks/TASK-0504.md) | 引擎调用器 `engineRunner.js` | 待审查 | TASK-0502 | [#42](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/42)（已合并，待用户标记） |
| [TASK-0505](tasks/TASK-0505.md) | 卡片展示、附件与全部格式化函数 | 待审查 | TASK-0501、TASK-0510 | [#43](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/43)（已合并，待用户标记） |
| [TASK-0506](tasks/TASK-0506.md) | `/draw` 命令 | 待审查 | TASK-0504、TASK-0505 | [#44](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/44)（已合并，待用户标记） |
| [TASK-0507](tasks/TASK-0507.md) | `/inudoge profile` 命令 | 待审查 | TASK-0504、TASK-0505 | [#45](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/45)（已合并，待用户标记） |
| [TASK-0508](tasks/TASK-0508.md) | `/inudoge inventory` 与无状态分页（Stateless Pagination） | 待审查 | TASK-0503、TASK-0504、TASK-0505、TASK-0507 | [#46](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/46)（已合并，待用户标记） |
| [TASK-0509](tasks/TASK-0509.md) | 交互分派与完整模拟测试（Mock Tests） | 待审查 | TASK-0506、TASK-0507、TASK-0508 | [#47](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/47)（已合并，待用户标记） |
| [TASK-0510](tasks/TASK-0510.md) | ★ 卡图缺失与附件超限的展示决定 | 已完成 | — | #5 |
| [TASK-0611](tasks/TASK-0611.md) | 本地 · 共享函数、运维锁、启停与日志 | 待审查 | TASK-0509、TASK-0613 | [#50](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/50)（已合并，待用户标记） |
| [TASK-0612](tasks/TASK-0612.md) | 本地 · 通知、定时检查与六个 systemd 单元（systemd Units） | 待审查 | TASK-0611 | [#51](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/51)（已合并，待用户标记） |
| [TASK-0613](tasks/TASK-0613.md) | ★ 内容恢复与 `data.base` 基线判定 | 待审查 | — | #6（已合并，待用户标记） |
| [TASK-0602](tasks/TASK-0602.md) | 本地 · 备份与恢复（Backup and Restore） | 待审查 | TASK-0611、TASK-0613 | [#52](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/52)（已合并，待用户标记） |
| [TASK-0603](tasks/TASK-0603.md) | 本地 · 版本组装与安装流程 | 待审查 | TASK-0602、TASK-0612 | [#53](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/53)（已合并，待用户标记） |
| [TASK-0604](tasks/TASK-0604.md) | 本地 · 内容发布（Content Publication） | 待审查 | TASK-0602、TASK-0603 | [#54](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/54)（已合并，待用户标记） |
| [TASK-0605](tasks/TASK-0605.md) | 本地 · 程序更新与回滚（Update and Rollback） | 待审查 | TASK-0603 | [#55](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/55)（已合并，待用户标记） |
| [TASK-0606](tasks/TASK-0606.md) | Pi · 安装、权限与系统加固（System Hardening）演练 | 待审查 | TASK-0603、TASK-0604、TASK-0605 | [比较分支](https://github.com/yangluoKyo/Gacha-Discord-Bot/compare/main...task/TASK-0606-pi-install?expand=1)（演练文档，实机未执行） |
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

原五项 ★ 决定均已获批并合并。实施前复审的五项补充决定也已获批，规则见 C§4.4、C§6.6–6.7、C§8.4、C§8.9 与 S§7.3、S§8.5。D5 已于 2026-12-21 由用户批准取值，见下表。阶段六独立审查 Q1、Q2 已批准，见下方最近交接。D7（重建迁移标记，原记为 D6，与 TASK-0510 重号）已于 2026-12-19 批准方案 A 加防护，规则见 S§4.2、S§4.4。D8（阶段三审查 R1）已于 2026-12-20 批准方案 B：Unicode 规范化表提交进仓库，构建不依赖 Python，E§2.1 无需修改。

| 编号与涉及任务 | 问题与结论 | 依据 |
| --- | --- | --- |
| D5 · 0101、0105、0106、0603、0606 | **已批准（2026-12-21）。** `test2026` 起始 1000、预留 100（1000–1099）、启用。`test2027` 起始 1100、预留 100（1100–1199）、暂不启用。已写入 `tools/card_ranges.json` 与 `config/pool.json`，0606 须核对获批值。 | S§5.3、S§7.1–7.2，C§4.4、C§8.4、C§10.1 |

## 下一步与交接（Next Steps and Handoff）

1. [TASK-0503](tasks/TASK-0503.md)、[TASK-0102](tasks/TASK-0102.md)、[TASK-0203](tasks/TASK-0203.md)、[TASK-0510](tasks/TASK-0510.md)、[TASK-0613](tasks/TASK-0613.md) 已依次合并（PR #2–#6）。0613 的完成标记由用户处理。
2. TASK-0101、TASK-0105、TASK-0103 与 TASK-0104 已合并（#8–#11），完成标记由用户处理。TASK-0106 已合并（#12）。
3. 阶段一修复已合并（#14），阶段一任务的完成标记由用户处理。TASK-0201 至 TASK-0206 已合并（#15–#19），阶段二审查结论为通过，修复已合并（#20），完成标记由用户处理。D5 已于 2026-12-21 获批并写入登记和模板。
4. **D5 落实（2026-12-21，`feat/d5-series-ranges`，[#58](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/58)，已合并至 `main`（`5e7a46e`））**　写入 `tools/card_ranges.json` 与 `config/pool.json`，已合入含 #57 的 `main`（`f32c595`）并解决冲突。合并后在 Linux 容器 Ubuntu 24.04 非 root、Python 3.13.18、Node.js 24.24.0 复测：`python3 tests/run_all.py` 退出 0（CTest 96 例、2461 条断言，引擎集成 87、Bot 91、工具及入口 79，其中跳过 1），`python3 -B -m unittest discover -s tests/deploy` 87/87。首次安装的 `content-check` 要求卡池所列系列均有清单，因此素材中须同时有 `test2026/` 与 `test2027/` 目录，后者可暂为空目录（隔离目录实测）。正式卡图未交付，未运行安装或 Pi 演练。

**最近交接（2026-12-21 · TASK-0606）**　从 `main`（`5e7a46e`）建立 `task/TASK-0606-pi-install`，新增[规格与本地验证记录](tasks/TASK-0606.md)和[隔离 Pi 演练及证据表](tests/deploy/TASK-0606.md)。八项验收对应 P01–P14。WSL 本地 Release 构建及全量入口通过（96 例、2461 条断言，引擎集成 87、Bot 91、工具及入口 79），安装专项选测 11/11，Windows ESLint 通过。Windows 与 WSL 的 001 迁移字节摘要一致。正式卡图待交付。未连接设备、执行部署脚本或注册命令，实机项全部未执行。下一步由用户确认测试环境隔离后从 P01 开始，按脱敏记录复核。

**阶段六审查修复（2026-12-21）**　[独立审查 #56](https://github.com/yangluoKyo/Gacha-Discord-Bot/pull/56) 对 `38d8cdc..4034a80` 的结论为不通过。分支 `fix/phase-6` 保留审查基线 `1f15795` 及六份任务中的 38 项验收记录。先同步权威文档和 AGENTS.md（`7a02585`），再修复实现与测试（`2e9911a`），R19 同步六份任务表头和看板。**本地回归通过，待复审，阶段六尚未通过。**

**已批准的决定**　Q1 按 C§8.6、§8.8 和 B§5.1 以持久标记限制更新与回滚期间的抽卡，最终检查及结果记录成功后放行。Q2 按 C§8.1、S§4.5、E§5.6 仅允许运行账户在安装时只读核实业务表是否为空、更新时只读核实迁移数。保留 C§8.9 备份与完整性检查。未改引擎协议、迁移、卡号、正式配置或 D5 取值。

| C§10.6 与 C§11.4 | 本地修复与验证 | 尚需目标设备验证 |
| --- | --- | --- |
| ①② 安装及重装 | [0603](tasks/TASK-0603.md) R1、R8–R10、R13、R18。原映射指纹与号段、系统准备、权限判定、工作副本依赖及组装锁 | 0606 空机安装、校时、重装、逐项撤权、WAL 及 SHM 属主、首备 |
| ③ 发布与提交点 | [0604](tasks/TASK-0604.md) R11、R14、R15。临时目录移动、归档中断、冲突定位及失败隔离 | 0608、0610 完整发布、八项预检、撤回与提交后新卡和记录保护 |
| ④ 互斥及共享脚本 | [0611](tasks/TASK-0611.md) R13、R17。真实临时锁回调、响应校验及子进程边界 | 0606、0609、0610 多流程竞争、一小时超时、脱离工作副本及同版脚本 |
| ⑤⑥ 更新及回滚 | [0605](tasks/TASK-0605.md) R3、R6–R8、R12、R13。并发抽卡与重启、版本、记录失败、恢复及注册顺序 | 0609 逐步故障、迁移后并发抽卡、真实恢复、注册与单元重载 |
| ⑦⑧ 备份及恢复 | [0602](tasks/TASK-0602.md) R2、R4–R7、R14。真实临时 SQLite、日周保留、两条恢复路径及禁启保护 | 0607 实盘 USB、保留数量、缺卡拒启与快照后记录范围 |
| ⑨–⑪ 通知及监控 | [0612](tasks/TASK-0612.md) R16、R17。校验文件、发送结果、阈值和持久化 | 0610 真实触发、接收、重启与日志脱敏 |

**复测通过**　WSL Ubuntu 24.04 非 root、Python 3.12.3。逐个 `bash -n`、`shellcheck -x -P deploy -P deploy/lib deploy/*.sh deploy/lib/*.sh`（临时解包 0.9.0）、`python3 -B -m unittest discover -s tests/deploy` 87/87。`PYTHONDONTWRITEBYTECODE=1 python3 tests/run_all.py` 退出 0，CTest 96 例、2461 条断言，引擎集成 87、Bot 91、工具及入口 79。Windows Node.js 24.19.0 执行 `npm.cmd --prefix bot run lint` 通过。

**调试及限制**　早期部署测试有过期源码断言及夹具换行转义失败，Bot 路径异常用例暴露父目录不可用时可能误放行，已修复并复测。旧快照无分类标记时沿用日备份资格。缺少有效 `REVISION` 的安装须先核实版本，更新会在拉取前退出。未运行 Pi 演练、真实系统安装、服务切换、Discord 注册或通知，未使用生产数据及真实令牌。0601 已取消，由 0611、0612 取代。0606 演练文档待审查，0607–0610 仍待开始。

**阶段二审查跟踪**

| 编号 | 任务 | 级别 | 问题 | 处理结果 |
| --- | --- | --- | --- | --- |
| R1 | 0204、0206 | Medium | 漏标的重建会级联清空背包和历史 | 已修复（D7 方案 A 加防护） |
| R2 | 0201 | Medium | `run_all.py` 没有运行引擎单元测试 | TASK-0302 已接入构建与 CTest（#24 已合并） |
| R3 | 0204 | Low | Q1 关于漏标后果的判断有误 | 已注明 |
| R4 | 0206 | Low | 「D6」重号 | 已更名为 D7 |
| R5 | 0201–0206 | Low | PR 字段、模板章节、0203 勾选 | 已修正 |
| R6 | 0202 | Low | 缺 NOTADB 与 `commit` 失败分支的用例 | 0403 已覆盖非 SQLite 文件与不可读版本，0406 用延迟外键约束覆盖迁移提交失败与重试 |
| R7 | 0204 | Low | 迁移目录缺失时留下版本 0 的空库 | 0406 正式入口先校验路径，`test_migration_directory_before_creation` 通过 |
| R8 | 0206 | Low | 尚未进行进程级验证 | 0302 覆盖协议、路径和缺库，0406 已验证正式迁移，0407 完成五操作协议与依赖矩阵综合验证 |

**阶段三审查跟踪**

| 编号 | 任务 | 级别 | 问题 | 处理结果 |
| --- | --- | --- | --- | --- |
| R1 | 0306 | Medium | 构建期新增 Python 3 依赖，E§2.1 未列，Unicode 版本随构建机 | D8 方案 B 已修复（`fix/phase-3`） |
| R2 | 0302 | Low | `MIGRATION_ERROR` 固定消息只描述目录不可用 | 0406 已改为涵盖迁移校验与执行失败的文案 |
| R3 | 0307 | Low | `db.cpp` 依赖卡片与概率模块并计算下一连续次数 | 建议，未处理 |
| R4 | 0302、0306、0308 | Low | `content.h`、`paths.*`、`draw_attempt.h`、`name_table.inc` 不在 E§5.1 目录表（生成脚本已移至 `tools/`） | 建议下次修订 E§5.1 时补列 |
| R5 | 0310 | Low | `draw_test_engine` 重编译并链接同名目标，正式引擎无替身仅手动核对 | 建议改用独立测试库并自动断言 |
| R6 | 0309 | Low | `test_new_draw.py` 用真实时钟和默认重置，跨 09:00 UTC 可能偶发失败 | 建议平移重置小时 |
| R7 | 0301–0310 | Low | 任务表头 PR 字段仍为比较链接 | 看板已改为 #30，任务表头待修 |
| R8 | 0306 | Low | 使用已弃用的 `std::wstring_convert` | 已修复，改为严格 UTF-8 解码（`fix/phase-3`） |

**阶段四审查跟踪**

| 编号 | 任务 | 级别 | 问题 | 处理结果 |
| --- | --- | --- | --- | --- |
| R1 | 0401、0402 | Low | `paths.cpp:74-89` 的 `check_player_paths()` 替换占位实现后已无调用方 | 建议下次改动时删除 |
| R2 | 0401 | Low | `profile.cpp:26` 将有符号连续次数隐式转为无符号参数，表约束保证正确 | 建议显式转换，可与 `draw.cpp` 既有告警一并处理 |
| R3 | 0402、0403 | Low | `card_json.h`、`health_checks.h` 不在 E§5.1 目录表 | 并入阶段三 R4，下次修订 E§5.1 时补列 |
| R4 | 0406 | Low | `migrate_test_engine` 重编译 `migrate.cpp` 并链接含同名符号的核心库，正式源文件带测试宏 | 与阶段三 R5 一并处理 |
| R5 | 0407 | Low | `test_paths.py` 环境隔离用例只断言测试自身传入的字典 | TASK-0504 AC1 已验证传给模拟 `spawn` 的环境仅含三个路径，排除虚构凭据和其他变量 |
| R6 | 0401–0407 | Low | 任务表头 PR 字段仍为比较链接，0401 交接写「未合并」 | 看板 0407 已改为 #38，任务表头待修 |

**阶段五审查跟踪**

| 编号 | 任务 | 级别 | 问题 | 处理结果 |
| --- | --- | --- | --- | --- |
| R1 | 0505、0506、0508、0509 | Medium | `display_name` 无长度上限，标题超过 256 字符时 `EmbedBuilder` 抛错，已确认的交互得不到公开回复，`/draw` 已提交抽卡 | 已修复（`fix/phase-5`）：生成工具限制标题长度，确认后异常公开兜底 |
| R2 | 0502、0504 | Medium | 引擎 `stderr` 与失败 `message` 全部丢弃，`DB_ERROR`、`INTERNAL_ERROR`、非零退出只有固定标签，B§9.2 要求足够诊断 | 已修复（`fix/phase-5`）：五类错误记录 ≤2048 字节脱敏摘录 |
| R3 | 0502、0506、0508 | Low | 扩展名只在展示层检查，同一请求产生 `ok:true` 与 `ok:false` 两条日志 | 建议并入 `isCard` |
| R4 | 0502 | Low | 成功响应的 `user_id` 未与请求比较 | 建议，非缺陷 |
| R5 | 0501、0502、0505 | Low | 系列、卡号正则与扩展名列表多处重复 | 建议集中到常量 |
| R6 | 0501–0509 | Low | 任务表头 PR 字段仍为比较链接，看板 0509 行未更新 | 看板已改为 #47，任务表头待修 |
| R7 | 0504 | Low | 已收到 `exit` 后超时不再终止，后代进程持有管道时名额可能长期占用 | 理论边界，建议超时时销毁管道 |

下一步复审阶段六修复（#57 已合并）。D5 已获批，正式卡图待交付。按 TASK-0606 至 TASK-0610 开展隔离 Pi 演练后再判定阶段结论。
