# 从 v1.0.1 到 v1.2.0 的补丁对照

2027-01-01，以本分支 `eab01fa` 的 78 份有效补丁对照[上游 v1.2.0](https://github.com/yzddmr6/onepluspad-2pro-macos/releases/tag/v1.2.0) 的 `f54fbf6c57a8a744725562eb211d82712d6c9869`。当前构建仍用 v1.0.1。两个标签间有 286 个提交，1,003 个文件变化。新版 TurnipMetal 固定在 `13d1782c909ceb9c2be45ab45d6e3fd8f5826193`，不能混用旧版预构建包或图形驱动。

## 发布归档

在临时目录核实发布元数据、摘要文件及四个归档。摘要文件 `PREBUILT-SHA256SUMS` 自身 SHA-256 为 `3f0154a47ed96b78764a26abd8c8782bc72a38f472f7360af1666d8e01544649`。`prebuilt-manifest.json` 摘要匹配，下列文件大小及 SHA-256 均与清单和 GitHub 元数据一致。此次未下载或验证上游 `installer.img`，未改本仓的生产校验文件。

| 归档 | 字节 |
| --- | ---: |
| boot | 448787 |
| host-tools | 754614 |
| kernel | 8293220 |
| userland | 8181299 |

## 整套试应用

[检查脚本](../tests/installer/check-patch-queue)从指定提交导出临时源码，按文件名顺序检查。能正向应用就保留在临时树中，不能应用的只检查反向匹配，失败则跳过并记录首个错误。后续补丁可能依赖前面跳过的改动。该结果不能用于自动删补丁或决定发布。运行 [run-migration](../tests/installer/run-migration) 时会在日志中逐一列出文件及结果。

| 结果 | 数量 | 编号 |
| --- | ---: | --- |
| 正向应用 | 15 | 0001、0007、0009、0010、0013、0016、0055、0062、0084、0085、0086、0087、0093、0095、0106 |
| 反向匹配 | 3 | 0042、0050、0056 |
| 原补丁不能直接应用 | 60 | 其余编号，按[补丁目录](../patches/README.md)逐项核对依赖和实现 |

三份反向匹配分别对应上游的[电池温度单位](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/a06e24a8)、[Wi-Fi 字节计数](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/d9254280)及[蓝牙接收尾段](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/ce836015)。在固定旧基线上仍需保留。正向试应用后的副本通过 `bench-frame-trace`、`thermal-envelope-governor`、`gpu-opp-policy` 三组主机测试，未覆盖全部 15 份补丁。

不能直接应用的补丁中，0090 的 GPU 驻留、0100 的 USB 唤醒、0101 的充电服务退出和 0102 的弱供电问题已有相关上游提交 `63b0d8d4`、`0ce6e8e9`、`a2d64448`、`6bf26fb2`。迁移时应先对新版回放下游反例，单凭主题相同无法确定覆盖了所有故障路径。

## 写入顺序的对照方法

[原版对照结果](installer-comparison.md#与上游-v120-的对照)使用同一份模拟输入。原版和候选版的 VERSION 都是 1.2.0，[测试](../tests/installer/compare-gpt.py)须明确传入原版 `release`、隔离候选 `candidate` 或现用分支 `downstream`，并核对版本。候选的四项断言在未修改的 v1.2.0 上全部失败，包括正常写表时缺少写前校验。不得修改 VERSION 来切换测试预期。

## 安装器候选

[0021–0025](../tests/installer/v1.2.0/0021-0025-installer-guards.patch)将分区表、擦除目标、预检与恢复重连检查移到新版。详见[提前写回启动镜像的反例和复核](installer-1.2.0-guards.md)。GitHub Actions 在一次性工作树里对该提交运行上游 `pr-check`，与构建目录隔离。

在这一阶段后，[既有候选 0026](../tests/installer/v1.1.0/0026-android-originals.patch)可以原样应用。电脑端 7 项、模拟平板端 4 项、跨版本备份 4 项定向回放通过，覆盖清单和镜像一起截短、B 槽恢复、系统更新后旧备份失效及恢复中断。不接收仅供运行期间周转的 `earlier-backup` 记录。此验证不能保证重新分区期间始终有可恢复的原件。

[0027–0032 的迁移与复核](installer-1.2.0-resume.md)覆盖首份备份、移动 ESP 前还原启动镜像、原地重装、两端续装进度和设备身份。当前安装环境没有启用这些候选补丁。
