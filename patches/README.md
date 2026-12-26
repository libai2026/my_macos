# 本地源码补丁

本目录按编号保存源码补丁，逐文件沿用上游许可。0012 中的 `tools/installer/layout.py` 沿用 [GPL-2.0-only](../LICENSE)，其余改动沿用 [BSD-2-Clause-Patent](BSD-2-Clause-Patent.txt)。不收录固件、镜像、设备信息或密钥。

| 编号 | 来源 | 验证范围 |
| --- | --- | --- |
| 0001 | 本仓库的安装界面修正 | 页眉和后端报告的型号显示 |
| 0002 | cyq1017 · [PR #667](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/667) · [73d6cfa9](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/73d6cfa9cbcdaf5fdc07a5ee06fda7dbda638ea1) | 模拟电脑安装后缺少 `EFI/erhai-installer` 时，更新会在下载前创建目录。 |
| 0003 | cyq1017 · [PR #696 的维护者说明](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/696#issuecomment-8077515243) · [c945fe22](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/c945fe2230f71a9f1f06116d58a2af33787152af) | 模拟首次写入 `boot_a` 抛出 `OSError` 时尝试恢复备份。系统已替换时不恢复旧 ESP 文件。持续写入故障仍可能使恢复失败。 |
| 0004 | 本仓库 · [上游 Issue #720](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/720) | 在有电脑操作标记时验证触屏端只显示提示，不执行排队的关机或重试操作。 |
| 0005 | wuyi-levard · [#650](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/650) · [bdf49124](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/bdf4912484fa90ac72b2990f09bb1f78dd01fbcc) | desktop 与带种子的 boot 均要求 `--persistent-data --esp`，无种子的临时启动仍可用。 |
| 0006 | cyq1017 · [#618](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/618) · [e8425f35](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/e8425f351821e27c5734483256298096780b9637) | 主机模拟弱电源、充电切换、低电量和遥测恢复，仅增加测试。 |
| 0007 | cyq1017 · [59df5e77](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/59df5e7763b0059c1e4a2c92668b194673f27c1a) · 下游适配 | 下载前检查 Linux 主机能否运行 `unshare -r true`，仅显示当前限制，测试实际诊断。 |
| 0008 | cyq1017、yzddmr6 · [#694](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/694) · `31a078eb`、`9482002a` | 按文件身份判断是否需要复制，测试软链接输出目录。 |
| 0009 | cyq1017、yzddmr6 · [#695](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/695) · `3495f905`、`b541988e` | 主机整盘同时写备份 GPT，分阶段仍由 finish 收尾。缓存键在原有 root_identity 间接覆盖的基础上显式纳入写盘脚本。 |
| 0010 | yzddmr6 · [8cbc2027](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/8cbc202725c5405303e51d6f6a4baa6a322665d9) | 扣除头、位图和 24 GiB 下载区后，按页计算最多 40 GiB 的工作区。组装函数按板级配置拒绝不足 64 GiB 的分区。 |
| 0011 | yzddmr6 · [#721](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/721) · [eb9659ba](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/eb9659ba89c3d1021c868fda248ccd9644bd151c) | 两个欢迎页提供重启，检查 USB、忙碌状态和过期事件。 |
| 0012 | yzddmr6 · [#732](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/732) · [d7aff8f2](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/d7aff8f2edccd2b8fd72963f6c1c68cc58cc4231)、`8cbc2027` | 全新安装时选择系统分区大小，同步回移界面、协议、服务端、文档与中断恢复检查。 |

0011 沿用已有重启动作。0012 将缺省值与当前屏幕显示的容量对齐，拒绝非法输入和重装时调整大小。读取 ESP 记录时先比对当前分区表，避免改布局后断电时把旧记录当作续装依据。触屏按整数 GiB 选择，Ubuntu 的默认值可能与电脑端按对齐单位均分的结果略有不同。更新和重装不重新划分容量。任一补丁都不包含上游安装器自更新功能。

0008、0009 各自整合原始修复和维护者后续修订。0009 保留模拟写入断言，增加缓存测试。0010 使用本版已有的板级配置和最小容量检查。测试覆盖恰好 64 GiB、低于下限和 221 GiB 的合成输入。OPD2409 的 256 GB 默认双系统分区大于 64 GiB。这里的 GPT 指 macOS 系统盘内部的分区表，没有更改平板物理盘的分区布局。CI 不运行需要真实 APFS 工具的系统卷替换测试。

0005、0006 保留上游原始补丁。0007 保留原作者，调整诊断并改用预检入口验证成功路径和缺失软件包提示。三项的依赖、验证范围及其余候选见[逐项审查记录](../docs/upstream-03aee499.md)。

0002 和 0003 是上游 `dev` 的原始提交补丁，包含回归测试。升级子模块时逐项确认新版本已包含等效修复和测试，再移除对应补丁并复跑检查。PR #696 显示已关闭，维护者另行收录了作者的提交。

0004 的判断依据是 `/run/installer-host`。触屏端开始事务时，如果发现电脑在本次启动期间通过 USB 执行过命令，就提示在电脑上查看进度，停用本页重试、关机等操作。标记会保留到本次启动结束，无法说明电脑端当前进度。该补丁不监控事务开始后新接入的电脑。升级时需复核上游的会话判定、错误恢复和界面协议。

目录测试使用模拟下载。[构建脚本](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.16.0/tools/installer-build#L609-L612)默认指向上游发布的安装镜像。[镜像校验](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.16.0/boot/installer/erhai-self-image#L49-L65)要求内核、初始内存盘和设备树与运行环境匹配。定制补丁会改变初始内存盘，端到端验证需要匹配的安装镜像。以上测试无法判断 [OPD2409 升级后卡开机的报告 #726](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/726) 的原因。

## 修改现有源码

从干净的主仓库和子模块开始，在仓库根目录执行以下命令。已有本地修改时先保存，不要重置子模块。

```sh
git submodule update --init --recursive
scripts/apply-patches
```

脚本把已有补丁应用到子模块的暂存区。此时可直接编辑 `upstream/` 内的源码。用 `git -C upstream diff` 查看这次的新改动。新增文件需先用 `git -C upstream add -N -- 相对路径` 标记。导出前不要暂存这次新改动。

以下示例只导出安装界面的文本改动，文件名请用未占用的下一个编号。检查补丁内容、署名和许可后再提交。

```sh
git -C upstream diff --check
git -C upstream diff -- boot/installer/ui/ui.c > patches/0013-installer-ui.patch
git add patches/0013-installer-ui.patch
git diff --cached --stat
```

主仓库只跟踪补丁和上游提交号。不要把仅存在本机的子模块提交用作公开构建输入。补丁应用后主仓库可能显示子模块有本地改动，这是预期行为。要继续开发下一个补丁，可在子模块中暂存刚刚已导出的对应文件，或使用新的干净检出重新应用整套补丁。

## 云端行为

检查与构建任务分别检出同一版本，按文件名顺序应用相同补丁。任一补丁应用失败时任务停止。更新上游后若有冲突，请在干净检出中重做相关补丁。当前构建目标是安装环境，未编入该环境的驱动和内核修改需要另设对应的构建与测试任务。
