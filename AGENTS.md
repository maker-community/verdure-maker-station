# 绿荫创客驿站开发说明

从[开发交接](docs/Handoff.md)了解产品背景、目录与本机现状。[README](README.md)提供构建命令。[运营手册](docs/Operations.md)记录业务规则。项目根目录以 `MakerStation.slnx` 和 `compose.yaml` 为准，路径应相对于项目或脚本解析。

- 本机 `verdure-station` 是持续使用的开发环境。请保留 `.env`、`artifacts/national/`、两套 PostgreSQL 数据和媒体。换目录先运行 `./docker/resume.ps1 -CheckOnly`。回归测试使用 `tests/integration.py` 自建的隔离环境，避免在持久栈清库、重复导入或更换账号。
- 默认采用 .NET 11 Blazor Static SSR。公共页面保持轻量，上传脚本按需加载。新增界面文案同时更新中英文，城市键保持稳定。业务权限在服务端验证，身份和本地用户按签发方及主体关联。
- 按改动范围执行 `dotnet build MakerStation.slnx`、`python -X utf8 tests/localization.py --resources`、`node --test tests/upload.mjs`。对运行中的本机站点可用 `python -X utf8 tests/smoke.py http://localhost:5186/` 只读核对。测试镜像需要反映最新改动。
- 生产配置与本机环境分开。文档、日志和源码包中不要写入密码、认证票据或真实 SMTP 凭据。本机通知使用 Pickup。更新架构、部署步骤或验收结果时同步修改对应文档，并区分本机模拟与真实上线情况。
