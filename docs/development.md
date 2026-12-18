# Sideby · Python 版开发指南

为朋友一起看游戏、共享应用和语音聊天设计的 Windows 桌面客户端。此分支是 Python 0.8.0a2 原版界面测试版。旧版在 v0.7.1 标签下，两个版本分开运行和存放。

## 本机使用

Windows x64，Python 3.12。预构建版本可运行 dist/SidebyPy/SidebyPy.exe。请保留相邻的 _internal 文件夹。启动后直接进入 0.7.1 的离线工作台，不会自动连接服务器。选择「应用窗口」「整个屏幕」或「试播雪山动态样片」。共享整个屏幕时可开启系统声音，可能包含朋友的语音。应用模式下每个窗口的「画面」与「声音」可独立勾选，各最多四个。仅声音时只编码 Opus 音轨，不抓取画面。只想分享一个应用时请使用「应用窗口」，选中的窗口按所在显示器的桌面坐标叠放，其余区域为黑色。未选中的窗口不会遮挡已选窗口，移到另一块屏幕时画布会跟随调整。透明区域会显示下层已选窗口。采集时请求关闭 Windows 捕获边框，系统不支持时沿用系统设置。仅预览时默认以最高 1080p 合成，开播后按实际编码尺寸显示。应用声音需要 Windows 内部版本 20348 或以上，按进程树采集，同一进程的多个标签页无法分开。采集失败不会退回系统声音。插帧、应用声音和麦克风通过开关位置与底色表示状态。设备启动失败时开关自动复位。麦克风增益默认 150%，可调至 400%，过高可能削波。本机开麦仅作输入检测。

开发环境在项目根目录建立，PowerShell 示例

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r ops/build/requirements-dev.lock
.\.venv\Scripts\python.exe main.py
~~~

只运行客户端可安装 ops/build/requirements-client.txt。单独运行中转服务可参阅[中转配置和迁移](relay.md)，无需 GUI 依赖。

## 两个客户端本机联调

1. 在本机单独运行 dist/SidebyRelay/SidebyRelay.exe 或使用下方命令。监听地址默认 127.0.0.1，端口默认 28600。控制台显示 Token 文件位置。退出用 Ctrl+C。
2. 打开两个客户端，点击「服务器」→「添加服务器」，填名称、地址、端口和完整 Token，保存后点「连接」。使用不同昵称。服务器档案保存在当前用户的 %LOCALAPPDATA%/Sideby/SidebyClassic/servers.json，凭据由 Windows DPAPI 加密。不会自动读取旧版配置。首次使用需重新添加，后续在同一用户下可以复用。
3. 一端创建房间，另一端从大厅加入。加密房间需先填写密码。共享前核对来源。点击成员头像观看，再点击自己回到预览。对方尚未开播时可停留等待。观看时可以开麦和共享，点击自己的头像可修改画质。成员下方的麦克风与媒体滑块分别控制本地播放音量，折叠后隐藏。「静音他人」同时关闭这两类播放。
4. 双击画面或按 F11 切换全屏，Esc 退出全屏。置顶弹幕适合窗口和无边框场景，独占全屏可能遮挡。按 M 切换置顶小窗。短时掉线后程序会尝试恢复原房间和先前启用的共享与麦克风。如需结束共享，请主动停止或退出。

~~~powershell
.\.venv\Scripts\python.exe relay.py --host 127.0.0.1 --port 28600 --data "$env:LOCALAPPDATA\Sideby\private"
~~~

## 实现与限制

- assets/classic 保留 0.7.1 页面、CSS、图标和交互，src/frontend/classic 使用 PySide6 的 Qt WebEngine 显示内置界面并通过 Qt WebChannel 调用 Python。程序不依赖 Electron、浏览器窗口或本地 HTTP 服务。src/frontend 保留第一版测试界面模块和复用的置顶弹幕组件。src/services 管理服务器档案、窗口枚举、TLS 连接和协议校验，src/core/media 负责 Windows Graphics Capture、WASAPI、WebM VP8 和 Opus，src/backend 处理房间与中转。assets 下是主题和图标，配置位于 var/config/src 对应目录。日志由 src/utils/logs.py 轮转。
- TLS 1.3 和 Token 证书指纹用于客户端与中转之间的验证。中转能读取媒体内容。本版仍使用房间密码和服务器 Token，未加入分级账号。真实窗口和屏幕由 Python 采集并用 CPU 编码。内置动态样片沿用页面的 MediaRecorder。播放和语音解码由内置渲染器处理。旧版协议的互通性需单独验收。弹幕需要中转和两端均支持 chat。纯音频收听建议双方更新客户端。中转默认仅监听本机，需要同时绑定 IPv4 和 IPv6 时可显式指定 `--host "*"`。
- 流畅预设为 540p / 120 FPS 上限。可选插帧会在相邻帧间混合，适合低帧率窗口，可能带来重影和一帧额外等待。观看页的播放缓冲不是端到端延迟。曲线横轴为最近 30 秒，纵轴为 Mbps。自动码率按分辨率设定目标，受中转预算和拥塞反馈限制。帧率和带宽不保证跑满。观众帧率取最近反馈的播放帧率均值。缺少反馈时可能显示估算值。延迟由网络往返时间和播放器缓冲估算。离线回放指标不包含网络。真实来源的本地预览使用独立低频图像流，观众收到单独编码的 WebM。
- Python 版暂不替换线上服务。不要上传身份文件、Token、账户、日志或个人配置。

## 构建和验证

直接在仓库根目录运行。前端在 src/frontend，服务端在 src/backend，音视频在 src/core/media。源码模块对应的参数位于 var/config 下的同路径 TOML 文件。构建缓存位于 var/cache，生成的客户端和中转程序位于 dist。运行版和 history 目录独立保留，不会被构建脚本更新。

~~~powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pytest -q
.\ops\build\windows.ps1 -Python (Resolve-Path .\.venv\Scripts\python.exe)
.\dist\SidebyPy\SidebyPy.exe --smoke .\var\temp\smoke-new
$env:SIDEBY_TEST_RELAY = (Resolve-Path .\dist\SidebyRelay\SidebyRelay.exe).Path
.\.venv\Scripts\python.exe -m pytest tests/test_classic.py tests/test_desktop.py -q
.\.venv\Scripts\python.exe -m tests.window_benchmark
~~~

构建脚本会重新生成 dist 中对应的程序目录，请把用户数据放在程序目录以外。自检需要全新的截图目录。自动测试仅使用回环连接和合成音视频。设置 SIDEBY_WINDOW_TEST=1 可启用独立 Windows 窗口采集测试。最后一个可选测试会短暂显示并采集自建的渐变窗口，不采集桌面或麦克风。上一版独立采集模块一次 1280×720、目标 60 FPS、4 Mbps 的本机测试在预热后 5 秒内分别测得采集 59.2、编码 52.6、解码 52.4 FPS。实际游戏、外网、音频设备和不同硬件仍需测试。

## 版本记录

0.0 是立项记录。0.1.0 至 0.7.1 的 11 份快照按本地源码归档重建，提交时间为整理时间。早期固定服务器地址和证书指纹已改为环境变量。历史标签用于回顾，未重新部署。
