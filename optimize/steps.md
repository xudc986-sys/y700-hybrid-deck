# 二、优化任务卡

## O0 建立基线
在平板游戏模式的用户会话运行 `python3 play.py doctor`、`uname -m`、`uname -r`、`systemctl --user is-active gamescope-session-plus@steam.service`。记录架构、内核、会话、故障复现动作和原配置。把观察写成布尔 JSON 交 `python3 optimize/triage.py` 分流。每次只改一项，先在用户级试运行。登录和配对交机主。
转交：小模型按路由选卡。黑屏 O1，卡 Steam O2，手柄 O3，安卓应用 O4，触控 O5，性能 O6。无需回到刷机流程。

## O1 黑屏
先区分 GRUB 之前、之后和进入 Steam 后。若能进入终端，检查 `journalctl -k -b | grep -E 'drm_panel_prepare|spi0.0|hotplug'` 和 `systemctl is-active systemd-logind`；上一次启动用 -b -1。保留日志在本机。断开扩展坞，能正常关机则先正常关机。偶发故障不改分区。
转交：面板异常交内核维护者。已到游戏模式而 Gamescope 崩溃先查用户会话。Steam 图标可见去 O2。双槽 Fastboot 去 F6。

## O2 登录成功却卡图标
先跑 `python3 optimize/storelog.py <本地Steam日志>` 只取分类与秒数。只有确认单一商店请求阻塞且回环调试已安全可用时，才按 optimize/README.md O2 试限时脚本；无调试端口不自行开放。脚本缺依赖、未命中、已就绪或版本不符都保留默认行为。不删登录数据、不关云存档。
转交：验证码或协议页面交机主。调试接口不匹配就停，交前端模型核对页面版本。验收到库可操作、可禁用服务回退再去 O7。

## O3 Moonlight 无手柄
先验 Steam 本身能响应，再跑 `python3 optimize/controller.py`。只有实际为单一 Xbox 045e:02e0 与单一 Steam 虚拟 28de:11ff 时才用一次性启动参数；只加 ALLOW 无效。原生、实体手柄、Steam 虚拟手柄与 Flatpak 内 SDL 分开验证。
转交：原生窗口正常而嵌入外壳退出，换熟悉 ctypes 的代码模型核对 XGetInputFocus 声明。实体验收选机页、串流内、退出重开，删除启动参数即回退。通过去 O7。

## O4 安卓应用有声无画
先试 ARM64 原生应用，再用 Waydroid。`python3 play.py doctor` 核对 gamescope-0 与总线 socket；`waydroid status` 与容器服务分开判断。入口用 `python3 play.py android PACKAGE`，它在 Gamescope 内嵌套 Sway，已有会话/错误 socket/应用缺失/超时/信号中断都停且不误杀其他会话。不写死用户 ID、DISPLAY 或应用号；改 `multi_windows` 前保存旧值。
转交：音频正常仍无画面，交懂 Wayland 与 Gamescope 的模型。登录和草稿交机主。桌面与游戏模式分别验收画面、声音、手柄、退出与再开后去 O7。

## O5 触控与横屏
先用 2560×1600 横屏校准四角与中心，运行 `python3 touch.py` 预览。核对内容矩形、缩放和旋转；运行 `python -m unittest discover -s tests -p test_gestures.py` 回放识别器。默认只打印动作名，只在确认前台应用为启用目标时接入，禁全局抢按键；Steam 首页、键盘弹出和切换应用时禁用退出动作。
转交：坐标偏移交视觉模型看无隐私测试网格。误触交代码模型查多指取消、冷却和焦点。实机手势、按应用回退均正常去 O7。

## O6 性能与内存
用 `python3 optimize/perf.py sample` 记录可用内存、使用率与 PSI，保存 JSONL；同一场景前后用 `perf.py compare` 对照中位数，缺失字段标未测。80% 只是案例阈值，无持续压力不清缓存，不按固定比例杀后台或改内核策略。保留温控与默认电源策略作为回退。
转交：用脚本做统计。持续热降频、内存压力或驱动异常才换系统性能模型。没有收益恢复默认，去 O7。

## O7 最终验收
从冷启动开始，逐项检查游戏库可操作、触控、一次串流、应用退出重开、睡眠唤醒和用户服务状态，只验机主选用的功能。确认还原办法，标明实机通过、失败、未测、未选。记录开机到可操作的实际时间，不以进程启动替代。
转交：各失败项只回相应卡。若布局变化，单独回 F6。提交五字段摘要，结束会话，不继续改机。
