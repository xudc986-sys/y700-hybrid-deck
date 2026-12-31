# Y700 Hybrid Deck

**联想拯救者 Y700 2025 / Legion Tab Gen 3 · TB321FU · 国行 184**

让 AI Agent 帮你判断能否保留 Android、安装 Armada OS，并排查 Steam 游戏模式问题。每一步可单独读取，遇到阻塞可以交给下一个 Agent 继续。仓库提供实机记录、只读工具和可选优化脚本。刷机可能清空全部数据或导致无法开机。这里没有通用写盘器、解锁凭据或预制镜像。

## 交给 Agent 的第一句话

> 先读 AGENTS.md。按我的目标从 F0 或 O0 开始，每次只读当前卡。优先执行可验证的只读工作。若遇到卡点，给我一条最短交接信息。没有明确授权不要写设备。

使用 Python 3.9+，从仓库根运行。Windows 可将 python 换成 py -3。离线读卡无需额外依赖。

```sh
python deck.py F0
python deck.py F2
python deck.py O3
python -m unittest discover -s tests
```

| 路线 | 从哪里开始 | 先避开哪一个坑 |
| --- | --- | --- |
| [一、刷机](flash/README.md) | 原厂系统从 F0 开始，已解锁也先核对启动槽 | 原厂 B 能启动时，别套用把 Linux 放在 B 的方案。两个槽可能共用 Android 数据块 |
| [二、优化](optimize/README.md) | 已进入游戏模式直接 O0，故障按症状选卡 | 登录成功、桌面能用、手柄已连接，都不足以证明游戏内可用 |

### 实测适用范围

一台 16 + 512 GB、BOE NT36523、Android 16、ZUI 17.5.10.184 的设备。原厂 OTA 后 B 正常，A 标记不可启动。最终为 Armada A 与 Android B 共存，保留 Android super。**保留 Android 系统仍经历了清数据。** 其他代际、容量、面板、地区或槽方向请单独评估。

- **扩容前**修复了从 Linux 返回时的分区类型错位，验证过双向切换和脱线冷启动。
- **扩容后**Android 数据区 20 GiB，Armada 约 436.57 GiB，实机进入 Steam 游戏模式。没有完整复测返回 B 的记录。数字用于复盘，不是推荐分配。
- 未证明整机救砖、未来 OTA 或其他设备兼容。安装前阅读[参考项目与差异](flash/README.md#sources)。不要上传设备转储、私人游戏文件、诊断原文或个人备份。

[Agent 入口](AGENTS.md) · [刷机任务卡](flash/steps.md) · [优化任务卡](optimize/steps.md)
