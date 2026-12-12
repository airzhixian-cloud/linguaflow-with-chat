# LinguaFlow 账户与加密同步

同步服务适合个人或小组自托管，每个账户保存一份最新学习快照。浏览器主动选择上传或恢复。两台设备同时写入时，服务器只接受第一份更新，另一台需要刷新云端状态再决定如何处理本地记录。

LinguaFlow 2.2 的「英语 × 情商」沿用原来的加密格式和账户。已部署的 LinguaFlow 同步服务无需升级。快照包含词卡（含已收录的错拼与正确拼写）、复盘统计、收藏、计划和主动保存的情境、日记、行动与重练对照句。自动收词开关只保留在当前浏览器。完整对话、临时自评和录音不会同步。详细范围见[练习指南](EQ_COACH.md)。

新版恢复 2.0 快照时保留本机已有的情商练习记录。恢复包含情商记录的新版快照时，这部分也会被替换。请先更新各台设备上的网页再上传，避免旧版客户端忽略新增字段。

## 启动

在仓库根目录使用 Python 3.10+，需要标准库支持 SQLite 和 `hashlib.scrypt`。也可以使用 [Docker 部署](deploy/README.md)。

```bash
python3 -m pip install fastapi uvicorn 'pydantic>=2'
python3 -m uvicorn sync_server:app --host 127.0.0.1 --port 8200 --workers 1 --no-access-log
```

服务只提供 `/sync` 接口，独立于静态网页和模型代理。首次注册前，在启动服务的 Bash 终端里输入自己设定的随机邀请码，再运行上面的启动命令。提示输入时字符会隐藏。

```bash
read -r -s -p '设置邀请码 ' LF_SYNC_INVITE
echo
export LF_SYNC_INVITE
```

在另一终端执行 `curl --fail http://127.0.0.1:8200/sync/health`。响应中的 `ok` 表示数据库可读，`registration_open` 表示当前允许注册。注册完成后可用 Ctrl+C 停止服务，执行 `unset LF_SYNC_INVITE` 并重新启动，已注册用户仍可登录。

在本机 HTTP 页面打开账户设置，服务地址填 `http://127.0.0.1:8200`，网页会追加 `/sync`。跨设备时，通过 HTTPS 反向代理将自有同步域名的 `/sync/` 路径转发到本机 8200 端口，保留请求方法、认证头和 JSON 请求体。浏览器填写该域名的 HTTPS 地址。仅向自己信任的服务发送登录凭据。

## 配置

| 环境变量 | 作用 |
| --- | --- |
| `LF_SYNC_DB` | SQLite 文件路径，默认 `~/.local/share/linguaflow/sync.sqlite3`。服务用户需能写入所在目录。使用独立的持久化目录，避免放进静态文件服务目录。 |
| `LF_SYNC_INVITE` | 默认关闭注册。设置 1–256 个字符的共享邀请码后可注册，邀请码可重复使用，修改后重启生效。 |
| `LF_SYNC_ALLOWED_ORIGINS` | 默认允许 localhost、127.0.0.1、IPv6 回环地址对应的 HTTP(S) 页面和 `https://airzhixian-cloud.github.io`。指定时使用英文逗号分隔的完整网页来源覆盖默认列表，如 `https://learn.example.com,http://localhost:3000`。来源包含协议、主机和可选端口。建议通过本机 HTTP 打开下载的单文件网页。 |

统一使用单进程和本地磁盘。5 分钟滚动窗口内，注册、登录、删除账户的尝试按用户名最多 10 次，按来源 IP 最多 30 次，其中注册最多 5 次，进程总计最多 300 次。成功和失败均计入，进程重启后限流计数重置。反向代理应覆盖客户端提供的转发头，仅信任已知代理，并限制到达应用的请求大小和频率。关闭认证头、请求体和响应体日志。

## 密码与记录

- 用户名为 3–32 位英文字母、数字、短横线或下划线，统一转小写。浏览器要求密码长度为 10–128 个 Unicode 码点。
- 浏览器分别调用 PBKDF2-HMAC-SHA256（600,000 轮、输出 32 字节）。认证盐为 `LinguaFlow:auth:v1:` 加小写用户名，得到的认证凭据经标准 Base64 编码后放入请求的 `password` 字段。该凭据可直接用于登录和删除账户，需像密码一样保密。服务器再用独立随机盐和 scrypt 保存校验值。
- 加密盐为 `LinguaFlow:data:v1:` 加注册时生成的随机 `salt` 字符串。浏览器用派生的 AES-256-GCM 密钥加密学习记录，每次生成 12 字节随机 IV。密钥仅驻留浏览器内存。服务器检查 `LF1.<IV 的 Base64>.<密文和认证标签的 Base64>` 格式与大小，完整性验证和解密在浏览器完成。
- 服务器可见用户名、认证和会话校验值、随机盐、版本、更新时间及密文长度。请妥善保管密码，服务端无法找回原密码或代为解密。定期导出加密备份。停止服务后再备份整个数据库目录。删除账户会清除活动数据库中的账户、快照和会话，历史备份按自托管者的保留策略处理。

## 接口和限制

注册与登录分别向 `POST /sync/register` 和 `POST /sync/login` 发送 JSON `{username, password}`，注册还要提供 `invite`。返回 `{username, token, salt}`。后续请求通过 `Authorization: Bearer <token>` 认证。会话固定有效期 7 天，重新登录可创建独立会话。

| 方法与路径 | 用途 |
| --- | --- |
| `GET /sync/snapshot` | 读取 `{revision, payload, updated_at}`。初始版本为 0，后两项为 null。 |
| `PUT /sync/snapshot` | 发送 `{revision, payload}`，加密信封最大 4 MiB，含 JSON 外层的整个请求体最大 5 MiB。 |
| `DELETE /sync/snapshot` | 发送 `{revision}` 清空云端快照。清空和上传均递增版本，返回新版本与 UTC 时间。 |
| `POST /sync/logout` | 立即撤销当前会话。 |
| `DELETE /sync/account` | 发送 `{password}` 重新验证，删除账户、快照及所有会话。 |

其他接口请求体上限为 8 KiB。写入冲突返回 409，超时或失去响应后先获取最新版本再判断是否重试。恢复前先导出当前设备记录，快照之间没有自动合并功能。

在安装 `httpx` 后运行 `python3 -B -m unittest -v test_sync_server`，测试使用临时数据库。
