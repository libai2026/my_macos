# 本地源码补丁

本目录保存可公开的源码差异。当前的 `0001-installer-model.patch` 只修正安装界面的页眉和型号显示，沿用上游文件的 BSD-2-Clause-Patent 许可。只在此目录顶层放置按顺序编号的 `*.patch`，例如 `0002-installer-ui.patch`。不收录固件、镜像、设备信息或密钥。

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
git -C upstream diff -- boot/installer/ui/ui.c > patches/0002-installer-ui.patch
git add patches/0002-installer-ui.patch
git diff --cached --stat
```

主仓库只跟踪补丁和上游提交号。不要把仅存在本机的子模块提交用作公开构建输入。补丁应用后主仓库可能显示子模块有本地改动，这是预期行为。要继续开发下一个补丁，可在子模块中暂存刚刚已导出的对应文件，或使用新的干净检出重新应用整套补丁。

## 云端行为

检查与构建任务分别检出同一版本，按文件名顺序应用相同补丁。任一补丁应用失败时任务停止。更新上游后若有冲突，请在干净检出中重做相关补丁。当前构建目标是安装环境，未编入该环境的驱动和内核修改需要另设对应的构建与测试任务。
