# 0053–0054 蓝牙接收与低电量 USB 唤醒

设计 issue / Design issue: N/A (two independent single-module changes without privilege or ABI changes).

## 现象与根因 / Symptom and root cause

- [#1005](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1005) 报告一加平板 2 Pro 的蓝牙线程一小时触发 167 次调度保护。排查发现独立的空转条件。[接收端](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/bluetooth/BtBringup.h#L235-L256) 必须容纳串口接收队列当前的全部字节才开始读取。[工作线程](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/bluetooth/Sm8750Bluetooth.cpp#L1384-L1410) 只看缓冲区有无空位。下游只能部分接收、剩余空位不足且没有其他进展时，工作线程会跳过原有的 1 ms 等待。报告的末次快照中背压计数为零，无法将现场告警归因于此。
- [#1014](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1014) 发现电量降至 2%、弱电源下持续放电已满 30 秒时，原有计时会跨休眠保留。USB 供电发生变化后，协商中的读数仍可能是在线、未充电且电池放电，电池服务会立即再次发出紧急休眠通知。[低电量规则](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/power/PowerValues.h#L103-L144) 依据 powerd 和 AppleSmartBattery 的警告与紧急休眠行为。

## 改动 / Change

- 0053 让立即重试与实际读取共用容量判定。复用 [GENI 的 rxBytes](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/common/geni/GeniSerial.h#L226-L236) 计算末尾不足四字节的部分，保留原来的时钟门控、寄存器读取次数、中断唤醒和发送路径。不对持续正常收发强加延迟。
- 0054 改编 #1014，仅在充电线程识别到 USB 唤醒后重置弱供电计时和相应的电池供电标记。保留上一次已发布状态，下一次有效样本发生转换时立即通知。[内核 USB 唤醒条件](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/kernel/patches/xnu-12377.121.6/local/arm64-wake-from-sleep-when-the-USB-C-port-s-power-changes.patch#L100-L109) 包含供电开始或停止向外供电，不能证明换了充电器。仍为弱源时可能多等待 30 秒。普通唤醒及遥测链路重置保留原有判定，避免反复重置无限期推迟低电量保护。离线且电量不超过 2% 仍立即请求紧急休眠。未改变温控、电流、充电监督和协商协议。

v1.0.1 的 16753227 已在唤醒和遥测失效时清零计时。0054 现在把这个条件收窄到上述 USB 事件。Actions 在应用补丁前先运行原版 power-source，之后再运行下游用例，两组各自验证对应策略。

## 自审 / Self-review

两份补丁分别执行 `pr-check --no-tests`，均为 0 FAIL、0 CHECK。核对 main、dev 的 4c19514f 和 174 个开放条目标题。以下为独立源码复核结果。

| 核对 | 0053 | 0054 |
| --- | --- | --- |
| T1 数值 | GeniSerial.h 第 226–236 行，原 1 ms 等待 | 原有 2%、10%、30 秒 |
| T2 路径 | 共用整批接收条件，不增加轮询 | 原有 USB 唤醒分支 |
| T3 并发 | fLock 保护，保留时钟门控和中断唤醒 | 单一充电线程，锁外更新，保留已发布状态 |
| T4 回归 | 空队列、部分空间、恰好容纳及尾字节 | 重复失联、即时发布、临界时间、充电及离线 |
| T5 重叠 | #1005 提供排查方向 | 收窄 #1014 的重置范围 |
| T6 声明 | 仅模拟阻塞接收 | 限于识别 USB 唤醒后的样本 |
| 结论 | ACCEPT | ACCEPT |

## 验证 / Validation

GCC 和 UBSan 执行蓝牙初始化、UART 中断、睡眠恢复及 HCI 测试。临时模型在接收队列有 8 字节、缓冲区仅余 4 字节时，重复 1000 次实际 portPoll，无字节被取走。旧条件每次都要求立即重试，新条件为零次。空间恢复后原字节完整交付。未模拟真实调度器和持续收发下的公平性。

电源、充电和控制模型通过。把唤醒通知替换为空操作，旧模型在 USB 变化后的首次读数断言失败。换成 #1014 原有重置策略，普通遥测失联后的紧急状态断言失败。修订后检查连续三次失联、100 ms 内发布状态变化、29999 和 30000 ms 分界、恢复充电以及离线紧急通知。

工作线程可能在识别唤醒之前处理已排队的回复，累计睡眠增量小于 100 ms 也不会触发此路径。测试直接调用电源服务，未模拟完整工作线程。未构建完整系统或内核扩展，未刷机，未实测外设、充电、温度、功耗或续航，未验证带线重启。云端结果见[草稿 PR 检查](https://github.com/libai2026/my_macos/pull/11/checks)。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 参与实现、适配、测试、审查与文档。原始 #1014 提交注明 Gemini 4 Neon 和 Gemini Helium 协助定位、实现与审查。

## 来源与许可 / Sources and licensing

0053 为本仓实现。0054 改编 cyq1017 的 d70cbfd585617ae0a476792c4fb104acc44553f7，保留原作者及协作署名。两份均沿用 BSD-2-Clause-Patent，不含固件。
