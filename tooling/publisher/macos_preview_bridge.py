"""Temporary private transport for one native Sparkle upgrade."""
import argparse
import asyncio
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import subprocess
import sys

try:
    import publisher_config as _cfg
except ImportError:
    _cfg = None

HOST = "cloud.viliana.cn"
HOSTS = Path("/etc/hosts")
APPCAST = (_cfg.MACOS_UPDATES_PREFIX if _cfg else "/updates/weekglacier/macos") + "/arm64/appcast.xml"
UPGRADE = b"weekglacier-preview"
SWITCH = b"HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: " + UPGRADE + b"\r\n\r\n"
END = b"\r\n\r\n"
MARKER = b"# WeekGlacier macOS preview "


def request(root, run):
    if not isinstance(run, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", run):
        raise ValueError("验收运行编号无效")
    root.mkdir(mode=0o700)
    token = secrets.token_urlsafe(32).encode("ascii")
    fd = os.open(str(root / "token"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(token)
    proof = hashlib.sha256(token).hexdigest()
    (root / "edge-ip").write_text(socket.gethostbyname(HOST), encoding="ascii")
    (root / "request.json").write_text(json.dumps({"run": run, "proof": proof}), encoding="ascii")


def parse_request(path):
    data = json.loads(path.read_text(encoding="ascii"))
    if (set(data) != {"run", "proof"} or not isinstance(data["run"], str)
            or not re.fullmatch(r"[1-9][0-9]{0,19}", data["run"]) or not isinstance(data["proof"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", data["proof"])):
        raise ValueError("验收运行编号或认证承诺无效")
    return data


def route(proof):
    return "/_weekglacier-macos-preview/" + proof[:32]


def enclosure(proof, delta=False):
    return route(proof) + ("/WeekGlacier.delta" if delta else "/WeekGlacier.dmg")


async def copy_stream(reader, writer):
    while True:
        part = await reader.read(65536)
        if not part:
            break
        writer.write(part)
        await writer.drain()


async def bridge(a_reader, a_writer, b_reader, b_writer):
    tasks = [asyncio.ensure_future(copy_stream(a_reader, b_writer)),
             asyncio.ensure_future(copy_stream(b_reader, a_writer))]
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def external(reader, writer, ip, token, path, tls):
    remote = None
    try:
        remote_reader, remote = await asyncio.wait_for(
            asyncio.open_connection(ip, 443, ssl=tls, server_hostname=HOST), 12)
        remote.write(("GET " + path + " HTTP/1.1\r\nHost: " + HOST).encode("ascii")
                     + b"\r\nConnection: Upgrade\r\nUpgrade: " + UPGRADE
                     + b"\r\nAuthorization: Bearer " + token + END)
        await remote.drain()
        head = await asyncio.wait_for(remote_reader.readuntil(END), 15)
        if not head.startswith(b"HTTP/1.1 101 "):
            return
        await bridge(reader, writer, remote_reader, remote)
    except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        pass
    finally:
        writer.close()
        if remote is not None:
            remote.close()


async def private(reader, writer, proof, path, ingress):
    upstream = None
    try:
        lines = (await asyncio.wait_for(reader.readuntil(END), 5))[:-4].split(b"\r\n")
        headers = [line.split(b":", 1) for line in lines[1:]]
        auth = [value.strip() for key, value in headers if key.lower() == b"authorization"]
        token = auth[0][7:] if len(auth) == 1 and auth[0].startswith(b"Bearer ") else b""
        if (lines[0] != ("GET " + path + " HTTP/1.1").encode("ascii")
                or not re.fullmatch(rb"[A-Za-z0-9_-]{43}", token)
                or not hmac.compare_digest(hashlib.sha256(token).hexdigest(), proof)):
            writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close" + END)
            await writer.drain()
            return
        upstream_reader, upstream = await asyncio.wait_for(asyncio.open_unix_connection(ingress), 5)
        writer.write(SWITCH)
        await writer.drain()
        await bridge(reader, writer, upstream_reader, upstream)
    except (OSError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        pass
    finally:
        writer.close()
        if upstream is not None:
            upstream.close()


def update_hosts(marker, add):
    # Preserve other entries, including ones added while the test was running.
    original = HOSTS.read_bytes()
    if add:
        for line in original.splitlines():
            hosts = line.partition(b"#")[0].split()[1:]
            if HOST.encode("ascii") in [h.rstrip(b".").lower() for h in hosts]:
                raise ValueError("验收 Mac 已有正式域名映射")
        data = original + (b"" if original.endswith(b"\n") else b"\n") + marker
    elif marker in original:
        data = original.replace(marker, b"", 1)
    else:
        return
    HOSTS.write_bytes(data)
    subprocess.run(["/usr/bin/dscacheutil", "-flushcache"], check=True)


def hold(loop, server, *, on_start=None, on_stop=None):
    import signal

    async def stop():
        while True:
            await asyncio.sleep(3600)

    task = asyncio.ensure_future(stop())
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, task.cancel)
    try:
        if on_start is not None:
            on_start()
        loop.run_until_complete(task)
    except asyncio.CancelledError:
        pass
    finally:
        try:
            if on_stop is not None:
                on_stop()
        finally:
            server.close()
            loop.run_until_complete(server.wait_closed())


def run(root):
    if sys.platform != "darwin" or os.geteuid() != 0:
        raise ValueError("桥接须在临时 macOS 验收机上用 sudo 运行")
    info = parse_request(root / "request.json")
    token = (root / "token").read_bytes()
    if not hmac.compare_digest(hashlib.sha256(token).hexdigest(), info["proof"]):
        raise ValueError("验收本机凭据与接入请求不一致")
    ip = str(ipaddress.IPv4Address((root / "edge-ip").read_text(encoding="ascii")))
    tls = ssl.create_default_context()
    marker = b"127.0.0.1 " + HOST.encode("ascii") + b" " + MARKER + info["run"].encode("ascii") + b"\n"
    loop = asyncio.get_event_loop()
    server = loop.run_until_complete(asyncio.start_server(
        lambda r, w: external(r, w, ip, token, route(info["proof"]), tls),
        host="127.0.0.1", port=443, limit=8192))

    def start():
        update_hosts(marker, True)
        if socket.gethostbyname(HOST) != "127.0.0.1":
            raise RuntimeError("验收 Mac 未启用临时更新路由")
        (root / "pid").write_text(str(os.getpid()), encoding="ascii")

    def stop():
        update_hosts(marker, False)
        pid_file = root / "pid"
        if pid_file.exists():
            pid_file.unlink()

    hold(loop, server, on_start=start, on_stop=stop)


def serve(root):
    import grp

    info = parse_request(root / "request.json")
    loop = asyncio.get_event_loop()
    edge = root / "edge.sock"
    server = loop.run_until_complete(asyncio.start_unix_server(
        lambda r, w: private(r, w, info["proof"], route(info["proof"]), str(root / "tls" / "origin.sock")),
        path=str(edge), limit=8192))
    os.chown(str(edge), 0, grp.getgrnam("nginx").gr_gid)
    edge.chmod(0o660)
    hold(loop, server)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["request", "run", "serve"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("run", nargs="?")
    args = parser.parse_args()
    if args.action == "request":
        request(args.directory, args.run)
    elif args.action == "run":
        run(args.directory)
    else:
        serve(args.directory)
