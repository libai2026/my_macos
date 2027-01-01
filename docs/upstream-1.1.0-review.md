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
- **T5–T6**　对照上游 v1.1.0、开发提交 bc8648cf 及 103 个开放 Issue 和 28 个 PR 的标题（含 1 个草稿），保留上游对 OTA 和 B 槽的判断。三份静态检查各为 0 FAIL、0 CHECK，定向模拟单独执行。三份补丁分别通过独立复核，结论仅适用于隔离测试。备份和续装输入另见第三阶段。未对候选做完整构建或真机测试。

## 第三阶段 · Android 备份和续装输入

在第二阶段的源码上依次加入下列检查。回放使用临时文件和模拟分区。OPD2409 256 GB 的专门用例是跨版本备份对照，其他测试沿用上游合成设备。

| 候选 | 故障复现 | 处理与保留的行为 |
| --- | --- | --- |
| [0026 恢复原件](../tests/installer/v1.1.0/0026-android-originals.patch) | 把三份启动镜像分别截短或加长一字节，同步改清单和摘要。旧版可进入模拟写入，部分情况重连才失败。 | 对照设备报告的整分区长度。默认备份另查来源、长度、摘要和原厂记录一致性。另选更新后的 Android 原件时保留对当前系统的适配检查，不强求匹配旧摘要。B 槽恢复不写 A 槽启动分区。 |
| [0027 保留的首份备份](../tests/installer/v1.1.0/0027-retained-originals.patch) | 旧版可能复用损坏文件，或到写启动分区时才报错。安装、重装、续装和中断更新均用界面模拟失败后关机。 | 核对已登记备份的归属、保存的分区表和原件，使用检查过的内存副本。预检失败不为日志写旧 ESP。启动镜像完好时正常更新不依赖这些原件。 |
| [0028 启动输入](../tests/installer/v1.1.0/0028-boot-inputs.patch) | 续装前模拟 Android 切到 B 槽、正在更新或辅助分区内容改变。另测错误容量、缺失 Android、错误内核头、超出跳转范围和损坏的版本信息。 | 续装复用原槽位规则。使用 Android 原件时检查辅助分区。按板级配置检查容量，提前解析选中内核。预检和构建共享原有的 Stage 0 偏移与范围判断。 |

### 审查发现的断电回归

电脑安装的设备可能只有可用的当前启动镜像，没有独立的 Android 原件。首次平板重装若在复制 `current/` 之后、写 `backup.json` 之前断电，0027 初稿会一直拒绝重试。现已区分仅有当前镜像的中间目录和残留的 `android/` 原件。前者在当前镜像可用时能继续，测试核对了原分区布局、设备身份和 Android 启动入口，恢复选项仍不出现。后者只允许从可识别的当前原厂镜像重建。已有续装状态却缺少备份记录时仍停止。

### 验证范围

- **T1–T2**　长度来自 [boot-info](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/7e6ee045/boot/installer/device#L64-L71) 和板级 `boot_bytes`。内核检查沿用[构建器](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/7e6ee045/tools/boot-hook.py#L724-L733)的对齐和跳转限制，未改镜像布局或写入权限。
- **T3–T4**　反例先在前一阶段复现。保留 Android 更新后另选备份、首次复制中断、各写入点中断、重装、正常更新和 B 槽回归。清单与文件一致无法证明来源真实。检查不覆盖不可读 ESP、核验后文件变化、完整载荷能否放下或实际启动结果。
- **T5–T6**　复核开发分支 `bc8648cf` 和上游 138 个开放标题。三笔候选分别通过静态检查和独立复核，模拟测试单独执行。OpenAI Codex (GPT-6) 协助。续装进度和电脑端输入检查详见第四阶段。

### 同轮功耗反馈

[上游 #1106](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1106) 提议让普通优先级线程交接不再触发交互提频下限。[#1107](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1107) 提议把空闲 Wi-Fi 关联检查从 250 毫秒延长至 2 秒，可能推迟发现被动漫游或断线。两项均缺 OPD2409 整机测量，本轮未改默认策略。[#1108](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1108) 的采样同时包含后台同步和索引，不能据此确定打字耗电的原因。[#1110](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1110) 的键盘充电与唤醒记录来自一加平板，可用于后续核对键盘状态帧和实际按键的区别。

## 第四阶段 · 断电续装

**不要用这批候选接管旧版中断的安装。** 电脑端需要重新试启动时，会用本次安装保存的 `parked_boot_sha256` 核对 `boot_a`。旧进度文件缺少这项证据时，候选会停止。请保留原版安装器、安装包、完整工作目录和备份，不要手填摘要或删除进度文件。

| 候选 | 复现的问题 | 处理方式 |
| --- | --- | --- |
| [0029 平板进度](../tests/installer/v1.1.0/0029-esp-resume.patch) | 无法挂载、卸载失败或进度损坏可能导致重新格式化。乱序记录能跳过写入，FAT 修复找回的文件可能被删除。 | 核对磁盘、序列号、布局、步骤依赖及已完成的启动镜像结构。允许改区后再次中断。挂载失败时，只在内置盘映射一致、分区全长可读且全零、原厂启动输入通过检查时允许重新开始。写入同步后再查只读标志，保留非空找回文件。 |
| [0030 电脑输入](../tests/installer/v1.1.0/0030-host-resume-inputs.patch) | 在模拟 OPD2409 256 GB 改表后中断，改变槽位、更新状态、辅助镜像或原件，原流程可能继续写入。 | 预览和执行均重查原备份、安装包布局、容量和保留模式。沿用槽位规则，含 Android 时核对辅助镜像。恢复路径仍保留现场受保护分区的属性。 |
| [0031 电脑进度](../tests/installer/v1.1.0/0031-host-resume-progress.patch) | 仅按步骤名称跳过写入，未核对顺序及实际启动状态。 | 校验完成列表是实际操作序列的前缀。核对保留或已写完的启动镜像。目标变化需要重新试启动时，先确认临时安装器仍在，再撤销旧验证。相同目标在最终写入后、登记前中断，允许按原验证重试。 |
| [0032 设备身份](../tests/installer/v1.1.0/0032-retained-identity.patch) | 保留布局重装时，电脑端副本丢失可能生成新身份，有效但不属于本次安装的身份文件也可能被接受。 | 保留布局重装在首次执行和断点续装时均对照原 ESP 副本，回写前再次核验。回写后不再依赖临时文件。若预检后才丢失，不会重新生成身份或登记完成，之前的分区写入不会撤销。 |

### 复核中修正的问题

- 两端遇到 B 槽或更新未完成时，原提示声称尚未写入并建议直接启动 Android。续装时可能已经改表、暂驻安装器或擦除数据。新提示含 `Resume stopped`，要求保留备份。上游 [BUILD](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/7e6ee045/docs/BUILD.md#L676)、[INSTALL](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/7e6ee045/docs/INSTALL.md#L265)、[FAQ](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/7e6ee045/docs/FAQ.md#L118-L119) 及对应英文版的这两条初装指引只适用于首次写入前的拒绝。不要据此处理续装中断。
- 上次更新可能在同一目录留下 `installer-parked.img`。本次安装若无需重新封装，按文件是否存在推断驻留镜像会误拒。现记录本次选中镜像的摘要，并用它核对回读结果。超时重试命令也保留显式指定的 `--installer-image`。测试覆盖残留文件和带空格的自定义路径。
- 最终写入回读失败时，如果电脑磁盘已满，重复保存进度会阻断恢复。模拟中让保存操作报错，确认仍能恢复同一临时安装器并回读。更换临时镜像的重试仅在恢复回读通过后更新摘要。重新封装本身仍可能需要电脑磁盘空间。
- 平板端重装只将工作身份保存在 ESP，重置后没有电脑端的第二份副本。若需重写文件，会在写入前核验保存的身份，清理旧文件前再检查内存副本。缺失或格式损坏时停止。已写完且无需重新组装时可继续。格式正确但已被替换的单份身份仍无法识别。

### 验证范围

- **T1–T2**　沿用 GPT 保护范围、内核提供的分区起点和长度、现有传输块大小及 SHA-256 格式。电脑端增加一项进度字段，暂驻前通过现有原子替换流程保存。未新增设备写入目标或放宽槽位规则。
- **T3–T4**　四笔改动均先跑反例，再回放正常安装、逐步中断、保留布局重装、重新试启动及跨版本备份。新增 65 次定向测试执行，含重复回归。合法前缀不能证明此前的写入持久化。无法排除检查后文件变化或多个副本同时被替换。全零要求也可能拦住含旧数据的未格式化区域。
- **T5–T6**　核对上游开发提交 `bc8648cf`、108 个开放议题和 36 个 PR（含 4 个草稿）。四笔分别做静态检查、定向模拟和独立复核。OpenAI Codex (GPT-6) 协助。未构建完整候选，未验证真实掉电、启动或发热。

### 待机线索

[上游 #1117](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1117) 的 OPD2413 空口日志显示，02:52:06 入睡，02:52:18 因 `piano.usb` 唤醒。日志缺少前后两次端口角色，无法区分[开始接收供电和停止对外供电](thermal-feedback.md#usb-唤醒)。[0084](usb-wake.md) 处理的是恢复请求重复执行，不能据此认定已解决空口误醒。

Wi-Fi 的 [#1113](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1113) 增加只读计数。[#1114](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1114)、[#1115](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1115)、[#1116](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1116) 依次涉及影子寄存器与事件环、PCIe L1、L1 子状态和 MHI 省电。[后续实机报告](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1091#issuecomment-8210825152)记录四项组合 d5ed0c8 的四次异常重启。#1115 和 #1116 后来已关闭。新方案 #1164 的测试条件见[无线省电复核](thermal-feedback.md#无线省电与视频负载--2026-12-30)。#1113 新版改用缓存，仍不能据此判断组合已稳定。本仓未引入这四项。

另有 [OPD2409 的拔线采样和反例](thermal-feedback.md#opd2409-拔线后的供电方向)，只在主机回放。

## 复核方式

在已初始化子模块的 Linux 工作区，使用 Python 3.11 以上版本和 gdisk，运行 `tests/installer/run-migration`。缺少源码对象时会从上游获取固定提交。脚本在临时目录先测原版，再应用候选补丁做定向回归。常规工作流在另一棵源码树验证现有分支。两组测试均使用合成输入，不需要设备或个人备份。
