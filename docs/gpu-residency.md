# 0090 · GPU 休眠和恢复前的档位计时

关联 issue / Related issue: [上游 PR #1087](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1087)。

设计 issue / Design issue: 不适用。单模块诊断修正，未改公开接口。

## 现象与根因 / Symptom and root cause

[serviceTick](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Dcvs.cpp#L248-L317) 在电源状态切换后才调用 account。后者根据调用时的状态回填上一个区间，因此休眠前的活跃时间可能记进零档，触摸预唤醒前的休眠时间可能记进活跃档。恢复失败后提前返回还可能使累计时间停止增加。

## 改动 / Change

在服务轮次开始时结算前一段，再执行恢复和电源切换。恢复处理期间的时间通过同一函数计入零档，跳过该段时钟积分。恢复会清除有效样本标志，下次 measure 重建采样基准。保留 0038 的睡眠检查期限和 0039 的频率与总线成对读取。保留 measure、vote、periodic 的结算，同一时刻不重复累加。

**零档包含没有归入活跃档位的时间。** 其中有休眠、故障后不可用的时间，也有执行 [runPending](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Recovery.cpp#L81-L94) 的时间，包括等待锁或等待后发现恢复已完成的情况。该值无法直接当作硬件断电时长。已同步修正驱动头文件和 sysctl 的说明，输出格式不变。提交唤醒、系统挂起等在服务轮次外发生的转换仍无精确时间戳。

## 自审 / Self-review

独立复核通过（ACCEPT），仅限实验分支。pr-check 运行 11 组关联主机测试，0 FAIL、0 CHECK。本地主机禁用泄漏检测。

核对 v1.0.1、dev 8ed68e31、README、127 条开放标题和既有补丁。#1039 和 #1076 涉及切环及供电策略，0087 只减少重复读取。未改变 IFPC、唤醒策略、调频阈值和恢复流程。

| 项目 | 结果与边界 |
| --- | --- |
| T1 数值 | 沿用零档及纳秒计时，无新硬件常数。 |
| T2 路径 | 仅在处理待恢复事件时显式指定该区间不归活跃档。 |
| T3 行为 | 复用服务线程的计时函数，无新锁。跨线程状态变化仍可能影响采样。 |
| T4 回归 | 两个等长周期分别活跃和休眠时，旧实现未通过各 500‰ 的断言。 |
| T5 重叠 | 适配本仓的组合读取和已有休眠回放，保留上游测试。 |
| T6 声明 | 只验证计时，未测硬件驻留、功耗或温度。 |

## 验证 / Validation

gpu-opp-policy 在 ASan 和 UBSan 下通过。模拟两个各一秒的区间，周期占比各 500‰，累计值各一秒。另测触摸唤醒、恢复成功、恢复失败、同一时间戳再次进入和设备不可用后的累计时间。未构建完整驱动或进行真机回归。

## AI 协助 / AI assistance

上游署名 GPT-6.3 Astra、Gemini 4 Neon、Gemini Helium。下游移植、补测、文档及复核由 OpenAI Codex (GPT-6) 协助。

## 来源与许可 / Sources and licensing

cyq1017 的 [839d4afa](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/839d4afa98651c31563a4ea6221952a5d53fe664)。Adreno 计时代码沿用 MIT，Sm8750Gpu.cpp 和 opp-policy.cpp 沿用 BSD-2-Clause-Patent。
