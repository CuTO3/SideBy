# Sideby 比邻

为朋友一起看游戏、共享应用和语音聊天设计的 Windows 桌面客户端。此分支是 Python 0.8.0a1 测试版。旧版在 v0.7.1 标签下，两个版本分开运行和存放。

## 本机使用

Windows x64，Python 3.12。预构建版本可运行 dist/SidebyPy/SidebyPy.exe。请保留相邻的 _internal 文件夹。选择「本机离线预览」可以单独测试屏幕或窗口采集，不会建立网络连接。系统声音默认关闭，开启后录入默认输出设备上的所有声音，可能包含朋友的语音。麦克风仅在联网房间中手动开启。

开发环境在项目根目录建立，PowerShell 示例

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r ops/build/requirements-dev.lock
.\.venv\Scripts\python.exe main.py
~~~

只运行客户端可安装 ops/build/requirements-client.txt。单独运行中转服务可参阅[中转配置和迁移](docs/relay.md)，无需 GUI 依赖。

## 两个客户端本机联调

1. 在本机单独运行 dist/SidebyRelay/SidebyRelay.exe 或使用下方命令。监听地址默认 127.0.0.1，端口默认 28600。控制台显示 Token 文件位置。退出用 Ctrl+C。
2. 打开两个客户端，填相同地址、端口和完整 Token，使用不同昵称。Token 也可由 SIDEBY_TOKEN 环境变量提供。仅地址、端口和昵称写入当前 Windows 用户设置。
3. 一端创建房间，另一端从大厅加入。加密房间需先填写密码。共享前核对来源。点击成员头像观看，再点击自己回到预览。成员下方的滑块只影响本机听到的该成员语音。
4. 双击画面或按 F11 切换全屏，Esc 退出全屏。游戏上层弹幕适合窗口和无边框场景，独占全屏可能遮挡。掉线后尝试恢复房间，麦克风和共享需手动重开。

~~~powershell
.\.venv\Scripts\python.exe relay.py --host 127.0.0.1 --port 28600 --data "$env:LOCALAPPDATA\Sideby\private"
~~~

## 实现与限制

- src/frontend 存放 PySide6 界面，src/services 管理 TLS 连接和协议校验，src/core/media 负责 Windows Graphics Capture、WASAPI、WebM VP8 和 Opus，src/backend 处理房间与中转。assets 下是主题和图标，配置位于 var/config/src 对应目录。日志由 src/utils/logs.py 轮转。
- TLS 1.3 和 Token 证书指纹用于客户端与中转之间的验证。中转能读取媒体内容。账号分级管理、持久保存多服务器凭据、画中画及硬件编码尚未迁移。旧版协议的互通性需单独验收。弹幕需要两端使用新版。
- 画质预设选择不同分辨率和帧率上限。自动码率按分辨率设定目标，受中转预算和拥塞反馈限制。帧率和带宽不保证跑满。观众帧率取最近反馈的最低解码帧率。延迟按网络往返时间和缓冲块数估算，未计入全部采集和显示耗时。离线时没有观众反馈。
- Python 版暂不替换线上服务。不要上传身份文件、Token、账户、日志或个人配置。

## 构建和验证

在 Windows 的开发环境下运行

~~~powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pytest -q
.\ops\build\windows.ps1 -Python (Resolve-Path .\.venv\Scripts\python.exe)
.\dist\SidebyPy\SidebyPy.exe --smoke .\var\temp\smoke-new
$env:SIDEBY_TEST_RELAY = (Resolve-Path .\dist\SidebyRelay\SidebyRelay.exe).Path
.\.venv\Scripts\python.exe -m pytest tests/test_desktop.py -q
.\.venv\Scripts\python.exe -m tests.window_benchmark
~~~

构建脚本会重新生成 dist 中对应的程序目录，请把用户数据放在程序目录以外。自检需要全新的截图目录。自动测试仅使用回环连接和合成音视频。最后一个可选测试会短暂显示并采集自建的渐变窗口，不采集桌面或麦克风。一次 1280×720、目标 60 FPS、4 Mbps 的本机测试在预热后 5 秒内分别测得采集 59.2、编码 52.6、解码 52.4 FPS。实际游戏、外网、音频设备和不同硬件仍需测试。

## 版本记录

0.0 是立项记录。0.1.0 至 0.7.1 的 11 份快照按本地源码归档重建，提交时间为整理时间。早期固定服务器地址和证书指纹已改为环境变量。历史标签用于回顾，未重新部署。

