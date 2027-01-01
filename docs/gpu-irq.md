# 0061 · Adreno 830 运行时中断与恢复

设计 issue / Design issue: 单模块修复，适配 cyq1017 的 [#1015](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1015)（071f4bc8），与 [#1035](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1035) 的帧间断电验证相关。保持原有默认设置。

## 现象与根因 / Symptom and root cause

运行时切换 GPU 中断会访问图形核心 GX 的状态、清除和屏蔽寄存器。v1.0.0 的调用者防止整个电源域在访问中途关闭，但开启帧间断电（IFPC）时，GX 仍可能单独断电。[原代码](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Irq.cpp#L245-L278)未等访问围栏开放。另一个独立问题是关闭中断后唤醒，命令处理器 [CP 初始化](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Cp.cpp#L225)会再次打开设备侧中断源。

- SM8750 KGSL 的 [Gen8 围栏轮询](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/blob/cc463675855a/vendor/qcom/opensource/graphics-kernel/adreno_gen8.c#L2243-L2261)检查访问权限。[主中断处理](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/blob/cc463675855a/vendor/qcom/opensource/graphics-kernel/adreno_gen8.c#L2314-L2337)在硬故障时将 KEEPALIVE 留给快照。[关闭中断](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/blob/cc463675855a/vendor/qcom/opensource/graphics-kernel/adreno_gen8_gmu.c#L2548-L2554)先关主机中断，再在 GX 供电时关闭设备源。[休眠准备](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/blob/cc463675855a/vendor/qcom/opensource/graphics-kernel/adreno_gen8_gmu.c#L2779-L2798)用 OOB_GPU 保持供电并检查待处理中断。板级 Linux 的 [a6xx_irq](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/gpu/drm/msm/adreno/a6xx_gpu.c#L1919-L1968)仅作同族参照。
- [此前的局部模拟](video-cadence.md#gpu-中断变更的复核)在平台回调内直接发起恢复，绕过了外层准入。实际 sysctl 只发布请求。[DCVS](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Dcvs.cpp#L509-L512)在寄存器访问期间调用 [pollFaults](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/gpu/Sm8750Gpu/adreno830/Adreno830Start.cpp#L2251-L2260)。[恢复](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Recovery.cpp#L247-L274)先禁止新访问，排空超时时如果仍有寄存器使用者，直接标记设备丢失，无法进入会关闭中断的冷断电步骤。

## 改动 / Change

1. 只在需要切换且允许操作时，额外持有 [GX 访问](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/gpu/Sm8750Gpu/adreno830/A830PowerState.cpp#L117-L142)。IFPC 已生效时使用 OOB_GPU，防止在途的中断处理程序清除共享 KEEPALIVE 位后丢失供电。已挂接的运行时切换只读围栏，不再写共享保电位，以免清除在途中断或硬故障留下的请求。入口观察到故障屏蔽时拒绝切换。沿用看门狗的访问接口，两者在同一服务线程执行。请求被拒时仍继续普通故障检查。
2. 沿用 #1015 的恢复准入和 GX 围栏检查。关闭前先确认可访问，再停主机中断线并屏蔽设备。若平台缺少关闭接口，沿用 A830Irq.h 规定的设备侧屏蔽。其他拒绝保留原状态。首次挂接前保留已有掩码，正常启动在 S8 完成挂接。
3. 清状态、写掩码后再启用主机线，成功才发布退出轮询。启用失败且 GX 仍可访问时重新屏蔽。恢复后若仍在轮询且围栏开放，撤销 CP 对该中断源的启用。沿用现有供电等待和轮询周期。

## 自审 / Self-review

核对 main、dev 的 4c19514f、202 个开放标题和 #1015、#1036、#1039 的差异。没有引入锁、定时器、额外重试或用户开关。上游提案在关闭失败后仍会发布轮询，且 resume 前的第二次状态读取不能保证回调内互斥。这里依赖外层准入。未证明在途中断已排空，也无法排除入口检查之后新到达的硬故障。若恢复或启用失败后的第二次访问被围栏拒绝，不能保证设备掩码已清零。故障处理中的其他掩码写入未改。

## 验证 / Validation

- 本地 GCC 和 UBSan，锁定 TurnipMetal ccfdb606。50 份补丁组合后中断模型 3336 项、电源模型 1107 项、六张档位表与冷恢复通过。故意拒绝关闭时，基线和原提案均未通过状态检查。删除唤醒后的重新屏蔽、移除 DCVS 访问保护、放行仍有读者的冷恢复，各触发对应断言。独立复核发现第一版可能撤销中断处理程序的保电请求。预置保电位可复现误清除，修订后切换和回滚均保持原值。模拟 CP 硬故障后删除故障屏蔽检查，拒绝请求的断言失败。
- [服务回放](../tests/gpu/run-irq)编译实际回调中的切换逻辑，用模拟电源和中断接口跑八次轮询，四次请求访问，三次获准且均释放。删除同态判断会失败。回放不测硬件供电或实际故障轮询。完整回调语法检查交给 GitHub Actions，本地 GCC 9 不支持依赖头中的 C++20 默认比较。
- [#1039](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1039) 的新增提交 519db574 修改板级默认值和说明。保留 0059、0060 和本项修复，[分应用功耗数据](gpu-ring-switch.md#自审--self-review)仍不足以支持默认开启。未构建完整内核、未上机，无法判断 OPD2409 的省电幅度、恢复时序或温度。

## 独立复核

| 项目 | 结论 | 核对结果 |
| --- | --- | --- |
| T1 数值 | OK | 沿用 100 次、每次 1 微秒的围栏等待。332 与板级 INTID 一致，测试新增数值为场景计数和时间单位换算。 |
| T2 路径 | OK | 无新增开关、重试或兼容模式。恢复、已观察到的硬故障、围栏关闭及平台拒绝均有明确处理。缺失关闭接口按 A830Irq.h:32 仅屏蔽设备。 |
| T3 行为 | OK | DCVS 在切换时持有 GX 访问。已挂接路径仅检查围栏，切换和回滚均保留 ISR 的 KEEPALIVE。确认关闭后才发布轮询，恢复时撤销 CP 重新打开的中断源。 |
| T4 测试 | OK | 组合树通过 3336 项 IRQ、1107 项电源、六张档位表及冷恢复检查。旧版及变异测试能抓到拒绝关闭、误清保电位、覆盖故障掩码、遗漏恢复屏蔽和准入失效。回放覆盖八次轮询、四次申请、三次配对释放。 |
| T5 重叠 | OK | 核对 202 个开放标题、上游源码、README 及 #1015、#1035、#1036、#1039。与 0059–0060 分工明确，未改 IFPC 默认值。 |
| T6 声明 | OK | 引用和日志支持修复范围。pr-check 本地静态检查未运行主机测试，主机结果来自独立脚本。完整回调编译交给 CI。 |

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 参与适配、测试与独立复核。保留原提交 Gemini 4 Neon 和 Gemini Helium 的署名。

## 来源与许可 / Sources and licensing

0061 保留 cyq1017 的作者信息。adreno830 目录文件沿用 MIT，另两份主机测试沿用 BSD-2-Clause-Patent。下游回放脚本与测试为 GPL-2.0-only。未导入固件或外部驱动。
