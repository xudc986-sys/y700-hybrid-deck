# 二、游戏模式优化

从 [O0–O7](steps.md) 选当前症状。在平板普通用户会话操作。以下结果来自一台 Armada aarch64 设备。修改前保留原文件和服务启用状态，先单次试验。

### O1 · 先定位黑屏发生在哪一层

| 现象 | 优先检查 | 先别做 |
| --- | --- | --- |
| 两槽都回 Fastboot | [F6 分区类型和启动方向](../flash/README.md) | 连续切槽或重刷 |
| GRUB 之后没有桌面，logind 失败 | 内核日志中的 drm_panel_prepare、热插拔、spi0.0 超时。案例断开外设重启后恢复，诱因未证实 | 改错面板、恢复出厂 |
| 游戏模式运行中黑屏 | 用户日志中 Gamescope 和 wlr_seat_keyboard_notify_enter 断言 | 把会话崩溃直接当成内核故障 |

有完整关机途径就不要强制断电。反复在 GRUB 后黑屏，可查[上游排障](https://github.com/enij90/armada-tb321fu#troubleshooting)，仅在面板已确认且菜单提供时试一次对应的 no DisplayPort 测试项。本例未验证它。

### O2 · Steam 商店请求超时

案例登录已成功，界面仍等了约 80 秒。确认仅 DynamicUserStore 未完成后，一次重载中设置 5 秒超时，约 6.9 秒完成初始化。首屏推荐可能缺失，开机时序需另测。

[限时脚本](y700-steam-store-timeout.py) 只适用于已有本机 127.0.0.1:8080 调试接口、可信本地环境和系统 Python 的 websocket-client。不要为此开放端口。脚本会在 Steam 页面内临时包装 fetch，只对第一次匹配的无自带取消信号的商店 GET 生效，触发后或 65 秒后还原。未命中、已就绪或版本不支持则保留默认行为。

先检查 `/usr/bin/python3 -I -c "import websocket"`。在仓库根运行下列命令，已有同名文件时先停下并保存原件。启用仅影响下次游戏模式，不会主动关游戏。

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

下次启动后看 `journalctl --user -b -u y700-steam-store-timeout.service`。armed 仅代表挂接成功，inactive 可为正常结束。以能操作游戏库为准。若失败，运行 `systemctl --user disable --now y700-steam-store-timeout.service`，下次重开 Steam 恢复原生流程。

### O3 · Moonlight 只在串流时没手柄

案例的 Steam Input 接管了蓝牙 Xbox 手柄，Flatpak 内 SDL 又忽略了虚拟设备。先在游戏模式核对实际 VID/PID 和 Steam Input，查看 `grep -E 'Vendor=|Handlers=' /proc/bus/input/devices`。设备不同别照抄。以下命令作为一次性启动项运行，退出即回退。

```sh
flatpak run --user \
  --env=SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD=1 \
  --env=SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1 \
  --env=SDL_GAMECONTROLLER_IGNORE_DEVICES=0x045e/0x02e0 \
  --env=SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT=0x28de/0x11ff \
  com.moonlight_stream.Moonlight
```

实机在已有自定义 SDL 映射的启动器中恢复输入，独立命令需要在目标环境验证。若选机窗口一出现就闪退，单独检查嵌入外壳的 X11 指针类型。ARM64 上未声明 XGetInputFocus 的 ctypes 参数曾导致崩溃。

### O4 · 从桌面迁到游戏模式

1. 用 `waydroid status` 和 `systemctl is-active waydroid-container.service` 分开判断会话和容器。先在桌面打开目标应用，记录启动前的 `waydroid prop get persist.waydroid.multi_windows`。
2. 把入口指向保持存活的启动器，在子进程中清理 Steam 注入的库路径，使用当前用户实际的运行目录和会话总线。确认窗口归属和前台焦点。多窗口失焦时可在保存工作后试 `waydroid prop set persist.waydroid.multi_windows false`，正常结束会话后重开。回退时恢复原值并重开。
3. 本例用嵌套 Sway 承载单窗口合成画面，外框 2560×1600，内容区从 (0,100) 开始，尺寸 2400×1500。竖屏应用保持比例居中。按应用配置按键，避免给游戏强加翻页。B 逐层返回，双肩键重叠时只退出，单肩键在松开后生效。退出前先保存。

### O5–O7 · 手势与资源

[手势识别器](gestures.py) 只接收横屏像素坐标和单调时钟秒数。按触点 slot 调用 Swipe.event，事件为 down、move、up、cancel。只返回动作名，不监听设备、不执行关闭或截图。底边单指上滑退出、双指下滑截图、三指轻点键盘。接入时先校验前台窗口，丢失触点就重建识别器。先用 [回放测试](../tests/test_gestures.py) 验误触，再用实体屏验收。

案例每 2 分钟评估一次 MemAvailable，使用率达到 80% 才评估用户 app.slice 的 [memory.reclaim](https://docs.kernel.org/admin-guide/cgroup-v2.html#memory-interface-files)，自动每次上限 128 MiB，间隔至少 15 分钟。仅模拟验证了阈值，不代表游戏更快。避免全局定期清缓存。按 O7 比较同一场景，记录实测与未测项。
