# OPD2409 发热与待机耗电排查

若机身烫得难以持握或出现过热警告，先停止使用、断开充电，在通风处自然冷却。若电池鼓包、出现异味或冒烟，请远离设备并寻求专业帮助。不要为了收集数据复现过热。

**仍在 ColorOS 的平板无需安装 macOS 来排查。** 先看「设置 → 电池」中的耗电排行，记下发热时是否充电、屏幕是否点亮、哪个应用活跃。冷却后，若拔线息屏仍持续升温，建议关机并联系售后。本仓的补丁不会改变 ColorOS。

## 已安装项目版 macOS 时

可先在「系统设置 → 电池」开启低电量模式。上游 [v0.17.0 更新记录](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/CHANGELOG.md#L210) 记载了该模式限制 CPU 和 GPU 后的一次跑分，最热核心由 104°C 降到 56°C，性能下降约三分之一。该结果不能预测 OPD2409 12+256 的实际温度。日常可酌情调低亮度或刷新率。

把 [pad-thermal](../scripts/pad-thermal) 复制到平板，在脚本所在目录运行一次。无需管理员权限、联网或安装 Python。脚本只读，读取结果留在内存，输出限定字段。不要上传完整 IORegistry、系统日志或设备标识。

```sh
sh pad-thermal
```

- **亮屏使用时发热**。在设备冷却后，记录同一轻量任务和任务结束后的读数。保持供电、亮度、刷新率及环境相近，一次只改变一项。若原本使用平衡模式，可开启低电量模式，等设置稳定后对比。无需关闭已有的省电措施或跑压力测试。
- **插电时发热**。对照外接供电、充电状态、电池温度和整机估算功耗。外接供电时也可能没有充电。不要为排查特意接上快充。
- **息屏耗电或反复亮屏**。在同一次开机内，拔掉外设，正常锁屏前和下次唤醒后各取一次。比较 `suspends` 和 `usb_wakes` 的增量。睡眠次数未增加时不能判断 USB 误唤醒。若空口反复出现两项同步增长，优先检查 [#787](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/787)。不要在休眠期间循环采样。

| 输出 | 含义和限制 |
| --- | --- |
| `cpu_c`、`gpu_c`、`skin_c`、`xo_c`、`battery_c` | 单位 °C。依次为 CPU 热点、GPU 热点、机身内部热敏电阻、XO 测点和电池。机身测点不等于手接触处的表面温度。 |
| `thermal_state` | 驱动报告的热状态。0 不能保证握持舒适。 |
| `system_w`、`external`、`charging` | 整机估算负载（W）、外部供电、充电中。布尔值 1 表示是，0 表示否。负载取自 `PowerTelemetryData.SystemLoad`，不能用充电器额定瓦数代替。 |
| `cpu0_mhz`、`cpu1_mhz`、对应的 `_ceiling_mhz` | 两簇当时报告的频率和上限（MHz）。单点频率不能说明持续负载。 |
| `policy_lpm`、`thermal_lpm`、`lpm_agreement` | 策略和温控模块各自收到的低电量状态。两者均开启显示 on，均关闭显示 off。切换时可能短暂 mismatch，持续不一致再检查策略传递。两者一致也不能证明实际功耗已下降。 |
| `gpu_policy_limit_mhz` | 策略请求的 GPU 上限，0 表示该策略未要求限频。实际频率与其他温控限制需另查。 |

数据按服务先后读取，驱动可能保留上次有效读数。缺失或类型不符显示 `unknown`。退出码 2 表示参数、系统不适用或未读到温控驱动的温度。单次读数无法判断热源或设备安全。

## 已核对的代码和证据

- [#534](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/534) 是 OPD2409 16+512 的 v0.14.1 报告。CPU 峰值 103°C，某次面板同时显示 CPU 98°C、机身测点 55°C、电池 35°C、整机 18.8 W。缺少同条件对照，不能据此认定充电、刷新率或某个驱动是主因。
- [v0.17.0 板级定义](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/drivers/soc/thermal/ErhaiThermalBoard.h#L11-L24) 规定 CPU 和 GPU 的被动降频点分别是 118°C 和 105°C，另有 XO 保护。[机身传感器](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/drivers/soc/thermal/ErhaiThermalBoard.h#L59-L61) 只做遥测。这些芯片阈值不能用作安全接触温度。没有改动硬件保护或充电参数。
- [0033](../patches/0033-usb-sleep.patch) 回移上游空口误唤醒修复。原始报告来自 OPD2413。主机测试验证空口角色切换和真实接入状态的判定。现有安装环境构建不重编 macOS 内核，不能让原版 v0.17.0 自动获得修复。尚无 OPD2409 实机功耗、温度或续航对照。
