# 0063 · 编码回执与视频处理器空闲

设计 issue / Design issue: 单模块内部计时修正。基于 v1.0.0，不改变协议或硬件策略。

## 现象与根因 / Symptom and root cause

[编码器](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/vt/Sm8750VideoVTEncHost.cpp#L465-L505)在发送格式描述 Efds 或样本 Eemt 之前调用 [Guest::begin](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/VideoStreamState.h#L131-L144)，设置两秒期限。[回执入口](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/vt/Sm8750VideoVTEncHost.cpp#L761-L769)到期拒收。[等待线程](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/vt/Sm8750VideoVTEncHost.cpp#L306-L347)却在发完后再给两秒。队列拥堵时，线程可能一直等到根本无法被接受的回执超时，推迟会话关闭。

## 改动 / Change

复用已发布的截止时间。在同一次持锁期间检查已收到的回复和超时，保留先到达的有效回复。固件期限更早时仍先处理固件事件。删除重复的回执超时常量，不修改重发间隔、分片、错误清理或电源域。

这个期限只限制发送完毕后的回执等待。队列仍有每片各自的发送超时，不能据此保证整个请求两秒内结束。中途强行停止发送可能留下不完整消息。[上游 #948](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/948)涉及撤销、未完成帧和重复回复，仍需独立验证。本次未移植该提案，也未解决其中的重复发帧风险。

## 自审 / Self-review

复核 main 4c19514f、dev 6651504f 和 156 个开放条目。#948 的 07031891 仍保留第二个计时。dev 的 [c3467856](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/c3467856) 已采用与 [0062](video-planes.md) 相同的请求量公式，升级时应去掉重复补丁并以历史基线保留前后对照。

[解码工作线程](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/vt/Sm8750VideoVTHost.cpp#L628-L717)已使用原期限。退出时先取消，归还仍持有的帧，再请求关闭。原生关闭若仍有借出的输出会拒绝释放，固件未确认停止时也可能保留内存。没有缩短这些保护。播放暂停但仍持有会话时不会启动 [0046](idle-and-thermal.md) 的末路计时。没有证据表明编码端的等待导致了 [#1021](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1021) 里的解码切流重启。

独立方案审查提出在同一把锁内核对回执与超时，修订并加入解锁交错测试后通过。终审结论为 ACCEPT。

| 审查项 | 结论 |
| --- | --- |
| T1 数值 | 复用 Guest 的两秒期限，毫秒乘 1000 转为微秒。 |
| T2 路径 | 无新增开关或重试。 |
| T3 行为 | 同锁核对回执、期限和过期状态。保留更早的固件期限。 |
| T4 测试 | 旧实现及锁外判时的变体都触发断言，组合树回放通过。 |
| T5 重叠 | #948 未去掉重复计时，解码端已使用原期限。 |
| T6 声明 | 仅验证回执等待。发送分片和硬件功耗另计。 |

## 验证 / Validation

应用完补丁后运行 [tests/video/run-waits](../tests/video/run-waits)。回放分为两组，各自使用虚拟时钟，不能相加推算节电量。

- [编码回执](../tests/video/encoder-wait.cpp)编入实际编码器，替换时钟、队列可写时刻和固件等待。发送耗时 1500 ms、没有回执时，旧版在 3500 ms 才结束，新版在 2000 ms 结束。Efds、Eemt 均只再等 500 ms。到期不再轮询，提前的固件错误、会话撤销和已接受回复均保留。把时间判断挪到解锁后，注入解锁瞬间到达的有效回复会触发失败。
- [空闲回放](../tests/video/resident.cpp)在上游 Iris 模型上编入原有会话准入、释放、定时回调和系统电源回调。两路会话只在最后一路释放时计时。快速重开使旧回调失效，未获准的会话不会延后计时。固件忙时运行期回调立即重排，系统睡眠未能关电则唤醒后重排。空闲时模拟电源域关闭，系统唤醒保持关闭，下次打开再恢复。模拟中断排空期间出现看门狗事件时走故障处理。模型替代了中断、内核调度和故障重启入口，未运行真实 STOP/CLOSE 事务。
- 本地 GCC 9、UBSan 跑过组合树、编码会话与分片测试。GCC 9 无法编译上游 vt_enc_host.cpp 的一处常量捕获，完整上游主机组以 [Actions](https://github.com/libai2026/my_macos/pull/11/checks) 为准。未构建完整内核，未在设备测试功耗、温度、播放或录制。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 参与实现、独立复核、回放与文档。

## 来源与许可 / Sources and licensing

0063 沿用 BSD-2-Clause-Patent。下游回放为 GPL-2.0-only，编译时使用固定的上游源码与测试模型。
