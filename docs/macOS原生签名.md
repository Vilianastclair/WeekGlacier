# macOS 原生代码签名

维护机只为一个指定的 WeekGlacier 私有构建运行签名。Mac 先用系统工具封入应用资源与权限，维护机签回可执行文件，随后由原 Mac 回填并执行 Apple 的签名和身份检查。包内符号链接、POSIX 权限与资源由 Mac 保管。DMG 和 Sparkle 更新源使用发布器另存的 Ed25519 签名。

## 为本次私有构建签名

发行用户登录原 Windows 维护账户，使用已经配置的 GitHub CLI。先在批准的本地源码工作区定位待签的提交；私库运行必须是同一提交在 `ci/macos-validation` 的首次 push 运行，工作流为 `.github/workflows/macos-verification.yml`。

```powershell
$Source = 'C:/WG/source/macos'
$Run = 45790371273
$Signer = 'C:/WG/development/tooling/publisher/macos_native_sign.py'
$Py = 'C:/WG/.venv-updates/Scripts/python.exe'
& $Py $Signer --source $Source --run $Run --key app-a-arm64 --key app-a-x64 --key app-b-arm64 --successor '0.22.13+62' --wait 60
```

此例使用首轮运行的编号与版本。正式版本取自所选提交的 `apps/client/pubspec.yaml`，私有后继版本由 `--successor` 指定。换版时填入新运行和后继版本，仅生产正式包时省去后继的 key 与版本。XPC 已经固定，正常构建只签主应用。省略 `--wait` 可立即处理已备好的组件。等待只覆盖列出的运行、提交、产品和架构；完成、失败或超时后进程退出。中断后对同一输入重复命令可复用已签文件。

## 交接文件

每个输入取自固定私库 `Vilianastclair/WeekGlass-macOS-validation` 的 Actions artifact `WeekGlass native request <key>`。包含 `MachO`、`Info.plist`、`CodeResources`、`Entitlements.plist`、`Requirement.bin`。本机检查产品标识、可执行文件名、架构、权限和绑定到项目证书的 requirement；主应用另检查版本与嵌套 XPC 的 CDHash。逐架构核验签名后，将 `<key>.macho` 放入同一私库的预发布附件，标签为 `native-signed-<运行编号>`。工作流用只读权限下载，原位替换可执行文件，并在完整 bundle 上执行 `codesign --verify --strict --deep` 及固定身份 requirement 校验。

首轮签成的 XPC 保存在 `C:/WG/release/macos-native-components/v1/xpc-arm64` 与 `.../xpc-x64`，各自含可执行文件、完整 XPC 的 `.tar.gz` 以及 `receipt.json`。收据给出原提交、Actions artifact 编号、CDHash、私有附件标签和传输摘要。后续构建直接将归档解到 `WeekGlass.app/Contents/XPCServices`，再封印、签署主应用。下例在私有 macOS runner 中运行：

```bash
key=xpc-arm64 # Intel 使用 xpc-x64
gh release download native-signed-45790371273 -R Vilianastclair/WeekGlass-macOS-validation --pattern "$key.tar.gz" --dir "$RUNNER_TEMP"
mkdir -p "$app/Contents/XPCServices"
tar -xzf "$RUNNER_TEMP/$key.tar.gz" -C "$app/Contents/XPCServices"
codesign --verify --strict --deep -R '=identifier "com.viliana.weekglass.account" and certificate leaf = H"942A2793EB98F519A4D23E5626C96D2EED0FA03C"' "$app/Contents/XPCServices/WeekGlassAccount.xpc"
```

主应用的已签文件与收据保存在 `C:/WG/development/.release-jobs/macos-native-signing/<运行编号>`，用于当前运行的中断恢复。[固定资产记录](../tooling/publisher/macos_native_components.json)独立保存在 Git。维护机缺少 XPC 副本时，从私有附件取回原文件：

```powershell
& 'C:/WG/.venv-updates/Scripts/python.exe' 'C:/WG/development/tooling/publisher/macos_native_sign.py' --restore-components
```

首次签发代码保存在开发分支提交 `0bde720`。在[首轮原生运行](https://github.com/Vilianastclair/WeekGlass-macOS-validation/actions/runs/45790371273)中，两个架构均已从维护机收回固定 XPC 和 0.22.12+61 主程序，通过 Mac 上完整包的严格验签与身份检查；后继 0.22.13+62 的 arm64 主程序也已签发，并在同一运行中通过上述检查。

## 证书及工具恢复

公开证书为 [macos_native_leaf.der](../tooling/publisher/macos_native_leaf.der)，Apple requirement 使用的 SHA1 指纹为 `942A2793EB98F519A4D23E5626C96D2EED0FA03C`。签名本身使用 RSA 3072 和 SHA256。私钥位于 Windows 当前用户个人证书存储，通过 Microsoft Software Key Storage Provider 签名，导出策略为 None。证书有效至 2056 年 11 月 26 日。系统受信任根目录和构建机无需安装此证书。该身份由项目自签；互联网分发时，Gatekeeper 仍会按 Apple 签发身份及公证策略评估下载的程序。

保持现有 Windows 维护用户、用户配置、系统 CNG 密钥和证书存储。更换维护系统前应保留可启动的原系统及用户访问能力；单独复制公开 DER 无法恢复签名能力。若原系统签名能力失效，停止用这个身份发版，并单独设计旧客户端认可的密钥迁移。

工具为 [apple-codesign 0.29.0 官方发行](https://github.com/indygreg/apple-platform-rs/releases/tag/apple-codesign%2F0.29.0)的 Windows x64 ZIP，原始文件摘要 `54bb500e2da7a8de02fcae0f331d1cac6e6d7173b4281042ff9c528ba3159aaa`。重新安装只需从该发行下载 `apple-codesign-0.29.0-x86_64-pc-windows-msvc.zip`，校验后展开到 `C:/WeekGlassToolchain/rcodesign/0.29.0`，保留 ZIP 原顶层目录。运行入口为 [macos_native_sign.py](../tooling/publisher/macos_native_sign.py)。
