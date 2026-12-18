# inudoge

面向单个 Discord 服务器的每日抽卡游戏。目标环境为 Raspberry Pi 和 systemd。

**当前仅有项目骨架。** 既有空文件用于保留路径。尚不能构建、运行、测试或部署。不要运行空脚本或将空脚本的退出状态当作验证结果。

## 从哪里开始

- 开发规则见 [AGENTS.md](AGENTS.md)，进度和下一步见 [PROJECT_STATE.md](PROJECT_STATE.md)。
- [INDEX.md](INDEX.md) 按任务定位四份设计原文。
- 本地工作副本可以使用任意目录名。命令和相对路径均以包含本文件的目录为根。

| 路径 | 职责 |
| --- | --- |
| `engine/` | C++20、CMake、SQLite 与版本化迁移（Migrations）。第三方头文件独立存放。 |
| `bot/` | Discord.js 命令、引擎调用、交互和消息展示。 |
| `tools/` | Python 内容工具与系列号段登记。 |
| `config/` | 首次安装的配置模板（Configuration Templates）。 |
| `deploy/` | 安装和维护脚本、共享函数与 systemd 单元。 |
| `tests/` | 各组件测试、共享测试夹具（Test Fixtures）和独立部署演练。 |
| `tasks/` | 开发任务的规格、实施、审查与交接记录，模板见 `tasks/TEMPLATE.md`。 |
| `local/` | 仅在本机保留的手动调试数据，Git 忽略。 |

## 开发约定

使用 Windows 与 WSL2 开发，在目标 Pi 上验收。按任务从 `main` 建立短期分支。依赖锁文件和正式迁移文件应纳入版本管理，凭据、生产卡图、运行数据和构建结果不得提交。

未来本地调试时将 `.env.example` 复制到 `local/.env`，配置实际绝对路径。开发数据位于 `local/data/` 和 `local/db/`。自动化测试使用独立临时目录。不要将生产环境文件或通知凭据复制到开发环境。

各阶段有可运行产物后，再补充经实测的构建、测试和运行命令。
