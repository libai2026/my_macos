# 0099 · 传感器拒绝停流后保留待清理状态

关联 issue / Related issue: [上游 #1236](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1236)，[48da413e](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/48da413e3dddff7bfe8d80118c3dda7db2f0bbd9)。

设计 issue / Design issue: 不适用。修正单个传感器流的应答处理，复用现有端口清理路径。

## 现象与根因 / Symptom and root cause

睡前传感器中枢若拒绝停流，仍可能发送样本。原实现将本地状态置为关闭，并清除了远端仍需清理的标志。ss_idle 因而可以提前确认休眠，ss_force_off 也会跳过这个端口。亮屏状态的照度波动 [#1184](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1184) 发生在正常采样时，本补丁不处理该问题。

## 改动 / Change

停流失败时继续丢弃迟到样本，保留 dirty。休眠等待结束时只关未清理的端口。清醒时继续遵守原退避，重新请求开启会清除等待时间，但必须先成功停掉旧流。未增加定时器、开关或额外采样。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | Sm8750Sensors.cpp:763,1227–1234 的休眠等待为 800 毫秒，短于 AutoStream.c:8–12 的首次退避 1000 毫秒。未改时限。 |
| T2 | SensorsStream.c:414–452 仅匹配当前事务。拒绝或应答解析失败时传入失败结果，启流处理不变。 |
| T3 | AutoStream.c:43–67,87–117 与 SensorsStream.c:604–630 共用原标志。未改锁、端口所有权、保护令牌和应答顺序。 |
| T4 | 先单独加入上游加速度计测试，旧代码在停流被拒后错误报告空闲。下游补测光感流、提前重开、迟到样本及唤醒恢复。 |
| T5 | 保留原有无应答、错误事件及正常关闭测试，两类传感器共用同一状态机。 |
| T6 | 反复拒绝可能延长睡前等待至原有上限。未验证真实中枢、休眠耗电及唤醒延迟。 |

## 验证 / Validation

运行 sensors-core-host 的模拟中枢用例。光感与加速度计分别拒绝时只关闭对应端口，重新打开光感端口后收到新读数。测试还检查没有重叠请求或重复开启。安装环境不会重编传感器驱动。

## AI 协助 / AI assistance

原作者列明 GPT-6.3 Astra 协助分析、实现、测试和盲审，Gemini 4 Neon 规划复核与验证，Gemini Helium 协助变基、回归和说明。下游由 OpenAI Codex GPT-6 协助适配、补测和文档，独立会话复核方案及代码。

## 来源与许可 / Sources and licensing

cyq1017 的原改动及下游适配沿用 BSD-2-Clause-Patent。升级至包含等效修复的基线后，先回放拒绝与重开场景再移除补丁。
