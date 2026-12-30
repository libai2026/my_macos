# 0094 · Wi-Fi 关联回执

关联 issue / Related issue: [上游 #1153](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/1153)。不据此关闭跨频段固件崩溃报告 [#1136](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1136)。

设计 issue / Design issue: 不适用。单模块内部处理，沿用现有命令、权限和失败清理路径。

## 现象与根因 / Symptom and root cause

在 v1.0.1 的 WifiAssoc.h:762–777 和 WifiSta.h:1501–1508，解析器没有读取状态，工作站仅凭虚拟设备编号就接受回执。即使固件明确报告对端不存在，仍会继续发送 VDEV_UP。上游新测试在旧实现中出现 13 处断言失败，涉及同一问题的多项后果。

厂商 [wmi_unified.h:30422–30434](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/blob/d50b305f7da9e14715a25120a4ac7b1a4b8b97c3/vendor/qcom/opensource/wlan/fw-api/fw/wmi_unified.h#L30422-L30434) 定义虚拟设备编号、对端地址和状态。[wma_dev_if.c:3647–3655](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/blob/d50b305f7da9e14715a25120a4ac7b1a4b8b97c3/vendor/qcom/opensource/wlan/qcacld-3.0/core/wma/src/wma_dev_if.c#L3647-L3655) 将状态传给调用者。本次核对了公开源码，未独立核验固件二进制。

## 改动 / Change

命令已交给传输层、状态机仍在等待且对端匹配时，处理首个有效回执。明确拒绝会清理当前候选，按既有设置决定是否尝试下一个接入点。没有有效回执时保留原超时行为。没有增加延时、重试或开关。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | 固定负载至少 16 字节，第四个字为状态。0 成功，1 表示对端不存在。非零走失败路径，内部错误 -13 不写入报文。 |
| T2 | Sm8750Wifi.cpp:4255–4266 先分派 AWDL。WifiAwdlBridge.h:563–566 共用解析器，完整的 AWDL 回执仍按虚拟设备分流。 |
| T3 | WifiSta.h:1290–1298 的 staSent 清空待发长度。HE 前置命令未完成、发送受阻、重复及不同接入点的回执不会改变关联结果。没有新增共享状态。 |
| T4 | sta_host、assoc_host、he_assoc 和下游 [peer.cpp](../tests/wifi/peer.cpp) 检查发送时机、负回执、换点、取消、超时与重连。 |
| T5 | 0092 处理用户态等待，0093 处理 AWDL 速率。本次不调整用户态期限、无线电省电或频段切换。 |
| T6 | 回执中没有事务号。同一设备和接入点再次发出命令后，迟到的旧拒绝与新拒绝字节相同，都会结束该候选。没有真机乱序证据。 |

独立复核结论为 ACCEPT，限下游源码。稳定 patch-id 与上游一致，pr-check 运行四组关联主机测试，0 FAIL、0 CHECK。

## 验证 / Validation

在前 65 份补丁上单独回放 peer.cpp，复现旧代码在明确拒绝后没有开始清理。加上本补丁后通过。当前 [run-host](../tests/wifi/run-host) 同时检查关联回执与 AWDL 重排队列。回放使用上游 Model 和实际状态机，手动模拟驱动在请求替换或 9.5 秒入网期限到达时发出的停止请求。未运行内核工作线程。ASan 和 UBSan 开启，本地关闭泄漏检测。

- 工作线程先处理事件再推进状态（Sm8750Wifi.cpp:7726、7756–7759）。拒绝在步骤截止前 1 毫秒、恰好截止或晚 1 毫秒送达，只要还在等待都会生效。已按无回执路径进入 VDEV_UP 后的迟到拒绝不会回滚。步骤期限和整次入网期限独立。
- 失败清理中取消不会再启动下一候选。切换到不同接入点后旧拒绝无效。同一接入点重连时，发送前的旧拒绝无效，发送后则无法辨别。用相同字节演示这一限制，未引入猜测回执年龄的规则。
- 未实测设备启动、无线重连、AirDrop、触控、休眠恢复、音频、充电或温度。安装环境使用预构建归档，不自动重编驱动。

## AI 协助 / AI assistance

原提交注明 GPT-6.2 Astra 参与。OpenAI Codex GPT-6 协助下游复核、回放和说明。

## 来源与许可 / Sources and licensing

原作者 lester2pastm，[c45afaec](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/c45afaec43785bc4f91bacf6960414304a43a211)。五个文件沿用 BSD-2-Clause-Patent。
