# OPD2409 发热与待机耗电排查

若机身烫得难以持握或出现过热警告，先停止使用、断开充电，在通风处自然冷却。若电池鼓包、出现异味或冒烟，请远离设备并寻求专业帮助。不要为了收集数据复现过热。

**仍在 ColorOS 的平板无需安装 macOS 来排查。** 先看「设置 → 电池」中的耗电排行，记下发热时是否充电、屏幕是否点亮、哪个应用活跃。冷却后，若拔线息屏仍持续升温，建议关机并联系售后。本仓的补丁不会改变 ColorOS。

[0086 的 CPU 调频采样说明](thermal-feedback.md)记录快速通道下的目标配对及其限制。即使读数配对正确，固件反馈也可能滞后。单次目标与反馈相差较大不能证明触发了热限制。

## 已安装项目版 macOS 时

可先在「系统设置 → 电池」开启低电量模式。上游 [v0.17.0 更新记录](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/CHANGELOG.md#L210) 记载了该模式限制 CPU 和 GPU 后的一次跑分，最热核心由 104°C 降到 56°C，性能下降约三分之一。该结果不能预测 OPD2409 12+256 的实际温度。日常可酌情调低亮度或刷新率。

把 [pad-thermal](../scripts/pad-thermal) 复制到平板，在脚本所在目录运行一次。无需管理员权限、联网或安装 Python。脚本只读，读取结果留在内存，输出限定字段。不要上传完整 IORegistry、系统日志或设备标识。

```sh
sh pad-thermal
```

- **亮屏使用时发热**。在设备冷却后，记录同一轻量任务和任务结束后的读数。保持供电、亮度、刷新率及环境相近，一次只改变一项。若原本使用平衡模式，可开启低电量模式，等设置稳定后对比。无需关闭已有的省电措施或跑压力测试。
- **插电时发热**。对照外接供电、充电状态、电池温度和整机估算功耗。外接供电时也可能没有充电。不要为排查特意接上快充。
- **息屏耗电或反复亮屏**。用下方的待机对照，先区分休眠未发生、被取消和发生后又被唤醒。不要在休眠期间循环采样。

| 输出 | 含义和限制 |
| --- | --- |
| `cpu_c`、`gpu_c`、`skin_c`、`xo_c`、`battery_c` | 单位 °C。依次为 CPU 热点、GPU 热点、机身内部热敏电阻、XO 测点和电池。机身测点不等于手接触处的表面温度。 |
| `thermal_state` | 0 正常、1 有限频、2 严重、3 临界。0 不能保证握持舒适。状态为 3 时停止使用，脚本会隐藏可能过期的温度、频率与档位，退出码为 2。 |
| `thermal_warning_level` | 温控驱动提供给电源管理的警告值，按原始无符号 32 位整数显示。属性缺失或无效时为 `unknown`。不能从这个值判断系统是否已休眠。 |
| `cpu0_c`、`cpu1_c`、`cpu_thermal_limit_pct` | 两簇各自的热点温度，以及两簇热上限占各自最高频率百分比的较小值。该百分比不代表 CPU 使用率。 |
| `cpu0_cooling_state`、`cpu1_cooling_state`、`gpu_cooling_state` | 温控要求从各自最高频率往下调的档数，0 表示未降档。各档频差不等。 |
| `gpu_thermal_limit_mhz` | GPU 温控请求上限，0 表示未要求限频或无可用档位。与策略上限分列，不能证明硬件已执行。 |
| `system_w`、`external`、`charging` | 整机估算负载（W）、外部供电、充电中。布尔值 1 表示是，0 表示否。负载取自 `PowerTelemetryData.SystemLoad`，不能用充电器额定瓦数代替。 |
| `cpu0_mhz`、`cpu1_mhz`、对应的 `_ceiling_mhz` | 两簇当时报告的频率和上限（MHz）。单点频率不能说明持续负载。 |
| `policy_lpm`、`thermal_lpm`、`lpm_agreement` | 策略和温控模块各自收到的低电量状态。两者均开启显示 on，均关闭显示 off。切换时可能短暂 mismatch，持续不一致再检查策略传递。两者一致也不能证明实际功耗已下降。 |
| `gpu_policy_limit_mhz` | 策略请求的 GPU 上限，0 表示该策略未要求限频。实际频率与其他温控限制需另查。 |
| `suspends`、`sleep_aborted`、`sleep_cancelled`、`sleep_total_ms`、`usb_wakes` | 本次开机以来的休眠尝试次数、中止次数、取消次数、累计休眠毫秒数和 USB 唤醒次数。尝试次数包含中止和取消。 |

[0098](thermal-readings.md) 在普通轮次要求两簇均有读数才发布 CPU 峰值。旧驱动即使只有一簇读数也可能给出 `cpu_c`。对照时先看 `cpu0_c` 和 `cpu1_c` 是否都有值。临界状态的汇总值是保护阈值，脚本仍会隐藏。

数据按服务先后读取，驱动可能保留上次有效读数。缺失或类型不符显示 `unknown`。退出码 2 表示参数、系统不适用或未读到温控驱动的温度。单次读数无法判断热源或设备安全。

### 温控警告与黑屏

[本分支的温控映射](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/ThermalEnvelope.h#L287-L302)把状态 0、1、2、3 依次映射到警告值 0、5、5、10。两个中间状态共享同一个值。[驱动先写入注册表，再尝试通知电源管理](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/Sm8750Thermal.cpp#L384-L398)。快照只能证明驱动发布的值，不能确认通知成功或 `powerd` 的处理结果。临界状态下即使警告为零，仍按状态 3 处理。

[拯救者 Y700 的修改](https://github.com/chenyuhao0628/legion-y700-gen4-macos/commit/87ba5c8fcb26cb1b17940f7b238c03629d0e34df)记录了 macOS 27.3 下因紧急睡眠而无法亮屏的案例。该项目将警告固定为零。OPD2409 尚无同条件证据，本仓保留警告、降频和关机保护。若已有黑屏前后的记录，可比对警告、热状态、休眠计数与同一时段的 `Cannot sustain full wake due to emergency sleep` 日志。不要为复现主动升温或阻止系统休眠。

## 远控时的 CPU 占用

[上游 #1055](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1055) 报告一加平板 2 Pro 使用 ToDesk 时持续高负载，退出后恢复。报告中的 105°C 没有注明传感器，也未附各进程占用。尚无法判断是应用、视频解码还是显示合成导致，更不能直接推算 OPD2409 的机身温度。

仅限已有项目版 macOS 且设备温度正常时，在日常使用中按需读一次。若出现过热，请先停止任务，不要等待采样或重新复现。无需为检查安装远控软件。

```sh
sh pad-thermal --cpu
```

该选项在普通温度快照前执行一次 `ps -A -ww -o pcpu= -o rss= -o comm=`。只汇总下表的固定分组，既不请求命令行参数，也不输出原始名称、路径或进程号。

| 前缀 | 匹配范围 |
| --- | --- |
| `todesk` | 可执行文件名恰为 ToDesk，同名实例求和 |
| `windowserver` | WindowServer，包含整个桌面的显示工作 |
| `vtdecoder` | VTDecoderXPCService，可服务多个应用，进程内解码不在此列 |
| `kernel` | kernel_task，不能据此推断特定驱动的耗时 |
| `mtlcompiler` | MTLCompilerService，Metal 编译服务 |
| `loginwindow` | loginwindow，包含登录和锁屏相关工作 |
| `corebrightnessd` | corebrightnessd，自动亮度和色彩调整 |
| `perfpower` | PerfPowerServices，系统性能和电源服务 |
| `controlcenter` | ControlCenter，控制中心 |
| `logd` | logd，系统日志服务，包含其他应用产生的日志负载 |
| `other` | 其他可见进程，包括名称不同的辅助程序 |

`_processes` 为匹配数。`_cpu_pct` 取自系统的进程 CPU 估计值，100% 约为一个核心，多核工作可超过 100%。例如两条合成数据 195.7 和 10.1 合计 205.8%。未匹配时输出 0 个进程和 `unknown`，与已匹配到 0.0% 有区别。若读取失败或行不完整，整组进程数据不输出，保留可读的温度字段，退出码为 2。

`other_max_cpu_pct` 是同一次 `ps` 中 `other` 组里单个进程的最高 CPU 占用。同名进程分开比较，表中单列的进程不参与。没有其他进程时为 `unknown`，全部空闲时为 `0.0`，多核负载可以超过 100%。例如 `other_cpu_pct` 同为 84%，80% 加 4% 时最高值为 80%，两个 42% 时最高值为 42%。

[上游 #1167](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1167) 报告 OPD2413 在 v1.1.0 上用 Marco Movie 打开视频时卡死，主进程 CPU 占用 75–87%，主线程采样集中在 Flutter 的 RunLoop 回调。这个匿名指标可判断负载是否集中在一个进程，无法识别应用、定位线程，或证明 GPU 或软件解码导致卡死。

`mtlcompiler_max_rss_kib` 是本次采样中单个 MTLCompilerService 最大的常驻内存（KiB）。没有匹配时为 `unknown`。多个进程可能共享内存页，因此不累加。该值不能代替整个任务的峰值或独占内存。

[上游 #1020 的 v1.0.1 对照](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1020#issuecomment-8172215123)记录了一次 2,207,740 KiB 的 RSS 读数，测试程序随后按预设的内存阈值停止。[#997](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/997)报告开盖后锁屏卡住时 loginwindow 持续占用一个核心。两者均来自 OPD2413。分组是为了在相同时间观察编译、锁屏和合成负载，不能据此判定某个进程导致发热。

### 自动亮度与亮屏功耗

[上游 #1184](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1184) 报告 OPD2409 16+512 在 v1.1.0、144 Hz、自动亮度开启时，照度读数波动，以上四项服务与显示合成同时活跃。报告中的 6.0–8.6 W 包含前台应用和 GPU，不能整笔归给自动亮度。已有系统的对照应保持环境光、实际屏幕亮度、刷新率、外电状态和前台任务尽量一致，交替开启和关闭自动亮度，稳定后分别取多次快照。比较同一脚本版本的数据，旧版将这四项计入 `other`。

`sm8750-sensors-seq` 在[方向、光感有效性、照度或色温变化](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/sensors/Sm8750Sensors/SensorsStream.c#L95-L139)时都可能递增。[光感服务另有派发条件](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/sensors/Sm8750Sensors/Sm8750Sensors.cpp#L654-L675)，不能用序号差推算 HID 事件数或面板刷新率。

在已经运行项目版 macOS 的设备上，可在画面稳定后取一次只读对照。保持内屏点亮，不拖动亮度滑块。两次快照之间等待 10 秒，各服务按顺序读取一次。对照前后的 `--cpu` 可观察亮度服务占用与整机功耗。

```sh
sh pad-thermal --brightness
```

| 增量 | 能说明什么 |
| --- | --- |
| `brightness_swaps_delta` | [内屏成功交给背光服务的亮度变化](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/display/NativeGopDisplay/NativeGopDisplay.cpp#L2152-L2184)。相同的定点亮度值会跳过，手动调节也可能计入。 |
| `backlight_request_delta` | [背光工作线程公布的请求序号](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/board/erhai/backlight/Backlight.cpp#L187-L202)变化。[相同硬件目标可以合并](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/board/erhai/backlight/BacklightLogic.h#L37-L51)，电源变化也会递增序号。不能换算成 I²C 写入次数。 |
| `light_samples_delta` | [光感流接受的有效样本](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/sensors/Sm8750Sensors/SensorsStream.c#L460-L475)，不要求照度变化。 |
| `dpu_frames_delta`、`dpu_flips_delta` | [内屏帧计数和显示缓冲区切换计数](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/display/Sm8750Dpu/DpuFlip.cpp#L1067-L1083)。驱动默认约每 10 秒发布一次，空闲时可能停更。零增量也可能是两次读到同一份数据，不能直接除以 10 当作帧率。 |

例如模拟输入中，亮度交接增加 1,280 次，背光序号只增加 22，光感样本增加 100。这个组合说明业务层调用与硬件目标更新可以相差很大。若关掉自动亮度后前者和相关进程占用都明显下降，再核对多轮功耗差异。样本不会自动记录开关状态，不能仅凭计数判断发热原因。

对照期间也要保持键盘盖连接状态一致。[上游 #941 的后续记录](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/941#issuecomment-8250510952)显示，OPD2413 在两次吸附时都收到了 F14 键盘报告，即使关闭自动亮度也可能降亮度。这与 #1184 中未连接键盘盖时的持续变化要分开分析。[Pad Mini #489](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/489) 处理 OPDTouchControl 的偏好持久化，也无法解释同一会话内的连续变化。

[Pad Mini #490](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/490) 根据 OPD2515 的 TCS3720 约一秒一次的实测样本，提亮等待 1.5 秒，变暗等待 2.5 秒。本分支[按变化接收光感事件](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/sensors/Sm8750Sensors/SensorsStream.h#L5-L12)，10 Hz 是加速度计的请求频率。需要先量出 OPD2409 的遮挡时长和背光往返次数，再决定是否延迟。可参考其在睡眠、手调和停流时取消待处理目标的测试。[Mini #492](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/492) 记忆不同光线下的亮度上限，无法直接解释静止时的高频更新。本轮均未移植。

仅选择唯一的内屏。内屏亮度计数缺失、倒退、越界或无法区分显示器时，退出码为 2，不输出部分结果。旧驱动或首次成功交接前可能没有该计数。其他计数缺失、倒退或超出精确范围时各自显示 `unknown`。中途切换显示模式、息屏或重启服务会影响对照，应丢弃该组数据。

可对照正常使用和任务结束后两份读数中的 `cpu_c`、`skin_c`、`system_w` 和降频档位。进程估计可能滞后，温度也由驱动异步刷新。进程名不能证明调用关系，单次数据不能证明软件解码或线程空转。若已有结束会话的日志，还可以[核对视频拷贝量](#离线统计解码拷贝)。

## 带线重启后显示 USB 5 W

[上游 #979](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/979) 报告同为 OPD2409 12+256 的设备在带线重启后不再显示闪充，未附协议或功率数据。仅供已运行项目版 macOS 的设备使用。无需为此刷机、反复重启或插拔。正常使用中若遇到该现象，可将一次正常快充和一次异常状态的输出作对照。尽量使用同一线材、充电器和相近电量、温度、屏幕负载。

```sh
sh pad-thermal --charge
```

| 读数 | 如何解读 |
| --- | --- |
| adapter_w、input_mv、input_ma、input_w | 第一项是系统报告的适配器瓦数，可能取自额定值、协商上限或默认值。其余为输入侧的毫伏、毫安和驱动估算瓦数，可能使用电荷泵数据。没有有效遥测、未接外电或电压电流非正时，脚本不据此判定输入瓦数。 |
| path、path_reason、usb_adapter_type | 驱动路径 0 为基础供电，1 为固定 9 V，2 为电荷泵，3 为 PPS，4 为 QC 9 V。后两项是策略原因和固件类型原始编号。路径 0 不能单独证明协商失败。 |
| usb_input_limit_raw、pump_open_timeouts、pump_close_timeouts | 固件的输入限流原值和电荷泵开关累计超时次数。无效限流哨兵显示为 unknown。不能用限流值推算实时电流或功率。 |
| contract_backoff_ms、svooc_backoff_ms | 前者为普通升压退避，后者为 [0097](charge-probe.md) 新增的 SUPERVOOC 退避。均为上次驱动决策时的剩余毫秒数。零不保证立即重试。 |
| svooc_evidence、brick_id_tried、svooc_reserved | [0097](charge-probe.md) 新增。依次表示保留了对端应答或供电证据、尝试过 BrickID 探测、为重试预留了路径。旧版缺字段时显示 unknown。 |
| last_path、last_path_reason、last_peak_mw、last_duration_ms | 上次结束的充电会话中曾达到的最佳路径、最近记录的异常或回退原因、输入峰值毫瓦和持续毫秒数。路径、原因与峰值可能来自不同时间点。 |
| contract_known、contract_mv、contract_ma、connector_known | 已知的协议值是协商参数。未知时不沿用旧值。私有闪充可能没有可用的 PD 合约。 |
| ucsi_age_at_refresh_ms、ucsi_error、ucsi_timeouts、ucsi_quarantined、ucsi_relinks | 状态时间距驱动上次刷新相差多少毫秒、带符号错误码、累计超时、隔离状态和重连次数。时间差不代表距现在的时间，重启会重置计数。 |
| channel_up、charger_service_ready | 分别表示 PMIC 通道在线、充电服务就绪。通道在线时服务仍可能不可用。[0101](charge-hold.md) 在服务离线时撤销充电 CPU 请求。缺字段时显示 unknown，单次快照无法确认状态切换的顺序。 |
| charge_cpu_assertion | 0049 起，1 表示充电驱动持有阻止 CPU 深睡的请求，便于监控电池温度和充满状态。0 仅表示它自己未持有，其他服务仍可能阻止休眠。旧驱动或属性缺失时显示 `unknown`。 |
| held、suspended、charging | 分清策略保持、暂停输入和实际充电状态。电池接近充电上限时，低输入可能符合预期。 |

[上游 #1174](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1174) 的当前路径为 0，但上次路径为 2，输入峰值为 25556 mW。不要将这笔峰值归入本次。按本分支模型，类型 9 可能是数据口。若探测未获应答，即便等待结束也可能不再探测。原因 8 可能在未确认应答时持续出现，原因 9 也可能来自 PPS 回退。上述读数无法判断充电器、线材或驱动哪一环出错。

脚本顺次各读一次 ErhaiPower 和 AppleSmartBattery。两组数据可能跨越一次状态切换。缺值显示 unknown，两项服务均缺关键字段时返回 2。诊断不会提高电流、重置协议或改变温控。数据来源见 [ErhaiPower.cpp](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/power/ErhaiPower.cpp#L382-L448) 和 [PowerSourceMap.h](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/power/PowerSourceMap.h#L78-L104)。

## 蓝牙收发与线程空转

已安装项目版 macOS 且设备温度正常时，可在日常使用中执行一次。无需刻意制造高负载。

```sh
sh pad-thermal --bluetooth
```

脚本只读两次 Sm8750Bluetooth 属性，中间静默等待 10 秒。输出收发字节增量 `bt_rx_bytes`、`bt_tx_bytes`，中断计数增量 `bt_irqs`，接收空间不足次数增量 `bt_backpressure` 和数据流重新同步次数增量 `bt_resyncs`。属性缺失、类型不符或计数倒退时不输出部分结果，退出码为 2。

[蓝牙线程](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/bluetooth/Sm8750Bluetooth.cpp#L1185-L1209)在处理工作时最多每 5 秒发布一组统计。各项可能异步变化，休眠、空闲或卡住时也可能沿用旧值。全零只表示两次读取没有看到增量。收发增长而中断不变也可能是持续处理数据，不能据此认定线程空转。背压计数统计读取尝试，同一批数据可能重复计数。详见 [0053 的复现条件](bluetooth-and-reserve.md)。

[0083 的回放](bluetooth-scan.md)确认，第二条扫描命令有时必须等前一条命令的应答。这时即使主机队列里还有数据，线程也可以等待中断。现有计数没有单独记录这种等待，不能用收发字节数或中断次数计算节电量。

## GPU 空闲时的定时检查

[补丁 0038 的模拟测试](gpu-slumber.md)中，GPU 入睡后发生一次限频变化，五秒内定时调用服务线程的次数从 9 次降到 5 次。启用屏幕休眠规则时仍按原时序检查亮屏。这里统计的是线程调度，不能据此推算平板深睡次数、温度或续航，也没有验证播放视频时的高频问题。

## 息屏播放日志

[scripts/screen-off.py](../scripts/screen-off.py) 只读已有文本。使用与 [#657](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/657) 相同的摘录格式，从关屏开始，到首次亮屏或该次启动内最后一条观测结束。示例省略了应用名和其他内容。

```text
21:42:33 pmset Display is turned off
21:42:45.737 kernel (Sm8750Gpu) gpu wake after 3760 ms asleep
21:43:06.773 kernel (Sm8750Gpu) gpu idle -> slumber after 4000 ms quiet
21:43:08.932 end of excerpt
```

保存为 `excerpt.txt`，执行 `python3 scripts/screen-off.py excerpt.txt`。每行使用同一天的时分秒，可带 1 至 6 位小数。跨午夜时每行都加日期，例如 `2026-12-29 23:59:59.990`。工具不直接解析完整的 macOS 日志归档。乱序、重复关屏、出现 `kern.boottime`、亮屏后还有记录或时间格式不一致会退出 2。

示例的 `observed_ms` 为 35932，关屏记录只有秒精度。最近一次 GPU 事件为 `slumber`，距末条记录 2159 ms。若随后出现 `wake`，间隔改从该次唤醒算起。没有事件时两项为 `null`。末行若为 `pmset Display is turned on`，则 `end` 为 `display_on`，否则为 `last_record`。只输出时长、次数与事件类别。末条日志可能早于故障，GPU 休眠也不等同于系统深睡。

### 为什么息屏时只看到一条 GPU 唤醒

[驱动筛选逻辑](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Idle.h#L21-L28)分别为休眠和唤醒计数。每种事件只单独打印前 8 次及第 10、100、1000 次等。[周期报告](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/f54fbf6c57a8a744725562eb211d82712d6c9869/drivers/soc/gpu/Sm8750Gpu/adreno830/Adreno830Start.cpp#L1801-L1826)至少间隔 60 秒，只有发生过转换才会打印。v1.0.1 和 v1.2.0 的打印规则一致。

例如在已发生 8 次唤醒后，下面的合成片段只有一次唤醒明细。

```text
21:42:33 pmset Display is turned off
21:43:10 kernel (Sm8750Gpu) gpu wake after 200 ms asleep (#10)
21:43:40 kernel (Sm8750Gpu) gpu idle last 60 s: slumbers 4, wakes 4, longest wake 2.415 ms
```

- `gpu_wakes` 和 `gpu_slumbers` 只统计明细。示例里分别是 1 和 0。`last_gpu_event` 也是最后一条明细，不能推断最终电源状态。
- `gpu_idle_reports` 按打印顺序列出各周期。示例中 `at_ms=67000` 表示报告距关屏 67 秒，`window_s=60` 是驱动报告的整秒时长，`slumbers=4`、`wakes=4`，最长唤醒耗时 `longest_wake_us=2415`。没有唤醒的周期该值为 `null`。
- 周期可能跨过关屏时刻，也可能已包含同一条明细。不要把两组次数相加，不能把周期内所有活动归为息屏活动。空列表只表示没读到汇总。汇总格式不完整、数值超出范围或两条汇总时间相同时退出 2。

## 待机前后对照

仅在已经运行项目版 macOS、设备温度正常时使用。拔掉不需要的外设，执行一次命令。看到提示后正常锁屏，下次主动唤醒并解锁后，回到原终端按回车。脚本只读两次 `machdep.sm8750_sleep`，中间等键盘输入，不设置定时唤醒，不阻止系统休眠，也不保存日志。重启或关闭终端会结束这次对照。

```sh
sh pad-thermal --standby
```

结果均为两次读取之间的增量。先记下大致锁屏时长，再按下表判断。

| 现象 | 能判断什么 |
| --- | --- |
| `sleep_attempts=0` | 内核没有记录新的休眠尝试。锁屏、显示器熄灭和系统休眠是不同状态。先核对是否有播放、下载等活动。 |
| 尝试次数等于 `sleep_cancelled` 与 `sleep_aborted` 之和 | 所有尝试都被取消或中止。例如合盖后立即开盖可能取消休眠。不能把这段时间算作 USB 唤醒。 |
| `sleep_ms` 明显短于锁屏时长 | 内核只在部分时间记录到休眠。对照唤醒原因和使用情况，排查入睡延迟或过早唤醒。 |
| `usb_wakes` 在空口反复增加 | 对照外设与电源变化，参考 [#787](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/787)。`power_key_wakes`、`lid_wakes`、`volume_down_wakes`、`timer_wakes`、`irq_wakes` 和 `keyboard_wakes` 分别统计电源键、开盖、音量减、定时器、其他中断和键盘。主动唤醒也计入。 |
| `sleep_ms` 较长，`cxsd_ms` 和 `ddr_ms` 却很短 | 后两项是 RPMh 记录的 CX 电源域和内存低功耗状态累计时长增量，另列 `aosd_ms`。可作为检查深层省电状态的线索。各项可重叠，也涵盖锁屏前和唤醒后的活动，不能相加或直接换算成功耗。 |

休眠未启用、主要计数缺失、倒退或与尝试次数不符时，脚本退出 2，不输出区间结果。每个 RPMh 域同时报告进入次数（`aosd_entries`、`cxsd_entries`、`ddr_entries`）和时长。任一读数缺失、重复或回退，该域的两项都显示 `unknown`，其他域仍可对照。例如进入次数从 5 变成 4 时，累计时长从 1.999 秒变为 2.500 秒也不能报告新增 501 毫秒。脚本不测电流，不能定位具体耗电应用。

上游 v1.0.0 的 [XNU 休眠入口和报告](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/kernel/patches/xnu-12377.121.6/sm8750/k27/0062-k27-sm8750-sleep-1-macOS-s-system-sleep-as-suspend-to.patch#L1031-L1037)分别维护尝试次数和累计时长。[取消路径](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/kernel/patches/xnu-12377.121.6/local/arm64-harden-s2idle-pon-kbd-wake-and-lid-reopen-cancel.patch#L162-L173)在次数增加之后执行。脚本读取唤醒结果中的 `cancelled`，不重复加上驱动的取消请求或被拒次数。[RPMh 统计](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/kernel/patches/xnu-12377.121.6/sm8750/k27/0061-k27-sm8750-cpuidle-N-the-idle-loop-s-WFI-becomes-a-PS.patch#L328-L371)已由内核换算为秒和毫秒。

### 深睡条件与取消请求

- `llcc_reads` 和 `llcc_reserved` 分别统计内核实时检查 LLCC 缓存保留条件的次数和其中满足条件的次数。若前者大于后者，说明至少一次读取时不满足该条件。驱动映射不可用也可能出现这种结果。两项均为零表示没有新增检查。只提供静态启动读数或计数不一致时显示 `unknown`。
- `driver_cancel_refused` 统计[内核拒绝的取消请求](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/kernel/patches/xnu-12377.121.6/local/arm64-honour-a-driver-s-sleep-cancel-without-a-boot-argument.patch#L86-L96)，例如请求到达时取消窗口已关闭。它不会增加 `sleep_cancelled` 或任何唤醒计数。

[默认配置](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/tools/build#L1082-L1102)将正常空闲上限设为 cl5，系统休眠上限设为 ss3，并启用 LLCC 实时检查。内核在[准备休眠及评估 ss3 时](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/kernel/patches/xnu-12377.121.6/sm8750/k27/0064-k27-sm8750-llcc-island-live-1-and-sm8750-sleep-cancel-1.patch#L452-L467)都可能检查缓存条件，不能将读数直接换算成深睡次数。

### 离线核对每次唤醒

若已有同一次开机的纯文本内核日志，可在电脑上用 [sleep-wakes.py](../scripts/sleep-wakes.py) 分析。无需连接平板或重新采集。用 `-` 代替文件名可从标准输入读取。

```sh
python3 scripts/sleep-wakes.py sleep.log
```

只汇总 [v1.0.0 与 v1.0.1 格式相同的完整唤醒行](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/kernel/patches/xnu-12377.121.6/local/arm64-drain-IPCC-doorbell-in-s2idle-without-waking-and-count.patch#L187-L209)。不回显原文、时间戳、路径或休眠序号。

| 字段 | 如何解读 |
| --- | --- |
| `completed`、`wake_reasons`、`wake_irqs` | 每条完成记录计一次。仅在最终原因为中断时按编号汇总，不能单凭编号认定某个外设有故障。 |
| `sleep_ms_by_wake_reason` | 每个最终唤醒原因对应的最短（`shortest`）、最长（`longest`）和累计（`total`）休眠时长，单位毫秒。所有中断归在 `irq` 下，编号另见 `wake_irqs`。 |
| `usb_wakes_by_pre_sleep_notice` | 只对 USB 唤醒分组。按同序号入睡前最后一条已识别的 Sm8750Dwc3 通知，分为 `detach`、`override_set` 和 `unknown`。缺入睡行、序号不匹配或没有通知都归入未知。每次唤醒或取消后重新统计。 |
| `sleep_activity` | 分列轮询、处理器间中断、伪中断和 IPCC 活动。[RTC 看门狗维护](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/kernel/patches/xnu-12377.121.6/local/arm64-feed-the-s2idle-watchdog-from-the-PMIC-RTC-alarm.patch#L153-L165)可以计入轮询。内核处理 IPCC 信号后可继续休眠。 |
| `by_level_limit` | 按本次休眠上限分组。`sleep_ms` 是该组完整休眠时长之和。`entries`、`denied`、`rejected` 仅统计引导核对应档位。`cycles_without_entry` 记录该档进入次数为零的周期，其他较浅档仍可能生效。 |
| `sequence_gaps` | 相邻完成记录之间跳过的序号数。中止、取消或缺日志都能造成间隔。不能补推缺失的原因和时长。 |

例如两条合成记录分别由 USB 和中断 274 唤醒，各记录 4 次 IPCC 活动。结果为 2 次唤醒和 8 次 IPCC 活动。无法识别的唤醒行、重复或倒序的序号会导致退出码 2，不输出部分统计。日志不包含可靠的开机标识，也无法检测首尾丢失。

例如合成日志中三次休眠分别在 1.160 秒、26,039.351 秒和 5.320 秒后由键盘唤醒。工具给出的最短时长为 1,160 毫秒，最长为 26,039,351 毫秒，累计为 26,045,831 毫秒。这里统计的是唤醒前整个休眠周期，不能据此判断是否为误触，也不能将整段耗电归给键盘。

同一次入睡可能产生多条内核日志。工具允许在 CPU 入睡行之前出现同序号的 LLCC 读数，在其后出现 SoCCP、RPMh 和多行 SMEM 诊断。此前这些行会清掉已记录的拔线通知。序号冲突、取消和中止仍会断开关联，缺少匹配的 CPU 入睡行时归入 `unknown`。

[上游 #787 的 OPD2409 摘录](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/787#issuecomment-8177453367)显示入睡前有 `USB-C detach 2 (UCSI)`，第 12 次休眠持续 10793 ms，最终原因为 USB。工具归入 `detach` 一次。该通知来自[设备模式对端口的观察](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/usb/Sm8750Dwc3/Dwc3Gadget.h#L383-L401)，未记录通知距入睡的时长。`override_set` 包含端口状态未知时重新启用覆盖的情况。两者都不能用来确认有人插拔线缆。

[内核策略回放](../tests/power/usb-wake.c)使用实际补丁序列生成的头文件，覆盖 65536 对端口状态字节、首次读取失败和中途读取失败。两次都未置连接位的 16384 对均未唤醒。开始接收外部供电、停止向外供电均能产生同一唤醒原因。该报告缺失休眠中相邻两次 PMIC 读数，不能判断触发路径，暂不改变唤醒策略。

### 只有 pmset 日志时

从同一次开机的 `pmset -g log` 文本中取连续片段，保留带日期、时区的完整 `Sleep`、`Wake` 和已有的 `WakeDetails` 行。在电脑上运行以下命令。

```sh
python3 scripts/sleep-wakes.py --pmset pmset.log
```

工具只统计由 `piano.*` 直接唤醒的配对记录。按时区计算起止时间差，必须与入睡行标出的秒数相等。若有 `WakeDetails`，其时间和原因也要吻合。截断的配对、时长不符、重复唤醒、取消、`DarkWake` 或跨启动标记会使本次分析失败，退出码为 2。时间取整或校时也可能造成不符，保留原文供复查。工具无法检测整段被删掉的记录。

[上游 #1117](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1117) 的 OPD2413 日志得到 `source=pmset`、`pairs=1`、`wake_reasons.usb=1`，`sleep_seconds_by_wake_reason.usb` 的最短、最长和累计均为 12 秒。睡前断言、定时唤醒请求、Wi-Fi 驱动应答延迟和 `WakeTime` 都不参与计数。同一轮内核和 pmset 记录不能相加。只分享汇总，原文可能包含应用名、设备信息和日程。

[一位 OPPO Pad 4 Pro 16+512 用户](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1117#issuecomment-8208935758)也反馈了 `piano.usb`，没有附上独立的时长或端口数据。[后续 OPD2409 实测及回放](thermal-feedback.md#opd2409-拔线后的供电方向)已定位两次无 VBUS 时的供电方向切换。仍不能推断 12+256 版本的发生率。

## 双簇频率驻留对照

[上游 #1106](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1106) 尝试减少普通线程交接时的额外提频。下游保留现有调度策略，增加[离线分析](../scripts/cpu-residency.py)。它回答两个问题。Perf 和 Prime 各自有多少采样时间停在最低频率？这段时间里，调频目标更新了多少次？

只在已有项目版 macOS、设备温度正常时使用。不需要为此刷机或增加负载。以下示例在同一次开机内、相同亮度和电源设置下，记录一段正常使用。原始文件保留在本地，可能含设备和服务标识。

```sh
ioreg -a -r -c Sm8750Thermal -d 1 > before.plist
sleep 10
ioreg -a -r -c Sm8750Thermal -d 1 > after.plist
```

在电脑上运行 `python3 scripts/cpu-residency.py before.plist after.plist`。只分享输出的汇总。可用另一对快照对照任务结束后的同长度空闲期。

- `perf` 和 `prime` 分别对应 cpu0 和 cpu1 两个频率域。按原始档位先求差，同频再合并。`min_pct` 是最低频率的毫秒数除以该簇自己的 `sampled_ms`。例如两个同为 384000 kHz 的档位各增加 2 和 3 毫秒，其他档位增加 5 毫秒，最低频率占 50%。
- `level_changes` 是目标档位更新次数，`csw_updates` 记录上下文切换路径的更新，不能相加。`input_boosts` 统计整机输入提频请求，不代表实际升档次数。计数不区分普通线程和交互线程。
- [驱动](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/thermal/Sm8750Thermal.cpp#L494-L545)按上次有效读数估计驻留。短时切换可能漏采，两簇累计时长可以不同。低频占比不能代替 CPU 空闲或深睡时间，也不能直接换算功耗。结合相邻的温度和整机功率快照判断。
- 一个端点处于临界温度、SCMI 读数异常、频率表或更新间隔改变、低电量模式不同、任一计数回退或任一簇无新增驻留时，工具返回 2，不输出部分结果。两次读取无法排除中途重启、状态临时变化或采样缺口。

## 唤醒前后逐核对照

[离线工具](../scripts/cpu-idle.py)读取同一台 OPD2409 在同一次开机内的两份 `sysctl -n machdep.sm8750_cpuidle` 纯文本输出。仅适用于已有项目版 macOS 的设备，不能分析 ColorOS。在电脑上运行以下命令。

```sh
python3 scripts/cpu-idle.py before.txt after.txt
```

要判断唤醒后空闲行为是否改变，可在睡眠前、唤醒后分别留出等长的静置窗口，各用一对快照。保持屏幕、外设与供电一致。跨锁屏的一对快照还包含系统睡眠和解锁操作，不能单独说明唤醒后的状态。用 [待机前后对照](#待机前后对照)另查实际睡眠时长。

- `entries` 列出每个核心进入 wfi、ret、cl5、ss3 的次数增量。cl5 和 ss3 涉及整个簇或系统。某一级只在第二份报告中出现时标为 null。内核报告的驻留百分比经过取整，工具不对两个百分比相减。
- `denied` 表示更深的请求被拒后回到单核请求，`rejected` 表示最终请求失败，`newly_disabled` 只列本次新增的停用档位。[当前内核策略](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/kernel/patches/xnu-12377.121.6/local/arm64-keep-a-cpuidle-level-through-pending-wakeups-drop-it-o.patch)只在参数无效时停用该档。通过复位向量恢复的次数 `reset_resumes` 不代表整机重启次数。
- `levels` 和 `latency_limits_us` 分别列出前后两次的空闲级别和退出延迟上限。4294967295 表示没有额外的延迟约束。存储、充电和安全固件调用都可短暂限制深睡，仅凭两个端点无法判断哪个驱动持续持有请求。
- `boot_irq_periods_us` 单列两个端点的启动簇中断周期。例如 `[8333, null]` 表示第一份报告有约 120 Hz 的周期约束，第二份没有该字段。旧内核也不输出这个字段，不能据此断言中断已停止。周期约束与 `latency_limits_us` 可以同时存在，且都无法还原区间内的持有时长。

[上游 #1259 的新版](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/995f5ef0aa31df53333f495de4dfea6cd1975f8c) 给周期请求单独分配槽位。[维护者已关闭 #1178](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1178#issuecomment-8258731914)，上轮的[重复定义](storage-boost.md)对应旧方案。提取新版内核补丁内的 `sm8750_pm_policy.h`，配套运行同一提交的 `tests/kernel/test_cpuidle_level.c`，ASan 和 UBSan 检查通过。在其模拟条件下，120/144 Hz 时启动簇最多进入 ret，另一簇仍可进入 cl5。90 Hz 时周期允许更深的空闲等级。该测试未覆盖本分支的 LLCC 检查、真实面板和退出延迟。新版使用不同的内核补丁路径和显示接口，本次只支持读取报告，未改内核调度。

[内核输出格式](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/kernel/patches/xnu-12377.121.6/sm8750/k27/0061-k27-sm8750-cpuidle-N-the-idle-loop-s-WFI-becomes-a-PS.patch#L640-L713)使用累积计数。缺核、计数回退、工作模式或最高配置不一致时工具退出，不输出部分结果。快照没有开机标识，计数没有回退也不能保证来自同一次开机。已验证合成输入，未验证实机格式、功耗或真实驻留时间。

### 后台读写为何也可能提频

[0088](storage-boost.md) 按进入 UFS 请求路径的核心判断是否为 Prime 增加存储下限。Perf 仍负责设备完成中断。后台线程可能迁核，不能仅凭进程名断定提交簇。对比同一负载时应同时看两簇频点驻留、输入加速次数、吞吐和等待时长。[0089](cover-boost.md) 让空键盘和媒体报告不再触发额外输入加速。仍有键按下的报告可能继续提频。

### 44 微秒限制来自哪里

[UFS 请求](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/ufs/UfsCpuQos.h)和[超级闪充电荷泵](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/board/erhai/pump/ErhaiPumpCpuHold.h)都可以把 CPU 空闲退出延迟约束到 44 微秒。内核报告所有请求中的最小值。两个请求同时存在时，其中一个释放后仍可显示 44。SCM 调用可以临时将上限收紧到 1 微秒。充电驱动的 `charge_cpu_assertion` 则影响系统能否入睡，和这里的空闲退出延迟分开判断。

[主机回放](../tests/power/run-idle)编译固定内核补丁中的请求分配和释放代码，使用实际 UFS 和电荷泵头文件，以模拟时钟替代硬件。两种申请顺序、两种释放顺序分别对照正常计时与睡眠清理，共八组。第二次存储操作结束后重新计满 10 毫秒，旧回调不会提前释放。模拟睡眠则立即归还，检查迟到的回调不会再申请。另测全部请求槽占满后恢复。临时删掉 UFS 的释放调用时，剩余请求数量断言会失败。

回放按 XNU 补丁清单重建两个选档策略头，将实际请求上限交给内核函数。模拟所有核心空闲、期限充足、缓存已保留，系统休眠上限为 ss3。44 微秒低于两簇进入 ret 所需的退出延迟门槛（129 和 130 微秒），两簇只能选择 wfi。上限为 129 微秒时，能效核可以选择 ret，性能核仍选 wfi。最后一项限制释放后，两簇都可选 ss3。缓存条件不足则回退至 cl5。把测试输入临时改为始终无限制会触发断言。

这项测试没有运行真实中断、调度器或充电握手，也没有重建 XNU。没有证据表明应移除 44 微秒限制或关闭充电监督。

## 已核对的代码和证据

[Pad Mini #351 的更正](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/issues/351#issuecomment-8173736414)记录了 51 分钟静置期内零条 ICC 错误。Spotlight 或 Siri 触发显示动态范围变化时出现短时突发。另在两小时的日志中，48,876 条错误中的 48,832 条与亮度提交发生在同一秒。P3 开关两种状态都有错误，未复现发热。详见[跨机型判断](gpu-and-installer-review.md#兄弟项目)。

[上游在 #1022 的回复](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1022#issuecomment-8156294212)确认 CPU 118 °C 和 GPU 105 °C 是芯片降频点，机身读数来自靠近外壳的主板热敏电阻，目前只用于显示。降频档位大于零表示控制器已请求降频。维护者尚未在真机上触发 125 °C 临界保护，不能把它作为可安全运行的目标温度。

- [#534](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/534) 是 OPD2409 16+512 的 v0.14.1 报告。CPU 峰值 103°C，某次面板同时显示 CPU 98°C、机身测点 55°C、电池 35°C、整机 18.8 W。缺少同条件对照，不能据此认定充电、刷新率或某个驱动是主因。
- [#1022](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1022) 是 OPD2413 16+512 的单次面板读数。未充电时 CPU 106°C、GPU 104°C、机身测点 70°C、电池 46°C、整机约 18 W。缺少前后档位、XO 温度和频率记录，无法确认是否已降频。测试用相同温度配两组模拟控制值，验证脚本能区分两种状态。
- [v1.0.0 板级定义](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/thermal/ErhaiThermalBoard.h#L10-L24)中，CPU 热点取 TSENS0 的 1–12 和 TSENS1 的 1–4，GPU 取 TSENS2 的 1–8。被动降频点分别为 118°C 和 105°C。XO 的 88°C 和 90°C 两级保护及温度回落时的滞后也会影响档位。[机身热敏电阻](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/thermal/ErhaiThermalBoard.h#L59-L61)只做遥测。芯片阈值不能用作安全接触温度。
- [驱动临界分支](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/thermal/Sm8750Thermal.cpp#L547-L648)发现任一 TSENS 达到 125°C 时，要求两簇降至最低档、停放 GPU 并异步请求关机。此时 CPU 热点字段写入的是阈值，常规数据没有刷新。脚本保留热状态、CPU 限速百分比和独立电池读数。未验证真机关机，未改动任何保护或充电参数。
- [上游 6fe42da5](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/6fe42da5) 修复空口误唤醒。原始报告来自 OPD2413。主机测试验证空口角色切换和真实接入状态的判定。现有安装环境构建不重编 macOS 内核，不能让原版 v0.17.0 自动获得修复。尚无 OPD2409 实机功耗、温度或续航对照。

## 进入休眠时的两个时序问题

- [上游 5ad7e1b4](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/5ad7e1b4) 修正 GPU 访问失败后漏通知的问题。最后一个读者退出时，正在等待的线程可能仍等到默认的 100 毫秒时限。这个时限不能换算成每次休眠节省的时间，也不能解释播放视频时的持续高频。
- [上游 3e114314](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/3e114314) 处理手写笔充电升压请求刚发出、还未收到答复就进入休眠的情况。此时驱动也会在同一电源域就绪时请求释放供电。未验证硬件是否实际断电，也未改平板电池的充电策略。

两项修复均已进入 v1.0.0 源码。仅编译安装环境不能更新已安装的驱动。现有采样脚本不能直接观察这两个时序。若已有实机反馈，可补充休眠前是否刚启动、手写笔是否吸附、唤醒是否迟缓。详见[版本与验证记录](upstream-1.0.0.md)。

## 静止画面下的刷新率

上游 [#773](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/773) 报告 OPD2413 在 90 Hz 模式下切换画面时偶有黑闪。亮屏且画面静止时，内部面板原本可将刷新率降到约 30 Hz。上游已修正静止帧整行时序，并减少将正常垂直同步误判为丢失、不再进入静止降刷的情况。这些源码改动需要重新构建并运行显示驱动才会生效。

模拟已覆盖内屏 90、120、144 Hz 模式互切和亮屏静止，以及外接屏的等待边界。尚未实测是否消除黑闪或降低温度。验证时可固定亮度、供电和刷新率，比较静止桌面、滚动窗口、停止滚动后的整机功耗和操作流畅度。不要把亮屏降刷算作系统休眠。

## 播放视频时的硬件解码负载

应用通过 VideoToolbox 使用硬解时，视频处理器（VPU）负责解码，桌面合成还会用到 GPU。[补丁 0040](video-input-demand.md) 修复解码器暂时无空位时重复统计同一输入的问题。两组刻意放在调档边界的主机模拟中，VPU 目标档位从 338 降至 240 MHz，无重试时不变。软件解码不经过此路径。没有对播放器或整机降温效果做实测。

[补丁 0041](video-queued-peak.md) 处理大包归还后仍按历史峰值选档的问题。模拟 60 次提交，仅第一包较大且每包及时归还时，高于 240 MHz 的目标从 60 次降到 1 次。若大小包交替，目标变化会从 1 次增至 60 次，实际切档也会消耗时间和电量。评估时需要同时看档位驻留时间、掉帧和整机功耗。暂停后没有新输入时，这项改动不会主动降档。

排查时先记录播放器与版本、视频编码、分辨率、帧率，以及应用是否报告硬解。比较相同片段时保持亮度、刷新率和供电一致。`pad-gpu` 只能观察 GPU，无法判断解码器是否重试或读取 VPU 档位。

[0063 编码回执与视频处理器空闲](video-reply.md)说明发送阻塞如何延迟编码会话退出，并记录最后一路释放、忙时重排和唤醒的回放。只播放视频不一定经过编码器。

## 离线统计解码拷贝

有现成的单次开机纯文本日志时，在仓库根目录运行 `python3 scripts/video-copy.py 日志文件`。也可用 `-` 读取标准输入。无需连接设备或上传日志。脚本只输出汇总数字，遇到重复会话编号、残缺的统计行、未知拒绝原因或没有完整记录时以状态 2 退出。请勿拼接多次开机的日志，编号没有冲突时无法识别混入的会话。

[驱动](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/vt/Sm8750VideoVTHost.cpp#L701-L706)在工作线程结束时记录 `copy stats`。实时回退消息会合并相同原因，未结束或异常中断的会话可能没有汇总。比较相同内容、相同窗口内已结束的会话时，分别看以下指标。

- `copied_frames` 包括瓦片拷贝等路径，`copy_total_us`、`copy_max_us` 和 `copy_mean_us` 分别为总耗时、单次峰值和总耗时除以拷贝次数。没有拷贝时峰值与均值为 null。
- `zero_copy_frames` 和 `zero_copy_refusals` 是直写帧数和拒绝次数。每个会话只保留最后一次拒绝原因。`sessions_last_refusal_partial` 统计最后一次因末页不完整被拒绝的会话数。

[#1021](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1021) 正文唯一完整汇总记录了 12 次拷贝，共 5032 微秒，平均 419.33 微秒，峰值 554 微秒。直写 0 帧，拒绝 12 次，最后一次为末页不完整。不能将全部 12 次归因于末页，也不能据此判断重启原因或节电效果。

## 播放视频时 GPU 长时间处于高频档

上游 [#929](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/929) 报告 v0.17.0 播放视频时 GPU 忙时约 26%，却经常请求较高频率。该报告没有给出逐帧截止时间，不能据此判定 GPU 一定可以降频。[#925](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/925) 也提到低电量模式下滚动和拖窗变卡。分支保留原有频率策略。

[视频负载对照](video-cadence.md)展示了为什么还需要测量提交间隔和拖动响应。额外绘制能在模拟中增加高频驻留。固定限频也会拖慢后续动画，所以本仓没有设置全局频率上限。

已有上游保存的 GPU 帧记录时，可以[离线核对高频帧的显示期限](video-cadence.md#离线核对已有帧记录)。工具只读取已有文件。

已安装项目版 macOS 且设备温度正常时，可以把 [pad-gpu](../scripts/pad-gpu) 复制到平板，播放日常观看的视频时执行以下命令。无需安装 Python。脚本间隔 10 秒读取两次驱动计数，中间不轮询、不产生测试负载。

```sh
sh pad-gpu
```

在同一应用暂停视频、画面静止后，运行下面的静置对照。

```sh
sh pad-gpu --idle
```

[板级默认值](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/gpu/Sm8750Gpu/board/Sm8750Gpu.cpp#L578-L585)是连续 4 秒没有新工作才尝试让 GPU 休眠。静置模式先静默等待 5 秒，再取相隔 10 秒的两次读数。自定义启动参数、动画或后台提交都可能延后休眠。等待结束不保证 GPU 已经休眠。两次尽量保持屏幕亮度、刷新率、应用窗口和供电条件一致。另用 `sh pad-thermal` 记录相邻时间的整机功耗和温度，记下有无卡顿或追帧。不要把两次瞬时温度之差直接归因于 GPU。

- `gpu_accounted_ms` 是各档累计时间的增量之和。驱动异步计数，若与 10 秒相差很大，先排除系统睡眠和计数更新延迟，再做比较。
- `gpu_busy_us` 给出两次累计读数相减得到的忙时微秒数。即使百分比四舍五入后显示 0.00，或区间没有新提交，也保留这项差值。汇总多个互不重叠、条件相同的区间时，用忙时微秒总和除以计入毫秒总和的 10 倍，得到整体忙时百分比。
- `gpu_busy_pct` 和 `gpu_asleep_pct` 分别表示忙时、零档时间占计入时长的百分比。[0090](gpu-residency.md) 在切换前结算上一段。零档包含恢复、等待恢复锁和设备不可用的时间，不能直接当作断电时间。GPU 醒着时也可能空闲，这两项不必合计为 100%。
- `gpu_awake_ms` 是非零档毫秒数之和。`gpu_awake_busy_pct` 用区间忙时除以非零档时间。例如 10 秒里非零档 2 秒，忙时 0.5 秒，整段忙时占比为 5%，非零档忙时占比约 25%。各档按毫秒取整，忙时按窗口单独结算。没有非零档时间或忙时超过该时间时显示 `unknown`。不能由此换算省电量。
- `gpu_low_busy_us` 统计[结算时处于最低档的窗口忙时](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Dcvs.cpp#L374-L390)。`gpu_low_submits` 只统计[同一批内在低档提交的次数](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Dcvs.cpp#L178-L187)，不含开启新批次的首次提交。两者均为独立计数差，不能据此认定某次提交在低档执行。
- `gpu_awake_vote_mhz` 按各非零档位的驻留时长加权，只说明驱动请求的频率。全程休眠时显示 `unknown`。`gpu_vote_*_mhz_ms` 列出各频率的增量毫秒数。bin 1 有两个 1050 MHz 档位，先逐档检查计数，再合并为一行。
- `gpu_vote_ge_967_mhz_pct` 是请求至少 967 MHz 的时间占全部计入时间的百分比，含休眠时间。967 MHz 仅用于与 #929 对照。最高档低于该值时结果恒为零。
- `gpu_submits` 是提交次数，`gpu_submits_per_s` 按计入时长换算为每秒提交次数。多次提交可能属于同一帧，不能当作帧率。若暂停后忙时和高频档驻留都下降，优先排查播放路径。若仍持续，需对照其他应用、桌面合成和显示状态。
- `gpu_bursts` 统计提交间隔达到[默认 80 ms](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Dcvs.h#L44) 后开始的新一轮工作。它不能当作休眠唤醒次数。`gpu_busy_us_per_submit` 是区间忙时微秒数除以提交数，无提交时为 `unknown`。跨采样边界的工作会影响比值，无法据此确定某一帧的耗时。

[TurnipMetal #56](https://github.com/yzddmr6/TurnipMetal/issues/56) 报告同一视频下 Chrome 和 Safari 分别约有 271、279 次提交每秒，GPU 忙时却为 80.5% 和 26.8%。报告使用 IORegistry 采样。本仓把这两组比例构造成各 10 秒的合成计数，检查脚本能分别读出 8.05 秒和 2.68 秒忙时。对照时请固定视频片段、编码、分辨率和刷新率，分别记录播放与暂停。整机计数包含其他应用和桌面合成，不能由此认定某个浏览器或硬件解码器导致发热。

脚本只读 [GPU 计数器](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/gpu/Sm8750Gpu/board/Sm8750Gpu.cpp#L745-L763)，不保存或输出原始报告。计数倒退、档位表改变、读数缺失或计入时长为零时退出 2，不推算结果。

## 前台动画与 GPU 空闲功耗

[上游 #1170](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1170) 在 OPD2413 16+512、v1.1.0 上让 Codex 前台任务等待 45 秒。打开应用内的「减少动态效果」后，GPU 提交从 230.20 降至 10.82 次/秒，忙时从 37.70% 降至 1.82%，WindowServer 的 CPU 占用从 20.72% 降至 1.78%。整机功耗样本均值从 6.55 W 降至 3.50 W。每组仅 8 个约 4 秒的样本，缺少恢复原设置后的第三组，且没有确认实际刷新率。这些数值不能外推到 OPD2409。

已有三份同机、同版本、互不重叠的 `pad-gpu` 普通模式或 `--idle` 输出时，在开发机离线执行以下命令。三次应使用同一种模式。第一份是原设置，第二份只改变一个选项，第三份恢复原设置。每个文件只放一个完整区间。

```sh
python3 scripts/gpu-compare.py original.txt reduced.txt restored.txt
```

- `a1`、`b`、`a2` 按各自的 `accounted_ms` 计算提交率、批次率、忙时和高频驻留比例。每次提交平均忙时直接使用忙时微秒数和提交数。只使用原始差值，避免显示百分比取整的影响。
- `b_vs_a1_pct` 和 `a2_vs_a1_pct` 分别给出两次相对原设置的百分比变化。忙时从 40% 变为 20% 时输出 -50。基线为零或无法计算时为 `null`。若恢复后的指标仍与首次差异很大，先检查后台活动和采样时段。工具不会判定因果或换算功耗。
- 对照 #1170 比例构造的样本中，提交率下降约 95%，每次提交平均忙时反而上升约 3%。这种情况下优先核对动画和桌面合成。各计数独立刷新，跨区间的工作会影响单次均值。提交不等于帧，批次不等于硬件唤醒。
- 文件缺少必需项、键重复、频率列表不同、驻留总和不一致或重复使用同一文件时返回 2。工具不回显文件名或原文，不能自动确认采样顺序、窗口内容、设备身份或设置是否相同。

对 OPD2409 还需固定内屏刷新率、亮度、环境光、供电和低电量模式。[#1184](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1184) 在 16+512、144 Hz、自动亮度开启的环境记录了照度波动和频繁的亮度更新，亮屏放电约 6.0–8.6 W。可优先核对已有日志和相邻的 `pad-thermal --cpu` 快照。锁屏反复唤醒则参考 [#1187](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1187) 和[休眠对照](#待机前后对照)，分开调查。报告者在上游 v1.2.0 记录了 56 分钟空口休眠、零次 USB 误醒。本分支已[移植相应源码修复](usb-debounce.md)，效果尚未在 OPD2409 上确认。

### 轻滚动与 734 MHz 驻留

[上游 #1257](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1257) 报告 OPD2413 在一段约 12 秒的轻滚动中，734 MHz 占跟踪时间的 77.8%。本分支的 A830Dcvs.cpp 在收到输入时会刷新 300 ms 的提频期限。负载、其他提频请求和温控上限也会影响最终投票。仅凭频率无法识别触控来源。

用上面的三组对照命令读取已有采样。比如第一组 10 秒里休眠 2 秒，734 MHz 驻留 6 秒，更高档驻留 1 秒，会得到以下三个值。

| 字段 | 示例 | 分母 |
| --- | ---: | --- |
| `vote_734_mhz_pct` | 60 | 整段计时，含休眠 |
| `vote_734_awake_pct` | 75 | GPU 清醒时间 |
| `vote_ge_734_mhz_pct` | 70 | 整段计时，合计 734 MHz 和更高档 |

频率表没有 734 MHz 时前两项为 `null`，整段都在休眠时第二项为 `null`。如果第一项下降但第三项持平，说明时间转去了更高的频率。若只有第二项持平，需核对休眠时间变化。投票既不能直接换算瓦数，也不能代替首帧延迟。

**轻滚动与连续视频要分开测。** [#1260 的新版](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1260) 保留 700 MHz 的恢复请求，移除了输入提频和触摸预唤醒。作者在 120 Hz 轻滚动中记录到 734 MHz 占比 2.8%，1,018 个 GPU 帧中 19 个超过预算，渲染耗时中位数 3.427 ms。此前记录的 3.53 ms 来自旧草稿。缺少相同条件下的多轮耗电和首帧对照，本仓保留输入策略。

[另一个视频案例](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1182#issuecomment-8260177492)在 OPD2413、v1.2.0、120 Hz、纯电池下播放抖音推荐流单条视频。12.7 秒样本中 GPU 频率为 1100 MHz，忙时占比 86.8%，整机平均 17.2 W。[低电量对照](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1182#issuecomment-8260276468)的 12.3 秒样本中 GPU 频率为 607 MHz，忙时占比 98.1%，整机平均 10.2 W。该设备退出应用后仍接近 8 W。单次对照无法排除内容与后台活动差异，提交次数也不能推算帧率。此处应先核对视频解码、合成和提交负载，单独取消 734 MHz 下限不能解释持续的 1100 MHz 忙碌。

**Flutter 持续卡顿另查渲染路径。** [系统 #1289](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1289) 和 [TurnipMetal #98](https://github.com/yzddmr6/TurnipMetal/issues/98) 是同一台一加平板的一次对照。v1.2.0、120 Hz 下，滚动 FlClash、Breeze、Safari 时，全局显示帧率中位数分别为 64.7、18.4、97.6 FPS，GPU 忙时中位数分别为 89.8%、97.0%、57.4%。后台也有 43.3% 的忙时。这些数据不能直接归给单个应用。报告涉及 TurnipMetal `13d1782`，本仓 v1.0.1 固定在 `20f5184`。缺少同场景旧版对照，不能据此认定纹理压缩、渲染路径选择或复用分配导致回退。后续应固定窗口大小和内容，对照每帧 GPU 耗时与实际显示间隔，分开记录窗口切换与连续滚动。已有显示记录时，可[分开统计光标更新和新画面](video-cadence.md#光标和新画面)，避免把独立光标移动计入滚动画面。

本仓从 #1260 仅适配 [GPU 唤醒上限](gpu-wake-cap.md)。触摸屏和键盘盖共用输入计数，服务线程可能合并多次上报，不能用处理时间推断手势起点。后续应先验证不同来源交替、服务线程延迟和轻滚转重绘时的首帧。用同机相同亮度、刷新率和温控条件重复至少五轮，分别记录首帧、掉帧、忙时、高档驻留和电池放电功率。自动亮度的对照另做，避免混淆 #1184。

## GPU 内存和页面请求

已运行项目版 macOS 时，在同一场景下执行 `sh pad-gpu --memory`，对照随后 10 秒内的变化。它与 `--rings` 读取相同的[驱动报告](https://github.com/yzddmr6/TurnipMetal/blob/20f51840/kernel/GpuDevice.cpp#L606-L643)，每次读取会重置近期最大延迟。脚本不显示进程名称、PID 或客户端明细。

- `gpu_wired_mib` 是 GPU 持有的内存，`gpu_budget_mib` 是预算，`gpu_surface_mib` 是其中用于图形表面的部分，单位 MiB。`gpu_tables_kib` 是页表占用，单位 KiB。`gpu_surfaces` 和 `gpu_wired_surfaces` 分别为表面总数与已锁页数量。以上各项均用 `_start` 和 `_end` 标记起止值，允许回落。驱动按整单位向下取整。
- `gpu_surface_page_requests` 是区间内已完成处理的[表面页面请求](https://github.com/yzddmr6/TurnipMetal/blob/20f51840/kernel/GpuResidency.cpp#L267-L302)次数，包含失败。`gpu_surface_page_*_us` 按小于 50、50–199、200–999、1000–4999、至少 5000 微秒分档。耗时包含排队。任一档计数倒退、预算变化、设备报告 LOST 或关键行不完整时，退出 2 且不输出部分结果。
- 起止占用相同仍可能发生分配和释放。表面页面请求不同于 TurnipMetal #36 的整块缓冲区分配，无法由此推断其缓存命中率、泄漏或功耗。对照时保持应用、画面、亮度和刷新率一致。

## 查看命令环切换

仅适用于已经运行本项目 macOS 的设备。对比同一应用静止和滚动时的换环分布，亮度、刷新率与供电条件保持一致。无需安装 Python，也无需改变 IFPC 设置。

```sh
sh pad-gpu --rings
```

间隔约 10 秒读取两次 [GPU 报告](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/gpu/Sm8750Gpu/board/Sm8750Gpu.cpp#L665-L677)。输出 `gpu_ring_switches` 和五个[互斥区间](https://github.com/yzddmr6/TurnipMetal/blob/ccfdb6065efaf92800ea349ca9f4d16937202f92/kernel/GpuPlatform.h#L117-L128)的新增次数，依次为小于 50、50–199、200–999、1000–4999、至少 5000 微秒。任一组倒退、缺失、格式异常或重复时退出 2。系统调度和睡眠会拉长间隔，脚本不把次数直接换算成每秒速率。

**读取会重置驱动记录的近期延迟峰值**，包括页面、换环、提交和提交各阶段的峰值。详见 [GpuDevice::describe](https://github.com/yzddmr6/TurnipMetal/blob/ccfdb6065efaf92800ea349ca9f4d16937202f92/kernel/GpuDevice.cpp#L606-L642)。避免与依赖峰值的工具同时使用。脚本不保存或显示原报告里的应用名和进程号，普通模式和 `--idle` 不读取该报告。

[换环计时](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/gpu/Sm8750Gpu/adreno830/A830Rings.cpp#L161-L196) 从两次地址写入之后开始，直到驱动观察到完成。它不包含此前的地址重写耗时，也不能区分主动交接和作业中途抢占。高换环数本身无法判断耗电或定位 [#1031](gpu-ring-switch.md) 的成因。

## 唤醒后的手写笔与内屏模式

仅供已经运行本项目 macOS 的设备使用。取下笔后，在平板终端执行下列只读命令，提示出现后在内屏上先用笔写几笔，再用手指滑动。若有条件，可在正常使用时和自然唤醒出现异常时分别对照。无需刻意反复休眠。

```sh
sh pad-thermal --pen
```

- `boot_survey_millihz` 是 DPU 启动测量，119877 表示约 119.877 Hz。它不会跟随选档实时变化。
- `panel_nominal_hz_before/after` 是相隔约 10 秒的内屏标称档位。按 v1.0.0 的 [Timing ID](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/display/NativeGopDisplay/NativeGopDisplay.cpp#L4121-L4172) 和[板级顺序](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/boards/erhai/board.toml#L125-L139) 映射。排除外屏，未识别或无法唯一确定时输出 unknown。实际扫描可因静止画面降至 30 Hz，需另看同一时段已有的 `display-scan` 两路计数。
- `pen_in_use`、`pen_type`、`pen_scan_error` 分别记录两端的用笔标志、扫描类型和配置错误状态。`sent_delta` 是原生触控报告增量，`penframes_delta` 是笔帧增量。`penbad_delta`、`penlost_delta`、`reloads_delta` 分别是笔校验错误、丢失和触控重载计数增量。
- 持笔且内屏选中 144 Hz 时，先查面板服务的通知和选档结果。选中 120 Hz 而同期两路实测仍约 144 Hz 时，再查驱动切换与恢复时序。手指有输入、笔帧不增长只能缩小范围。参见 [0055 的证据和限制](panel-pen.md)。

各服务按顺序读取，无法还原两次采样之间的变化。计数缺失、重复、格式错误或倒退时退出 2 且不输出部分结果。脚本不读取系统日志，不输出设备标识，也不修改刷新率。
