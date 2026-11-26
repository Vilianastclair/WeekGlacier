# macOS 私有升级验收

在私有 macOS 验收运行上，从正式签名的旧版触发 Sparkle 更新。旧版继续使用内置 HTTPS 更新地址以及生产证书。生产 Nginx 的临时监听只对本次运行提供 Apple 芯片版更新源和对应安装包。

## 验收运行

1. 执行 `python3 macos_preview_bridge.py request "$RUNNER_TEMP/preview" "$GITHUB_RUN_ID"`。只上传 `preview/request.json`，保留凭据在运行机本地。
2. 经原生产网络完成旧版登录和数据准备。随后执行 `sudo -n python3 macos_preview_bridge.py run "$RUNNER_TEMP/preview"`，待 `preview/pid` 出现后，通过旧版正常入口检查更新。桥接期间同域的其他路径返回 404。
3. 更新下载后，向 `preview/pid` 中的进程发送 TERM。等待 PID 文件消失，用普通 HTTPS 访问官网；浏览器或 curl 接入的地址应为原生产地址而非回环。完成新版账号和数据检查。

步骤 2 的日志和产物只保存版本等验收结果。临时凭据和更新源文件留在运行机。

## 发行维护

用私有验收运行的请求生成附件 URL，并在维护机上把这个 URL 写入正式 Ed25519 签发的预览更新源。

```powershell
$Python = 'C:\WG\.venv-updates\Scripts\python.exe'
$Preview = 'C:\WG\development\tooling\publisher\macos_preview.py'
$Enclosure = & $Python $Preview url $Request
& $Python $Preview start $Request $Feed $Dmg $Build
```

`$Request` 是本次运行的请求文件；`$Feed` 是按 `$Enclosure` 签发的更新源；`$Dmg` 是签发时使用的正式安装包。通道在启动 25 分钟后自动撤回；新版完成下载后可提前撤回：

```powershell
$Run = (Get-Content -Raw -LiteralPath $Request | ConvertFrom-Json).run
& $Python $Preview stop $Run
```
