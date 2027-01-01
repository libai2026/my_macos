# Wi-Fi 省电前置补丁复核

2026-12-30 对照上游开发分支 [9bd3b259](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/9bd3b25923d43fef3424bdd710253df9bbc68564) 和四个连续提交。仅带入供电回归测试。四个提交均未进入本仓补丁序列，链路省电仍关闭。此前的[功耗复核](thermal-feedback.md#无线省电与视频负载--2026-12-30)解释了为何需要同机开关对照。

| 上游变更 | 逐项验证 | 暂缓原因 |
| --- | --- | --- |
| [#1113](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1113) · ff3fd1aa | 只读探测，链路建立时缓存能力，运行时检查 GCC 后读控制器本地五个计数。pcie_pm_host 在上游及下游候选通过。 | 计数是状态转换次数，无法换算节电量。新增窗口映射和服务关闭时序还缺真机对照，GCC 14 严格编译也有告警。 |
| [#1114](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1114) · 32acea60 | 默认启用 36 项影子寄存器表，更新收发队列指针并处理 MHI 事件环。上游 qmi_host、dp_host、wmi_host 通过。 | 在本仓叠加 #1113 后，Sm8750Wifi.cpp 的 level7 空闲循环仍有冲突。上游按 apple80211 判断扫描，本仓使用 bgScanS。直接套用可能改变扫描时机。 |
| [#1161](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1161) · 79fdcdf0 | 请求 16 个 MSI 向量，保留 MHI 控制中断。irq_host 和 testMsi 通过，包含协商回退。 | 协商成功可能只有一个向量。不能仅凭 enabled 断定多向量可用。主机回放不验证真实中断投递。 |
| [#1163](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1163) · 19c41927 | 配置链路掉线时的访问阻断，检查 SPI 140 处理及复位前的清除握手。pcie_pm_host 通过。 | [中断登记](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/19c41927c3ac503dacbd217dce0eb8f03e6cb3bd/drivers/soc/wifi/Sm8750Wifi/Sm8750Wifi.cpp#L1956-L1964)记录返回值后继续。作者报告 link_down=0，没有实际触发新路径的证据。 |

## 完整启动回放的差异

基线和 #1161 的原版 bringup_host 各报 39 处断言失败，标准输出逐字一致。37 处位于供电及其后续状态检查，另两处是旧固件摘要断言。没有更换固件或修改校验值。该文件不在这版 wifi-datapath 的默认测试列表中。

[旧模型](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/9bd3b25923d43fef3424bdd710253df9bbc68564/drivers/soc/wifi/Sm8750Wifi/tests/bringup_host.cpp#L250-L287)从部分电源未开启的状态开始，期待 Wi-Fi 再发送请求。[现行实现](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/9bd3b25923d43fef3424bdd710253df9bbc68564/drivers/soc/wifi/Sm8750Wifi/WifiBringup.h#L537-L555)在 powerUp 前由共享模块供电。本仓 Sm8750Wifi.cpp:8420–8437 也先调用 sm8750_wcn_rails_get，随后复核状态。旧模型的初始条件在现实现下会提前退出。

[新增回放](../tests/wifi/rails.cpp)从共享模块已完成供电的时刻开始，按板级表提供最低有效电压和模式。每路各测首次读失败、未开启、复读失败、掉电、电压不足、模式过低。6 路共 36 种故障都要求停止启动并复核引脚，正常退出和失败均不得重复写电源。另运行原模型的 testMsi。没有模拟共享模块本身，也未证明旧套件全部问题已解决。

## 复现

GitHub 常规检查用 [run-host](../tests/wifi/run-host) 在已应用下游补丁的源码运行供电、关联和 AWDL 测试。独立候选只使用本地 Git 对象，可在包含上述五个提交的 Git 仓库上运行以下命令。脚本不会切换分支或连接设备。

```sh
tests/wifi/run-pm-review /path/to/upstream
tests/wifi/run-pm-review /path/to/upstream --bringup
```

第一条运行针对性测试，第二条保留两套原始断言，当前预期退出非零。隔离回放使用 ASan、UBSan 和 GCC 14，保留告警但不将其视作错误。严格编译时 WifiPhySeq.h 的符号比较和候选 pcie_pm_host.cpp 的对象填充会报错。下游新增测试本身仍启用 -Werror。本地禁用泄漏检测。未验证真实无线、待机或温度。
