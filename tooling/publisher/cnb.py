"""Publish only the installer to the public WeekGlacier CNB mirror."""
from __future__ import annotations

from email.message import Message
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import publisher_config as cfg


REPO = cfg.CNB_REPO
API = "https://api.cnb.cool"
WEB = "https://cnb.cool"
CLOUD = cfg.PUBLIC_ORIGIN
CLI = cfg.toolchain_dir() / "cnb-cli/node_modules/@cnbcool/cnb-cli/bin/cnb.js"
ROOT = Path(__file__).resolve().parents[2]
LOGIN = f"node '{CLI.as_posix()}' login --host cnb.cool"
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
ATTACHMENT = re.compile(rf"/{re.escape(REPO)}/-/releases/download/v({VERSION})/([^/?#]+)")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


class CnbError(RuntimeError):
    pass


def cli_command():
    configured = cfg.env("WEEKGLACIER_CNB", "WEEKGLASS_CNB")
    path = Path(configured) if configured else CLI if CLI.is_file() else Path(
        shutil.which("cnb.exe" if os.name == "nt" else "cnb") or "cnb"
    )
    if not path.is_file():
        raise CnbError(f"未找到 CNB CLI。请安装官方 CLI 至 {CLI}，或设置 WEEKGLACIER_CNB。")
    if path.suffix.lower() == ".js":
        node = shutil.which("node")
        if not node:
            raise CnbError("CNB CLI 需要 Node.js，未在 PATH 找到 node。")
        return [node, str(path)]
    if path.suffix.lower() in (".cmd", ".bat"):
        raise CnbError("请把 WEEKGLACIER_CNB 指向官方 cnb.exe 或 npm 包内的 bin/cnb.js。")
    return [str(path)]


def run_cli(args, *, temp=None):
    env = {**os.environ, "CNB_API_ENDPOINT": API}
    if temp:
        # The official CLI saves binary API responses to its OS temp directory.
        env.update(TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp))
    try:
        # An unrelated Git remote must never select the CNB login host.
        return subprocess.run([*cli_command(), *args], cwd=Path(ROOT.anchor), env=env,
                              timeout=180 if temp else 35, stdin=subprocess.DEVNULL,
                              capture_output=True, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        raise CnbError("运行 CNB CLI 失败。") from None


def authenticate():
    result = run_cli(["status", "--host", "cnb.cool"])
    if result.returncode or "✅ 已登录。" not in result.stdout:
        raise CnbError(f"CNB CLI 未授权。运行 {LOGIN}，完成设备授权后重试。")


def api(module, action, *args, data=None, missing_ok=False, temp=None):
    cmd = [module, action, "--repo", REPO, "--verbose", *map(str, args)]
    if data is not None:
        cmd += ["--data", json.dumps(data, ensure_ascii=False, separators=(",", ":"))]
    result = run_cli(cmd, temp=temp)
    try:
        response = json.loads(result.stdout)
        status = response["status"]
        if not isinstance(status, int):
            raise TypeError
    except (ValueError, KeyError, TypeError):
        if "cnb login" in result.stderr or "未登录" in result.stderr:
            raise CnbError(f"CNB CLI 未授权。运行 {LOGIN}，完成设备授权后重试。") from None
        raise CnbError(f"CNB CLI 未返回有效响应：{action}（退出码 {result.returncode}）。") from None
    if missing_ok and status == 404:
        return None
    if status in (401, 403):
        raise CnbError(f"CNB 拒绝 {action}（HTTP {status}）。检查登录、仓库权限及 repo-release:rw。")
    if result.returncode or not 200 <= status < 300:
        raise CnbError(f"CNB 操作失败：{action}（HTTP {status}）。")
    return response.get("data")


def target(version, name):
    if not isinstance(version, str) or not re.fullmatch(VERSION, version):
        raise CnbError("CNB 发行版本格式不正确。")
    if name == cfg.windows_installer_name(version):
        endpoint = cfg.WINDOWS_DOWNLOAD_URI
    elif name == cfg.android_apk_name(version):
        endpoint = cfg.ANDROID_DOWNLOAD_URI
    elif name == cfg.ios_ipa_name(version):
        endpoint = "/download/ios-ipa"
    elif name in {cfg.macos_dmg_name(a, version) for a in ("arm64", "x64")}:
        endpoint = "/download/macos-" + name.split("-")[2]
    elif (match := re.fullmatch(rf"{re.escape(cfg.PRODUCT_NAME)}-macOS-(arm64|x64)-([1-9][0-9]*)-to-([1-9][0-9]*)\.delta",name)) and int(match[2])<int(match[3]):
        # This versioned CDN asset has no mutable desktop download button.
        url=f"{WEB}/{REPO}/-/releases/download/v{version}/{name}"
        return "v"+version,url,url
    else:
        raise CnbError("安装包名称与 CNB 发行版本或平台不符。")
    return "v" + version, f"{WEB}/{REPO}/-/releases/download/v{version}/{name}", CLOUD + endpoint


def ios_title(version):
    return f"{cfg.PRODUCT_NAME} {version} iOS 预览版，需自行签名"


def release_for(tag, *, prerelease=False):
    release = api("releases", "get-release-by-tag", "--tag", tag, missing_ok=True)
    if release is not None:
        check_release(release, tag, prerelease=prerelease)
    return release


def check_release(release, tag, *, prerelease=False):
    release_id = release.get("id") if isinstance(release, dict) else None
    if (not isinstance(release, dict) or release.get("tag_name") != tag
            or type(release_id) not in (int, str)
            or not re.fullmatch(r"[0-9A-Za-z_][0-9A-Za-z_-]*", str(release_id))
            or type(release.get("draft", False)) is not bool
            or release.get("prerelease", False) is not prerelease
            or (prerelease and release.get("name") != ios_title(tag[1:]))):
        raise CnbError(f"CNB 发行身份、标题或发布类型异常：{tag}。")
    return str(release_id)


def attachment(release, name, url):
    assets = release.get("assets") or []
    if not isinstance(assets, list) or any(not isinstance(asset, dict) for asset in assets):
        raise CnbError("CNB 附件列表格式异常。")
    matches = [asset for asset in assets if asset.get("name") == name]
    if len(matches) > 1:
        raise CnbError(f"CNB 存在重复附件名：{name}。")
    if not matches:
        return None
    asset = matches[0]
    for field in ("browser_download_url", "brower_download_url"):
        if asset.get(field) and asset[field] != url:
            raise CnbError("CNB 附件返回的公开下载地址与正式版本不符。")
    return asset


def tag_exists(tag):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"}
    try:
        result = subprocess.run(
            ["git", "ls-remote", "--tags", f"{WEB}/{REPO}.git", f"refs/tags/{tag}"],
            cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise CnbError("无法读取 CNB 标签。") from None
    if result.returncode:
        raise CnbError(f"无法读取 CNB 标签（Git 退出码 {result.returncode}）。")
    return bool(result.stdout.strip())


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def checked_url(url, hosts, *, cos=False):
    if not isinstance(url, str) or any(ord(char) <= 32 or char == "\\" for char in url):
        raise CnbError("CNB 附件地址格式不安全。")
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        object_store = cos and re.fullmatch(
            r"[a-z0-9-]+\.cos(?:\.[a-z0-9-]+)?\.myqcloud\.com", host
        )
        if (parsed.scheme == "https" and parsed.port in (None, 443)
                and not (parsed.username or parsed.password or "@" in parsed.netloc or parsed.fragment)
                and (host in hosts or object_store)):
            return parsed
    except ValueError:
        pass
    raise CnbError("CNB 附件地址指向未经验证的服务。")


class DownloadRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        checked_url(newurl, {"asset.cnb.cool", "cos.cnb.cool"}, cos=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, byte_range=None):
    checked_url(url, {"cnb.cool"})
    headers = {"Accept-Encoding": "identity", "User-Agent": cfg.USER_AGENT}
    if byte_range:
        headers["Range"] = f"bytes={byte_range[0]}-{byte_range[1]}"
    return build_opener(DownloadRedirect()).open(Request(url, headers=headers), timeout=60)


def check_filename(response, name):
    message = Message()
    message["Content-Disposition"] = response.headers.get("Content-Disposition", "")
    if (message.get_filename() != name or
            response.headers.get("Content-Encoding", "identity").lower() != "identity"):
        raise CnbError("CNB 下载返回的附件名或编码与安装包不符。")


def range_probe(url, name, expected_size=None, installer=None, *, missing_ok=False):
    lo = 65536 if expected_size is None or expected_size > 65552 else 1
    hi = min(lo + 15, expected_size - 1) if expected_size is not None else lo + 15
    try:
        with download(url, (lo, hi)) as response:
            check_filename(response, name)
            match = re.fullmatch(rf"bytes {lo}-{hi}/([0-9]+)", response.headers.get("Content-Range", ""))
            if (response.status != 206 or not match or int(match[1]) <= hi
                    or (expected_size is not None and int(match[1]) != expected_size)):
                raise CnbError("CNB 下载未通过非零位置 Range 206 检查。")
            size = int(match[1])
            body = response.read(hi - lo + 2)
            if len(body) != hi - lo + 1:
                raise CnbError("CNB 下载返回的 Range 字节数不符。")
    except HTTPError as error:
        if missing_ok and error.code == 404:
            return None
        raise CnbError(f"CNB Range 检查失败（HTTP {error.code}）。") from None
    except (OSError, HTTPException):
        raise CnbError("CNB Range 检查连接中断。") from None
    if installer:
        with installer.open("rb") as stream:
            stream.seek(lo)
            if stream.read(len(body)) != body:
                raise CnbError("CNB Range 返回的字节与本地安装包不符。")
    return size


def current_download(endpoint, extension, *, first_release=False):
    try:
        with build_opener(NoRedirect()).open(Request(endpoint, method="HEAD"), timeout=25):
            raise CnbError("官网下载没有返回 CNB 302 跳转。")
    except HTTPError as error:
        location = error.headers.get("Location", "")
        if first_release and error.code == 404:
            return None
        if error.code != 302:
            raise CnbError(f"官网下载检查失败（HTTP {error.code}）。") from None
    except (OSError, HTTPException):
        raise CnbError("官网下载检查连接中断。") from None
    parsed = checked_url(location, {"cnb.cool"})
    match = ATTACHMENT.fullmatch(parsed.path)
    if not match or parsed.query or not match[2].endswith(extension):
        raise CnbError("官网下载跳转目标与 CNB 平台安装包不符。")
    if target(match[1], match[2])[1] != location:
        raise CnbError("官网下载跳转没有使用稳定的 CNB 附件地址。")
    return {"url": location, "bytes": range_probe(location, match[2])}


def preflight(version, installer_name, *, resume=False, expected=None):
    tag, url, current = target(version, installer_name)
    authenticate()
    repo = api("repositories", "get-by-id")
    if (not isinstance(repo, dict) or repo.get("path", "").lower() != REPO
            or repo.get("visibility_level") != "Public" or repo.get("freeze")
            or repo.get("status", 0) != 0):
        raise CnbError("CNB 镜像仓库不是可发布的公开仓库。")
    if repo.get("access") not in ("Owner", "Master", "Developer"):
        raise CnbError("当前 CNB 账号没有镜像仓库的发行写权限。")
    preview = current == CLOUD + "/download/ios-ipa"
    release = release_for(tag, prerelease=preview)
    if not resume and (release or tag_exists(tag)):
        raise CnbError(f"CNB 标签 {tag} 已被占用，请核对当前发行记录。")
    asset = attachment(release, installer_name, url) if release else None
    if release and not release.get("draft") and not asset:
        raise CnbError(f"CNB 已公开 {tag}，其中没有当前平台的安装包。")
    existing = range_probe(
        url, installer_name, asset.get("size") if asset else None,
        missing_ok=not asset or release.get("draft", False),
    )
    if existing is not None and resume and asset and release.get("draft"):
        # On CNB, a draft's exact URL can be served before the release is listed.
        # Resume only for the job's authenticated attachment, with matching bytes.
        if not expected:
            raise CnbError("恢复可匿名读取的草稿附件需要本次作业已核验的安装包摘要。")
        if not verify_metadata(asset, expected):
            with download(url) as response:
                check_filename(response, installer_name)
                verify_stream(response, expected)
    elif existing is not None and (not resume or not asset):
        raise CnbError(f"CNB 已有可匿名访问的同名附件：{installer_name}。")
    return {
        "repo": REPO, "access": repo["access"], "url": url,
        "state": "draft" if release and release.get("draft") else "public" if release else "available",
        "bytes": existing, "current": current_download(current, ".ipa", first_release=True)
        if preview else current_download(current, Path(installer_name).suffix),
    }


def expected_artifact(installer, expected):
    size, digest = expected.get("bytes"), expected.get("digest")
    if (type(size) is not int or size < 2 or not isinstance(digest, str)
            or not DIGEST.fullmatch(digest) or installer.stat().st_size != size):
        raise CnbError("本地安装包大小或发行摘要与已验收产物不符。")
    return size


def verify_stream(stream, expected):
    total = 0
    digest = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        total += len(chunk)
        if total > expected["bytes"]:
            break
        digest.update(chunk)
    if total != expected["bytes"] or f"sha256:{digest.hexdigest()}" != expected["digest"]:
        raise CnbError("CNB 安装包的实际字节或 SHA256 与已验收产物不符。")


def verify_metadata(asset, expected):
    if type(asset.get("size")) is not int or asset["size"] != expected["bytes"]:
        raise CnbError("CNB 附件大小与已验收产物不符。")
    if asset.get("expired_at"):
        raise CnbError("CNB 安装包的保留期限不是永久。")
    algorithm = str(asset.get("hash_algo") or "").lower().replace("-", "")
    value = str(asset.get("hash_value") or "").lower()
    if algorithm != "sha256" or not re.fullmatch("[0-9a-f]{64}", value):
        return False
    if f"sha256:{value}" != expected["digest"]:
        raise CnbError("CNB 附件 SHA256 与已验收产物不符。")
    return True


def verify_public(url, installer, expected):
    range_probe(url, installer.name, expected["bytes"], installer)
    try:
        with download(url) as response:
            check_filename(response, installer.name)
            if response.status != 200:
                raise CnbError(f"CNB 完整下载未返回 HTTP 200（HTTP {response.status}）。")
            verify_stream(response, expected)
    except HTTPError as error:
        raise CnbError(f"CNB 完整下载失败（HTTP {error.code}）。") from None
    except (OSError, HTTPException):
        raise CnbError("CNB 完整下载连接中断。") from None


def verify_draft(tag, installer, expected):
    with tempfile.TemporaryDirectory(prefix="cnb-check-", dir=installer.parent) as directory:
        temp = Path(directory).resolve()
        data = api("releases", "get-releases-asset", "--tag", tag, "--filename", installer.name, temp=temp)
        if not isinstance(data, str):
            raise CnbError("CNB CLI 未返回草稿附件文件。")
        saved = Path(data).resolve()
        if saved != temp / "cnb-api" / installer.name or not saved.is_file():
            raise CnbError("CNB CLI 返回的草稿附件文件不在核验目录。")
        with saved.open("rb") as stream:
            verify_stream(stream, expected)


def confirm_args(url, release_id):
    parsed = checked_url(urljoin(API + "/", url), {"api.cnb.cool"})
    prefix = f"/{REPO}/-/releases/{release_id}/asset-upload-confirmation/"
    if not parsed.path.startswith(prefix):
        raise CnbError("CNB 附件确认地址与目标发行不符。")
    token, sep, path = parsed.path[len(prefix):].partition("/")
    if not sep or not token or not path or any(part in ("", ".", "..") for part in path.split("/")):
        raise CnbError("CNB 附件确认地址缺少必要字段。")
    return "--release-id", release_id, "--upload-token", token, "--asset-path", path, "--ttl", "0"


def upload_asset(release_id, installer, size):
    info = api("releases", "post-release-asset-upload-url", "--release-id", release_id,
               data={"asset_name": installer.name, "size": size, "ttl": 0, "overwrite": False})
    if not isinstance(info, dict) or not all(isinstance(info.get(key), str) and info[key]
                                            for key in ("upload_url", "verify_url")):
        raise CnbError("CNB 未返回完整的附件上传地址。")
    args = confirm_args(info["verify_url"], release_id)
    url = info["upload_url"]
    checked_url(url, {"asset.cnb.cool", "cos.cnb.cool"}, cos=True)
    with installer.open("rb") as stream:
        request = Request(url, data=stream, method="PUT",
                          headers={"Content-Type": "application/octet-stream", "Content-Length": str(size)})
        try:
            with build_opener(NoRedirect()).open(request, timeout=180) as response:
                if response.status != 200:
                    raise CnbError(f"CNB 附件上传失败（HTTP {response.status}）。")
        except HTTPError as error:
            raise CnbError(f"CNB 附件上传失败（HTTP {error.code}）。") from None
        except (OSError, HTTPException):
            raise CnbError("CNB 附件上传连接中断。") from None
    api("releases", "post-release-asset-upload-confirmation", *args)


def prepare(version, installer: Path, expected: dict, notes: Path):
    tag, url, endpoint = target(version, installer.name)
    preview = endpoint == CLOUD + "/download/ios-ipa"
    size = expected_artifact(installer, expected)
    authenticate()
    release = release_for(tag, prerelease=preview)
    if release is None:
        release = api(
            "releases", "post-release", "--body-file", notes.resolve(),
            data={"target_commitish": "main", "tag_name": tag, "draft": True,
                  "name": ios_title(version) if preview else f"{cfg.PRODUCT_NAME} {version}",
                  "prerelease": preview, "make_latest": "false"},
        )
        check_release(release, tag, prerelease=preview)
        if not release.get("draft"):
            raise CnbError("CNB 新建发行没有保持草稿状态。")
    release_id = check_release(release, tag, prerelease=preview)
    if preview and ((release.get("body") or "").strip().replace("\r\n", "\n") != notes.read_text(encoding="utf-8")
                    or any(a.get("name") != installer.name for a in release.get("assets") or [])):
        raise CnbError("CNB iOS 发行说明或附件与当前候选不符。")
    asset = attachment(release, installer.name, url)
    if asset is None:
        if not release.get("draft"):
            raise CnbError(f"CNB 已公开 {tag}，不向该发行添加新附件。")
        upload_asset(release_id, installer, size)
        release = release_for(tag, prerelease=preview)
        if not release or check_release(release, tag, prerelease=preview) != release_id:
            raise CnbError("CNB 上传后未读到原发行记录。")
        asset = attachment(release, installer.name, url)
    if not asset:
        raise CnbError("CNB 上传后未显示安装包附件。")
    if not verify_metadata(asset, expected):
        if release.get("draft"):
            verify_draft(tag, installer, expected)
        else:
            verify_public(url, installer, expected)
    return {"url": url, "id": release_id, "draft": release.get("draft", False), **expected}


def promote(version, installer: Path, expected: dict, *, draft_id=None):
    tag, url, endpoint = target(version, installer.name)
    preview = endpoint == CLOUD + "/download/ios-ipa"
    expected_artifact(installer, expected)
    authenticate()
    release = release_for(tag, prerelease=preview)
    if not release:
        raise CnbError("CNB 缺少待发布的发行草稿。")
    release_id = check_release(release, tag, prerelease=preview)
    if (draft_id is not None and draft_id != release_id) or (preview and len(release.get("assets") or []) != 1):
        raise CnbError("CNB 发行草稿或附件列表已变动。")
    asset = attachment(release, installer.name, url)
    if not asset:
        raise CnbError("CNB 待发布记录缺少安装包附件。")
    has_digest = verify_metadata(asset, expected)
    if release.get("draft"):
        if not has_digest:
            verify_draft(tag, installer, expected)
        api("releases", "patch-release", "--release-id", release_id,
            data={"draft": False, "prerelease": preview, "make_latest": "false" if preview else "true"})
        release = release_for(tag, prerelease=preview)
        if not release or check_release(release, tag, prerelease=preview) != release_id or release.get("draft"):
            raise CnbError("CNB 没有返回已经公开的原发行记录。")
        asset = attachment(release, installer.name, url)
        if not asset:
            raise CnbError("CNB 已公开发行缺少安装包附件。")
        verify_metadata(asset, expected)
    verify_public(url, installer, expected)
    return {"url": url, "id": release_id, "draft": False, **expected, "range206": True}


def publish(version, installer: Path, expected: dict, notes: Path):
    prepare(version, installer, expected, notes)
    return promote(version, installer, expected)
