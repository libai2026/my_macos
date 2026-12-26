# OPPO Pad 4 Pro · macOS 社区开发

[![OPD2409](https://github.com/libai2026/my_macos/actions/workflows/opd2409.yml/badge.svg)](https://github.com/libai2026/my_macos/actions/workflows/opd2409.yml)

目标机型为 **OPD2409，12 GB + 256 GB**。当前处于离线验证阶段，尚未在该配置上确认开机、触控、充电或恢复。请勿凭绿色构建状态刷机。

本项目独立维护测试和构建流程。感谢 [yzddmr6 及原项目贡献者](https://github.com/yzddmr6/onepluspad-2pro-macos) 和 [cescqh-cloud 的 OPPO 实机记录](https://github.com/cescqh-cloud/pad4pro-macos)。上游源码通过 Git 子模块 `upstream` 固定到 [v0.16.0](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/99d7077fe9ae0889d7c428395dc91a27b5b6fb83)，保留完整来源和许可。

## Apple 权利声明与关停承诺

本项目由社区独立维护，与 Apple Inc.、OPPO、一加和高通均无隶属或授权关系。Apple、macOS 等商标归各自权利人所有。本仓库不提供 macOS 系统文件、Apple 专有镜像、密钥或设备备份。使用 Apple 软件须遵守其[许可协议](https://www.apple.com/legal/sla/docs/macOS27.pdf)，该协议将 macOS 的安装和使用限定在 Apple 品牌计算机上。本声明不授予额外许可。

**若 Apple 或其授权代表通知我们不允许本项目继续公开，维护者将在收到并核实通知后立即停止构建和分发，下架由本项目控制的发布内容，并关闭本公开仓库。** 请在 [Issues](https://github.com/libai2026/my_macos/issues/new) 留下公开可核实的通知、涉及的内容及官方联系渠道，勿公开个人信息或机密文件。其他权利人也可通过此渠道联系。我们无法撤回第三方已经保存的副本或控制独立分支。

### Notice to rights holders

This independent community project has no affiliation with or endorsement from Apple, OPPO, OnePlus or Qualcomm. All trademarks belong to their respective owners. This repository provides no macOS system files, proprietary Apple images, keys or device backups. Apple's software license terms apply.

**If Apple or its authorized representative informs us that this project may not remain public, we will immediately stop builds and distribution, remove releases under our control and take this public repository offline upon receipt and verification of the notice.** Rights holders may contact us via [Issues](https://github.com/libai2026/my_macos/issues/new). Please identify the material and provide a verifiable official contact without posting confidential information. We cannot recall third-party copies or independent forks.

## 在 GitHub 上构建

进入 [Actions → OPD2409](https://github.com/libai2026/my_macos/actions/workflows/opd2409.yml)，选择 **Run workflow** 和 `main`。无需在本地虚拟机安装 Docker、编译内核或下载系统镜像。

- `check` 测试 OPD2409 的 256 GB 双系统容量和空间不足时的拒绝逻辑，并编译上游内存映射测试，包含模拟 12 GB 的设备树。
- `installer` 在 GitHub 托管的 Ubuntu 运行器上构建 ARM64 安装环境。摘要记录大小和 SHA-256。安装环境与完整 macOS 系统盘是两个不同的产物。考虑到[原厂固件的许可范围](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.16.0/LICENSES/LicenseRef-OnePlus-C34-Stock.txt)，本仓库只公布构建结果，不上传镜像。
- 提交到 `main` 涉及构建输入时自动运行，拉取请求只执行离线检查。工作流只读仓库，无需另配密钥。

## 开发

参见[本地源码补丁流程](patches/README.md)、[维护指南与实机证据](CONTRIBUTING.md)和[兼容性反馈表](https://github.com/libai2026/my_macos/issues/new?template=device.yml)。

```sh
git clone --recurse-submodules https://github.com/libai2026/my_macos.git
cd my_macos
scripts/apply-patches
python3.12 tests/test_opd2409.py -v
```

仅在需要本地复查分区计算时运行最后一行。上游的 256 GB 预设使用 60,817,408 个 4096 字节扇区，实际设备可能不同。首次安装需要解锁引导程序并清空数据，先核对型号、ColorOS 完整版本、启动条件与备份恢复方案。请勿上传设备序列号、账户、分区转储或完整日志。

本仓库自行编写的文件按 [GPL-2.0-only](LICENSE) 发布。子模块保留上游各文件的许可证，详见 [NOTICE](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.16.0/NOTICE)。
