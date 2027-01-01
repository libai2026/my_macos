# 0102 · 弱供电时避免反复切换充电开关

关联 issue / Related issue: [上游 6bf26fb2](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/6bf26fb2fa319ac6b2ba8455ee24c455028e4bcd) 及扩展坞报告 [#1008](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1008)、[#1112](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1112)。

设计 issue / Design issue: 不适用。修正既有停充判定对有符号电流的处理。

## 现象与根因 / Symptom and root cause

电脑或扩展坞供电不足时，电池会补足负载。驱动用负电流表示放电。原判定只排除了高于 50 mA 的正向充电，将持续放电也计入停充等待，可能在 60 秒后关闭再开启充电。上游记录了部分扩展坞在放电时约 65 秒后失去充电，另一组在切回电池时记录到 +1775 mA。现有证据不能把扩展坞断连归因于开关动作。

## 改动 / Change

电流低于 −50 mA 时清除本次连续等待，保留此前的重试退避。回到零电流附近后重新计时。原有温度、电压、充电上限和最长时限判断在前，保持不变。没有修改快充识别、协议协商或输入电流上限。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | ErhaiPower.cpp:515–519 将固件放电为正的读数转为充电为正的毫安数。ChargeCell.h:226–257 沿用原 50 mA、60 秒和最大四次移位，负边界来自上游修复。 |
| T2 | −50 到 +50 mA 含端点仍计时。高于上限沿用原逻辑重置退避，低于下限仅中断连续等待。 |
| T3 | ChargeModel.h:230,935 通过 stallOff 将停充决策转成充电开关请求。没有新增写入、重试器或并发状态。 |
| T4 | 仅加入上游模拟后，旧版在 −740 mA 场景的无关闭请求、零次重启联合断言失败。修订后连续 300 秒未重启，归零后仍能恢复停充处理并保留退避。新增 ±50 与 ±51 mA 以及一次放电打断连续计时的用例。 |
| T5 | 核对 README.en.md:104、#1008、#1112 和 #1218、#1220。仅修改唯一的 stalled 判定路径，后两项涉及闪充重识别，未引入。保留原零电流、过压、温度和保持测试。 |
| T6 | 若供电持续弱于负载，真正停充也可能要到负载下降后才被识别。没有验证外设方向切换、实测电流、温度或续航。 |

## 验证 / Validation

执行 tests/host-tests.toml 的 power-charge 用例，模拟真实充电决策和写入应答。只在测试中改变读数，未操作设备。安装环境未重编此驱动。

## AI 协助 / AI assistance

原提交列出 Claude Opus 5.6。OpenAI Codex GPT-6 协助适配、补充边界测试、文档及独立会话审查。

## 来源与许可 / Sources and licensing

yzddmr6 的 ChargeCell.h 保留 GPL-2.0-only，tests/charge.cpp 沿用 BSD-2-Clause-Patent。升级到已包含该判断的基线时，先验证正负边界再移除重复实现。
