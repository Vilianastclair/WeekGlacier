# macOS 正式发布

从 macOS 发行源码和私有原生运行收取安装包。在维护机执行：

```powershell
& C:/WG/.venv-updates/Scripts/python.exe C:/WG/development/tooling/publisher/release.py publish --platform macos --source $Source --validation-run $PackageRun --upgrade-run $UpgradeRun --notes $Notes
```

`$Source` 指向与 DMG 构建提交相同的干净工作区；`$PackageRun` 提供 arm64 与 x64 的正常入口 DMG、原生启动和内置更新配置记录；`$UpgradeRun` 是同一产品源码的真实升级验收。首次安装下载对应架构的完整 DMG。紧邻上一正式版本的已安装应用优先下载 Sparkle 差量。下载页为 `https://cloud.viliana.cn/download/macos`，按架构提供长期稳定的 HTTPS 更新源。

升级回执必须对应这次安装包：Sparkle 在原位置安装新版并启动新进程，周历显示，日程、偏好和同一设备的云账号保留。新版须通过固定钥匙串服务访问受保护的账号接口，过程中不再要求授权。为验收机单独投递后继版本的步骤见[私有升级验收](macos-preview.md)。

签名工具用本机 Windows 用户的 DPAPI 保护 macOS 独立 Ed25519 密钥。只向 Mac 构建机提供已固定的公钥，两个架构、后续版本均沿用该公钥。保留原维护账户的受保护签名目录和 DPAPI 用户配置；不得在续版时新建或覆盖密钥。

双架构原生构建会分别读取上一个公开 macOS 版本的同架构 DMG，对照公开资产摘要，使用 Sparkle 2.10.1 的 BinaryDelta 格式 4 生成补丁。构建机实际应用补丁，并核对重建程序的原生资源签名、证书、架构和目标 CDHash。首发没有旧的 macOS 正式包时不生成差量。

发布命令保持不变。发布器核对候选、来源和差量回执，用本机的 Ed25519 密钥分别签署完整 DMG、较小的补丁与最终 appcast。各架构的完整包和适用补丁全部进入 GitHub 与 CNB 草稿，核验后再公开附件、切换官网。客户端的 `deltaFrom` 须与实际安装的构建号一致；旧版不匹配、应用文件有改动或补丁应用失败时，Sparkle 使用同一签名源内的完整 DMG。若补丁实测不比 DMG 小，发布器保留大小记录，仅提供完整包。已上传且身份一致的附件可以复用。每个架构的版本入口拒绝降级。发行记录保存在 `.release-jobs/macos-版本+构建号/release.json`。

## 0.22.17 的双架构差量已上线

[GitHub 正式发行](https://github.com/Vilianastclair/WeekGlass/releases/tag/v0.22.17)、[CNB 发行](https://cnb.cool/viliana-weekglass/downloads/-/releases/v0.22.17)与[官网](https://cloud.viliana.cn/download/macos)提供 0.22.17+66。产品提交为 `15184994b719c490e99b7dc0f3327c31df038d2f`。[原生构建](https://github.com/Vilianastclair/WeekGlass-macOS-validation/actions/runs/45987783084)从公开的构建 61 分别生成补丁，实际应用后核对了目标代码签名。

| 架构 | 61 升至 66 的补丁 | 完整 DMG |
| --- | ---: | ---: |
| Apple Silicon | 1,324,014 字节 | 52,300,771 字节 |
| Intel | 1,364,966 字节 | 54,204,305 字节 |

发布后，从两个公开更新源取回签名清单，再从它们指向的 CNB 地址下载补丁，均通过客户端固定公钥的验签。用同一公钥也验过对应完整 DMG。[Apple Silicon 界面验收](https://github.com/Vilianastclair/WeekGlass-macOS-validation/actions/runs/45990313319)从正式 66 升至私有 68，用完整 DMG 验证了自动弹出重启选择、暂缓、从设置重新打开、登录和日程保留。`C:/WG/development/.release-jobs/macos-0.22.17+66/release.json` 保存本次正式资产和渠道记录。

## 已发布的 61 可以直接接收差量

[原生生成记录](https://github.com/Vilianastclair/WeekGlass-macOS-validation/actions/runs/45826925403)把公开的 Apple Silicon 0.22.12+61 和普通签名的私有 0.22.13+62 制成补丁。[实机升级](https://github.com/Vilianastclair/WeekGlass-macOS-validation/actions/runs/45827949820)使用未修改的公开客户端。更新器只下载了 51,326 字节的补丁，返回 HTTP 200；52,279,521 字节的完整 DMG 没有被请求。这一对版本的传输量减少 99.90%。新进程从原路径启动，完整资源与代码签名验证通过，代码目录标识和目标一致。两条公开订阅保持构建 61；直接使用已经安装的 61，无需重新发行。

[传输与原生回执](evidence/macos-arm64-delta-61-to-62.json)保存了精确字节、进程、目标和重建标识。Intel 使用同一流水线，从它自己的旧 DMG 生成自己的补丁；这次私有 62 只有 Apple Silicon 包。差量适配范围与失败时的完整回退见 [Sparkle 官方文档](https://sparkle-project.org/documentation/delta-updates/)。

## 云服务适配

2026 年 11 月 26 日，独立 WeekGlass API 从原运行镜像 `weekglass-api:schedule-20261118` 切换为 `weekglass-api:schedule-20261118-macos1`。仅增加 macOS 设备类型及展示名称，没有数据库变更。两个公开 HTTPS 入口健康检查通过，运行容器中的请求契约接受 windows、android、macos。部署包保存在服务器 `/srv/weekglass/releases/macos-platform-20261126`，其中脚本和补丁的维护副本在 `infra/weekglass/macos-platform`。本次切换的恢复入口：

```powershell
ssh wuhan 'bash /srv/weekglass/releases/macos-platform-20261126/platform.sh rollback'
```

恢复命令只接受本次上线的镜像，使用原配置重建独立 API；保留正在使用的其他服务。
