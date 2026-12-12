# 用 Docker 运行账户同步服务

在仓库根目录使用 Docker Engine 和 Docker Compose v2 运行以下命令。网页继续使用现有的静态部署。这个容器单独运行账户同步 API，使用 SQLite 保存账户及加密快照。

## 本机启动

默认关闭注册，已注册用户仍可登录和同步。首次注册前，在 Bash 中输入自己设置的邀请码。在提示处输入的内容不会显示在命令历史里。

```bash
read -rs -p '为新注册设置邀请码：' LF_SYNC_INVITE
echo
export LF_SYNC_INVITE
docker compose -f deploy/compose.yaml up --build -d
docker compose -f deploy/compose.yaml ps
curl --fail http://127.0.0.1:8200/sync/health
```

健康检查会读取数据库。成功时响应含有 `"ok":true`，`registration_open` 表示当前是否允许注册。在前端账户同步设置中填写服务地址 `http://127.0.0.1:8200`。其他设备使用下文的 HTTPS 地址。

要关闭新注册，在当前 shell 执行以下命令。更新邀请码时，先重复上面的输入和导出步骤，再运行同一条 Compose 启动命令。

```bash
unset LF_SYNC_INVITE
docker compose -f deploy/compose.yaml up -d
```

## 存储与重启

服务进程使用 UID 10001，数据库路径为 `/data/sync.sqlite3`。命名卷 `linguaflow-sync_sync-data` 在更新镜像、重建或停止容器后继续保存数据。

```bash
docker compose -f deploy/compose.yaml down
docker compose -f deploy/compose.yaml up -d
```

删除命名卷（例如执行 `down -v`）会删除账户和快照。备份时先停止同步容器，再备份整个数据卷。邀请码通过运行时环境传入，镜像的构建上下文只包含服务源码和构建指令。

## 供其他设备访问

主机仅在 `127.0.0.1:8200` 发布服务端口。已有域名和 HTTPS 反向代理时，将同步域名转发到该本机端口，并保留完整的 `/sync/…` 路径。下面是运行在同一台主机上的 Caddy 配置示例。将示例域名替换为自己的同步域名，并配置 DNS 和证书。

```caddyfile
sync.example.com {
    reverse_proxy 127.0.0.1:8200
}
```

前端同步服务地址填写 `https://sync.example.com`。默认允许本机网页和本项目的 GitHub Pages 来源。自托管前端可显式设置允许来源后重建容器，来源填写前端的协议、域名和可选端口，例如：

```bash
export LF_SYNC_ALLOWED_ORIGINS=https://learn.example.com
docker compose -f deploy/compose.yaml up -d
```

多个来源用英文逗号分隔，显式列表会覆盖默认来源。保留需要继续访问的网页来源。只有反向代理需要对外发布 HTTPS 端口。
