# 可选部署资产（游戏模式优化）

这里收录一台 Y700 Armada 设备用户目录里实际用过的优化脚本与单元，供后续维护和改造时参考。它们不会随主流程自动安装；部署前先备份平板上的同名文件，一次只改一项，并保留回退副本。文件均为纯文本公开版本，不含账号、配对码、模型或第三方二进制。

## 文件对照

| 仓库文件 | 平板常见位置 | 作用 |
| --- | --- | --- |
| [y700_gestures.py](y700_gestures.py) | `~/.local/bin/y700-gestures.py` | 游戏模式触屏手势完整版：支持[窗口工具栏](TOUCH.md)的前台应用优先接收返回或键盘动作，其他应用单指底边上滑退出、两指下滑截图、三指轻点键盘，并按前台应用路由 wiliwili 搜索面板动作。仓库的 [gestures.py](gestures.py) 是只做识别的简化参考实现 |
| [test_y700_gestures.py](test_y700_gestures.py) | 只在本机运行 | 手势回放测试，无需设备：`python -B optimize/test_y700_gestures.py` |
| [y700-performance.service](y700-performance.service) | `~/.config/systemd/user/y700-performance.service` | Steam/Plasma 会话启动约 12 秒后调用系统已有的 `/usr/bin/armada-power profile Performance` 并回读校验；单次服务，失败不重启整机 |
| [bili_launch.py](bili_launch.py) | `~/.local/lib/y700-bili-voice/bili_launch.py` | wiliwili（B 站 Flatpak）启动包装：私有 Sway/Xwayland 会话、搜索模式设置与回退记录 |
| [bili_voice.py](bili_voice.py) | 同目录 | GTK 图层壳上的语音搜索：本机离线识别后经私有 X11 剪贴板填入原生搜索框，不写录音与识别文本 |
| [bili_pinyin.py](bili_pinyin.py) | 同目录 | 中文拼音键盘与候选词；只读 `dict/pinyin.sqlite` |
| [kiosk_env.py](kiosk_env.py) | 同目录 | 环境变量合并辅助 |
| [verify_live.py](verify_live.py) | 同目录 | 在私有 Sway/Xwayland 会话内对真实 wiliwili 窗口做键鼠与像素核对；不在普通桌面运行 |
| [check_launch.py](check_launch.py) | 只在本机运行 | 启动包装的离线测试。设置 `XDG_RUNTIME_DIR` 后在 `optimize/` 运行：`python -B optimize/check_launch.py` |
| [search-title.png](search-title.png)、[empty.png](empty.png) | 同目录 | `verify_live.py` 的固定搜索标题与空输入框对照样本（通用界面片段） |

## 未包含的依赖

- 语音识别需要自行准备 `sherpa-onnx` aarch64 运行库与 zipformer 中文模型，拼音键盘需要由 Rime 冰数据生成的 `dict/pinyin.sqlite`，并放在 `~/.local/lib/y700-bili-voice/` 下。模型和词库体积较大且各有许可证，不放进仓库。
- 启动包装依赖系统已有的 Flatpak wiliwili、GTK3、libX11/libXtst/PIL、Sway 与 `~/.local/lib/y700-frame`（Sway/wlroots/gtk-layer-shell 用户级库）。
- 手势与性能服务依赖 Armada 自带的 Gamescope、libinput、`y700-keys.py` 与 `armada-power`。不同系统版本下接口可能变化，失效时先停服务再排查。

## 自测与状态

- 仓库内可离线运行的两组自测由 `tests/test_deploy.py` 调用：手势回放 4 项；启动包装 4 项（无符号链接权限的主机会跳过 1 项）。
- 其余脚本来自实机记录整理，本仓库测试环境不接平板、Steam、Flatpak 或 Waydroid，不能代替真机验收。

## 停止与回退

- 手势：`systemctl --user disable --now y700-gestures.service`，再用部署前的同名备份覆盖并重启用户服务。
- 性能服务：`systemctl --user disable --now y700-performance.service`；不改系统默认性能配置。
- 语音层：把 `~/.local/bin` 下对应启动器恢复为部署前备份（或指向原启动方式），需要时再移走 `~/.local/lib/y700-bili-voice/`；wiliwili 搜索模式按 `previous-search.json` 还原。
