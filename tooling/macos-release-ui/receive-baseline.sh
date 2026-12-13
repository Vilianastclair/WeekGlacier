#!/usr/bin/env bash
set -euo pipefail
root="$RUNNER_TEMP/baseline-preview"
script="tooling/macos-release-ui/preview_bridge.py"
route="$(python3 - "$root/request.json" <<'PY'
import json,re,sys
p=json.load(open(sys.argv[1]))['proof']
assert re.fullmatch('[0-9a-f]{64}',p)
print('/_weekglacier-macos-preview/'+p[:32]+'/WeekGlacier.dmg')
PY
)"
stop() {
  if [[ -s "$root/pid" ]]; then sudo -n kill -TERM "$(cat "$root/pid")" || true; fi
  for i in {1..30}; do [[ -e "$root/pid" ]] || break; sleep 1; done
}
trap stop EXIT
sudo -n /usr/bin/python3 "$script" run "$root" > "$RUNNER_TEMP/baseline-bridge.log" 2>&1 &
for i in {1..20}; do [[ ! -s "$root/pid" ]] || break; sleep 1; done
[[ -s "$root/pid" ]]
mkdir -p "$RUNNER_TEMP/image"
for i in {1..50}; do
  if curl --silent --fail --noproxy '*' --max-time 50 "https://cloud.viliana.cn$route" -o "$RUNNER_TEMP/image/download.tmp"; then
    echo 'd6eb12b03f2fa40e4c0fbd7adef88a9c5708f484b650f35d8357cb8386d12618  download.tmp' | (cd "$RUNNER_TEMP/image" && shasum -a 256 --check --status)
    mv "$RUNNER_TEMP/image/download.tmp" "$RUNNER_TEMP/image/WeekGlacier-macOS-arm64-1.2.4.dmg"
    exit 0
  fi
  sleep 4
done
echo 'Protected baseline transfer timed out'
exit 1
