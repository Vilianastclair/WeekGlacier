"""Switch an official platform download to a verified, immutable CNB attachment.

This module also runs over SSH with the server's Python 3.6. Only the selected platform
redirect is edited; the rest of the active vhost is preserved byte for byte.
"""
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


try:
    import publisher_config as _cfg
except ImportError:
    _cfg = None


ORIGIN = _cfg.PUBLIC_ORIGIN if _cfg else "https://cloud.viliana.cn"
COMPAT = _cfg.COMPAT_ORIGIN if _cfg else "https://cloud.viliana.cn:8443"
WINDOWS = _cfg.WINDOWS_DOWNLOAD_URI if _cfg else "/download/windows"
ANDROID = _cfg.ANDROID_DOWNLOAD_URI if _cfg else "/download/WeekGlacier-Android-arm64.apk"
ANDROID_LEGACY = _cfg.LEGACY_ANDROID_DOWNLOAD_URI if _cfg else "/download/WeekGlass-Android-arm64.apk"
VHOST_FILE = "/etc/nginx/conf.d/weekglass-https.conf"
VHOST = Path(VHOST_FILE)
LOCK = Path("/etc/nginx/.weekglass-windows-download.lock")
CNB_REPO = _cfg.CNB_REPO if _cfg else "viliana-weekglacier/downloads"
CNB = "https://cnb.cool/" + CNB_REPO + "/-/releases/download/"
USER_AGENT = _cfg.USER_AGENT if _cfg else "WeekGlacier-Publisher"
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
WINDOWS_TARGET = re.compile(re.escape(CNB) + r"v(?P<v>" + VERSION + r")/WeekGlacier-Setup-(?P=v)-Windows-x64\.exe")
ANDROID_TARGET = re.compile(re.escape(CNB) + r"v(?P<v>" + VERSION + r")/WeekGlacier-Android-(?P=v)-arm64\.apk")
REDIRECTS = (301, 302, 303, 307, 308)


class WebsiteError(RuntimeError):
    pass


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _http(url, method, headers=None):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity",
                                    **(headers or {})}, method=method)
    try:
        return build_opener(_NoRedirect()).open(request, timeout=8)
    except HTTPError as response:
        return response
    except (URLError, OSError) as error:
        # Do not include temporary CNB CDN request URLs in the release log.
        raise WebsiteError("官网下载验证无法连接 " + urlsplit(url).hostname) from error


def _location_blocks(data, uri):
    return list(re.finditer(
        rb"^(?P<indent>[ \t]*)location[ \t]+=[ \t]+" + re.escape(uri.encode("ascii"))
        + rb"[ \t]*\{[ \t]*\r?$(?P<body>.*?)^(?P=indent)\}[ \t]*\r?$", data, re.M | re.S))


def _target_span(data, uri, family):
    blocks = _location_blocks(data, uri)
    if len(blocks) != 1:
        raise WebsiteError("官网配置缺少唯一的精确下载路径：" + uri)
    start = blocks[0].start("body")
    lines = list(re.finditer(rb"^[ \t]*return[ \t]+302(?:[ \t]+[^\r\n]*)?\r?$",
                            blocks[0].group("body"), re.M))
    if len(lines) != 1:
        raise WebsiteError("官网配置缺少唯一的 302 下载目标：" + uri)
    match = re.fullmatch(rb'[ \t]*return[ \t]+302[ \t]+"(?P<url>[ -!#-~]+)"[ \t]*;[ \t]*\r?',
                         lines[0].group())
    if not match:
        raise WebsiteError("官网配置的 302 目标格式不符：" + uri)
    target = match["url"].decode("ascii")
    if not family.fullmatch(target):
        raise WebsiteError("官网配置未使用对应平台的 CNB 正式附件：" + uri)
    offset = start + lines[0].start()
    return target, (offset + match.start("url"), offset + match.end("url"))


def _location_block(uri, target, indent=b"    ", newline=b"\n"):
    return (
        indent + b"location = " + uri.encode("ascii") + b" {" + newline
        + indent + b'    if ($request_method !~ "^(GET|HEAD)$") { return 405; }' + newline
        + indent + b'    add_header Cache-Control "no-cache, no-store" always;' + newline
        + indent + b'    return 302 "' + target.encode("ascii") + b'";' + newline
        + indent + b"}"
    )


def android_download_locations(cnb_url):
    """Render both canonical and legacy 302 Android download nginx location blocks."""
    if not isinstance(cnb_url, str) or not ANDROID_TARGET.fullmatch(cnb_url):
        raise WebsiteError("官网下载只接受本次版本的 CNB 正式附件")
    return (_location_block(ANDROID, cnb_url) + b"\n\n" + _location_block(ANDROID_LEGACY, cnb_url) + b"\n").decode("ascii")


def _config(data, key="windows_target"):
    windows, span = _target_span(data, WINDOWS, WINDOWS_TARGET)
    android, android_span = _target_span(data, ANDROID, ANDROID_TARGET)
    if _location_blocks(data, ANDROID_LEGACY):
        legacy_android, _ = _target_span(data, ANDROID_LEGACY, ANDROID_TARGET)
        if legacy_android != android:
            raise WebsiteError("官网配置新旧 Android 下载目标不一致")
    return {"vhost": VHOST_FILE, "windows_target": windows, "android_target": android}, (span if key == "windows_target" else android_span)


def _apply_switch(original, key, cnb_url):
    encoded = cnb_url.encode("ascii")
    if key == "windows_target":
        _, (start, end) = _target_span(original, WINDOWS, WINDOWS_TARGET)
        return original[:start] + encoded + original[end:]
    _, (a_start, a_end) = _target_span(original, ANDROID, ANDROID_TARGET)
    legacy_blocks = _location_blocks(original, ANDROID_LEGACY)
    if legacy_blocks:
        _, (l_start, l_end) = _target_span(original, ANDROID_LEGACY, ANDROID_TARGET)
        spans = sorted([(a_start, a_end), (l_start, l_end)], reverse=True)
        proposed = original
        for start, end in spans:
            proposed = proposed[:start] + encoded + proposed[end:]
        return proposed
    android_block = _location_blocks(original, ANDROID)[0]
    newline = b"\r\n" if b"\r\n" in original else b"\n"
    indent = android_block.group("indent")
    alias = newline + newline + _location_block(ANDROID_LEGACY, cnb_url, indent=indent, newline=newline)
    insert_at = android_block.end()
    updated = original[:insert_at] + alias + original[insert_at:]
    return updated[:a_start] + encoded + updated[a_end:]


def _public_redirect(uri, method="HEAD", headers=None):
    with _http(ORIGIN + uri, method, headers) as result:
        directives = {x.strip().lower() for x in result.headers.get("Cache-Control", "").split(",")}
        target = result.headers.get("Location")
        if result.code != 302 or not target or not {"no-cache", "no-store"} <= directives:
            raise WebsiteError("官网需返回带 no-cache 和 no-store 的 HTTP 302：" + uri)
        return target


def _public_routes(current, previous=None):
    for uri, key in ((WINDOWS, "windows_target"), (ANDROID, "android_target"), (ANDROID_LEGACY, "android_target")):
        for _ in range(10):
            actual = _public_redirect(uri)
            if actual == current[key]:
                break
            if actual != previous:
                raise WebsiteError("官网下载目标与在用配置不一致：" + uri)
            time.sleep(0.3)
        else:
            raise WebsiteError("官网下载仍返回切换前的目标：" + uri)


def _healthy():
    for origin in (ORIGIN, COMPAT):
        with _http(origin + "/healthz", "GET") as response:
            if response.code != 200:
                raise WebsiteError("WeekGlacier 健康检查未返回 HTTP 200：" + origin)


def _expected_range(expected):
    try:
        total, start, sample = (expected[name] for name in ("bytes", "range_start", "range_bytes"))
        if (type(total) is not int or type(start) is not int or start < 1
                or not re.fullmatch(r"(?:[0-9a-fA-F]{2}){1,256}", sample)):
            raise ValueError
        sample = bytes.fromhex(sample)
        if start + len(sample) > total:
            raise ValueError
        return total, start, sample
    except (KeyError, TypeError, ValueError):
        raise WebsiteError("官网验收需要安装包总字节数及非零位置的原始样本") from None


def _public_range(target, expected):
    total, start, sample = _expected_range(expected)
    end = start + len(sample) - 1
    headers = {"Range": "bytes={}-{}".format(start, end)}
    url = _public_redirect(ANDROID if ANDROID_TARGET.fullmatch(target) else WINDOWS, "GET", headers)
    if url != target:
        raise WebsiteError("官网续传请求未跳转至本次 CNB 正式附件")
    for _ in range(6):
        parts = urlsplit(url)
        host = parts.hostname or ""
        if (parts.scheme != "https" or not (host == "cnb.cool" or host.endswith(".cnb.cool"))
                or parts.username is not None or parts.port not in (None, 443)):
            raise WebsiteError("CNB 下载跳转到了非 CNB HTTPS 地址")
        with _http(url, "GET", headers) as result:
            if result.code in REDIRECTS and result.headers.get("Location"):
                url = urljoin(url, result.headers["Location"])
                continue
            if (result.code != 206
                    or result.headers.get("Content-Range") != "bytes {}-{}/{}".format(start, end, total)
                    or result.headers.get("Content-Encoding", "identity").lower() != "identity"
                    or result.read(len(sample) + 1) != sample):
                raise WebsiteError("官网下载的 HTTP 206 范围、总长度或字节与发行安装包不符")
            return {"range_status": 206, "range_start": start, "range_end": end, "bytes": total}
    raise WebsiteError("CNB 下载跳转次数超出验证上限")


def _root():
    if os.geteuid() != 0:
        raise WebsiteError("官网配置维护需要现有的 wuhan root SSH 登录")


def _control(*command):
    proc = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True, timeout=25)
    if proc.returncode:
        raise WebsiteError("官网维护命令失败：{}：{}".format(" ".join(command), proc.stderr.strip()))


def _nginx_test():
    _control("/usr/sbin/nginx", "-t")


def _nginx_reload():
    _control("/usr/bin/systemctl", "reload", "nginx")


def _read_config(path):
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != 0:
        raise WebsiteError("官网虚拟主机配置需为 root 所有的普通文件")
    return path.read_bytes(), metadata


def _replace(path, data, metadata):
    fd, name = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + ".", suffix=".next")
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchown(stream.fileno(), metadata.st_uid, metadata.st_gid)
            os.fchmod(stream.fileno(), stat.S_IMODE(metadata.st_mode))
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, str(path))
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def _locked():
    import fcntl

    fd = os.open(str(LOCK), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise WebsiteError("另一个操作正在切换官网 Windows 下载") from None
        yield
    finally:
        os.close(fd)


def _check():
    _root()
    _control("/usr/bin/systemctl", "is-active", "--quiet", "nginx")
    _nginx_test()
    snapshot = _config(_read_config(VHOST)[0])[0]
    _public_routes(snapshot)
    _healthy()
    return snapshot


def _inputs(version, cnb_url, expected, baseline):
    android_release = isinstance(cnb_url, str) and ANDROID_TARGET.fullmatch(cnb_url)
    family = ANDROID_TARGET if android_release else WINDOWS_TARGET
    match = family.fullmatch(cnb_url) if isinstance(cnb_url, str) else None
    if not match or match["v"] != version:
        raise WebsiteError("官网下载只接受本次版本的 CNB 正式附件")
    try:
        old = WINDOWS_TARGET.fullmatch(baseline["windows_target"])
        android = ANDROID_TARGET.fullmatch(baseline["android_target"])
        if baseline["vhost"] != VHOST_FILE or not old or not android:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise WebsiteError("官网切换缺少预检确认的两平台下载目标") from None
    if tuple(map(int, version.split("."))) < tuple(map(int, (android if android_release else old)["v"].split("."))):
        raise WebsiteError("官网下载版本低于预检版本")
    _expected_range(expected)


def _switch_locked(cnb_url, expected, baseline):
    original, metadata = _read_config(VHOST)
    android = ANDROID_TARGET.fullmatch(cnb_url)
    key, other = ("android_target", "windows_target") if android else ("windows_target", "android_target")
    current, _ = _config(original, key)
    if (current[key] not in (baseline[key], cnb_url)
            or current[other] != baseline[other]):
        raise WebsiteError("官网下载目标已变化，请核对预检基线后继续原发行")
    _public_routes(current)
    proposed = _apply_switch(original, key, cnb_url)
    if current[key] == cnb_url and proposed == original:
        evidence = _public_range(cnb_url, expected)
        _healthy()
        return {**current, **evidence, "changed": False}
    next_route = {**current, key: cnb_url}
    _replace(VHOST, proposed, metadata)
    reload_attempted = False
    try:
        _nginx_test()
        reload_attempted = True
        _nginx_reload()
        _public_routes(next_route, previous=current[key])
        evidence = _public_range(cnb_url, expected)
        _healthy()
    except Exception as failure:
        try:
            if _read_config(VHOST)[0] != proposed:
                raise WebsiteError("运行中配置被其他操作改写，已保留现场")
            _replace(VHOST, original, metadata)
            _nginx_test()
            if reload_attempted:
                _nginx_reload()
            _public_routes(current, previous=cnb_url)
            _healthy()
        except Exception as rollback:
            raise WebsiteError("官网切换失败且恢复未完成：{}；恢复故障：{}".format(failure, rollback)) from None
        raise WebsiteError("官网切换失败，已恢复原下载地址：{}".format(failure)) from None
    return {**next_route, **evidence, "changed": True}


def _server_switch(version, cnb_url, expected, baseline):
    _root()
    _inputs(version, cnb_url, expected, baseline)
    with _locked():
        return _switch_locked(cnb_url, expected, baseline)


def _ssh(action, arguments=None):
    command = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=12",
               "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
               "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no", "wuhan",
               "python3 - " + action]
    if arguments is not None:
        encoded = base64.b64encode(json.dumps(arguments).encode("utf-8")).decode("ascii")
        command[-1] += " " + shlex.quote(encoded)
    try:
        result = subprocess.run(command, input=Path(__file__).read_bytes(), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=470, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise WebsiteError("官网 SSH 操作中断；恢复连接后使用原发行记录继续：" + str(error)) from error
    if result.returncode:
        raise WebsiteError(result.stderr.decode("utf-8", errors="replace").strip()
                           or "官网 SSH 操作未完成")
    try:
        return json.loads(result.stdout.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise WebsiteError("官网 SSH 返回无效的发行状态") from None


def preflight():
    """Check the active vhost and both public redirect baselines without changing them."""
    return _ssh("preflight")


def switch(version, cnb_url, expected, baseline):
    """Compare and switch the Windows redirect and verify anonymous resumed bytes."""
    _inputs(version, cnb_url, expected, baseline)
    return _ssh("switch", [version, cnb_url, expected, baseline])


def _main():
    try:
        if len(sys.argv) == 2 and sys.argv[1] == "preflight":
            result = _check()
        elif len(sys.argv) == 3 and sys.argv[1] == "switch":
            result = _server_switch(*json.loads(base64.b64decode(sys.argv[2], validate=True).decode("utf-8")))
        else:
            raise WebsiteError("未知的官网下载维护请求")
        print(json.dumps(result))
    except (WebsiteError, ValueError, OSError, subprocess.SubprocessError) as error:
        # The server's locale may be an ASCII-only environment.
        sys.stderr.buffer.write((str(error) + "\n").encode("utf-8"))
        sys.exit(1)


if __name__ == "__main__":
    _main()
