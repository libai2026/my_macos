# 0059–0060 · Adreno 830 换环与帧间断电

设计 issue / Design issue: [#1035](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1035)，仅采纳第一阶段 [#1036](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1036) 的两项修复。帧间断电（IFPC）仍默认关闭。

## 现象与根因 / Symptom and root cause

上游在 OPD2413 上手动开启 IFPC，90 Hz 下连续滚动 60 秒出现 41 次 GPU 恢复。切换命令环时，驱动要写入两个 64 位地址再发出切换指令。图形核心 GX 断电时，第一笔写入可能唤醒 GX 却没有到达寄存器。旧代码写完两个半字才读取一次丢写标志，后一次成功可能掩盖第一次失败。另一个差异是 GMU 的围栏起点仍用 Gen7 的 0x8A0。

- [Linux A8xx 触发序列](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/gpu/drm/msm/adreno/a8xx_preempt.c#L228-L257) 在保持供电期间写两个地址和控制字。[单次写与检查](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/gpu/drm/msm/adreno/a6xx_gpu.c#L59-L115) 低位成功后才处理高位。[SM8750 KGSL](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/blob/cc463675855a/vendor/qcom/opensource/graphics-kernel/adreno_gen8_preempt.c#L291-L337) 也按 32 位检查。其额外等待 ACTIVE 的步骤仅适用于非中断上下文，本项目可从中断进入换环。
- [Linux 板级源码](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/gpu/drm/msm/adreno/a6xx_gmu.c#L1003-L1017) 区分 A8xx 和 A7xx，下界分别是 0x8C0 和 0x8A0，上部字段均为 0x32。[SM8750 KGSL](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/blob/cc463675855a/vendor/qcom/opensource/graphics-kernel/adreno_gen8_gmu.c#L886-L888) 仍写 0x8A0，[SM8850 KGSL](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8850/blob/4c03af1d6d46/vendor/qcom/opensource/graphics-kernel/adreno_gen8_gmu.c#L862-L864) 使用 Gen8 切换控制寄存器。本仓按 Linux A8xx 设定，无法单凭数值推断硬件的范围解码方式。

## 改动 / Change

1. 0059 适配 c15f066a。用明确的 32 位和 64 位函数取代原提案的递归写入，低位失败即返回。两次地址写入各多一次屏障和状态读取，包括默认配置。保留原有每字最多 200 次尝试、重试间隔 10 微秒和超时恢复。极端情况下两个半字各自耗尽前的等待会累加。内部 writes 按 32 位写入计数，写指针和控制字仍各写一个字。
2. 0060 沿用 3d099523 的寄存器改动，注释仅保留有公开依据的字段说明。将围栏寄存器改为 0x80C808C0，检查与 Gen8 控制寄存器的对应关系，并验证启动序列中的实际写入。两项均沿用原锁、供电握手与错误处理，不修改 0038 的休眠调度、0039 的总线档位或电源策略。

## 自审 / Self-review

核对上游 main、dev 的 4c19514f、198 个开放标题、全部换环写入调用者及板级默认配置。上游发布版吸收修复后分别核对并移除对应补丁。

- [#1031](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1031) 的 144 Hz 高换环数包含正常交接，无法计算其中有多少次是作业中途抢占。[Linux](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/gpu/drm/msm/adreno/a8xx_preempt.c#L244-L251) 在没有特定分析请求时保留计数器清理，[KGSL](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/blob/cc463675855a/vendor/qcom/opensource/graphics-kernel/adreno_gen8_preempt.c#L485-L501) 在未开启计数器时构造清理指令。保留原有清理和桌面优先级，另加[分组采样](thermal.md#查看命令环切换)。
- [#1039](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1039) 暂缓。上游另一版测试固件在 OPD2413 的 Chrome 120 Hz 滚动中四对样本平均节省 1.35 W。Safari 在 90 和 120 Hz 合并 24 对样本，开启后平均多耗 0.26 W，区间跨零。视频、阅读和频繁唤醒的数据仍不足。[#1015 的后续复核](gpu-irq.md)确认早先模型绕过了外层访问保护，0061 已适配中断切换。后续需同机同负载对照耗电、慢切换、失败任务及恢复次数。

## 验证 / Validation

- GCC 和 UBSan 下，模拟换环前丢失第一次写入，原实现两次未通过地址检查，0059 通过。复用原有 drops 注入，不增加断电模拟状态。另测高低位各自丢失一次或连续丢失直到超时。故意将高位掩码改成写指针掩码时，重试次数和超时断言失败。
- GMU 使用合成固件的 183 组检查通过。分别回退默认值和仅篡改启动寄存器写入，两种错误均被捕获。49 份补丁按顺序应用后，两项定向测试也已通过。静态检查本身未执行主机测试。已配置 GitHub Actions 逐份检查，结果以对应运行记录为准。
- 上游 #1035 的 OPD2413 同时使用两项改动并加了计数器，约 15 分钟未记录恢复，无法分开归因。我们未运行平板、真实固件或完整内核构建，无法确认 OPD2409 的物理围栏、时序、发热、续航与唤醒表现。

## 独立复核

| 项目 | 0059 | 0060 |
| --- | --- | --- |
| T1 数值 | 保留 200 次尝试和 10 微秒间隔 | 编码与 Linux 的 A8xx 分支一致 |
| T2 路径 | 未增加开关或等待路径 | 板级 IFPC 默认设置不变 |
| T3 行为 | 低位失败即停，两个地址和控制字均检查对应掩码 | GMU 按 Gen8 起点配置 |
| T4 测试 | 旧代码和错误高位掩码均触发断言 | 旧默认值及错误启动写入均触发断言 |
| T5 重叠 | 复用丢写模拟，保留原有调度与计数器清理 | 只引入 #1036 的范围修复 |
| T6 声明 | 区分模拟、上游实测和本机能力 | 收窄上部字段的解释后复核通过 |

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 参与下游适配、测试、独立复核和文档。原提交署名 Claude Opus 5.6。上游另述用 OpenAI Codex 整理实机数据，未注明完整型号。

## 来源与许可 / Sources and licensing

保留 stmtc233 的原作者和模型署名。两个补丁的驱动和测试均沿用 MIT。下游采样脚本与测试为 GPL-2.0-only。未导入外部驱动或固件。
