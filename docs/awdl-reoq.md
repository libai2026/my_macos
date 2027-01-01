# 0095 · AWDL 接收重排队列

关联 issue / Related issue: [上游 #1168](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1168)。本次只修正主机记录的队列位置，不据此认定 [#1136](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1136) 的固件崩溃已解决。

设计 issue / Design issue: 不适用。单个驱动内部记账，现有分配、硬件命令、权限和接口不变。

## 现象与根因 / Symptom and root cause

AWDL 建立对端时要按顺序提交两条重排队列命令，第一条用于 QoS，第二条用于非 QoS。原实现等第二条发出后才把游标移到下一对。如果第一条已提交，而第二条始终没有发送额度，建立过程会超时。下次启动会立即重新初始化上一条命令引用的位置。

WifiAssoc.h:603–619 每条命令分别携带一个流量标识和队列地址。[Linux ath12k 的同类路径](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/net/wireless/ath/ath12k/dp_rx.c#L598-L709)也按流量标识管理队列。

## 改动 / Change

第一条成功提交后即推进游标，第二条使用刚才预留的那一对。第一次提交失败不占槽，第二次重试不再移动游标。保留原有四槽循环、等待上限和清理顺序。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | WifiAwdlBridge.h:58–59 定义每对大小和四个槽。WifiLink.h:1099–1109 定义返回 1 表示发送成功。 |
| T2 | Sm8750Wifi.cpp:5183–5190 在普通无线网络也有待发命令时可保留最后一个发送额度。WifiAwdlBridge.h:791–805、1210–1244 执行分步提交和超时处理。 |
| T3 | Sm8750Wifi.cpp:5326、7310 与 WifiAwdlBridge.h:263–317 在无线电重启时重置。队列缓冲区存在且至少容纳一对时才进入提交步骤。单线程推进，槽号从 0 开始并按容量取余，绕回时第二条取最后一槽。 |
| T4 | 在前 66 份补丁上单加候选测试，第一条发送后游标从末槽回到 0 的断言失败。完整候选通过 awdl_bridge_host。下游另覆盖四个起始槽和高 32 位非零的模拟地址。 |
| T5 | 0093 处理对端速率，0094 解析关联回执。均不移动此游标。 |
| T6 | 四次预留后仍可能复用同一槽。本次未证明硬件已释放旧队列，未改变回收协议，也没有把 AirDrop 速度或发热归因于此。 |

独立复核结论为 ACCEPT，限主机侧记账。稳定 patch-id 与上游一致，pr-check 运行四组关联主机测试，0 FAIL、0 CHECK。

## 验证 / Validation

[下游回放](../tests/wifi/reoq.cpp)从对端映射完成的状态开始，分别模拟第一条前超时、第一条后超时、第二条后启动命令受阻超时和正常完成提交。四个槽共 16 种组合，检查命令数、流量标识、64 位地址和下一槽。上游测试另覆盖部分提交后清理与重启。ASan 和 UBSan 开启，本地关闭泄漏检测。

未做设备启动、触控、真机无线传输、睡眠恢复、音频、充电或温度实测。安装环境不会重编预构建驱动。

## AI 协助 / AI assistance

原提交与说明列出 GPT-6.2 Astra 及 ChatGPT Dot（未提供版本）。OpenAI Codex GPT-6 协助下游复核、主机测试和说明。

## 来源与许可 / Sources and licensing

原作者 lester2pastm，[0e1b3be9](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/0e1b3be9d3a44cc71614c212858d3814f267e209)。两个文件沿用 BSD-2-Clause-Patent。

## 2026-12-31 复核跨频切换

[#1136 新增的 OPD2409 记录](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1136#issuecomment-8225256403)来自 16+512、v1.1.0，在 5 GHz WPA2 网络下记录到 8 次无线固件崩溃，8 次断言一致。一次同会话对照中，AWDL 从 5745 MHz 切至 2437 MHz 后运行了近 4 分钟，反向切回后约 2 秒崩溃。8 次相同断言不代表做过 8 组双向对照。

对照应分别记录切换方向、固件重启原因及切换前后时间。现有主机队列回放无法模拟无线固件，缺乏依据将错误归因于队列位置或链路省电。本轮未调整无线策略。
