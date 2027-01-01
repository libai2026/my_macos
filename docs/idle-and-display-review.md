# 2026-12-29 上游复查与回放

上游 [main](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/4c19514f) 和 [dev](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/c19de4b5) 仍为[上次审查](upstream-1.0.1-review.md)的提交。OPD2409 [兄弟仓库](https://github.com/cescqh-cloud/pad4pro-macos/commit/ecde28565) 最新记录为 v1.0.0 现场升级。[Pad Mini](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/releases/tag/v0.5.3) 最新发布仍为 v0.5.3。本轮保留 68 份补丁，没有新的驱动合入。

- [#1055](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1055) 缺少进程级样本。新增[只读 CPU 与温度对照](thermal.md#远控时的-cpu-占用)和[存储、快充请求回放](thermal.md#44-微秒限制来自哪里)。两项分别检查亮屏工作量和空闲限制，不能用后者解释远控场景。
- [#1054](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1054) 上游已复现竖屏锁屏键盘位置错误。当前建议横屏正放，未对整个触控驱动再做一次旋转。0074 仅处理进程启动状态。
- [#449](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/449) 的 c25c50e7 涉及不同信道之间的无线调度，目标是改善吞吐。它与 0077 的包池及 0078 的网络服务处理职责不同。查询时 GitHub 报告不能直接合并，缺少目标机型的吞吐、设备发现和功耗对照，暂缓移植。

## 外接屏 #1056

[报告](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1056)来自 OPD2415，显示器为飞利浦 499P9。报告者从 DisplayPort 获取 EDID，平板实际通过 USB-C 连接。以下数据来自合成输入，不能代替 USB-C 路径的实际读数。

[对照程序](../tests/display/displayid.cpp)复用上游显示器模型，在 3840×1080 基础时序和空 CTA 之后加入 DisplayID 1.2。三条 5120×1440 的 Type I 时序加块头共 63 字节，长载荷另加 58 字节零。重新计算两层校验和，分别调用完整解析和热插拔入口。接收端支持 HBR2 四通道，实际训练速率随选中模式变化。

| 产品类型 | 载荷字节 | 完整解析 | 热插拔后最大宽度 | 可选模式数 |
| --- | ---: | --- | ---: | ---: |
| 0 | 63 | 拒绝 | 3840 | 1 |
| 0 | 121 | 拒绝 | 3840 | 1 |
| 3 | 63 | 成功 | 5120 | 4 |
| 3 | 121 | 拒绝 | 3840 | 1 |

[DpEdid.h](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/dp/DpEdid.h#L307-L332) 按三字节子块头读取，58 字节补零最后剩 1 字节。首节产品类型为 0 还会在进入该循环前被拒绝。[DpHotplug.h](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/drivers/soc/dp/DpHotplug.h#L134-L153) 会移除最后一个扩展块再试。0073 处理 CTA 的标准模式编号，未涉及此处的详细时序。

回归要求有效对照能枚举四个模式，另外三组记录当前解析决定并检查模式列表是否与之相符。后续若支持这些输入，测试允许完整解析通过。暂不放宽产品类型、子块长度或校验和要求。

## GPU 主机测试交接

[首次手动构建](https://github.com/libai2026/my_macos/actions/runs/52371531146/job/161988742590)在检查 0060 时，ASan 报告 `meanwhile()` 运行了引用前一用例 `order()` 局部对象的回调。同一提交的 PR 第二组通过。检查失败发生在 TurnipMetal 的稀疏内存模型，不能据此认定平板驱动有同一故障。

审查并原样采用 John962-65 的 [TurnipMetal #20](https://github.com/yzddmr6/TurnipMetal/pull/20)（[afdb5f18](https://github.com/yzddmr6/TurnipMetal/commit/afdb5f189a1f305a2d17631d859e8c9eefb7e430)，审查时尚未合并，[MIT](../tests/gpu/TurnipMetal-MIT.txt)）。等待队列达到目标时，工作线程可能还没退出回调。手动接管先阻止新任务启动，用条件变量释放锁，等所有在途回调退出，再由手动执行器处理排队任务。接管必须由测试控制线程发起，在回调内调用会等待自身。

Linux 检查在临时副本核对锁定提交（v1.0.0 为 `ccfdb606`，v1.0.1 为 `20f51840`），只允许修改 `tests/kernel` 下的 `HostSched.cpp`、`HostSched.h` 和 `sparse-memory.cpp`。保留 ASan、UBSan 和 0060 全部检查。安装环境不使用该副本。更新依赖时需复核接管逻辑，若已包含等价修复，就移除[测试补丁](../tests/gpu/turnipmetal-0020.patch)和应用步骤，保留行为回归。

在 Linux 使用独立、干净的 TurnipMetal 副本复核。测试让第一个回调等到进入手动模式才退出，同时将同一个任务再次排队。旧版实测在返回时完成次数断言失败，修复后 100 次均按顺序完成，每次重排任务只在手动线程运行一次。

```sh
git -C "$TURNIPMETAL_DIR" apply --index "$PWD/tests/gpu/turnipmetal-0020.patch"
tests/gpu/run-handoff
```

## 如何复核

干净副本先执行 `scripts/apply-patches`。以下命令只使用主机测试数据和工具，完整构建在 GitHub 上执行。

```sh
python3 tests/test_thermal.py -v
tests/power/run-idle
tests/display/run-displayid
```

[上轮手动工作流](https://github.com/libai2026/my_macos/actions/runs/52357185707) 的 Linux 检查耗时 29 分 08 秒，任务上限为 30 分钟。将 24 份逐项检查拆为两组，与完整补丁组合并行。第一组检查至 0050，第二组先按原顺序重放前 11 项，再检查其余 13 项。用真实 git am 在临时副本重放，核对拆分前后每次检查的父树和结果树，24 对全部相同。两组仍逐项运行上游 pr-check。完整组合新增 UFS 队列、自动休眠、快充请求与充电模型。预览和安装环境均依赖完整组合与两组检查成功。
