# Y700 Hybrid Deck

**联想拯救者 Y700 2025 / Legion Tab Gen 3 · TB321FU · 国行 184**

让 AI Agent 帮你判断能否保留 Android、安装 Armada OS，并排查 Steam 游戏模式问题。每一步可单独读取，遇到阻塞可以交给下一个 Agent 继续。仓库提供实机记录、只读工具、离线模拟和可选优化脚本。刷机可能清空全部数据或导致无法开机；这里没有通用写盘器、解锁凭据或预制镜像。

## 2027-01-02 更新

| 想了解什么 | 从这里开始 |
| --- | --- |
| 开机触屏选系统、澎湃返回 Armada、独立 Steam 库 | [双系统实测与离线回放](flash/menu.md) · 仅限已完成迁移的个案，原厂 B 路线仍按 F0–F7 |
| 游戏模式下用触屏控制桌面窗口 | [触控板、中文键盘与手势路由](optimize/TOUCH.md) |
| 从平板让配对电脑休眠 | [Windows 接收端与 GTK 客户端](sleep/README.md) · 可先在本机模拟 |

## 交给 Agent 的第一句话

> 先读 AGENTS.md。按我的机况选最短入口，每次只读当前卡，优先执行可验证的只读工作。遇到卡点给我一条五字段交接。没有明确授权不要写设备。

使用 Python 3.9+，从仓库根运行。Windows 可将 python 换成 py -3。离线读卡与回放无需额外依赖，也不需要 adb 或平板。

```sh
python rehearse.py
python deck.py F0 --detail
python deck.py next --state ../my-state.json
```

## 三个最短入口

| 机况 | 从哪里开始 | 先避开哪一个坑 |
| --- | --- | --- |
| 原厂未解锁 | `python flash/host.py` → `python flash/probe.py` → F0/F1/F2 | 原厂 B 能启动时，别套用把 Linux 放在 B 的方案；先读 `flash/unlock.md` 分清五个事实 |
| 已解锁未装双系统 | `python flash/probe.py` → `python checkpoint.py loader` → F3 | 先修补并备份，再离线规划；两条线独立，缺可信返回路径不离开 B |
| 已在游戏模式只做优化 | `python3 play.py doctor` → O0，按症状选卡 | 登录成功、桌面能用、手柄已连接都不足以证明游戏内可用 |

升级前复核：F4 的上游提交/镜像摘要/构建标识，F6 的返回工具与分区类型，O2 的 Steam 页面版本与调试接口，O3 的实际输入设备 VID/PID。历史案例不是默认方案。

## 路线

| 路线 | 文档 | 任务卡 |
| --- | --- | --- |
| 一、刷机（F0–F7） | [flash/README.md](flash/README.md) | [flash/steps.md](flash/steps.md) |
| 二、优化（O0–O7） | [optimize/README.md](optimize/README.md) | [optimize/steps.md](optimize/steps.md) |

刷机补充卡：[解锁分流](flash/unlock.md)、[构建输入](flash/build.md)、[容量决策](flash/capacity.md)、[还原记录模板](flash/restore-record.md)。逐卡步骤与命令在 [RUNBOOK.md](RUNBOOK.md)。

### 离线工具一览

| 工具 | 作用 |
| --- | --- |
| `flash/host.py`、`flash/probe.py`、`checkpoint.py loader` | 主机就绪、单台 USB Android 属性、硬件 Fastboot 状态；只输出字段与状态码 |
| `flash/state.py`、`deck.py next` | F0/F2/F3/F6 共用状态分类与匿名状态路由，矛盾或未知不放行 |
| `flash/blocks.py`、`linux-snapshot.sh` | 独占创建的分块读取；Linux 快照遇 LUN 未核验即停 |
| `checkpoint.py save/verify/protected` | 私有备份、清单与受保护分区核验；失败目录带 `INCOMPLETE` |
| `workshop.py copies/stock/apks/initboot/plan/compare/images/mock` | 双份比对、原厂包、APK 分包、修补角色、300 GiB 离线候选、镜像形状 |
| `flash/gpt.py`、`flash/capture.py` | 六对 GPT 结构检查与只读采集 |
| `flash/f5sim.py`、`review.py`、`slot.py` | F5 纯文件写入模拟、F5 本机审核清单、F6 槽位方向检查（仅 29 对案例） |
| `optimize/triage.py`、`storelog.py`、`controller.py`、`perf.py` | 黑屏分层分流、Steam 日志分类、手柄映射判定、内存/PSI 对照 |
| `play.py`、`touch.py`、`optimize/gestures.py`、`optimize/y700-steam-store-timeout.py` | 游戏模式安卓应用启动器、触控预览、手势识别、可选 Steam 商店超时 |
| `optimize/y700_gestures.py`、`optimize/bili_*.py`、`optimize/y700-performance.service` | 实机用过的完整触屏手势、wiliwili 本地语音/拼音层与性能用户服务；部署与回退见 [optimize/DEPLOY.md](optimize/DEPLOY.md) |

### 验证范围与状态等级

- `python rehearse.py` 运行 76 项离线测试（70 项 `unittest` + 6 项路线演练）；补充运行 `python -B -m unittest discover -s tests -v` 为 70 项。全部基于合成 GPT、假盘、伪造 transport、合成日志与仓库内自测，不代表整机刷写成功。
- 结果分四类记录：合成离线测试通过 / 脱敏历史离线回放 / 本版实机验证 / 未测。本版仅完成合成离线测试与脚本文本/语法检查；`build.sh`、`prepare.sh` 未实际构建，未连接平板、未刷写、未运行图形应用或真机切槽。
- 一台 16 + 512 GB、BOE NT36523、Android 16、ZUI 17.5.10.184 的实测范围：保留 Android super，原厂 OTA 后 B 正常、A 不可启动；最终 Armada A 与 Android B 共存。**保留 Android 系统仍经历了清数据。** 扩容前验证过双向切槽与脱线冷启动；当时扩容后 Android 数据区 20 GiB、Armada 约 436.57 GiB 并进入过 Steam 游戏模式，当时返回原厂 B 未完整复测。数字用于复盘，不是推荐分配。
- 未证明整机救砖、未来 OTA、其他代际/地区/面板/容量兼容。安装前阅读[参考项目与差异](flash/README.md#sources)。不要上传设备转储、私人游戏文件、诊断原文或个人备份。

[Agent 入口](AGENTS.md) · [刷机任务卡](flash/steps.md) · [优化任务卡](optimize/steps.md)
