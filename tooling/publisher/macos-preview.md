# macOS 私有升级验收

在私有 macOS 验收运行上，从正式签名的旧版触发 Sparkle 更新。旧版继续使用内置 HTTPS 更新地址以及生产证书。生产 Nginx 的临时监听只对本次运行提供 Apple 芯片版更新源、全量安装包及可选差量补丁。

## 验收运行

1. 执行 `python3 macos_preview_bridge.py request "$RUNNER_TEMP/preview" "$GITHUB_RUN_ID"`。只上传 `preview/request.json`，保留凭据在运行机本地。
2. 经原生产网络完成旧版登录和数据准备。随后执行 `sudo -n python3 macos_preview_bridge.py run "$RUNNER_TEMP/preview"`，待 `preview/pid` 出现后，通过旧版正常入口检查更新。桥接期间同域的其他路径返回 404。
3. 更新下载后，向 `preview/pid` 中的进程发送 TERM。等待 PID 文件消失，用普通 HTTPS 访问官网；浏览器或 curl 接入的地址应为原生产地址而非回环。完成新版账号和数据检查。

步骤 2 可以预检更新源。全量安装包和差量补丁只由 Sparkle 请求，下载回执按资产分别保存 GET 状态与实际发送的响应体字节。临时凭据和更新源文件留在运行机，下载回执不含账号、接入凭据或访问路径。

## 发行维护

对一次正式候选的重启与账号验收，先运行 `release.py prepare --platform macos` 收取双架构候选。在与产品源码一致的专用验收工作区写入构建编号 `tooling/macos-release-ui/package-run` 并提交。私有验收运行发布接入请求后，维护机执行：

```powershell
$Python = 'C:/WG/.venv-updates/Scripts/python.exe'
& $Python C:/WG/development/tooling/publisher/macos_journey_delivery.py --source C:/WG/source/macos --fixture C:/WG/work/macos-release-ui-66 --journey $Run
```

`$Run` 是正在运行的私有界面验收编号。维护工具核对两个提交、构建记录和当前验收运行，直接从对应原生构建取回私有后继镜像，签发后仅向这次 Mac 验收投递。完成后执行下文的撤回命令。

单独验收差量传输时，使用私有运行的接入请求和已按该地址签发的更新源：

```powershell
$Python = 'C:\WG\.venv-updates\Scripts\python.exe'
$Preview = 'C:\WG\development\tooling\publisher\macos_preview.py'
$Enclosure = & $Python $Preview url $Request
& $Python $Preview start $Request $Feed $Dmg $Build
```

`$Request` 是本次运行的请求文件；`$Feed` 是按 `$Enclosure` 签发的更新源；`$Dmg` 是签发时使用的正式安装包。

验收差量时，用 `$Preview url $Request --delta` 生成差量 URL。签发时把旧构建号、补丁和该 URL 写入更新源；启动时在命令末尾加 `--delta $Patch`。全量安装包保留在同一更新源，供 Sparkle 回退使用。

通道在启动 25 分钟后自动撤回；新版完成下载后可提前撤回：

```powershell
$Preview = 'C:/WG/development/tooling/publisher/macos_preview.py'
& $Python $Preview stop $Run
```

撤回命令返回 JSON。分别查看 `delta` 与 `dmg` 的请求状态及响应体字节；空数组表示验收期间没有收到该资产的 GET 请求。
