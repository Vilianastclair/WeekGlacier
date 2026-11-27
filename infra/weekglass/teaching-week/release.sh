#!/usr/bin/env bash
set -eu -o pipefail
stage=$(cd "$(dirname "$0")" && pwd -P)
[[ "$stage" == /srv/weekglass/releases/teaching-week-* ]]
cd "$stage"
base=weekglass-api:schedule-20261118-macos1
compose=/srv/weekglass
source_commit=$(cat source-commit)
[[ "$source_commit" =~ ^[0-9a-f]{40}$ ]]
candidate="weekglass-api:teaching-week-${source_commit:0:12}"
old_id=$(docker image inspect --format '{{.Id}}' "$base")
prepare() (
  set -eu
  if docker image inspect "$candidate" >/dev/null 2>&1; then
    test "$(docker image inspect --format '{{index .Config.Labels "cn.viliana.weekglass.commit"}}' "$candidate")" = "$source_commit"
    test "$(docker image inspect --format '{{index .Config.Labels "cn.viliana.weekglass.base"}}' "$candidate")" = "$old_id"
    return
  fi
  test "$(docker inspect --format '{{.Image}}' weekglass-api-1)" = "$old_id"
  context=$(mktemp -d "$stage/build.XXXXXX")
  trap 'rm -rf -- "$context"' EXIT
  mkdir -p "$context/after"
  cp -R after/. "$context/after/"
  while read -r kind file; do
    [[ "$file" =~ ^(runtime/weekglass_server/[a-zA-Z0-9_]+\.py|contracts/sync-v1\.openapi\.json)$ ]]
    if [[ "$kind" == M ]]; then
      docker cp "weekglass-api-1:/app/$file" "$context/current"
      python3 -c "from pathlib import Path;import sys; norm=lambda p:Path(p).read_bytes().replace(b'\r\n',b'\n'); assert norm(sys.argv[1])==norm(sys.argv[2]),'Running API source differs: '+sys.argv[2]" "$context/current" "before/$file"
    else
      [[ "$kind" == A ]]; docker exec weekglass-api-1 test ! -e "/app/$file"
    fi
  done < paths
  cat > "$context/Dockerfile" <<EOF
FROM $base
LABEL cn.viliana.weekglass.base="$old_id" cn.viliana.weekglass.commit="$source_commit"
COPY after/ /app/
EOF
  docker build --pull=false --network none -t "$candidate" "$context"
)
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
  prepare) prepare;;
  deploy)
    exec 9>/srv/weekglass/releases/.calendar-api-deploy.lock; flock -x 9
    healthy "$base"; prepare
    switch_image "$base" "$candidate"
    if api && healthy "$candidate" && curl -fsS --max-time 5 https://cloud.viliana.cn/v1/server-info | grep -q 'teaching_terms'; then
      echo 'Calendar API serving teaching weeks'
    else
      switch_image "$candidate" "$base"; api; healthy "$base"; echo 'Previous API restored' >&2; exit 1
    fi;;
  rollback)
    exec 9>/srv/weekglass/releases/.calendar-api-deploy.lock; flock -x 9
    switch_image "$candidate" "$base"; api; healthy "$base";;
  *) exit 2;;
esac
