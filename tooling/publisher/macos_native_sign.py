"""Sign the sealed Mach-O from one approved private WeekGlacier CI run on Windows."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import re
import struct
import subprocess
import tempfile
import time

from cryptography.hazmat.primitives.serialization import Encoding, pkcs7

import publisher_config as cfg

REPO = cfg.MACOS_VALIDATION_REPO
BRANCH = "ci/macos-validation"
WORKFLOW = ".github/workflows/macos-verification.yml"
APP = cfg.BUNDLE_ID
LEAF = "942a2793eb98f519a4d23e5626c96d2eed0fa03c"
DER = Path(__file__).with_name("macos_native_leaf.der")
COMPONENTS = Path(__file__).with_name("macos_native_components.json")
ROOT = Path(__file__).resolve().parents[3]
JOBS = ROOT / "development/.release-jobs/macos-native-signing"
FROZEN = ROOT / "release/macos-native-components/v1"
TOOLS = cfg.toolchain_dir()
GH = TOOLS / "github-cli/gh.exe"
RC = TOOLS / "rcodesign/0.29.0/apple-codesign-0.29.0-x86_64-pc-windows-msvc/rcodesign.exe"
KEYS = {p + "-" + a for p in ("xpc", "app", "app-a", "app-b") for a in ("arm64", "x64")}
NAMES = {"MachO", "Info.plist", "CodeResources", "Entitlements.plist", "Requirement.bin"}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def cmd(argv, cwd=None, binary=False):
    r = subprocess.run(list(map(str, argv)), cwd=cwd, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=180)
    if r.returncode:
        raise RuntimeError((r.stderr + r.stdout).decode("utf-8", "replace").strip()[:2300])
    return r.stdout if binary else r.stdout.decode("utf-8", "replace").strip()


def api(endpoint):
    return json.loads(cmd([GH, "api", f"repos/{REPO}/{endpoint}"]))


def git(source, field):
    return cmd(["git", "-C", source, *field])


def eligible(run, commit):
    return (run["repository"]["full_name"] == REPO and run["repository"]["private"] is True
            and run["head_repository"]["full_name"] == REPO and run["event"] == "push"
            and run["path"] == WORKFLOW and run["head_branch"] == BRANCH
            and run["head_sha"] == commit and run["run_attempt"] == 1
            and (run["status"] == "in_progress" or
                 (run["status"] == "completed" and run["conclusion"] == "success")))


def digest(path):
    with path.open("rb") as stream:
        return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()


def requirement(identifier):
    # Apple's csreq binary encoding: exprForm, opAnd(opIdent, opAnchorHash(slot 0)).
    be = lambda *v: struct.pack(">" + "I" * len(v), *v)
    data = lambda x: be(len(x)) + x + bytes(-len(x) % 4)
    expr = be(1, 6, 2) + data(identifier.encode()) + be(4, 0) + data(bytes.fromhex(LEAF))
    return be(0xfade0c00, 8 + len(expr)) + expr


def architectures(path):
    with path.open("rb") as f:
        h = f.read(128)
    types = {0x100000c: "arm64", 0x1000007: "x64"}
    if h[:4] == b"\xcf\xfa\xed\xfe":
        cpus = [struct.unpack_from("<I", h, 4)[0]]
    elif h[:4] in (b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf"):
        count = struct.unpack_from(">I", h, 4)[0]
        require(1 <= count <= 2, "Mach-O 架构数量不符")
        step = 20 if h[3] == 0xbe else 32
        cpus = [struct.unpack_from(">I", h, 8 + step * i)[0] for i in range(count)]
    else:
        raise ValueError("请求缺少 macOS 64 位 Mach-O 可执行文件")
    require(len(set(cpus)) == len(cpus) and all(c in types for c in cpus), "未知或重复的 Mach-O 架构")
    return [types[c] for c in cpus]


def validate_request(d, key, version, approved_entitlements, component):
    require({p.name for p in d.iterdir()} == NAMES and all(p.is_file() for p in d.iterdir()),
            "原生请求的五项输入不完整")
    require(key.startswith("app-"), "原生凭据组件已固定，只签主应用")
    ident = APP
    info = plistlib.loads((d / "Info.plist").read_bytes())
    ent = plistlib.loads((d / "Entitlements.plist").read_bytes())
    resources = plistlib.loads((d / "CodeResources").read_bytes())
    require(info["CFBundleIdentifier"] == ident and
            info["CFBundleExecutable"] == cfg.PRODUCT_NAME and info["CFBundlePackageType"] == "APPL", "原生产品身份与请求不匹配")
    require((d / "Requirement.bin").read_bytes() == requirement(ident), "designated requirement 与本机证书或标识不匹配")
    require(key.split("-")[-1] in architectures(d / "MachO"), "请求缺少指定 CPU 架构")
    require(isinstance(resources.get("files2"), dict), "原生资源封印不完整")
    require(f"{info['CFBundleShortVersionString']}+{info['CFBundleVersion']}" == version, "主应用版本或构建号不匹配")
    nested = resources["files2"].get(f"XPCServices/{cfg.MACOS_XPC_NAME}", {})
    require(isinstance(nested, dict) and isinstance(nested.get("cdhash"), bytes)
            and nested["cdhash"].hex() in component["cdhashes"], "外层封印未包含已固定的 XPC")
    require(plistlib.dumps(ent, sort_keys=True) == plistlib.dumps(approved_entitlements, sort_keys=True), "签名权限与项目配置不符")
    return ident


def verify_signed(d, path):
    rcargs = [RC, "-C", "/dev/null"]
    cmd([*rcargs, "verify", path.name], cwd=d)
    cdhashes = []
    for i, _ in enumerate(architectures(path)):
        def extract(kind):
            return cmd([*rcargs, "extract", "--universal-index", str(i), kind, path.name], cwd=d, binary=True)
        certs = pkcs7.load_der_pkcs7_certificates(extract("cms-raw"))
        require([c.public_bytes(Encoding.DER) for c in certs] == [DER.read_bytes()], "CMS 未使用项目固定叶证书")
        cd = extract("code-directory-raw")
        hashoff = struct.unpack_from(">I", cd, 16)[0]
        require(cd[36:38] == bytes([32, 2]), "主代码目录缺少 SHA256 签名")
        for slot, name in ((1, "Info.plist"), (3, "CodeResources")):
            require(cd[hashoff-32*slot:hashoff-32*(slot-1)] == hashlib.sha256((d / name).read_bytes()).digest(),
                    f"签名未封入 {name}")
        cdhashes.append(hashlib.sha256(cd).hexdigest()[:40])
    return cdhashes


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def restore_component(rec):
    """Restore the exact previously signed helper; never re-sign it."""
    slot = FROZEN / rec["key"]
    files = list(rec["signed_files"])
    if not slot.exists():
        slot.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="recover-", dir=slot.parent) as tmp:
            stage = Path(tmp)/"files"
            stage.mkdir()
            for name in files:
                cmd([GH, "release", "download", rec["tag"], "--repo", REPO, "--pattern", name, "--dir", stage])
                require(digest(stage/name) == rec["signed_files"][name], "固定组件传输摘要不符")
            write_json(stage/"receipt.json", rec)
            stage.rename(slot)
    require(json.loads((slot/"receipt.json").read_text(encoding="utf-8")) == rec and
            all(digest(slot/name) == rec["signed_files"][name] for name in files), "本机 XPC 资产与 Git 固定记录不同")
    return [slot/name for name in files]


def publish(tag, commit, files):
    # Create only in the fixed private repo. Its read-only Actions jobs can fetch a prerelease.
    def view():
        return json.loads(cmd([GH, "release", "view", tag, "--repo", REPO, "--json",
                               "tagName,targetCommitish,isPrerelease,isDraft,assets"]))
    try:
        rel = view()
    except RuntimeError as error:
        if "release not found" not in str(error).lower():
            raise
        cmd([GH, "release", "create", tag, "--repo", REPO, "--target", commit, "--prerelease",
             "--latest=false", "--title", f"{cfg.PRODUCT_NAME} 原生签名交接", "--notes", "仅供此私有构建运行取回已签组件。"])
        rel = view()
    require(rel["isPrerelease"] and not rel["isDraft"] and rel["targetCommitish"] == commit,
            "私有签名附件标签的来源不同")
    have = {a["name"]: a for a in rel["assets"]}
    for file in files:
        if file.name not in have:
            cmd([GH, "release", "upload", tag, file, "--repo", REPO])
    have = {a["name"]: a for a in view()["assets"]}
    for file in files:
        require(have[file.name]["digest"] == digest(file), "GitHub 返回的已签文件摘要不同")


def deliver(source, run_id, keys, successor=None, commit=None):
    commit = commit or git(source, ["rev-parse", "HEAD"])
    remote = api(f"actions/runs/{run_id}")
    require(eligible(remote, commit), "运行须来自指定私库、工作流、分支和本地选定的提交")
    require(cmd([RC, "--version"]) == "apple-codesign 0.29.0", "本机 rcodesign 版本不符")
    require(hashlib.sha1(DER.read_bytes()).hexdigest() == LEAF, "签名叶证书与固定指纹不同")
    pubspec = git(source, ["show", f"{commit}:apps/client/pubspec.yaml"])
    version = re.search(r"(?m)^version:\s*(\d+\.\d+\.\d+\+\d+)\s*$", pubspec).group(1)
    app_ent = git(source, ["show", f"{commit}:apps/client/macos/Runner/Release.entitlements"])
    app_ent = plistlib.loads(app_ent.replace("$(PRODUCT_BUNDLE_IDENTIFIER)", APP).encode())
    if any(k.startswith("app-b-") for k in keys):
        require(successor and re.fullmatch(r"\d+\.\d+\.\d+\+\d+", successor)
                and int(successor.split("+")[1]) > int(version.split("+")[1]), "需要明确指定构建号更高的私有后继版本")
    artifacts = api(f"actions/runs/{run_id}/artifacts?per_page=100")["artifacts"]
    run_dir = JOBS / str(run_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    tag = f"native-signed-{run_id}"
    components = json.loads(COMPONENTS.read_text(encoding="utf-8"))
    for key in keys:
        is_xpc = key.startswith("xpc-")
        arch = key.rsplit("-", 1)[1]
        component = components[arch]
        if is_xpc:
            require(run_id == component["run"] and commit == component["commit"],
                    "此 XPC 已固定；后续构建直接下载 " + component["tag"] + "/" + key + ".tar.gz")
            files = restore_component(component)
            publish(tag, commit, files)
            print(f"{key}: {tag}，已复用固定签名组件")
            continue
        artifact = next((a for a in artifacts if not a["expired"] and a["name"] == f"{cfg.PRODUCT_NAME} native request {key}"), None)
        require(artifact, f"此运行尚未提供 {cfg.PRODUCT_NAME} native request {key}")
        provenance = {"repo": REPO, "run": run_id, "commit": commit, "artifact": artifact["id"], "key": key}
        slot = run_dir / key
        receipt = slot / "receipt.json"
        if receipt.is_file():
            rec = json.loads(receipt.read_text(encoding="utf-8"))
            require(all(rec.get(k) == v for k,v in provenance.items()), "已有固定组件来自另一构建，请复用原签名归档")
        else:
            slot.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=slot.parent, prefix="seal-") as tmp:
                d = Path(tmp)
                cmd([GH, "run", "download", str(run_id), "--repo", REPO, "--name", artifact["name"], "--dir", d])
                ident = validate_request(d, key, successor if key.startswith("app-b-") else version, app_ent, component)
                # Relative arguments avoid rcodesign treating Windows drive-letter colons as scope delimiters.
                output = d / (key+".macho")
                cmd([RC, "-C", "/dev/null", "sign", "--timestamp-url", "none", "--digest", "sha256",
                     "--windows-store-name", "user", "--windows-store-sha1-fingerprint", LEAF,
                     "--binary-identifier", ident, "--code-requirements-file", "Requirement.bin",
                     "--code-resources-file", "CodeResources", "--info-plist-file", "Info.plist",
                     "--entitlements-xml-file", "Entitlements.plist", "MachO", output.name], cwd=d)
                hashes = verify_signed(d, output)
                saved = d / "saved"
                saved.mkdir()
                output.replace(saved / output.name)
                rec = dict(provenance, identifier=ident, signer=LEAF, cdhashes=hashes, tag=tag,
                           signed_files={p.name: digest(p) for p in saved.iterdir()})
                write_json(saved/"receipt.json", rec)
                saved.rename(slot)
        files = [slot / name for name in rec["signed_files"]]
        require(all(digest(f) == rec["signed_files"][f.name] for f in files), "本机已签文件与存证摘要不同")
        publish(tag, commit, files)
        print(f"{key}: {tag}，已验证并交付 {', '.join(f.name for f in files)}")


def wait_for_run(source, run_id, keys, successor, minutes):
    """Approve one exact local commit, run and finite set of artifacts before waiting."""
    commit = git(source, ["rev-parse", "HEAD"])
    pending = list(dict.fromkeys(keys))
    until = time.monotonic() + minutes * 60
    while pending:
        run = api(f"actions/runs/{run_id}")
        require(eligible(run, commit), "已指定的构建结束、重跑或更换了来源，签名已停止")
        latest = api(f"actions/runs/{run_id}/artifacts?per_page=100")["artifacts"]
        found = {a["name"] for a in latest if not a["expired"]}
        ready = [key for key in pending if f"{cfg.PRODUCT_NAME} native request {key}" in found]
        if ready:
            deliver(source, run_id, ready, successor, commit)
            pending = [k for k in pending if k not in ready]
        if pending:
            require(run["status"] != "completed" and time.monotonic() < until,
                    "等待签名输入结束：" + ", ".join(pending))
            time.sleep(15)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=f"为指定私有运行签发 {cfg.PRODUCT_NAME} 原生组件")
    parser.add_argument("--source", type=Path, help="所批准提交的本地源码工作区")
    parser.add_argument("--run", type=int)
    parser.add_argument("--key", choices=sorted(KEYS), action="append")
    parser.add_argument("--restore-components", action="store_true", help="按固定记录恢复两个架构的完整已签 XPC")
    parser.add_argument("--successor", help="仅用于后继升级验收，例如 0.22.13+62")
    parser.add_argument("--wait", type=int, choices=range(1, 121), metavar="MINUTES",
                        help="只等候指定运行和组件，最多 120 分钟")
    args = parser.parse_args()
    try:
        if args.restore_components:
            if any((args.source, args.run, args.key, args.successor, args.wait)):
                parser.error("恢复组件时无需指定签名运行")
            for rec in json.loads(COMPONENTS.read_text(encoding="utf-8")).values():
                files = restore_component(rec)
                print(f"{rec['key']}: {files[-1]}")
        elif not all((args.source, args.run, args.key)):
            parser.error("签名需要 --source、--run 和 --key")
        elif args.wait:
            wait_for_run(args.source, args.run, args.key, args.successor, args.wait)
        else:
            deliver(args.source, args.run, args.key, args.successor)
    except (ValueError, RuntimeError, OSError) as error:
        parser.exit(1, f"{error}\n")
