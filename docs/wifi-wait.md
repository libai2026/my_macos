# 0092 · Wi-Fi 空闲等待

关联 issue / Related issue: [上游 PR #1137](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1137)，下游适配。

设计 issue / Design issue: 不适用。只改用户态守护进程的等待与退出，不改权限、认证算法、报文或驱动接口。

## 现象与根因 / Symptom and root cause

[v1.0.1 的 run()](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/userland/wifi-services/sm8750-wifi-supplicant/sm8750-wifi-supplicant.c#L837-L855) 给控制套接字设置一秒接收超时。只有等待四次握手首条消息（M1）时需要检查时间。驱动会主动发送链路变化，连稳和未关联时仍每秒醒来检查没有必要。

#1137 作者在 v1.1.0 平板接电、桌面空闲时用 top 各采五个 5 秒窗口。该进程的空闲唤醒次数中位数从 5（4–5）降至 0（0–0），并完成一次 WPA3 重连。该数据属于作者的版本，无法换算成这台 OPD2409 的温降或续航。

## 改动 / Change

沿用原作者的单调时钟和 poll。无 M1 期限时一直等事件，有期限时按剩余毫秒数等待。可读后用 MSG_DONTWAIT 接收。原实现按墙钟整秒差大于 10 判断，且只在一秒接收超时后检查。现在从 10,000 毫秒起检查空队列，可能比原来更早结束等待。

下游修改了两个边界。

- 计时等待返回后重算剩余时间。到期以零等待检查队列，先处理已就绪的消息，包括新的关联、断开或已授权通知。无消息或读到 EAGAIN 才按当前代号发送一次 reason 15，并清除本次计时。连续有数据可读会推迟处理，仍与原来先收消息的顺序一致。
- 终止事件和数据同时就绪时先读。端口出错或挂断且无数据可读时退出，避免反复立即醒来。时钟失败也经过清理。只有 --once 正常完成返回成功，让已有的 launchd 配置可以重启异常退出的服务。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | sm8750-wifi-supplicant.c:15、845 给出用户态 10 秒目标。WifiUserControl.h:13–61 与 Sm8750Wifi.cpp:7667–7675 的驱动入网期限独立，9.5 秒预算可能先结束。 |
| T2 | Sm8750WifiNet.h:90–115 与 Sm8750Wifi.cpp:4744–4804 定义单客户端和异步消息。run() 是唯一接收循环。关联、刷新和企业网络准备完成时设置时间戳，断开、授权或放弃时清除。 |
| T3 | 单线程，保留消息长度检查、原有状态清理与代号。EINTR 不重置期限。org.erhai.sm8750-wifi-supplicant.plist 的 SuccessfulExit 为 false，未增加重试线程和定时器。 |
| T4 | sae_host 与 --self-test 检查时间计算。下游脚本另回放等待、链路更新及退出。原候选在超时后未检查队列，回放的等待参数断言失败。 |
| T5 | #1107 改驱动轮询，0091 改日志，#1153 改固件关联回执。本次只移除用户态固定接收超时。 |
| T6 | 持续排队可延后超时。模拟时钟跳跃仅检查调度顺序，无法验证真实睡眠时钟和无线电。未测系统启动、触控、音频、充电、休眠恢复、真机重连或功耗。 |

独立复核结论为 ACCEPT，限下游源码。pr-check 运行两组关联主机测试，0 FAIL、0 CHECK。本地主机关闭了泄漏检测。

## 验证 / Validation

在 v1.0.1 及前 63 份补丁上应用 0092，运行 [tests/power/run-wifi-wait](../tests/power/run-wifi-wait)。主机测试抽取实际等待循环、LINK 状态分支和退出路径，使用合成时钟和套接字，跳过配置、认证和其他消息处理。覆盖剩余 1 毫秒、提前返回、到期排队、时钟向前跳跃、重新关联、终止与可读并存、空读及失败清理。未使用真实网络或用户配置。

GitHub Actions 的 macOS 任务单独编译守护进程并运行离线自测。安装环境继续核验预构建归档，不会把这次单独编译的程序装进系统。上游更新后应按队列优先级、退出状态及计时边界核对，再决定是否删除本补丁。

## AI 协助 / AI assistance

原提交注明 Gemini 4 Neon Medium 参与。OpenAI Codex GPT-6 协助下游适配、独立复核、测试和说明。

## 来源与许可 / Sources and licensing

保留 jaychoutzj 的[原始提交出处](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/a76ec31fa2a461142be1f7a56556510139c717f4)和作者信息。三个文件均沿用 BSD-2-Clause-Patent。
