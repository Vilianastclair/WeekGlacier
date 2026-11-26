# macOS 正式发布

从 macOS 发行源码和私有原生运行收取安装包。在维护机执行：

```powershell
& C:/WG/.venv-updates/Scripts/python.exe C:/WG/development/tooling/publisher/release.py publish --platform macos --source $Source --validation-run $PackageRun --upgrade-run $UpgradeRun --notes $Notes
```

`$Source` 指向与 DMG 构建提交相同的干净工作区；`$PackageRun` 提供 arm64 与 x64 的正常入口 DMG、原生启动和内置更新配置记录；`$UpgradeRun` 是同一产品源码的真实升级验收。应用内升级和首次下载安装均使用对应架构的 DMG。下载页为 `https://cloud.viliana.cn/download/macos`，按架构提供长期稳定的 HTTPS 更新源。

升级回执必须对应这次安装包：Sparkle 在原位置安装新版并启动新进程，周历显示，日程、偏好和同一设备的云账号保留。新版须通过固定钥匙串服务访问受保护的账号接口，过程中不再要求授权。为验收机单独投递后继版本的步骤见[私有升级验收](macos-preview.md)。

签名工具用本机 Windows 用户的 DPAPI 保护 macOS 独立 Ed25519 密钥。只向 Mac 构建机提供已固定的公钥，两个架构、后续版本均沿用该公钥。保留原维护账户的受保护签名目录和 DPAPI 用户配置；不得在续版时新建或覆盖密钥。

发布程序在本机为 DMG 与 appcast 签名，将两个 DMG 一并上传 GitHub 和 CNB 草稿，再公开附件并原子写入官网对应文件。已上传且身份一致的附件可以复用。每个架构的版本入口拒绝降级。发行记录保存在 `.release-jobs/macos-版本+构建号/release.json`。

## 云服务适配

2026 年 11 月 26 日，独立 WeekGlass API 从原运行镜像 `weekglass-api:schedule-20261118` 切换为 `weekglass-api:schedule-20261118-macos1`。仅增加 macOS 设备类型及展示名称，没有数据库变更。两个公开 HTTPS 入口健康检查通过，运行容器中的请求契约接受 windows、android、macos。部署包保存在服务器 `/srv/weekglass/releases/macos-platform-20261126`，其中脚本和补丁的维护副本在 `infra/weekglass/macos-platform`。本次切换的恢复入口：

```powershell
ssh wuhan 'bash /srv/weekglass/releases/macos-platform-20261126/platform.sh rollback'
```

恢复命令只接受本次上线的镜像，使用原配置重建独立 API；保留正在使用的其他服务。
