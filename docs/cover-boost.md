# 0089 · 空键盘报告不延长提频

关联 issue / Related issue: [上游 PR #1088](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1088)。

设计 issue / Design issue: 不适用。单模块内部判断，不改接口。

## 现象与根因 / Symptom and root cause

[键盘盖的 deliverKey](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/board/erhai/keyboard/ErhaiKeyboard.cpp#L549-L565) 原本在每次发送前请求 CPU 和 GPU 加速。首次同步空状态、松开最后一个键和重发失败的释放报告均会触发。相邻触控板路径已按是否有接触判断。

## 改动 / Change

[KeyState::reports 和 KeyDelivery::publish](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/board/erhai/keyboard/KeyState.h#L72-L96) 分别生成和缓存键盘及媒体报告。跳过首字节的报告编号，余下任一字节非零即调用两种加速一次。修饰键、Fn、媒体键高字节和部分松键仍有非空负载。两个报告分别判定。空报告继续发送，失败仍保留上一份成功快照。非空报告在分配失败时仍可能触发加速。

## 自审 / Self-review

独立复核通过（ACCEPT），仅限实验分支。pr-check 运行 7 组关联主机测试，0 FAIL、0 CHECK。本地主机禁用泄漏检测。

核对 v1.0.1、dev 8ed68e31、README 和 127 条开放标题。本基线没有新版的显示输入调用。只移植判断，未引入额外模板。检查了有线、蓝牙、测试注入和释放路径。

| 项目 | 结果与边界 |
| --- | --- |
| T1 数值 | 仅略过首字节。报告 5 和 6 的长度由原生成器确定。 |
| T2 路径 | 加速条件只检查本份报告。 |
| T3 行为 | 保留原分配、发送、释放及成功快照，未改变锁或所有权。 |
| T4 回归 | 原版首次空报告触发加速，断言失败。修订后通过。 |
| T5 重叠 | 触控板已有 occupied 判断。0047 处理合盖时的触屏状态，未改此处的加速判断。 |
| T6 声明 | 仅验证请求调用。未测松键时的界面响应、能耗或温度。 |

## 验证 / Validation

[主机回放](../tests/keyboard/run-boost)使用真实 deliverKey 和 KeyDelivery，模拟报告分配及 HID 接收。覆盖 12 个负载字节位置、重复空状态、部分释放、媒体释放失败与重发、分配失败和重试。ASan 与 UBSan 下通过。未构建完整驱动或在平板验证。

## AI 协助 / AI assistance

上游设计及实现署名 Gemini Neon、GPT-6.3-Astra。下游代码、回放、文档和复核由 OpenAI Codex (GPT-6) 协助。

## 来源与许可 / Sources and licensing

参考 stmtc233 的 [14150449](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/141504493513b8763f3ad4bd253d0efb8b8217da)，在 v1.0.1 的原发送函数内实现。源文件和下游回放沿用 GPL-2.0-only。
