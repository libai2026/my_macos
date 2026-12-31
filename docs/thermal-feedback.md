# 0086 · CPU 目标档位与反馈的采样时点

设计 issue / Design issue: [上游 #1069](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1069)。本仓实现快速通道的读数配对。未引入请求年龄字段，未改频率表、请求策略、温控阈值、调度器或固件。

## 现象与根因 / Symptom and root cause

[温控轮询](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/Sm8750Thermal.cpp#L493-L535)在锁外读取反馈，再读取目标。若此间[调度或输入加速回调](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/SchedulerCallbacks.inc#L81-L148)在同域锁中[提交另一档](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/Governor.h#L427-L439)，旧反馈会配到更新的目标上。当两者都等于最高档时才增加的 boost-samples 也可能多计或少计。驱动自己生成这些数据。一次读数无法说明真实降频原因。

## 改动 / Change

同时映射快速 SET 和 GET 时，在本轮 SET 决策之后、退出原有 FcGuard 之前完成[一次寄存器读取及其屏障](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/Scmi.h#L396-L410)和目标采样。释放锁后累计前一轮驻留时长、反馈键查表、设置下一轮驻留档位、更新 boost-samples 和发布属性。驻留仍按传入的 now 计时。没有快速 SET 时，快速 GET 无需域锁，仍在累计后读取。只读域或无快速 SET 时目标仍为 ceiling。邮箱 GET 在锁外等待，完成后再读目标，仍可能跨提交。紧急降频不采样。

相比本仓上一版 0086，双快速通道下每次非紧急 scaleCpu 调用从两次加锁减为一次。外层 poll 在传感器可用性变化时仍可另取同域锁。SET 决策的 slowestAtLeast 查找仍在锁内。readKey 含 dsb sy，连续关中断时长可能增加。时间片回调尝试取锁失败会跳过当次升频。未测量锁持有时长和抢锁失败次数。驱动锁不能阻止固件异步更新。IORegistry 仍逐项写入，也不保证外部读者拿到同一轮的全部属性。 本补丁只进入实验分支。缺少真机锁竞争、轻载及混合负载前后对照与基本功能回归，暂不建议发布。

## 验证 / Validation

[回放入口](../tests/power/run-feedback)在临时目录抽取实际 SET 决策、采样分支、FcGuard 和档位提交逻辑。在快速通道读取寄存器后安排一次或两次提交，模拟同域锁让提交等到解锁。测试把原先隐式的无符号比较显式写出以满足 GCC 的类型检查。使用模拟寄存器和邮箱，未进行真机测试。

| 场景 | 预期与结果 |
| --- | --- |
| 反馈 A，目标原为 A，读后提交 B | 前 57 份补丁得到 B/A，断言失败。加 0086 后得到 A/A。 |
| A → B → A | 两个域分别验证两次提交都在解锁后执行，防止只看最终相等漏检。 |
| 已请求 B，固件仍反馈 A | 保留 B/A。没有用目标覆盖真实反馈。 |
| 反馈为最高档，目标随后升至或离开最高档 | 前者不计，后者计一次。 |
| 无效键、原有 SET 错误、只读域、无快速 SET | 无效反馈不计入驻留，保留 SET 错误优先级和目标选择。 |
| 邮箱应答期间有新提交 | 无锁等待，采样仍沿用应答后目标。 |
| 成功升档、限速拒绝和紧急降频 | 成功时采新目标，限速时保留旧目标，紧急降频不读 GET 或更新驻留。 |
| 单次 scaleCpu 的域锁获取次数 | 上一版 0086 在双快速通道上未通过单次加锁断言。修订后该路径一次，只有快速 GET 时零次。 |

## 自审 / Self-review

核对 v1.0.1、dev 9e4321f1、README 及 131 条开放 Issue 和 PR 标题。0048 在温度失读时抑制可选的加速下限，未改该读数配对。启动时读取保存档位不同时配对目标。正常停止时先撤销回调和轮询再释放映射。已核对驱动发布的目标、当前档位、驻留及 boost-samples。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 协助实现、回放、文档和复核。

## 来源与许可 / Sources and licensing

Sm8750Thermal.cpp 保留原有许可与来源。下游主机回放采用 GPL-2.0-only，固定版源码仅在测试时读取。

### 0086 独立复核

独立复核通过（ACCEPT），仅限实验分支。修订直接替换原补丁，复用已有写锁。三组关联主机测试通过，pr-check 无 FAIL 或 CHECK。

| 项目 | 结果与边界 |
| --- | --- |
| T1 数值 | 32 位键与无效键错误码 -2 来自原 GET 路径。没有新阈值。 |
| T2 路径 | 分别判断 GET 与 SET 的可用性。未添加开关或重试。 |
| T3 行为 | 写锁延长至读取反馈和目标，不含邮箱、反馈键查表、属性发布或等待固件。实际抢锁影响未测。 |
| T4 回归 | 旧代码首组断言失败。两个域各 14 个场景通过。模拟阻塞写者，未模拟时间片抢锁失败。 |
| T5 重叠 | #1069 讨论采样配对。#717 讨论调频策略，0048 处理传感器失读，启动保存值无配对操作。 |
| T6 声明 | 本地 GCC 14.2.1、ASan 和 UBSan 的定向回放及上游三组关联测试通过。本地禁用泄漏检测。未构建完整驱动或测量温度、能耗及延迟。 |

## 同轮复核

### USB 唤醒

[上游 #787 的 OPD2409 记录](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/787#issuecomment-8177453367)中，拔线后的一次休眠在 10.793 秒后以 USB 为原因结束，摘要含 2 polls 和 1 ipcc。按 v1.0.1 的内核补丁顺序重建 sm8750_pm.c，可看出三种读数的区别。

- sm8750_wake_baseline 在入睡前读取端口。源列表包含 usb，说明首次读取成功，未记录当时的供电角色。
- sm8750_s2idle_loop 在每轮开头调用 sm8750_wake_poll，定时器或已处理的 IPCC 等事件都可能使循环继续。polls 计入虚拟定时器和 RTC 喂狗事件，无法直接当作端口读取次数。仅开启 USB 不会选用快速轮询，见[电源变化补丁](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/kernel/patches/xnu-12377.121.6/local/arm64-wake-from-sleep-when-the-USB-C-port-s-power-changes.patch)。
- [连续采样回放](../tests/power/usb-wake.c)抽取真实轮询函数，从初始未连接开始，将空口、接收供电、对外供电和读取失败排列成四次采样，首次唤醒即停止。256 组输入中 164 组在开始接收供电时醒来，44 组仅因停止对外供电醒来，48 组未醒。两种变化同时发生归入前者。这是枚举结果，不能估计误醒概率。中途失读保留前次角色，首次失读则不启用 USB 唤醒。

仅凭 #787 仍无法区分两条路径。保留端口和充电策略。

### 待机与调频复核

2026-12-30，分别按 v1.0.1、v1.1.0 的内核补丁顺序重建 USB 唤醒代码。两版提取的 `sm8750_wake_poll` 相同，[端口回放](../tests/power/usb-wake.c)均通过 65,536 对状态和上述 256 组连续采样。两次都没有连接位的 16,384 对没有触发唤醒。这个结论只覆盖输入字节，实际空口不一定清除连接位。[pmset 摘录](thermal.md#只有-pmset-日志时)没有这些读数。保留接电和移除供电负载时的唤醒。

[可选对照脚本](../tests/power/run-policy-review)读取本地上游 Git 对象，在临时目录运行两版的 apple80211、调频主机测试与相同的额外输入。它不会下载源码或替换子模块。复核用 Linux、Python 3.12、GCC 14、ASan 和 UBSan。在另备的上游仓库中准备以下三个对象后，从本仓执行。

```sh
git -C /path/to/upstream fetch --no-tags --depth=1 origin \
  bc8648cf157f2a3b3cdc978e5368f149bd5bd361 \
  d9624bd33dbc3dcfae876ccbb7c03338166079d2 \
  28e962f16624bed156946a45262554a9cd1afec2
tests/power/run-policy-review /path/to/upstream
```

| 场景 | 上游开发基线 bc8648cf | 对应候选 | 仍需核对 |
| --- | --- | --- | --- |
| [#1107](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1107) 已授权、无扫描、状态稳定，首轮在 250 ms | 60 秒检查 240 次 | d9624bd3 检查 34 次 | 不计回调耗时和系统调度。一次检查不等于一次整机唤醒。 |
| 稳态检查后 1 ms 发生未主动通知的变化 | 距下次检查 249 ms | 距下次检查 1,999 ms | 逐毫秒回放 2,000 个活动时点，主动通知只提前较晚的截止时间。未覆盖内核取消回调与停止的并发时序。 |
| [#1106](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1106) 两个轻载普通线程每隔 200 微秒切换 | 交互下限 1,689,600 kHz | 28e962f1 交互下限为 0 | 0 表示没有这项下限。实际负载、输入、存储请求和热限制仍参与选频。普通线程也可能处在界面响应路径上。 |
| 相同交接换成其他线程类别 | UI、内核、实时均为 1,689,600 kHz，后台、实用类均为 0 | 五类结果相同 | 未测音频、打字延迟和整机功耗。 |

另查 [#1122](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1122) 的 2f78b85a。普通 en0 发送入队成功后由工作线程持包，写入 DMA 时复制，队满可重试时仍由网络栈持包。单独跑过 net_host、dp_host 和 datapath。该改动需要同时更新两个驱动的私有接口到 v4，当前预构建驱动不能单独替换其中一端。尚缺内存压力、重连、休眠恢复和同条件每 GB 能耗对照。

以上均为离线审查。三项候选未进入正式补丁队列。[PCIe 省电草稿](upstream-1.1.0-review.md#待机线索)组合出现重启，暂不采用。Pad Mini 的 [5509463e](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/5509463e)涉及熄屏后的密码宽限期，Pad 4 Pro 兄弟仓的 [ecde2856](https://github.com/cescqh-cloud/pad4pro-macos/commit/ecde2856)记录升级经过，均未改变这里的 USB 唤醒判定。

### OPD2409 拔线后的供电方向

[上游 #1117 后续实测](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1117#issuecomment-8212779455)来自 OPD2409 16+512，使用 v1.1.0 加诊断。两次拔线后的休眠分别持续 152.359 秒和 21.809 秒，基线分别为 `0x41`、`0x01`。最后两次有效采样均为 `0x41 → 0x01`。连接位一直置位，VBUS 位两次均为零。原策略只看连接位和 SOURCE 位便认为正在向外供电，随后方向改变就报告 USB 唤醒。该路径解释了这两条记录。还不能据此判断 #787 或最早 OPD2413 报告的具体触发条件。

以下为 0100 之前的历史实验。旧版 [run-idle](../tests/power/run-idle)在临时副本中对照另一种判断，只有连接、SOURCE 和 VBUS 三个位同时置位才认为正在向外供电。仅重放上述基线和最后两次采样，原策略两次均触发，候选均未触发。上游修改后的两轮以电源键唤醒，未提供所有中间读数，不能当作连续采样回放。

| 枚举所有 65,536 对字节时的变化 | 状态对数量 | 含义 |
| --- | ---: | --- |
| 取消唤醒 | 5,120 | 之前有连接和 SOURCE、无 VBUS，随后既不对外供电也不接受充电。若真实外设供电时 VBUS 位不可靠，可能漏报拔出。 |
| 新增唤醒 | 1,024 | 连接和 SOURCE 保持，VBUS 从有到无。例如 `0x61 → 0x41` 会提前唤醒。 |
| 其余判定相同 | 59,392 | 包含接入充电器。单独测试读失败和有 VBUS 时拔出。 |

每组按完整字节枚举，含与策略无关的位。数量不表示实际发生率。尚需确认真实 OTG 供电期间的 VBUS、拔出时序以及扩展坞切换供电时的读数。当时的候选只用于主机测试，未写入内核补丁。

2026-12-31 更新。上游正式修复增加了 CC 去抖完成条件。本仓已回移 [0100](usb-debounce.md)，当前脚本直接验证补丁组合。相对 v1.0.1，取消唤醒 11,008 对，新增 1,024 对，53,504 对保持不变。以 0x21 → 0x29 为例，受电在去抖完成时得到确认。

### 后续复核 · 2026-12-30

- **CPU**　#1106 的两个版本都回放了 Perf 和 Prime。饱和普通线程在无热限制时仍可请求最高档。轻载交接时，输入或存储加速分别能让 Perf 请求 2,400,000 kHz、Prime 请求 2,438,400 kHz，设置较低热上限后两者均受限。进入空闲后交互下限消失，输入下限可以保留到到期。这里比较上游两个提交，本仓 [0088](storage-boost.md) 已另行限制 Prime 存储提频。上游 [d70584c2](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/d70584c2) 修复未排空请求时最后一次结束与休眠重叠的延迟限制释放问题。本仓 UFS 在休眠前排空命令，未引入该提交针对的虚拟机驱动。
- **Wi-Fi**　#1107 在扫描序号回绕、重复完成、未完成扫描和持续活动时通过回放。模拟每轮都有活动时连续 240 次仍要求每 250 毫秒检查。另查 [#1137](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1137) 的 a76ec31f，用户态等待策略通过 sae_host。作者报告已联网空闲时每 5 秒唤醒中位数由 5 降到 0。已分别回移 [#1127 的日志修复](wifi-logging.md)和 [#1137 的等待逻辑](wifi-wait.md)。0092 对到期排队和异常退出做了下游适配，实际睡眠恢复及重连待测。
- **键盘**　[#1147](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1147) 草稿尝试过滤单帧脉冲，尚缺真实充电波形和短按对照。v1.0.1 的键盘唤醒路径与 v1.1.0 不同，不移植其阈值。
- **高温**　[#1148](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1148) 报告 OPD2413 插移动硬盘、看状态栏或亮屏后显示 104°C。所附内核片段在 1342 秒时记录两簇 69.2°C、62.9°C，温控状态 0。缺少同一时刻的峰值对照，既无法排除短时高温，也无法将原因归给 UFS 或无线日志。
- **兄弟项目**　[Y700 #73](https://github.com/chenyuhao0628/legion-y700-gen4-macos/pull/73) 记录节能上限可能抵消触控提频。[Pad Mini #427](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/427) 区分请求频率和实际功率。[TurnipMetal #56](https://github.com/yzddmr6/TurnipMetal/issues/56) 记录相近提交率下浏览器视频的 GPU 忙时差异。后续测量需同时记录应用、视频、亮度、温度、忙时和能耗，不按提交率直接调频。

### 无线与供电复查 · 2026-12-30

- [上游 #1153](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1153) 的 `c45afaec` 检查固件关联回执中的设备、对端和状态。用 v1.0.1 加前 64 份补丁单独运行候选的 sta_host，旧实现有 13 项断言失败，完整候选的 sta_host、assoc_host、he_assoc、awdl_bridge_host 通过。这些是主机模型。没有有效回执时仍会沿用原来的超时行为，同一对端快速重连的迟到回执缺少代号。后续在 [0094](wifi-peer.md) 中验证了切换、取消和入网期限并回移。同一对端的旧拒绝若在新命令发出后才到达，仍会使新候选失败。未观察到真实固件乱序。
- [上游 #1155](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1155) 报告蓝牙耳机通话时无线连接异常，缺少项目构建号和同步日志。不能归因于 0092 的等待或 0093 的速率转换。[Pad Mini #412](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/412) 把蓝牙串口轮询改成中断等待，目标板不同，通话和音频还缺少实测，不迁移其中断号和等待上限。
- [Pad Mini #365](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/365) 的 `4cc26f97` 在拔线后核对 USB 配置会话与网卡状态。可借鉴迟到回调的会话检查，无法用来判定 #1117 的睡眠唤醒条件。[Y700 #76](https://github.com/chenyuhao0628/legion-y700-gen4-macos/issues/76) 报告深睡插电和长睡断充，使用双接口机型，保留本机现有 USB 和充电策略。
- #1106 和 #1107 的提交仍分别是 `28e962f1` 与 `d9624bd3`。#1148、TurnipMetal #56 暂无补充评论。已给 [GPU 对照](thermal.md#播放视频时-gpu-长时间处于高频档)增加区间忙时微秒数，未调低 CPU 或 GPU 频率。

### 无线省电与视频负载 · 2026-12-30

- **无线省电**　[上游维护者](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1091#issuecomment-8216528241)计划在 1.2.0 先用同一台设备在 Ubuntu 下开关链路省电，测出收益再决定是否推进。[作者复盘](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1091#issuecomment-8217764831)记录旧组合发生四次看门狗重启，#1115 和 #1116 已关闭。新方案 [#1164](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1164) 依赖 #1113、#1114、#1161 和 #1163，PCIe 只启用 L1，排除 L1.1 和 L1.2。作者报告一加平板 2 Pro 连续运行超过 32 分钟未重启，但 MHI 的 M1、M2 计数均为零。两组背景流量约为每秒 73 和 159 个包，功率中位数分别为 5005 和 5943 mW，负载不同，不能据此计算节电量。本仓暂不启用。
- **无线吞吐**　[#1166](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1166) 报告 OPD2409 在 v1.1.0 下 AirDrop 发送约 1.5–2.3 Mbps、接收约 15 Mbps。[0095](awdl-reoq.md) 仅修复部分提交后的队列复用，未验证传输速率。[Y700 #80](https://github.com/chenyuhao0628/legion-y700-gen4-macos/pull/80) 减少中断合并、扩大队列并在流量较高时避开扫描，尚无本机待机功耗对照，未移植。
- **调频与视频**　Pad Mini 的 [59c1c816](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/59c1c816d2ec4b20b33f50baf72779baf4cfa706) 在无输入 3 秒后将合成节奏降至 30 fps，媒体场景保留至少 60 fps，并收窄 CPU 和 GPU 提频条件。[9c67c72a](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/9c67c72a39b078828c0c043f045ad305bb67ac07) 按活跃核心数分档。OPD2515 使用 SM8845P，不能将其阈值或温降外推到 OPD2409 的 SM8750。针对 [#1167](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1167)，本仓给[热快照](thermal.md#远控时的-cpu-占用)增加匿名单进程最高占用，未改帧率或调频策略。

### 笔与面板

[上游 #1072](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1072)涉及 OPD2409 12+512、v1.0.0。摘录中 6 轮 144 → 120 → 144 Hz 切换均跟随色彩矩阵重写。[该日志分支](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/display/Sm8750Dpu/DpuSlices.cpp#L464-L508)只在目标矩阵与上次相同、强制重写且读回成功时输出。切到 120 Hz 时锁存耗时为 5726–6845 微秒，切回 144 Hz 时为 4528–4682 微秒。未记录闪红帧对应的事件。

[主机对照](../tests/display/panel-color.cpp)按相同顺序调用真实刷新率切换及色彩恢复函数。时序与色彩模型有各自的时钟。每次人为清除一路色彩单元的使能位，普通去重路径不写回，强制重写一次可恢复全部四路。该负对照说明不能直接去掉重写，不能证明实机丢失过使能位或还原屏幕扫描过程。未改变显示和手写笔策略。

### 整块显存复用

[TurnipMetal #36](https://github.com/yzddmr6/TurnipMetal/pull/36) 的候选提交 8ed778f8 仍开放。[可选对照](../tests/gpu/run-whole-cache)从两个固定 Git 对象提取分配、释放和缓存逻辑，用模拟的底层分配器及作业完成状态统计申请次数与容量。每轮同时申请指定块数，随后全部释放，连续运行 20 轮。固定尺寸请求采用提案示例的 16,842,752 字节，假定 4 KiB 对齐、私有存储、作业已完成且轮间没有超出缓存寿命。

第三种方案只在测试临时副本中把 #36 的容量取整改成按原请求大小缓存，匹配规则和淘汰顺序不变。混合组每轮一块，在示例大小上轮流增加 0、4、8、12 KiB，共循环五次。

| 每轮块数 | 版本 | 底层整块申请次数 | 峰值申请容量 MiB | 末轮释放后保留 MiB |
| ---: | --- | ---: | ---: | ---: |
| 1 | 20f51840 | 20 | 16.0625 | 0 |
| 1 | 8ed778f8 | 1 | 32 | 32 |
| 1 | 实际大小 | 1 | 16.0625 | 16.0625 |
| 3 | 20f51840 | 60 | 48.1875 | 0 |
| 3 | 8ed778f8 | 22 | 96 | 64 |
| 3 | 实际大小 | 3 | 48.1875 | 48.1875 |
| 1 混合 | 20f51840 | 20 | 16.0742 | 0 |
| 1 混合 | 8ed778f8 | 1 | 32 | 32 |
| 1 混合 | 实际大小 | 20 | 64.2734 | 48.2109 |

固定大小时按实际大小缓存可同时容纳三块。混合时只能保留四种尺寸中的三种，每次需要的块刚好已被淘汰。向上取整能用同一块服务四种尺寸。没有 OPD2409 12 GB 机型的真实请求分布，无法判断哪种更合适。

候选把容量向上取到二次幂，64 MiB 上限只约束缓存。另测显式清理在作业完成前保留待处理块，完成后释放。测试主动调用清理和过期处理，未验证自动回收时机。未运行 Vulkan、Metal 一致性测试、内核分配或实机能耗测试。保留现有依赖，不将此开放 PR 加进默认构建。已有包含上述两个提交的本地 TurnipMetal 仓库时可运行以下命令，不要求检出候选分支。

```sh
tests/gpu/run-whole-cache /path/to/TurnipMetal
```

## 2026-12-31 休眠与亮屏功耗复核

保留 v1.0.1 基线，逐项回移上游已审查的改动。这里只验证源码与主机模拟，安装环境仍使用原预构建内核、驱动。

| 已回移 | 主机回放结果 |
| --- | --- |
| [0099 传感器停流](sensor-stop.md) | 停流被拒后保留待清理状态，休眠截止时关闭未清理端口。 |
| [0100 USB 误醒](usb-debounce.md) | 上游 #1117 的两个 OPD2409 空口序列触发次数从 2 降至 0，仍保留确认受电和停止向外供电时的唤醒。 |
| [0101 充电服务](charge-hold.md) | 服务离线后释放阻止 CPU 深睡的请求，保留 USB 电量通知。 |
| [0102 弱供电](charge-current.md) | 模拟电池持续补足 740 mA，300 秒内未重启充电。扩展坞断连与闪充识别仍需单独验证。 |

亮屏发热另见 [#1184 的进程对照方法](thermal.md#自动亮度与亮屏功耗)。现有证据不足以确定照度滤波参数，暂不更改正常采样。其他候选的取舍如下。

- [Pad Mini #432](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/432) 减少未连接电脑时的 USB 线程唤醒，[#412](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/412) 改用 UART 中断唤醒蓝牙线程。两项在 OPD2515 默认关闭。移植前需要核对 OPD2409 中断路径并验证反复热插拔、休眠恢复。
- [TurnipMetal 1.2.0](https://github.com/yzddmr6/TurnipMetal/commit/13d1782c9) 对空闲表面[保留内存页](https://github.com/yzddmr6/TurnipMetal/commit/a82d47bb0cdfce022b9c986cbe7ed1fb04ecc60a)，并[缩短大表面映射时的单次持锁时间](https://github.com/yzddmr6/TurnipMetal/commit/f4c0168197f3cb89e9c5e87784514024919cb3ca)。需验证 12 GB 设备上的内存压力和内核配套，暂不单换图形驱动。
- [Pad 4 Pro 同机型仓库](https://github.com/cescqh-cloud/pad4pro-macos/commit/53c69bed9) 跟进 v1.1.0，仍有 [fastboot 反馈](https://github.com/cescqh-cloud/pad4pro-macos/issues/3)。[Y700 启动选择](https://github.com/chenyuhao0628/legion-y700-gen4-macos/commit/fb72446d5) 和[分体键盘](https://github.com/chenyuhao0628/legion-y700-gen4-macos/pull/102) 未针对本轮电源问题。
- [UFS 等待期省电](storage-boost.md) 仍与本分支冲突。[上游重装风险更正](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/f54fbf6c57a8a744725562eb211d82712d6c9869) 指出，Ubuntu 已替换 Android 启动镜像且重装又需移动分区时，原始镜像可能暂时只在内存中。此时断电会丢失备份。本轮未移植分区写入及扩容改动。
