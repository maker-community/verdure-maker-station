# 绿荫创客驿站开发交接

**2026-12-29 · 本机开发版**　[项目首页](../README.md) · [全国账号与场地](National.md) · [审核与通知](Operations.md) · [生产部署](Azure.md)

当前可以在本机用不同账号测试查找工位、投稿、审核、收藏和下线。本机测试结果不代表生产环境验收。**如果要保留现有测试进度，请移动完整的 MakerStation 文件夹，保留隐藏文件和原 Docker 数据卷。**

## 这次换目录怎么做

适用于同一台电脑、同一个 Docker Desktop Linux 引擎。本次核对使用 `desktop-linux`，Compose 项目名固定为 `verdure-station`。以下命令在项目根目录的 PowerShell 中执行。

### 1. 在旧目录检查，再停止

先保存修改，退出正在编辑的表单。运行前两条完成只读检查。确认三卷和镜像都在后，准备移动时再执行最后一条。

```powershell
docker context show
./docker/resume.ps1 -CheckOnly
docker compose down
```

`down` 会移除本项目容器和网络，保留命名卷。**不要加 `-v`，也不要清理 Docker 卷。** Keycloak 使用相对路径挂载 [realm.json](../docker/realm.json)，先停容器再移动可以解除旧路径挂载。只关闭 IDE 不会停止容器。

### 2. 移动整个目录

关闭占用项目的 IDE 和终端，将整个文件夹移到目标位置。新目录可以改名。直接在新目录打开 [MakerStation.slnx](../MakerStation.slnx)，无需原掌机工程、上级 Git 仓库或两个 MCP 源码目录。若计划独立使用 Git，在新目录核对 [忽略规则](../.gitignore) 后再建仓。

| 位置 | 内容和处理方式 |
| --- | --- |
| `.env` | 上次初始化的业务库、身份库、OIDC 客户端及本机账号凭据。必须保留原件，切勿重新生成或提交 |
| `artifacts/national/` | `accounts.csv` 含 36 个模拟账号的明文测试密码。`subjects.json` 记录身份对应关系，`Overview.md` 与 `report.json` 是上次核对结果 |
| `artifacts/backups/` | 本机私有备份，包含数据库、密钥或用户数据。搬迁前快照见下文 |
| `Web/data/` | 早期直接启动 Web 时的本地图片，保留。当前容器使用独立媒体卷 |
| `artifacts/verdure-maker-station-source.zip` | 仅源码、文档和脚本。可在空环境独立构建，不能单独恢复此次测试环境 |
| `bin/`、`obj/`、发布输出、日志、参考仓库 | 已在原工作区的 `.local/archive/MakerStation-20261229-225658/` 单独归档。新目录运行无需携带 |

### 3. 在新目录恢复运行

```powershell
./docker/resume.ps1 -CheckOnly
./docker/resume.ps1
docker compose ps
```

[resume.ps1](../docker/resume.ps1) 仅复用本地镜像、原配置和现有命名卷。预检只核对配置、卷名和镜像是否存在，不能确认密码有效或卷里数据完整。服务刚启动时等 [Keycloak 元数据](http://localhost:18180/realms/verdure-station/.well-known/openid-configuration) 可访问，再登录。

- 打开 [首页](http://localhost:5186/)、[健康检查](http://localhost:5186/health) 和 [城市接口](http://localhost:5186/api/cities)。`5189` 是同一站点的另一入口，回调使用 `localhost`。
- 运行 `python -X utf8 tests/smoke.py http://localhost:5186/`，确认首页、资源、API 和匿名权限。登录 `demo_zj` 查看[个人中心](http://localhost:5186/profile)，另开隐私窗口用 `maker` 查看[审核队列](http://localhost:5186/admin)。同一浏览器只换端口会共享登录态。
- **修改源码后**再用 `./docker/start.ps1` 发布并构建新 Web 镜像。`resume.ps1` 不编译代码。只有首次搭建全新环境才按 [README](../README.md) 初始化。已有全国数据无需再次导入。

若缺少 `.env`，先找回原文件。卷缺失时先用 `docker context ls` 和 `docker volume ls` 确认引擎、项目名和卷名，不要初始化同名空卷。若 Docker Desktop 提示新路径不可挂载，检查新盘共享权限及 `docker/realm.json`。若只有镜像缺失，先确认原配置和三卷齐全，再运行 `./docker/start.ps1`。若只出现少量演示场地，先停下核对当前连接，不要重复灌数。

## 背景与产品边界

项目源于出差时需要焊接掌机主板、手边缺少风枪和烙铁的实际问题。希望创客在杭州、上海等城市能找到允许临时使用的工作台，提前核对设备、位置、费用和联系方式。场地主可以分享闲置工位，社区管理员负责审核。品牌为绿荫创客驿站（Verdure Maker Station），作者绿荫阿广（Verdure Hiro）。

第一阶段以场地发现和人工审核为主。用户在站外与场地确认可用时段及费用。当前没有在线预约、支付、场地资质核验、实时库存、导航或距离排序。全国示例均为虚构数据，请勿据此到访或邀约。

设计参考 [Verdure MCP](https://github.com/maker-community/verdure-mcp) 的 Keycloak 角色处理和[小智 MCP](https://github.com/maker-community/verdure-mcp-for-xiaozhi) 的用户同步。页脚链接到[小智 MCP 转接平台](https://hub.verdure-hiro.cn/)。项目保留 .NET 技术栈，主要目标是让弱网用户也能快速打开目录。

## 现有功能和实现入口

| 业务 | 当前规则 | 修改入口 |
| --- | --- | --- |
| 发现空间 | 城市、区域、关键词、设备类别、价格、分页。真实场地优先，其次按通过时间及编号倒序。最后一个公开场地下线后，该城市退出筛选 | [Home](../Web/Components/Home.razor) · [Studios](../Web/Application/Studios.cs) |
| 设备分类 | 设备保存在 `Studios.Tools`，分类按关键词匹配。例如焊接匹配“焊”“热风”和 solder。当前没有独立标签关联表 | [查询规则](../Web/Application/Studios.cs) · [设备翻译](../Web/Locales/catalog.en-US.json) |
| 多语言与外观 | 城市用稳定 ASCII 键，按语言选择中文、英文或拼音。未收录城市保留原文。顶部可切换中英文和明暗主题 | [城市字典](../Web/Locales/cities.json) · [语言资源](../Web/Locales/) · [样式](../Web/wwwroot/app.css) · [标志](../Web/wwwroot/brand/mark.svg) |
| 个人中心和收藏 | `/profile` 查看本人资料和申请，`/saved` 查看收藏。登录后收藏按本地用户隔离，匿名收藏不自动合并 | [Accounts](../Web/Application/Accounts.cs) · [Shortlist](../Web/Application/Shortlist.cs) |
| 投稿 | `/publish` 使用登录身份确定所有者。联系方式选填，默认仅本人和审核员可见。明确勾选共享且审核通过后，登录用户可在详情查看 | [发布表单](../Web/Components/Publish.razor) · [运营手册](Operations.md) |
| 图片 | 客户端处理最大 20 MiB 原图，最长边 1920。服务端单节上限 6 MiB，重新解码为 WebP 原图和最长边 640 的缩略图。非公开图片有访问控制 | [上传控件](../Web/wwwroot/upload.js) · [服务端处理](../Web/Media/Covers.cs) |
| 运营 | `/admin` 优先显示最早待审项，`/admin/users` 按账号查场地。禁止自审，版本校验防止重复审批。通知只提醒管理员，发布人在站内查看结果 | [审核](../Web/Application/Moderation.cs) · [发信](../Web/Infrastructure/ReviewMailer.cs) |

**状态流转**　提交进入 `pending`。审核通过后为 `published`，退回为 `returned`，撤回或下线为 `offline`。退回和下线后可用原编号重提。已上线内容需要先下线再修改。申请、审核事件和通知任务在事务中写入，处理历史保留操作人和原因。完整操作见[测试手册](National.md)。

## 技术结构

- [.NET 11 SDK](../global.json) 基线为 11.0.100。`Web` 把 ASP.NET Core、Blazor Static SSR 页面、API 和静态资源打进同一个容器。[Verdure.UI](../Verdure.UI/) 提供复用组件，[AppHost](../AppHost/) 是可选的 Aspire 编排入口。续用本机数据时选 Compose。
- [Web/Program.cs](../Web/Program.cs) 注册了 MudBlazor 和交互服务。[App.razor](../Web/Components/App.razor) 没有全局加载 Blazor 运行脚本，发布页按需加载图片模块，个人中心和审核页按需加载时间模块。普通交互走链接、服务端表单与防伪令牌。新增依赖客户端事件的组件前先验证渲染方式和首屏体积。
- [本机 Compose](../compose.yaml) 启动 `web`、PostGIS 17 的 `db`、Keycloak 26.7.0 的 `identity` 和独立 PostgreSQL 17 的 `authdb`。业务结构在 [Database.sql](../Web/Infrastructure/Database.sql)，接口见 [StationEndpoints](../Web/Endpoints/StationEndpoints.cs)。
- [OIDC](../Web/Infrastructure/Identity.cs) 使用授权码和 PKCE。本机 realm 为 `verdure-station`、client 为 `station`。回调时按签发方和 `sub` 同步业务用户，保留本地 UUID。业务用户表不保存 Keycloak 密码。`/api/me` 可核对登录结果，匿名返回 401。
- [身份映射](../Web/Infrastructure/StationRoles.cs) 对通过本站登录验证且未映射角色的用户默认赋予本站 `User`。登录即可投稿，只有显式映射的 `Admin` 可审核。共享 realm 角色需要显式配置。角色变更后重新登录同步，本地票据有效期 15 分钟，尚无后台实时注销。

## 数据基线与备份

以下为本机搬迁前的只读统计，后续手工测试会改变数量。全国批次在原有 9 个场地基础上追加 539 个，覆盖 34 个地区。全新空业务库只自动创建 6 个演示场地。

| 场地总数 | 已上线 | 待审 | 需修改 | 已下线 | 城市键 | 业务账号 | 收藏 | 审核事件 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 548 | 471 | 35 | 17 | 25 | 127 | 39 | 540 | 1,353 |

本地登录库有 38 个启用账号和 1 个停用历史账号。`maker` 是本机管理员，`member` 是基础普通用户，密码分别见 `.env` 中的 `STATION_PASSWORD` 和 `MEMBER_PASSWORD`。另有 36 个可登录的模拟账号与已停用的 `demo_archive`。

**当前目录之外的持久数据**保存在 Docker 引擎中。单独移动文件夹不会复制这些卷。换电脑或重装 Docker 时，需要恢复原配置和数据，不能直接按同机步骤启动。

| Docker 卷 | 本机快照文件 | 保存内容 |
| --- | --- | --- |
| `verdure-station_pg` | `db.dump` | 场地、用户映射、会话、收藏和审核记录 |
| `verdure-station_authpg` | `authdb.dump` | Keycloak 账号、角色、客户端和 realm |
| `verdure-station_media` | `media.tar.gz` | `/data/images`、`/data/keys` 和 `/data/mail`，分别为图片、数据保护密钥和邮件预览 |

本次快照保存在 `artifacts/backups/<snapshot>/`。两个数据库已用 `pg_restore -l` 检查目录，媒体归档已检查三个子目录，`SHA256SUMS.txt` 记录了校验值。快照在运行中依次生成，未做跨卷一致性保证或整套恢复演练。之后若继续投稿，请另做最新备份。`.env` 需另外妥善保管。跨机器恢复应先用隔离的新卷和匹配版本验证，避免覆盖原库或把本机账号带入生产。

## 测试与下一步

本次在另一个中文目录解压源码包，未复制原项目的 `.env`、本机数据或构建缓存。使用本机 .NET 11.0.100 SDK 和 NuGet 缓存完成 Release 构建及 linux-x64 自包含发布。构建有 1 条 `ASPIRE010` 警告，可选的 AppHost 未启用 Aspire CLI bundle，部分 Aspire 功能受限。Compose 启动路径不依赖它。

已在新路径用原配置验证 Compose 解析，并确认缺少 `.env` 时初始化脚本会识别原数据卷、停止生成新凭据。本次没有停掉开发站，实际迁移后的挂载、登录和数据核对需在移动后完成。IDE 可能自动生成 `bin/` 和 `obj/`，这两个目录已从 Git 与源码包排除。

| 范围 | 交接时的证据 |
| --- | --- |
| 匿名首页 | `tests/smoke.py` 通过。HTML、CSS 和站标合计 16,687 字节，测试上限 32,000 字节。示例 WebP 合计 172,658 字节，图片另计。体积随数据变化 |
| 多语言和图片 | `tests/localization.py --resources` 核对 195 对界面词条、127 个城市和 47 个设备词条。`node --test tests/upload.mjs` 的两项测试通过 |
| 登录、隔离与审核 | 既有[登录回归记录](AuthenticationTests.md)与[运营回归记录](OperationsTests.md)覆盖真实本机 Keycloak 回调、角色撤销、并发审批和五年历史模拟。1,000 个用户及 50,000 个场地只存在于隔离测试中 |
| 全量测试 | [README 测试命令](../README.md#测试)区分临时栈与持久开发栈。在本机执行 `tests/localization.py` 或 `tools/national/verify.py` 会刷新相关账号登录时间 |

1. 换目录后先验证现有数据和登录，再用 `demo_new` 投稿、`maker` 退回和通过、第三个账号检查联系方式和收藏。建议新数据带测试标识，保持原有模拟记录。
2. 本机邮件使用 Pickup。外部部署按[空配置模板](ReviewMail.env.example)配置独立发件与收件地址。
3. 部署前按 [Azure 清单](Azure.md) 设置域名、HTTPS、数据库和 Keycloak 客户端，按需选择 [外部 Compose](../compose.azure.yaml) 或 [K3s](K3s.md)。关闭生产示例注入。
4. 使用预发布环境验证双人审核、备份恢复、邮件投递、监控及上传限制。
