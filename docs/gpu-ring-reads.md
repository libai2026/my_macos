# 0087 · 桌面命令环的重复读取

关联 issue / Related issue: [#1035](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1035) 讨论 IFPC。同系列 [#1076](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1076) 中只有一行进入本分支。

设计 issue / Design issue: 不适用。单模块内部优化，不改 ABI 或权限。

## 现象与根因 / Symptom and root cause

[调度函数 turn](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Rings.cpp#L105-L155) 在已有锁内先读桌面环，再读当前环。每次 busy 都要读取已提交序号及完成标记。[二者都是 acquire 读取](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/gpu/Sm8750Gpu/adreno830/NativeAdrenoRing.h#L134-L135)。若当前环就是桌面环，分支总会返回，只使用第二次结果。应用环遍历从 1 开始且跳过当前环。

## 改动 / Change

仅当当前环为应用环时才做首个 busy(Desktop)。保留 busy(current_)、其余环读取顺序和所有调度判断。look 仍在 turn 之前独立扫描四个完成标记，更新 traced_。没有改动锁、切环和电源状态，也未删减等待或重试。

本轮暂缓两项上游改动。

- 停止跟踪时跳过预扫描会改变重新开启跟踪时的起始序号。[跟踪开关](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/frametrace/FrameTrace.h#L67-L114)与[区间解析](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/userland/bench/FrameTraceAnalyze.h#L206-L242)还需联合回放。
- 桌面写指针丢写后释放锁并等待 140 微秒依赖其他设备的时序，涉及切环、恢复和待唤醒状态。本仓未采用 [#1039](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1039) 的 IFPC 默认开启策略。

## 自审 / Self-review

核对 v1.0.1、dev 9e4321f1、README 和 131 条开放 Issue 与 PR 标题。0059 和 0060 处理切环寄存器写入及围栏范围，不涉及调度读数。pr-check 在 11 组关联主机测试后报告 0 FAIL、0 CHECK。独立复核通过（ACCEPT），仅限实验分支。

| 项目 | 结果与边界 |
| --- | --- |
| T1 数值 | 无新增延迟、常数或阈值。 |
| T2 路径 | 复用当前环编号，未增加开关、等待或状态。 |
| T3 行为 | 保留真正参与决策的读取，无锁序和内存生命周期改动。硬件仍可能在读取间完成任务。 |
| T4 回归 | 旧版未通过桌面环读取序列断言。修订后 2304 组匹配。 |
| T5 重叠 | 仅取 #1076 的短路判断，保留跟踪历史。 |
| T6 声明 | 仅限下游实验分支。未实测并发时序、锁时长、帧率或能耗。 |

## 验证 / Validation

[主机回放](../tests/gpu/run-ring-reads)抽取固定版及修订版的 charge 与 turn，使用同一套 busy 和两种原子读取，分别记录提交和完成序号的读取顺序。模拟固定时钟、四个当前环、16 种忙闲分布、期限与份额边界前后及等值、既有工作和等待标记。2304 组输入中包含等价状态。比较返回环、下次检查时间、等待起点、工作标记、计费时点、累计使用量及公平调度下限。桌面环每次 turn 从五组读取减为四组，应用环保持四组。

模拟以稳定的序号比较决策。未测试真实 GPU 同时推进、完整系统启动及睡眠恢复。整次 look 仍可能在到达 turn 之前返回，不能把局部减少量当成整条路径的提速比例。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 协助移植、测试、文档和复核。

## 来源与许可 / Sources and licensing

从 stmtc233 的 [e85cbbd1](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/e85cbbd1f6bad877768d682d28f72132068102ac) 移植一行，保留原 [MIT](../patches/NativeAdreno-MIT.txt) 许可。下游主机测试采用 GPL-2.0-only，测试时读取上游源码。未改依赖或引入固件。
