"""Publish the personal-signing iPhone download without changing other channels.

The small deployment payload reuses website.py on the server (Python 3.6).
"""
import base64
import io
import json
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import website

try:
    import publisher_config as _cfg
except ImportError:
    _cfg = None

PRODUCT = _cfg.PRODUCT_NAME if _cfg else "WeekGlacier"
SITE = Path("/srv/weekglass-public")
HOME = SITE / "index.html"
PAGE = SITE / "ios-download.html"
SNIPPET = Path("/etc/nginx/weekglass-ios-downloads.inc")
ANCHOR = b"    location = / {"
INCLUDE = b"    include /etc/nginx/weekglass-ios-downloads.inc;\n"
MAC_BUTTON = '<a class="button" href="/download/macos">下载 macOS 版 <span aria-hidden="true">↓</span></a>'.encode()
BUTTON = '<a class="button" href="/download/ios">iPhone 预览版 <span aria-hidden="true">↓</span></a>'.encode()
PUBLIC_SITE = Path(__file__).resolve().parents[2] / "infra/weekglass/public-site"


def homepage(data):
    data = data.replace("官方云让 Windows、Android 和 macOS 共享日程。".encode(),
                        "在电脑和手机之间同步日程与教学周。".encode())
    if data.count(BUTTON) == 1:
        return data
    if b'href="/download/ios"' in data or data.count(MAC_BUTTON) != 1:
        raise ValueError("官网现有下载入口结构已变化")
    return data.replace(MAC_BUTTON, MAC_BUTTON + BUTTON)


def route(version, build):
    if not re.fullmatch(website.VERSION, version) or type(build) is not int or build < 1:
        raise ValueError("iOS 版本或构建号无效")
    target = website.CNB + "v{0}/{1}-iOS-{0}-arm64-unsigned.ipa".format(version, PRODUCT)
    snippet = ("# {0} iOS build {1}\n".format(PRODUCT, build)
               + "location = /download/ios { default_type text/html; charset utf-8; add_header Cache-Control no-cache always; alias /srv/weekglass-public/ios-download.html; }\n"
               + 'location = /download/ios-ipa {\n    add_header Cache-Control "no-cache, no-store" always;\n    return 302 "' + target + '";\n}\n')
    return target, snippet.encode("ascii")


def _check_page(path, expected, contains=False):
    with website._http(website.ORIGIN + path, "GET") as response:
        actual = response.read()
        if response.code != 200 or not (expected in actual if contains else actual == expected):
            raise website.WebsiteError("官网页面未生效：" + path)


def deploy(version, build, page):
    target, snippet = route(version, build)
    website._root()
    with website._locked():
        cfg, cfg_meta = website._read_config(website.VHOST)
        home, home_meta = HOME.read_bytes(), HOME.stat()
        new_home = homepage(home)
        if cfg.count(INCLUDE) == 1:
            new_cfg = cfg
        elif not cfg.count(INCLUDE) and cfg.count(ANCHOR) == 1:
            new_cfg = cfg.replace(ANCHOR, INCLUDE + ANCHOR)
        else:
            raise ValueError("官网首页路由结构已变化")
        saved = {website.VHOST: (cfg, cfg_meta), HOME: (home, home_meta)}
        for path, default_meta in ((SNIPPET, cfg_meta), (PAGE, home_meta)):
            saved[path] = (website._read_config(path) if path == SNIPPET and path.exists()
                           else (path.read_bytes(), path.stat()) if path.exists() else (None, default_meta))
        old = saved[SNIPPET][0]
        if old is not None:
            prev = re.match(rb"^# Week(?:Glacier|Glass) iOS build ([1-9][0-9]*)\n", old)
            if not prev or int(prev[1]) > build or (int(prev[1]) == build and old != snippet):
                raise ValueError("已有 iOS 发行版本更新或同一构建号内容不同")
        written = []
        def write(path, data):
            if saved[path][0] != data:
                website._replace(path, data, saved[path][1])
                written.append(path)
        try:
            write(PAGE, page)
            write(SNIPPET, snippet)
            write(website.VHOST, new_cfg)
            if SNIPPET in written or website.VHOST in written:
                website._nginx_test()
                website._nginx_reload()
            # Old workers can finish in-flight requests just after a reload.
            for attempt in range(6):
                try:
                    _check_page("/download/ios", page)
                    if website._public_redirect("/download/ios-ipa") != target:
                        raise website.WebsiteError("官网下载未切换到本次 iOS 包")
                    break
                except website.WebsiteError:
                    if attempt == 5:
                        raise
                    time.sleep(.4)
            write(HOME, new_home)
            _check_page("/", BUTTON, contains=True)
        except BaseException:
            for path in reversed(written):
                before, metadata = saved[path]
                if before is None:
                    path.unlink()
                else:
                    website._replace(path, before, metadata)
            if website.VHOST in written or SNIPPET in written:
                website._nginx_test()
                website._nginx_reload()
            raise
    return {"url": website.ORIGIN + "/download/ios", "download": website.ORIGIN + "/download/ios-ipa",
            "target": target, "version": version, "build": build}


def switch(version, build):
    route(version, build)
    args = (version, build, base64.b64encode((PUBLIC_SITE / "ios-download.html").read_bytes()).decode("ascii"))
    entry = ("import base64, json, ios_site\nv,b,p=json.loads(" + repr(json.dumps(args)) + ")\n"
             "print(json.dumps(ios_site.deploy(v,b,base64.b64decode(p))))\n")
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("__main__.py", entry)
        for module in (sys.modules[__name__], website):
            archive.write(module.__file__, module.__name__ + ".py")
    command = "set -eu; umask 077; t=$(mktemp /tmp/weekglacier-ios.XXXXXXXX); trap 'rm -f \"$t\"' EXIT; cat > \"$t\"; python3 \"$t\""
    proc = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o",
                           "ConnectTimeout=12", "wuhan", command], input=payload.getvalue(),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=100)
    if proc.returncode:
        raise website.WebsiteError("官网 iPhone 入口未切换：" + proc.stderr.decode("utf-8", "replace").strip())
    return json.loads(proc.stdout.decode("utf-8"))
