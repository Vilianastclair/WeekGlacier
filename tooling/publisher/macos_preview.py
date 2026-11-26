"""Open and retire one private WeekGlass macOS update lane."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
from time import sleep
from xml.etree import ElementTree as ET

from macos_preview_bridge import APPCAST, HOST, enclosure, parse_request, route

VHOST = Path("/etc/nginx/conf.d/weekglass-https.conf")
ANCHOR = b"    location = / {"
LOCK = "/etc/nginx/.weekglass-windows-download.lock"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=12", "wuhan"]
TTL = 1500
NS = "{http://www.andymatuschak.org/xml-namespaces/sparkle}"


def staging(run):
    if not re.fullmatch(r"[1-9][0-9]{0,19}", run):
        raise ValueError("验收运行编号无效")
    return Path("/run/weekglass-mac-preview-" + run)


def feed_for(proof):
    return "https://" + HOST + enclosure(proof)


def check_payload(root, proof, build):
    archive = root / "WeekGlass.dmg"
    payload = (root / "appcast.xml").read_bytes()
    items = ET.fromstring(payload).findall("./channel/item")
    if len(items) != 1:
        raise ValueError("预览更新源须包含一个版本")
    item = items[0]
    pkg = item.find("enclosure")
    if (item.findtext(NS + "version") != str(build) or pkg is None
            or pkg.get("url") != feed_for(proof) or pkg.get("length") != str(archive.stat().st_size)
            or not re.fullmatch(r"[A-Za-z0-9+/]{86}==", pkg.get(NS + "edSignature", ""))
            or not re.search(rb"<!-- sparkle-signatures:\nedSignature: [A-Za-z0-9+/]{86}==\nlength: [0-9]+\n-->\n$", payload)):
        raise ValueError("预览更新源、包长、签名字段或构建号不一致")
    return payload


def config(root, proof):
    prefix = route(proof)
    attachment = enclosure(proof)
    sock = root / "tls" / "origin.sock"
    return """listen unix:{sock} ssl;
set $weekglass_mac_preview_key "$server_addr:$uri";
if ($weekglass_mac_preview_key = "unix:{sock}:{appcast}") {{
    rewrite ^ {prefix}/appcast last;
}}
if ($weekglass_mac_preview_key = "unix:{sock}:{attachment}") {{
    rewrite ^ {prefix}/archive last;
}}
if ($server_addr = "unix:{sock}") {{ return 404; }}
location = {prefix}/appcast {{
    internal;
    if ($request_method !~ "^(GET|HEAD)$") {{ return 405; }}
    autoindex off;
    access_log off;
    default_type application/rss+xml;
    add_header Cache-Control "private, no-store" always;
    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Content-Type-Options nosniff always;
    alias {root}/appcast.xml;
}}
location = {prefix}/archive {{
    internal;
    if ($request_method !~ "^(GET|HEAD)$") {{ return 405; }}
    autoindex off;
    access_log off;
    default_type application/octet-stream;
    add_header Cache-Control "private, no-store" always;
    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Content-Type-Options nosniff always;
    alias {root}/WeekGlass.dmg;
}}
location = {prefix} {{
    if ($request_method != GET) {{ return 404; }}
    access_log off;
    add_header Cache-Control "private, no-store" always;
    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Content-Type-Options nosniff always;
    proxy_pass http://unix:{root}/edge.sock;
    proxy_http_version 1.1;
    proxy_set_header Host {host};
    proxy_set_header Connection Upgrade;
    proxy_set_header Upgrade weekglass-preview;
    proxy_set_header Authorization $http_authorization;
    proxy_request_buffering off;
    proxy_read_timeout 120s;
    proxy_send_timeout 120s;
    proxy_buffering off;
}}
""".format(sock=sock, appcast=APPCAST, prefix=prefix, attachment=attachment, host=HOST, root=root)


def include(root):
    # A restart with an empty /run must still load the production vhost.
    return ("    include " + str(root / "nginx.inc") + "*;\n").encode("ascii")


def remove_stale_includes(data):
    return re.sub(rb"(?m)^    include /run/weekglass-mac-preview-([1-9][0-9]{0,19})/nginx\.inc\*;\n",
                  lambda m: m[0] if staging(m[1].decode("ascii")).is_dir() else b"", data)


@contextmanager
def lock():
    import fcntl

    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def set_vhost(data):
    attrs = VHOST.stat()
    fd, path = tempfile.mkstemp(dir=str(VHOST.parent), prefix=".weekglass-preview-")
    try:
        with os.fdopen(fd, "wb") as dest:
            os.fchown(dest.fileno(), attrs.st_uid, attrs.st_gid)
            os.fchmod(dest.fileno(), attrs.st_mode & 0o777)
            dest.write(data)
        os.replace(path, str(VHOST))
    finally:
        if os.path.exists(path):
            os.unlink(path)


def system(*args):
    subprocess.run(list(args), check=True, timeout=20)


def unit(root, cleanup=False):
    return root.name + ("-retire" if cleanup else "-bridge")


def remove_staging(root):
    names = ("appcast.xml", "WeekGlass.dmg", "request.json", "macos_preview.py",
             "macos_preview_bridge.py", "nginx.inc", "edge.sock")
    for path in [root / "tls" / "origin.sock"] + [root / n for n in names]:
        if path.exists():
            path.unlink()
    if (root / "tls").is_dir():
        (root / "tls").rmdir()
    root.rmdir()


def retire(run):
    root = staging(run)
    with lock():
        if not root.is_dir():
            return
        for svc in (unit(root) + ".service", unit(root, cleanup=True) + ".timer"):
            subprocess.run(["systemctl", "stop", svc], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=20)
        current = VHOST.read_bytes()
        specific = include(root)
        if specific in current:
            if current.count(specific) != 1:
                raise ValueError("验收配置引用不唯一")
            try:
                set_vhost(current.replace(specific, b"", 1))
                system("nginx", "-t")
                system("systemctl", "reload", "nginx")
            except Exception:
                set_vhost(current)
                raise
        remove_staging(root)


def activate(run, build):
    import grp

    root = staging(run)
    info = parse_request(root / "request.json")
    if info["run"] != run or build < 1:
        raise ValueError("预览构建或验收运行编号不一致")
    proof = info["proof"]
    payload = check_payload(root, proof, build)
    with lock():
        before = remove_stale_includes(VHOST.read_bytes())
        if before.count(ANCHOR) != 1 or b"    include /run/weekglass-mac-preview-" in before:
            raise ValueError("已有 Mac 验收通道或网站入口结构已变化")
        nginx_gid = grp.getgrnam("nginx").gr_gid
        os.chown(str(root), 0, nginx_gid)
        root.chmod(0o750)
        (root / "tls").mkdir(mode=0o700)
        for name in ("WeekGlass.dmg", "appcast.xml"):
            path = root / name
            os.chown(str(path), 0, nginx_gid)
            path.chmod(0o640)
        (root / "nginx.inc").write_text(config(root, proof), encoding="ascii")
        system("systemd-run", "--quiet", "--collect", "--unit=" + unit(root, cleanup=True),
               "--on-active=" + str(TTL) + "s", "--timer-property=AccuracySec=1s",
               "/usr/bin/python3", "-B", str(root / "macos_preview.py"), "remote-stop", run)
        system("systemd-run", "--quiet", "--collect", "--unit=" + unit(root),
               "--property=RuntimeMaxSec=" + str(TTL) + "s", "--property=UMask=0077",
               "/usr/bin/python3", "-B", str(root / "macos_preview_bridge.py"), "serve", str(root))
        set_vhost(before.replace(ANCHOR, include(root) + ANCHOR, 1))
        system("nginx", "-t")
        system("systemctl", "reload", "nginx")
        for attempt in range(10):
            p = subprocess.run(["curl", "--noproxy", "*", "--fail", "--silent", "--max-time", "5",
                                "--unix-socket", str(root / "tls" / "origin.sock"), "https://" + HOST + APPCAST],
                               stdout=subprocess.PIPE, timeout=7)
            if p.returncode == 0 and p.stdout == payload:
                break
            if attempt == 9:
                raise RuntimeError("正式 TLS 监听未返回私有更新源")
            sleep(.3)
        if not (root / "edge.sock").is_socket():
            raise RuntimeError("私有桥接进程未创建")
    print(json.dumps({"run": run, "build": build, "expires_in_seconds": TTL}))


def staged_activate(info, request, feed, dmg, build):
    run = info["run"]
    root = staging(run)
    files = [(Path(__file__).with_name(name), name) for name in ("macos_preview.py", "macos_preview_bridge.py")]
    files += [(request, "request.json"), (feed, "appcast.xml"), (dmg, "WeekGlass.dmg")]
    if not all(path.is_file() and not path.is_symlink() for path, _ in files):
        raise ValueError("验收请求、更新源与安装包须为现有文件")
    helper = "/usr/bin/python3 -B " + (root / "macos_preview.py").as_posix()
    subprocess.run(SSH + ["umask 077; mkdir -- " + root.as_posix()], check=True, timeout=20)
    staged = False
    try:
        with subprocess.Popen(SSH + ["umask 077; tar -xf - -C " + root.as_posix()], stdin=subprocess.PIPE) as proc:
            with tarfile.open(mode="w|", fileobj=proc.stdin) as arc:
                for path, name in files:
                    arc.add(path, arcname=name, recursive=False)
            proc.stdin.close()
            if proc.wait(timeout=45):
                raise RuntimeError("验收附件未传输完整")
        staged = True
        subprocess.run(SSH + [helper + " remote-start " + run + " " + str(build)], check=True, timeout=90)
    except BaseException:
        if staged:
            cleanup = helper + " remote-stop " + run
        else:
            names = " ".join((root / name).as_posix() for _, name in files)
            cleanup = "rm -f -- " + names + " && rmdir -- " + root.as_posix()
        subprocess.run(SSH + [cleanup], check=True, timeout=60)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action")
    for command in ("url", "start"):
        choice = sub.add_parser(command)
        choice.add_argument("request", type=Path)
        if command == "start":
            choice.add_argument("feed", type=Path)
            choice.add_argument("dmg", type=Path)
            choice.add_argument("build", type=int)
    for command in ("stop", "remote-stop", "remote-start"):
        choice = sub.add_parser(command)
        choice.add_argument("run")
        if command == "remote-start":
            choice.add_argument("build", type=int)
    args = parser.parse_args()
    if args.action == "url":
        print(feed_for(parse_request(args.request)["proof"]))
    elif args.action == "start":
        staged_activate(parse_request(args.request), args.request, args.feed, args.dmg, args.build)
    elif args.action == "stop":
        root = staging(args.run)
        subprocess.run(SSH + ["test ! -d " + root.as_posix() + " || /usr/bin/python3 -B "
                              + (root / "macos_preview.py").as_posix() + " remote-stop " + args.run],
                       check=True, timeout=60)
    elif args.action == "remote-start":
        activate(args.run, args.build)
    elif args.action == "remote-stop":
        retire(args.run)
    else:
        parser.error("需要指定操作")
