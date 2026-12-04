#!/usr/bin/env bash
set -eu -o pipefail
stage=/srv/weekglass/releases/macos-platform-20261126
cd "$stage"
base=weekglass-api:schedule-20261118
candidate=weekglass-api:schedule-20261118-macos1
compose=/srv/weekglass
old_id=$(docker image inspect --format '{{.Id}}' "$base")
new_image() {
  if docker image inspect "$candidate" >/dev/null 2>&1; then
    test "$(docker image inspect --format '{{index .Config.Labels "cn.viliana.weekglass.base"}}' "$candidate")" = "$old_id"
    return
  fi
  test "$(docker inspect --format '{{.Image}}' weekglass-api-1)" = "$old_id"
  context=$(mktemp -d "$stage/build.XXXXXX")
  trap 'rm -rf -- "$context"' EXIT
  mkdir -p "$context/server/runtime/weekglass_server" "$context/server/contracts"
  for name in auth protocol owner_pages console_pages; do
    docker cp "weekglass-api-1:/app/runtime/weekglass_server/$name.py" "$context/server/runtime/weekglass_server/"
  done
  docker cp weekglass-api-1:/app/contracts/sync-v1.openapi.json "$context/server/contracts/"
  python3 - "$context/server" <<'PY'
import pathlib,sys
for f in pathlib.Path(sys.argv[1]).rglob('*'):
 if f.is_file():
  raw=f.read_bytes()
  if b'\r\n' in raw: f.write_bytes(raw.replace(b'\r\n',b'\n'))
PY
  (cd "$context" && patch --batch --forward --fuzz=0 -p1 < "$stage/platform.patch")
  printf 'FROM %s\nLABEL cn.viliana.weekglass.base="%s"\nCOPY server/runtime/weekglass_server/ /app/runtime/weekglass_server/\nCOPY server/contracts/ /app/contracts/\n' "$base" "$old_id" > "$context/Dockerfile"
  docker build --network none --pull=false -t "$candidate" "$context"
}
api() {
  (cd "$compose" && docker compose --env-file .env --env-file waffo-live.env --env-file smtp.env -f compose.deploy.json -f compose.waffo-live.json -f compose.smtp.json up -d --no-deps --no-build --pull never api)
}
switch_image() {
  python3 - "$1" "$2" <<'PY'
import os, stat, sys, tempfile
path='/srv/weekglass/waffo-live.env'
def setting(tag): return b'WEEKGLASS_WAFFO_LIVE_IMAGE=' + tag.encode()
with open(path, 'rb') as f: data=f.read(); file_stat=os.fstat(f.fileno())
old,new=map(setting,sys.argv[1:])
lines=data.splitlines(True)
hits=[i for i,x in enumerate(lines) if x.startswith(b'WEEKGLASS_WAFFO_LIVE_IMAGE=')]
if len(hits)!=1 or lines[hits[0]].rstrip(b'\r\n')!=old: raise SystemExit('current approved image changed')
lines[hits[0]]=lines[hits[0]].replace(old,new,1)
fd, tmp=tempfile.mkstemp(dir=os.path.dirname(path))
try:
 with os.fdopen(fd,'wb') as f:
  os.fchown(f.fileno(),file_stat.st_uid,file_stat.st_gid); os.fchmod(f.fileno(),stat.S_IMODE(file_stat.st_mode))
  f.writelines(lines); f.flush(); os.fsync(f.fileno())
 os.replace(tmp,path)
finally:
 if os.path.exists(tmp): os.unlink(tmp)
PY
}
healthy() {
  local image="$1" t
  for t in {1..32}; do
    if [[ "$(docker inspect --format '{{.Config.Image}}' weekglass-api-1)" == "$image" ]] &&
       docker exec weekglass-api-1 python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz',timeout=2)" >/dev/null 2>&1 &&
       curl -fsS --max-time 4 https://cloud.viliana.cn/healthz >/dev/null &&
       curl -fsS --max-time 4 https://cloud.viliana.cn:8443/healthz >/dev/null; then return 0; fi
    sleep 1
  done
  return 1
}
case "${1-}" in
  prepare)
    new_image
    docker run --rm --network none --entrypoint python "$candidate" -c "import ast,json,pathlib; p=pathlib.Path('/app/runtime/weekglass_server'); [ast.parse((p/(n+'.py')).read_text()) for n in ('auth','protocol','owner_pages','console_pages')]; spec=json.loads(pathlib.Path('/app/contracts/sync-v1.openapi.json').read_text()); assert set(spec['components']['schemas']['DeviceInput']['properties']['platform']['enum'])=={'windows','android','macos'}"
    ;;
  deploy)
    exec 9>"$stage/api-deploy.lock"; flock -x 9
    healthy "$base"; docker image inspect "$candidate" >/dev/null
    switch_image "$base" "$candidate"
    if api && healthy "$candidate"; then echo 'WeekGlass API and both public health routes ready'; else switch_image "$candidate" "$base"; api; healthy "$base"; echo 'restored prior WeekGlass image' >&2; exit 1; fi
    ;;
  rollback)
    exec 9>"$stage/api-deploy.lock"; flock -x 9
    switch_image "$candidate" "$base"; api; healthy "$base";;
  *) exit 2;;
esac
