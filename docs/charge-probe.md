# 0097 · 区分 SUPERVOOC 探测与普通升压退避

关联 issue / Related issue: [上游 #1174](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/1174) 记录了 OPD2409 16+512 在 v1.1.0 上使用原装 80 W 充电器时回到基础供电的现象。报告者已关闭，未关联修复提交。

设计 issue / Design issue: 不适用。只在现有 ChargeModel 字典中公开四个软件状态。

## 现象与根因 / Symptom and root cause

案例中 USBAdapterType 为 9，Path 为 0，PathReason 先后出现 9 和 8，BackoffMS 为零。v1.0.1 中这个倒计时只反映普通升压的等待。类型 9 可能是数据端口，未经应答确认的 BrickID 探测不能反复占用数据线。计时结束仍可能停在基础供电。现有报告无法确定握手失败原因，也不能证明两个版本的路径完全相同。

## 改动 / Change

每次发布决策快照时保留 BackoffMS。SvoocBackoffMS 只在串行退避标志有效且截止时间在未来时返回剩余毫秒。SvoocEvidence 表示模型保留了对端应答或供电证据，BrickIdTried 表示已尝试 BrickID 探测，SvoocReserved 表示已为闪充重试预留路径。预留时可以提前满足退避条件，仍需满足其他保护和供电条件。没有新计时器、端口操作、协议请求或功率设置。

## 自审 / Self-review

| 项目 | 核对结果 |
| --- | --- |
| T1 | ChargeSupply.h:42–118 定义串行退避时间、探测和预留标志，单位为毫秒。 |
| T2 | ErhaiPower.cpp:594–640 在已有字典中使用同一决策时钟。只增加一个 OSNumber 和三个 OSBoolean，无新硬件访问。 |
| T3 | ChargeModel.h:385–420,461–484 在会话结束和短暂掉电时更新应答和退避。不能将保留的证据当作此刻正在快充。 |
| T4 | ChargeModel.h:539–550,612–652 分别判断端口资格和退避。原因 8 可在倒计时到期后保留，原因 9 也可能出自 PPS。 |
| T5 | [主机回放](../tests/power/run-charge)编译真实模型、上游 Sim 和新增发布片段。旧驱动读取不到的字段由下游工具显示为 unknown。 |
| T6 | 旧版安装环境使用预构建归档，未重编驱动。没有实测握手、充电速度或温度。 |

## 验证 / Validation

对应用补丁的源码运行 `tests/power/run-charge`。无应答类型 9 经过 60 秒仍未重新发起会话，改为类型 2 后才重开。另一组先有应答并供电，失败后退避，再次开启，断开后应答证据清除。另用构造状态核对到期边界、过期标志和预留。字典使用主机替身，不能验证真实 IORegistry 发布。

## AI 协助 / AI assistance

下游代码与主机测试由 OpenAI Codex GPT-6 协助。

## 来源与许可 / Sources and licensing

下游独立实现。ErhaiPower.cpp 沿用 BSD-2-Clause-Patent。回放使用上游源码目录中的测试夹具。
