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

## 恢复中断与离线备份

**恢复 Android 会清除用户数据。** 下列工具只适用于已经留存的安装器备份。没有备份时，不要为运行它去解锁、刷入或挂载平板。

| 恢复阶段 | 本分支的处理 | 仍需注意 |
| --- | --- | --- |
| 触屏确认后 | 0020 只在内存里记录恢复日志。校验备份只读挂载 ESP，错误页不再显示 ESP 日志路径。 | 关机后内存日志会丢失。没有自动修复文件系统。 |
| 写入前 | 0021 核对备份表和当前盘的标识、容量与末个可用扇区，并检查实际 GPT。 | 摘要只能核对保存的内容。无法认证备份来源或覆盖所有工具输出。 |
| 改表后 | 再次验证 GPT。0022 在第一次擦除前核对内核中两个内置分区的设备名、分区号、标签、起始位置和长度。 | 任一检查失败都会停止。此时启动分区和 GPT 可能已经改变。不要自行反复重启、改表或擦除。 |
| 原 ESP 已消失 | 再次请求平板恢复时明确停止。电脑端可用事先独立保存的备份预览恢复方案，已在模拟环境验证后续写入。 | 没有跨重启自动续跑。仍需能进入引导程序和安装环境，且 GPT 可读取并通过校验。 |

在临时文件中创建两分区 GPT，仅损坏主表头签名。sgdisk 1.0.5 执行 `--verify` 时退出码为 0，输出中既有 `Main header: ERROR` 又有 `No problems found.`。它可以在内存中用另一份表重建，再对重建结果报告成功。0021 要求存在成功行，同时拒绝含 ERROR、CRC、CRCs 或 corrupt 的诊断。电脑端安装续跑复用此检查。正常对齐提示可以通过。

### 启动备份预检

一份镜像即使少了一个字节，只要清单也按短文件重新生成，长度和摘要就仍然对得上。0026 让电脑端和触屏端恢复都读取当前设备各分区的实际字节数，与三份镜像及清单中的两组长度逐项核对。原厂布局采集的两组记录必须相同。外部归档和已安装系统的内容可能不同，恢复时只把原件摘要与原件文件比对。这样即使上一次写入被打断，仍有机会用完整备份恢复。

只接受原厂布局、电脑提供的归档或 Linux 切换工具保存的 Android 归档。采集和恢复会排除含已知安装器、Linux 或 Stage 0 标记的原件。标记和摘要都不能证明镜像来自厂商、与当前固件匹配或可以启动。

0027 在触屏安装、重装和续装前检查 ESP 上的首份备份。记录损坏、缺件、来源不明或设备不符时会在下载和写盘前停止，保留原日志和续装状态。模拟中断后，安装器从已核验的内存副本读取原件。若安装器选用 Linux 切换工具的归档，会检查实际选中的那份镜像。正常更新无需读取留存原件。检测到启动镜像断写的更新会先核验备份。

- 电脑安装可能没在 ESP 上留原件。启动镜像仍完整时可继续兼容的重装。需要 Android 的布局先用引导制作工具检查输入格式，不能把纯 macOS 的启动镜像当作 Android 原件。
- 启动镜像断写且缺少原件时，停止安装。纯 macOS 目标也要检查备用镜像中已有的 AVB 尾部能否解析。没有实现自动修复。
- 这些检查依赖能读到 ESP 上的记录或残留文件。ESP 挂载失败与改表后还未格式化可能表现相同。若记录、备份文件和续装状态全部消失，也无法仅从现场判断是否曾有备份。

### 离线另存

适用于带 Python 3.11 或更新版本的 Linux 电脑，仓库已检出固定的 `upstream` 子模块。源目录是已经复制到本地的 `EFI/erhai-installer/backup` 或电脑安装器工作目录下的 `backup`。请用自己的私有路径替换示例。目标父目录须已存在，建议在另一块加密磁盘上。不要把备份放入公开仓库或上传到 GitHub Actions。

```sh
python3 scripts/save-android-backup.py /private/source/backup
python3 scripts/save-android-backup.py /private/source/backup --save-to /private/second-disk/android-copy
python3 scripts/save-android-backup.py /private/second-disk/android-copy
```

脚本不调用 ADB、fastboot、挂载或写盘工具。它只另存 `backup.json`、`table.txt`、`gpt.bin` 和 `android/` 下的 `boot_a.img`、`init_boot_a.img`、`vendor_boot_a.img`。只接受 OPD2409 布局，拒绝已有目标、链接形式的备份目录或文件。回读并核对副本后才将记录命名为 `backup.json`。脚本不打印序列号或磁盘标识，备份本身含有这些信息。

离线检查也会核对原厂记录、整数长度和已知非原件标记。它无法读取设备实际分区长度，文件与清单一致仍不足以判定可恢复。

恢复使用 `table.txt` 和三份启动镜像，`gpt.bin` 仅按记录校验摘要并归档。此副本不含用户文件、完整固件或安装续跑状态。模拟验证了原目录移走后，电脑端仍能读取副本并完成模拟恢复。未在真机验证写入、启动或救援。

## 分区表中断测试

分区表有主、副两份。只要其中一份还能被解析，安装器就可能看见一个看似可用的布局。0023 和 0024 在触屏安装、续装、重装以及电脑端安装规划前复用 GPT 检查。触屏重装检查失败时也不会把日志写回旧 ESP。电脑端的只读安装预览同样会拒绝异常表。

[回归用例](../tests/installer/test_opd2409_restore.py)在 8 MiB 临时文件中用 `sgdisk` 生成新旧布局，将主表头、主分区项、副表头、副分区项分别替换为新或旧版本。16 种组合中，两种完整布局通过，14 种混合布局均被拒绝。回读还会检查验证过程没有改动文件。普通文件使用 512 字节逻辑扇区，测试针对诊断信息。OPD2409 的布局模拟另用 4096 字节逻辑扇区。没有模拟单个扇区内部的损坏、硬件写入顺序或真实掉电。

**电脑端恢复的中断点**　引导程序会先将安装环境暂存到 `boot_a`，随后重新连接。0025 用制定恢复计划时的分区表比对重连后的实际布局，并在写表入口复查 GPT 健康状况。即使原厂布局已恢复、无需改表，也要先核对再擦除。若此时发现分区标识改变或副表损坏，后续改表、数据擦除、写回原厂启动分区及最终重启均停止。此前暂存的安装环境仍在 `boot_a`，检查不会撤销该写入。

**独立副本的验证范围**　模拟平板在改表后、擦除前中断，移走原 ESP 内的备份目录。电脑端分别从仍有双系统分区和已是原厂布局的模拟磁盘开始，只用事先另存的六个备份文件和模拟安装环境执行恢复，检查最终分区表、三份启动分区内容和操作顺序。两种情况都要求电脑能重新进入安装环境、GPT 完好且备份匹配。此测试没有实现自动修表、断电续跑或用户文件恢复。
