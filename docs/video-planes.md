# 0062 · 视频解码的末页空间

设计 issue / Design issue: 单模块修改，适配 owmhbry5 的 [#1032](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1032)（4d935c1c）。[#1021](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1021) 的三次重启中有两次出现同类回退记录，尚不能建立因果关系。

自 v1.0.1 起，[c3467856](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/c3467856) 提供预留公式。下文记录最初的排查，macOS 对照分别使用固定 v1.0.0 和当前基线的原始头文件。

## 现象与根因 / Symptom and root cause

硬件解码后的画面可以由视频处理器直接写入 IOSurface。视频处理器需要完整的 4 KiB 页。CoreVideo 分配的第一个图像平面有时从第 4096 字节开始。旧代码只请求了图像所需的整页空间，分配器实际提供的尾部填充不一定够用。末页不完整时，驱动仍可解码，但需要 CPU 再拷贝画面。

下表来自 #1032 作者在 macOS 27.3.1（26C91）的 CoreVideo 测量。五例的第一个平面均偏移 4096 字节。旧分配是实测分配量，新请求是传入的最低字节数。分配器可能多留空间，不能用请求量推断实际内存开销。

| 画面 | 位深 | 旧分配 | 旧可用页 / 所需页 | 新请求 | 作者报告的新分配 |
| --- | --- | --- | --- | --- | --- |
| 852×480 | 8 | 651008 | 157 / 158 | 651264 | 651264 |
| 1920×1090 | 8 | 3230888 | 787 / 788 | 3231744 | 3231744 |
| 1920×1080 | 8 | 3140768 | 765 / 765 | 3137536 | 3140768 |
| 1280×720 | 10 | 2831296 | 690 / 690 | 2830336 | 2831296 |
| 640×360 | 8 | 373088 | 90 / 90 | 372736 | 373088 |

## 改动 / Change

- [Linux Iris](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/media/platform/qcom/iris/iris_buffer.c#L66-L141) 和 [VideoGeometry](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/VideoGeometry.h#L102-L111) 将两个平面的总大小向上对齐。保持 RAW 缓冲区尺寸。仅在[解码器发布属性](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/vt/Sm8750VideoVTContract.h#L61-L78)时用 64 位加法为第一个平面预留一个对齐单位。每次请求增加 4096 字节。
- [实际准入](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/vt/Sm8750VideoVTContract.h#L508-L558)仍看真实偏移、步长、格式、页面和大小上限。没有假定所有系统偏移一致。分配不足仍拒绝直写，不扩大映射范围。

## 自审 / Self-review

核对 main、dev 的 4c19514f 和 174 个开放条目。解码器在初次启动和尺寸变化时共用 [Dpba 属性](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/video/vt/Sm8750VideoVTHost.cpp#L734-L767)。拼图画布、编码器使用独立属性。未修改其他路径、会话并发、锁、映射生命周期、调频或温控。没有新增配置、等待或重试。v1.0.1 已吸收生产修复。0062 只保留五种布局验证，未删除上游自带的两组测试。

## 验证 / Validation

- 对 51 份补丁组合运行 GCC 和 UBSan 定向测试。复用 PlistView 解析实际序列化的 IOSurfaceProperties → IOSurfaceAllocSize。用报告中的偏移和大小复核旧布局，再以新请求量作为可用空间检查直写计划。编码宽高为模拟输入，未重放视频。少一个字节时，前两例返回 partial-last-frame，后三例返回 short。原始代码触发 12 处断言。改错属性名、删除末页检查也分别触发失败。
- [macOS 测试](../tests/video/corevideo.cpp)将前后两版的二进制属性交给系统框架，用已选格式创建空图像缓冲，核对请求量并报告实际分配、偏移和可用页。运行器是 Intel macOS 15，页面足够不保证步长、映射或实际解码成功。结果以对应 Actions 日志为准。
- 未在 OPD2409 或 OPD2413 上运行，未构建完整内核。未确认黑屏重启、拷贝耗时、温度或功耗变化。

## AI 协助 / AI assistance

OpenAI Codex (GPT-6) 参与下游适配、测试、复核和文档。原作者披露使用 Google Antigravity（Gemini 3 Pro）。

## 来源与许可 / Sources and licensing

保留 leo smieth（owmhbry5）的作者信息和 Gemini 3 Pro 署名。当前补丁仅修改上游 direct_host.cpp，沿用 BSD-2-Clause-Patent。本仓独立的 CoreVideo 测试为 GPL-2.0-only。未引入视频、系统镜像或固件。

## 独立复核

方案和最终差异分别由独立审查者复核，均通过。六项检查结论如下。

| 检查项 | 依据 |
| --- | --- |
| T1 数值 | 4096 来自平面对齐量。五组偏移、分配量与 #1032 一致。 |
| T2 路径 | 补丁前后选择只用于测试。生产代码没有新增开关。 |
| T3 行为 | 只增加解码属性的请求量。实际映射仍按原始 RAW 字节数。 |
| T4 测试 | 组合测试通过。旧代码、错键、移除末页检查分别触发 12、5、5 处失败。 |
| T5 重叠 | #1032 为适配来源，#1021 提供现象。其他路径没有重复改动。 |
| T6 声明 | 两个旧布局分别缺 256 和 856 字节。区分了作者实测、下游模拟和待测项目。 |

## 相关项目与取舍

- [Pad Mini 的 FFmpeg 适配](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/a4bfd60d676a)处理隐藏帧与 AV1。[#325](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/issues/325) 涉及 OPD2515 的 Iris4 看门狗。二者均不能证明 OPD2409 的重启原因。
- [小米平板 8 Pro 的回退](https://github.com/lenzhang/UniXNU-xiaomipad8pro/commit/874365c11406)针对两个各需 550 MiB 的 HEVC 会话无法同时装入 1 GiB 的设备地址空间。未在本机复现相同资源限制，保留并发设置。
- [已有日志的统计方法](thermal.md#离线统计解码拷贝)可以帮助判断 CPU 拷贝的规模。播放与静置待机分开评估。[Pad Mini 的休眠服务](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/e48b14792c8a)替换了该项目的 caffeinate，[#324](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/324)调整睡眠后的处理器电源管理。当前上游有[自己的 CPU 挂起流程](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/kernel/patches/xnu-12377.121.6/local/arm64-suspend-CPUs-only-once-every-CPU-is-up.patch#L62)，未移植这些改动。
