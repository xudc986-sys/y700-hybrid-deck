# 一、从原厂 B 到双系统

按 [F0–F7](steps.md) 逐张执行。这里给出实机复盘和验收条件。修改分区表、写镜像和切换启动 LUN 依赖本机生成的材料，仓库不含这些写入程序。没有经过审计的本机方案时停在 F4。补充短卡：[解锁分流](unlock.md) · [构建输入](build.md) · [容量决策](capacity.md) · [还原记录模板](restore-record.md)。

### F0–F2 · 原厂阶段

安装 [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools)，让 adb 和 fastboot 在当前进程 PATH 中可用。先跑 `python flash/host.py`（检查 Python、adb、fastboot 与 ≥1 GiB 空间）。Android 已启动时运行 `python flash/probe.py`：它只接受一台 `usb:` 设备并排除 TCP/模拟器/多设备/未授权/离线与中途重连；无 USB 字段时报告需核实。退出码 0 只表示所检查属性与案例一致。退出码 2 时检查单机 USB 授权、驱动和 lpdump 权限。不因诊断工具缺权限而解锁。

已经在 bootloader 时可逐项只读检查，避免把设备列表和完整 getvar 输出发给模型。

```sh
fastboot getvar current-slot
fastboot getvar unlocked
fastboot getvar slot-successful:b
fastboot getvar slot-unbootable:b
fastboot getvar slot-unbootable:a
fastboot flashing get_unlock_ability
```

案例初始 B 正常、A 不可启动。解锁前先读[解锁分流卡](unlock.md)：OEM 开关、解锁能力为 1、厂商资格、签名材料与设备实际 unlocked 是五件事，不能互相替代。按[联想入口](https://www.zui.com/iunlock)核实资格，[Android 的解锁流程](https://source.android.com/docs/core/architecture/bootloader/locking_unlocking)涉及数据清除。原厂恢复包也可能按 A 布局重建，不能视作保留 B。先明确可接受的数据损失和可用的维修渠道。

`flash/state.py` 把 F0/F2/F3/F6 的事实离线归类为：原厂锁定 B、已解锁 B、已取得 root、已装双系统 B、已选 A 未重启、已进 A、已返回 B、矛盾、未知。硬件 Fastboot 与 fastbootd 分开；切槽后 B 成功标志暂态（`slot-successful:b=no` 且当前 B 可启动）记为未知而不是健康。`python deck.py next --state <仓库外 JSON>` 用同一分类输出下一节点与停止理由。

### F3 · 启动检查

本例 ZUI 17.5.10.184 对应显示版本 ZUXOS 1.5.10.184。核对原厂包内镜像和本机版本，按 [Magisk 安装指南](https://topjohnwu.github.io/Magisk/install.html)检查 ramdisk。本例使用 31.1 在设备上修补原厂 init_boot，目标为 init_boot_b。不要借用另一台设备的修补结果或混用 170。用 `python workshop.py initboot STOCK/init_boot.img patched.img` 核对原件哈希、修补件长度 8 MiB、`ANDROID!` 头且内容不同。重启后在已授权本机 shell 验证。

```sh
adb shell getprop ro.boot.slot_suffix
adb shell getprop sys.boot_completed
adb shell su -c id
```

预期为 _b、1、uid=0。复查两个 lpdump 的更新状态、当前槽与活动槽、快照合并状态和 B 成功标记。系统缺 bootctl 时使用经过核验的本机工具或停下。`python checkpoint.py save <仓库外新目录>` 备份并校验 12 份 GPT 与 11 个分区；之后 `verify`，需要时 `protected`。中断或失败的目录写入 `INCOMPLETE` 标记，不得当作完整备份。

### F4–F5 · 布局和镜像

构建与固定输入见[构建输入](build.md)。镜像只在一次性隔离 ARM64 环境构建，输出经 `python workshop.py images` 核对形状后再进入布局。

| 对象 | 案例如何处理 | 阻断条件 |
| --- | --- | --- |
| 原厂 super | 保留，写入前后比对整分区哈希。两份 lpdump 中有约 7.3 GiB 共享范围 | 把 A、B 当独立备份，或脚本把 Linux ESP 写进 super |
| userdata | 保留起点，按需缩短，在原厂恢复环境重新格式化，先回 B 验证 | 计划无损缩小、未备份、OTA 处理中 |
| armada_esp | 独立 256 MiB ESP。案例构建产物名为 super.img，先验 FAT 与 EFI 内容，再映射到新 ESP | 仅凭文件名决定目标 |
| armada_root | 独立 Btrfs。先离线转换、校验稀疏镜像往返、检查文件系统和挂载 | 文件长度冒充展开大小或写入范围 |
| boot_a | 经核实的同构建 Linux 启动镜像，保留 boot_b 和修补后的 init_boot_b | 目标指到当前 Android 或镜像来源混杂 |

案例为 Armada 本地构建 20261218.be69b57。按设备逻辑块大小计算容量，用「结束块减起始块加一」乘块大小，按 1 MiB 对齐，给备表留空间。不要复制任何其他机器的 GUID、块地址或回退程序。

离线挂载后检查 GRUB 根路径与面板。案例中 tb321fu-grub-sync 和 ostree-finalize-staged 的 SUPER 均改指 armada_esp。停用泛用自动扩区逻辑，扩容仅允许已核对的 armada_root。确认 mark-boot-successful 能识别实际启动槽。只读重挂载后再核对一次。若系统更新覆盖了这些设置，暂停更新后的切槽操作。

F5 写入顺序（先 5 块备表、再 6 块主表、每项回读）可用纯文件模拟预演：`python flash/f5sim.py prepare <新目录>` → `apply`（可加 `--interrupt` 观察中断）→ `verify`。模拟只用 16 MiB 合成盘和随机标识，拒绝设备路径、链接与目录；保护分区哨兵或候选不匹配会停。模拟通过不代表真机可写。

### F6 · 最容易误判的故障

第一次看到 KDE 后点击返回 Android，两个槽先后只能进 Fastboot。boot 和固件仍然完整，旧版 qbootctl 改错了 LUN4 的分区类型。**CRC 正确也可能写错了内容。** 当时反复重启耗尽了 B 的重试次数。离线复查中，故障时的 LUN4 主备表一致，但相对修复后同方向样本有 54 个类型字段和 12 个标志字段不同。这些数量仅用于说明故障，不能当成修复规则。案例依据本机两份独立采集且一致的旧表做有限修复，并更换了返回工具。这个修复依赖该设备的 29 对分区，不能移植二进制。

在已授权 root、F0 通过且 Android B 运行时，可用 `python flash/capture.py ../private-gpt` 保存六对 GPT 到仓库外的新目录。命令只从设备读取分区表，输出仍包含设备标识，务必离线保管。失败后的残缺目录不可作基线。此快照不含用户数据、校准分区或启动镜像，不能代替 F1。

用 [gpt.py](gpt.py) 检查本机离线副本。每组目录放六对 gpt_main0.bin、gpt_backup0.bin 到编号 5，分别为每个 LUN 首 6 块和末 5 块，块大小 4096。可用 --prefix A- 或 B- 选择文件名前缀，基线使用相同命名。副本必须来自可信采集，禁止跨设备比较或写回。

```sh
python flash/gpt.py ./private/current
python flash/gpt.py ./private/current --baseline ./private/known-good
```

单组只查结构，不能证明启动方向。基线须来自同一设备、同一布局、同一槽方向。任何变化都返回 2，先解释差异。案例 A 对应 UFS 启动 LUN 1、B 对应 2。还需独立验证活动槽、成功标记、可启动性、系统实际开机与脱线冷启。没有可信返回路径就不切槽。

A 启动后在 Linux 侧用 `sudo bash linux-snapshot.sh /安全介质/bootedA` 采集六对 GPT。脚本只接受 root 与 aarch64，先核对 by-partlabel 映射，再用共享的 `flash/blocks.py` 以独占创建方式写 6 块主表与末 5 块备表；属性不可读、路径不唯一或 LUN 值不是 1 时非零退出并提示下一步。与 Android 端的差异：Linux 侧没有 `/dev/block/by-name`，设备为 `/dev/sd{a..f}` 且逻辑块 4096；`boot_lun_enabled` 在 Android 只出现在 `/sys/bus/platform/drivers/ufshcd-qcom/1d84000.ufshc/attributes/boot_lun_enabled`，在主线内核可能位于其他 sysfs 路径或仅 root 可读，脚本列出多个候选并要求恰好一个可读。`python slot.py <安装前基线> <当前> selected|booted|returned` 只解释案例 29 对分区，输出类型/标志/范围/标识/名称差异数后停止，不修表。其余状态（`before` 切换前）以安装完成基线 `installedB` 保存即可。

### F7 · 容量变化

首版分配 Android 300 GiB，后改为 20 GiB，Armada 最终约 436.57 GiB。详见[容量决策](capacity.md)：扩展现有 Btrfs 不改成 GPT；重新分区会清数据；搬移已分配范围需要完整覆盖证明，本仓只提供 300 GiB 候选与 20 GiB 只读推演。迁移前先证明已分配区间完整，离线模拟并核对 Btrfs 超级块和只读挂载。迁移后的 A 可启动，B 的完整返回验收需重做。保留最新分区表和完整用户备份，不要重放旧补丁。

<a id="sources"></a>
### 参考项目与差异

- [enij90/armada-tb321fu](https://github.com/enij90/armada-tb321fu) 提供 TB321FU Linux 移植及显示排障。原始脚本为 GPL-2.0-or-later，组件各有许可。其单系统写入目标不适用本路线。
- [CharlesGool 双系统](https://github.com/CharlesGool/tb321fu-android-armada-dualboot/tree/e5f853eed3fd9ae59d5af29e283c03003306940d) 为 MIT，参考版 Android A、Armada B，槽方向相反。
- [onlymykazari 实机记录](https://github.com/onlymykazari/tb321fu-flash/tree/8c3bd3fd4da7e6a2094914cc5e1e8ec02625feae) 为 MIT，起点和固件与本案例不同。本仓仅链接上游，不分发固件。
