"""Sign Sparkle archives and appcasts locally. Only the public key leaves the publisher."""
import argparse
import base64
import ctypes
from ctypes import wintypes as wt
from pathlib import Path
import os
from xml.etree import ElementTree as ET

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import publisher_config as cfg

VAULT = cfg.secure_dir() / "macos-sparkle-ed25519.dpapi"
NS = "http://www.andymatuschak.org/xml-namespaces/sparkle"
ARCHES = ("arm64", "x64")
ORIGIN = cfg.PUBLIC_ORIGIN
UPDATES_PREFIX = cfg.MACOS_UPDATES_PREFIX


class Blob(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("data", ctypes.c_void_p)]


def _protect(raw, encrypt):
    """Windows DPAPI CurrentUser. Never make a plaintext private-key file."""
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    mem = ctypes.WinDLL("kernel32", use_last_error=True)
    mem.LocalFree.argtypes = [ctypes.c_void_p]
    mem.LocalFree.restype = ctypes.c_void_p
    buf = ctypes.create_string_buffer(raw)
    inp = Blob(len(raw), ctypes.addressof(buf))
    out = Blob()
    method = crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
    method.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob),
                       ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(Blob)]
    try:
        if not method(ctypes.byref(inp), None, None, None, None, 1, ctypes.byref(out)):
            raise ctypes.WinError(ctypes.get_last_error())
        return ctypes.string_at(out.data, out.size)
    finally:
        ctypes.memset(ctypes.addressof(buf), 0, len(raw))
        if out.data:
            ctypes.memset(out.data, 0, out.size)
            mem.LocalFree(out.data)


def signing_key():
    return Ed25519PrivateKey.from_private_bytes(_protect(VAULT.read_bytes(), False))


def initialize():
    if not VAULT.parent.is_dir():
        raise ValueError(f"需要在既有 {cfg.PRODUCT_NAME} 发行账户及其受保护签名目录内初始化。")
    if not VAULT.exists():
        key = Ed25519PrivateKey.generate()
        protected = _protect(key.private_bytes_raw(), True)
        with VAULT.open("xb") as target:
            target.write(protected)
            target.flush()
            os.fsync(target.fileno())
    return signing_key()


def b64(data):
    return base64.b64encode(data).decode("ascii")


def public(key):
    return b64(key.public_key().public_bytes_raw())


def feed_url(arch):
    if arch not in ARCHES:
        raise ValueError("未知的 macOS 架构")
    return f"{ORIGIN}{UPDATES_PREFIX}/{arch}/appcast.xml"


def appcast(key, *, archive, url, version, build, pinned_key, delta=None):
    if public(key) != pinned_key:
        raise ValueError("本机签名公钥与原生应用内置公钥不匹配")
    data = archive.read_bytes()
    ET.register_namespace("sparkle", NS)
    root = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(root, "channel")
    ET.SubElement(channel, "title").text = cfg.PRODUCT_NAME
    item = ET.SubElement(channel, "item")
    ET.SubElement(item, "title").text = f"{cfg.PRODUCT_NAME} {version}"
    ET.SubElement(item, f"{{{NS}}}version").text = str(build)
    ET.SubElement(item, f"{{{NS}}}shortVersionString").text = version
    ET.SubElement(item, "enclosure", {"url": url, "type": "application/octet-stream",
                  "length": str(len(data)), f"{{{NS}}}edSignature": b64(key.sign(data))})
    if delta is not None:
        previous, patch, patch_url = delta
        if not (type(previous) is int and 0 < previous < build and 0 < patch.stat().st_size < len(data)):
            raise ValueError("差量来源构建号或传输大小不符合要求")
        payload = patch.read_bytes()
        group = ET.SubElement(item, f"{{{NS}}}deltas")
        ET.SubElement(group, "enclosure", {"url": patch_url, "type":"application/octet-stream",
            "length":str(len(payload)), f"{{{NS}}}deltaFrom":str(previous),
            f"{{{NS}}}edSignature":b64(key.sign(payload))})
    body = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    signature = b64(key.sign(body))
    return body + f"<!-- sparkle-signatures:\nedSignature: {signature}\nlength: {len(body)}\n-->\n".encode("ascii")


def write_journey_feed(output, proof, archive, version, build, pinned_key):
    """Sign only the dedicated first-party preview enclosure, inside the signer."""
    import re
    from macos_preview import feed_for
    if (not re.fullmatch("[0-9a-f]{64}", proof) or archive.name != f"{cfg.PRODUCT_NAME}-private-arm64-{version}.dmg"):
        raise ValueError("验收请求或私有后继镜像名称无效。")
    output.write_bytes(appcast(signing_key(), archive=archive, url=feed_for(proof),
                               version=version, build=build, pinned_key=pinned_key))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["initialize", "public", "sign-feed"])
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--url")
    parser.add_argument("--version")
    parser.add_argument("--build", type=int)
    parser.add_argument("--pinned-key")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--delta",type=Path)
    parser.add_argument("--from-build",type=int)
    a = parser.parse_args()
    if a.action == "sign-feed":
        if not all((a.archive,a.url,a.version,a.build,a.pinned_key,a.output)):
            parser.error("缺少完整的 macOS 更新源参数")
        from macos_site import target, delta_target
        if not any(a.url == target(a.version, arch) and a.url.endswith("/"+a.archive.name) for arch in ARCHES):
            parser.error(f"只能为对应的 {cfg.PRODUCT_NAME} 正式附件签发更新源")
        arch=next(k for k in ARCHES if a.url==target(a.version,k))
        delta=None
        if a.delta is not None or a.from_build is not None:
            if not (a.delta and a.from_build and 0<a.from_build<a.build
                    and a.delta.name==cfg.macos_delta_name(arch,a.from_build,a.build)):
                parser.error("差量文件名须与源构建、目标构建和架构一致")
            delta=(a.from_build,a.delta,delta_target(a.version,arch,a.from_build,a.build))
        a.output.write_bytes(appcast(signing_key(), archive=a.archive, url=a.url, version=a.version,
                                     build=a.build, pinned_key=a.pinned_key, delta=delta))
    else:
        print(public(initialize() if a.action == "initialize" else signing_key()))
