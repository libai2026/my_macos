# 0096 · 显示启动时等待共享电源锁

关联 issue / Related issue: 适配上游 yzddmr6 的 [d6c852eb](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/d6c852eb28cb635e5d2bac477246c8e5b548b42f)。上游新版在显示无法关电时会取消睡眠。本仓 v1.0.1 的行为不同，不能用这条提交认定整机睡眠被取消。

设计 issue / Design issue: 不适用。只改启动时的一次显示请求，沿用共享锁契约。

## 现象与根因 / Symptom and root cause

显示驱动启动时需要登记多媒体电源域 MMCX 的供电需求。原代码对首次请求也只等 100 次，每次忙等 1 毫秒。若这时其他客户端仍占用共享锁，初始化会将 gColdConfigured 清零，本次开机不再走显示深度断电流程。启动使用的锁和缓存与视频、相机共用。

这是一条有条件的失败路径。默认视频级别 6 在启动时只预留 DMA。其他级别 2–5 可以异步启动并请求供电。持有共享锁的发送操作还可能等待 DRV-2 锁。未证明 OPD2409 在默认启动时出现了这样的竞争。

## 改动 / Change

在允许睡眠的启动线程中复制请求和回调表，使用共享锁的默认预算，每次竞争时让出 CPU。复制的是请求描述，所有客户端仍访问同一把锁和同一组供电需求。首次请求返回后局部副本失效，日志读取这次请求的结果。平台休眠和唤醒沿用原来的 100 次短等待。未改供电档位、寄存器、休眠判定或失败处理。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | Sm8750MmVotes.h:66,164–185 定义默认 5000 次等待。每次请求 IOSleep(1)，调度延迟可能使实际耗时更长。 |
| T2 | Sm8750Dpu.cpp:766–782 在发布服务前调用启动流程。DpuSlices.cpp:1189–1216 的平台回调仍用 IODelay。 |
| T3 | 冷启动代码在 DpuSlices.cpp:1262–1325。sm8750_mm_votes_update 同步使用副本。全局对象不持有栈指针，平台路径只需原锁、回调和共享记录。 |
| T4 | [回放](../tests/display/run-mmcx)编译实际请求片段和共享锁，模拟时间、其他持有者、缓存及 RPMh 结果。旧版第 101 次释放时已报错，修订版成功。 |
| T5 | Sm8750Video.cpp:1810–1850,1915–1919,1969–1986 和 VideoPower.h:323 展示不同启动路径。Sm8750Camera.cpp:380–388 也在线程上下文使用 IOSleep。 |
| T6 | 竞争持续时首次请求可能拖慢启动。未实测发生率、启动耗时、面板唤醒或待机耗电。 |

## 验证 / Validation

在仓库根目录对已应用补丁的源码运行 `tests/display/run-mmcx`。使用 ASan 和 UBSan。模拟在第 0、100、101、5000 次等待后释放均成功，第 5001 次超出预算，不接管锁。缓存命中不发送仍登记需求。发送失败撤回显示需求，保留已发送档位，未断言统计和下限完全不变。平台路径在 100 次后仍返回忙。真实 IOService 和硬件未运行。

## AI 协助 / AI assistance

上游注明 Claude Opus 5.6 协助。下游适配和主机测试由 OpenAI Codex GPT-6 协助。

## 来源与许可 / Sources and licensing

上游提交由 yzddmr6 提交。DpuSlices.cpp 沿用 BSD-2-Clause-Patent。安装环境使用预构建归档，未重编显示驱动。

独立复核 T1–T6 通过，限下游源码。上游 pr-check 运行两组主机测试，0 FAIL、0 CHECK。共享锁内发送时等待 DRV-2 的实现可核对 [XNU 补丁](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.1/kernel/patches/xnu-12377.121.6/local/arm64-add-unified-SM8750-RPMh-transport-sleep-cache-and-TCS-.patch#L141-L159)。
