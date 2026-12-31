# 0104 · UFS 重置时把设备查询计入初始化轮询时间

关联 issue / Related issue: [上游 PR #1235](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1235) 的 [7c34fc4d](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/7c34fc4d31b78f6a5b77116eb7c055a50ada9368)，复核时仍开放。

设计 issue / Design issue: 不适用。单模块修正超时计量，沿用既有端口、命令和重试次数。

## 现象与根因 / Symptom and root cause

重置时，驱动设置 fDeviceInit 标志后轮询清零。原实现只计算请求休眠的次数。假设每次查询耗时 18 ms，标志一直未清，单轮会读 1501 次并休眠 1500 次，合计 28.518 秒。此时恢复过程仍持有锁，最多尝试五轮。以上是模型推算，正常启动和普通读写没有这项轮询。

## 改动 / Change

在 SET 成功后读取单调时钟，计入后续每次 READ 和休眠耗时。标志仍置位且预算耗尽时终止本轮。休眠返回时再查一次时间，避免迟醒后多发命令。沿用原有 1 ms 休眠，包括余量不足 1 ms 时，避免密集查询。

相对 #1235 有两处取舍。内核和测试使用同一套判断，经端口取时。参照 [Linux ufshcd_complete_dev_init](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/ufs/core/ufshcd.c#L5096-L5120)，若已发出的查询返回清零，即使返回时超过窗口也接受结果，避免不必要的再次重置。保留本分支的查询失败诊断。

## 自审 / Self-review

独立方案审查 PROCEED，代码审查 ACCEPT。pr-check 运行 9 组主机测试，0 FAIL、0 CHECK。

| 项目 | 核对结果 |
| --- | --- |
| T1 | Linux ufshcd.c:104,5111–5120 和 UfsReset.h:25 给出 1500 ms。1 ms 来自原轮询。RootCommands.h:415–441 仍将单次命令的超时设为 200000 µs。 |
| T2 | NativeUfs.cpp:677–709,742–749 的 XnuResetPort 复用 424–429 的 hostMicros。启动处只取快照。测试端口用模拟时钟走同一模板。 |
| T3 | UfsReset.h:134–146 在已有恢复流程中用无符号微秒差值计时。没有新锁、分配或定时器。保留停止标志、错误阶段和外层重试。 |
| T4 | 在 75 份补丁上只加测试，旧实现会在睡眠刚好耗尽预算后多读并误报成功。修订覆盖恰好到期、跨界清零、延迟唤醒、短余量、拒绝和时钟回绕。 |
| T5 | 核对 README、架构、板级配置、公共驱动及相关 PR。只有此处轮询 fDeviceInit。[0088](storage-boost.md) 和 #1178 涉及存储提频与空闲策略。本次未改调频。 |
| T6 | 1500 ms 约束轮询是否继续。在途命令、线程调度和外层重试都可能延长返回时间。未测真实磁盘故障、耗电或温度。 |

## 验证 / Validation

在主机上用 ASan 和 UBSan 运行 ufs-reset。每次读耗时 18 ms 时，第 79 次读结束正好 1500 ms。此时仍置位就失败，已清零就继续恢复。每次多耗时 1 µs 时，允许最后一次读在 1500079 µs 返回清零。未重编或运行完整驱动，安装环境采用预构建归档。

## AI 协助 / AI assistance

原作者列明 GPT-6.3 Astra 协助排查、实现、测试和审查，Gemini 4 Neon 协助规划与复核，Gemini Helium 协助变基、回归及说明。下游由 OpenAI Codex GPT-6 协助适配、测试、文档和独立会话审查。

## 来源与许可 / Sources and licensing

cyq1017 的改动与下游适配沿用 BSD-2-Clause-Patent。Linux 仅用于核对语义。更新基线时对照 #1235 最终实现复查到期边界。
