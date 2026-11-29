#!/usr/bin/python3
"""Python 3.6 compatible: refresh only already-approved signed Android metadata."""
import argparse
import base64
import fcntl
import hashlib
import json
import os
import re
import stat
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

PIN = base64.b64decode('vukSlMLxWC+lZjX2higLCnPrgI1u9+Y5DIa6cS7PDLE=')
ROOT = Path('/srv/weekglass/updates/weekglacier/v1')
CFG = Path('/etc/weekglass-ota-renew')
LANES = ('legacy-53', 'canonical')
SERVICE_PROTOCOL = 2
HEAD_DIR = 'channel-variants/android-arm64/stable'
MAN_DIR = 'manifests/android-arm64/stable'
MAX = 4194304
UTC = timezone.utc


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def as_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def encode(value):
    return base64.b64encode(value).decode('ascii')


def decode(value):
    return base64.b64decode(value, validate=True)


def timestamp(value):
    return value.isoformat().replace('+00:00', 'Z')


def parse(value):
    require(re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z', value), 'Non-UTC timestamp')
    fmt = '%Y-%m-%dT%H:%M:%S' + ('.%f' if '.' in value else '') + 'Z'
    return datetime.strptime(value, fmt).replace(tzinfo=UTC)


def read(path, limit):
    with path.open('rb') as source:
        data = source.read(limit + 1)
    require(len(data) <= limit, 'Oversized input')
    return data


def child(root, name):
    result = root
    for part in name.split('/'):
        require(part not in ('', '.', '..'), 'Invalid store path')
        result = result / part
        require(not result.is_symlink(), 'Symlink in public store')
    return result


def unwrap(blob, pin, kind, build, version, now, days):
    wrapper = json.loads(blob.decode('utf-8'))
    require(wrapper['format'] == 1 and wrapper['key_id'] == digest(pin), 'Unexpected signing identity')
    raw = decode(wrapper['signed'])
    Ed25519PublicKey.from_public_bytes(pin).verify(decode(wrapper['signature']), raw)
    body = json.loads(raw.decode('utf-8'))
    require((body['schema'], body.get('kind'), body['product'], body['platform'], body['channel'],
             body['build'], body['version']) ==
            (1, kind, 'weekglacier', 'android-arm64', 'stable', build, version), 'Wrong lane or version')
    sent, expiry = parse(body['generated_at']), parse(body['expires_at'])
    require(sent <= now + timedelta(minutes=5) and sent < expiry <= sent + timedelta(days=days),
            'Invalid signed time window')
    return body


def wrap(body, private, pin):
    raw = as_json(body)
    return as_json({'format': 1, 'key_id': digest(pin), 'signed': encode(raw),
                    'signature': encode(private.sign(raw))}) + b'\n'


def identity(head, manifest):
    dates = {'generated_at', 'expires_at'}
    fields = [{k: v for k, v in head.items() if k not in dates | {'manifest'}},
              {k: v for k, v in manifest.items() if k not in dates}]
    return {'build': head['build'], 'version': head['version'], 'payload_sha256': digest(as_json(fields))}


def approved_identity(value, lane):
    build, version = value['build'], value['version']
    require(type(build) is int and 0 < build <= 2100000000 and
            re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', version) and
            re.fullmatch('[a-f0-9]{64}', value['payload_sha256']), 'Invalid approved release')
    if lane == 'legacy-53':
        require((build, version) == (53, '0.22.4'), 'Unexpected legacy release')
    else:
        require(build > 53, 'Canonical build must follow the bridge')
    return build, version


def release(root, pin, lane, now, approved, raw=None):
    build, version = approved_identity(approved, lane)
    name = HEAD_DIR + '/' + lane + '.json'
    if raw is None:
        raw = read(child(root, name), 16384)
    h = unwrap(raw, pin, 'weekglacier-channel', build, version, now, 7)
    d = h['manifest']
    sha = d['sha256']
    require(re.fullmatch('[a-f0-9]{64}', sha) and type(d['size']) is int and 0 < d['size'] <= MAX
            and d['path'] == '{}/{}/{}.json'.format(MAN_DIR, build, sha), 'Bad manifest descriptor')
    manifest = read(child(root, d['path']), d['size'])
    require(len(manifest) == d['size'] and digest(manifest) == sha, 'Manifest hash mismatch')
    m = unwrap(manifest, pin, None, build, version, now, 31)
    require(parse(m['expires_at']) >= parse(h['expires_at']), 'Manifest expires before head')
    for file in m['files']:
        for obj in [file['full']] + file['patches']:
            obj_sha = obj['sha256']
            require(re.fullmatch('[a-f0-9]{64}', obj_sha), 'Invalid object descriptor')
            path = child(root, 'objects/{}/{}'.format(obj_sha[:2], obj_sha))
            info = path.stat()
            require(stat.S_ISREG(info.st_mode) and info.st_size == obj['size'], 'Referenced object not available')
    require(identity(h, m) == approved, "Unapproved payload in " + lane)
    return name, raw, h, m


def atomic(path, data, immutable):
    fd, name = tempfile.mkstemp(prefix='.weekglacier-renew-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'wb') as dst:
            os.fchmod(dst.fileno(), 0o644)
            dst.write(data)
            dst.flush()
            os.fsync(dst.fileno())
        if immutable:
            try:
                os.link(name, str(path))
            except FileExistsError:
                require(read(path, len(data)) == data, 'Refusing to overwrite immutable manifest')
        else:
            os.replace(name, str(path))
        parent = os.open(str(path.parent), os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def state(root, cfg, pin, now):
    approval = json.loads(read(cfg / 'approval.json', 16384).decode('utf-8'))
    require(approval['schema'] == 1 and approval['key_id'] == digest(pin)
            and set(approval['lanes']) == set(LANES), 'Invalid approval')
    selected = dict(approval['lanes'])
    if 'next_canonical' in approval:
        pending = approval['next_canonical']
        approved_identity(pending, 'canonical')
        require(pending['build'] > selected['canonical']['build'], 'Invalid transition')
        raw = read(child(root, HEAD_DIR + '/canonical.json'), 16384)
        # Identity selection never grants trust: release() verifies both Ed25519 envelopes.
        if json.loads(decode(json.loads(raw.decode('utf-8'))['signed']).decode('utf-8'))['build'] == pending['build']:
            selected['canonical'] = pending
    releases = {lane: release(root, pin, lane, now, selected[lane]) for lane in LANES}
    return approval, selected, releases


def run(root, cfg, pin, now, check=False, force=False):
    with child(root, '.publish.lock').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        approval, selected, releases = state(root, cfg, pin, now)
        if check or (not force and all(parse(h['expires_at']) > now + timedelta(days=4)
                                      for _, _, h, _ in releases.values())):
            return {'status': 'checked' if check else 'not-due',
                    'expires': {lane: item[2]['expires_at'] for lane, item in releases.items()}}
        p = cfg / 'key.pem'
        require(not p.is_symlink() and stat.S_IMODE(p.stat().st_mode) & 0o077 == 0, 'Key must be private to signer')
        private = serialization.load_pem_private_key(read(p, 16384), password=None)
        require(isinstance(private, Ed25519PrivateKey) and private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw) == pin, 'Wrong private signing key')
        manifests, heads = {}, {}
        head_expiry = timestamp(now + timedelta(days=7))
        for lane, (name, old_raw, old_h, old_m) in releases.items():
            require(parse(old_h['expires_at']) < parse(head_expiry), 'Proposed expiry would not extend head')
            h, m = dict(old_h), dict(old_m)
            m.update(generated_at=timestamp(now), expires_at=timestamp(now + timedelta(days=30)))
            raw_m = wrap(m, private, pin)
            sha = digest(raw_m)
            new_name = '{}/{}/{}.json'.format(MAN_DIR, h['build'], sha)
            h.update(generated_at=timestamp(now), expires_at=head_expiry,
                     manifest={'path': new_name, 'sha256': sha, 'size': len(raw_m)})
            require(identity(h, m) == selected[lane], 'Renewal changed payload')
            heads[name] = wrap(h, private, pin)
            manifests[new_name] = raw_m
        for name, data in manifests.items():
            atomic(child(root, name), data, immutable=True)
        for name, old_raw, _, _ in releases.values():
            require(read(child(root, name), 16384) == old_raw, 'Concurrent publish changed the head')
        for name, data in heads.items():
            atomic(child(root, name), data, immutable=False)
        for lane in LANES:
            name, raw, h, m = release(root, pin, lane, now, selected[lane])
            require(raw == heads[name] and identity(h, m) == selected[lane],
                    'Local post-publication verification failed')
        return {'status': 'renewed', 'expires': head_expiry}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--force', action='store_true')
    opt = parser.parse_args()
    print(json.dumps(run(ROOT, CFG, PIN, datetime.now(UTC), opt.check, opt.force), sort_keys=True))
