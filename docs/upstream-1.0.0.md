# v1.0.0 迁移记录

2026-12-28 将开发分支从 v0.17.0 移至[正式版 4c19514f](https://github.com/yzddmr6/onepluspad-2pro-macos/releases/tag/v1.0.0)。上游列出 OPD2409。[迁移前审查](upstream-1.0.0-review.md)中的功耗参考机是一加平板 2 Pro 16 GB 版。本仓没有 OPD2409 12+256 的真机结论，也未验证特定 ColorOS 固件的安装和救援条件。

## 已由上游提供

下列六份补丁已移除。保留原始编号、作者与上游提交，便于追溯。0035 仅保留本仓的外屏时序差异。

| 历史编号 | 来源 | 原有覆盖 |
| --- | --- | --- |
| 0017 | percyHu1997 · [上游 #812](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/812) · [21ef5166](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/21ef51662b8a49d90c0c0b8176a08e3457e8d02b) | 仅取电脑端连接检查和测试，未取八份指南。先识别 fastbootd，再检查槽位和解锁状态。 |
| 0019 | cyq1017 · [上游 #867](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/867) · [528b35c5](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/528b35c58254892655c4f0bfa5584aeb2a092fa9) | 电脑端更新读取稀疏系统镜像时拒绝不完整的 RAW 数据块。测试完整页、少一个字节及少一整页。 |
| 0033 | yzddmr6 · [#787](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/787) · [6fe42da5](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/6fe42da5a2debddc0f6ef08d3976d4a0146632f7) | USB-C 空口切换角色时不触发供电唤醒。原样回移 XNU 补丁和主机测试。安装环境构建不会更新已安装的内核。 |
| 0034 | percyHu1997 · [#783](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/783) · [15bc7275](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/15bc727557cbf4e3904882d988b83456ee9bffec) | 静止画面以整行计算 30 Hz 周期。内屏切换模式时同步更新两路时序。主机模拟初始化和各档互切。 |
| 0036 | cyq1017 · [5ad7e1b4](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/5ad7e1b41a0d78fcc410b42c42944013ffe27a87) | GPU 访问失败退出时，最后一名读者通知等待访问结束的线程。主机模型覆盖电源状态变化时的退出。 |
| 0037 | cyq1017 · [3e114314](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/3e114314a864e4baf0b167de4a319af2ff461887) | 手写笔升压初始化未收到答复时进入休眠，也向同一就绪电源域请求释放。模拟请求串行发送和休眠确认。 |

## 保留和调整

- 0001、0004、0011、0012 继续显示探测到的型号、复查电脑操作标记和触屏操作。沿用上游的主机提示、默认系统选择和网络切换。触屏事务已开始后，电脑接管仍有风险。
- 0014–0016 保留分区前的安装环境和归档预检。沿用上游下载量估算和回调返回值。收到短 206 响应后若已取消，下载线程必须退出。合并时直接沿用旧版循环会在取消后继续调用下载函数。
- 0018 在跨版本更新期间保持源文件可用，完成或异常时关闭。iBoot 容器的卷补齐操作由上游通用更新入口负责，触屏端不重复执行。
- 0020–0032 保留日志、分区、原厂备份、身份、断电续装和恢复检查。上游现在会在触屏端首次可写挂载前尝试独占检查并修复 FAT，这一步可能修改磁盘。本仓保留同步后的只读检查，取消了每次可写挂载时按文件名删除找回文件的操作。模拟更新和保留布局重装均检查非空的 `FSCK*.REC` 内容。重新分区、格式化或文件系统损坏时不保证数据可恢复。
- 0035 在上游内屏修复基础上按外屏总像素与像素时钟计算一帧，保留 84 毫秒总等待预算。测试覆盖小数帧率、极慢合成时序和截止时刻的中断。

## 复核方法

在干净检出运行 `scripts/apply-patches`，再运行 `git -C upstream diff --cached --check`。本次逐项核对补丁与独立迁移树。两版的安装、网络、磁盘和组装五个测试文件中的测试方法名称均保留。测试发现并修正了网络切换、旧日志和菜单探测等模拟环境的差异。

GitHub 的 GPU 和显示测试需要 [TurnipMetal 锁定文件](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v1.0.0/pins/turnipmetal.lock.toml) 指定的提交。构建使用新版 [SHA-256 清单摘要](../PREBUILT.sha256)。安装器仅在运行器上验证，不发布镜像。主机测试、界面预览与 ARM64 安装环境构建都不能代替完整 macOS 系统或真机验证。

## 独立审查

审查结论为 ACCEPT。上游静态检查覆盖 26 个补丁提交，未报 FAIL。14 个 CHECK 包括合成测试域名、分步补丁对先前代码的修改，以及累计改动规模。该结果针对本仓已审查补丁的迁移，不代表整批改动可直接提交上游。

| 项目 | 核查结果 |
| --- | --- |
| T1 数值 | 外屏按总像素和像素时钟计算帧长，沿用 1 毫秒步长与 84 毫秒总上限。 |
| T2 路径 | 工作线程检查电脑标记。短响应后检查停止状态。更新和保留布局重装都保留 ESP 根目录恢复文件。 |
| T3 行为 | 保留独占 FAT 检查、同步后只读检测、默认启动选择和切网。通用更新入口负责 ISC。外屏模式准入条件保持不变。 |
| T4 测试 | 模拟取消后重复调用、找回文件丢失和外屏除零均先失败后通过。26 项网络和镜像测试通过。首轮 4 个模拟环境差异已修正，定向复测 5 项通过。 |
| T5 重叠 | 上游已包含六份完整修复和 0035 的内屏部分。核查相应的上游提交与原有回归。 |
| T6 范围 | 26 份补丁逐项串行应用。没有逐提交编译完整系统或进行真机试装。 |

下游迁移、测试和独立复审使用 OpenAI Codex (GPT-6)。署名和许可按[补丁清单](../patches/README.md)保留。
