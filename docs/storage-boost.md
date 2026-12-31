# 0088 · 按提交簇决定 UFS 的 CPU 提频

关联 issue / Related issue: [上游 PR #1078](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1078)。

设计 issue / Design issue: 不适用。两个驱动之间的内部调用，未改变对外接口、权限或分区操作。

## 现象与根因 / Symptom and root cause

原版 [UFS 延迟请求](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/ufs/NativeUfs.cpp#L490-L510)联动一个全局 storageBusy。即使只有 Perf 进入提交路径，[温控调度回调](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/SchedulerCallbacks.inc#L125-L160)和调速器也会同时为 Perf 和 Prime 请求 2400000 和 2438400 kHz 下限，并可能抬高内存带宽请求。

Linux [schedutil](https://github.com/yzddmr6/linux-sm8750/blob/v0.1.0-preview/kernel/sched/cpufreq_schedutil.c#L504-L520)在同一频率策略的 CPU 内汇总需求。这里沿用 #1078 的提交簇判断和原有固定下限。Linux 按等待线程被唤醒的 CPU 逐步调整，两者可能因迁核而不同。

## 改动 / Change

- UFS 中断按 [SPI 265](https://github.com/yzddmr6/linux-sm8750/blob/v0.1.0-preview/arch/arm64/boot/dts/qcom/sm8750.dtsi#L5689-L5692) 路由到[启动核](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/common/irq/Sm8750Irq.h#L12)。Perf 保留加速资格。按 [CPU 拓扑](https://github.com/yzddmr6/linux-sm8750/blob/v0.1.0-preview/arch/arm64/boot/dts/qcom/sm8750.dtsi#L41-L145)和 prepareHardware 使用的 Aff2 判定提交路径入口所在的簇。Prime 首次参与后才加入，直到原有延迟请求释放。输入加速仍面向两簇。
- [RootCommands.h](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/ufs/RootCommands.h#L897-L912) 在准备与下发命令前进入请求路径。因此即使随后下发失败也可能短时提频。沿用全体 CPU 的 44 微秒空闲延迟约束和最后一次完成后的 10 毫秒等待，不主动降频。
- 上游候选在锁外通知。若驱动停止路径在检查句柄之后、通知之前撤销请求，迟到的通知可设置 Prime 标记并影响下一轮。下游将首次参与和撤销都放在已有 UFS 锁内。Perf 已有句柄时仍走快路。Prime 每次进入都要取锁，避免在定时器刚检查完空闲、即将释放旧句柄时遗漏新到的请求。
- 温控模块用一个原子掩码发布两个域的资格，在回调未开放时不写调速器。持有 UFS 锁时只在新增资格且满足条件时按原锁序进入对应域锁，不反向获取 UFS 锁。保留 0048 的传感器检查、速率限制、热上限和 0086 的反馈采样。存储结束后先前已算好的调度请求仍可能完成。若持有延迟请求期间温控回调重新注册，调速器清空状态，已有句柄不会重发通知。即使此时再从 Prime 提交，两簇也都没有存储下限，直到重新取得句柄。普通系统休眠会先排空命令再撤销请求，见 [RootPower.h](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/ufs/RootPower.h#L263-L279)。

## 自审 / Self-review

独立复核通过（ACCEPT），仅限实验分支。pr-check 运行 11 组关联主机测试，0 FAIL、0 CHECK。本地主机禁用泄漏检测。

核对 v1.0.1、dev 8ed68e31、README、127 条开放标题。上游 1e69cfe2 的测试按本仓温度保护调整。没有引入附加计时器、阈值或第二套标记。

| 项目 | 结果与边界 |
| --- | --- |
| T1 数值 | Aff2 取位 16–23。域 0 和 1 各用一位。频率及等待参数不变。 |
| T2 路径 | Perf 处理完成中断。Prime 进入提交路径且请求有效才加入。 |
| T3 行为 | UFS 锁串行化两种通知，域锁保护快速写入。快速读取仍可能与固件异步更新交错。 |
| T4 回归 | 原版仅 Perf 提交即出现 Prime 下限。模拟上游候选撤销后迟到通知也会留下 Prime 下限。修订覆盖两种情况。 |
| T5 重叠 | 沿用 #1078 的按簇策略和回调测试，不叠加其锁外通知。 |
| T6 声明 | 仅限实验分支。额外取锁和寄存器读取的开销、吞吐及发热均待实测。 |

## 验证 / Validation

[联合回放](../tests/power/run-storage)在主机上编译实际入口、申请与释放函数、UFS 计时逻辑和温控调度回调。用参数替代 MPIDR，模拟锁、时钟、内存投票和寄存器。两个线程在定时器读到零个在途命令之后、清除旧句柄之前交错。另测 8 个 CPU、两簇交替、取锁时已有其他提交者、申请失败、轮询模式、休眠撤销、温度失读、档位限制、回调关闭、旧句柄跨注册、新句柄恢复提频及输入加速重叠。

[arm64e 编译检查](../tests/power/compile-storage)在 GitHub macOS 运行器上保留实际 MPIDR 读取，使用声明代替内核端口，编译到目标文件，不链接或运行。

在临时副本中，原版只由 Perf 进入请求路径时，两簇下限分别为 2400000 和 2438400 kHz。对 1e69cfe2 的模拟将撤销插入锁外 submitted 回调，再恢复后只由 Perf 提交，也得到这两个下限。这是人为安排的顺序，不能推断真机发生概率。修订版在正常开放的回调中仅由 Perf 提交时没有 Prime 存储下限，真实负载及输入仍可独立提频。

上游作者公布的后台和前台随机读结果来自修改后不同负载，缺少相同条件的改前对照。不能据此推断本机降温或功耗下降。尚未重编完整驱动、检查真机延迟、执行系统盘读写或做睡眠回归。

## AI 协助 / AI assistance

上游实现署名 Gemini 4 Neon (Medium)、Claude Opus 5.6。OpenAI Codex (GPT-6) 协助下游改编、测试、文档和复核。

## 来源与许可 / Sources and licensing

stmtc233 的 [1e69cfe2](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/1e69cfe28de4cdbf3801ceb468812419ce1f7371) 及相关源码采用 BSD-2-Clause-Patent。下游联合回放为 GPL-2.0-only。未引入固件。

## 2026-12-31 复核 UFS 等待期的省电改动

[上游 #1178](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1178) 的 [e78bca2e](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/e78bca2ef90f434be84a5387636ffe3170b92353) 允许非中断簇在 I/O 结束后的短暂等待期重新进入保留态。作者在 8 ms 间隔下观察到 CPU6、7 的保留态进入次数增加。20 ms 间隔下，前两批的读取 P99 为 3089、1380 µs，高于原版 1020 µs，后两批回落到 888、729 µs。后台存储活动也在变化，尚不能确定尾延迟影响或整机节电量。

在本分支 70 份补丁组合上执行 `git apply --check`，NativeUfs.cpp、async_queue.cpp 和内核补丁序列均有冲突。0088 已在提交入口按簇传入布尔参数，候选使用同名双参数入口并依赖新的内核接口。暂缓合入。后续需同时验证新提交打断等待、跨簇并发、充电限延迟请求重叠及休眠恢复，再对照读取尾延迟。现有[存储回放](../tests/power/run-storage)不覆盖候选内核行为。

再次核对 [00a2fc68](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/00a2fc68fa14ee519dc9302f2548b04197d38033)。在应用 74 份补丁的干净源码上运行同一检查，仍无法直接应用到 NativeUfs.cpp、async_queue.cpp 和内核 series。此次只检查补丁兼容性，未运行该候选。

在 75 份补丁组合上，上述三个冲突仍存在。另将 #1178 与[显示延迟请求草稿 #1259](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1259) 的 [9b5df64c](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/9b5df64c3d6c2b9cc66b7464f7951d49c75d95c6) 分别放进临时目录，只回放空闲策略头和各自的 C 测试。

1. 参照 [run-idle](../tests/power/run-idle)，按内核 series 顺序还原 `sm8750_pm_policy.h`。本基线用单独的 `ss3_ok` 检查 LLCC 保留条件。#1178 的测试没有设置它，最后期待进入第三级，实际只允许第二级。模拟该条件从假转真，依次验证二级、三级后通过。
2. #1259 对策略头的修改假定最大等级已经包含 LLCC 条件，原补丁无法直接应用。临时保留本分支的判断，并在测试里显式满足该条件后，独立测试通过。
3. 将以上两套策略头改动按两个顺序分别叠加，文本都能应用。用 `cc -std=c11 -Wall -Wextra -Werror -fsyntax-only` 编译各自的 `test_cpuidle_level.c`，两次都报告重复定义 `sm8750_pm_hold`、`sm8750_pm_limits` 和 `sm8750_pm_outside_boot`。两套方案对非启动簇能否进入簇级休眠也有不同要求。后续须统一共享接口并验证并发约束。

这些实验仅检验本分支的移植条件，未运行候选的完整内核。本次仅合入独立的 [0104 初始化轮询修复](ufs-reset.md)，不改变 CPU 空闲等级。
