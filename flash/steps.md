# 一、刷机任务卡

## F0 机况匹配
先跑 `python flash/host.py`，再用官方 Platform Tools 授权单台 USB 调试，运行 `python flash/probe.py`。只读核对 TB321FU、国行 184、B、开机完成、两份 OTA 状态与槽稳定性。人工另核 512 GB、BOE NT36523、供电、B 可启动且成功。若 A 为当前 Android 或目标为单系统，停用本路线。paneltype 空值查可信面板记录，不能猜。
转交：驱动或授权问题交本机执行工具和机主。识别屏幕用视觉模型看脱敏裁图。匹配才去 F1。

## F1 恢复能力
按 `flash/restore-record.md` 逐项记录。从机主确认的应用清单导出，两份独立介质各放一份，`python workshop.py copies LEFT RIGHT`；分包 APK 用 `python workshop.py apks DIR` 查 base 与 split。备齐同地区同版本原厂包，`python workshop.py stock STOCK` 核对哈希。私人文件离线保存。9008 可读不证明可写或能恢复全机。
转交：缺空间先算预算；缺导出权限或恢复路线交机主/维修。禁止试写验证。备份可读且风险获接受才去 F2。

## F2 解锁与额度
先读 `flash/unlock.md` 分清 OEM 开关、解锁能力、厂商资格、签名材料、实际 unlocked。已解锁且状态一致跳到 F3。否则先确认 F1，由机主用联想官方渠道本地办理并确认清数据；工具只记录有无，不接收或上传内容。
转交：名额耗尽、缺材料或网站问题第一次就停该分支，不循环申请、不杜撰成功率。交机主或官方支持。等待时离线核 F4。擦除后重授权并复核 unlocked、B、启动完成才去 F3。

## F3 原厂 B 与 root
按 `flash/README.md` 核对镜像版本与槽。案例为本机 Magisk 修补同版 init_boot，保留原 boot_b；`python workshop.py initboot STOCK/init_boot.img patched.img` 核对角色。确认写入目标与恢复办法后才按上游执行。重启 B 复核权限、启动成功与无合并任务。`python checkpoint.py save ../before` 保存解锁后六对 GPT 与分区哈希，`verify` 复核；失败目录带 `INCOMPLETE` 不可当备份。
转交：属性矛盾或 ramdisk 不确定，换能读启动镜像的代码模型离线检查。无法验证保留原厂 B。通过去 F4。

## F4 离线设计
先读 `flash/build.md`、`flash/README.md` 与 `flash/capacity.md`。固定版本构建镜像或走已核验来源；核对本机 GPT 副本、Virtual A/B 共享范围、ESP/root 路径、Btrfs 边界、启动成功服务与返回 B 工具。`workshop.py plan` 生成新目录候选，`compare` 复核过渡，`f5sim.py` 模拟写入顺序与中断。返回路径依赖旧 qbootctl 时拦截；构建失败不改用 latest。
转交：用脚本算大小与 CRC，只把差异数量交强推理模型独立复核，不能以模型意见替代实测。所有检查与恢复演练完成才去 F5。

## F5 分步安装
重新核对 F1、F3、F4 和授权。按已审计的本机计划分开处理布局、格式化、恢复 B 和写入 A；每次先比对旧值，写完立刻回读。仅目标 ESP、root 和 boot_a 可接收对应 Armada 内容，严禁写 Android super。`python review.py` 输出仅本机可见。核查 boot_b、init_boot_b、super 哈希与 B 启动能力，目标不符保持原状态。
转交：任何写入失败、断连或回读差异立即停，留本机记录交设备维护者，不换模型盲重试。通过去 F6。

## F6 首启与返回
分别确认切换授权，参照 `flash/README.md`。A 首启核对面板、KDE、挂载、游戏模式；Linux 侧用 `sudo bash linux-snapshot.sh /安全介质/bootedA` 采集，LUN 属性缺失即非零退出。`python slot.py` 只解释案例 29 对分区，返回选定/已启动/返回阶段的类型与标志差异数；其他布局立即停，不自动修表。若只进 Fastboot，停止选槽、擦除与复锁，先比 LUN4 类型。
转交：无画面但系统在线读 O1；双槽失败交熟悉 UFS/GPT 的工程师。正常去 O0，有容量需求再看 F7。

## F7 可选扩容
优先首次规划时定容量。读 `flash/capacity.md` 分清扩体现有分区、重新分区、搬移已分配范围。二次迁移前重新取得清数据授权，保存新旧六对 GPT、ESP、Btrfs 全部已分配范围与可恢复备份；16 GiB 不是通用备份上限。离线演练后确认无遗漏、无交叠、可只读挂载。格式化后需重授权并回 F6 重验，旧结果失效。
转交：边界与文件系统交存储专家；无法证明备份覆盖就不迁移。
