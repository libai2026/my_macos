# 0080–0082 · GPU 故障记录与安装器导航

设计 issue / Design issue: 三笔独立修订，涉及 GPU 诊断和安装界面。未更改设备权限、分区写入目标或硬件工作参数。

## 现象与根因 / Symptom and root cause

- [#802](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/802) 报告 GPU 页错误。[#809](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/809) 指出，读取中断时的完成和提交编号后，延后处理日志时软件可能已经切换命令环。v1.0.1 的 `A830Smmu.cpp:676–691` 和 `Adreno830Start.cpp:790–804` 没有把当时的环号与两个编号一起记下。两次独立读取只提供现场线索，不能确定故障作业。
- [#909](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/909) 报告未联网检查更新时无法从 Wi-Fi 页返回。另一条路径也有问题。安装开始前就在线，下载中断后点击重试，再返回两次，会从确认页退到账户页和旧布局。原有 `Server.back` 在处理错误后继续使用安装前的历史。只引入 [#922](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/922) 仍能复现。模拟中单纯返回没有新增写盘操作。
- [#990](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/990) 在关机或重启时给出即时反馈。旧倒计时每秒重绘页面，按键触发后仍可能显示倒计时。服务端已有 `stopping` 判重。

## 改动 / Change

1. 0080 原样回移 [97f4c928](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/97f4c928)。GPU 中断入口只取一次软件环号，沿用无锁读取和既有队列。未绑定环、GMU 和轮询不补填编号。日志行长度沿用 `Sm8750Gpu.cpp:144` 的 160 字节，仍只记每次启动的前八条。未改变 IFPC、寄存器写入、映射和恢复策略。
2. 0081 适配 [c761a702](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/c761a702)。确认前能返回，连接中禁用 Wi-Fi 返回。服务端收到安装确认时，在启动工作线程前只保留当前确认页和紧邻的 Wi-Fi 页（若有）。安装中重新发送 Wi-Fi 页会清空旧历史。仅在重试成功显示下一页后清空进度，网络查询超时后再次重试仍要检查网络。界面根据工作线程和保留的历史决定是否提供返回。重复的返回和重试不能再弹出旧账户或布局。原有工作线程拦截、电脑接管、下载清理及再次长按确认继续生效。重启后仍由原有安装状态决定续装。
3. 0082 原样回移 [beba1579](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/beba1579)。手动和自动重启时清空倒计时，按下的按钮立即显示忙碌并失去点击能力。页面重绘时清除控件引用，未增加定时器。

## 自审 / Self-review

核对 2026-12-29 的主线 c19de4b5、开发线 5bea1c18、30 个开放 PR，以及相关 Issue 和已关闭 PR。0059–0061 涉及写入围栏与 IRQ 切换，0004 涉及电脑占用，0012 涉及容量设置，均未覆盖上述问题。升级时可在包含原始提交的基线上去除 0080、0082。0081 仍需验证在线重试与重复返回。

## 验证 / Validation

- GPU 主机模型覆盖中断后切换命令环、未绑定、非 GPU 中断、轮询和最大日志行。执行 `test_a830smmu`，13 个场景通过。Linux 本地 GCC 9 使用 C++2a、ASan 和 UBSan，关闭本地泄漏检测。Actions 使用原始 C++23 测试和组合树编译检查。
- 用模拟分区执行 `python3 tests/installer/test_tablet.py -v Protocol SelfUpdate`，分别检查离线更新、联网重试、换网后继续、旧页面重放与 USB 接管。只引入原版 #922，三项新增断言路径均未通过。初次复审在重试查询网络超时时复现了相同问题，故将历史裁剪提前，并推迟进度清理。复测 33 项通过，包括超时后再次查询网络、在线重试连按返回仍停留在确认页。启动测试仅限临时文件，未访问设备。
- Actions 的模拟界面使用实际 LVGL 前端，核对空网络、连接中、重试、手动与定时重启、关机和电脑占用。安装环境任务验证回读，不会重编预构建 GPU 驱动。未在 OPD2409 实测温度、稳定性或安装。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 协助下游排查、适配、测试和独立复核。上游三笔分别保留 GPT-6、OpenAI Codex GPT-6 和 Gemini 3.1 Pro 的署名。

## 来源与许可 / Sources and licensing

上游 yzddmr6/onepluspad-2pro-macos。0080 的 stmtc233 原始补丁沿用 MIT，0081 的 percyHu1997 和 0082 的 matytan 补丁沿用 BSD-2-Clause-Patent。未引入设备数据或固件。

## 独立复核

首轮要求修订 0081。模拟网络状态查询超时后，原实现再次重试会从错误页返回旧账户和布局。修订只移动已有历史与进度的清理时机，沿用原有网络查询。复审结论为 ACCEPT。

| 检查 | 结论 | 依据 |
| --- | --- | --- |
| T1 数值 | 通过 | 沿用 160 字节日志、8 条上限、300×120 按钮和一秒计时。最多保留确认与前一页 Wi-Fi。 |
| T2 路径 | 通过 | 沿用现有线程、进度和历史。未增加重试次数、计时器或配置。 |
| T3 行为 | 通过 | 网络超时后再次查询。保留换网、长按确认和电脑接管。中断期间两次独立读取围栏。重启清空倒计时。 |
| T4 测试 | 通过 | 13 个 GPU 模型场景、33 项安装协议和自更新、43 项模拟恢复通过。没有重复分区或格式化，错误处理仍可能刷新 ESP 日志。 |
| T5 重叠 | 通过 | [#987](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/987) 和 [#976](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/976) 涉及 Wi-Fi 控件或检查前换网，没有替代在线安装重试的历史隔离。 |
| T6 声明 | 通过 | 三笔静态检查均为 0 FAIL 和 0 CHECK。LVGL 和 ARM64 结果以 Actions 为准，构建时从初始内存盘提取并逐字节比较 `setup_server.py`。 |

本地在固定子模块的独立副本执行 `scripts/apply-patches`，与逐笔提交的 54 份组合结果相同，Git 树为 `500759310794725713fb1647064c57b7a6886eca`。在组合树根目录执行 `python3 tests/installer/test_tablet.py -v Protocol SelfUpdate`。在外层仓库执行 `python3 tests/installer/test_opd2409_restore.py -v`。输入均为模拟数据。

## 其余开发分支变更

[上游 v1.0.1 至 5bea1c18](https://github.com/yzddmr6/onepluspad-2pro-macos/compare/c19de4b5...5bea1c18) 共 25 笔。除上述三笔，余下 22 笔按以下依据处理。

| 提交 | 本轮决定 |
| --- | --- |
| `a06e24a8`、`d9254280`、`ce836015` | 与 0042、0050、0056 的 patch-id 分别相同，跳过重复应用。 |
| `c98454b0`、`140c90ea`、`ff75edc1`、`81330661`、`772fedec` | 0057–0061 已有对应改动，补丁内容不同。保留 UART 等待、IRQ 拒绝时不切换状态及轮询恢复时的遮罩处理。 |
| `e9aecf0b` | [#928](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/928) 直接扫描命令等待回包时可有第二帧留在 txBuf。先核实与 0057 的 hasTxWork 和主机排队是否引起空转。 |
| `8a93513a` | [#944](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/944) 对齐麦克风增益曲线，尚无证据能消除 [#984](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/984) 所报底噪。 |
| `e1520327`、`5285bba3`、`d580cd27` | USB 主机限速移至板级配置和 Music 偏好调整。保持当前板级上限与用户偏好。 |
| `eab7b85c`、`f7690e4c`、`4768de09`、`99331e48`、`80444a0e`、`5bea1c18` | 音量键方向、传感器和配套测试需成组验证。待确认按住转屏与丢失释放事件时的行为。 |
| `208ab480`、`32477923`、`1a4f7b3e` | 文档、检查器报错和依赖测试选择留待下次基线更新。 |

[#1039](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1039) 的围栏前置改动已有对应实现。按 [#1035](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1035) 要求，默认开启帧间断电（IFPC）前仍需同机对比功耗和流畅度。[#1062](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1062) 的地图停顿来自另一机型和版本。本轮不改默认值。

## 兄弟项目

- [Pad Mini v0.5.4](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/releases/tag/v0.5.4) 包含 [#314](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/314)，把背光的 `EDRPotentialHeadroom` 固定为 1×。[#351 修正记录](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/issues/351#issuecomment-8173736414) 来自 v0.5.3，不能证明新版的降温效果。OPD2409 用双 KTZ8868，`drivers/common/include/Sm8750BacklightProperties.h:64–72` 说明亮度由显示交换提交，不强制设置亮度控制。暂不移植该上限。视频 [#349](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/349) 已有[本仓回放](video-power-review.md)，[#354](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/354) 抬高 CPU 下限并限制深睡，缺少目标板收益对照。
- [TurnipMetal](https://github.com/yzddmr6/TurnipMetal/pulls) 的 #27、#28、#30、#32、#34 分别涉及循环对齐、数值上界、分块内存、围栏处复制和跳转整理。上游[计划在 1.1.0 纳入 #28](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1020#issuecomment-8173488516)。v1.0.1 的实测因达到内存阈值而中止，无法得出完成时间。保持当前依赖，先[区分编译、登录和桌面合成负载](thermal.md#远控时的-cpu-占用)。
- [pad4pro-macos](https://github.com/cescqh-cloud/pad4pro-macos) 核对至 `ecde2856`，当时没有开放 PR。现有恢复记录无法外推到 OPD2409 的 16.0.2.400(CN01)。
