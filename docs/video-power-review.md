# v1.0.1 视频降频与供电回放

2026-12-29 核对上游 main、dev 和正式标签，三者均指向 [c19de4b5](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/c19de4b5)。本轮检查的是视频播放结束后仍保持高档或占用供电的可能性。没有 OPD2409 的温度或待机电流记录。

## 为什么只借用测试场景

[Pad Mini #349](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/349) 的 6426c68e 针对 OPD2515，原来上电后固定 533 MHz，视频结束后供电和带宽请求可能保留。提案按忙碌时间在 240–970 MHz 八档之间切换。SM8750 的[七档表](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/c19de4b5/drivers/soc/video/VideoHw.h#L222-L236)上限为 630 MHz，MMCX 还需保留显示所需的最低电平。直接移植频率、供电数值或新增定时轮询均无依据。

本分支用 [VideoLoad.h](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/c19de4b5/drivers/soc/video/VideoLoad.h) 统计会话负载。开启时按暂定帧率选档，随后按接纳的输入修正。[0040 和 0041](video-queued-peak.md)限制重复重试和已归还输入的影响。关闭时，服务调用 `releaseResidentSession` 移除需求，`retune` 为剩余会话重新选档。最后一路退出后，[0046](idle-and-thermal.md) 使用已有的 1500 ms 空闲间隔。硬件仍忙时延期，确认空闲后才释放视频请求。

## 如何复核

干净副本执行 `scripts/apply-patches`，再用 `tests/video/run-waits`。脚本提取实际服务回调，在上游 Iris 模型里运行[合成场景](../tests/video/resident.cpp)。驱动和测试均无需访问平板。

| 场景 | 验证结果 |
| --- | --- |
| 3840×2160 和 640×368 两路 AVC 初始需求 | 暂定负载触发 630 MHz。未提交实际视频帧。 |
| 关闭大画面 | 小会话保留，计时器未启动，时钟和供电档位降至 240 MHz 对应的最低档，总线仍开。 |
| 末路退出、快速重开、旧回调到达 | 旧回调不能提前关电。硬件忙时保留视频的三项请求。 |
| 睡眠取消计时、唤醒后空闲 | 关电后视频在 MXC、MMCX、MM1 的请求均为零。MMCX 仍维持显示下限。 |
| 再次打开大画面、退出时看门狗告警 | 重新升至高档。告警清理后检查三项请求、时钟和总线。 |

本地 GCC 9 用 `-std=c++2a -O0` 和 ASan、UBSan 定向验证，关闭本地泄漏检测。仅在临时副本移除释放路径的 `retune`，降频和供电断言各失败一次。恢复后采用原脚本交由 Actions 验证。这个模型覆盖会话和回调，无法判断实际解码帧率、驱动是否收到关闭事件或整机热源。

## 同轮 Issue 和 PR

- [上游 #1020 的复测](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1020#issuecomment-8172215123)使用 OPD2413 16 GB，v1.0.1 的同一计算管线超过 2,200,000 KiB RSS 后人工终止，未出现新的崩溃，也未完成编译。本次跟随发布版吸收 [TurnipMetal #25](https://github.com/yzddmr6/TurnipMetal/pull/25)。[#28](https://github.com/yzddmr6/TurnipMetal/pull/28)针对上界搜索，[#27](https://github.com/yzddmr6/TurnipMetal/pull/27)针对代数优化，保留发布版锁等待同输入对照。
- [#1029 键盘唤醒](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1029)需核对键盘固件、深睡供电及误唤醒。[#1057](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1057)是配对与电量提议。[#1050 USB 恢复](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1050)面向外置 NVMe 启动，先看挂起前后数据完整性。[#1039 GPU 帧间断电](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1039)缺目标板长时负载与唤醒对照，暂不改默认值。
- Pad Mini 的 [#348](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/348) 依赖其 GPU 提交锁和供电时序，[#346](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/346) 在编码积压时延迟应答。本仓继续验证 [GPU 访问](gpu-irq.md)和[编码回执期限](video-reply.md)，未移植队列阈值。[#329](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/329) 的外屏解析见[独立对照](idle-and-display-review.md)。[#351](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/issues/351) 在关闭 P3 后仍报告 ICC 错误，不能由此认定 OPD2409 应关闭色彩管理。
- [小米平板 8 Pro 874365c1](https://github.com/lenzhang/UniXNU-xiaomipad8pro/commit/874365c114) 的两路 4K HEVC 超过 1 GiB 地址窗口，已经回退。本测试的一大一小两路 AVC 无法证明双路 4K 可用。[linux-sm8750 e8702034](https://github.com/yzddmr6/linux-sm8750/commit/e870203481) 涉及键盘掌触和心跳。v1.0.1 已吸收心跳修正，掌触效果仍需设备记录。
- [同型号仓库](https://github.com/cescqh-cloud/pad4pro-macos/tree/ecde2856)记录升级到 v1.0.0 的个例。[#1](https://github.com/cescqh-cloud/pad4pro-macos/issues/1) 和 [#3](https://github.com/cescqh-cloud/pad4pro-macos/issues/3) 的 fastboot 问题无法推断 ColorOS 16.0.2.400(CN01) 的解锁和回退条件。
