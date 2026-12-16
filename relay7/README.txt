Sideby Relay 0.7.0  |  x86-64
Linux
chmod +x relay-linux-amd64
./relay-linux-amd64 -port 28600 -data ./private

Windows PowerShell
.\relay-windows-amd64.exe -port 28600 -data .\private

首次运行生成 private/identity.pem 和 private/token.txt。仅把地址、端口和 token.txt 中的一行发给受信任用户。禁止分享 identity.pem。限制数据目录读权限，开放选定 TCP 端口。无需额外数据库。
更换 Token 时先停止服务，用相同 -data 参数加 -rotate 运行一次，再正常启动。旧 Token 会失效，逐个通知用户重新填写。
可选参数 -budget 5500 表示所有观看连接合计的媒体预算为 5500 kbps，客户端按提示动态降低目标码率。默认 0 不限制。意外断线保留 75 秒恢复凭据。房间列表向通过服务器 Token 验证的成员开放。房间数据仅驻留内存，重启清空。限制 64 个并发连接，每房间 8 人。只做转发，不做转码。外网带宽按各路码率乘观看人数求和。
systemd 模板使用 /serve/service/cucl-rooms/relay 和 /var/lib/cucl-rooms。调整路径后再安装。
源码构建可用 Go 1.27，go build -trimpath -o relay main.go。客户端使用 Electron 42.11.18 x64，复制 app 到发行版 resources/app，重命名 electron.exe 即可。



若升级旧版，请先备份二进制与配置，沿用原数据目录以保留证书和 Token。新版本只向所观看的主播转发接收质量统计。示例配置 5500 kbps 适用于约 6 Mbps 的独占上行，实际请按其他服务用量调整。
