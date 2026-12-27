# Pad Mini v0.5.3 对 Pad 4 Pro 的参考价值

2026-12-27 核对 [Mini 发布页](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/releases/tag/v0.5.3)、[版本差异](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/compare/v0.5.2...v0.5.3)和相关源码。标签指向 [55fb0749](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/55fb07490db20b89239cc6276666e7a757519d38)，该提交仅更新校验清单和五个组件包。两个标签相差 99 笔提交，下面列出按本仓安装风险选读的改动。未执行或移植第三方镜像、脚本和驱动。

| Mini 改动 | 在 OPD2409 上的取舍 |
| --- | --- |
| [#111](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/42575850b2d022032fb844c56ce6949b687c9cd4) 替换前备齐运行文件和配置 | 采用先准备再写入的顺序。Mini 导入的是三个运行文件。我们在内存中准备内核、初始内存盘、设备树和启动参数。 |
| [#163](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/1902829aaab4401cb88891a23f545cd9f2c535b9) 区分读取失败和未初始化 | 采用检查失败即停止的原则。匹配镜像不可用时不能继续清除数据。Mini 的 Data 种子和 Fastboot 探测流程不适用。 |
| [#109](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/b0f71c1d78768c2f2f34812551184e9d003e06c2) 发布前验证整套组件 | 在 GitHub 运行器上核对同次构建的安装器和引导文件。不发布安装镜像。 |
| [#157](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/126907f5c02e9f3b2ed12f8460572f42f55caf51) 升级时拒绝重置数据参数 | Mini 的 SHNGROOT、SHNGDATA 和双槽更新协议与本项目不同。保留 0012 对全新安装与维护操作的隔离。 |
| [#62](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/3894c4c74dafa75639faa0ffa34b7239049d90f0) 校验 HTTP 分段响应 | 可供后续下载器专项测试参考。Mini 对 IPSW 做定长范围读取，本项目的发布附件还支持整文件响应和断点续传，直接照搬会拒绝合法响应。 |
| [#112](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/2a79ae23b) 电量采样恢复和 [#185](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/commit/a2ee1d094) 重新核对 Wi-Fi 接入点 | OPD2515 使用 SM8845P，OPD2409 使用 SM8750。UCSI 消息长度、超时和无线固件状态机需要针对本板验证。没有证据表明重试入网能解决已连接后断网的问题。 |

Mini 所称的无损升级针对它自己的已安装布局。**本仓全新安装仍会清除用户数据，双系统也一样。** 同为 12 GB + 256 GB 不能证明分区、固件或引导文件通用。

## 0014 如何保护首次安装

旧版在写 GPT、格式化 ESP、清除用户数据后，才下载与运行环境匹配的 `installer.img`。定制安装器的初始内存盘与上游原版不同，下载原版会在清机后才失败。

现在，触屏全新安装先把本次安装环境下载到内存工作目录。沿用 `erhai-self-image` 核对内核、初始内存盘、设备树和启动参数，复查电量，再允许写盘。进入原来的 ESP 安装步骤时使用同一份已检查文件并读回验证。续装时若原有环境匹配，可直接复用，避免重复下载或额外占用 ESP。预检失败只在界面报错，原 ESP 日志和续装记录保持不变。

这里的顺序取代[上游架构说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/docs/ARCHITECTURE.md#L234)中全新安装先格式化 ESP 再取镜像的顺序。下载时检查页显示传输进度。断网时已收到的 `.part` 留在内存文件系统 `/run/erhai`，同一次启动内可重试续传，重启后需重新下载。校验失败的片段按原有规则丢弃。更新和重装沿用原来的 ESP 下载路径。

| 验证 | 能说明什么 |
| --- | --- |
| OPD2409 模拟首次安装 | 使用 12 GB 内存输入和 256 GB GPT，项目号 24924。断网、错版、文件不完整或下载后电量低于门槛且未充电时，不分区或擦除。正常输入只下载一次，完成 Android 64 GiB、macOS 153 GiB 的模拟事务。 |
| 已有 ESP、续装或更改容量 | 经触屏后端模拟中断后重新进入，预检失败时不以可写方式挂载 ESP。已有环境完整时可以离线复用该环境。 |
| 主线构建 | 运行器使用现有 `--release-base` 指向自身回环地址。从构建产物中提取安装环境元数据，沿用上游下载器和校验器，核对四个文件并测试拒绝另一份初始内存盘摘要。只提供一次构建的安装镜像给运行器自身。 |

**仍需私有镜像源。** 工作流中的 `127.0.0.1` 只用于运行器自测，不能作为平板的下载地址。实际部署需要在构建时将 `--release-base` 设为平板可访问的私有地址，在该地址的 `v0.17.0/` 目录提供这次生成的 `installer.img` 和与内嵌清单匹配的 boot、host-tools、kernel、userland 四个归档。目录约定见[上游构建说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/docs/BUILD.md#L289-L307)。不能用上游同版本的原版安装镜像代替定制镜像。本仓没有部署对外下载服务，也没有上传镜像。

## 0015 在清除数据前核验发布归档

在 0014 的基础上，触屏全新安装会在内存里下载 boot、userland、kernel、host-tools 四个归档。每份都必须符合安装环境内嵌清单的 SHA-256。缺少清单或条目、归档不可用、摘要不符时，检查阶段停止。全部通过后复查电量，再进入写盘流程。组装时从内存目录复制到工作分区，沿用原校验与解包逻辑。同一次正常安装不重复从网络获取归档。

- 同一次启动内重试会复核缓存，重新获取已损坏的文件。部分下载沿用原有续传逻辑。检查页累计显示镜像和归档的传输量，远程总量为估算值。
- 重启会清空内存。即便已经格式化 ESP，只要恢复记录还没确认 `erase:userdata` 完成，仍需先核验归档。更换容量而重新开始安装也要检查。检查失败不能撤销上次中断前的写入。
- 已记录擦除完成的续装保留原有工作分区缓存路径，缺少的文件仍需联网。维护页更新、保留式重装和电脑安装不增加此预检。
- GitHub 完整构建会从初始内存盘提取下载地址和摘要清单，与固定清单逐字节比较。运行器从上游取回四个归档，再经本机 HTTP 服务和安装器下载逻辑读回。这个地址只供运行器自测。

**范围限制**　约 13 GiB 的系统文件下载、归档解包和真实 APFS 组装仍在分区之后。后续断网或写盘故障仍可能中断安装。模拟分区和回环测试没有操作平板。
