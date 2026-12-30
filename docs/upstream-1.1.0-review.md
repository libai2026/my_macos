# v1.1.0 安装器迁移记录

2026-12-30，构建仍固定 v1.0.1 和原来的 62 份补丁。新版仅在临时目录运行。**没有验证 OPD2409 的启动、解锁、原厂 OTA 状态或真机恢复。**

## 基线和发布包

[上游 v1.1.0](https://github.com/yzddmr6/onepluspad-2pro-macos/releases/tag/v1.1.0) 的附注标签指向 `7e6ee045c7da64aacc8f24fb7ec8e6a7ea2e34e0`。[#1098](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1098) 涉及首次发布包组装时查找缺失的内核头文件。复核重新发布的清单时，`PREBUILT-SHA256SUMS` 的 SHA-256 为 `765c757e21bcf0b2d3cf40a3d943ed0cc32e51827a8b63895a60a113d00351dd`。四个预构建归档的实测大小、摘要与发布元数据和版本清单一致。未替换当前构建摘要，未试装新版。

从 8e8406e 的队列按文件名顺序试套，跳过不匹配项后继续。23 份可正向应用，4 份可反向匹配（0042、0050、0056、0080），35 份需人工核对。前置补丁缺失也会导致后续失败。此统计不代表缺陷数或可直接删除的补丁数。

## 离线备份

- [上游 #841](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/841) 对应的 [电脑端记录](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/7e6ee045/tools/installer/main.py#L299-L330)按实际存在的引导分区写入长度和摘要。[平板端补录](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/7e6ee045/tools/installer/tablet.py#L431-L454)会保留原记录。
- 原离线工具在两种情况下均会报告成功，副本却缺少 `bootloader/abl_a.img` 等文件。[修订后的工具](installer-comparison.md#离线另存)按固定名单复制，检查原记录和副本。不把这些文件加入恢复目标。未登记文件只能比对本次复制前后的内容。
- [跨版本回放](../tests/installer/compare-backups.py)用 v1.1.0 的真实备份逻辑、模拟串口、OPD2409 的 256 GB 布局和项目编号 24924 生成输入。独立进程用本仓固定版本的离线工具另存，再让新版核对备份表和选中的 Android 原件。覆盖缺一种引导分区、旧记录补录、更新后旧 vendor_boot 与当前 Android 不符、B 槽和未完成更新。
- 只接受当前分支支持的三种 Android 来源。新版从 ESP 借用旧原件时产生的中间记录 `earlier-backup` 不在其中。不要为了通过检查手工改来源或清单。备份和真实设备信息留在本地。

## 候选补丁 0021

[上游 88316417](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/88316417) 在保留 Android 且需要擦除 userdata 的安装中拒绝 B 槽和未完成更新。无法确定槽位时它仍按 A 槽处理。系统提示下载了 OTA，不能由此判断槽位或快照合并状态。[#970](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/970) 和 [#977](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/977) 也说明仅看活动槽不够。

[试迁移的 0021](../tests/installer/v1.1.0/0021-recovery-gpt.patch) 保留新版槽位逻辑。准备恢复时核对表内磁盘 GUID、扇区数和实际 GPT 诊断。两份表都经过 `layout.validate`，末尾可用扇区已由扇区数确定。电脑续装与改表后回读复用检查。平板端确认备份 ESP 仍在才尝试读取。

| 验证 | 结果与边界 |
| --- | --- |
| T1 数值 | 未增加设备常数。主机 gdisk 1.0.5 和[安装器锁定](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/7e6ee045/pins/installer.lock.toml#L48-L52)的 ARM64 1.0.10-1build1（本地 QEMU）分别回放 16 种主副表头和条目组合，只有两份完整一致的组合通过。512 字节逻辑扇区只用于普通临时文件。 |
| T2 路径 | 电脑和平板恢复共用检查。保留上游按当前槽决定是否写启动镜像的逻辑。未改变分区计划、供电要求或权限。 |
| T3 写入 | 模拟恢复预检失败时未写启动分区、未改表、未擦除。写表后校验失败时启动分区和 GPT 可能已改写，后续擦除和重启停止。仅应用 0021 时界面仍可能向 ESP 写日志。 |
| T4 反例 | 原版电脑恢复、续装及平板恢复会接受矛盾诊断。摘要正确但表内 GUID 或容量不符时，平板端直到写表回读才报错。单独破坏主表头签名后，两版工具都同时输出 `Main header: ERROR` 和 `No problems found.`。修订后拒绝，单独的对齐提示仍通过。 |
| T5 重叠 | 复核开发提交 bc8648cf 的两个安装器文件与发布版相同。下节单独验证擦除目标映射、安装前预检及重连复核。 |
| T6 范围 | 静态 pr-check 为 0 FAIL、0 CHECK，独立复核 ACCEPT，仅限隔离候选。候选补丁沿用原文件许可，main.py 为 GPL-2.0-only，tablet.py 和上游测试为 BSD-2-Clause-Patent。本仓回放沿用 GPL-2.0-only。OpenAI Codex (GPT-6) 协助实现、回放和审查。未构建或发布候选安装器。 |

## 第二阶段 · 擦除、预检与重连

按 0021 → 0022 → 0023 → 0025 依次在临时目录应用。0023 合并原队列的 0020、0023、0024。编号沿用原队列，构建脚本不读取这个目录。

| 候选 | 旧行为与复现 | 修订后的停止位置 |
| --- | --- | --- |
| [0022 擦除目标](../tests/installer/v1.1.0/0022-restore-targets.patch) | 原版按名称寻找分区，模拟外接盘同名时可能选中外接盘。恢复时若第二个目标 `metadata` 异常，可能已经擦除了 `userdata`。 | 恢复时先核对两个目标，再发出第一次擦除。首装及续装按动作逐项核对，包含 Linux 分区。已完成的动作不会撤销。 |
| [0023 安装预检与日志](../tests/installer/v1.1.0/0023-install-preflight.patch) | 仅应用前两份补丁时，电脑安装可能先写启动镜像和 GPT 才发现矛盾诊断。界面可因保存日志而修复并挂载旧 ESP。 | 电脑在安装事务规划前、平板在组装预检和读取续装状态前核验 GPT。恢复日志只留内存，安装和重装等本次 ESP 就绪后再写。构造失败时不沿用上次对象。 |
| [0025 重连复核](../tests/installer/v1.1.0/0025-recovery-reconnect.patch) | 电脑重连会更新当前表和槽位信息，导致恢复计划的比较依据也被替换。原厂布局无需改表时也可能继续擦除。 | 保留重连前的计划依据，核对 Android 槽位和 `vbmeta_a` 对 `vendor_boot` 的预期。写表或接受原布局前复核 GPT。发现变化时三份启动镜像可能已写入，后续改表、擦除和最终重启停止。 |

### 复核依据与边界

- **T1–T2**　[启动脚本](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/7e6ee045/boot/installer/init#L67-L76)依据 `super` 选盘，分区别名指向盘名加编号。沿用 [boot_slot.py](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/7e6ee045/tools/installer/boot_slot.py#L202-L211) 的换算，sysfs 每单位 512 字节，板级 GPT 每扇区 4096 字节。无新增设备写入目标、重试或权限。
- **T3**　0022 假定内置盘绑定正确。未覆盖 `super` 重名导致的选盘错误、镜像写入、格式化、文件系统修复以及核验后映射再次改变。0023 不改变界面的确认页预览。0025 的[镜像预期](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/7e6ee045/tools/installer/slots.py#L98-L120)来自描述符，未实测启动分区内容。槽位和预期不变也不能证明系统可启动。
- **T4**　分别向两个恢复目标注入别名、设备名、设备类型、分区号、分区名、起点、长度异常，共 14 组。另测同名外接盘、Linux 续装、重装、日志写入失败、关机和重启。在需改表与无需改表两种布局中分别改变分区 GUID、GPT 诊断、Android 槽位或镜像预期，共 8 组。变更前后用模拟磁盘对照，保留正常 A/B 槽及中断恢复回归。
- **T5–T6**　对照上游 v1.1.0、开发提交 bc8648cf 及 103 个开放 Issue 和 28 个 PR 的标题（含 1 个草稿），保留上游对 OTA 和 B 槽的判断。三份静态检查各为 0 FAIL、0 CHECK，定向模拟单独执行。三份补丁分别通过独立复核，结论仅适用于隔离测试。0026 起的备份与续装校验仍需适配。未对候选做完整构建或真机测试。

## 复核方式

在已初始化子模块的 Linux 工作区，使用 Python 3.11 以上版本和 gdisk，运行 `tests/installer/run-migration`。缺少源码对象时会从上游获取固定提交。脚本在临时目录先测原版，再应用候选补丁做定向回归。常规工作流在另一棵源码树验证现有分支。两组测试均使用合成输入，不需要设备或个人备份。
