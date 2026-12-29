# 0086 · CPU 目标档位与反馈的采样时点

设计 issue / Design issue: [上游 #1069](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1069)。本仓实现快速通道的读数配对。未引入请求年龄字段，未改频率表、请求策略、温控阈值、调度器或固件。

## 现象与根因 / Symptom and root cause

[温控轮询](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/Sm8750Thermal.cpp#L493-L535)在锁外读取反馈，再读取目标。若此间[调度或输入加速回调](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/SchedulerCallbacks.inc#L81-L148)在同域锁中[提交另一档](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/Governor.h#L427-L439)，旧反馈会配到更新的目标上。当两者都等于最高档时才增加的 boost-samples 也可能多计或少计。驱动自己生成这些数据。一次读数无法说明真实降频原因。

## 改动 / Change

在快速 GET 路径上，使用该域已有的 FcGuard 保护[一次寄存器读取及其屏障](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/Scmi.h#L396-L410)和目标读取。前一轮驻留时长仍在读取前累计。释放锁后再查表、设置下一轮驻留档位、更新 boost-samples 和发布属性。无可写快速 SET 时仍报告原 ceiling。邮箱 GET 仍在锁外执行，完成后再读目标。该路径仍可能跨提交。紧急降频依旧提前返回。

每次快速 GET 增加一次关中断的临界区。若时间片回调此时尝试取锁失败，会跳过当次升频提交。未测真机锁持有时间和时间片回调尝试获取锁失败的次数。驱动锁不能阻止固件异步更新。IORegistry 仍逐项写入，也不保证外部读者拿到同一轮的全部属性。 本补丁只进入实验分支。缺少真机锁竞争、轻载及混合负载前后对照与基本功能回归，暂不建议发布。

## 验证 / Validation

[回放入口](../tests/power/run-feedback)在临时目录抽取实际采样分支、FcGuard 和档位提交逻辑。在快速通道读取寄存器后安排一次或两次提交，模拟同域锁让提交等到解锁。测试把原先隐式的无符号比较显式写出以满足 GCC 的类型检查。使用模拟寄存器和邮箱，未进行真机测试。

| 场景 | 预期与结果 |
| --- | --- |
| 反馈 A，目标原为 A，读后提交 B | 前 57 份补丁得到 B/A，断言失败。加 0086 后得到 A/A。 |
| A → B → A | 两个域分别验证两次提交都在解锁后执行，防止只看最终相等漏检。 |
| 已请求 B，固件仍反馈 A | 保留 B/A。没有用目标覆盖真实反馈。 |
| 反馈为最高档，目标随后升至或离开最高档 | 前者不计，后者计一次。 |
| 无效键、原有 SET 错误、只读域、无快速 SET | 无效反馈不计入驻留，保留 SET 错误优先级和目标选择。 |
| 邮箱应答期间有新提交 | 无锁等待，采样仍沿用应答后目标。 |

## 自审 / Self-review

核对 v1.0.1、dev 5bea1c18、README 及 140 条开放 Issue 和 PR 标题。0048 在温度失读时抑制可选的加速下限，未改该读数配对。启动时读取保存档位不同时配对目标。正常停止时先撤销回调和轮询再释放映射。已核对驱动发布的目标、当前档位、驻留及 boost-samples。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 协助实现、回放、文档和复核。

## 来源与许可 / Sources and licensing

Sm8750Thermal.cpp 保留原有许可与来源。下游主机回放采用 GPL-2.0-only，固定版源码仅在测试时读取。

### 0086 独立复核

修订后仅限实验分支通过。补充了调度竞争的影响，区分了累计前一轮驻留和设置下一轮档位。未增加机制。

| 项目 | 结果与边界 |
| --- | --- |
| T1 数值 | 32 位键与无效键错误码 -2 来自原 GET 路径。没有新阈值。 |
| T2 路径 | 分别判断 GET 与 SET 的可用性。未添加开关或重试。 |
| T3 行为 | 原写锁已释放，两次加锁不嵌套。新增临界区不含邮箱、查表、属性发布或等待固件。实际抢锁影响未测。 |
| T4 回归 | 旧代码首组断言失败。两个域各 11 个场景通过。模拟阻塞写者，未模拟时间片抢锁失败。 |
| T5 重叠 | #1069 讨论采样配对。#717 讨论调频策略，0048 处理传感器失读，启动保存值无配对操作。 |
| T6 声明 | 本地 GCC 14、ASan 和 UBSan 的定向回放及上游三组关联测试通过。本地禁用泄漏检测。未构建完整驱动或测量温度、能耗及延迟。 |

## 同轮复核

### USB 唤醒

[上游 #787 的 OPD2409 记录](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/787#issuecomment-8177453367)中，拔线后的一次休眠在 10.793 秒后以 USB 为原因结束，摘要含 2 polls 和 1 ipcc。按 v1.0.1 的内核补丁顺序重建 sm8750_pm.c，可看出三种读数的区别。

- sm8750_wake_baseline 在入睡前读取端口。源列表包含 usb，说明首次读取成功，未记录当时的供电角色。
- sm8750_s2idle_loop 在每轮开头调用 sm8750_wake_poll，定时器或已处理的 IPCC 等事件都可能使循环继续。polls 计入虚拟定时器和 RTC 喂狗事件，无法直接当作端口读取次数。仅开启 USB 不会选用快速轮询，见[电源变化补丁](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/kernel/patches/xnu-12377.121.6/local/arm64-wake-from-sleep-when-the-USB-C-port-s-power-changes.patch)。
- [连续采样回放](../tests/power/usb-wake.c)抽取真实轮询函数，从初始未连接开始，将空口、接收供电、对外供电和读取失败排列成四次采样，首次唤醒即停止。256 组输入中 164 组在开始接收供电时醒来，44 组仅因停止对外供电醒来，48 组未醒。两种变化同时发生归入前者。这是枚举结果，不能估计误醒概率。中途失读保留前次角色，首次失读则不启用 USB 唤醒。

要区分这两种唤醒，仍缺最后一次有效状态与触发时状态。保留端口和充电策略。

### 笔与面板

[上游 #1072](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1072)涉及 OPD2409 12+512、v1.0.0。摘录中 6 轮 144 → 120 → 144 Hz 切换均跟随色彩矩阵重写。[该日志分支](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/display/Sm8750Dpu/DpuSlices.cpp#L464-L508)只在目标矩阵与上次相同、强制重写且读回成功时输出。切到 120 Hz 时锁存耗时为 5726–6845 微秒，切回 144 Hz 时为 4528–4682 微秒。未记录闪红帧对应的事件。

[主机对照](../tests/display/panel-color.cpp)按相同顺序调用真实刷新率切换及色彩恢复函数。时序与色彩模型有各自的时钟。每次人为清除一路色彩单元的使能位，普通去重路径不写回，强制重写一次可恢复全部四路。该负对照说明不能直接去掉重写，不能证明实机丢失过使能位或还原屏幕扫描过程。未改变显示和手写笔策略。

### 整块显存复用

[TurnipMetal #36](https://github.com/yzddmr6/TurnipMetal/pull/36) 的候选提交 8ed778f8 仍开放。[可选对照](../tests/gpu/run-whole-cache)从两个固定 Git 对象提取分配、释放和缓存逻辑，用模拟的底层分配器及作业完成状态统计申请次数与容量。每轮同时申请指定块数，随后全部释放，连续运行 20 轮。单块请求采用提案示例的 16,842,752 字节，假定 4 KiB 对齐、私有存储、作业已完成且轮间没有超出缓存寿命。

| 每轮块数 | 版本 | 底层整块申请次数 | 峰值申请容量 MiB | 末轮释放后保留 MiB |
| ---: | --- | ---: | ---: | ---: |
| 1 | 20f51840 | 20 | 16.0625 | 0 |
| 1 | 8ed778f8 | 1 | 32 | 32 |
| 3 | 20f51840 | 60 | 48.1875 | 0 |
| 3 | 8ed778f8 | 22 | 96 | 64 |

候选把容量向上取到二次幂，64 MiB 上限只约束缓存。另测显式清理在作业完成前保留待处理块，完成后释放。测试主动调用清理和过期处理，未验证自动回收时机。未运行 Vulkan、Metal 一致性测试、内核分配或实机能耗测试。保留现有依赖，不将此开放 PR 加进默认构建。已有包含上述两个提交的本地 TurnipMetal 仓库时可运行以下命令，不要求检出候选分支。

```sh
tests/gpu/run-whole-cache /path/to/TurnipMetal
```
