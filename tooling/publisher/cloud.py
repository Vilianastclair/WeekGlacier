"""Stage signed update builds and switch the Windows live channel with compare-and-swap."""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

UPDATE_TOOLS = Path(__file__).resolve().parents[2] / 'server' / 'update_tools'
sys.path.insert(0, str(UPDATE_TOOLS))
import android_release as android
import build_publication as signed
import publisher_config as cfg
import publish_ssh as ssh
import verify_http as http
import weekglass_updates as wg


WINDOWS = 'windows-x64'
ANDROID = 'android-arm64'
ALIASES = {'windows': WINDOWS, 'android': ANDROID}
ORIGINS = (http.PUBLIC_ORIGIN, http.COMPATIBILITY_ORIGIN)
KEY = UPDATE_TOOLS / 'keys' / 'release-ed25519.pub.pem'
WINDOWS_BASE = cfg.windows_base_dir()
RENEWAL_SETUP = UPDATE_TOOLS / 'Enable-WindowsUpdateRenewal.ps1'
RENEWAL_KIND = cfg.RENEWAL_KIND
VERSION = re.compile(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)')


def platform_name(platform):
    platform = ALIASES.get(platform, platform)
    if platform not in wg.PLATFORMS:
        raise ValueError('目标平台须为 Windows x64 或 Android ARM64')
    return platform


def public_key():
    public = serialization.load_pem_public_key(KEY.read_bytes())
    if not isinstance(public, Ed25519PublicKey):
        raise ValueError('发行验签需要固定的 Ed25519 公钥')
    return public


def describe(data):
    return {'size': len(data), 'sha256': wg.digest(data)}


def route_headers(platform):
    if platform == WINDOWS:
        return {'stable': {}}
    return {
        'legacy-53': {},
        'canonical': {cfg.HEADER_VERSION: '0.22.4', cfg.HEADER_BUILD: '53'},
        'current-client': {cfg.HEADER_VERSION: '0.22.5', cfg.HEADER_BUILD: '54'},
    }


def json_bytes(item):
    return json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def snapshot(head, manifest, data):
    # A renewal changes timestamps and the bound manifest reference, not release identity.
    dates = {'generated_at', 'expires_at'}
    stable_fields = [{k: v for k, v in head.items() if k not in dates | {'manifest'}},
                     {k: v for k, v in manifest.items() if k not in dates}]
    return {
        'platform': head['platform'], 'build': head['build'], 'version': head['version'],
        'head': describe(data), 'manifest': head['manifest'],
        'content': wg.digest(json_bytes(stable_fields)),
        'expires_at': head['expires_at'],
        'manifest_expires_at': manifest['expires_at'],
    }


def live_route(platform, headers, public, now, *, metadata=False):
    name = signed.channel_path(platform)
    results = []
    for origin in ORIGINS:
        data, _, status = http.fetch(origin, name, signed.MAX_CHANNEL, headers)
        if status != 200:
            raise ValueError('签名频道返回 HTTP {}'.format(status))
        # A head's issuance time may verify expired metadata for a version floor,
        # but only current metadata can satisfy production preflight or acceptance.
        untrusted = json.loads(base64.b64decode(json.loads(data)['signed'], validate=True))
        issued = wg.parse_time(untrusted['generated_at'])
        if issued > now + timedelta(minutes=5):
            raise ValueError('签名频道签发时间晚于当前时间')
        check_time = min(now, issued)
        head = signed.verify_channel(data, public, platform=platform, now=check_time)
        manifest_data, _, status = http.fetch(origin, head['manifest']['path'], head['manifest']['size'], headers)
        if status != 200:
            raise ValueError('签名清单返回 HTTP {}'.format(status))
        _, manifest, _ = signed.verify_documents(data, manifest_data, public, platform=platform, now=check_time)
        if not wg.parse_time(manifest['generated_at']) <= now + timedelta(minutes=5):
            raise ValueError('签名清单签发时间晚于当前时间')
        item = snapshot(head, manifest, data)
        item['active'] = now < min(wg.parse_time(item['expires_at']),
                                   wg.parse_time(item['manifest_expires_at']))
        results.append((item, data, manifest_data, manifest, head))
    if results[0][:3] != results[1][:3]:
        raise ValueError('标准入口与 8443 兼容入口的签名元数据不一致')
    return (results[0][0], *results[0][3:]) if metadata else (results[0][0], results[0][3])


def probe(platform):
    platform = platform_name(platform)
    public, now = public_key(), wg.utcnow()
    routes = {name: live_route(platform, headers, public, now)[0]
              for name, headers in route_headers(platform).items()}
    selected = routes['stable' if platform == WINDOWS else 'canonical']
    if platform == ANDROID and not same_release(selected, routes['current-client']):
        raise ValueError('Android 版本头指向了不同的正式频道')
    return {'platform': platform, 'version': selected['version'], 'build': selected['build'],
            'origins': list(ORIGINS), 'routes': routes}


def require_baseline(platform, baseline):
    lane = 'stable' if platform == WINDOWS else 'canonical'
    try:
        route = baseline['routes'][lane]
        if (baseline['platform'], baseline['version'], baseline['build']) != (
                platform, route['version'], route['build']) or route['platform'] != platform:
            raise ValueError('线上基线与目标平台不一致')
        if 'head' not in route or 'content' not in route:
            raise ValueError('线上基线不含签名频道快照')
        return route
    except (KeyError, TypeError) as error:
        raise ValueError('缺少签名频道基线') from error


def same_release(left, right):
    fields = ('platform', 'version', 'build', 'content')
    return all(left[k] == right[k] for k in fields)


def require_successor(version, build, baseline):
    def contract(value):
        if not isinstance(value, str) or not (match := VERSION.fullmatch(value)):
            raise ValueError('正式版本号须为三段数字')
        return tuple(int(part) for part in match.groups())
    if type(build) is not int or build <= baseline['build'] or contract(version) <= contract(baseline['version']):
        raise ValueError('正式版本号和构建号均须高于该平台的线上基线')


def preflight(platform):
    platform = platform_name(platform)
    if platform == ANDROID:
        return android.preflight(sys.modules[__name__])
    current = require_baseline(platform, probe(platform))
    remote = ssh.windows_release_preflight()
    if remote['head'] != current['head']:
        raise ValueError('远端写入目标与公网签名频道不一致')
    if not current['active']:
        raise ValueError('Windows 当前频道的签名已过期，需恢复已批准版本的有效签名')
    if not renewal_task_ready():
        raise ValueError('Windows 正式发布需要独立续签任务。请先运行 ' + str(RENEWAL_SETUP))
    approved = load_approval(public_key())
    if approved['build'] > current['build'] or (approved['build'] == current['build'] and
                                                  not same_release(approved, current)):
        raise ValueError('Windows 当前频道与本机已批准的发行身份不一致')
    return {'platform': WINDOWS, 'version': current['version'], 'build': current['build'],
            'route_verified': True, 'renewal_task': cfg.RENEWAL_TASK_NAME}


def secure_directory():
    return cfg.secure_dir()


def release_key(public):
    secure = secure_directory()
    key = signed.load_private(secure / 'release-ed25519.pem', secure / 'release-key-password')
    if key.public_key().public_bytes_raw() != public.public_bytes_raw():
        raise ValueError('现有私钥与客户端内置发行公钥不一致')
    return key


def approval_path():
    return secure_directory() / 'windows-renewal-approval.json'


def load_approval(public):
    try:
        approved = json.loads(approval_path().read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise ValueError('本机没有 Windows 独立续签批准记录。请先运行 ' + str(RENEWAL_SETUP)) from None
    if (approved.get('kind'), approved.get('schema'), approved.get('key_id')) != (
            RENEWAL_KIND, 1, wg.digest(public.public_bytes_raw())) or approved.get('platform') != WINDOWS:
        raise ValueError('Windows 续签批准与固定发行公钥或平台不匹配')
    return approved


def save_approval(public, current):
    path = approval_path()
    if path.exists():
        previous = load_approval(public)
        if previous['build'] > current['build'] or (
                previous['build'] == current['build'] and not same_release(previous, current)):
            raise ValueError('Windows 续签批准仅接受已验证的新发行身份')
    selected = {k: current[k] for k in ('platform', 'version', 'build', 'content')}
    approval = {'kind': RENEWAL_KIND, 'schema': 1, 'key_id': wg.digest(public.public_bytes_raw()),
                **selected, 'verified_at': wg.timestamp(wg.utcnow())}
    wg.write_atomic(path, json_bytes(approval) + b'\n')
    return approval


def renewal_task_ready():
    environment = {name: value for name, value in os.environ.items() if name.upper() != 'PSMODULEPATH'}
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                             '-File', str(RENEWAL_SETUP), '-Check', '-PythonPath', sys.executable],
                            env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            timeout=30, check=False)
    return result.returncode == 0


def approve_current():
    public = public_key()
    current, manifest = live_route(WINDOWS, {}, public, wg.utcnow())
    # An expired delivery window does not change the signed release identity.
    # Enrollment pins the exact current payload; the task then renews it under CAS.
    if ssh.windows_release_preflight()['head'] != current['head']:
        raise ValueError('Windows 续签需要两个公网入口与 SSH 发布目标的签名完全一致')
    if approval_path().exists():
        approved = load_approval(public)
        if not same_release(approved, current):
            raise ValueError('Windows 线上发行与现有批准不同。请继续对应的未完成发布。')
    release_key(public)
    verify_live_windows(secure_directory(), current, manifest)
    return save_approval(public, current)


def renewal_documents(head, manifest, key, now):
    candidate_manifest = {**manifest, 'generated_at': wg.timestamp(now),
                          'expires_at': wg.timestamp(now + timedelta(days=30))}
    data = wg.envelope(candidate_manifest, key)
    descriptor = describe(data)
    name = 'manifests/windows-x64/stable/{}/{}.json'.format(head['build'], descriptor['sha256'])
    candidate_head = {**head, 'generated_at': wg.timestamp(now),
                      'expires_at': wg.timestamp(now + timedelta(days=7)),
                      'manifest': {**descriptor, 'path': name}}
    head_data = wg.envelope(candidate_head, key)
    signed.verify_documents(head_data, data, key.public_key(), platform=WINDOWS, now=now)
    return snapshot(candidate_head, candidate_manifest, head_data), {
        signed.channel_path(WINDOWS): head_data, name: data}


def renew_windows():
    public, now = public_key(), wg.utcnow()
    approved = load_approval(public)
    current, manifest, head = live_route(WINDOWS, {}, public, now, metadata=True)
    if not same_release(approved, current):
        raise ValueError('Windows 续签停止：公网发行未获本机批准')
    expiry = min(wg.parse_time(current['expires_at']), wg.parse_time(current['manifest_expires_at']))
    if expiry - now > timedelta(days=4):
        return {'status': 'not-due', 'live': current}
    next_release, metadata = renewal_documents(head, manifest, release_key(public), now)
    if not same_release(current, next_release):
        raise ValueError('Windows 续签改变了已批准内容')
    with tempfile.TemporaryDirectory(prefix='wg-windows-renew-', dir=secure_directory()) as directory:
        store = Path(directory)
        for name, data in metadata.items():
            wg.write_atomic(wg.child(store, name), data)
        upload = ssh.activate_windows_release(store, {name: describe(data) for name, data in metadata.items()},
                                              current['head'], renewal=True)
    active, _ = live_route(WINDOWS, {}, public, wg.utcnow())
    if not active['active'] or active['head'] != next_release['head']:
        raise ValueError('Windows 续签后两个 HTTPS 入口未提供新签名')
    return {'status': 'renewed', 'live': active, 'upload': upload}


def final_files(manifest):
    return {entry['path']: {k: entry[k] for k in ('sha256', 'size')} for entry in manifest['files']}


def matching_windows_base(platform, route):
    if platform != WINDOWS or not WINDOWS_BASE.is_dir():
        return None
    current, manifest = live_route(platform, {}, public_key(), wg.utcnow())
    if not same_release(current, route):
        return None
    # The installed runtime can contain local files outside the release. Use it
    # only if the complete inventory agrees, so no local bytes enter a patch.
    return WINDOWS_BASE if wg.release_inventory(WINDOWS_BASE, WINDOWS) == final_files(manifest) else None


def candidate_at(store, public, platform):
    _, manifest, index = signed.verify_publication(store, public, platform=platform)
    data = wg.child(store, signed.channel_path(platform)).read_bytes()
    head = signed.verify_channel(data, public, platform=platform)
    return snapshot(head, manifest, data), manifest, index


def build_candidate(platform, version, build, target: Path, store: Path, baseline: dict):
    platform = platform_name(platform)
    expected = require_baseline(platform, baseline)
    require_successor(version, build, expected)
    public = public_key()
    if platform == WINDOWS:
        if not (target / cfg.WINDOWS_UPDATER_NAME).is_file():
            raise ValueError(f'Windows 更新目录缺少正式更新助手 {cfg.WINDOWS_UPDATER_NAME}')
        if not (target / cfg.WINDOWS_EXE_NAME).is_file():
            raise ValueError(f'Windows 更新目录缺少主程序 {cfg.WINDOWS_EXE_NAME}')
    head_path = wg.child(store, signed.channel_path(platform))
    if head_path.is_file():
        candidate, manifest, _ = candidate_at(store, public, platform)
        if ((candidate['version'], candidate['build']) != (version, build) or
                final_files(manifest) != wg.release_inventory(target, platform)):
            raise ValueError('已有本地签名候选与本次输入不一致，需使用同一版本和原始候选目录')
        return {'candidate': candidate, 'store': str(store), 'reused': True}

    key = release_key(public)
    base = matching_windows_base(platform, expected)
    bases = android.bases(sys.modules[__name__], store.parent, baseline) if platform == ANDROID else ([base] if base else [])
    result = signed.build_publication(target, bases, store, key, version, build,
                                      platform=platform)
    candidate, manifest, _ = candidate_at(store, public, platform)
    if final_files(manifest) != wg.release_inventory(target, platform):
        raise ValueError('签名候选与最终发行文件不一致')
    return {**result, 'candidate': candidate, 'store': str(store), 'base': str(base) if base else None}


def activate_windows_candidate(version, build, store: Path, baseline: dict):
    """CAS transport and network acceptance; public CLI gates this on preflight."""
    expected = require_baseline(WINDOWS, baseline)
    require_successor(version, build, expected)
    public = public_key()
    candidate, _, index = candidate_at(store, public, WINDOWS)
    if (candidate['version'], candidate['build']) != (version, build):
        raise ValueError('本地签名候选的版本与发布记录不一致')
    current, _ = live_route(WINDOWS, {}, public, wg.utcnow())
    if same_release(current, candidate):
        upload = {'already_active': True}
    elif same_release(current, expected):
        # Use the newest byte descriptor if the expected release was renewed.
        # Another change after this read is rejected under the server lock.
        upload = ssh.activate_windows_release(store, index, current['head'])
    else:
        raise ValueError('Windows 线上正式版已变化，保留本地候选和发行记录，需采用新基线')
    current, manifest = live_route(WINDOWS, {}, public, wg.utcnow())
    if not current['active'] or not same_release(current, candidate):
        raise ValueError('两个 HTTPS 入口未提供本次发行的有效签名')
    verification = verify_live_windows(store.parent, current, manifest)
    return {'platform': WINDOWS, 'version': version, 'build': build, 'upload': upload,
            'live': current, 'verification': verification}


def verify_live_windows(work_parent, current, manifest):
    name = signed.channel_path(WINDOWS)
    index = {current['manifest']['path']: current['manifest']}
    for record in manifest['files']:
        for item in (record['full'], *record['patches']):
            key = item['sha256']
            index['objects/{}/{}'.format(key[:2], key)] = item
    def check_head(task):
        origin, path, item = task
        _, headers, status = http.fetch(origin, path, 0, method='HEAD')
        if status != 200 or int(headers.get('Content-Length', '-1')) != item['size']:
            raise ValueError('公网文件不可达或长度不符：' + origin + path)

    with ThreadPoolExecutor(max_workers=6) as executor:
        list(executor.map(check_head, ((origin, path, item) for origin in ORIGINS
                                      for path, item in sorted(index.items()))))
    _, headers, _ = http.fetch(http.PUBLIC_ORIGIN, name, signed.MAX_CHANNEL)
    etag = headers.get('ETag')
    if not etag or http.fetch(http.PUBLIC_ORIGIN, name, signed.MAX_CHANNEL, {'If-None-Match': etag})[2] != 304:
        raise ValueError('公网频道条件请求未返回 HTTP 304')
    # Verify full fallback from the primary origin, including raw/decompressed
    # file bytes. If an existing runtime is available, also verify the update path.
    installed = WINDOWS_BASE if WINDOWS_BASE.is_dir() else None
    archive = tempfile.TemporaryDirectory(prefix='wg-cloud-check-', dir=work_parent)
    with archive as empty_dir:
        downloaded = {}
        full, sample = http.reconstruct_case(manifest, Path(empty_dir), http.PUBLIC_ORIGIN, downloaded)
        update = (http.reconstruct_case(manifest, installed, http.PUBLIC_ORIGIN, downloaded)[0]
                  if installed else None)
    if not sample['size']:
        raise ValueError('缺少可验证的公网续传对象')
    obj = 'objects/{}/{}'.format(sample['sha256'][:2], sample['sha256'])
    _, headers, status = http.fetch(http.PUBLIC_ORIGIN, obj, 0, method='HEAD')
    etag = headers.get('ETag', '')
    if status != 200 or not (etag.startswith('"') and etag.endswith('"')):
        raise ValueError('公网续传对象缺少强 ETag')
    part, headers, status = http.fetch(http.PUBLIC_ORIGIN, obj, 1, {'Range': 'bytes=0-0', 'If-Range': etag})
    exact = len(part) == 1 and headers.get('Content-Range') == f'bytes 0-0/{sample["size"]}' and headers.get('ETag') == etag
    if status != 206 or not exact:
        raise ValueError('公网续传请求未返回指定 HTTP 206 字节范围')
    return {'origins': list(ORIGINS), 'head_200_files_per_origin': len(index), 'range_206': True,
            'conditional_304': True, 'full': full, 'upgrade': update}


def publish_candidate(platform, version, build, store: Path, baseline: dict):
    platform = platform_name(platform)
    preflight(platform)
    if platform == ANDROID:
        return android.publish(sys.modules[__name__], version, build, store, baseline)
    result = activate_windows_candidate(version, build, store, baseline)
    result['renewal'] = save_approval(public_key(), result['live'])
    return result


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    for action in ('probe', 'preflight', 'build', 'publish', 'approve-current', 'renew'):
        command = actions.add_parser(action)
        command.add_argument('--platform', required=True)
        if action in ('build', 'publish'):
            command.add_argument('--version', required=True)
            command.add_argument('--build', required=True, type=int)
            command.add_argument('--store', required=True, type=Path)
            command.add_argument('--baseline', required=True, type=Path)
        if action == 'build':
            command.add_argument('--target', required=True, type=Path)
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    try:
        if args.action == 'probe':
            result = probe(args.platform)
        elif args.action == 'preflight':
            result = preflight(args.platform)
        elif args.action in ('approve-current', 'renew'):
            if platform_name(args.platform) != WINDOWS:
                raise ValueError('本机续签任务仅管理 Windows')
            result = approve_current() if args.action == 'approve-current' else renew_windows()
        else:
            baseline = json.loads(args.baseline.read_text(encoding='utf-8-sig'))
            if args.action == 'build':
                result = build_candidate(args.platform, args.version, args.build,
                                         args.target, args.store, baseline)
            else:
                result = publish_candidate(args.platform, args.version, args.build, args.store, baseline)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except InvalidSignature:
        print('签名验证失败，请检查正式频道或本地签名候选', file=sys.stderr)
        return 1
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(cli())
