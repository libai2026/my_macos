# 0083 · 蓝牙扫描应答与线程等待

设计 issue / Design issue: 回移 [#928](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/928) 并适配本仓 [0057](bluetooth-waits.md)。仅修改 H4 命令处理和对应的模拟测试。未改硬件参数、权限、外部接口或唤醒源。

## 现象与根因 / Symptom and root cause

1. v1.0.1 与原有 54 份补丁在发出标准扫描命令前就修改扫描状态。重放成功开启、控制器拒绝停止、SRS 重新配置，旧代码先发 `0x2041`。按 [#928 引述的 Bluetooth Core 6.0 卷 4 E 部分](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core-60/out/en/host-controller-interface/host-controller-interface-functional-specification.html) §7.8.64，扫描开启时设置扩展扫描参数会被拒绝。正确顺序是先用 `0x2042` 停止扫描。
2. [上游 e9aecf0b](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/e9aecf0b5af2fb13aceb58524926af1626778050) 等待控制器结果，并把第二条扫描留在原缓冲中。后方还有主机数据时，`hasTxWork(true)` 一直报告可以发送，而 `pullFrame()` 无法越过第二条扫描。见 [开发分支取帧逻辑](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/5bea1c18/drivers/soc/bluetooth/ErhaiBtHciShim.h#L1227-L1241) 和 [工作线程](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/5bea1c18/drivers/soc/bluetooth/Sm8750Bluetooth.cpp#L1392-L1407)。在中断可用、没有其他活动或排空请求时，线程会走每毫秒重试的路径。

## 改动 / Change

标准扫描命令成功发出后保存操作码与目标状态，匹配的完成事件成功才更新状态。控制器拒绝时保留原状态。关闭客户端清理未发送的帧，仍接收已发送请求的结果。重置控制器时清除待确认请求。

发送判断和取帧共用 `bufferedScan()`。帧完整后才检查操作码、长度和子命令。只有完整的后续扫描在等待前一条直接扫描的回复时，才额外忽略排在其后的主机数据。保留原有转换等待、已准备好的帧、合成命令、接收、排空和中断未接入时的处理。没有添加定时器、重试或第二个队列。

[工作线程的 pump](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/5bea1c18/drivers/soc/bluetooth/Sm8750Bluetooth.cpp#L1139-L1157) 先处理收到的数据，再调用取帧函数。即使主机队列为空，收到匹配回包后也能在同一轮取出暂存的扫描。若控制器一直不应答，后续扫描及排在它后面的帧仍可能等到控制器复位。未新增超时恢复。

## 验证 / Validation

| 对照 | 事件 | 观察结果 |
| --- | --- | --- |
| 原 54 份补丁 | 拒绝停止后发 SRS 配置 | 首条命令为设置参数 `0x2041`，新断言失败 |
| 原样引入 #928 | 暂存完整扫描，后面还有主机数据 | 取帧无法推进，工作线程的等待断言失败 |
| 适配版 | 原样回放上述两组输入 | 先发停止命令 `0x2042`。无其他活动时，连续 100 次判断均允许等待中断 |

在干净副本应用全部补丁后，从本仓根目录执行 `tests/bluetooth/run-worker`。回放读取真实工作循环中 `pump()` 返回后的分支，模拟中断是否可等。排空请求仍触发原有间隔重试。逐字节输入完成事件后，先发送留存的停止命令，再发后续普通命令。100 次是重复调用判断函数的次数，不能换算为省下的毫秒、电量或唤醒次数。

`drivers/soc/bluetooth/tests/hci_shim.cpp` 覆盖标准、扩展、BCM、SRS 和 MultiCore 五类命令的逐字节输入，无关回包、错误长度和子命令、空队列续发、关闭会话和控制器重置。使用 `tests/host-tests.toml` 的 bluetooth-hci-shim 项。本地 9 组主机测试通过，0 FAIL、0 CHECK。使用 GCC 9、ASan 和 UBSan，本地 C++ 编译采用 `-O0`，HCI 模型采用 C++17，工作线程等要求 C++20 的测试在本机用 C++2a，禁用本地泄漏检测。云端保留原编译标准和检查选项。没有进行真机前后对照或启动、触控、睡眠唤醒、联网、音频和充电回归。安装环境使用预构建驱动，不包含重新编译的蓝牙驱动。

## 自审 / Self-review

核对至上游 dev `5bea1c18`，检索 131 个开放 Issue 和 PR 标题。0057 已处理转换中的扫描和广播地址等待。0083 增加直接扫描的完成判定。没有证据能据此解释 [#660](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/660) 的耳机断连或 [#1005](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1005) 的调度告警。升级至包含 #928 的基线后，仍需保留并重新验证发送判断的差异。

独立复审结论为 ACCEPT。对 §7.8.64 的理解基于上游说明与代码，未独立核对该节全文。

| 复核项 | 结果 |
| --- | --- |
| T1 数值 | 操作码、H4 帧头长度和子命令沿用现有定义。100 次只用于模型测试。 |
| T2 路径 | 半帧、普通命令、合成帧和排空逻辑保持原行为。未增加轮询、开关或超时处理。 |
| T3 行为 | UART 工作线程持锁更新状态。匹配成功才提交。关闭会话保留已发请求，复位清除。 |
| T4 测试 | 旧版误发设置参数，原版回移未通过等待断言。适配后九组测试和组合树工作线程回放通过。 |
| T5 重叠 | 对照 #928 和 0057。将直接扫描和已有转换等待区分处理。 |
| T6 边界 | 回放只验证发包顺序与等待资格。没有实际功耗、温度或耳机断连改善数据。 |

## AI 协助 / AI assistance

上游署名 OpenAI Codex GPT-6。下游适配、回放、复核与记录由 OpenAI Codex (GPT-6) 协助完成。

## 来源与许可 / Sources and licensing

保留 percyHu1997 的提交署名。上游驱动与主机测试沿用 BSD-2-Clause-Patent，本仓工作线程回放沿用 GPL-2.0-only。没有设备数据或固件。

## 同轮 GPU 与深睡审查

以下为 2026-12-29 的公开记录。均未改变 OPD2409 的硬件默认值。

| 来源 | 证据与决定 |
| --- | --- |
| [GPU #1039](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1039) · `519db574` | OPD2413 测试固件在 120 Hz Chrome 滚动的 4 对样本中平均少用 1.35 W。Safari 的 24 对样本未显示同样收益。开启 IFPC 后有 16/802 次换环超过 5 ms，缺关闭时的对照。继续保留原默认值。 |
| [键盘 #1028](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1028#issuecomment-8173490579) 和 [#1029](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1029#issuecomment-8170478920) · `f56dd83d` | 保持键盘供电并改内核唤醒路径。OPD2413 开盖睡眠约 7 小时 14 分钟，报告 0 次误醒、电量从 57% 降至 54%。缺同机关闭此功能的整夜对照，暂缓移植。先用[离线统计](thermal.md#离线核对每次唤醒)区分短睡与长睡。 |
| [触控 #992](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/992) 和 [USB #1050](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1050) | 前者没有在真机合盖时验证取消触控，后者涉及外接 NVMe 启动和 xHCI 保存恢复，独立修订版尚未实机复测。均保留观察。 |
| [息屏播放 #657](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/657#issuecomment-8173301513) | 上游准备在 1.1.0 前复测电池供电、蓝牙键盘和息屏播放。现有记录不能确认 GPU 入睡或蓝牙扫描导致硬掉电。 |
| [TurnipMetal #35](https://github.com/yzddmr6/TurnipMetal/pull/35) | 减少映射时重复遍历页表，未改变空闲回收策略，无平板上的滚动或功耗对照。保持 v1.0.1 依赖锁。 |
| [Pad Mini #359](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/issues/359) | OPD2515 私有构建关机后卡在引导交接，硬件和启动链不同，尚无可移植的修复。 |
