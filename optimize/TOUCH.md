# 游戏模式中的窗口触控

[触控板](y700_pad.py)把轻点、移动和拖动分开。双指点按右键，同向滑动滚动，捏合不当滚轮。第二指打断拖动时释放按键。

[手势服务](y700_gestures.py)优先把底边中央上滑交给已接入的前台窗口处理返回。两侧上滑和双指截图在这些窗口被拦截，三指手势请求键盘。没有对应套接字时沿用原动作。工具栏忙时避免把返回误判为关闭。

## 先测试再接入

1. 仓库根目录运行 `python -B optimize/test_y700_touch.py`。Linux 另测 Unix 套接字路由，Windows 会跳过这一项。
2. 对照[部署说明](DEPLOY.md)备份旧手势脚本。更新到同一版的 `~/.local/bin/y700-gestures.py`，并把 [y700_desktop.py](y700_desktop.py)、[y700_touch.py](y700_touch.py)、[y700_pad.py](y700_pad.py) 按原名放在同一目录。
3. 先核对 Gamescope 的 X11 显示号、[监视器](y700_desktop.py) 中的 APPS 映射及可执行文件。数字是案例中的非 Steam 快捷方式 ID。应用、启动路径或 ID 不同需要自行适配，保留进程及窗口归属检查。依赖 GTK 3、PyGObject、Cairo、X11、Xi、Xtst、xprop 和 stdbuf，拼音词库见部署说明。
4. 在游戏模式的用户会话里前台试跑 `python3 -IBu ~/.local/bin/y700_desktop.py`。验证切换窗口后工具栏消失、返回不误关应用、退出后触控恢复。截图保存到 `~/Pictures/Screenshots`。原生 Wayland 窗口不在此验证范围内。
5. 确认无冲突后可选用[用户服务示例](y700-desktop-touch.service)。回退时先执行 `systemctl --user disable --now y700-desktop-touch.service`，再还原手势脚本并重启原用户服务。避免同时启动两份监视器。
