# 视频硬解码的输入峰值与选档

设计 issue / Design issue: N/A (single video module, no ABI or security boundary change).

## 现象与根因 / Symptom and root cause

[0040](video-input-demand.md) 已排除无空位时的重复计数，但 [VideoLoad.h](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/VideoLoad.h#L24-L60) 的 maxInput 只增不减。固件归还大包后，持续播放小包仍会按历史最高字节数估算码流处理需求。在每秒 60 个输入、stage 2 的模拟条件下，1,000,000 字节对应 252 MHz，一路 4K 画面处理只需约 113.5 MHz。前者会使视频处理器（VPU）的目标从最低的 240 提升到 338 MHz。

Linux SM8750 的 [iris_vb2.c](https://github.com/yzddmr6/linux-sm8750/blob/500df175a7f9e6bc1a9c328590ca5150f84f9ff0/drivers/media/platform/qcom/iris/iris_vb2.c#L332-L337) 先入队，[iris_vdec.c](https://github.com/yzddmr6/linux-sm8750/blob/500df175a7f9e6bc1a9c328590ca5150f84f9ff0/drivers/media/platform/qcom/iris/iris_vdec.c#L427-L466) 再调频。[iris_power.c](https://github.com/yzddmr6/linux-sm8750/blob/500df175a7f9e6bc1a9c328590ca5150f84f9ff0/drivers/media/platform/qcom/iris/iris_power.c#L100-L119) 每次从零开始，取当前源队列中最大的数据量。[iris_buffer.c](https://github.com/yzddmr6/linux-sm8750/blob/500df175a7f9e6bc1a9c328590ca5150f84f9ff0/drivers/media/platform/qcom/iris/iris_buffer.c#L904-L956) 按索引移除已完成的缓冲区。

## 改动 / Change

[0041](../patches/0041-video-queued-peak.patch) 在每个解码会话中按输入槽记录有效字节数。接纳新输入时，取这次输入和固件仍占用的输入中的最大值。画面可以先输出，只有相应输入槽的归还消息（EBD）才能解除占用。首包记入槽 0，此时尚未登记占用，所以计算时直接包含本次大小。后续包使用已经验证的空槽。沿用原有的负载计算、帧率窗口和多路汇总逻辑。

## 自审 / Self-review

| 核对 | 结论 |
| --- | --- |
| T1 数值 | 槽数来自 VideoStreamState.h 的 stream::Inputs。沿用 VideoHw.h 档位及 VideoLoad.h 公式。测试的包长与间隔只用于跨越选档边界。 |
| T2 路径 | 只在原有两处接纳输入时更新，周期需求变化时才请求重新选档。拒绝、归还和输出均不主动调档。未加开关、计时器或轮询。 |
| T3 并发 | 沿用 CoreHold 和 ledger.inputOwned，两个 32 位长度随会话存放。未改变锁、DMA、固件收发和供电顺序。 |
| T4 回归 | 覆盖大首包、输出早于 EBD、两槽占满、乱序归还、槽复用、排空恢复和共享预算。恢复历史峰值或忽略另一占用槽都会触发失败。 |
| T5 重叠 | 2026-12-28 上游 main、dev 均为 4c19514f。查阅 145 个开放条目标题，含 50 个 PR，未见相同改动。#948 涉及编码器退出。 |
| T6 范围 | 仅调整解码输入的字节数估算。编码器使用 geom.raw。没有调整 GPU、待机、时钟上下限或电压。 |

独立方案审查通过。对完整评审材料的独立复核结论为 **ACCEPT**。本地 pr-check 静态检查为 0 FAIL、0 CHECK。主机套件的运行结果见[本仓草稿 PR 的检查记录](https://github.com/libai2026/my_macos/pull/11/checks)。

## 验证 / Validation

本地 GCC 9、C++17、UBSan 运行 stream_host、load_host 和 session_host。另在临时主机测试中分别提取应用到 0040、0041 时的 sm8750_video_native_submit 函数体，接入模拟时钟、会话和固件。用小尺寸测试帧搭配 3840×2160 的预算，先提交 60 个 286 字节的小包建立每秒 60 个输入的窗口，再统计 60 次提交。各组均模拟完成 120 次输入和输出，每包归还后再提交下一包。大包为 1,000,000 字节，从统计段第一包开始按表中间隔出现。

| 后 60 包 | 目标高于 240 MHz 的次数，0040 → 0041 | 从 240 MHz 开始的目标变化次数，0040 → 0041 |
| --- | ---: | ---: |
| 全小包 | 0 → 0 | 0 → 0 |
| 仅第一包大 | 60 → 1 | 1 → 2 |
| 每 15 包一个大包 | 60 → 4 | 1 → 8 |
| 大小交替 | 60 → 30 | 1 → 60 |
| 全大包 | 60 → 60 | 1 → 1 |

补丁内的常规测试直接调用会话方法，核对单路 240/338 MHz 和另加一路 4K60 预算时的 240/420 MHz。恢复旧版 VideoLoad.h 后，单个大包会影响后续全部 59 个小包。仅看本次包长时，在另一槽仍占用大包的情况下会过早降低需求。两种错误实现都被测试检出。

这些次数只表示目标选择，无法换算为驻留时长或节电比例。大小交替会增加调频开销。[VideoPower.h](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/VideoPower.h#L239-L299) 的实际切档可能涉及供电调整、锁相环锁定和稳定等待。后续需要对照目标变化、实际驻留、掉帧和整机功耗。最后一包归还后若无新输入，本改动不会主动降档。

GitHub Actions 按上游依赖检查补丁。未构建完整内核驱动，未在平板或 Ubuntu 实测播放、温度、功耗、开机、触控、休眠唤醒、无线网络、音频或充电。上游若已按当前输入队列计算，移除补丁后需复测乱序归还与上述五组负载，再撤下独立检查。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 用于方案、实现、模型测试、独立审查和说明。

## 来源与许可 / Sources and licensing

本仓独立修改，沿用 BSD-2-Clause-Patent。Linux 代码仅用于行为核对。
