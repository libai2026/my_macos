# Adreno 830 空闲状态更新

设计 issue / Design issue: N/A (single GPU module, internal scheduling, no ABI or privilege change).

## 现象与根因 / Symptom and root cause

[上游 v1.0.0](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/4c19514fc7847b5dd0d81e6828c0347e28923fb3/drivers/soc/gpu/Sm8750Gpu/adreno830) 的 A830Dcvs.cpp 第 96–114、282、327–329 行每秒更新状态。A830PowerState.cpp 第 218–219、424 行在进入 GPU 休眠后另排一次更新。若入睡后第一次复查由外部限频触发，且发生在两个状态周期之间，两组一秒期限就会错开。Adreno830Start.cpp 第 858–864 行让同一线程依次等待较早的截止时间。

## 改动 / Change

0038 仅在未启用屏幕休眠规则时合并普通休眠的状态更新。保留入睡首行和首次空闲复查。临时提频、触摸提频和临时上限到期时，复用现有截止时间比较，更新下次启动目标。固定频率模式不为临时下限增加到期调度。未更改调频参数、挂起门或故障恢复策略。

初稿会推迟部分亮屏检查，并可能让下一次提交沿用已过期的高档位。Sm8750Gpu.cpp 第 1271–1276 行仅更新屏幕状态字，亮屏时另发通知仍可能早于线程登记等待。启用屏幕规则时，即使入睡时亮屏，之后也要检测亮屏提频。因此这些配置保留原屏幕定时检查分支，包括可能重复的定时检查。

另一个竞态出现在服务线程读取输入之后、进入等待之前。原 S10 绑定直接调用 thread_wakeup，此时还没有等待者，通知可能丢失。减少定时检查会让这个窗口内的事件更晚被处理。参考 A830PowerState.cpp 第 696–728 行的内核实现，复用原有事件字节记录待处理通知。S10 使用 waitEvent 登记后重读标记，返回后原子清除，再采样。多个事件可合并为一次检查。这个改动适用于所有 S10 服务等待，保留屏幕配置的定时检查，未改显示回调或其他等待通道。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 数值 | 一秒来自 A830Dcvs.h 的 statusMs。160、525、734、832 MHz 来自 ErhaiGpuInputs.h 的 bin 2 档位。其余时间为构造交错的测试输入。 |
| T2 分支 | 沿用 screenSlumber 和挂起状态，S10 用一个待处理标记，未增加配置、重试或延时常量。 |
| T3 行为 | serviceTick 是唯一生产调用点。睡眠目标通过 setTarget 更新。提交和触摸的独立起始档位仍由 wakeLocked 选取。 |
| T4 回归 | 对照限频事件、提频到期、首次复查、触摸与状态同刻、亮屏及灭屏入睡。测试还在等待前、登记时和检查后分别注入通知，并断言后续无事件时正常等待。 |
| T5 重叠 | 2026-12-28 在 GitHub 查询时，main 和 dev 同为 4c19514f。核对 50 个开放 PR 标题（含草稿），[#978](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/978) 改测试选择，[#809](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/809) 改故障记录。[#929](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/929) 讨论播放视频时的高频，和本次空闲计时不同。 |
| T6 范围 | 只统计模型中执行的定时服务调用。未测真实 CPU 唤醒、续航、温度、首帧延迟或系统深睡。 |

## 验证 / Validation

在 gpu-opp-policy 的模拟时钟中，入睡后四分之一周期触发限频，在随后的五次周期回调前依次执行每个返回的截止时间。旧代码定时进入服务线程 9 次，修改后 5 次。断言 GPU 保持休眠、无新增寄存器访问和频率投票、睡眠秒数持续更新。触摸发生在下一次状态更新时，GMU 按外部上限 525 MHz 启动。

验证的是按时执行到期检查后的目标。若服务线程延迟、提交与到期同时发生，或临时上限低于另行缓存的触摸和提交档位，首次实际频率仍需单独核实。仅应用 0038 时目标档位和总线档位分别更新。后续 [0039](gpu-votes.md) 解决了同一组合的并发读取问题。模拟时钟没有运行 XNU 调度器。未测试真机、Ubuntu 对照、完整驱动构建或安装。

本地使用 GCC 9、C++2a 和 UBSan 做定向测试。327 项电源状态检查通过。宿主限制使 LeakSanitizer 无法运行，GCC 9 也不支持板端依赖的 C++20 默认比较运算符。GitHub Actions 在固定基线上单独用 tools/pr-check 选择测试，再在完整补丁树上用 C++23 检查 Adreno830Start.cpp 的主机条件编译路径，运行电源状态和调频模型。独立代码复审时云端验证尚未执行，后续结果以对应提交的检查日志为准。将来上游修复后，先在无 0038 的新基线上复跑相同断言，再移除补丁和单独检查步骤。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 用于方案、实现、主机测试、说明和独立复审。

## 来源与许可 / Sources and licensing

本仓基于上游 v1.0.0 独立修改。NativeAdreno 文件保留 MIT，opp-policy.cpp 保留 BSD-2-Clause-Patent。
