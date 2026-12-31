# 二、优化任务卡

## O0 建立基线
在平板游戏模式的用户会话运行 `uname -m`、`uname -r`、`systemctl --user is-active gamescope-session-plus@steam.service`。记录架构、内核、会话、故障复现动作和原配置。每次只改一项，先在用户级试运行。登录和配对交机主。
转交：小模型按症状选卡。黑屏 O1，卡 Steam O2，手柄 O3，安卓应用 O4，触控 O5，性能 O6。无需回到刷机流程。

## O1 黑屏
先区分 GRUB 之前、之后和进入 Steam 后。若能进入终端，检查 `journalctl -k -b | grep -E 'drm_panel_prepare|spi0.0|hotplug'` 和 `systemctl is-active systemd-logind`。上一次启动改用 -b -1。保留日志在本机。断开扩展坞，能正常关机则先正常关机。偶发故障不改分区。
转交：面板异常交内核维护者。已到游戏模式而 Gamescope 崩溃先查用户会话。Steam 图标可见去 O2。双槽 Fastboot 去 F6。

## O2 登录成功却卡图标
本机搜索 Steam 日志中登录成功、LoadDynamicUserData、DynamicUserStore 和 Remaining services 的先后。只有确认单一商店请求阻塞且回环调试已安全可用时，才试 optimize/README.md 的限时脚本。不删登录数据、不关云存档。
转交：验证码、登录或协议页面交机主。若调试接口不匹配，停止补丁，交前端模型检查版本差异。验收到游戏库可操作再去 O7。

## O3 Moonlight 无手柄
先验 Steam 本身能响应。再分别核对物理手柄、Steam Input 虚拟设备和 Flatpak 内 SDL 枚举。只有实际看到 Xbox 045e:02e0 和虚拟 28de:11ff 且后者被过滤，才试本目录的单次启动命令。只加 ALLOW 变量在案例中无效。
转交：原生窗口正常而嵌入外壳退出，换熟悉 ctypes 的代码模型核对 XGetInputFocus 声明。实体验收选机页、串流内、退出重开。通过去 O7。

## O4 安卓应用有声无画
先试 ARM64 原生应用。Waydroid 先验桌面，再从非 Steam 入口验游戏模式。核对前台窗口归属、启动器存活、Wayland socket、会话总线和容器。不要写死用户 ID、DISPLAY 或应用号。单窗口会影响桌面，先保存旧值。
转交：音频正常仍无画面，交懂 Wayland 和 Gamescope 的模型检查合成路径。登录和草稿交机主。验收画面、声音、手柄、退出和再开后去 O7。

## O5 触控与横屏
先用 2560×1600 横屏校准四角与中心。核对内容矩形、缩放和旋转。运行 `python -m unittest discover -s tests -p test_gestures.py` 回放识别器。先仅打印动作名，在 Steam 首页、键盘弹出和应用切换时禁用退出动作。
转交：坐标偏移交视觉模型看无隐私的测试网格。误触则交代码模型检查多指取消、冷却和窗口焦点。实机手势与回退均正常去 O7。

## O6 性能与内存
先在同一游戏场景对比帧时间、温度、功耗和可用内存。检查 `grep -E 'MemTotal|MemAvailable' /proc/meminfo` 及 `cat /proc/pressure/memory`。80% 仅为案例的评估阈值。无持续压力不清缓存。保留温控与默认电源策略作为回退。
转交：用脚本做统计。持续热降频、内存压力或驱动异常才换系统性能模型。没有收益恢复默认，去 O7。

## O7 最终验收
从冷启动开始，依次检查游戏库可操作、触控、一次串流、一次应用退出重开、睡眠唤醒和用户服务状态。只验机主选用的功能。确认还原办法，标明模拟通过、实体通过、未测。记录开机到可操作的实际时间，不以进程启动替代。
转交：各失败项只回相应卡。若布局变化，单独回 F6。提交五字段摘要，结束会话，不继续改机。
