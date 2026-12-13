"""Install WeekGlacier's two signed Mac feeds and download links. Server Python 3.6."""
import base64
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
from urllib.request import urlopen

try:
    import publisher_config as _cfg
except ImportError:
    _cfg = None

SITE = Path("/srv/weekglass-public")
VHOST = Path("/etc/nginx/conf.d/weekglass-https.conf")
SNIPPET = Path("/etc/nginx/weekglass-macos-downloads.inc")
HOME = SITE / "index.html"
ORIGIN = _cfg.PUBLIC_ORIGIN if _cfg else "https://cloud.viliana.cn"
CNB_REPO = _cfg.CNB_REPO if _cfg else "viliana-weekglass/downloads"
UPDATES_PREFIX = _cfg.MACOS_UPDATES_PREFIX if _cfg else "/updates/weekglacier/macos"
PRODUCT = _cfg.PRODUCT_NAME if _cfg else "WeekGlacier"
MARK_ASSET = _cfg.MARK_ASSET_PATH if _cfg else "/assets/weekglacier-mark.png"
ARCHES = ("arm64", "x64")
NS = "{http://www.andymatuschak.org/xml-namespaces/sparkle}"
INCLUDE = b"    include /etc/nginx/weekglass-macos-downloads.inc;\n"
BUTTON = '<a class="button" href="/download/macos">下载 macOS 版 <span aria-hidden="true">↓</span></a>'
PAGE = """<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>下载 {product} macOS 版</title>
<link rel="icon" href="{mark}" type="image/png">
<link rel="stylesheet" href="/assets/weekglass.css?v=20261126-icp">
<script defer src="/assets/download.js"></script>
</head><body>
<header class="shell top"><a class="brand" href="/"><img src="{mark}" width="34" height="34" alt="">{product}</a></header>
<main class="shell page">
  <h1>下载 macOS 版</h1>
  <p>在苹果菜单的「关于本机」查看芯片或处理器。</p>
  <nav class="hero-actions" aria-label="选择安装包"><a class="button" href="/download/macos-arm64">下载 Apple 芯片版</a><a class="button" href="/download/macos-x64">下载 Intel 版</a></nav>
  <details><summary>如何安装？</summary><p>打开 DMG，把 {product} 拖入「应用程序」。此版本未经 Apple 公证。如果首次打开时系统提示无法验证开发者，可按<a href="https://support.apple.com/zh-cn/102445">Apple 的说明</a>单独允许 {product}。</p></details>
</main>
</body></html>""".format(product=PRODUCT, mark=MARK_ASSET)


def target(version, arch):
    return "https://cnb.cool/{0}/-/releases/download/v{1}/{2}-macOS-{3}-{1}.dmg".format(CNB_REPO, version, PRODUCT, arch)


def delta_target(version,arch,previous,build):
    return target(version,arch).rsplit("/",1)[0] + "/{0}-macOS-{1}-{2}-to-{3}.delta".format(PRODUCT,arch,previous,build)


def files(version, build, feeds, vhost, homepage):
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version) or type(build) is not int or build < 1 or set(feeds) != set(ARCHES):
        raise ValueError("macOS 版本或架构不正确")
    if INCLUDE not in vhost:
        anchor = b"    location = / {"
        if vhost.count(anchor) != 1: raise ValueError("官网首页路由结构已变化")
        vhost = vhost.replace(anchor, INCLUDE + anchor)
    elif vhost.count(INCLUDE) != 1:
        raise ValueError("macOS 路由重复")
    # Only insert at the live download group; preserve the rest of the page.
    html = homepage.decode("utf-8")
    if BUTTON not in html:
        pattern = r'(<div class="hero-actions">(?:(?!</div>).)*?href="/download/Week(?:Glacier|Glass)-Android-arm64.apk"(?:(?!</div>).)*?</a>)(</div>)'
        html, n = re.subn(pattern, lambda m:m[1]+BUTTON+m[2], html, flags=re.S)
        if n != 1: raise ValueError("官网现有下载按钮结构已变化")
    html = html.replace("Windows 和 Android", "Windows、Android 和 macOS").replace("日程或彩色、黑白 PDF", "日程文件或黑白周表 PDF")
    result = {HOME: html.encode("utf-8"), VHOST: vhost, SITE/"macos-download.html": PAGE.encode("utf-8")}
    snippet = "location = /download/macos { default_type text/html; charset utf-8; alias /srv/weekglass-public/macos-download.html; }\n"
    for arch in ARCHES:
        path = SITE / ("macos-" + arch + ".xml")
        data = base64.b64decode(feeds[arch], validate=True)
        root = ET.fromstring(data)
        row = root.find("./channel/item")
        if (row is None or row.find("enclosure") is None or row.findtext(NS + "version") != str(build)
                or row.findtext(NS + "shortVersionString") != version
                or row.find("enclosure").get("url") != target(version, arch)
                or not row.find("enclosure").get(NS + "edSignature") or b"<!-- sparkle-signatures:" not in data):
            raise ValueError("macOS 更新源与候选包不一致")
        groups = row.findall(NS+"deltas")
        if groups:
            if len(groups)!=1 or len(groups[0])!=1 or groups[0][0].tag!="enclosure":
                raise ValueError("此频道只接受紧邻公开版本的一个差量")
            enc=groups[0][0]; source=enc.get(NS+"deltaFrom","")
            if (not re.fullmatch(r"[1-9][0-9]*",source) or int(source)>=build
                or enc.get("url")!=delta_target(version,arch,source,build)
                or not re.fullmatch(r"[A-Za-z0-9+/]{86}==",enc.get(NS+"edSignature",""))
                or not re.fullmatch(r"[1-9][0-9]*",enc.get("length",""))
                or int(enc.get("length"))>=int(row.find("enclosure").get("length"))):
                raise ValueError("macOS 差量来源、网址、签名或大小不正确")
        result[path] = data
        snippet += ('location = /download/macos-' + arch + ' {\n    if ($request_method !~ "^(GET|HEAD)$") { return 405; }\n    add_header Cache-Control "no-cache, no-store" always;\n    return 302 "' + target(version,arch) + '";\n}\n')
        snippet += ('location = ' + UPDATES_PREFIX + '/' + arch + '/appcast.xml {\n    default_type application/rss+xml;\n    add_header Cache-Control "no-cache" always;\n    alias ' + str(path) + ';\n}\n')
    result[SNIPPET] = snippet.encode("ascii")
    return result


def install(path, data, attrs):
    fd, temp = tempfile.mkstemp(dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            os.fchown(f.fileno(), attrs[0], attrs[1]); os.fchmod(f.fileno(), attrs[2])
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(temp, str(path))
    finally:
        if os.path.exists(temp): os.unlink(temp)


def deploy(version, build, feeds):
    import fcntl
    import grp
    lock = os.open("/etc/nginx/.weekglass-windows-download.lock", os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        subprocess.run(["docker","exec","weekglass-api-1","python","-c","from weekglass_server.protocol import SPEC; assert 'macos' in SPEC['components']['schemas']['DeviceInput']['properties']['platform']['enum']"], check=True)
        all_files = files(version, build, feeds, VHOST.read_bytes(), HOME.read_bytes())
        before, changed = {}, []
        for path in all_files:
            if path.is_symlink(): raise ValueError("意外的符号链接：" + str(path))
            prev = path.read_bytes() if path.exists() else None
            attr = path.stat() if prev is not None else None
            before[path] = (prev, (attr.st_uid, attr.st_gid, stat.S_IMODE(attr.st_mode)) if attr else (0, grp.getgrnam("nginx").gr_gid, 0o640))
            if path.suffix == ".xml" and prev is not None:
                row = ET.fromstring(prev).find("./channel/item")
                prior = int(row.findtext(NS + "version"))
                if prior >= build and prev != all_files[path]: raise ValueError("同一或更高构建已上线")
        try:
            for path in [p for p in all_files if p not in (HOME, VHOST)] + [VHOST, HOME]:
                if all_files[path] != before[path][0]:
                    install(path, all_files[path], before[path][1]); changed.append(path)
            if SNIPPET in changed or VHOST in changed:
                subprocess.run(["nginx", "-t"],check=True); subprocess.run(["systemctl","reload","nginx"],check=True)
            # A reload is asynchronous; allow only its brief activation delay.
            from time import sleep
            for i in range(12):
                try:
                    for a in ARCHES:
                        with urlopen(ORIGIN+UPDATES_PREFIX+"/"+a+"/appcast.xml",timeout=8) as r:
                            if r.read(8192)!=all_files[SITE/("macos-"+a+".xml")]: raise ValueError("线上更新源内容不同")
                    with urlopen(ORIGIN+"/download/macos",timeout=8) as r:
                        if r.read(8192)!=all_files[SITE/"macos-download.html"]: raise ValueError("下载入口内容不同")
                    from http.client import HTTPSConnection
                    for a in ARCHES:
                        c=HTTPSConnection("cloud.viliana.cn",timeout=8)
                        try:
                            c.request("HEAD","/download/macos-"+a); r=c.getresponse()
                            if r.status != 302 or r.getheader("Location") != target(version,a):
                                raise ValueError("官网 DMG 跳转目标不同")
                        finally: c.close()
                    break
                except (OSError,ValueError):
                    if i == 11: raise
                    sleep(.3)
        except Exception:
            for path in reversed(changed):
                data, attr = before[path]
                if data is None: path.unlink()
                else: install(path, data, attr)
            if SNIPPET in changed or VHOST in changed:
                subprocess.run(["nginx","-t"],check=True); subprocess.run(["systemctl","reload","nginx"],check=True)
            raise
        return {"version":version,"build":build,"url":ORIGIN+"/download/macos","feeds":[ORIGIN+UPDATES_PREFIX+"/"+a+"/appcast.xml" for a in ARCHES]}
    finally:
        os.close(lock)


def switch(version, build, raw_feeds):
    payload = json.dumps([version,build,{a:base64.b64encode(d).decode("ascii") for a,d in raw_feeds.items()}])
    arg = base64.b64encode(payload.encode("ascii")).decode("ascii")
    proc = subprocess.run(["ssh","-o","BatchMode=yes","-o","ConnectTimeout=12","-o","StrictHostKeyChecking=yes","wuhan","python3 - "+shlex.quote(arg)],input=Path(__file__).read_bytes(),stdout=subprocess.PIPE,timeout=180,check=True)
    return json.loads(proc.stdout)


if __name__ == "__main__":
    print(json.dumps(deploy(*json.loads(base64.b64decode(sys.argv[1],validate=True).decode("ascii")))))
