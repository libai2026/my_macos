# v0.17.0 启动恢复、休眠与异常重启审查

2026-12-26，从 [v0.16.0-opd2409.5](https://github.com/libai2026/my_macos/tree/v0.16.0-opd2409.5) 升级到上游[预览版 v0.17.0](https://github.com/yzddmr6/onepluspad-2pro-macos/releases/tag/v0.17.0)，固定提交 `8ba1bacd308cd8c9f370867ffa0f331450a854c4`。两版相差 114 笔提交、336 个文件。本轮逐项核对下表涉及的提交和 12 份旧补丁，未逐行审查全部图形、相机等子系统。

## 采用的改动

| 线索 | 核对结果 | 验证边界 |
| --- | --- | --- |
| [#642](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/642) 启动镜像 | [cdb8e624](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/cdb8e624) 比较重新组装的启动载荷，相同时保留原分区。旧版可能漏掉仅 macOS 布局的设备树变更。 | 旧设备树多预留约 361 MiB。Android 双系统由另一条路径提供设备树，不能推算出同样的内存增量。 |
| [#696](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/696) 启动写入失败 | `c945fe22` 同时处理校验和 I/O 错误。本仓 0013 处理恢复 ESP 时又发生异常的情况。 | 用模拟分区检查启动备份和读回失败。已替换系统时保留新的 ESP 文件。 |
| [#713](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/713) 蓝牙发送 | [bf737b45](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/bf737b45) 只在发首字节前判断休眠，已开始的 H4 帧会发完。 | 采用维护者收录的实现，未再叠加原 PR。 |
| [#722](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/722) 和 [#725](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/725) 蓝牙唤醒 | [6ee14162](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/6ee14162) 在控制器故障后重新初始化，恢复主机设置。 | 模拟控制器事件。长时间休眠后能否重连和保留配对仍需实测。 |
| 开机或首次睡眠后重启 | [afa79040](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/afa79040) 让 CPU 在启动早期只等待中断，接近启动 launchd 时才允许 PSCI 休眠。 | 主机覆盖空闲级别、唤醒取消和休眠记录，无法复现真实 CPU 上电时序。 |
| [#745](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/745) 内存解压失败 | [f8b058b5](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/f8b058b5) 的发布内核关闭调试断言。维护者说明，此处解压失败可能结束相关应用。 | LZ4 解压失败根因未明，不能据此判定异常重启已解决。 |

## 新增回归和限制

- 在平板端 `TabletInstaller.update_boot` 注入启动写入错误，再让 ESP 恢复抛出异常。旧代码只尝试写新镜像。0013 在原条件外用 `finally` 确保尝试一次已有的启动备份。测试分别让这一步成功和失败，检查异常链与写入次数。实际故障仍可能使设备无法启动。
- 电脑端 `tools/installer/main.py` 的试启动不健康和读回不一致两条路径也先恢复 ESP。若这一步报错，后续恢复可能中断。电脑端涉及重新连接和活动槽位检查，本轮未修改。已有模拟测试仅覆盖常规回滚、中断续跑与缺少本机备份时拒绝继续。
- 在平板上选择全新安装、Android 64 GiB、填写测试账户，退回欢迎页再检查更新。迁移旧容量校验后，自更新会因携带安装参数而报错。0012 在启动任一新操作时清空布局、容量和账户。模拟发布和分区验证安装环境更新能完成。
- 上游自更新从原项目获取新版，可能切回未定制的安装器。补齐当前环境时还要求镜像与运行环境相符。未验证真实在线更新、完整 APFS 组装、刷写、断电恢复或 OPD2409 12 GB + 256 GB 真机。

## 补丁取舍

| 旧编号 | 来源与结论 |
| --- | --- |
| 0002、0003 | cyq1017 的 `73d6cfa9`、`c945fe22` 已含目录创建和首次启动写入失败回滚及测试，移除。 |
| 0005、0006 | wuyi-levard 的 `bdf49124` 和 cyq1017 的 `e8425f35` 已含系统盘参数检查与电源测试，移除。 |
| 0008 | cyq1017、yzddmr6 的 `31a078eb`、`9482002a` 已含文件身份判断和软链接打包验证，移除。 |
| 0001、0004、0011 | 保留型号、USB 只读提示、欢迎页重启保护。沿用新版检查更新按钮，新增对排队更新动作的拦截。 |
| 0007、0009、0010、0012 | 保留预检提示、写盘及缓存测试、最小容量防护、分区协议和旧 ESP 状态检查。其余由上游提供。 |

新旧差异见[补丁目录](../patches/README.md)。发布附件摘要已与清单核对，固定的清单摘要见 [PREBUILT.sha256](../PREBUILT.sha256)。按上游 `expected_components` 计算，纯净标签的组件标识与清单相同，应用补丁后仅安装器不同。该比较不能代替实际构建。未另行发布镜像或原厂文件。

## 暂缓或待验证

- [#763](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/763) 修改 USB 休眠请求和唤醒时的锁状态。尚未验证超时与唤醒并发，单独引入还会偏离配套预构建驱动。仅测试发布版的 USB 路径。
- [#780](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/780) 与本仓 0004 的 USB 提示重叠。它还在启动、联网及异步检查回调时判断电脑操作标记。两套界面协议不同，本轮保留已有实现，未引入这些额外检查。
- [#657](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/657) 电池供电时息屏播放掉电、[#773](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/773) 局部闪动均未按报告条件实测。
- [#681](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/681) 并行下载随发布版进入。离线 HTTP 测试覆盖正常分段、断流和续传。[先前审查](upstream-03aee499.md)记录的异常响应、重复计数和写入失败后线程退出问题仍需专项验证。
