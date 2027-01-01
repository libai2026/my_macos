# 0055 手写笔使用期间的临时刷新率

设计 issue / Design issue: N/A (one userland callback, no new API or hardware controls).

## 现象与根因 / Symptom and root cause

[上游 #1004](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1004) 在 OPD2409 12 GB 上记录到唤醒后双路扫描约 144 Hz，手指输入继续增长而笔帧没有增长。启动时的 [DPU 调查值](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/display/Sm8750Dpu/Sm8750Dpu.cpp#L868-L885) 119877 mHz 只记录启动测量。它无法证明当时目标是 120 Hz。熄屏和唤醒的扫描日志也只覆盖各自约 200 ms 的窗口。日志中的触控固件重载先失败后成功，未记录当时的显示模式选择和服务调用结果。

[面板服务](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/userland/panel-rate/erhai-panel-rate.c#L86-L129) 由显示重配定时器和触控属性通知共同调用。多步显示重配期间，属性通知可直接进入回调。旧逻辑把“读到显示模式且笔在用”作为一个条件。若先前为笔临时调至 120 Hz，此时枚举失败、只有外屏或内屏模式不可读，服务会撤销临时设置，可能提前恢复用户的 144 Hz 配置。该控制流可以复现，尚无证据证明 #1004 发生了同一事件。

## 改动 / Change

先判断 [触控服务发布的用笔状态](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/board/erhai/touch/Nt36536.cpp#L654-L666)。用笔时只有读到模式才尝试调至 120 Hz。保留原有放笔恢复路径，内屏暂时离线时也会调用一次恢复 API。不改用户的永久偏好、模式表、定时器、DPU 寄存器或触控固件。读不到用笔属性仍按原逻辑处理。若未收到后续通知，无法保证重新选档。

## 验证 / Validation

[回放](../tests/panel-pen.c) 包含实际服务源码，用模拟的显示列表、模式、偏好和用笔状态调用属性通知及定时器回调。三个不可读场景分别检查提前恢复次数，再模拟显示重新上线为 144 Hz，要求持笔时回到 120 Hz，放笔时仅恢复一次。另测原本为 119.877 Hz 和模式设置失败。本地以 GCC、UBSan 和简化的系统接口替身回放，三种场景提前恢复合计从 3 次降到 0 次。macOS 任务配置为修复前后各跑一次，并单独编译未替换系统调用的 arm64e 服务源码。云端结果见[本仓草稿检查](https://github.com/libai2026/my_macos/pull/11/checks)。未启动真实服务，未构建完整系统，未测平板、手写笔、待机功耗或温度。

## 自审 / Self-review

核对 main、dev 的 4c19514f 与 186 个开放条目标题。#927 处理蓝牙断开时清除用笔状态，#964 处理输入时的静止降刷，均未覆盖本次回调。沿用原有 120 Hz、CoreGraphics 临时配置和主运行循环，未增加跨线程状态或改变对象释放。上游修正同一条件后移除本补丁，保留回放。

独立复核结论为 ACCEPT。使用 Python 3.12 执行上游 `pr-check`，1 组主机测试、0 FAIL、0 CHECK。

| 核对项 | 证据与范围 |
| --- | --- |
| T1 数值 | 沿用原有 120 Hz 和模式匹配容差。 |
| T2 路径 | 直接读取已有属性，不增加重试、定时器或回退。 |
| T3 状态 | 主循环串行处理通知和定时器。持笔且无模式时保留临时设置，放笔调用一次恢复 API。 |
| T4 回归 | 枚举失败、仅外屏、模式缺失、119.877 Hz、设置失败。三种缺失场景均覆盖重新上线和重复放笔。 |
| T5 重叠 | 已核对用笔信号、恢复调用、主分支和开发分支，未见同一修复。 |
| T6 结论 | 模拟覆盖调用次数，不能证明真实离线恢复成功，不能确定 #1004 的现场根因。 |

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 参与分析、实现、测试、审查和文档。

## 来源与许可 / Sources and licensing

本仓实现。服务源码沿用 BSD-2-Clause-Patent，下游回放为 GPL-2.0-only。
