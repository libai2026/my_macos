# 0100 · 过滤空 USB-C 端口的角色切换

关联 issue / Related issue: [上游 #1117](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1117)、[#1187](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1187)，移植 v1.2.0 中的 [0ce6e8e9](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/0ce6e8e9109339507550959577b5840d6e092875)。

设计 issue / Design issue: 不适用。沿用原有端口状态字节、轮询时机与唤醒原因。

## 现象与根因 / Symptom and root cause

[OPD2409 的两组样本](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1117#issuecomment-8212779455)中，最后两次有效读数为 0x41 → 0x01。空口在搜索连接对象时也能短暂报告已连接和向外供电的角色。旧策略将这个序列误认作拔出扩展坞。

## 改动 / Change

入睡基线和后续轮询都要求连接位、CC 去抖完成位与 VBUS 检测位同时成立，再按角色判断方向。仍只在开始受电或停止对外供电时报告 USB 唤醒。保留 v1.0.1 的内核补丁上下文，不引入新版其他休眠改动。下游回放直接编译补丁序列生成的策略，撤下只检查 VBUS 的临时候选。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | [Linux v6.15 高通驱动第 52–59 行](https://github.com/torvalds/linux/blob/v6.15/drivers/usb/typec/tcpm/qcom/qcom_pmic_typec_port.c#L52-L59)定义寄存器 0x0b 和位 0、3、5、6。组合条件来自上游修复。 |
| T2 | 0x21、0x61 缺去抖完成位，0x41 缺电压和去抖确认。0x29 表示充电器，0x69 表示向扩展坞供电。 |
| T3 | 复用 sm8750_pm_wake_usb。初次读取失败仍不启用此唤醒源，中途失读保持原状态。无新轮询、睡眠延迟或硬件写入。 |
| T4 | 上游 kernel-pm-wake-cancel 新增空口序列在旧策略断言失败。修订后该测试与[组合回放](../tests/power/run-idle)均通过。 |
| T5 | 与 0084 的 USB 控制器恢复流程独立。两次空口回放只覆盖公布的基线和末尾读数。 |
| T6 | 如果确认位在实际供电中丢失，扩展坞可能被判为拔出，充电器可能到下次有效读数才被识别。没有测量本分支真机电流或误醒率。 |

## 验证 / Validation

[逐字节回放](../tests/power/usb-wake.c)枚举 65,536 对状态。相对 v1.0.1 有 11,008 对取消唤醒，1,024 对新增唤醒，53,504 对相同。这些是输入组合数。另以真实轮询函数和模拟读数重放 256 组四次采样，164 组开始受电，44 组只停止对外供电，48 组未醒。两组 #1117 记录均从触发变为未触发。充电器接入、扩展坞拔出以及由向外供电转为受电均保留唤醒。由受电转为向外供电不唤醒。

## AI 协助 / AI assistance

原提交列出 Claude Opus 5.6。OpenAI Codex GPT-6 协助移植、测试、撰写说明及独立会话审查。

## 来源与许可 / Sources and licensing

yzddmr6 的内核差异与内核测试保留 APSL-2.0。下游独立回放沿用 GPL-2.0-only。安装环境未重编内核。升级到包含相同修复的基线时移除本补丁，继续保留组合回放。
