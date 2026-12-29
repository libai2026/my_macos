# 0084 · USB 设备模式重复恢复

设计 issue / Design issue: 延续 [#763 对应的上游修复](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/0a3206a3)。仅在现有工作线程取出唤醒请求时复核状态。没有变更权限、供电策略或硬件时序。

## 现象与根因 / Symptom and root cause

[电源回调](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/usb/Sm8750Dwc3/Sm8750Dwc3.cpp#L2888-L2929)只在设备尚未恢复时排队唤醒。处理休眠请求时最多等待 500 ms。上游已有测试模拟恢复期间收到下一次休眠请求，停在该请求仍待处理的时刻。

1. [USB 工作线程](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/usb/Sm8750Dwc3/Sm8750Dwc3.cpp#L1996-L2068) 取走唤醒请求，解锁执行硬件恢复。此时状态仍是 quiesced。
2. 如果新的休眠请求等待超时，随后唤醒又覆盖了尚未处理的休眠请求，队列里就有第二个唤醒。直接重复通知也能构造同样的状态。
3. 第一次恢复成功后，旧线程继续执行第二次上电与冷启动。[UsbSleep::on](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/usb/Sm8750Dwc3/UsbSleep.h#L47-L62) 对已清醒设备返回 touch=false，线程把刚恢复的设备误判为不可用，重新置为 quiesced。

## 改动 / Change

消费请求时仍在原锁内，已清醒就跳过重复的恢复。请求已取走，线程照常检查可用性并回放暂存写入。首次恢复失败时，仍可由已排队的下一次唤醒触发恢复。尚未被覆盖的休眠请求仍正常断开并确认。不增加重试，不改变接管前的回调、主机借用、硬件检查或唤醒源。

## 验证 / Validation

在干净副本应用补丁后执行 `tests/usb/run-sleep`。抽取真实的 setPowerState、sleepStep 和 UsbSleep，复用上游模拟超时和锁断言。用同步回调在上电时插入请求，硬件操作由计数器代替。首次成功后再消费一次排队的唤醒，结果如下。

| 情形 | 上电次数 | 冷启动次数 | 第二轮线程可用 |
| --- | --- | --- | --- |
| v1.0.1 加前 55 份补丁，恢复期间休眠超时后唤醒 | 2 | 2 | 否，断言失败 |
| 加入 0084，同一输入 | 1 | 1 | 是 |
| 加入 0084，直接重复唤醒 | 1 | 1 | 是 |

另测接管前休眠、无请求、首次时钟未恢复后重试、保留待处理的休眠和随后真正的唤醒。模型不实际等待 500 ms，不证明该时序在真机出现，也不能证明未经设备确认就进入系统休眠后硬件状态完好。未做真机启动、触控、睡眠唤醒、联网、音频和充电回归。安装环境使用预构建驱动。

本地以 GCC 14.2.1 运行 13 组上游主机测试和组合树 USB 回放。ASan 与 UBSan 开启，本机调试环境禁用泄漏检查。原系统 GCC 9 缺少 span，临时 GCC 10 无法编译已有的 DP 测试初始化语法，改用本机独立的 Nix 工具链通过。云端保持原有测试参数。

## 自审 / Self-review

检查上游 dev 至 `5bea1c18` 及 134 个开放的 Issue 和 PR 标题。原修复处理回调入队时的状态，本次处理工作线程取走请求时的状态。上游 [#1050](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1050) 针对主机模式的 xHCI 保存与恢复，未引入该方案。

独立复审结论为 ACCEPT。复核中修正了下方 #36 的预算范围，驱动逻辑没有追加改动。

| 复核项 | 结果 |
| --- | --- |
| T1 数值 | 未新增或修改驱动常数，回调原有 500 ms 等待不变。 |
| T2 路径 | 消费请求时持有原锁，按设备状态决定是否执行恢复。没有新增开关或重试路径。 |
| T3 行为 | 请求、序号和本次状态判断位于同一临界区。可用性由单一线程维护。保留暂存写回、休眠确认和失败后的再次唤醒。 |
| T4 测试 | 旧代码在超时后再次唤醒时重复冷启动，未通过可用性断言。新代码在同一用例与直接重复唤醒时都仅冷启动一次。接管前、空队列、失败重试和保留休眠均通过。 |
| T5 重叠 | 对照 0a3206a3、dev、README 和开放议题。检索 gSleepAsk、kAskOn 和 UsbSleep 未发现第二个同类消费者。与 #1050 范围独立。 |
| T6 声明 | 56 份补丁应用后的源码树与复审树一致。13 组主机测试和工作线程回放通过。未实测硬件恢复、温度和电量。 |

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 协助实现、回放与复审。

## 来源与许可 / Sources and licensing

驱动改动沿用 BSD-2-Clause-Patent。本仓回放为 GPL-2.0-only，测试运行时读取上游模拟调用方，不分发固件或设备日志。

## 同轮功耗与外设复核

2026-12-29 核对以下变更。没有调整 IFPC、充电、电源键和 USB-C 角色切换策略。

| 项目 | 审查决定 |
| --- | --- |
| [GPU #1039](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1039) · `519db574` | OPD2413 的 Chrome 滚动 4 对样本平均减少 1.35 W，Safari 24 对未见一致收益。没有 OPD2409 空闲对照。保留默认值，在 [pad-gpu](thermal.md#播放视频时-gpu-长时间处于高频档) 分列非零档时间和忙时占比。 |
| [息屏音乐 #657](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/657) · [复测计划](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/657#issuecomment-8173301513) | 旧版一加设备，关屏时有防止空闲休眠的音频请求。报告附有 `suspends 0`、上次重置原因未记录、无上次 panic 记录，不能把重启后读取的休眠计数当作上一次启动的证明。[离线复算](thermal.md#息屏播放日志)得到 GPU 进入休眠距末条观测 2159 ms，不能确定故障时间或归因。增加音频播放与恢复主机测试。 |
| [外设 #1047](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1047#issuecomment-8173364427) 和 [#1050](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1050) · `48ce3a40` | 上游支持研究外设休眠，不接受外置 NVMe 启动。原组合在 OPD2413 有唤醒卡死记录，分离后的 U3、CSS/CRS 版本缺真机验证。暂缓引入。新增主机会话、低功耗 UCSI 和端口通知回放，不能验证 xHCI 寄存器保存。 |
| [扩展坞 #1008](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1008) 和 [Pad Mini #328](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/328) | 前者反馈不同 PD 电源直连功率高于经坞连接。后者针对 OPD2515 有源屏的数据角色请求和重复通知，不能证明同一原因。主动切换数据角色可能中断已有设备链路。 |
| [Pad Mini #361](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/361) · `f21daa76` | 修补丢失解码会话时的帧应答和重新打开。此处 [Sm8750VideoVTHost](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/video/vt/Sm8750VideoVTHost.cpp#L295-L308) 在会话锁下检查取消与应答，入队用 `frames.accept`，不共享对方的 queueFrame 实现。可借鉴解锁点插入事件的测试。 |
| [TurnipMetal #36](https://github.com/yzddmr6/TurnipMetal/pull/36) · `8ed778f8` 和 [#37](https://github.com/yzddmr6/TurnipMetal/pull/37) · `cd7ddeff` | #36 复用整块 GPU 内存，等待作业完成和空闲的缓存合计上限为 64 MiB，需等作业完成再复用。完整一致性测试未完成，没有 OPD2409 待机数据。#37 主要适配 A7XX，本机为 Adreno 830。保留依赖锁。 |
