# 0091 · 保留 Wi-Fi 故障日志

关联 issue / Related issue: [上游 PR #1127](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1127)。

设计 issue / Design issue: 不适用。单模块日志调整，无新增接口权限。

## 现象与根因 / Symptom and root cause

作者在三小时的 57,174 行 Sm8750Wifi80211 日志中统计到 48,516 行常规状态的 selector 记录和 3,522 行扫描列表结束记录。[#1148](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1148) 也能看到同类消息。这不能解释该用户的温度读数。

在 [v1.0.1 的 Apple80211 处理函数](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/wifi/Sm8750Wifi/Sm8750Wifi80211.h#L833-L904) 中，每类请求已有首次记录，扫描另计 400 次事件。用户客户端还会把非零返回值逐条写入日志。正常的未关联查询也会占用最先 32 条详细错误记录，后续描述符错误可能没有详情。

## 改动 / Change

对编号小于 16 的 selector，保留每个客户端首次记录。底层请求处理完成后，区分不支持、电源关闭、查询未关联、读取扫描结果到末尾四类状态。重复的常规结果不再消费错误日志额度。扫描结束的附加行参考现有扫描计数。底层 errno、输出、操作权限、扫描通知、连接和轮询策略不变。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | WifiApple80211.h:300–310 定义状态码。Sm8750Wifi80211.h:73、892、1762–1763 已有扫描和错误上限。沿用 32 作为重复异常 selector 的独立上限。 |
| T2 | Sm8750Wifi80211Uc.h 的 externalMethod 是 ucRequest 的唯一调用者。传输失败在分类前返回，设置操作的 2、5 以及非扫描查询的 5 仍按异常处理。 |
| T3 | 首次标记、调用数和日志计数只供统计，使用 relaxed 原子操作。先检查后递增的并发竞争可能让计数超过 32，只有前 32 个序号允许输出。第一次记录按最先到达判定处的请求决定。扫描计数跨上限时，附加行可能少记。 |
| T4 | apple80211_host 和 iouc_host 检查状态分类与重复日志。下游主机对照另检查合成请求、并发首次记录及失败预算。 |
| T5 | 0050 处理流量统计。#1107 调整关联检查间隔，#1131 处理扫描读者，#1137 调整用户态等待。均不随本补丁引入。 |
| T6 | 限额作用于驱动对象，首次记录、重新创建客户端和其他日志仍可输出。未测 OPD2409 日志总量、内核集合、温度或续航。 |

## 验证 / Validation

[并发回放](../tests/power/run-wifi-logs)抽取补丁应用后的分类、预算和首次记录判断。8 个线程对同一模拟客户端的两个 selector 送入 32,000 次常规状态，记录两条首次日志，未消耗错误额度。随后 2 次异常与 8,000 次并发错误只放行 32 条错误摘要和 32 条详情。传输与输出使用桩，未启动 Wi-Fi 服务。

旧逻辑在相同的 32,000 个常规状态下串行输出 32,000 条 selector 摘要，且占满 32 条详情额度。新逻辑的次数只指这两类日志。每种请求的首次记录和扫描日志另计。

在固定 v1.0.1 和已有补丁上回放。原始补丁与回移后的 Git patch-id 相同。方案与代码均已独立复核，pr-check 通过 4 组关联主机测试，0 FAIL、0 CHECK。本地主机关闭泄漏检测。GitHub Actions 检查源码和安装环境，预构建驱动不随源码补丁重编。升级时若上游已包含等效日志处理，先对照状态与并发回放，再移除本补丁。

## AI 协助 / AI assistance

原提交注明 Gemini 4 Neon High 参与。OpenAI Codex (GPT-6) 协助下游复核、回放和说明。

## 来源与许可 / Sources and licensing

原作者 jaychoutzj，提交 [4b2d40da](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/4b2d40da0dd01352d5594a65ab46afdade2b68e2)，六个文件沿用 BSD-2-Clause-Patent。
