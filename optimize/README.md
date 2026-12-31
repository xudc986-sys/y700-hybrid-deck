# 二、游戏模式优化

从 [O0–O7](steps.md) 选当前症状。在平板普通用户会话操作。以下结果来自一台 Armada aarch64 设备；合成测试只证明工具逻辑，不代表游戏更快。修改前保留原文件和服务启用状态，先单次试验，默认用户级、可回退。

### O0 · 只读环境与分流

在游戏模式会话的仓库根运行 `python3 play.py doctor`：只输出架构、工具是否在 PATH、`gamescope-0` 与会话总线 socket 状态、家目录剩余空间；不读取账号或设备标识。把观察到的阶段写成 JSON 交 `python3 optimize/triage.py`（stdin 读入，键为布尔值）：`fastboot_only`、`boot_logo`、`grub_menu`、`panel_error`、`logind_failed`、`gamescope_assert`、`kde_desktop`、`steam_running`、`steam_icon_stuck`、`stream_input_missing`、`android_app_issue`、`touch_issue`。它只路由到对应卡号与原因码，不执行动作。缺事实保持 `null` 并标未测。

### O1 · 先定位黑屏发生在哪一层

| 现象 | 优先检查 | 先别做 |
| --- | --- | --- |
| 两槽都回 Fastboot | [F6 分区类型和启动方向](../flash/README.md) | 连续切槽或重刷 |
| 无开机标志或 GRUB 前中断 | 供电、线材、启动链；保留默认启动项 | 改面板参数或重刷 |
| GRUB 之后没有桌面，logind 失败 | 内核日志中的 drm_panel_prepare、热插拔、spi0.0 超时。案例断开外设重启后恢复，诱因未证实 | 改错面板、恢复出厂 |
| 游戏模式运行中黑屏 | 用户日志中 Gamescope 和 wlr_seat_keyboard_notify_enter 断言 | 把会话崩溃直接当成内核故障 |

有完整关机途径就不要强制断电。反复在 GRUB 后黑屏，可查[上游排障](https://github.com/enij90/armada-tb321fu#troubleshooting)，仅在面板已确认且菜单提供时试一次对应的 no DisplayPort 测试项。本例未验证它。

### O2 · Steam 商店请求超时

案例登录已成功，界面仍等了约 80 秒。确认仅 DynamicUserStore 未完成后，一次重载中设置 5 秒超时，约 6.9 秒完成初始化。首屏推荐可能缺失，开机时序需另测。

先用 `python3 optimize/storelog.py <本地日志>` 分类本机日志（只输出 `no_login`、`store_blocked`、`store_completed` 等代码与秒数，不打印原文）。只有 `store_blocked` 且耗时明显时才考虑限时脚本。无调试端口时不要自行开放端口。

[限时脚本](y700-steam-store-timeout.py) 只适用于已有本机 127.0.0.1:8080 调试接口、可信本地环境和系统 Python 的 websocket-client。脚本会在 Steam 页面内临时包装 fetch，只对第一个没有自带取消信号的商店 GET 生效，触发后或 65 秒后还原；后续请求、带 signal 的请求、非 GET 与其他 URL 一律原样通过。未命中、已就绪或版本不支持则保留默认行为；缺 websocket-client 时直接退出不改页面。先检查 `/usr/bin/python3 -I -c "import websocket"`。

在仓库根运行下列命令（已有同名文件时先停下并保存原件；启用仅影响下次游戏模式）：

```sh
(
  set -eu
  bin="$HOME/.local/bin"
  units="$HOME/.config/systemd/user"
  name=y700-steam-store-timeout
  mkdir -p "$bin" "$units"
  for dest in "$bin/$name.py" "$units/$name.service"; do
    [ ! -e "$dest" ] && [ ! -L "$dest" ] || exit 1
  done
  install -m 644 "optimize/$name.py" "$bin/"
  install -m 644 "optimize/$name.service" "$units/"
  systemctl --user daemon-reload
  systemctl --user enable "$name.service"
)
```

下次启动后看 `journalctl --user -b -u y700-steam-store-timeout.service`。armed 仅代表挂接成功，inactive 可为正常结束。以能操作游戏库为准。若失败，运行 `systemctl --user disable --now y700-steam-store-timeout.service`，下次重开 Steam 恢复原生流程；不要改登录数据或云存档设置。

### O3 · Moonlight 只在串流时没手柄

案例的 Steam Input 接管了蓝牙 Xbox 手柄，Flatpak 内 SDL 又忽略了虚拟设备。先在游戏模式运行 `python3 optimize/controller.py`（读取 `/proc/bus/input/devices`，只输出匹配结论）。只有实际同时看到单一 Xbox 045e:02e0 与单一 Steam 虚拟手柄 28de:11ff 时才给一次性参数；缺失或重复设备都会停止。原生、实体手柄、Steam 虚拟手柄、Flatpak 内 SDL 四层需分别验收，不凭「已连接」判断。

以下命令作为一次性启动项运行，退出即回退；不要写全局 Flatpak override。无效时删除启动选项恢复原值。

```sh
flatpak run --user \
  --env=SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD=1 \
  --env=SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1 \
  --env=SDL_GAMECONTROLLER_IGNORE_DEVICES=0x045e/0x02e0 \
  --env=SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT=0x28de/0x11ff \
  com.moonlight_stream.Moonlight
```

实机在已有自定义 SDL 映射的启动器中恢复输入，独立命令需要在目标环境验证。若选机窗口一出现就闪退，单独检查嵌入外壳的 X11 指针类型：ARM64 上未声明 XGetInputFocus 的 ctypes 参数曾导致崩溃。完成选机页、串流内输入、退出重开三项即回退验证。

### O4 · 桌面与游戏模式运行安卓应用

先试 ARM64 原生应用。Waydroid 先验桌面再验游戏模式。用 `waydroid status` 和 `systemctl is-active waydroid-container.service` 分开判断会话与容器；先记录 `waydroid prop get persist.waydroid.multi_windows` 原值。全新未初始化环境才在确认镜像来源后初始化，已有数据不要强制再初始化。分包用 `python workshop.py apks DIR` 检查，安装时用整组。

游戏模式入口用 [play.py](../play.py)：新增非 Steam 快捷方式，目标 `/usr/bin/python3`，启动选项 `"仓库绝对路径/play.py" android PACKAGE`（普通用户）。该启动器在 Gamescope 内嵌套 Sway，要求 `gamescope-0` 与会话总线 socket；遇到已有 Waydroid 会话、错误 socket、应用缺失、超时或信号中断都会停止，只有自己启动且 display 匹配的会话才会被清理，不误杀其他会话。验证清单：前台窗口归属、声音、手柄/触控、退出后 `waydroid status` 无残留、再开一次；桌面与游戏模式分别记录。回退：删除快捷方式；若改过 `multi_windows` 恢复原值并重开会话。

### O5 · 手势与资源

[手势识别器](gestures.py) 只接收横屏像素坐标与单调时钟秒数。按触点 slot 调用 Swipe.event（down、move、up、cancel），只返回动作名，不监听设备、不执行关闭或截图。默认只用 `python3 touch.py` 预览（GTK3 + PyGObject；F11 全屏、Esc 退出、四角与中心校准、缩放按窗口尺寸映射）。它只显示本窗口事件，多指取消和 0.32 秒冷却由识别器处理，不抢全局按键。

按应用启用示例（仅在确认前台窗口属于目标应用时处理动作；其他应用直接忽略；退出前保存；不注册全局热键）：

```python
from optimize.gestures import Swipe

def on_touch(swipe, event, focused_app, target_app, running):
    if focused_app != target_app or not running:
        return None          # 焦点切换或键盘弹出时禁用
    action = swipe.event(event["kind"], event["slot"], event["t"], event["x"], event["y"])
    if action == "exit":
        save_then_exit()     # 先保存，再由应用自己的退出流程结束
    return action            # shot/keyboard 仅打印或交应用处理
```

回退：删除该应用的接入代码或配置，恢复默认预览；不要全局改写输入设备映射。误触先回放 `python -m unittest discover -s tests -p test_gestures.py` 并保存轨迹。

### O6 · 性能采样与前后对照

用 `python3 optimize/perf.py sample` 输出一行 JSON（可用内存、已用百分比、PSI some avg10；缺失字段为 null），按 `python3 play.py memory` 或手动采样保存为 JSONL。用 `python3 optimize/perf.py compare before.jsonl after.jsonl` 比较中位数与差值；任一指标缺失显示 `untested`，不推断收益。案例每 2 分钟评估一次 MemAvailable，80% 仅为案例阈值，且自动回收每次上限 128 MiB、间隔至少 15 分钟；仅模拟验证阈值，不代表游戏更快。不要按固定百分比杀后台、清页缓存或改内核/温控策略。无收益恢复默认。

### O7 · 最终验收清单

从冷启动开始，逐项记录「实机通过 / 失败 / 未测 / 未选」，离线通过单列：

| 验收项 | 放行条件 | 失败回哪 |
| --- | --- | --- |
| 双系统（如已刷） | A、B 各断线冷启；分区类型、活动槽、UFS LUN 与容量吻合 | F6 |
| 显示与睡眠 | BOE 画面、音量、休眠唤醒正常 | O1 |
| Steam | 记录冷启动到库可操作秒数，登录保留，服务可禁用回退 | O2 |
| 串流 | 选机页、串流内均有手柄，退出再开一次 | O3 |
| 应用 | 原生与安卓分别在桌面/游戏模式验音画、输入、退出、无残留、再开 | O4 |
| 触控 | 四角、中心、缩放、多指取消、冷却、焦点切换与误触保护 | O5 |
| 负载 | 记录帧时间、温度与内存，能恢复，服务无新增失败 | O6 |

只验机主实际选用的功能。把本次修改、原值、撤回命令留在本机；不公开验收日志。

### 可选部署资产

实机用过的完整触屏手势、wiliwili 本地语音/拼音搜索层与性能配置用户服务的公开版本放在本目录，部署位置、缺失依赖与回退见 [DEPLOY.md](DEPLOY.md)。它们不随主流程安装；仓库测试只运行其中的离线自测。
