# Y700 Agent 入口

先问清目标是否保留 Android。仅适用 TB321FU 国行 184，原厂 Android 在 B、目标 Armada 在 A。只做体验优化直接去 O0。不要全文读取仓库，也不要一次加载整本 RUNBOOK。

已迁移到澎湃 B 的实验机单独看 [菜单案例](flash/menu.md)，不要沿用原厂布局。游戏模式触控见 [窗口工具栏](optimize/TOUCH.md)，配对电脑休眠见 [模拟测试](sleep/README.md)。

## 三个最短入口

| 机况 | 第一条命令 | 从哪开始 |
| --- | --- | --- |
| 原厂未解锁 | `python flash/host.py` → `python flash/probe.py` | F0，继续 F1 备份、F2 解锁 |
| 已解锁未装双系统 | `python flash/probe.py` → `python checkpoint.py loader` | F3 root 与 GPT 备份，再到 F4 |
| 已在游戏模式只做优化 | `python3 play.py doctor` | O0，按症状选 O1–O6 |

升级前先复核：F4 的版本/镜像/构建标识、F6 的返回路径与分区类型、O2 的 Steam 页面版本与调试接口、O3 的输入设备 VID/PID。历史案例不是默认方案。

## 读卡与交接

- `python deck.py F0` 取一张任务卡，`--detail` 看步骤，`--handoff` 出五字段摘要；换编号即可续作。16 张卡只显示文本，不自动执行。
- `python deck.py next --state <仓库外 JSON>` 只读匿名状态（枚举/布尔，≤4 KB，未知键拒收），输出「目标节点｜状态｜缺少项｜下一条只读命令｜停止理由」。状态文件不放仓库。
- 首次接手运行 `python rehearse.py`，只看失败项；补充测试用 `python -B -m unittest discover -s tests -v`。
- 刷机 F0 机况 → F1 备份与恢复 → F2 解锁交接 → F3 Android 启动与 root → F4 布局与镜像 → F5 写入验收 → F6 冷启互切 → F7 可选扩容。优化 O0 基线 → O1 黑屏 → O2 Steam → O3 手柄 → O4 安卓应用 → O5 触控 → O6 功耗内存 → O7 验收。两部分相互独立。
- 每次只输出「编号｜已证实｜阻塞｜下一步｜回退」。本地记录在仓库外，换模型只交这五项，删去账号、序列号、路径、截图和原始日志。交接不转移写入授权。
- 默认小模型执行只读检查。相同错误无新证据不重试。只读修正一次仍失败按卡片换工具或模型。缺权限、材料或机主确认就停在该节点，继续独立的离线工作。写入异常立即停，无自动重试。
- 解锁、擦除、分区、刷写、切槽前分别核对目标、可恢复备份和机主明确授权。命令示例限本页机况，不能按历史块号写盘。工具只有低退出码或校验通过才表示对应检查通过；失败输出只有阶段与原因。

## 按症状选工具

| 场景 | 先跑 | 停在哪 |
| --- | --- | --- |
| 主机/机况 | `python flash/host.py`、`python flash/probe.py`、`python checkpoint.py loader` | 状态 `unknown`/`contradictory` 不写入 |
| 解锁 | 读 `flash/unlock.md` | 缺材料交机主；不猜码、不传凭据 |
| 备份与还原 | `python checkpoint.py save/verify/protected`、`python workshop.py copies LEFT RIGHT`（真实备份默认要求独立介质） | 失败目录带 `INCOMPLETE`，不可当备份 |
| 布局/镜像 | `python workshop.py plan/compare/images`、`python review.py`、`python flash/f5sim.py` | 只离线；`review.py` 数字仅本机 |
| 切槽 | `python slot.py <base> <current> <phase>` | 非 29 对或类型/标志不符即停，不修表 |
| 黑屏/Steam | `python3 optimize/triage.py`、`python3 optimize/storelog.py` | 缺证据标未测，不杀后台 |
| 手柄/性能 | `python3 optimize/controller.py`、`python3 optimize/perf.py` | 仅匹配时给单次参数 |

## 什么时候换模型

| 信号 | 下一位执行者 | 只交给它的任务 |
| --- | --- | --- |
| 只差枚举、哈希、版本或空间 | 本机脚本，低成本模型整理结果 | 返回布尔值和差异数，别读完整日志 |
| F2 材料不齐、名额用完或网站限制 | 机主或厂商 | 告知缺失项，取得材料后只重查锁状态；不杜撰成功率 |
| F4/F6 两个证据冲突 | 换独立强推理模型 | 只审查脱敏布局和不变量，给出能推翻方案的一项检查 |
| O1/O5 只能看见屏幕现象 | 换视觉模型 | 只读脱敏裁图，定位阶段或坐标 |
| O2/O3/O4 能复现程序错误 | 换擅长该栈的代码模型 | 先写一个失败测试，再改一个变量 |
| 上下文或额度临近耗尽 | 可用的下一模型 | 运行 `python deck.py <编号> --handoff` 补齐五字段。不要带走整段历史 |

示例交接：O3｜Steam 有输入、SDL 只见实体设备｜虚拟设备被忽略｜用一次性启动参数复测｜退出恢复。
