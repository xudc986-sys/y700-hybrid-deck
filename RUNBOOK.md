# 实操补全

从仓库根用 `python deck.py F0 --detail` 读取当前段。以下每个编号都可独立暂停。任何命令失败或证据缺失就停止该分支。命令逐条核准，禁止整页自动执行。仓库外的库、目录和设备标识均留在本机。

## F0 从空电脑开始

1. PC 准备 [Python](https://www.python.org/downloads/) 3.9+、[平台工具](https://developer.android.com/tools/releases/platform-tools) 和 OEM USB 驱动。Windows 解压后在当前 PowerShell 设置 `$env:Path = (Resolve-Path .\platform-tools).Path + ";" + $env:Path`，再进入仓库根。主机检查 `python flash/host.py`（缺 PATH、Python 过旧或空间不足返回 2）。下载 ZIP 时不用 Git。Windows 的 python 若不可用试 py -3。`python rehearse.py` 无需平台工具。任何一步可把匿名事实写入仓库外 JSON，用 `python deck.py next --state <文件>` 取得下一节点与停止理由。
2. 平板设置里核对 TB321FU、16+512、国行 Android 16，连续点版本号开启开发者选项，打开 USB 调试。只连此机，关闭模拟器和无线 ADB，机主核对授权。`python flash/probe.py` 必须为全真且锁状态明确（仅 USB、单台设备；TCP、模拟器、多设备、未授权、离线、途中重连都会失败返回 2）。锁定时预期 locked / green。lpdump 无权限时保留阻塞，不能假定 OTA 空闲。
3. `adb shell "logcat -b kernel -d | grep -i nt36523"` 仅在本机找 BOE 和 NT36523 同时出现的面板记录。没结果查机主已有启动日志。屏幕尺寸和面板品牌不能互相推断。
4. 保存工作，经许可 `adb reboot bootloader`，再 `python checkpoint.py loader`。检查 kirby、硬件 Fastboot、B 当前且成功、初始 A 不可启动。状态不符停止。`fastboot reboot` 回 Android。先演练关机后音量减加电源能进硬件 Fastboot 并能正常退出，保留线材与驱动。

## F1 两份备份与原厂材料

- 两个独立加密介质分别新建空目录。按机主范围各自从平板 `adb pull -a /sdcard/DCIM LEFT`，另一次改 RIGHT。逐个覆盖所需的 Pictures、Movies、Download、Documents 等。将 LEFT、RIGHT 替换为真实目录。停止产生新文件后运行 `python workshop.py copies LEFT RIGHT`（默认要求两目录位于不同介质，返回 2 时不要放行）。只证明两份非空文件集一致。对照源数量和大小、抽播、打开文档。私密相册先用原应用导出可解码版本。按 `flash/restore-record.md` 在仓库外填写还原记录模板。
- 聊天、验证器、游戏存档和应用设置走应用自带迁移，在独立环境试恢复。`adb shell pm path PACKAGE` 会列出 base 与分包，逐个拉取、同签名整组保留，`python workshop.py apks DIR` 核对存在 `base.apk`、每个包可解压且含 manifest。APK 不含数据。记录已恢复与明确放弃的范围。
- [联想支持](https://iknow.lenovo.com.cn/detail/424556) 查询国行 184 对应的完整工具包。将 TB321FU_ZUX_1.5.10.184_Tool.7z 和从其 image 子目录取出的 init_boot.img 放到同一个私有目录 STOCK，执行 `python workshop.py stock STOCK`。同时保留完整解压目录，检查刷机脚本、XML 所引用文件和售后授权。哈希匹配仅对应历史版本。全量 OTA 不能代替救援包。
- 原厂锁定时能读到的校准备份先保存，不能读取就明确记录缺口。必要时走有授权的维修渠道。接受原厂恢复可能重建 A、清空全盘和无法自救的风险才继续。先离线验证 F4 的构建材料和返回路径可获得，避免解锁后才发现断档。

## F2 解锁只做一次交接

先读 `flash/unlock.md`，分开核对 OEM 开关、解锁能力、厂商资格、签名材料与设备实际 unlocked。若锁已开，核对 unlocked / orange、当前 B、无合并，直接 F3。否则由机主打开 OEM 解锁并按[联想流程](https://www.zui.com/iunlock)取得本机匹配的签名材料（入口名单与地区以当天页面为准）。缺材料就记为「F2｜锁定｜待厂商材料｜机主办理｜留在 B」，继续离线构建。禁止猜码、借用他机文件或向模型传凭据。

只有厂商对该机明确给出同样步骤、机主接受擦除并确认目标，才按[上游机型说明](https://github.com/enij90/armada-tb321fu/blob/be69b5721fe5e72f9557eecfdff93644ce6e0bea/README.md)逐步操作。进入硬件 Fastboot，重查 `python checkpoint.py loader`，`fastboot flashing get_unlock_ability` 应为 1。机主在私有目录执行 `fastboot flash unlock sn.img`。检查成功后才执行 `fastboot oem unlock-go`，机主在设备确认。等待首次初始化，重新授权 USB，重复 F0 的 Android 与硬件检查。此时要求 unlocked、B 正常。暂不恢复个人资料，F5 还要清数据。

## F3 本机修补与分区备份

1. 按 [Magisk](https://topjohnwu.github.io/Magisk/install.html) 核实 ramdisk 和 init_boot。案例用 [31.1](https://github.com/topjohnwu/Magisk/releases/tag/v31.1)。安装可信 APK，`adb push STOCK/init_boot.img /sdcard/Download/init_boot.img`。在该平板的 Magisk 选择安装 → 选择并修补文件。只拉取这次输出的准确文件名，用 `adb pull /sdcard/Download/实际文件名 ../patched.img`，运行 `python workshop.py initboot STOCK/init_boot.img ../patched.img` 核对原件哈希、修补件 8 MiB 且 `ANDROID!` 头、内容与原件不同。
2. 保留原件和退回路径。进入硬件 Fastboot，用 loader 确认已解锁、当前 B、B 健康。明确同意本步后 `fastboot flash init_boot_b ../patched.img`，成功才 `fastboot reboot`。失败停机排查，只有仍能确认同版同槽且已批准回退，才将原版 init_boot.img 写回同一目标。不要改 boot_b 或关验证。
3. 重跑 F0。机主本机批准该次 su。用原系统 bootctl 或维护者核实的 Android Boot Control HAL 客户端验证 get-number-slots=2、get-current-slot 和 get-active-boot-slot 均为 1、is-slot-bootable 1 和 is-slot-marked-successful 1 为真、get-snapshot-merge-status 为 NONE。缺工具就停，Linux qbootctl 不通用。
4. `python checkpoint.py save ../before` 只读，需新建目录名。保存六对 GPT、两槽 boot 和 init_boot、persist、misc、metadata、modemst1/2、fsg、fsc，以及 super 的哈希。`python checkpoint.py verify ../before` 后在独立介质再保一份并核查。内容含设备隐私和密钥材料，禁止共享。中断或失败目录会写入 `INCOMPLETE` 且无 `SHA256SUMS`，不得当作备份；换新目录重新采集，不能拼接。此时 init_boot_b 已修补，原版仍依赖 STOCK。

## F4 构建和本机布局，两条线独立

**镜像**　在无平板直通、无宿主磁盘映射的一次性 Fedora aarch64 VM 中准备至少 80 GiB 空闲、root、loop、vfat、nls_utf8、Btrfs、/dev/fd 和 Python 3.11+。固定输入、依赖清单与只读预检命令见 `flash/build.md`；参考[上游构建](https://github.com/enij90/armada-tb321fu/blob/be69b5721fe5e72f9557eecfdff93644ce6e0bea/tb321fu/ci-release-images.sh)。在 VM 安装 git、curl、[cosign](https://docs.sigstore.dev/cosign/system_config/installation/)、rpm-ostree、ostree、skopeo、btrfs-progs、dosfstools、android-tools、util-linux、python3、coreutils、attr、dtc、diffutils。确认 img2simg 和 simg2img 存在。`build.sh`/`prepare.sh` 本版只通过 Bash 语法检查，未实际执行构建。

1. 审核后 `sudo bash build.sh`。固定源码、OCI 摘要及签名公钥，取 [P6](https://github.com/enij90/armada-tb321fu/releases/tag/v20261119.ded51d5) 的 boot 和 FAT 模板，构建 20261218.be69b57。缺资产或验签失败即停，禁止改用 latest 或旧版 userdata。模板带 enforcing=0，首次登录前隔离不可信网络。未经双系统复审不做自动升级。
2. `sudo bash prepare.sh INPUT NEW`，INPUT 为上一步输出的 install 绝对路径，NEW 为全新绝对路径。它展开 16 GiB 根、核对两个文件系统和 GRUB、覆盖两个服务的 SUPER 环境并屏蔽通用扩区。无旧版切槽程序。仅在成功后带出 NEW 全目录至私有目录 ../payload，离线检查 `python workshop.py images ../payload`。保留 ROOT_UUID 与 SHA256SUMS。GRUB 默认 BOE、启动成功脚本、更新服务、签名及救援手段分别复查。

**布局**　`python workshop.py plan ../before --export ../plan`，再 `python workshop.py compare ../before ../plan`。仅生成离线候选。保留 Android 300 GiB，ESP 256 MiB，其余给 Armada。新分区 GUID 来自本次生成。旧快照、唯一一次生成的候选和镜像均冻结，不能中途重算。`python review.py ../before ../plan ../payload` 输出本机偏移、大小及前后摘要，禁止复制到聊天。写入前可用 `python flash/f5sim.py prepare <仓库外新目录>`、`apply`、`verify` 在 16 MiB 合成盘上预演备表优先与回读/中断；它不接触真机。先在副本演练，F6 回退方法未经本机复核就留在 B。

## F5 三次验收，禁止整段连刷

以下是给有恢复能力的维护者逐步审核的操作规程。仓库工具只计算、读取和比对。没有已审计的本机写入方案、可靠供电、原厂恢复路径、明确清空授权，或 F6 返回路径无法核实，停在 F4。布局写入中断可能导致整机不可启动。

**表**　重查 F3 的槽位、root、合并、成功标志和电量。使用 `python flash/capture.py ../live`，`python flash/gpt.py ../live --baseline ../before`。逐字节比对 12 个 bin（含头和填充），另跑 `python checkpoint.py protected ../before`。用 review.py 的本机结果核对 /dev/block/sda 大小、4096 字节逻辑块及 userdata→sda16、super→sda10。只暂存本机 plan 的 gpt_backup0.bin 和 gpt_main0.bin 到独立私有暂存区，检查长度、无链接、上传前后哈希一致。

每次写单项前复读原范围和旧摘要。只改 LUN0，先末尾备表 5 块再开头主表 6 块。对应 root shell 的 dd 参数模板为 `if=已验文件 of=已验块设备 bs=4096 seek=本项偏移 count=本项块数 conv=notrunc,nocreat,fsync`，全部值按本机 review.py 和独立复核填写。每项后 sync，用同一块设备作输入、skip 取该项偏移、同块长同数量独立回读并验长度、SHA-256。两份表全部写完后 `python flash/capture.py ../written` 和 `python flash/gpt.py ../written --baseline ../plan`。不对已挂载的数据区强制重读分区表。异常时不要盲重启、补写、切槽或格式化。

**清数据**　双表和计划一致、再次确认擦除后才走原厂 Recovery 的 Wipe data / Factory reset。禁止继续使用旧 /data，也不能直接调文件系统缩小。初始化 B，重新授权 USB 和 root，必要时恢复同版管理应用。复查 F0、F3，`python flash/capture.py ../formatted` 与 plan 比对，确认 userdata 为 322122547200 字节，B、super 和两槽 init_boot 仍正常。先前暂存文件会丢失。

**装载**　留够暂存空间。每个镜像独立传入，按 review.py 核对源、暂存和目标。用 readlink -f 核对 /dev/block/by-name 下真实节点，blockdev --getsize64、--getro 应返回计划大小和 0。确认没有 holders、挂载或其他用户。原 boot_a 与 before 对应备份一致。每次写入重新确认 B、GPT、镜像和许可。

|顺序|输入|目标|从分区开头起回读|
|---|---|---|---|
|1|armada_root.raw|armada_root，sda18|仅展开的 16 GiB|
|2|armada_esp.img|armada_esp，sda17|256 MiB|
|3|boot_a.img|boot_a，sde11|96 MiB|

同样按单项 dd 模板，块长改 4194304，seek=0，count 取 review.py 对应行。禁写 Android super、原 userdata 或整个磁盘。每项先完成同步和回读再处理下一项，回读到 PC 的新目录 ../readback，保持输入同名且二进制无损。用 `python workshop.py images ../payload --readback ../readback` 和 `python checkpoint.py protected ../before`。最后 `python flash/capture.py ../installedB`，`python flash/gpt.py ../installedB --baseline ../plan`。保留这个切槽前的 B 基线。

## F6 从 A 启动并安全返回

先读 flash/README.md 的故障段。[A/B 状态语义](https://source.android.com/docs/core/ota/ab/ab_implement)。以下是两条需分别审批的操作。硬件 Fastboot 返回是备选路径，本仓未实机验证。历史实机往返使用了该机专用的适配程序，不能分发重用。缺可信切换手段就不离开 B。

1. B→A 沿用 F3 核实的 Android bootctl，确认 get-current-slot=1、get-active-boot-slot=1、B 成功、无合并，UFS boot_lun_enabled=2。独立批准后，机主授权的 root shell 运行 `bootctl set-active-boot-slot 0`。未重启前应当前仍为 1、活动变为 0、UFS=1，B 仍可启动。`python flash/capture.py ../selectedA` 后 `python slot.py ../installedB ../selectedA selected`。不符停，不重启碰运气。符合后正常重启，观察 BOE、GRUB、KDE 和游戏模式。
2. A 内 `findmnt -nro FSTYPE,SOURCE,UUID /sysroot`，去掉源路径的子卷后缀再解析。必须为 armada_root、Btrfs、UUID 与 ROOT_UUID 相符。`systemctl show -p Environment tb321fu-grub-sync.service ostree-finalize-staged.service` 均应指向 armada_esp。检查 growpart 已 masked，mark-boot-successful 已成功。Linux 下 `sudo bash linux-snapshot.sh /安全介质/bootedA`，复制到 PC 的 ../bootedA。脚本使用共享的 `flash/blocks.py` 独占写入；若 `boot_lun_enabled` 候选缺失、不唯一、不可读或不是 1 会非零退出且不输出通过结论，此时需另行可信只读核对，不可跳过。`python slot.py ../installedB ../bootedA booted` 检查 29 对分区类型和预期标志。只在首次确认分区字节数、UUID、源设备、可恢复备份均一致并授权后，可 `sudo btrfs filesystem resize max /sysroot` 使用已分配的根分区。用 `sudo btrfs filesystem usage /sysroot` 验收。
3. A→B 禁用旧 qbootctl。若维护者已证实本机硬件 bootloader 支持正确同步 GPT 和 UFS，可关机后音量减加电源，`python checkpoint.py loader` 确认当前 A、解锁、硬件模式和 B 成功可启动。只在上述前提成立且单独批准后尝试 `fastboot set_active b`。`fastboot getvar current-slot` 应为 b，再核 B 可启动。切槽可能清成功标志，不能只凭该标志重试。重启进 B 后核实 F0、F3、UFS=2，`python flash/capture.py ../returnedB`，`python slot.py ../installedB ../returnedB returned` 和 protected。首次 A 与旧 B 的标志本来不同，不能要求跨阶段逐字节相等。
4. 两方向均验证后，按同方向同布局分别保存健康基线，再测各一次断线冷启动。首轮之外的标志变化必须单独复核。slot.py 对案例以外状态会保守拒绝，不能据此自动修表。任何一次只进 Fastboot 立刻停，先看分区类型、重试次数和 UFS。

## F7 是否再次分区

默认跳过。先读 `flash/capacity.md` 分清「扩展现有 Btrfs 用满已分配分区」「重新分区」「搬移已分配范围」三种操作。`python workshop.py plan ../before --android 20` 只重算历史容量。`python workshop.py compare ../before ../other --android 20` 仅适合同一原始 B 刚完成改表的样本。禁止把当前 300 GiB 布局当原厂输入。20 GiB 不能导出写入候选。已有文件系统需验证每个已分配区间、用户数据和新备份能离线恢复，再单独设计迁移；16 GiB 不是通用备份上限。本仓不提供在线搬移。只想把 16 GiB 文件系统用满已分配分区，回 F6 第 2 步，不改 GPT。

## O0 新系统起步

首次开机断开不可信网络，在桌面终端用 passwd 改掉[上游默认口令](https://github.com/enij90/armada-tb321fu#readme)，不向模型发密码。核实时间、音频、触控、Wi-Fi、蓝牙和电池。机主完成 Steam 登录及验证码，切回游戏模式。仅做优化时跳过 F 系列。

在平板用户会话的仓库根用 `python3 play.py doctor`。预期 aarch64。KDE 下没有 gamescope-0 属正常。记录 `bootc status`、`df -h /var` 和 `systemctl --user --failed`。把现象写成布尔 JSON 通过 stdin 交 `python3 optimize/triage.py` 选卡。不可变系统不直接改 /usr。用 `flatpak remotes --user` 核对来源，缺 Flathub 时经同意 `flatpak remote-add --user --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo`。登录、应用数据、密钥和配对码不进日志。

## O1 黑屏分流

先观察开机标志、GRUB 和 Steam 三个阶段。已进入系统且有本机终端时用 `systemctl --failed` 和 `journalctl --user -b -p err -n 30`，对照 optimize/README.md 的表格。只分析第一处错误。GRUB 后偶现的 BOE 黑屏先断开扩展坞试一次正常冷启，保留原默认项。进入桌面可用但 Steam 黑屏就查游戏会话。恢复需复测一次唤醒。

## O2 Steam 登录

机主先正常登录，在桌面 `ls ~/.local/share/Steam/logs` 确认真实日志路径。本机运行 `python3 optimize/storelog.py <日志文件>`，只输出分类码与耗时（不打印原文）。只报耗时和未结束请求数量。若符合单一商店请求条件，按 optimize/README.md O2 先验 websocket-client、回环接口再安装，禁止额外开放调试；未命中、已就绪或版本不支持保留默认行为。比较相同网络的两次冷启动到可操作时间。无改善用 `systemctl --user disable --now y700-steam-store-timeout.service` 禁用服务，保留云存档与登录态。

## O3 从零安装串流

在主机安装[Sunshine](https://docs.lizardbyte.dev/projects/sunshine/latest/)，由机主在可信局域网完成设置。平板按 [Moonlight](https://github.com/moonlight-stream/moonlight-qt#readme) 检查 `flatpak remote-info --user --arch=aarch64 flathub com.moonlight_stream.Moonlight`。可用才 `flatpak install --user flathub com.moonlight_stream.Moonlight`。先运行 `flatpak run --user com.moonlight_stream.Moonlight`，机主完成配对，测试桌面串流、音画、手柄和退出。

Steam 桌面添加非 Steam 游戏，目标 /usr/bin/flatpak，启动选项 `run --user com.moonlight_stream.Moonlight`。游戏模式复测。先在游戏模式运行 `python3 optimize/controller.py`，只有实际为单一 Xbox 045e:02e0 与单一 Steam 虚拟 28de:11ff 时才把 optimize/README.md O3 命令去掉 flatpak 后拼为一行替换选项。退出重开再测。无效删除启动选项恢复原值，不用全局 override。

## O4 原生和安卓应用

原生优先。先用 Flatpak remote-info 验证 aarch64，按 O3 同样方式安装并加 Steam 快捷方式。安卓应用需要 [Waydroid](https://docs.waydro.id/usage/waydroid-command-line-options)、可用 binder、适配当前系统的容器服务、Sway 和 Wayland。缺运行环境先按发行版文档核实，仓库不引入第三方内核模块。全新未初始化环境才在确认镜像来源后 `sudo waydroid init`，启动 `sudo systemctl start waydroid-container.service`。已有数据不要强制再初始化。

在 KDE Wayland 终端执行 `waydroid session start`，另开终端 `waydroid show-full-ui`。机主本地提供合法的 ARM64 单包，`waydroid app install FILE.apk`，`waydroid app list` 查实际包名。分包不能只装 base。`waydroid app launch PACKAGE`，验画面和声音。记录 `waydroid prop get persist.waydroid.multi_windows`，如需单窗口，保存旧值后设置为 false，重启会话验证，回退恢复旧值。保存草稿后 `waydroid session stop`。

游戏模式先确认 doctor 看见 gamescope-0 和会话总线。新增非 Steam 快捷方式，目标 /usr/bin/python3，启动选项 `"仓库绝对路径/play.py" android PACKAGE`。使用普通用户。该精简版在 Gamescope 内嵌套 Sway，遇到已有会话会拒绝。退出用 Steam 停止游戏，检查 `waydroid status`。若残留，先保存工作，确认是本次会话再停止。删除快捷方式即可撤回入口。未包含原机私人应用中心、输入法、定制顶栏、手柄翻页配置或登录态。

## O5 手势调试

先核对 `kscreen-doctor -o` 和实际内容矩形。在桌面 Wayland 中用 GTK3 和 PyGObject 运行 `python3 touch.py`，按 F11 或窗口管理器进入全屏。横屏依次触摸四角与中心，观察点与手指是否一致。底部单指上滑、双指同向下滑、三指轻点，分别应显示 exit、shot、keyboard。三指长按、中途取消和侧滑应无动作。按 Esc 退出。此工具只显示本窗口事件，不读后台输入，不截图或退出应用。若 Gamescope 把触摸转换为鼠标，先解决输入来源，不能将单点推断为多指。部署全局动作前必须另做应用焦点和键盘状态保护。

## O6 内存与性能

`python3 play.py memory` 每 5 秒一次，共 13 次；也可用 `python3 optimize/perf.py sample` 保存 JSONL。用同一负载分别采 60 秒的闲置、进入游戏和退出后数据，前后用 `python3 optimize/perf.py compare before.jsonl after.jsonl` 比较中位数与差值，缺失指标标未测、不推断收益。结合 Steam 性能叠加层记录帧时间、温度与电量趋势。仅当可用内存低且 PSI 持续升高且机主愿意时，在保存工作后退出本次不用的后台应用。用同一场景复验，无收益恢复原设置。禁止定时清页缓存、禁温控、改内核策略或按进程名/固定百分比批量杀后台。

## O7 结案清单

逐项记录「实机通过 / 失败 / 未测 / 未选」，离线通过单列。失败只回对应编号。

|实测项|放行条件|返回|
|---|---|---|
|双系统|A、B 各断线冷启，类型、活动槽、UFS 和容量吻合|F6|
|显示与睡眠|BOE 画面、音量、休眠唤醒正常|O1|
|Steam|记录冷启动到库可操作秒数，登录保留|O2|
|串流|选机页、串流内均有手柄，退出再开一次|O3|
|应用|原生与安卓分别验音画、输入、退出、无残留、再开|O4|
|触控|四角、中心、多指、取消和误触保护|O5|
|负载|记录帧时间与内存，退出后能恢复，服务无新增失败|O6|

把本次修改、原值、撤回命令留在本机。机主确认最终布局稳定且不再清数据后才恢复个人资料，抽查原件与恢复件。不要公开验收日志。
