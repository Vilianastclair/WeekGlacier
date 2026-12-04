"""Fixed-path Android publication operations for the existing WeekGlacier host. Python 3.6."""
import base64
import fcntl
import grp
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

ROOT = Path('/srv/weekglass/updates/weekglacier/v1')
CFG = Path('/etc/weekglass-ota-renew')
SERVICE = Path('/opt/weekglass-ota-renew/renew_on_host.py')
UNIT = 'weekglass-ota-renew.service'
DROP = Path('/etc/systemd/system/weekglass-ota-renew.service.d/approved-builds.conf')
HEAD = 'channel-variants/android-arm64/stable/canonical.json'
PREFIX = 'manifests/android-arm64/stable/'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def control(*args, **kwargs):
    return subprocess.run(list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=70, check=True, **kwargs).stdout


def service():
    spec = importlib.util.spec_from_file_location('weekglass_android_renew', str(SERVICE))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    require(getattr(module, 'SERVICE_PROTOCOL', None) == 2, 'Android renewal service needs protocol 2')
    return module


def local_write(path, data, mode, gid):
    require(not path.is_symlink() and not path.parent.is_symlink(), 'Redirected configuration path')
    fd, name = tempfile.mkstemp(dir=str(path.parent), prefix='.android-release-')
    try:
        with os.fdopen(fd, 'wb') as f:
            os.fchown(f.fileno(), 0, gid)
            os.fchmod(f.fileno(), mode)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, str(path))
        fd = os.open(str(path.parent), os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def signer_control(*cmd, **kw):
    return control('/usr/sbin/runuser', '-u', 'weekglass-ota', '--', '/usr/bin/python3', *cmd, **kw)


def install(data):
    require(0 < len(data) < 32768 and b'SERVICE_PROTOCOL = 2' in data, 'Invalid service source')
    signer_control('-', '--check', input=data)
    old = SERVICE.read_bytes()
    require(SERVICE.stat().st_uid == 0 and not SERVICE.is_symlink(), 'Invalid installed service')
    if old != data:
        with (ROOT / '.publish.lock').open('rb') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            require(old == SERVICE.read_bytes(), 'Service changed before installation')
            local_write(SERVICE, data, 0o644, 0)
        try:
            signer_control(str(SERVICE), '--check')
        except Exception:
            with (ROOT / '.publish.lock').open('rb') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                require(SERVICE.read_bytes() == data, 'Concurrent service change')
                local_write(SERVICE, old, 0o644, 0)
            raise
    control('/usr/bin/systemctl', 'is-active', '--quiet', 'weekglass-ota-renew.timer')
    return {'protocol': service().SERVICE_PROTOCOL, 'installed': old != data}


def writable_builds(module, builds):
    gid = grp.getgrnam('weekglass-ota').gr_gid
    dirs = [module.child(ROOT, module.HEAD_DIR)]
    for build in sorted(set(builds)):
        path = module.child(ROOT, PREFIX + str(build))
        require(path.is_dir() and not path.is_symlink(), 'Missing approved manifest directory')
        if not os.access(str(path), os.W_OK) or path.stat().st_uid != 0:
            raise ValueError('Unmanaged manifest directory')
        # Existing directories have an explicit signer ACL. New directories get a signer group.
        if subprocess.call(['/usr/sbin/runuser', '-u', 'weekglass-ota', '--', '/usr/bin/test', '-w', str(path)]):
            os.chown(str(path), 0, gid)
            os.chmod(str(path), 0o775)
        dirs.append(path)
    config = ('[Service]\nReadWritePaths=\nReadWritePaths=' + ' '.join(map(str, dirs)) + '\n').encode()
    DROP.parent.mkdir(exist_ok=True)
    if not DROP.is_file() or DROP.read_bytes() != config:
        local_write(DROP, config, 0o644, 0)
        control('/usr/bin/systemctl', 'daemon-reload')
    actual = control('/usr/bin/systemctl', 'show', UNIT, '-p', 'ReadWritePaths').decode().strip()
    require(set(actual.partition('=')[2].split()) == set(map(str, dirs)), 'Unexpected signer write scope')


def ref(module, name, item):
    require(re.fullmatch(r'objects/[0-9a-f]{2}/[0-9a-f]{64}|manifests/android-arm64/stable/[1-9][0-9]*/[0-9a-f]{64}\.json',name), 'Invalid Android object path')
    sha, size = item['sha256'], item['size']
    require(type(size) is int and 0 < size <= 256*1024**2 and re.fullmatch('[a-f0-9]{64}',sha), 'Invalid file descriptor')
    if name.startswith('objects/'):
        require(name == 'objects/{}/{}'.format(sha[:2], sha), 'Object name mismatch')
    else:
        require(name.endswith('/' + sha + '.json'), 'Manifest name mismatch')
    return module.child(ROOT, name)


def object_action(module, action, request):
    name, item = request['name'], request['file']
    target = ref(module, name, item)
    if target.is_file():
        require(target.stat().st_size == item['size'] and module.digest(module.read(target, item['size'])) == item['sha256'], 'Existing immutable differs')
        return {'present': True}
    if action == 'have':
        return {'present': False}
    require(shutil.disk_usage(str(ROOT)).free - item['size'] >= 6*1024**3, 'Preserve server free-space reserve')
    body = sys.stdin.buffer.read(item['size']+1)
    require(len(body) == item['size'] and module.digest(body) == item['sha256'], 'Incoming immutable differs')
    target.parent.mkdir(mode=0o755, exist_ok=True)
    module.atomic(target, body, immutable=True)
    return {'stored': True}


def check_or_activate(module, action, request):
    control('/usr/bin/systemctl', 'is-active', '--quiet', 'weekglass-ota-renew.timer')
    now = datetime.now(timezone.utc)
    approval, selected, routes = module.state(ROOT, CFG, module.PIN, now)
    if action == 'check':
        return {'protocol': module.SERVICE_PROTOCOL, 'lanes': selected,
                'heads': {k: {'sha256': module.digest(r[1]), 'size': len(r[1])} for k,r in routes.items()}}
    expected, candidate = request['expected'], request['candidate']
    legacy = request['legacy']
    module.approved_identity(candidate, 'canonical')
    require(selected['legacy-53'] == legacy, 'Bridge approval changed')
    if selected['canonical'] == candidate and 'next_canonical' not in approval:
        writable_builds(module, [53, candidate['build']])
        return {'already_active': True}
    require(approval['lanes']['canonical'] == expected and
            approval.get('next_canonical', candidate) == candidate, 'Canonical approval changed')
    require(candidate['build'] > expected['build'] and
            tuple(map(int, candidate['version'].split('.'))) > tuple(map(int, expected['version'].split('.'))),
            'Both Android build and version must advance')
    raw = base64.b64decode(request['head'], validate=True)
    _, _, h, m = module.release(ROOT, module.PIN, 'canonical', now, candidate, raw=raw)
    require(now < min(module.parse(h['expires_at']), module.parse(m['expires_at'])), 'Candidate expired')
    require(len(m['files']) == 1 and m['files'][0]['path'] == 'weekglacier.apk', 'Expected one signed Android APK')
    gid = grp.getgrnam('weekglass-ota').gr_gid
    path = CFG / 'approval.json'
    def approve(v):
        local_write(path, module.as_json(v) + b'\n', 0o440, gid)
    # Either signed canonical head can renew if interrupted across the two atomic renames.
    writable_builds(module, [53, expected['build'], candidate['build']])
    pending = dict(approval, next_canonical=candidate)
    if pending != approval:
        approve(pending)
    if selected['canonical'] != candidate:
        module.atomic(module.child(ROOT, HEAD), raw, immutable=False)
    final = dict(approval)
    final.pop('next_canonical', None)
    final['lanes'] = dict(final['lanes'], canonical=candidate)
    approve(final)
    writable_builds(module, [53, candidate['build']])
    post = module.state(ROOT, CFG, module.PIN, now)[1]
    require(post == final['lanes'], 'Post-publication approval mismatch')
    return {'approved': post, 'legacy_unchanged': True}


def main():
    action = sys.argv[1]
    require(os.geteuid() == 0, 'Existing WeekGlacier host maintenance access is required')
    request = json.loads(base64.b64decode(sys.argv[2],validate=True).decode()) if len(sys.argv)>2 else {}
    if action == 'install':
        return install(sys.stdin.buffer.read(32769))
    module = service()
    with (ROOT / '.publish.lock').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action in ('have','put'):
            return object_action(module, action, request)
        require(action in ('check','activate'), 'Unknown Android operation')
        return check_or_activate(module, action, request)


if __name__ == '__main__':
    print(json.dumps(main()))
