# 2026-12-26 上游开发分支审查

对比 [v0.16.0 到开发分支 03aee499](https://github.com/yzddmr6/onepluspad-2pro-macos/compare/99d7077fe9ae0889d7c428395dc91a27b5b6fb83...03aee4990260644e69be3176de9745f4fc33c84d)，共 43 笔。下游起点为 [修订版 2](https://github.com/libai2026/my_macos/tree/v0.16.0-opd2409.2)。逐笔检查变更范围、依赖和补丁能否单独应用，再对拟采用的三项做源码复核和定向测试。其余 40 项中，2 项已有补丁，1 项转为风险提示，37 项暂缓。暂缓项没有全部编译或实机验证。

| 提交 | 处理 | 判断依据 |
| --- | --- | --- |
| [afa79040](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/afa79040fdaec9a2fbef19bb718f8410ef0c78a8) | 暂缓 | 调整 XNU 允许 CPU 休眠的时机。需要配套内核构建和重复冷启动、睡眠测试。 |
| [7097223c](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/7097223c803309e8a0502406b485eb72861110bb) | 提示 | 上游撤回 v0.16.0 启动时丢失 CPU 已修复的说法。已在本仓库 README 提醒，保留原始发布记录。 |
| [bdf49124](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/bdf4912484fa90ac72b2990f09bb1f78dd01fbcc) | 0005 | 持久系统盘须支持从 ESP 读取设备身份。两个命令入口均复现了旧版漏检，保留无种子的临时启动。 |
| [e8425f35](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/e8425f351821e27c5734483256298096780b9637) | 0006 | 追加弱电源波动、充电切换及失效恢复的通知测试。沿用现有驱动逻辑。 |
| [bb625f3c](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/bb625f3ca7d6757addf1d1fbf52e2f51b949ccaf) | 暂缓 | 增加 XNU 编译选项，包括 AppleDouble、PFZ 等。旧内核不含这些功能。 |
| [59df5e77](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/59df5e7763b0059c1e4a2c92668b194673f27c1a) | 0007 | 在下载前探测主机能否运行 unshare。改用只读诊断并验证实际提示。 |
| [73d6cfa9](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/73d6cfa9cbcdaf5fdc07a5ee06fda7dbda638ea1) | 已有 | 0002 已处理电脑安装后缺少更新目录的情形，保留模拟回归。 |
| [46097457](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/460974573f0a562a165a059e622b5a2c3cccced3) | 暂缓 | 静态 30 Hz 需要配合 efaf434b 与 1d74f0fe 处理触控和低帧率视频。 |
| [f8b058b5](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/f8b058b55fca630ebb07d5d94625a8f60f56cf11) | 暂缓 | 依赖扩充后的内核配置。关闭断言和启动自测需要配套内核回归。 |
| [422db854](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/422db854c037da00d09441661b6168cc59662d66) | 暂缓 | 共享 IOHIDEvent 声明并改变驱动构建键。需联测传感器与触控。 |
| [d1281e47](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/d1281e476bf7f7822bf24cc655520141b8c87b19) | 暂缓 | 笔压和倾斜事件依赖共享 HID 声明与新触控驱动。 |
| [269efd92](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/269efd92965dd43cd1b31861ceb132586889f9b9) | 暂缓 | 键盘盖离机连接新增蓝牙用户服务。需验证配对和与屏幕键盘的联动。 |
| [5e4138b1](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/5e4138b1a50a897345a591d7745ae6aef55839c7) | 暂缓 | touchlat 增加笔延迟测试。当前缺少对应事件路径和测量设备。 |
| [90273fc3](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/90273fc3d346dea1167642719b0fdb3df0f2ec5c) | 暂缓 | iSCPreboot 涉及 APFS 工具版本和已安装容器的更新写入。需要空间不足与掉电恢复验证。 |
| [e3919a5c](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/e3919a5c3e7d012f5cb2321f6a3a731ef5f641ec) | 暂缓 | 平板自更新与现有 USB 提示和协议测试冲突。定制安装环境还需匹配的镜像来源。 |
| [e50eb889](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/e50eb889e57b2ece6c46cb3b446c2e228c6140e4) | 暂缓 | 依赖自更新，改为目录切换与异步检查。需要覆盖断电、空间不足和菜单指向。 |
| [35521fde](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/35521fde78729d9ec963f20fec58de8ac007f484) | 暂缓 | 平板自更新功能尚未引入，暂不采用操作说明。 |
| [01817642](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/01817642b2b03aaf0114092208b8ad24dc3bf121) | 暂缓 | 镜头阴影校正使用原厂调校表。需确认数据再分发许可和模组适配。 |
| [5a77dded](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/5a77dded7b4e46f513cb38a2421d0766660eded7) | 暂缓 | 修正手写笔与键盘盖对屏幕键盘的影响，涉及 HID 判断、驱动和用户态配合。 |
| [8c84e7b2](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/8c84e7b2e8103cdd87808295383034f8ddacedba) | 暂缓 | 0.17.0 更新记录包含本基线尚未实现的特性。 |
| [59fa96f7](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/59fa96f7668b33ae819dfc8fff883c0d5d08a3d5) | 暂缓 | 彩色光感依赖共享 HID 事件与传感器驱动，需核对实机光感数据。 |
| [119e52ff](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/119e52ff3455c2779f10b7fdb55bdc876073f682) | 暂缓 | 减少色彩矩阵日志仍需重编显示驱动，安装环境编译无法验证。 |
| [93a49b9d](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/93a49b9dc7889ff80a4d327b41fb0a81e11c9b56) | 暂缓 | 非线性音量映射影响音频驱动。需真机验证音量曲线。 |
| [35daa51e](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/35daa51ef0fc7f8f8961e84958882c2ff3153405) | 暂缓 | 原彩与音量曲线的发布说明等待对应功能。 |
| [2a37c50c](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/2a37c50c96c985f600c0b78c109ebc3a1a932df6) | 暂缓 | 后摄马达控制改变相机接口，需配套驱动和硬件验证。 |
| [1fba63b0](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/1fba63b0a5f304f51b671335659aaa64ae8e70c5) | 暂缓 | 自动对焦依赖前一项马达控制，不能单独验证。 |
| [123511ea](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/123511ea2d5179cf0b958309323a27b7c0b23e06) | 暂缓 | Metal 空汇编处理需对应图形编译器和运行时验证。 |
| [52275b23](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/52275b231fe6321b0566c56cbfff55e5313ed143) | 暂缓 | 片元重心坐标涉及图形编译与插值结果，现有安装环境测试不覆盖。 |
| [b72876d1](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/b72876d1bfd75c59c6f1eef31f7c83d7c3530713) | 暂缓 | 拿起笔时限制至 120 Hz，需要笔、显示和用户程序共同切换。 |
| [a0e8420c](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/a0e8420cfc715f0d0b6f43e7f4b22e3a449b9034) | 暂缓 | 并行下载解析异常未完整传回主线程，分段重试退回整文件响应时出现重复传输和进度多计。详见下文。 |
| [a79fb7a4](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/a79fb7a4679f1eb3995d5836eefc31c846b583b2) | 暂缓 | 相机、笔、并行下载与图形功能仍未纳入本版，暂不采用发布说明。 |
| [9ba6be7d](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/9ba6be7d159a7f8611ff5d8bcb624494ca789f85) | 暂缓 | 触控看门狗复位后重新加载固件，当前 Nt36536 源码不能直接应用。 |
| [efaf434b](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/efaf434b7120c3cc3df8fb6880653db12fa617b7) | 暂缓 | 防止截短静态画面的长帧，依赖 30 Hz 显示路径，需触控和刷新率切换测试。 |
| [1d74f0fe](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/1d74f0fe5b5d5c4d37bb2056c3e34fe9e4143b5e) | 暂缓 | 100 毫秒静态判断依赖长帧修正，需验证 24 和 30 帧视频。 |
| [5b19a907](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/5b19a90718a46729270ebc2ec9b92824737d71ae) | 暂缓 | 为另一电量读取源拆分字段归属，尚未确认 OPD2409 需要该路径。 |
| [0bdbf2e4](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/0bdbf2e421405c4e066af21f1519ccc29edb7ac6) | 暂缓 | 重构启动时设备树遍历以支持电量计，需覆盖既有板型的启动流程。 |
| [4b18181b](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/4b18181b2db7237a3dd73fea0990b4da73654371) | 暂缓 | 从设备树发布应用处理器读取的电量计，依赖前项解析器与对应硬件。 |
| [6a54c5e7](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/6a54c5e7bd811de79a84e3c77da35f79b83ba870) | 暂缓 | bq27z561 电量读取需先确认板型、电量计和充电路径。 |
| [65739f14](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/65739f14ca0638ff6f057bafe6eb867806f1d7e6) | 暂缓 | 修正并行下载对无长度响应的处理。现有串行实现已有空值保护。 |
| [8f714e7a](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/8f714e7a78d3e3139ec11073d5e9b1288d260133) | 暂缓 | 缩进表头修复针对 e50eb889 引入的 set_installer，当前基线无此函数。 |
| [c945fe22](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/c945fe2230f71a9f1f06116d58a2af33787152af) | 已有 | 0003 已处理启动分区写入 OSError 时的回滚尝试。 |
| [9683250c](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/9683250c8d6d8ec039a8dfd5f2e2254d17b4fdc2) | 暂缓 | 电池认证依赖对应电量计及板型。没有 OPD2409 实机证据。 |
| [03aee499](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/03aee4990260644e69be3176de9745f4fc33c84d) | 暂缓 | 充电记录来自欧版 OPD2415，无法据此推断 OPD2409 充电表现。 |

## 复核与验证边界

- **0005** 在只加入测试的旧版上，两个入口在缺少 `--esp` 时都继续分派构建。修订后拒绝错误组合，正确组合及无种子的临时启动通过。测试没有读写真实 ESP，不能证明设备身份文件有效或蓝牙配对一定保留。
- **0006** 按上游 `tests/host-tests.toml` 的 `power-source` 目标在 GitHub 编译和运行合成电源输入，使用 ASan 和 UBSan。检查通知次数、充电及遥测有效性。没有修改充电策略或测量功耗。
- **0007** 七项离线测试模拟命令存在、缺失、执行成功或被拒、不同平台和主机限制。用新测试检查旧版，出现三次断言失败与四次找不到新增函数的错误。修订后全部通过。此检查用于主机的 `tools/build bundle`，当前 CI 仅模拟调用。
- **构建输入** 比较 `tools/build-support/prebuilt.py` 的 `expected_components`，相对四补丁基线只有 `installer` 键变化。安装环境收录了构建脚本。上游预构建包与定制环境的在线升级兼容性仍未验证。

## 并行下载为什么暂缓

[上游 #681](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/681) 涉及单连接下载速度。审查两笔候选后，保留 v0.16.0 串行下载和既有校验。

在 v0.16.0 的独立副本中只应用 `a0e8420c` 和 `65739f14`，用 Python 的本机 HTTP 服务模拟发布文件。测试文件由 4 MiB 的 X 和 16 KiB 的 Y 组成，共 4,210,688 字节。保留原版 4 MiB 分片大小与重试逻辑，记录请求起点、传给 `Progress.add` 的增量和工作线程异常，在校验回调中比较 SHA-256。下表每种场景重复三次，结果一致。

| 服务器行为 | 观测结果 |
| --- | --- |
| 正常返回 206 | 从 0 和 4,194,304 两处请求，计数和文件长度都正确，校验通过。 |
| 首段只发送 65,536 字节就断开，下一段正常，首段续传时返回 200 和完整文件 | 尾部 16 KiB 重复传输。内部累计值先到 4,227,072，再回到 4,210,688。最终文件没有重复写入，校验通过。 |
| 206 缺少 Content-Range | 工作线程抛出 AttributeError。校验回调收到空文件，校验失败，未生成目标文件。 |
| 206 的 Content-Range 总长为非数字 | 工作线程抛出 ValueError，校验结果与上一项相同。 |
| 暂停尾段响应，首次写入非空数据时模拟 ENOSPC | 调用方收到写入失败时，仍有一个线程在等尾段。恢复响应后该线程又接收了 16 KiB 才退出。 |

首轮静态审查担心重复写入。复测后核对了 `download()` 的切片逻辑，后续分片会跳过已经写入的部分。内部计数短时多算，`Progress.add` 对回调值设有上限，无法据此推断界面显示超过 100%。异常响应实验表明，主线程只看到了校验失败，工作线程的原始错误没有传回。

另外，仅用 `a0e8420c` 的实现运行无 Content-Length 回归测试时，工作线程触发了 TypeError。加入 `65739f14` 后通过。服务器忽略分段请求且已有错误的 4 KiB 前缀时，第二次完整下载通过校验。上述修复仍未覆盖异常响应的错误传递和写入失败后的线程退出。后续还需测量服务器忽略分段请求时的峰值内存。固定版本的下载逻辑保持不变。
