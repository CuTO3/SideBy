# Sideby 中转服务

使用 Python 3.12 在项目根目录的虚拟环境执行以下命令。默认监听 127.0.0.1 的 TCP 28600，仅本机可访问，不会连接外部中转。

```sh
python -m pip install -r ops/deploy/requirements-relay.txt
python relay.py --data private
```

首次启动会生成 private/identity.pem 和 private/token.txt。将完整 Token 填入客户端。只向受信任的人分发 Token，切勿分发证书私钥。Token 允许访问服务器房间目录，房间密码控制加入权限。本版未提供独立账户或管理员权限。

## 配置与迁移

- 入口 relay.py 读取 var/config/src/backend/settings.toml。使用 --config 指定其他文件。命令行参数优先。配置无效时使用内置默认值并写日志。
- --host 指定本机绑定地址。--port 设置 TCP 端口。--budget 是所有订阅共享的目标预算，单位 kbps，0 表示不限制。客户端收到限额后调整编码目标，实际带宽可能波动。
- 数据目录相对当前工作目录。部署时用 --data 指定独立绝对目录，限制访问权限。一个目录只运行一个实例。日志路径可通过 SIDEBY_LOG_DIR 指定。
- 兼容原 rooms-4 协议设计。迁移旧证书前先停止原服务，分别备份 identity.pem、token.txt。将两份文件成对复制到独立目录，再指定 --data。复用原有密钥时可由密钥管理程序注入完整 SIDEBY_TOKEN 环境变量，优先于 token.txt，且必须匹配现有证书。恢复时停止服务并还原同一组备份。
- --rotate 会替换磁盘 Token 并退出。旧 Token 将失效。请先停服备份，并确保没有设置 SIDEBY_TOKEN。启动后所有客户端需要重新输入新 Token。
- 每房默认最多 8 人。意外掉线后保留席位 75 秒，服务重启会清空所有房间。媒体经 TLS 传输，服务端负责转发并能读取内容。弹幕扩展需要新版服务端。

## 验证

安装开发依赖后执行 python -m pytest tests/test_relay.py。测试仅使用临时证书和回环地址，覆盖配置回退、Token 认证、房间密码、音视频帧路由、弹幕、重连和异常帧长度。测试中的媒体为协议样本，无法反映真实游戏帧率或公网稳定性。
