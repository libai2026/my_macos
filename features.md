# Features

## Purpose

用 GitHub 托管运行器验证 OPPO Pad 4 Pro 的适配改动，减少需要拿真机反复安装的次数。

## Status Rules

`implemented` 表示仓库里已有可运行的实现。真机结论另列。`planned` 表示尚未实施，`deferred` 表示依赖还不具备。

## Current Capabilities

| 功能与状态 | 做法与位置 | 验证范围和下一步 |
| --- | --- | --- |
| 开发与云端构建 · implemented | `scripts/apply-patches` 在固定的子模块上依次应用补丁，`scripts/ci-scope` 按推送范围安排任务 | 升级上游后重新验证补丁和输入摘要。安装环境的构建不覆盖完整系统和全部驱动。 |
| 上游版本对齐 · implemented | [源码标签](CONTRIBUTING.md#源码标签)在上游版本号后追加 `-opd2409.N`，附注记录补丁和完整构建 | 同基线发布时递增修订号，升级基线后重新从 1 开始。 |
| 系统盘与主机预检 · implemented | 0005 检查持久系统盘的 ESP 参数，0007 在主机下载前检查用户命名空间 | 模拟分派和命令结果，不保证身份文件存在或完整系统盘能构建。 |
| 电源状态回归 · implemented | 0006 在 GitHub 上用 ASan 与 UBSan 运行上游 power-source 测试 | 验证合成事件下的发布频率和状态转换，未调整驱动或充电参数。 |
| 离线更新回归 · implemented | `.github/workflows/opd2409.yml` 覆盖同版本更新、空间不足、中断续跑，以及[缺目录和启动分区 I/O 故障](patches/README.md) | 上游事务测试使用 OPD2413 模型。OPD2409 容量和 12 GB 内存另测，不能合并推断真机已通过。 |
| 型号显示和预览 · implemented | `patches/0001-installer-model.patch` 使用后端型号，`scripts/preview-installer.py` 在中英文安装和维护页验证三种型号 | 使用合成数据。后端按分区布局判定的型号可能与铭牌不同，首次启动仍需核对。 |
| USB 操作提示 · implemented | `patches/0004-installer-usb-session.patch` 将电脑操作标记与安装失败分开处理，提示页不提供重试和关机 | 模拟更新、重试及双语提示。只在触屏事务开始时检查，不显示电脑实时进度。 |
| 启动后只读检查 · implemented | `scripts/pad-status` 输出精简状态，可核对 12 位上游提交号。模拟命令测试在 `tests/test_status.py` | 设备端命令输出格式仍需实测。上游版本相同的不同下游补丁不能仅凭该字段区分。 |

## Planned Features

- **定制安装环境在线更新 · deferred**。下载的安装镜像须与运行环境匹配。当前默认指向上游镜像，需先验证匹配镜像的供应方式及完整校验流程。
- **真机基线 · planned**。核对 OPD2409、物理内存、容量、ColorOS 完整版本与可用恢复路径，再记录启动和外设结果。入口见 `.github/ISSUE_TEMPLATE/device.yml`。
- **自定义驱动更新 · deferred**。需要独立验证内核与驱动的构建输入、许可、兼容布局和回退步骤。上游 `--update-only` 缩小打包范围，仍需先构建启动组件。现有 CI 不生成可刷写的驱动更新包。

## Technical Principles

区分模拟、编译、真机验证。只公开合成界面，原厂固件、Apple 文件与设备报告不进入构建附件。没有接入自动刷写或重启设备的流程。

## Delivery Plan

先用 `check` 和 `preview` 缩小问题范围。需要验证 ARM64 编译时使用 `installer`。真机测试另行记录设备配置、上游版本、主仓库提交和验证结果。

## Change Log

- 2026-12-26 [逐项筛查 43 笔上游提交](docs/upstream-03aee499.md)，回移系统盘参数检查、电源测试和主机预检。
- 2026-12-26 针对上游 #720 增加 USB 操作提示、模拟协议测试和中英文截图。
- 2026-12-26 新增 `v0.16.0-opd2409.1`，旧标签保留为历史别名。
- 2026-12-26 发布首个同名源码标签 `v0.16.0`，记录上下游提交和云端构建。
- 2026-12-26 回移上游 #667 和 #696 的修复及离线测试，保留 v0.16.0 基线。
- 2026-12-26 新增按改动选择任务、安装界面补丁、模拟更新测试、双语预览与版本检查。
