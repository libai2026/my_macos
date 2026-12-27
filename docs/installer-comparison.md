# 同类项目对照与恢复边界

2026-12-27 通过 GitHub API 核对仓库、提交和代码。星数是查询时的快照。选取修复时看它能否在固定的 v0.17.0 基线上复现、是否适用于 OPD2409，以及有没有能验证结果的测试。本次没有导入其他机型的镜像、驱动或分区参数。

## 逐项审查

| 项目及星数 | 解决了什么问题 | 本分支的决定 |
| --- | --- | --- |
| [OPPO Pad Mini](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release) · 3,953 | v0.5.3 以后的 [4200d48f](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/4200d48fac1e9064a6a09f0dcbd024b4d8898b75) 修复 UFS 并发测试把单块探测也拖到超时的问题，并检查控制器意外重置次数。 | 借鉴对副作用的断言。恢复中断测试逐项检查实际写入序列、旧分区表和 ESP 文件。此提交只改 Mini 模拟器，不能修复 OPD2409 存储驱动。[上一轮审查](pad-mini-0.5.3.md)已覆盖附件预检和下载续传。 |
| [OnePlus Pad 2 Pro](https://github.com/yzddmr6/onepluspad-2pro-macos) · 2,713 | [#812](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/812) 修正电脑端在 fastbootd 下先报 B 槽的误导提示。[#795](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/795) 报告安装器挂载 ESP 成功后仍无法写入。 | 回移 [21ef5166](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/21ef51662b8a49d90c0c0b8176a08e3457e8d02b) 的代码和测试为 0017。暂缓 [115107f3](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/115107f3dfc2955ae722358e45f2e022dca08551)，它会自动修复 FAT 并删除找回的文件。先在可丢弃的文件系统上验证写入前后只读状态、备份保留和中断行为。 |
| [edk2-msm](https://github.com/edk2-porting/edk2-msm) · 2,610 | [按设备配置读取引导镜像头版本](https://github.com/edk2-porting/edk2-msm/commit/7b1ba02348e17d32de7d1aa143f1ffa3679a8046)，[为特定机型启用 A/B 槽](https://github.com/edk2-porting/edk2-msm/commit/afa335171a241369e50f3348e5f1131cbd2cba39)。 | [所查版本](https://github.com/edk2-porting/edk2-msm/tree/e1952621f419f8db60ed28271264e1b5184c571d)未找到 OPD2409 板级配置。保留本机型的 A 槽限制，补测 B 槽、双活动和无活动均拒绝恢复。 |
| [Asahi Installer](https://github.com/AsahiLinux/asahi-installer) · 964 | [计算 APFS 缩容下限](https://github.com/AsahiLinux/asahi-installer/blob/09279fb91264160f8cb7960289370069bef479f9/src/main.py#L815-L842)时取预留空间与系统报告下限中的较大值，区分总空闲量与可分配空间。 | 本项目升级要在空闲区内组装系统，已有[连续空间检查](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/tools/installer/tablet.py#L719-L765)及碎片化测试。保留该检查，后续可在确认页展示所需空间和最大两段可用空间。Mac 的 diskutil 和预留数值不适用。 |
| [macOSOniPad](https://github.com/nfzerox/macOSOniPad) · 466 | [5bc9590b](https://github.com/nfzerox/macOSOniPad/commit/5bc9590ba2c904d44f7735919c122308c9662792) 将固定约 60 秒的 Wi-Fi 断线定位到 iPadOS 与 macOS 驱动事件结构差异。 | 仅参考按断线周期、原因和唤醒时间归类的排查思路。芯片与驱动栈不同，没有证据指向同一根因，不移植二进制改动。 |
| [Pad 4 Pro 同机型分支](https://github.com/cescqh-cloud/pad4pro-macos) · 46 | [c9d5bedb](https://github.com/cescqh-cloud/pad4pro-macos/blob/c9d5bedbd1b427d7421f1097d5f5c623c4268de4/README.md) 记录 16+512 的电脑端保留数据升级，以及串口分片丢包处理。 | 虽然星数较少，机型更接近。当前基线已有[分片校验与重取](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/tools/installer/transport.py#L51-L65)。接入原有伪终端、损坏分片和设备选择测试。尚无理由改变块大小或据此认定 12+256 能安装。 |

## 本分支验证了什么

- **启动模式**　0017 保留原有三项准入条件。旧版在 fastbootd 的两种模拟槽位下都先查槽位。回移后先读 `is-userspace`，错误模式立即停止。引导程序模式下仍拒绝 B 槽与未解锁设备。只覆盖电脑端 `connect()`，不能让不支持的固件进入引导程序，也没有增加自动切槽。
- **跨版本更新**　[前一轮日志](https://github.com/libai2026/my_macos/actions/runs/52046009990/job/160925661164)在中断模拟中累计报出 25 条未关闭文件警告。0018 将两次检查用的 `PlainDisk` 交给同一次平板更新管理，延迟读完页面后关闭。保留对象引用检查正常完成、写页中断和构造失败这三条路径。电脑端使用另一种文件对象，未作变更。
- **电脑端镜像读取**　上游 [#867](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/867) 指出 `StoreImage.pages()` 可能在文件提前结束时返回不完整的页。旧版用合成镜像截断一个字节即可复现。0019 原样回移 [528b35c5](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/528b35c58254892655c4f0bfa5584aeb2a092fa9)，读取 RAW 块时核实实际长度，保留原摘要检查和空洞处理。测试分别覆盖正常数据、少一个字节和少一整页。此检查只针对读取阶段，无法替代对完整镜像或真实介质的验证。
- **部分写入**　[OPD2409 恢复用例](../tests/installer/test_opd2409_restore.py)依次将三份模拟启动分区各写入首个 4 KiB 块后停止。分区表和 ESP 保持不变，重新调用恢复后端可以恢复三份内容。测试假设能再次进入安装器，无法验证真机断电重启。
- **两种分区表操作**　[启动标志测试](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/tests/installer/test_boot_slot.py#L205-L241)模拟更新启动成功标志时主、副表读回错误和断电。恢复 Android 还会重建数据盘分区表，使用不同的写入路径。模拟重建完成后令校验失败，后端会停止擦除和重启，此时新布局已没有 `macos_esp` 分区名。不能保证可以从平板上的备份再次恢复。

**仍不建议据此解锁或安装。** 解锁、全新安装及恢复 Android 都会清空用户数据。上述模拟不涵盖实际 UFS 掉电、整盘 GPT 改写中途断电、真机重新进入引导程序或原厂系统启动。未部署平板可访问的定制镜像源。
