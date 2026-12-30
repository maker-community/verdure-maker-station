# 连接已有的 Azure PostgreSQL 和 Keycloak

专用服务部署示例见 [compose.azure.yaml](../compose.azure.yaml)。它单独运行 Web，外部身份库继续由现有 Keycloak 管理。不要把开发 Compose 的身份容器、测试账号或初始化开关带入线上。

## 正式站点

示例使用 `station.example.com`，对外入口为 `https://station.example.com/`。在确认域名解析、HTTPS 入口和证书后使用以下参数。开发环境维持 localhost。

| 配置项 | 值 |
| --- | --- |
| STATION_HOST | `station.example.com` |
| REVIEW_SITE | `https://station.example.com/` |
| Keycloak Valid redirect URIs | `https://station.example.com/signin-oidc` |
| Keycloak Valid post logout redirect URIs | `https://station.example.com/signout-callback-oidc` |

本机的模拟场地、账号和密码文件保留在开发栈中。生产数据库保持独立，部署前核对实际库名与 Keycloak 客户端。

## 数据库

1. 在目标服务器确认独立业务数据库、网络访问、备份和授权的迁移身份。本项目使用默认 public schema。先核对已有表，特别是 Studios。以迁移身份执行 [Database.sql](../Web/Infrastructure/Database.sql)，它增加本地账号、会话、收藏及场地归属。脚本不会猜测旧场地所有者。先在预发布库验证，已有同名但结构不同的表需单独处理。
2. 给运行身份授予数据库连接、schema 使用权限、StationUsers、StationSessions、Studios、SavedStudios 和 ReviewEvents 所需读写权限，以及 Studios 和 ReviewEvents 自增序列的使用权限。运行身份无需建库或创建扩展。普通 PostgreSQL 可关闭空间字段。原有 PostGIS 坐标列会保留，未开启空间模式时不读写。
3. 通过部署环境的秘密存储注入 AZURE_POSTGRES_CONNECTION。格式示例为 `Host=<name>.postgres.database.azure.com;Port=5432;Database=<db>;Username=<app>;Password=<secret>;SSL Mode=VerifyFull;Pooling=true;Timeout=15`。使用服务器证书匹配的 FQDN，并确认镜像信任当前 CA。不要把密码写进仓库或聊天记录。

数据库脚本会增加可空的 `Studios.CityKey`、`Studios.Contact`、默认关闭的 `Studios.ShareContact` 和公开目录索引，必须在新版 Web 启动前执行。新投稿会自动填写城市键。旧库可先按 `City` 兼容查询，在预发布环境核对 [城市字典](../Web/Locales/cities.json) 后再补历史键。正式站邮件提醒默认关闭，变量见 [通知配置示例](ReviewMail.env.example)。

## Keycloak

在原有 realm 创建独立机密客户端，开启标准授权码流程和 S256 PKCE，关闭直接密码授权。配置 KEYCLOAK_ISSUER 为完整 HTTPS realm 地址，例如 `https://sso.example.org/realms/maker-community`，KEYCLOAK_CLIENT_ID 为新客户端 ID，KEYCLOAK_CLIENT_SECRET 由秘密存储提供。允许的回调为站点真实 HTTPS 源下的 /signin-oidc 和退出后的 /signout-callback-oidc。不要复用两个参考前端的公开客户端密钥配置。

分配 profile、email、roles 等客户端范围。确保用户能拿到签名 JWT。使用客户端管理员角色时，resource_access 下必须包含本客户端的 Admin 映射。登录主键是 iss 和 sub，切换签发域会形成新身份，需要明确迁移方案。无需向本应用提供 Keycloak 管理员口令。

### 站点管理员

通过本站登录验证的账号均可投稿。服务端检查签名、签发者、有效期、客户端和主体，无显式角色时只在本站赋予 User。已有账号和新账号都无需逐个配置 User。后台仍受 AdminOnly 策略保护，管理员的投稿须由其他管理员审核。

- 客户端角色映射默认将 admin、administrator 映射为 Admin，user、client 映射为 User，忽略大小写。可通过 `Oidc:RoleMapping` 在 Web 配置中增补或覆盖映射。允许的目标为 Admin、User、Ignore。其他客户端的角色不会继承。
- 如果共用一个 Realm，可使用 `KEYCLOAK_REALM_ADMIN_ROLE=station-review-admin` 和 `KEYCLOAK_REALM_USER_ROLE=station-member` 选择性映射两个专用 Realm 角色。两者默认留空。角色名需与令牌中的值完全一致。使用客户端角色时无需配置这两项。
- 管理员首次分配后重新登录，在 `/api/me` 核对角色并确认可以打开后台。同时用普通账号验证访问后台被拒绝。移除显式 User 角色不会禁止投稿。需要停用账号时须撤销登录和已有会话。

## 运行与验收

先核对 [运营清单](Operations.md) 中的通知、种子数据、备份及角色配置。旧站升级也要执行新版 Database.sql。

- 提供 STATION_HOST、TLS_PFX_PATH 和 TLS_PASSWORD。示例直接在 Kestrel 终止 HTTPS，只绑定宿主机回环 5443，证书需要匹配访问主机并允许容器非 root 用户读取。按实际网络拓扑配置 HTTPS 入口和精确回调地址。
- 以 `docker compose -f compose.azure.yaml config --quiet` 校验变量，使用 `docker compose -f compose.azure.yaml up -d --build` 启动，避免将展开了连接串的 Compose 输出写入日志。使用 Azure 应用托管时，将相同环境变量映射到容器并按实际入口配置受信代理、外部 scheme 和持久卷。
- 先用预发布账号验证 /profile、/api/me、发布、账号隔离、审核、注销和重新登录。确认本地用户 ID 不变、邮箱验证状态一致、无重复记录。检查备份策略、密钥保护和会话过期后再上线。集成测试脚本固定连接临时本机服务，不能证明真实云端网络或凭据有效。

参考 [Azure PostgreSQL TLS](https://learn.microsoft.com/en-us/azure/postgresql/security/security-tls-how-to-connect)、[Keycloak 管理指南](https://www.keycloak.org/docs/latest/server_admin/)、[OIDC 身份标识稳定性](https://openid.net/specs/openid-connect-core-1_0.html#ClaimStability)。
