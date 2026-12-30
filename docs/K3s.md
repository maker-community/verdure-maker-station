# K3s 单节点交付

应用使用外部 PostgreSQL 和 Keycloak。数据库迁移、角色和回调要求见 [Azure.md](Azure.md)。默认关闭示例注入。先核对备份、数据库连接余量和集群出口 IP 的访问规则。

## 构建和预演

在仓库根目录用 PowerShell 7.4+、.NET 11、Docker Linux 引擎及 Helm 执行。每次使用新标签。脚本复用 docker/Dockerfile 的运行阶段。

```powershell
$tag = 'linux-' + (Get-Date -Format yyyyMMddHHmmss)
./deploy/package.ps1 -Tag $tag
helm lint deploy/station
helm package deploy/station -d artifacts
Get-FileHash artifacts/station-0.2.0.tgz
scp "artifacts/station-$tag.tar" artifacts/station-0.2.0.tgz "${node}:/root/"
```

提前把 $node 设为目标 SSH 地址。在节点设置 tag 和 host 环境变量，分别填入上一步标签和正式域名。核对两份 SHA256 后再导入。单节点本地镜像不自动同步至新增节点。

```bash
cd /root
sha256sum "station-$tag.tar" station-0.2.0.tgz
k3s ctr -n k8s.io images import "station-$tag.tar"
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
helm template station station-0.2.0.tgz --set existingClaim=station-data --set image=verdure-maker-station:$tag --set host="$host" --set ingress=true | kubectl apply --dry-run=server -f -
```

## 生产存储

示例使用事先创建的 PVC `station-data`。通过 `existingClaim` 指定同命名空间的卷时，Chart 会跳过 PVC 创建。留空时将申请 3 GiB 的 local-path 卷。独立数据盘需检查挂载持久性，保证容器 UID/GID 1654 可以写入 `/data/images` 和 `/data/keys`。本地目录不一定实现硬配额，请监测磁盘并备份媒体及密钥。

## 安装条件

在独立命名空间 maker-station 创建 station-runtime Secret。镜像默认值为本地标签，安装时必须传入已构建并导入的镜像。使用受控凭据渠道写入 ConnectionStrings__station、Oidc__Authority、Oidc__ClientId、Oidc__ClientSecret。连接串使用 VerifyFull，初期建议 Maximum Pool Size=4，Minimum Pool Size=0。不要将连接串放进 Helm 参数或仓库。邮件默认关闭，启用前按 [通知示例](ReviewMail.env.example) 将 ReviewMail__Admin、From、Host、Port、Security、User、Password 等对应的双下划线配置放入 Secret，再设置 mailMode=Smtp。

```bash
helm upgrade --install station station-0.2.0.tgz -n maker-station --set existingClaim=station-data --set image=verdure-maker-station:$tag --set host="$host" --wait --timeout 3m
```

默认不创建 Ingress。验证 Pod 就绪、/data 可写、目录查询正常后，确认 NetworkPolicy 生效并且仅允许 kube-system 的 Traefik 转发到应用。应用信任转发头，禁止直接暴露 Pod。确认同命名空间的 TLS Secret、DNS、通配路由优先级及登录回调后，在同一命令追加 --set ingress=true --set tlsSecret=station-tls。核对 HTTPS 登录、退出、图片和审核。/health 仅表示进程可响应。回滚先检查迁移兼容性，再用 helm history 和 helm rollback。PVC 卸载时保留，local-path 仍需异机备份媒体和密钥。

## 配置管理

两个 Chart 只引用预先创建的 Secret。请把私有 values 文件放在项目外。不要通过 --set 传入凭据，也不要发布 Helm release 历史、Secret 导出或包含真实配置的渲染结果。修改 Secret 后需重启相应 Deployment，以刷新环境变量。使用已有登录服务时无需安装第二套 [Keycloak](Keycloak.md)。
