# 0049–0052 休眠计时、无线诊断、键盘扫描和 USB-C 恢复

设计 issue / Design issue: N/A (four independent single-module changes, no public ABI or privilege changes).

## 现象与根因 / Symptom and root cause

- 0049 [ErhaiPower.cpp 第 156–165 行](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/power/ErhaiPower.cpp#L156-L165) 用包含睡眠和不包含睡眠的两次时钟读数估算累计睡眠。读取间隔缩短时，60001 ms 可能变为 60000 ms。无符号相减得到 18446744073709551615 ms。第 971–987 行会误走唤醒路径，丢弃写入确认，刷新设备，若上次唤醒来源为 USB 还可能重新请求保持唤醒。
- 0050 [#938](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/938) 的 WifiDp.h 字节总数每 4 GiB 回绕。Sm8750Wifi.cpp 的 level8Rates 把单向倒退当作重启，跳过双向速率。整圈回绕后即使未倒退也会低估。桌面构建默认关闭周期状态日志。
- 0051 [#943](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/943) 涉及 [#941](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/941)。键盘吸附后第 28 秒分离，第 29 秒再次吸附。第 31 秒的旧回调调用同一个管理器的 [stopScan](https://developer.apple.com/documentation/corebluetooth/cbcentralmanager/stopscan%28%29)，新扫描只剩两秒，可能错过键盘广播。蓝牙恢复也会重启扫描。
- 0052 [原重试规则](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/power/ErhaiPower.cpp#L753-L766) 以超时隔离后的首次检查为起点。唤醒提前重建连接时，旧的全局期限仍在。新状态只重置退避间隔，下一次隔离可能立即重试或等待过久。[#979](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/979) 尚无可验证该路径的重启日志。

## 改动 / Change

- 0049 仅接受比上次确认值至少多 100 ms 的累计睡眠。通过只读布尔值 ChargeCpuAssertion 报告充电线程是否持有 CPU 电源请求，和充电上限 Held 分开。保留充满、温控监督及原有释放条件。
- 0050 收发字节总数、窗口快照、差值和日志均按 64 位处理。帧计数和射频策略保持原样。
- 0051 在主队列按扫描序号核对到期回调。保留原有 31 秒期限及发现匹配键盘时立即停扫并连接的行为。没有改动键盘亮度或配对权限。
- 0052 将重试期限随连接初始化一同清零。退避间隔继续跨尝试保留，收到新鲜状态后才重置。维持 30 秒起步、翻倍至 480 秒及原有隔离、供电能力回退和电流限制。未增加定时器。

[视频调频反例](video-cadence.md#稳定播放后清除旧请求的反例)单独保存在主机测试中。另核对了[无线睡眠策略](video-cadence.md#同步核对的待机路径)和 [USB 主机电源](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/usb/host/Sm8750XhciHost/Sm8750XhciHost.cpp#L10-L13)。USB 主机仅在连接外设的会话中保持运行，缺少从关闭状态唤醒控制器的线缆报告。未强制断电。

## 自审 / Self-review

四个提交分别执行 `pr-check --no-tests`，均为 0 FAIL、0 CHECK。以下为独立源码复核。首轮收窄 0052 的测试声明，补充 0050 的桌面配置条件，区分 0051 的测试设计和云端执行结果。修订未增加运行机制。

| 核对 | 0049 充电监督 | 0050 Wi-Fi | 0051 键盘 | 0052 UCSI |
| --- | --- | --- | --- | --- |
| T1 数值 | 原 100 ms | 字节全程 64 位 | 原 31 秒 | 30 秒倍增至 480 秒 |
| T2 路径 | 先判回退 | 原收发和统计路径 | 序号过滤旧回调 | 原重试路径 |
| T3 行为 | 单线程更新，CPU 请求与 Held 分开 | 两处日志格式与参数一致 | 主队列串行，两处开扫 | 重建清期限，新鲜状态清间隔 |
| T4 测试 | 等值、倒退、99/100 ms、写入确认 | 收发旧版失败两项，新版通过 | 五场景回调对照，执行结果见 CI | 旧模型 26 项失败，新版通过 |
| T5 重叠 | 未见重复 | 与 #938 的 patch-id 一致 | 与 #943 的 patch-id 一致 | 未见重复 |
| T6 声明 | 仅本驱动的电源请求 | 桌面构建默认关闭周期日志 | 无实机配对结论 | 仅验证保留回退开关 |
| 结论 | ACCEPT | ACCEPT | ACCEPT | ACCEPT |

上游 main、dev 均为 4c19514f。核对 163 个开放条目标题。四份补丁可独立撤销。

## 验证 / Validation

本地用 GCC 和 UBSan 跑充电、Wi-Fi 数据路径、UCSI 协议与冷启动模型。0049 覆盖相等、回退、99 和 100 ms、再次唤醒及写入确认。0050 同一组收发跨界断言在旧版失败两项，修复后通过。另提取 level8Rates 的区间逻辑注入合成字节数，单向跨界后双向均报 242 kbit/s，旧版没有输出。180 秒接收 4542000000 字节，修复前后分别为 10979 和 201866 kbit/s。0052 将旧的期限判断提取到对照模型，9367 项中失败 26 项，修复后全部通过。覆盖唤醒后恢复或持续失败、到期前禁止发送、退避上限和重连后保留固件 PDO 回退开关。未运行实际的固件 PDO 读取。0051 的 macOS 对照待云端执行，测试替换设备属性、蓝牙管理器和延时队列，执行实际回调，比较补丁前后的正常到期、分离、重附、蓝牙恢复和匹配连接。云端结果见[草稿 PR 检查](https://github.com/libai2026/my_macos/pull/11/checks)。

未构建完整系统和内核扩展，未刷机。未实测开机、触控、显示与系统睡眠唤醒、无线重连、配对、音频、快充、温度和续航。没有同机 Ubuntu 对照。不能据此推断 OPD2409 省电、降温或带线重启恢复快充。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 参与方案、实现、模型测试、复核和文档。0050 与 0051 的原提交注明 OpenAI Codex GPT-6 协助实现、测试和审查。

## 来源与许可 / Sources and licensing

0049 和 0052 为本仓实现。0050 和 0051 分别回移 percyHu1997 的 b87963a0 和 49297485，保留原署名。四份补丁沿用 BSD-2-Clause-Patent，不含固件。
