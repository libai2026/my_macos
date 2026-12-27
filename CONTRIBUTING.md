# 维护 OPD2409 分支

## 第一次核对设备

先在“设置 → 关于本机”记录型号、物理内存、存储容量和完整的 ColorOS 版本号。内存扩展不计入物理内存。可以直接使用[兼容性反馈表](https://github.com/libai2026/my_macos/issues/new?template=device.yml)。不必连接电脑或更改任何设置。

| 证据 | 能确认的范围 |
| --- | --- |
| [社区记录](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/245#issuecomment-7952604332) | OPD2409 的 256 GB 版本有人在 v0.14.1 使用 Android 和 macOS 双系统。该记录未说明内存，且当时遇到手写笔问题。 |
| [适配者记录](https://github.com/cescqh-cloud/pad4pro-macos#实机验证状态) | 16 GB + 512 GB 机型有升级和启动记录。 |
| [启动模式差异](https://github.com/cescqh-cloud/pad4pro-macos/issues/3) | 同一型号在不同固件和解锁状态下进入引导程序的表现有差异。 |
| [本仓库的自动检查](https://github.com/libai2026/my_macos/actions/workflows/opd2409.yml) | 仅核对代码、模拟输入及构建结果。12 GB + 256 GB 的真机启动、日常使用与恢复要分别记录。 |

## 修改与验证

1. 从最新的 `main` 创建分支。用 `git submodule update --init` 取回固定版本，先检查子模块内有没有自己的未提交修改。
2. 本仓库直接维护测试和工作流。修改上游代码时，先阅读其贡献指南，再按[本地源码补丁流程](patches/README.md)导出差异。GitHub Actions 会在检查和编译前分别应用补丁。
3. 提交拉取请求，说明适用配置、可复现的现象和验证范围。检查工作流、子模块地址和新增代码后再合并。合入主线后按改动范围选择检查、预览或构建，纯文档变更可手动运行。
4. 验证记录应包含本仓库提交、上游版本、Actions 链接和测试阶段。只公开必要的脱敏片段。

开发分支可以在本地按问题分别提交，每项先做定向模拟。积累一批提交后一次推送，已有拉取请求会自动检查该批次的最新提交。需要完整验证时，在同一提交上手动运行一次 `installer`，核对工作流记录中的提交号。前期的[启动备份与触屏续装审查](docs/reviews-0026-0029.md)保留了当时的测试和构建链接。

## 跟进上游版本

回移单项修复时，先查相关 Issue、PR、维护者回复和实际提交，核实当前固定版本能否复现。保留原作者、许可和回归测试，在本仓库的 PR 中记录改前与改后结果、未覆盖场景及移除补丁的条件。审查最终差异并等 `check` 通过后再合并。上游 PR 的关闭状态本身不能说明修复已进入发布版。

主线只跟进有发布附件的版本。不要将上游开发分支与旧版预构建包混用。以下命令只检查元数据。

```sh
git -C upstream fetch origin main --tags
git -C upstream log --oneline HEAD..origin/main
git -C upstream show origin/main:VERSION
gh release list --repo yzddmr6/onepluspad-2pro-macos --limit 5
```

选定标签后，核对源码差异、许可和发布说明，确认对应的 `PREBUILT-SHA256SUMS`。上游版本可能被标为预览版，请用明确的标签查询。

```sh
tag=v0.17.0
gh api "repos/yzddmr6/onepluspad-2pro-macos/releases/tags/$tag" \
  --jq '.assets[] | select(.name == "PREBUILT-SHA256SUMS") | .digest'
git -C upstream rev-parse "$tag^{commit}"
```

审核通过后，在新分支将子模块切到对应标签，更新 `PREBUILT.sha256`、README 版本及链接。容量变化要先复核分区和对齐规则，再决定是否更新预期值。若升级失败，可通过回退本仓库的升级提交恢复源码指针与校验文件。Git 回退不能恢复平板数据。

## 源码标签

本仓库使用 `vX.Y.Z-opd2409.N`。前缀 `vX.Y.Z` 与上游标签一致，`opd2409` 表示目标机型，`N` 是该基线下从 1 开始的修订号。例如同一基线从 `v0.16.0-opd2409.1` 递增到 `v0.16.0-opd2409.2`，升级到上游 `v0.17.0` 后从 `v0.17.0-opd2409.1` 开始。上游下载地址和 `upstream/VERSION` 仍使用原版版本号。

本仓库旧标签 `v0.16.0` 作为历史别名保留，与 `v0.16.0-opd2409.1` 指向同一提交。后续只发布带后缀的源码标签。标签不代表真机验证或镜像发布。

| 本仓库标签 | 本仓库提交 | 上游提交 | 完整构建 |
| --- | --- | --- | --- |
| [v0.16.0-opd2409.1](https://github.com/libai2026/my_macos/tree/v0.16.0-opd2409.1) | [7167f21](https://github.com/libai2026/my_macos/commit/7167f216ebf09bb58a2cd9ffa4f0a3eef683cfb6) | [99d7077f](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/99d7077fe9ae0889d7c428395dc91a27b5b6fb83) | [OPD2409](https://github.com/libai2026/my_macos/actions/runs/51918010590) |
| [v0.16.0-opd2409.2](https://github.com/libai2026/my_macos/tree/v0.16.0-opd2409.2) | [5072023](https://github.com/libai2026/my_macos/commit/5072023bb55678cd695e116797383ae35de26735) | [99d7077f](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/99d7077fe9ae0889d7c428395dc91a27b5b6fb83) | [OPD2409](https://github.com/libai2026/my_macos/actions/runs/51922616477) |
| [v0.16.0-opd2409.3](https://github.com/libai2026/my_macos/tree/v0.16.0-opd2409.3) | [5943c3a](https://github.com/libai2026/my_macos/commit/5943c3a2055e90a9927635ce8f57681a20c4d283) | [99d7077f](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/99d7077fe9ae0889d7c428395dc91a27b5b6fb83) | [OPD2409](https://github.com/libai2026/my_macos/actions/runs/51929177631) |
| [v0.16.0-opd2409.4](https://github.com/libai2026/my_macos/tree/v0.16.0-opd2409.4) | [99bcb52](https://github.com/libai2026/my_macos/commit/99bcb525789915121a15fc55323b81d9ccd77248) | [99d7077f](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/99d7077fe9ae0889d7c428395dc91a27b5b6fb83) | [OPD2409](https://github.com/libai2026/my_macos/actions/runs/51942943629) |
| [v0.16.0-opd2409.5](https://github.com/libai2026/my_macos/tree/v0.16.0-opd2409.5) | [b982e98](https://github.com/libai2026/my_macos/commit/b982e98c69f2c7a85399882a3a1609237eff7209) | [99d7077f](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/99d7077fe9ae0889d7c428395dc91a27b5b6fb83) | [OPD2409](https://github.com/libai2026/my_macos/actions/runs/51945606084) |
| [v0.17.0-opd2409.1](https://github.com/libai2026/my_macos/tree/v0.17.0-opd2409.1) | [94e0b67](https://github.com/libai2026/my_macos/commit/94e0b674cf21d3d36d2d98c9e3274320a491e691) | [8ba1bacd](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/8ba1bacd308cd8c9f370867ffa0f331450a854c4) | [OPD2409](https://github.com/libai2026/my_macos/actions/runs/51961692082) |
| [v0.17.0-opd2409.2](https://github.com/libai2026/my_macos/tree/v0.17.0-opd2409.2) | [ea86133](https://github.com/libai2026/my_macos/commit/ea86133c773415df20ac28b86508c82303cb6365) | [8ba1bacd](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/8ba1bacd308cd8c9f370867ffa0f331450a854c4) | [OPD2409](https://github.com/libai2026/my_macos/actions/runs/52035882207) |

1. 只回移上游修复时，用 PR 和本仓库提交号记录差异，保留原标签。上游发布新版本后，先按上节流程审查升级，移除已被新版本包含的补丁。
2. 升级 PR 合入后，在同一笔 `main` 提交上确认 `check`、`preview`、`installer` 全部成功。仅通过 PR 检查或有任务跳过时，先运行完整构建。
3. 核对下列命令的结果。例中使用首个已验证的版本。发布新版本时，设置对应完整构建的 `commit` 和修订号 `revision`。命令只读，从目标提交取版本，不依赖当前工作区切到了哪个版本。

```sh
(
  set -eu
  commit=7167f216ebf09bb58a2cd9ffa4f0a3eef683cfb6
  revision=1
  pin=$(git rev-parse --verify "$commit:upstream")
  version=$(git -C upstream show "$pin:VERSION")
  upstream_tag="v$version"
  tag="$upstream_tag-opd2409.$revision"
  source=$(git -C upstream rev-parse --verify "refs/tags/$upstream_tag^{commit}")
  test "$pin" = "$source"
  printf '%s  main=%s  upstream=%s\n' "$tag" "$commit" "$pin"
)
```

4. 在目标提交上按输出的带后缀名称创建附注标签，写明上游提交、下游补丁、构建链接和验证范围。只推送这个标签，然后复核远端标签指向。若同名标签已存在，先核对记录，禁止强推或移动标签。不要把上游本身的 Git 标签批量推到本仓库。
