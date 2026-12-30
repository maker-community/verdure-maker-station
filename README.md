# 绿荫创客驿站 · Verdure Maker Station

一个可以自行部署的创客空间目录。想在杭州找一张带显微镜的焊接工位，或者在上海找能做原型的 3D 打印工作室？按城市、设备和时价筛选，查看场地并收藏。场地负责人可以提交工位信息，由社区管理员审核后公开。

**[在线体验](https://station.verdure-hiro.cn/) · [本地启动](#快速开始) · [运营手册](docs/Operations.md) · [Helm 部署](docs/K3s.md) · [MIT](LICENSE)**

![创客工位示意图](Web/wwwroot/studios/bench-1600.webp)

> 标有“示例”的场地及其配图用于演示。实际到访前请与场地方确认费用和开放时间。当前版本不提供在线预约或支付。

## 功能

- **发现空间**　支持中文、英文和拼音搜索城市，按设备类别及价格浏览。公开页面由 Blazor Static SSR 渲染。
- **收藏与联系**　游客收藏保存在浏览器 Cookie 中，最多 60 条。登录后使用账号收藏，两者独立。场地主动开启分享后，登录用户才能查看联系方式。
- **发布与审核**　登录即可投稿。支持封面压缩、退回修改、重新提交、撤回及下线。管理员不能审核自己的场地。
- **社区运营**　审核队列按提交时间排序，记录处理历史，并可通过 SMTP 通知管理员。界面支持中英文、明暗主题和浏览器本地时间。

## 快速开始

准备 Docker Engine 或 Docker Desktop（Linux 容器）、Docker Compose v2 和 PowerShell 7。以下命令在项目根目录执行。首次构建需要访问容器镜像仓库和 NuGet。

```powershell
./docker/init.ps1
docker compose up -d --build
docker compose ps
```

等待 [Keycloak 就绪](http://localhost:18180/realms/verdure-station/.well-known/openid-configuration) 后访问 [本地首页](http://localhost:5189/) 或 [备用入口](http://localhost:5186/)。请使用 localhost，登录回调按该主机名注册。空开发库首次启动会创建杭州、上海、深圳的 6 条示例。

| 本机账号 | 用途 | 随机密码所在的 .env 变量 |
| --- | --- | --- |
| `member` | 提交场地、查看进度 | `MEMBER_PASSWORD` |
| `maker` | 审核他人提交的申请 | `STATION_PASSWORD` |

可以先用 member 在 [发布页](http://localhost:5189/publish) 提交一条申请，退出后换 maker 登录 [审核后台](http://localhost:5189/admin)。审核通过后回首页检查结果。本机通知使用 Pickup，只在容器内生成邮件预览。

已安装 [.NET 11 SDK](global.json) 的开发者也可使用 `./docker/start.ps1` 在宿主机发布并构建 Linux x64 镜像。停止服务使用 `docker compose down`，保留数据卷。已有环境请先阅读[迁移与备份](docs/Handoff.md)，保留原有 .env、媒体和数据库。更改 .env 不会重置已导入账号的密码。

## 项目结构

| 目录 | 内容 |
| --- | --- |
| [Web](Web/) | ASP.NET Core、Blazor 页面、HTTP 接口、EF Core 和 PostgreSQL |
| [Verdure.UI](Verdure.UI/) | 可复用的 Razor 组件 |
| [AppHost](AppHost/) | 可选的 .NET Aspire 编排入口 |
| [docker](docker/) | 开发环境、Keycloak Realm 模板和镜像构建 |
| [deploy](deploy/) | Linux 镜像打包脚本、驿站和 Keycloak 两个 Helm Chart |
| [tests](tests/) | 隔离集成测试、只读检查、语言资源及前端测试 |

页面直接调用服务端业务逻辑。公开接口包括 [城市列表](http://localhost:5189/api/cities) 和 [场地列表](http://localhost:5189/api/studios)。登录接口 `/api/me` 只返回当前账号。业务身份按 OIDC 签发方与主体标识关联，审核权限须显式映射 Admin。

## 部署

本机 Compose 包含演示账号和 HTTP 回调，仅用于开发。生产环境使用独立数据库、HTTPS 和独立的 Keycloak 机密客户端。先在预发布库验证 [SQL 迁移](Web/Infrastructure/Database.sql)。

- [使用外部 PostgreSQL 和 Keycloak](docs/Azure.md) · [Compose 模板](compose.azure.yaml)
- [K3s 与 Helm](docs/K3s.md) · [驿站 Chart](deploy/station/) · [可选的 Keycloak 迁移](docs/Keycloak.md)
- [投稿、审核和通知](docs/Operations.md) · [可选的全国模拟数据](docs/National.md)

不要将真实连接串、SMTP 授权码、OIDC 密钥、证书私钥或用户数据写入仓库。两个 Chart 引用外部 Secret，私有配置请放在仓库和 Chart 目录之外。

## 测试

```powershell
dotnet build MakerStation.slnx
python -X utf8 tests/localization.py --resources
node --test tests/local-time.mjs tests/upload.mjs
helm lint deploy/station
helm lint deploy/keycloak
```

本机站点启动后可执行以下检查。集成测试复用最新构建的 Web 镜像，自建随机命名的隔离 Compose 项目，使用 15289、15286 和 19280 端口，结束后删除该测试项目的卷。

```powershell
python -X utf8 tests/smoke.py http://localhost:5189/
python -X utf8 tests/integration.py
```

## 参与贡献

欢迎通过 Issue 提交问题或建议。提交 PR 时请说明复现步骤、改动范围和验证结果。界面文本同步维护[中英文资源](Web/Locales/)，城市键保持稳定。请将日志和截图中的个人信息、凭据及认证票据移除。

使用 `python -X utf8 tools/package.py` 生成 `artifacts/verdure-maker-station-source.zip`。分享前请核对[打包清单](tools/package.py)及包内文件，勿直接压缩开发目录。

## 许可证

本项目代码与文档采用 [MIT License](LICENSE)。第三方依赖和容器镜像遵循其各自的许可证。仓库内场地示意图为 AI 生成，用户上传内容不包含在源码包中。
