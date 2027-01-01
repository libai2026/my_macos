# 本地源码补丁

按编号应用到上游 v1.0.1。当前七十八份差异逐文件沿用原许可。0021、0024、0025、0026、0030、0031、0032 和 0079 的 `tools/installer/main.py` 与 0089 的 `ErhaiKeyboard.cpp` 为 [GPL-2.0-only](../LICENSE)。0038、0039、0061、0090 和 0105 中的 `adreno830/` 源码和测试、`hang-recovery.cpp` 以及 0059、0060、0080 和 0087 的全部文件保留 [MIT](NativeAdreno-MIT.txt)，0100 的内核差异和内核测试保留 [APSL-2.0](APSL-2.0.txt)，0102 中的 ChargeCell.h 保留 [GPL-2.0-only](../LICENSE)，其余源码和测试沿用 [BSD-2-Clause-Patent](BSD-2-Clause-Patent.txt)。不收录固件、镜像、设备信息或密钥。保留历史编号。

| 编号 | 来源 | 验证范围 |
| --- | --- | --- |
| 0001 | 本仓库的安装界面修正 | 显示探测到的型号，保留新版维护页。 |
| 0004 | 本仓库 · [上游 Issue #720](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/720) | 复用上游 host_busy 页面。工作线程开始前再次检查 USB 电脑标记，保留原有日志。 |
| 0007 | cyq1017 · [59df5e77](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/59df5e7763b0059c1e4a2c92668b194673f27c1a) · 下游适配 | 保留上游预检，诊断不再建议修改主机全局配置。 |
| 0009 | cyq1017、yzddmr6 · [#695](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/695) · `3495f905`、`b541988e` | 仅补充整盘和分阶段写入、缓存键的断言。 |
| 0010 | yzddmr6 · [8cbc2027](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/8cbc202725c5405303e51d6f6a4baa6a322665d9) | 组装前按板级配置拒绝不足 64 GiB 的分区，检查工作区和下载区边界。 |
| 0011 | yzddmr6 · [#721](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/721) · [eb9659ba](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/eb9659ba89c3d1021c868fda248ccd9644bd151c) | 保留上游两个重启键，检查 USB、忙碌状态和过期事件。 |
| 0012 | yzddmr6 · [#732](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/732) · [d7aff8f2](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/d7aff8f2edccd2b8fd72963f6c1c68cc58cc4231)、`8cbc2027` | 核对分区选项和续装 GPT，检查更新时清除旧的安装选项。 |
| 0013 | 本仓库 · [#696 后续](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/696) | 启动写入失败后，即使恢复 ESP 报错也尝试一次启动备份，验证两种恢复结果及异常链。 |
| 0014 | 本仓独立实现 · [Mini v0.5.3 审查](../docs/pad-mini-0.5.3.md) | 触屏全新安装先在 RAM 验证安装环境，复查电量后写盘。模拟断网、错版、缺文件、低电量和续装场景。 |
| 0015 | 本仓独立实现 · [发布归档预检](../docs/pad-mini-0.5.3.md#0015-在清除数据前核验发布归档) | 验证四个归档，复用内存缓存。模拟清单缺失、摘要错误、断电续装和容量变更。 |
| 0016 | 本仓独立实现 · [分段响应与续传验证](../docs/pad-mini-0.5.3.md#0016-校验分段响应并保留断点) | 覆盖响应头缺失、区间错位、总长变化、中途拒绝、短区间、整文件与分段之间切换、短响应后取消。 |
| 0018 | 本仓独立实现 · [跨版本更新警告](../docs/installer-comparison.md) | 组装后复用一份只读源文件，完成或异常退出时显式关闭。验证延迟读页、构造失败与写入中断。 |
| 0020 | 本仓独立实现 · [恢复日志](../docs/installer-comparison.md#恢复中断与离线备份) | 触屏恢复期间只保留内存日志，验证拒绝、再次确认、完成及关机均不向 ESP 写日志。 |
| 0021 | 本仓独立实现 · [分区表校验](../docs/installer-comparison.md#恢复中断与离线备份) | 拒绝同时报告损坏和成功的 GPT，校验备份表的磁盘标识和容量。覆盖恢复、电脑端安装续跑及缺失 ESP。 |
| 0022 | 本仓独立实现 · [内核分区映射](../docs/installer-comparison.md#恢复中断与离线备份) | 擦除前同时验证两个内置目标，模拟旧映射和同名外接分区，核对实际命令路径。 |
| 0023 | 本仓独立实现 · [触屏安装预检](../docs/installer-comparison.md#分区表中断测试) | 全新安装、续装和重装先核对 GPT。重装预检失败时保留原 ESP 日志。 |
| 0024 | 本仓独立实现 · [电脑端安装预检](../docs/installer-comparison.md#分区表中断测试) | 规划与备份前检查 GPT。覆盖全新安装和保留布局安装的预览与执行。 |
| 0025 | 本仓独立实现 · [电脑端恢复重连](../docs/installer-comparison.md#分区表中断测试) | 写表入口复核 GPT。电脑端恢复跨重连保留规划时的表，若布局已变则停止。 |
| 0026 | 本仓独立实现 · [启动备份预检](../docs/installer-comparison.md#启动备份预检) | 电脑端和触屏端恢复逐一核对三份启动分区长度、备份来源与原厂记录。外部采集也检查已知非原件标记。 |
| 0027 | 本仓独立实现 · [首份备份复用](../docs/installer-comparison.md#启动备份预检) | 触屏安装、续装和断写更新先验证留存原件及启动输入。更新预检失败时保留 ESP 日志。 |
| 0028 | 本仓独立实现 · [启动输入检查](../docs/installer-comparison.md#esp-与续装检查) | 触屏安装前对照板级容量，复用引导组装工具的内核和跳转距离检查。续装与断写更新复核辅助启动分区。 |
| 0029 | 挂载检查参考 yzddmr6 的 [115107f3](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/115107f3dfc2955ae722358e45f2e022dca08551)（BSD-2-Clause-Patent），续装检查为本仓实现 | 保留上游第一次写入前的 FAT 检查和修复。同步后检查只读状态，核对续装步骤和引导。更新和保留布局重装时保留根目录的找回文件。 |
| 0030 | 本仓独立实现 · [电脑续装输入](../docs/installer-comparison.md#电脑端续装检查) | 预览和执行前复核原厂启动备份、布局、模式和分区容量。保留 Android 时比对两个辅助启动分区。 |
| 0031 | 本仓独立实现 · [电脑续装进度](../docs/installer-comparison.md#电脑端续装检查) | 按实际操作顺序核对记录，检查试启动所需的驻留安装器、已完成的引导写入和保留的启动分区。 |
| 0032 | 本仓独立实现 · [电脑续装身份](../docs/installer-comparison.md#电脑端续装检查) | 保留布局重装时，写回设备文件前核对两份身份文件。缺失或不一致时拒绝生成替代身份。 |
| 0035 | stmtc233 · [#791](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/791) · [317c6d55](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/317c6d554c478d07803a980b4ee8ff64e76302e0) · 下游适配 | 上游已包含内屏修复。保留外接屏的总像素和时钟计算，覆盖小数刷新率与超长帧。 |
| 0038 | 本仓独立实现 · [GPU 空闲状态更新](../docs/gpu-slumber.md) | 模拟两组错开的计时、提频到期、亮屏和服务线程登记等待时的通知。 |
| 0039 | 本仓独立实现 · [GPU 档位快照](../docs/gpu-votes.md) | 依赖 0038。并发读写时成对传递 GPU 和内存总线档位，验证休眠唤醒及故障恢复。 |
| 0040 | 本仓独立实现 · [视频解码负载](../docs/video-input-demand.md) | 输入槽或帧额度用尽时，未接纳的重试不计入解码负载。验证选档和第二路会话准入。 |
| 0041 | 本仓独立实现 · [解码输入峰值](../docs/video-queued-peak.md) | 依赖 0040。按仍占用的输入槽估算负载，验证乱序归还与大小包交替时的选档。 |
| 0042 | Celestite-lu · [#918](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/918) · [dd10ed54](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/dd10ed544aa3ab6383d9b49aabe1fc8424bda17e) | 修正 macOS 基准工具两次电池温度采样的单位与符号。 |
| 0044 | percyHu1997 · [#932](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/932) · [fc9ea6e0](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/fc9ea6e06e7a064c33acf0f919611e13dc09ab69) | 触屏重装时保存本轮菜单和设备文件，续装不再沿用上次的副本。 |
| 0045 | John962-65 · [#936](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/936) · [9b3eed35](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/9b3eed355132f686d62726297a1edfd74a44ad88) | 原地组装系统盘时检查元数据的写入长度和回读结果，异常时停止。 |
| 0046 | 本仓 · [视频空闲](../docs/idle-and-thermal.md) | 最后一路编解码释放后延时断电，保留忙时供电和按需恢复。 |
| 0047 | Kkverse404 · [#992](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/992) · 22896abd · 下游改编 | 触控跟随键盘盖，验证旧通知、失去订阅、开盖和唤醒。 |
| 0048 | 本仓 · [温度失读](../docs/idle-and-thermal.md) | 无当前温度时跳过该 CPU 簇的额外加速，保留真实负载需求与热限制。 |
| 0049 | 本仓 · [睡眠计时](../docs/wake-and-relink.md) | 忽略累计睡眠回退，区分充电线程的 CPU 电源请求和充电上限。 |
| 0050 | percyHu1997 · [#938](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/938) · `b87963a0` | Wi-Fi 收发字节统计越过 4 GiB 后仍可计算速率。 |
| 0052 | 本仓 · [UCSI 唤醒恢复](../docs/wake-and-relink.md) | 连接重建时清除旧期限，保留退避间隔直至状态恢复。 |
| 0053 | 本仓 · [蓝牙接收等待](../docs/bluetooth-and-reserve.md) | 空间不足时避免仅因队列仍有数据而立即重试，验证尾字节及恢复读取。 |
| 0054 | cyq1017 · [#1014](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1014) · `d70cbfd5` · 下游适配 | 仅在识别 USB 唤醒后重算弱供电时长，保留遥测重置后的低电量保护。 |
| 0055 | 本仓 · [持笔时的面板模式](../docs/panel-pen.md) | 内屏模式暂时不可读且仍在用笔时，避免提前撤销临时刷新率。 |
| 0056 | John962-65 · [#1026](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1026) · `8d714e2f` | [休眠尾包](../docs/bluetooth-waits.md)保留停止接收前后的两批数据，唤醒后按容量恢复流控。 |
| 0057 | John962-65 · [#1025](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1025) · `0d72b666` | [等待应答](../docs/bluetooth-waits.md)时区分已排队和可以立即发送的命令。 |
| 0058 | lester2pastm · [#1019](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1019) · `b1a3b2b0` · 下游适配 | [串口发送等待](../docs/bluetooth-waits.md)使用水位和完成中断，沿用 0053 整批接收判断。 |
| 0059 | stmtc233 · [#1036](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1036) · `c15f066a` · 下游适配 | [换环写入](../docs/gpu-ring-switch.md)每 32 位独立确认，覆盖低位和高位的丢写与超时。 |
| 0060 | stmtc233 · [#1036](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1036) · `3d099523` · 注释调整 | [Gen8 围栏](../docs/gpu-ring-switch.md)按切换控制寄存器设置起点，验证 GMU 启动序列。 |
| 0061 | cyq1017 · [#1015](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1015) · `071f4bc8` · 下游适配 | [GPU 中断切换](../docs/gpu-irq.md)检查供电和访问围栏，拒绝时保留状态，恢复时按轮询设置重新屏蔽。 |
| 0062 | owmhbry5 · [#1032](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1032) · `4d935c1c` · 下游适配 | [解码缓冲区](../docs/video-planes.md)仅保留五种布局与空间不足的测试。 |
| 0063 | 下游独立实现 | [编码回执](../docs/video-reply.md)与接收端共用绝对期限，保留已收到的回复及更早的固件期限。 |
| 0079 | yzddmr6 · [75c4e56e](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/75c4e56e665d0e38b6e274ccdda2048ddb7b81c5) | 适配备份不匹配提示，保留全部恢复拒绝条件。 |
| 0080 | stmtc233 · [#809](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/809) · `97f4c928` | GPU 故障日志保留中断时的软件环和两项围栏读数。 |
| 0081 | percyHu1997 · [#922](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/922) · `c761a702`，本仓适配 | 安装前可从 Wi-Fi 返回，确认后隔离旧布局，网络检查超时后仍可重试。 |
| 0082 | matytan · [#990](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/990) · `beba1579` | 重启和关机显示忙碌，倒计时只更新文本。 |
| 0083 | percyHu1997 · [#928](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/928) · `e9aecf0b`，本仓适配 | [标准扫描收到成功回包后才改变状态](../docs/bluetooth-scan.md)，等待时后续排队数据不再单独阻止工作线程等待中断。 |
| 0084 | 本仓库 · 延续上游 [0a3206a3](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/0a3206a3) | [USB 设备工作线程取请求时复核状态](../docs/usb-wake.md)，跳过已恢复设备的过期唤醒。保留后续休眠和失败后的恢复。 |
| 0085 | 下游独立实现 | [解码等待期限](../docs/video-deadline.md)分开处理入队、同步回复与原生进度超时，保留固件轮询及错误路径。 |
| 0086 | 本仓参考[上游设计 #1069](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1069) | [快速通道采样](../docs/thermal-feedback.md)复用快速 SET 的域锁，锁外解析反馈键。真机调度竞争未测。 |
| 0087 | stmtc233 · [#1076](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1076) · `e85cbbd1` | [桌面环调度](../docs/gpu-ring-reads.md)仅去除一次未使用的忙闲判断。未引入锁外等待或更改跟踪。 |
| 0088 | stmtc233 · [#1078](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1078) · `1e69cfe2`，本仓改编 | [按提交簇设置存储下限](../docs/storage-boost.md)。Prime 上报与释放互斥，保留温度失读保护。 |
| 0089 | 参考 stmtc233 · [#1088](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1088) · `14150449` | [键盘与媒体报告](../docs/cover-boost.md)在负载全空时仍发送，跳过额外 CPU 和 GPU 加速请求。 |
| 0090 | cyq1017 · [#1087](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1087) · `839d4afa`，本仓改编 | [GPU 计时](../docs/gpu-residency.md)在服务线程切换状态前结算，恢复处理计入零档。 |
| 0091 | jaychoutzj · [#1127](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1127) · `4b2d40da` | [Wi-Fi 日志](../docs/wifi-logging.md)区分常规状态和真实错误，保留首次记录及独立错误额度。 |
| 0092 | jaychoutzj · [#1137](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1137) · `a76ec31f` · 下游适配 | [Wi-Fi 空闲等待](../docs/wifi-wait.md)按事件和剩余期限接收，到期先读队列，异常退出保留服务重启条件。 |
| 0093 | lester2pastm · [#1149](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1149) · `11b4bbf8` | [AWDL 速率编码](../docs/awdl-rates.md)复用现有转换，核对两个频段的对端命令。 |
| 0094 | lester2pastm · [#1153](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1153) · `c45afaec` | [Wi-Fi 关联回执](../docs/wifi-peer.md)检查状态、发送时机与对端，明确拒绝后清理候选。 |
| 0095 | lester2pastm · [#1168](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1168) · `0e1b3be9` | [AWDL 接收重排队列](../docs/awdl-reoq.md)首次提交即预留该对，保留四槽循环。 |
| 0096 | yzddmr6 · [d6c852eb](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/d6c852eb28cb635e5d2bac477246c8e5b548b42f) · 下游适配 | [显示启动供电](../docs/display-mmcx.md)使用共享锁默认等待预算，保留休眠和唤醒上限。 |
| 0097 | 下游 · [#1174](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1174) | [快充探测](../docs/charge-probe.md)区分闪充应答、预留和两种退避时间。保持原端口及温控策略。 |
| 0098 | lester2pastm · [#1181](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1181) · 下游适配 | [温度发布](../docs/thermal-readings.md)独立刷新各域，普通轮次缺少任一 CPU 簇时撤下汇总峰值。 |
| 0099 | cyq1017 · [48da413e](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/48da413e3dddff7bfe8d80118c3dda7db2f0bbd9) · 下游适配 | [传感器停流](../docs/sensor-stop.md)在中枢拒绝停流时保留待清理标志。 |
| 0100 | yzddmr6 · [0ce6e8e9](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/0ce6e8e9109339507550959577b5840d6e092875) · 下游适配 | [空口误醒](../docs/usb-debounce.md)要求已连接、CC 去抖完成和 VBUS 同时有效才确认供电。 |
| 0101 | yzddmr6 · [a2d64448](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/a2d6444822a8b5c88adf31a597f6dda3f78aadcc) · 下游适配 | [充电休眠限制](../docs/charge-hold.md)在充电服务离线时释放原 CPU 断言，保留 USB 电量通知。 |
| 0102 | yzddmr6 · [6bf26fb2](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/6bf26fb2fa319ac6b2ba8455ee24c455028e4bcd) · 下游适配 | [弱供电判定](../docs/charge-current.md)放电超过 50 mA 时中断停充计时，保留重试退避。 |
| 0103 | cyq1017 · [5ca0ded7](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/5ca0ded726a402a8f78321958702d403033ed025) · 下游适配 | [多媒体共享供电](../docs/mm-floors.md)仅在请求成功后提交供电下限。 |
| 0104 | cyq1017 · [7c34fc4d](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/7c34fc4d31b78f6a5b77116eb7c055a50ada9368) · 下游适配 | [UFS 重置](../docs/ufs-reset.md)把查询耗时计入初始化轮询预算。 |
| 0105 | 参考 stmtc233 · [0c09e3ec](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/0c09e3ecaf00af048c906abf70b7f0349d62ca8d) · 下游适配 | [GPU 唤醒上限](../docs/gpu-wake-cap.md)约束首次启动的频率与总线档位，修正显示线程读取上限时的数据竞争。 |
| 0106 | cyq1017 · [939973a5](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/939973a5833143c424f9747c66341e54a1c334b7) · 下游适配 | [GPU 多环帧耗时](../docs/bench-fences.md)恢复交错完成时的可拆分样本，异环同号或区间冲突时只保留原总耗时。 |

[0080–0082 审查与回归](../docs/gpu-and-installer-review.md)记录上游来源、下游修订和验证边界。

## v1.0.1 已吸收的历史补丁

以下编号不再应用。0065 的原厂启动校验由基线和 0027、0028 共同覆盖。

| 原编号 | 来源 | 原回移范围 |
| --- | --- | --- |
| 0043 | percyHu1997 · [#927](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/927) · [5ec801dc](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/5ec801dc4309d73a95984e16c7938a4d06d779b4) | 手写笔断连后撤销使用中信号，让面板服务恢复之前的刷新率选择。 |
| 0051 | percyHu1997 · [#943](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/943) · `49297485` | 键盘重附或蓝牙恢复时旧回调不再中断新扫描。 |
| 0064 | Erenche · [e2f159b0](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/e2f159b0596e0db9ce8c9ccd5bb8715eef48cb99) | 菜单缺项目编号时核对序列号和 GPT，保留 fastboot 检查。 |
| 0065 | percyHu1997 · [dd0e93ef](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/dd0e93ef9f7f5a3494bc76f57800216fff96f646) | 仅回移损坏原厂启动文件的分区前拒绝测试。 |
| 0066 | percyHu1997 · [03964590](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/03964590e4f86a409f03d8f3c8651d9011588b2b) | 安装网络设置保留引号和反斜杠。 |
| 0067 | yzddmr6 · [0b860d3a](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/0b860d3a6c2854904583360677c0b757bf83ca1a) | 按板级配置放置安装器崩溃日志，并更新缓存键。 |
| 0068 | percyHu1997 · [f888addb](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/f888addbfba6d19c95e3e5cd258d4f50576fcb93) | 键盘与媒体键分别记录成功报告。 |
| 0069 | percyHu1997 · [f25702f7](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/f25702f70356b19215bc8a2fced20952822e227b) | 心跳仅恢复触控板状态。 |
| 0070 | percyHu1997 · [45ab691c](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/45ab691c08e4cc53c8fe4cded3d23034cc762865) | 修正 C++20 下 DSC 位深读取。 |
| 0071 | percyHu1997 · [e1ad3544](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/e1ad35443b6234bd78d5ea07d64d05ac82c5ff5e) | 背光返回前归还共享引脚。 |
| 0072 | percyHu1997 · [c45f961a](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/c45f961ad866c21c93f4348ccab730a976075527) | 缩放指针时排除边界外像素。 |
| 0073 | percyHu1997 · [a54ec2d0](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/a54ec2d0c250957e15e0bed96059c15c5976b6dd) | 识别 CTA 118、120 外接显示模式。 |
| 0074 | matytan · [eb92e70e](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/eb92e70ef22b46dfae3e7e89e967851d2fb401f2) | 屏幕键盘同时核对设置与进程。 |
| 0075 | cyq1017 · [4ab9b570](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/4ab9b570ee3666aa2994b3a165ed883e762ee088) | 检查编码选项并保留上游回归。 |
| 0076 | cyq1017 · [56a4c0d8](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/56a4c0d874e2a5ad7a67594bc378680b404b615f) | 首次有效接收后再统计丢失的组帧。 |
| 0077 | tangyang666 · [3cca0ab1](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/3cca0ab1f38a1b5a3b2e67637e377096a3986ff1) | 连同 ABI 和构建检查引入 AirLink 发送池修正。 |
| 0078 | yzddmr6 · [c2646ec6](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/c2646ec61e0bd4241bbcbc1767bb9c9505d0d3b7) | 避免为内部 awdl0 创建额外网络服务。 |

## 维护说明

[v1.0.1 审查和迁移记录](../docs/upstream-1.0.1-review.md)列出与上游重复的变更和保留的低电量策略。

[0042–0045 的审查与回归](../docs/upstream-0042-0045.md)记录每份补丁的适用范围和移除条件。

迁移到 v1.0.0 时移除 0017、0019、0033、0034、0036、0037。上游已包含对应代码和回归，见[v1.0.0 迁移记录](../docs/upstream-1.0.0.md)和[上次升级记录](../docs/upstream-0.17.0.md)。

0012 仅允许全新安装调节容量。中断后修改容量会重新开始安装。自更新检查使用上游渠道，确认切换到新版安装环境可能丢失下游定制。0013 不增加写入目标，系统已替换时仍不回写旧 ESP。持续写入错误可能导致恢复失败。

0004 的判断依据是 `/run/installer-host`。触屏端开始事务时，如果发现电脑在本次启动期间通过 USB 执行过命令，就提示在电脑上查看进度，停用本页重试、关机等操作。标记会保留到本次启动结束，无法说明电脑端当前进度。该补丁不监控事务开始后新接入的电脑。升级时需复核上游的会话判定、错误恢复和界面协议。

目录测试使用模拟下载，完整构建另用运行器本机 HTTP 服务核对真实编译产物和配套归档。[构建脚本](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/tools/installer-build)默认指向上游发布的安装镜像。[镜像校验](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/boot/installer/erhai-self-image)要求内核、初始内存盘和设备树与运行环境匹配。定制补丁会改变初始内存盘，端到端验证需要匹配的安装镜像。以上测试无法判断 [OPD2409 升级后卡开机的报告 #726](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/726) 的原因。

## 修改现有源码

从干净的主仓库和子模块开始，在仓库根目录执行以下命令。已有本地修改时先保存，不要重置子模块。

```sh
git submodule update --init --recursive
scripts/apply-patches
```

脚本把已有补丁应用到子模块的暂存区。此时可直接编辑 `upstream/` 内的源码。用 `git -C upstream diff` 查看这次的新改动。新增文件需先用 `git -C upstream add -N -- 相对路径` 标记。导出前不要暂存这次新改动。

以下示例只导出安装界面的文本改动，文件名请用未占用的下一个编号。检查补丁内容、署名和许可后再提交。

```sh
git -C upstream diff --check
git -C upstream diff -- boot/installer/ui/ui.c > patches/0096-installer-ui.patch
git add patches/0096-installer-ui.patch
git diff --cached --stat
```

主仓库只跟踪补丁和上游提交号。不要把仅存在本机的子模块提交用作公开构建输入。补丁应用后主仓库可能显示子模块有本地改动，这是预期行为。要继续开发下一个补丁，可在子模块中暂存刚刚已导出的对应文件，或使用新的干净检出重新应用整套补丁。

## 云端行为

检查与构建任务分别检出同一版本，按文件名顺序应用相同补丁。任一补丁应用失败时任务停止。更新上游后若有冲突，请在干净检出中重做相关补丁。当前构建目标是安装环境，未编入该环境的驱动和内核修改需要另设对应的构建与测试任务。
