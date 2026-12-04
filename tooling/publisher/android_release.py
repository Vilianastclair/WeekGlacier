"""Publish the APK and its patches without changing the signed Android bridge route."""
from __future__ import annotations

import base64
import json
from pathlib import Path
import shlex
import subprocess
import tempfile

import publisher_config as cfg

HOST_TOOLS = Path(__file__).resolve().parents[2] / 'server/update_tools'
HOST = HOST_TOOLS / 'android_release_host.py'
RENEW = HOST_TOOLS / 'android_renew_on_host.py'


def command(action, request=None, data=None):
    program = HOST.read_text('utf-8')
    args = 'python3 -c ' + shlex.quote(program) + ' ' + action
    if request:
        args += ' ' + shlex.quote(base64.b64encode(json.dumps(request).encode()).decode())
    cmd = ['ssh', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no',
           '-o', 'ConnectTimeout=12', '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=3',
           'wuhan', args]
    result = subprocess.run(cmd, input=data or b'', stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=480)
    if result.returncode:
        raise ValueError('Android 更新服务：' + result.stderr.decode('utf-8', errors='replace')[-1600:])
    return json.loads(result.stdout)


def identity(route):
    return {'version': route['version'], 'build': route['build'], 'payload_sha256': route['content']}


def preflight(api):
    baseline = api.probe(api.ANDROID)
    remote = command('check')
    for lane in ('legacy-53', 'canonical'):
        route = baseline['routes'][lane]
        if not route['active'] or identity(route) != remote['lanes'][lane] or route['head'] != remote['heads'][lane]:
            raise ValueError('Android 公网签名与续签批准不一致：' + lane)
    if remote['protocol'] != 2:
        raise ValueError('Android 续签服务尚未升级')
    return {'platform': api.ANDROID, 'lanes': remote['lanes'], 'renewal_protocol': remote['protocol']}


def base_file(api, work, lane, route, entry):
    desc = {k: entry[k] for k in ('sha256','size')}
    if entry['path'] != cfg.ANDROID_APK_ENTRY or entry['full']['encoding'] != 'raw' or (
            {k: entry['full'][k] for k in desc} != desc):
        raise ValueError('Android 历史签名清单缺少原始 APK')
    name = cfg.android_apk_name(route['version'])
    # Prefer an existing verified build on this machine. Missing predecessors are
    # reconstructed from the official signed raw object, kept only for this release.
    for path in (work / 'bases' / name,
                 work.parent / ('android-arm64-{}+{}'.format(route['version'], route['build'])) / 'package' / name,
                 work.parent / 'validation' / name):
        if path.is_file() and api.describe(path.read_bytes()) == desc:
            return path
    key = desc['sha256']
    data, _, status = api.http.fetch(api.http.PUBLIC_ORIGIN, 'objects/{}/{}'.format(key[:2],key), desc['size'])
    if status != 200 or api.describe(data) != desc:
        raise ValueError('原版 Android APK 与签名清单不一致：' + lane)
    dest = work / 'bases' / name
    dest.parent.mkdir(exist_ok=True)
    api.wg.write_atomic(dest,data)
    return dest


def bases(api, work, baseline):
    paths = []
    for lane in ('legacy-53','canonical'):
        route, manifest = api.live_route(api.ANDROID, api.route_headers(api.ANDROID)[lane],
                                         api.public_key(), api.wg.utcnow())
        if not api.same_release(route, baseline['routes'][lane]) or len(manifest['files']) != 1:
            raise ValueError('Android 增量基线已变化：' + lane)
        paths.append(base_file(api, work, lane, route, manifest['files'][0]))
    return paths


def publish(api, version, build, store, baseline):
    expected = api.require_baseline(api.ANDROID, baseline)
    api.require_successor(version, build, expected)
    public = api.public_key()
    candidate, manifest, index = api.candidate_at(store, public, api.ANDROID)
    if (candidate['version'],candidate['build']) != (version,build):
        raise ValueError('Android 候选与正式发行记录不一致')
    current = api.probe(api.ANDROID)['routes']
    legacy = baseline['routes']['legacy-53']
    if not api.same_release(legacy,current['legacy-53']) or not any(
            api.same_release(current['canonical'], item) for item in (expected,candidate)):
        raise ValueError('Android 正式基线已变化')
    channel = api.signed.channel_path(api.ANDROID)
    for name, entry in index.items():
        if name == channel:
            continue
        item = {k:entry[k] for k in ('size','sha256')}
        request = {'name':name,'file':item}
        if not command('have',request)['present']:
            command('put',request,api.wg.child(store,name).read_bytes())
    raw = api.wg.child(store,channel).read_bytes()
    upload = command('activate',{'head':base64.b64encode(raw).decode(), 'expected':identity(expected),
                                 'legacy':identity(legacy), 'candidate':identity(candidate)})
    after = api.probe(api.ANDROID)['routes']
    if any(not route['active'] for route in after.values()) or not api.same_release(legacy,after['legacy-53']) or not all(
            api.same_release(candidate,after[key]) for key in ('current-client','canonical')):
        raise ValueError('Android 发布后公网频道与批准记录不一致')
    live, _ = api.live_route(api.ANDROID,{cfg.HEADER_VERSION:version,cfg.HEADER_BUILD:str(build)},
                             public,api.wg.utcnow())
    if not api.same_release(live,candidate):
        raise ValueError('新版 Android 设备未获得本次正式签名')
    # Each patch descriptor is tied to an exact signed predecessor. Verify both
    # installed APK paths and the empty-device path by decoding the public objects.
    reports = {}
    installed = []
    for lane in ('legacy-53','canonical'):
        route = baseline['routes'][lane]
        path = route['manifest']['path']
        data,_,status=api.http.fetch(api.http.PUBLIC_ORIGIN,path,route['manifest']['size'])
        if status != 200 or api.describe(data) != {k:route['manifest'][k] for k in ('size','sha256')}:
            raise ValueError('Android 原清单已变化')
        original=json.loads(base64.b64decode(json.loads(data)['signed'],validate=True))
        installed.append((lane,base_file(api,store.parent,lane,route,original['files'][0])))
    with tempfile.TemporaryDirectory(dir=store.parent) as empty:
        for origin in api.ORIGINS:
            downloaded={}
            cases={}
            for label,source in [('full',Path(empty)),*installed]:
                cases[label],obj=api.http.reconstruct_case(manifest,source,origin,downloaded)
                if label != 'full' and not cases[label]['patched_files']:
                    raise ValueError('Android 正式更新缺少适用的增量包：' + label)
            name='objects/{}/{}'.format(obj['sha256'][:2],obj['sha256'])
            _,h,s=api.http.fetch(origin,name,0,method='HEAD')
            etag=h.get('ETag')
            if s != 200 or not etag or etag.startswith('W/'):
                raise ValueError('Android 更新对象缺少强 ETag')
            sample,h,s=api.http.fetch(origin,name,1,{'Range':'bytes=0-0','If-Range':etag})
            if s != 206 or h.get('Content-Range') != 'bytes 0-0/{}'.format(obj['size']) or len(sample)!=1:
                raise ValueError('Android 正式下载续传失败')
            reports[origin]={'reconstructed':cases,'range_206':True}
    host=command('check')
    return {'platform':api.ANDROID,'version':version,'build':build,'live':live,'legacy':after['legacy-53'],
            'upload':upload,'renewal':host['lanes'],'verification':reports}


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['install-renewal'])
    parser.parse_args()
    print(json.dumps(command('install',data=RENEW.read_bytes())))
