# 视频硬解码遇到重试时的负载计数

设计 issue / Design issue: N/A (single video module, no ABI or security boundary change).

## 现象与根因 / Symptom and root cause

上游 v1.0.0 的 [VideoToolbox 工作线程](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/vt/Sm8750VideoVTHost.cpp#L574-L607) 在返回 1 时保留输入，等待下次提交。[原提交入口](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/Sm8750Video.cpp#L1189-L1212) 每次尝试都先计数。[解码会话](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/VideoSession.h#L1099-L1121) 随后才检查两个输入槽和八个待完成帧额度。重复尝试会影响跨秒时的输入速率，也可能让较大的输入提前改变最大字节数。需求虚高会影响共享视频处理器（VPU）选档和新会话准入。

Linux SM8750 的 [iris_vb2.c](https://github.com/yzddmr6/linux-sm8750/blob/500df175a7f9e6bc1a9c328590ca5150f84f9ff0/drivers/media/platform/qcom/iris/iris_vb2.c#L332-L337) 先把缓冲区放入队列。[iris_vdec.c](https://github.com/yzddmr6/linux-sm8750/blob/500df175a7f9e6bc1a9c328590ca5150f84f9ff0/drivers/media/platform/qcom/iris/iris_vdec.c#L427-L466) 在流式输入时计数，调整功耗后提交给固件。[iris_power.c](https://github.com/yzddmr6/linux-sm8750/blob/500df175a7f9e6bc1a9c328590ca5150f84f9ff0/drivers/media/platform/qcom/iris/iris_power.c#L78-L119) 汇总各会话的频率需求。

## 改动 / Change

0040 将计数移到解码器接纳输入之后。首包经过 nativeInput 校验，后续包取得输入槽、帧额度且缓冲区状态正确后才计入。两条路径都在交给固件前更新需求，仍只在周期需求变化时重新选档。失败退出路径不回滚已接纳的输入。编码器使用配置帧率，无此重试计数。

## 自审 / Self-review

| 核对 | 结论 |
| --- | --- |
| T1 数值 | 保留 VideoLoad.h 的一秒窗口和 30 至 480 的边界。VideoStreamState.h 定义两个输入槽、八个额度。模拟的次数和字节数仅为覆盖选档边界。 |
| T2 路径 | 不可用时仍返回 1。保持原来的固件发送、超时、清理和电压时钟顺序。没有新开关或重试。 |
| T3 并发 | 继续持有 CoreHold。按引用使用原会话 demand，读取同一时钟，未改变锁序、DMA 或对象生命周期。 |
| T4 回归 | 测试输入归还、帧额度归还、窗口边界、较大输入、空指针、恢复和发包前调档。调回原计数位置会触发失败。 |
| T5 重叠 | 2026-12-28 上游 main、dev 均为 4c19514f。查阅 143 个开放条目标题，含 50 个 PR，未见相同改动。#948 涉及编码器退出。 |
| T6 范围 | 只修正未获接纳的尝试。保留既有的最大样本记忆和窗口计数算法。未改 Adreno GPU 调频或显示刷新。 |

独立复审核对上述六项后给出 ACCEPT。补丁的本地静态检查为 0 FAIL、0 CHECK，依赖测试另由 GitHub 运行。

## 验证 / Validation

本地 GCC 9、C++17、UBSan 运行 stream_host、session_host 和 load_host。对照使用驱动的 HFI 消息处理和模拟固件，给小尺寸测试帧设置 3840×2160 的负载参数。带重试的两组均在统计窗口边界发生最后一次拒绝。旧逻辑把边界上的尝试计入本窗口，成功提交又进入下一窗口。下表为会话预算模型的结果，频率列取第二路加入之前的目标档位。

| 有效输入 | 被拒次数 | 旧计数 → 新计数 | 旧档 → 新档（MHz） | 第二路预算 | 旧准入 → 新准入 |
| ---: | ---: | ---: | ---: | --- | --- |
| 60 | 0 | 60 → 60 | 240 → 240 | 8K45 | 允许 → 允许 |
| 60 | 2 | 61 → 60 | 338 → 240 | 8K45 | 拒绝 → 允许 |
| 120 | 0 | 120 → 120 | 240 → 240 | 8K30 | 允许 → 允许 |
| 120 | 8 | 127 → 120 | 338 → 240 | 8K30 | 拒绝 → 允许 |

60 次组用 950000 字节的模拟输入使码流需求接近选档边界，120 次组由画面处理需求决定档位。第二路为预算检查，没有实际解码第二路视频。

在临时主机测试中分别提取原版和修改后的 sm8750_video_native_submit 函数体，用模拟会话和时钟对照，得到表中结果。补丁内的常规测试直接调用会话方法，另核对输入槽全部空闲但八个额度已用完的情形。恢复旧计数位置后，两组重试均选到 338 MHz 并错误拒绝第二路，额度测试也失败。没有重试的对照组不变。

GitHub Actions 按上游依赖运行视频主机测试。未构建完整内核驱动，未在平板或 Ubuntu 实测解码、画面、睡眠、充电、温度或功耗。模拟结果不能说明特定播放器走了硬解路径、重试发生频率或能节约多少电量。上游若已按接纳结果计数，在移除本补丁的基线上复测两种阻塞情形，再撤下独立检查。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 用于方案、实现、模型测试、独立审查和说明。

## 来源与许可 / Sources and licensing

本仓独立修改，沿用 BSD-2-Clause-Patent。Linux 代码仅用于行为核对。
