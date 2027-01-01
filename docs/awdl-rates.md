# 0093 · AWDL 的 5 GHz 速率编码

关联 issue / Related issue: [上游 PR #1149](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1149) 与 [#1136](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1136)。后者报告切换频段后固件崩溃，原因仍未确定。

设计 issue / Design issue: 不适用。单个 Wi-Fi 模块内部的速率格式转换，接口和权限不变。

## 现象与根因 / Symptom and root cause

在 v1.0.1 的 WifiAwdlBridge.h:1275–1294，建立 AWDL 对端时直接把 802.11 基本速率标记写入固件命令。5 GHz 表中 6、12、24 Mbps 的 OFDM 速率因此被标作 CCK。参照 [Linux ath12k 的转换](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/net/wireless/ath/ath12k/mac.c#L757-L761)和[速率表生成](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/net/wireless/ath/ath12k/mac.c#L2150-L2165)，WMI 的最高位只表示 CCK。

## 改动 / Change

原样回移 #1149。复用 WifiDot11.h 的 dot11RateForFirmware，保持两张速率表的顺序与大小。只改建立对端时生成的命令，不改后续切换频段、设备生命周期、调度或电源策略。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | WifiDot11.h:44–56、79–84 按 500 kb/s 为单位取低七位，仅 CCK 置最高位。未加生产常量。 |
| T2 | WifiAwdlBridge.h:826 调用 sendPeerAssoc。WifiAssoc.h:738 原样复制速率字节，转换只在生成处执行一次。 |
| T3 | 原循环写入 8 个字节，目标容量 16。测试收集命令前检查长度至少 4。无并发、分配或时限变化。 |
| T4 | 在 v1.0.1 与前 64 份补丁上单加上游测试，5745 MHz 命令字节断言失败。完整候选的 awdl_bridge_host 通过。 |
| T5 | WifiSta.h:991 已做转换。#1153 涉及关联回执，0092 处理用户态等待，两者都不生成此处速率。 |
| T6 | 没有验证真机切频、AirDrop 或固件崩溃。不能据此关闭 #1136。 |

独立复核结论为 ACCEPT，限下游源码。原提交与回移版的稳定 patch-id 一致。pr-check 运行四组关联主机测试，0 FAIL、0 CHECK。

## 验证 / Validation

主机检查实际生成的 PEER_ASSOC 命令是否存在及其速率数组。5 GHz 应为 `0c 12 18 24 30 48 60 6c`，2.4 GHz 仍为 `82 84 8b 96 0c 18 30 6c`。使用 ASan、UBSan，本地关闭泄漏检测。未进行系统启动、触控、无线连接、休眠唤醒、音频、充电及功耗实测。安装环境仍使用预构建归档，不重编该驱动。

## AI 协助 / AI assistance

原提交注明 OpenAI ChatGPT Dot (model version not exposed) 与 GPT-6.2 Astra 参与。OpenAI Codex GPT-6 协助下游审查、主机对照和说明。

## 来源与许可 / Sources and licensing

原作者 lester2pastm，提交 [11b4bbf8](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/11b4bbf8bce71cea978fb42e490442a98945d0ee)。保留原提交作者和说明，两份文件沿用 BSD-2-Clause-Patent。
