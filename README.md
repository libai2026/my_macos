# OPPO Pad 4 Pro · macOS 社区开发

[![OPD2409](https://github.com/libai2026/my_macos/actions/workflows/opd2409.yml/badge.svg)](https://github.com/libai2026/my_macos/actions/workflows/opd2409.yml)

目标机型为 **OPD2409，12 GB + 256 GB**。当前处于离线验证阶段，尚未在该配置上确认开机、触控、充电或恢复。请勿凭绿色构建状态刷机。

**首次安装风险**　触屏全新安装先验证安装镜像和四个配套归档，再改分区。定制版本需要同次构建的私有镜像源。GitHub 只执行回环自测，未提供可刷镜像。全新安装仍会清空数据，后续系统下载也可能失败。详见[Pad Mini v0.5.3 审查与本仓预检](docs/pad-mini-0.5.3.md)。

**解锁前先确认恢复条件。** 解锁 Bootloader 本身会清空用户数据。若系统更新正在等待重启，先弄清更新状态和目标版本。安装与恢复都需要引导程序的 fastboot。若只能进入 fastbootd，或 fastboot 界面一闪就退回 Android，请停止安装。电脑返回 `OKAY` 也不能证明已进入正确模式。不要在 fastbootd 里把安装镜像写入任何分区。参见[上游安装指南](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/21ef51662b8a49d90c0c0b8176a08e3457e8d02b/docs/INSTALL.md#进入-fastboot)。

[一台 OPD2409 12+256 的记录](https://github.com/cescqh-cloud/pad4pro-macos/issues/3#issuecomment-8152663863)显示，ColorOS 16.0.10.600(CN01) C.35 在 B 槽解锁后能停留在引导程序 fastboot，重装同版完整包并自动切到 A 槽后只能稳定进入 fastbootd。缺少更新后两槽的引导程序对照，无法确定原因，也不能外推到 16.0.2.400(CN01)。版本或槽位变化后需重新核对恢复条件，勿据此尝试切槽。

**启动与唤醒仍需实测。** 上游 v1.0.0 已列出 OPD2409，包含 USB 空口唤醒、静止降刷、GPU 等待和手写笔供电修复。[OPD2409 的 v1.0.1 反馈](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/787#issuecomment-8177453367)仍有拔线后自动唤醒的记录。上游公布的待机和亮屏功耗数据来自一加平板 2 Pro 16 GB 版。详见[迁移和回归记录](docs/upstream-1.0.0.md)。

本项目独立维护测试和构建流程。感谢 [yzddmr6 及原项目贡献者](https://github.com/yzddmr6/onepluspad-2pro-macos) 和 [cescqh-cloud 的 OPPO 实机记录](https://github.com/cescqh-cloud/pad4pro-macos)。上游源码通过 Git 子模块 `upstream` 固定到 [v1.0.1](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/c19de4b5e850b762a1ce3d471b4d2b8133ddfad8)，保留完整来源和许可。

开发分支已[迁移到上游 v1.0.1](docs/upstream-1.0.1-review.md)，同步预构建归档校验清单和 TurnipMetal 版本，现有 78 份下游补丁。近期修复包括[GPU 多环交错时遗漏帧耗时拆分](docs/bench-fences.md)、[GPU 首次唤醒沿用旧高频](docs/gpu-wake-cap.md)、[UFS 重置时漏算查询耗时](docs/ufs-reset.md)、[多媒体供电请求失败后残留过高下限](docs/mm-floors.md)、[USB 空口误醒](docs/usb-debounce.md)、[传感器拒绝停流](docs/sensor-stop.md)、[充电服务离线后未释放休眠限制](docs/charge-hold.md)和[弱供电时反复切换充电开关](docs/charge-current.md)。安装环境构建不会重编归档中的内核和驱动。

[v1.2.0 迁移进展](docs/upstream-1.2.0-review.md)记录 78 份补丁的试应用和新版安装器的隔离验证。

[与上游 v1.2.0 的对照](docs/installer-comparison.md#与上游-v120-的对照)列出电脑端写表前后的四组模拟结果、离线备份验证范围和上游已有的功能。

查看[下游源码标签](https://github.com/libai2026/my_macos/tags)和[本仓库的补丁](patches/README.md)。以 `v0.17.0-opd2409.1` 为例，`v0.17.0` 对应[上游预览版](https://github.com/yzddmr6/onepluspad-2pro-macos/releases/tag/v0.17.0)，`opd2409` 表示目标机型，末尾的 `.1` 表示该上游版本下的第一次修订。详见[标签规则](CONTRIBUTING.md#源码标签)。

## Apple 权利声明与关停承诺

本项目由社区独立维护，与 Apple Inc.、OPPO、一加和高通均无隶属或授权关系。Apple、macOS 等商标归各自权利人所有。本仓库不提供 macOS 系统文件、Apple 专有镜像、密钥或设备备份。使用 Apple 软件须遵守其[许可协议](https://www.apple.com/legal/sla/docs/macOS27.pdf)，该协议将 macOS 的安装和使用限定在 Apple 品牌计算机上。本声明不授予额外许可。

**若 Apple 或其授权代表通知我们不允许本项目继续公开，维护者将在收到并核实通知后立即停止构建和分发，下架由本项目控制的发布内容，并关闭本公开仓库。** 请在 [Issues](https://github.com/libai2026/my_macos/issues/new) 留下公开可核实的通知、涉及的内容及官方联系渠道，勿公开个人信息或机密文件。其他权利人也可通过此渠道联系。我们无法撤回第三方已经保存的副本或控制独立分支。

### Notice to rights holders

This independent community project has no affiliation with or endorsement from Apple, OPPO, OnePlus or Qualcomm. All trademarks belong to their respective owners. This repository provides no macOS system files, proprietary Apple images, keys or device backups. Apple's software license terms apply.

**If Apple or its authorized representative informs us that this project may not remain public, we will immediately stop builds and distribution, remove releases under our control and take this public repository offline upon receipt and verification of the notice.** Rights holders may contact us via [Issues](https://github.com/libai2026/my_macos/issues/new). Please identify the material and provide a verifiable official contact without posting confidential information. We cannot recall third-party copies or independent forks.

已有项目版 macOS 的设备可[只读对照进程 CPU 占用与温度](docs/thermal.md#远控时的-cpu-占用)。已有两份内核快照时，可[逐核对照唤醒前后的空闲状态](docs/thermal.md#唤醒前后逐核对照)。已有 macOS 日志时，可[离线统计视频解码的 CPU 拷贝](docs/thermal.md#离线统计解码拷贝)。[解码缓冲区修复](docs/video-planes.md)和 [GPU 调频对照](docs/video-cadence.md#复核四帧后退出慢帧状态的提案)均未在目标平板上验证功耗。

## 不刷机时怎么验证

在 [Actions → OPD2409](https://github.com/libai2026/my_macos/actions/workflows/opd2409.yml) 选择 **Run workflow** 和要验证的分支（本轮为 `dev/opd2409-asset-check`），再按需要选模式。所有模式都在 GitHub 上运行，无需连接平板。

| 模式 | 验证内容 | 结果 |
| --- | --- | --- |
| `check` | 本仓库脚本、256 GB 分区、模拟 12 GB 内存、全新安装前的镜像和归档核验、分段下载与异常响应的断点保护、系统盘参数、备份 GPT、最小分区空间、触屏分区方案与中断恢复、欢迎页重启、软链接打包、主机预检、模拟电源事件、同版本更新、缺少安装目录、空间不足、安装环境自更新、启动与 ESP 恢复失败、蓝牙与 USB 休眠、CPU 空闲与唤醒策略 | 测试记录 |
| `preview`（默认） | 增加安装器交互测试，以及中文和英文的安装页、维护页、调整大小页和 USB 操作提示页 | 在运行页面的 Artifacts 下载 `simulated-OPD2409-12-256`，8 张模拟截图保留 7 天 |
| `installer` | 在主分支或手动选择的 `dev/` 分支同时执行预览和 ARM64 编译，回读同次构建的镜像及四个配套归档 | 摘要记录大小和 SHA-256，不上传镜像 |

Linux 组合测试和两组逐项补丁检查并行运行。预览与安装环境均等待这三项成功。详见[视频功耗回放与相关项目审查](docs/video-power-review.md)和[待机与外屏验证](docs/idle-and-display-review.md)。

开发分支在 **Run workflow** 里选择 `dev/` 开头的分支和 `installer` 模式才会编译。主分支更新补丁、上游版本或构建依赖时自动构建安装环境。只改测试和状态脚本时运行检查。拉取请求只执行检查。考虑到[原厂固件的许可范围](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/LICENSES/LicenseRef-OnePlus-C34-Stock.txt)，云端仅公开模拟截图和构建记录。

跨版本更新测试使用上游的 OPD2413 模拟分区。OPD2409 12 GB + 256 GB 的模拟覆盖全新安装、重装、续装、同版本更新和[原厂启动备份与恢复](tests/installer/test_opd2409_restore.py)。[启动备份预检](docs/installer-comparison.md#启动备份预检)会拒绝长度不符的原件。触屏端还会检查启动分区容量和 Android 内核。

**中断后不要直接重装。** 如果引导分区（ESP）无法挂载，或续装记录与现场不符，请保留现有备份和错误信息。安装器会[检查 ESP 和续装记录](docs/installer-comparison.md#esp-与续装检查)。触屏端首次可写挂载前会尝试修复 FAT，可能修改磁盘。更新或保留布局重装时会保留根目录的找回文件。这些检查无法确认某个 ColorOS 版本能否启动。

电脑端安装中断后，请先完整保留原工作目录和安装包。[电脑端续装检查](docs/installer-comparison.md#电脑端续装检查)会核对备份、安装模式、步骤顺序、引导状态和需要写回的设备身份。

恢复会擦除 Android 用户数据，启动分区备份无法找回个人文件。改写分区表后可能失去原 ESP。已有安装器备份可在电脑上[离线核验并另存](docs/installer-comparison.md#离线另存)。已验证[分区表中断和电脑端恢复模拟](docs/installer-comparison.md#分区表中断测试)，仍无跨重启自动恢复保证。上述流程不生成完整 macOS 系统盘或自定义驱动更新包。具体范围见[开发进度](features.md)。

**定制安装器的在线更新尚未验证。** 维护页的「检查新版本」查询上游发布。确认更新安装环境后，下一次启动可能使用上游原版，失去本仓库的定制改动。安装器需要补齐本地环境时，默认从上游下载 `installer.img`。如果下载镜像与运行中的定制环境不匹配，安装器会拒绝使用。详见[补丁来源与验证范围](patches/README.md)。

## 触屏安装器能做什么

误入安装器时，可在安装或维护欢迎页选择「重启」。电脑正在通过 USB 操作时，安装器会拦截欢迎页的重启请求。实际重启后进入哪个系统取决于设备的启动配置。

**只有全新安装可以调整大小，全新安装会清空数据。** 在系统组合页选择「调整大小」，可拖动分隔条或用数字键输入 Android 和 Ubuntu 的容量，剩余空间留给 macOS。Ubuntu 仅预留分区。更新和重装 macOS 保持原分区布局。中断后更改容量会从头开始安装。

以下为 OPD2409 的 256 GB 预设双系统示例。安装器按整数 GiB 计算，界面标为 GB。表中未计入设备固定分区、对齐和小数余量。

| Android 数据分区 | macOS 分区 |
| --- | --- |
| 64 GiB | 153 GiB |
| 128 GiB | 89 GiB |
| 153 GiB | 64 GiB（下限） |

## 发热与待机耗电

见[发热与待机耗电排查](docs/thermal.md)。已经安装项目版 macOS 的设备可以用 [pad-thermal](scripts/pad-thermal) 只读查看各测点温度、功耗、低电量模式和 USB 唤醒次数。用 `sh pad-thermal --standby` 对照锁屏前后的休眠时长、取消次数和唤醒来源。已有内核日志可用 [sleep-wakes.py](docs/thermal.md#离线核对每次唤醒) 区分最终唤醒和休眠期间的中断活动。用 [cpu-residency.py](docs/thermal.md#双簇频率驻留对照) 离线对比两簇 CPU 的低频驻留和调频次数。用 [pad-gpu](scripts/pad-gpu) 对比播放和暂停后的 GPU 忙时，`--idle` 会先静置 5 秒。[`--memory`](docs/thermal.md#gpu-内存和页面请求) 对照内存占用和页面请求耗时，读取会重置近期延迟峰值。无需为了排查而刷机。

## 已安装 macOS 后核对版本

把 [pad-status](scripts/pad-status) 复制到平板。在平板的 macOS 终端中进入脚本所在目录，执行以下命令。示例取自[上游 v1.0.1 实机报告](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1020#issuecomment-8172215123)。该构建比发布标签少两笔文档提交。自行构建时请用实际构建记录里的提交号。

```sh
sh pad-status
sh pad-status --expect 735d416abe80
```

脚本不需要管理员权限，不联网，不写分区。它只输出系统与固件版本、上游提交号、CPU 核数、系统报告的内存字节数和电量。可在更新前后分别保存输出，用 `diff -u before.txt after.txt` 对比。不要公开未经检查的设备报告。

退出码 0 表示读到了固件版本，指定提交号时还表示匹配。1 表示提交号不符，可检查是否回退了旧版。2 表示无法确认版本、参数有误或系统不适用。上游提交号不能区分基于同一版本的不同本地补丁，请另记主仓库提交和 Actions 链接。

## 开发

参见[本地源码补丁流程](patches/README.md)、[维护指南与实机证据](CONTRIBUTING.md)和[兼容性反馈表](https://github.com/libai2026/my_macos/issues/new?template=device.yml)。

```sh
git clone --recurse-submodules https://github.com/libai2026/my_macos.git
cd my_macos
scripts/apply-patches
python3.12 tests/test_opd2409.py -v
```

仅在需要本地复查分区计算时运行最后一行。上游的 256 GB 预设使用 60,817,408 个 4096 字节扇区，实际设备可能不同。首次安装需要解锁引导程序并清空数据，先核对型号、ColorOS 完整版本、启动条件与备份恢复方案。请勿上传设备序列号、账户、分区转储或完整日志。

本仓库自行编写的文件按 [GPL-2.0-only](LICENSE) 发布。子模块保留上游各文件的许可证，详见 [NOTICE](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/NOTICE)。
