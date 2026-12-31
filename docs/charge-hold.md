# 0101 · 充电服务离线时释放 CPU 休眠限制

关联 issue / Related issue: 移植上游 [a2d64448](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/a2d6444822a8b5c88adf31a597f6dda3f78aadcc)。该问题发生在充电服务不可用时，与 USB 唤醒源的判断分开验证。

设计 issue / Design issue: 不适用。修正原工作线程管理的电源断言生命周期。

## 现象与根因 / Symptom and root cause

充电期间，驱动需要让 CPU 保持唤醒以监督温度和充满状态。充电服务离线后，负责撤销该请求的 charge 不会运行。已有请求可能一直保留，USB 唤醒还可能在服务不可用时创建新请求。

## 改动 / Change

服务重置且不可用时调用原有释放函数。USB 唤醒后只有本轮服务可用才请求保持唤醒。v1.0.1 在同一分支调用 usbPowerChanged 来重置电量保留状态，这个通知在两种服务状态下都继续发送。服务可用时仍由原充电决策负责监督。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | ErhaiPower.cpp:642–655 沿用原 CPU 断言类型和开关，不增加时限。 |
| T2 | 工作线程从通道及充电服务状态得到 ready。服务掉线走 reset，只有可用时才进入 pump 和 charge。 |
| T3 | 使用原线程及断言句柄。两处调用均在释放 runtime.lock 后执行。PowerSource.cpp:272–282 保留 USB 通知。 |
| T4 | [回放](../tests/power/charge-hold.cpp)以模拟电源管理服务检查创建、重复请求、释放、服务恢复及 USB 通知。旧版在服务不可用的 USB 唤醒时错误申请断言。 |
| T5 | 0049 发布的 ChargeCpuAssertion 继续跟随原函数更新。0097 的探测和退避字段不变。 |
| T6 | ready 取自等待前，期间若掉线，下一轮观察到离线后才释放。根电源域不可用时原函数仍直接返回。未实测充电、热保护或整机休眠。 |

## 验证 / Validation

运行 `tests/power/run-charge`，编译真实断言函数、重置入口及唤醒分支。测试只模拟服务变化和回调，不运行真实工作线程或 IOKit。安装环境使用预构建驱动。

## AI 协助 / AI assistance

原提交列出 Claude Opus 5.6。OpenAI Codex GPT-6 协助下游适配、测试及说明，独立会话复核方案和代码。

## 来源与许可 / Sources and licensing

yzddmr6 的 ErhaiPower.cpp 沿用 BSD-2-Clause-Patent。升级至等效实现后，核对电源变化通知和断言回放再移除。
