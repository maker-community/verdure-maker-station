# Keycloak 单节点升级

生产域名、数据库用户和密码通过部署端传入。使用独立命名空间 verdure-auth。镜像来源为 [Keycloak 官方发行版](https://www.keycloak.org/downloads)，Chart 固定 26.8.4 及其镜像摘要。对照 [官方升级指南](https://www.keycloak.org/docs/latest/upgrading/index.html) 核对数据库迁移、扩展、主题和会话兼容性。

## 切换前

1. 使用与数据库服务端主版本相同的 pg_dump 生成受保护的自定义格式备份。备份包含身份凭据和签名密钥，禁止提交。保留旧库和原容器。
2. 使用独立角色还原到演练库。核对 realm、user_entity、client、credential 数量。对照原站点验证 issuer 和公开签名密钥。禁止在生产域名下暴露演练库。
3. 在命名空间中准备 kc-tls 和外部 Secret。演练使用 kc-stage，正式使用 kc-db。各自提供 KC_DB_URL、KC_DB_USERNAME、KC_DB_PASSWORD。数据库连接启用完整证书校验。已有用户库不需要引导管理员凭据。
4. 单副本本地缓存，禁止扩容。数据库连接池上限 8。只允许 Traefik 进入 8080，9000 端口仅用于健康检查。证书副本到期前同步更新。

## 演练和切换

在集群节点配置 KUBECONFIG，设置 host 为原有认证域名。确保没有其他客户端直连旧容器地址。先使用演练库启动，核查 readiness、数据库版本升级及每个 Realm 的发现文档。

```bash
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
helm upgrade --install keycloak verdure-keycloak-0.1.0.tgz -n verdure-auth --set host="$host" --set secret=kc-stage --wait --timeout 6m
```

进入维护窗口后停止演练和旧实例，确认源库没有继续写入，再重新备份并还原至空的正式目标库。禁止在演练库上叠加导入。使用正式 Secret 启动，借助 curl --resolve 校验证书、发现文档、密钥和登录重定向，再更新 DNS。保留旧入口的 HTTPS 转发直到缓存过期。核查所有接入应用及用户登录。

## 回退

开放新站写入前，停止新实例，恢复原代理并恢复旧版本服务。开放写入后先冻结写入、备份新库并核对差异，避免丢失变更。Helm 回滚不会回滚数据库，不可用旧镜像直接连已升级的库。
