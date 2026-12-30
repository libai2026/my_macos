# 0098 · CPU 温度缺失时撤下整机 CPU 峰值

关联 issue / Related issue: 适配 lester2pastm 的 [上游 PR #1181](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1181)，截止 [e27f5d86](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/e27f5d86f130fde2a979e7627a8f686e28eab9e3)。[#1148](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1148) 的高温读数没有同期原始采样，不能据此断言是误报。

设计 issue / Design issue: 不适用。沿用原有 IORegistry 属性和 HID 缺值约定，变更限于温度发布及测试。

## 现象与根因 / Symptom and root cause

本分支 0048 已在每轮清空被动温度峰值并在失读时限制额外升频。仍有三个问题。普通轮次直接取两簇最大值，任一簇完全失读就会把另一簇的读数当作全 CPU 峰值。没有频率表时跳过该簇的温度发布。临界分支提前返回时，上一轮的各簇和 GPU 温度属性可能留存。HID 服务每次读取旧属性仍会产生带新时间戳的事件。

## 改动 / Change

使用每轮局部的温度记录。每个域独立发布或删除属性，普通轮次只有两簇均有有效被动读数时才发布 CPU 峰值。临界分支继续先限制 CPU、发布临界压力和阈值、停放 GPU 并请求关机，随后刷新各域读数。临界时的汇总属性仍为保护阈值，不能当作 CPU 实测值。没有调整温控门槛、频率、轮询周期或快速通道锁。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | ThermalEnvelope.h 的 readTsens 保留原来的有效位和连续一致读数判断。带符号 12 位最小值为 -2048，-2049 仅标记缺失。 |
| T2 | Sm8750Thermal.cpp 的 poll 在两个分支独立发布各域。普通峰值要求两簇齐全。临界汇总阈值和保护顺序保持不变。 |
| T3 | Sm8750ThermalHid.h:8–12、Sm8750HidSensor.h:32–45 以缺属性表示无事件。boards/erhai/status-profile.json5:24,31 读取汇总和 GPU 属性。 |
| T4 | thermal-envelope-governor 增加温度缺失、恢复和临界快照测试。保留 0048 的采样回放及 0086 的快速通道配对测试。 |
| T5 | 复用 #1181 的温度记录和主机夹具，按现有分支保留逐簇升频判断。没有新增硬件读数或重试。 |
| T6 | 主机替身验证发布规则，未执行真实 poll、关机、HID 和状态栏。各属性依次更新，不保证跨属性原子快照。 |

## 验证 / Validation

使用 tests/host-tests.toml 中的 thermal-envelope-governor 命令。覆盖两簇分别缺失、全部缺失、恢复、零、负温边界和 GPU 缺失。临界用例先写入阈值，再清空各域，验证阈值保留。负对照仅在临时副本中移除双簇完整性判断，恢复原先的直接取大逻辑，首个单簇样本即在缺属性断言处失败。

## AI 协助 / AI assistance

上游由 GPT-6.3 Astra（ChatGPT Dot）协助调查、实现、主机测试和 PR 说明，GPT-6.2 Astra High 独立审查设计与源码。下游由 OpenAI Codex GPT-6 协助移植、补测和撰写说明，独立会话复核方案及代码。

## 来源与许可 / Sources and licensing

原作者 lester2pastm。三个文件沿用 BSD-2-Clause-Patent。安装环境使用预构建归档，未重编此驱动，未测真机温度或功耗。
