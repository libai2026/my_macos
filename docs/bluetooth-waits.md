# 0056–0058 蓝牙休眠与收发等待

设计 issue / Design issue: N/A (three independent changes within the Bluetooth module, no new ABI or permissions).

## 现象与根因 / Symptom and root cause

[上游 #1005](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1005) 报告一小时内出现 167 次蓝牙调度告警，末次背压计数为零。缺少现场调用栈和关闭蓝牙的对照，无法将告警归因于以下路径。三份补丁均基于 v1.0.0，按顺序审查，保留 [0053](bluetooth-and-reserve.md) 的整批接收判断。

| 补丁 | 触发条件 | 改动与边界 |
| --- | --- | --- |
| 0056 · [#1026](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1026) | 下游读不动，32 KiB 接收区已满。休眠前停止串口时，取消接收前后的两次读取都可能留下数据。若串口掉电丢失这些字节，唤醒后 H4 帧就不完整。 | 仅停接收时可用额外 2040 字节。超过正常容量时，唤醒后继续让对端暂停发送，读者释放预留空间后交还硬件流控。没有扩大日常队列或重启控制器。 |
| 0057 · [#1025](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1025) | 扫描或广播地址命令转换还在等控制器应答，排队的下一条主机命令暂时不能取出，却阻止线程等待中断，空闲时每毫秒重查一次。 | 让工作线程与取帧逻辑共用发送资格。准备好的帧和内部后续命令仍可立即发送。等待排空、缓冲区中仍有接收数据或中断未接入时保留原有路径。 |
| 0058 · [#1019](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1019) | 运行时即使串口中断已连接，发送队列满和等待发送完成仍每 5 微秒忙等。 | 接入中断时分别等待发送水位或完成事件。复用原唤醒计数与二次核对，共用原有单帧 1000 ms 绝对期限。启动和未接中断时仍轮询。发送期间保留工作锁，休眠不能截断已开始的帧，异常时仍可能等待至期限。 |

## 改动 / Change

- [Linux 串口](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/tty/serial/qcom_geni_serial.c#L947-L977) 给出取消接收和读取尾字节的顺序。Linux 的停止路径可丢弃，项目需要保留会话。[深度字段](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/include/linux/soc/qcom/geni-se.h#L322-L331) 至多 8 位，每字 4 字节，两次读取上界为 2 × 255 × 4。预留容量只承诺覆盖停止接收时的两次快照。
- [主机命令队列](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/net/bluetooth/hci_core.c#L4232-L4238) 按发送资格取命令，控制器[完成事件](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/net/bluetooth/hci_event.c#L4488-L4500) 使工作重新就绪。本仓资格由 [pullFrame](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/bluetooth/ErhaiBtHciShim.h#L1168-L1180) 的转换阶段决定。
- Linux [发送水位为 2](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/tty/serial/qcom_geni_serial.c#L89)，[水位会锁存](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/tty/serial/qcom_geni_serial.c#L1149-L1163)。等待前清旧水位，保留完成位，退出恢复原中断掩码与水位。中断处理使用独立的锁。期限沿用 [portSend](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/bluetooth/BtBringup.h#L307-L349) 的时基。0058 略去与 0053 重复的容量辅助函数和对应重叠测试，发送等待也调用 portCanPoll。

## 验证 / Validation

- 0056 在满队列时向取消前后分别注入 4、3 字节。两次休眠后验证顺序、流控、空余空间、控制器供电与复位次数。
- 0057 回放扫描和广播地址转换，包括内部命令与最终应答。另用[工作线程回放](../tests/bluetooth/worker.cpp)编译真实工作循环中 pump 返回后的判断，模拟五个等待阶段、待发送数据和排空请求。模拟中断端仅记录是否具备等待条件。
- 0058 回放 CTS 暂停、发送完成、超时、发送中取消、未接入中断、寄存器恢复和唤醒竞争。工作线程回放还把同一份三字节尾包分别放在超出正常容量、正好满、余两字节和余三字节的状态下，比较发送等待与接收判断。
- 本地用 GCC 和 UBSan 做定向模拟。GitHub Actions 的 Linux 任务逐份执行上游主机检查并对组合运行 ASan、UBSan。未编译完整内核或在平板执行，未确认物理中断、流控、蓝牙音频延迟、睡眠电流、温度和续航。现有驱动不支持动态卸载，本批未改变该限制。

## 自审 / Self-review

核对 main、dev 的 4c19514f 和 196 个开放标题。#928 涉及直接扫描状态，未一并引入。上游整合对应修改后逐项移除，复跑组合检查。

独立复核逐份通过。静态检查的主机运行数为零，下表的运行结果来自单独执行的定向测试。

| 复核项 | 0056 | 0057 | 0058 |
| --- | --- | --- | --- |
| T1 数值 | 两次快照共 2040 字节，常规容量仍为 32768 | 未增加定时器 | 水位 2，保留原轮询间隔和单帧期限 |
| T2 路径 | 仅停止接收时使用预留区 | 已备帧、内部命令和排空仍能推进 | 未接中断和启动路径不变 |
| T3 行为 | 消费尾包后恢复 RFR | 取帧与等待条件一致 | 注册等待后再次检查，退出恢复寄存器 |
| T4 反向验证 | 去除预留空间后休眠测试失败 | 恢复旧判定后工作线程回放失败 | 错误恢复水位、空间不足却允许读、强制轮询分别使测试失败 |
| T5 重叠 | 沿用原停止接收顺序 | 未引入 #928 | 去除与 0053 重复的接收逻辑 |
| T6 证据 | 模拟连续休眠，未测物理断电 | 模拟应答，未测唤醒延迟 | 模拟中断，未归因 #1005 |

五组反向验证分别在临时副本执行。全量补丁应用后的工作线程回放在本地通过 UBSan。启用地址检查时，本地 LeakSanitizer 在 ptrace 环境下无法完成退出检查。仓库和云端仍保留原有的 ASan 与 UBSan 配置。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 参与回移、适配、测试、复核和文档。0056 和 0057 原提交署名 OpenAI Codex GPT-6。0058 原提交注明 OpenAI ChatGPT Dot (model version not exposed) 和 GPT-6.2 Astra。

## 来源与许可 / Sources and licensing

John962-65 的 8d714e2f、0d72b666 和 lester2pastm 的 b1a3b2b0，保留原作者及协作署名。0056 沿用原改动，0057 调整上下文，0058 只回移发送相关改动。补丁沿用 BSD-2-Clause-Patent，下游测试为 GPL-2.0-only。未包含固件。
