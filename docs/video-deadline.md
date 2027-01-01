# 0085 · 区分视频解码线程的等待期限

设计 issue / Design issue: 本地修复解码诊断的误报。未改中断、超时阈值、排队规则、缓冲区生命周期或电源策略。

## 现象与根因 / Symptom and root cause

[解码线程](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/video/vt/Sm8750VideoVTHost.cpp#L627-L664) 选择最早的期限。固件进度、等待接收入队的异步帧、同步帧原始回复和来宾应答各有自己的期限。[等待接口](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/video/vt/Sm8750VideoNative.h#L65-L75) 的返回值 2 代表等待超时，3 代表进入等待前期限已过。选中有限期限时，两者都只表示调用方选中的期限到达。原生期限为 UINT64_MAX 且没有更早期限时，底层仍有 60 秒兜底等待，返回 2 不计入此处的中断超时。

异步发布窗口为四帧，第五帧可暂缓应答。[入队逻辑](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/video/vt/Sm8750VideoVTHost.cpp#L1003-L1013) 为暂缓的回复留 900 ms。[固件提交](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/video/VideoSession.h#L1135) 设置的进度期限可到 5 秒。在没有等待来宾应答、中断数没有变化时，旧代码在区分这两个期限之前就递增 irqMissed 并打印解码进度超时，导致排查卡顿时误判。

## 改动 / Change

保留原有等待和超时判断。入队或同步回复先到期时仍检查一次 HFI 固件消息队列并处理错误。只有选择了有限的原生进度期限且满足原有条件时，才计数并记录日志。期限相同时仍按原生进度处理。该计数不能证明硬件丢中断。

## 验证 / Validation

在应用补丁的副本运行 `tests/video/run-decoder`。测试取出真实等待代码和上游帧队列，模拟时钟、等待返回值及固件轮询。单位为微秒。

| 组合 | 等待期限 | 固件期限 | 提前轮询 | 超时报告 |
| --- | ---: | ---: | ---: | ---: |
| 前 56 份补丁，等待返回 2 | 900000 | 5000000 | 1 | 1，断言失败 |
| 加 0085，等待返回 2 | 900000 | 5000000 | 1 | 0 |
| 加 0085，进入等待前已过期，返回 3 | 900000 | 5000000 | 1 | 0 |

另测同步回复先到期时轮询失败、原生期限先到及相等、等待来宾应答、空闲无期限、中断计数变化、收到通知和停止。没有做平板启动、显示、触控、睡眠、音频、联网、充电或播放对照。安装环境使用预构建驱动。

本地 GCC 14.2.1、ASan 和 UBSan 下通过上游关联的 5 组主机测试及下游等待回放。本机禁用泄漏检测，云端保留原测试选项。video-zerocopy 包含真实解码线程与模拟固件的会话测试，覆盖第五帧待应答时失败、取消和每帧只完成一次。

## 自审 / Self-review

核对上游 v1.0.1、dev `5bea1c18`、README 与 142 条开放 Issue 和 PR 标题。[0063](video-reply.md) 涉及编码器。Pad Mini [#361](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/361) 修改另一个解码实现的会话重开与丢帧应答。这里保留原有应答和取消逻辑。没有证据说明这次误报导致 [#1011](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1011#issuecomment-8179438773) 的 QuickTime 卡顿或 [#1021](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1021) 的黑屏重启。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 协助实现、回放和复核。

## 来源与许可 / Sources and licensing

解码器文件保留原作者、来源和 BSD-2-Clause-Patent 许可。下游回放采用 GPL-2.0-only，运行时从固定版本读取源码，无固件或真机日志。

## 0085 复核结果

独立复核通过。复核中已更正 0063 的文档链接，并补充无有限期限时底层的兜底等待。

| 项目 | 核对结果 |
| --- | --- |
| T1 数值依据 | 沿用原等待接口、时钟、返回码与各期限，未添加超时值。 |
| T2 最小改动 | 复用工作线程已有的期限比较，只移动计数和日志。 |
| T3 失败路径 | 提前到期仍轮询一次，失败仍终止该路径。相等时走原生期限分支。 |
| T4 回归 | 第五帧提前到期误报从一次降为零。覆盖返回 2 和 3、同步失败、相等、空闲、通知和停止。 |
| T5 重叠 | 复核 dev 和开放条目。[上游 #948](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/948) 和 0063 涉及编码器，Pad Mini #361 涉及另一套解码会话。 |
| T6 证据范围 | 本地五组关联测试通过。期限和中断计数分别读取，未作原子快照。未验证真机播放与功耗。 |

## 同轮审查 · 2026-12-29

| 来源 | 对 OPD2409 的判断 |
| --- | --- |
| [Pad Mini #370](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/370) · d99aa280 | SM8845 空闲时每 16 ms 两次请求带宽。SM8750 的 [A830Dcvs](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Dcvs.cpp#L423-L429) 已跳过同档请求。[回放](../tests/gpu/video-cadence.cpp)屏蔽深睡以单测调频，视频和拖动结束后保持清醒 1 秒，无重复 GMU 调频请求，再次拖动有请求。临时去掉同档判断后断言失败。未测其他带宽路径。 |
| [TurnipMetal #36](https://github.com/yzddmr6/TurnipMetal/pull/36) · 8ed778f8 | 提议复用整块缓冲区，等待完成和空闲缓存合计上限 64 MiB。尚未完成全面一致性验证，保留固定依赖。[内存采样](thermal.md#gpu-内存和页面请求)可对照锁页与表面请求，无法直接评价整块缓存。 |
| [Pad Mini #369](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/369) · 8601a3a4 | 提议播放 30 fps 视频时由 120 Hz 降至 60 Hz。上游 #1011 的 OPD2413 用户报告 QuickTime 卡顿、VLC 流畅，可选 90/120/144 Hz。未移植 60 Hz 设置。 |
| [Pad Mini #371](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/371) · abf350f7 | 作者报告关闭双击亮屏后让 Goodix GT9966 休眠，深睡电流由 55.9 降至 31.9 mA。OPD2409 使用与面板共享复位的 NT36536，未移植命令，电流差不能套用。 |
| [Pad Mini #365](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/365) · 88944eb0 | SM8750 的 Dwc3Gadget 已处理 UCSI 拔线后的覆盖状态。内核另读 PMIC 判断 USB 唤醒，[#787 的记录](thermal.md#离线核对每次唤醒)缺相邻读数，无法确认根因。 |

[USB 休眠代码](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/usb/Sm8750Dwc3/UsbSleep.h#L181-L209)关闭分支时钟，保留 RETAIN_FF_ENABLE，由硬件随 CX 进入保持状态。代码不主动设置 SW_COLLAPSE。模型中 gdscsCollapsed 为零，流程返回的 gdscCollapsed 为真只表示已完成这一步，不能证明两个电源域已断电。

后续核对 [#1072 手写笔吸附时瞬时红屏](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1072) 在新版能否复现，以及 [#1069 调频目标和回读时点](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1069) 如何区分过渡状态和持续偏差。
