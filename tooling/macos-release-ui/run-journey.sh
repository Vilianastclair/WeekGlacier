#!/usr/bin/env bash
set -euo pipefail
w="$RUNNER_TEMP/ordinary-ui"; root="$w/account"; P="$RUNNER_TEMP/preview"; fixture="tooling/macos-release-ui"
app="$HOME/Applications/WeekGlacierJourney/WeekGlacier.app"
py="$w/env/bin/python"
"$py" -m playwright install chromium
mkdir "$root"
"$py" "$fixture/account_fixture.py" "$root" > "$w/account-fixture.status" 2>&1 & account=$!
bridge_started=0
restore_route() {
  if [[ -s "$P/pid" ]]; then sudo -n kill -TERM "$(cat "$P/pid")"; fi
  for ((i=0;i<40;i++)); do [[ -e "$P/pid" ]] || break; sleep .25; done
  [[ ! -e "$P/pid" ]]
}
finish() {
    rc=$?
    if ((bridge_started)); then
      restore_route || rc=1
      for _ in {1..12};do
        ip="$(curl --noproxy '*' -sS --max-time 5 -o /dev/null -w '%{remote_ip}' https://cloud.viliana.cn/ || true)"
        [[ "$ip" == "$(cat "$P/edge-ip")" ]] && break
        sleep 1
      done
    fi
    touch "$root/finish"
    if [[ ! -e "$root/registered" && ! -e "$root/subject.json" ]]; then kill "$account" 2>/dev/null || true; fi
    wait "$account" || true; cat "$w/account-fixture.status"
    if [[ ! -f "$root/profile-a" && -d "$w/testSignedInBaseline.xcresult" ]]; then
      xcrun xcresulttool export attachments --path "$w/testSignedInBaseline.xcresult" --output-path "$w/baseline-fail-images" || true
      "$py" - "$w/baseline-fail-images" "$root" <<'PY' || true
import json,pathlib,shutil,sys
d=pathlib.Path(sys.argv[1]); r=pathlib.Path(sys.argv[2])
if (d/'manifest.json').is_file():
  records=json.loads((d/'manifest.json').read_text())
  for label,out in [('WeekGlacier-baseline-fail','baseline-fail.png'),('WeekGlacier-screen-fail','screen-fail.png')]:
    imgs=[a['exportedFileName'] for t in records for a in t.get('attachments',[]) if a.get('suggestedHumanReadableName','').startswith(label) and a.get('exportedFileName','').endswith('.png')]
    if imgs: shutil.copyfile(d/imgs[0], r/out)
PY
    fi
    if [[ -f "$root/profile-a" && -f "$root/planner.json" ]];then
      "$py" - "$root" <<'PY'
import json,os,pathlib,sys
r=pathlib.Path(sys.argv[1])
(r/'baseline.json').write_text(json.dumps(dict(build=int(os.environ['BASELINE'].split('+')[1]),disposable_registration=(r/'registered').exists(),official_account_response=True,normal_calendar_event_saved=True,appearance='light',account_cleanup='separate server receipt'),indent=2))
PY
    fi
    exit "$rc"
}
trap finish EXIT
ui() {
    local stage=$1
    echo "Checking $stage"
    if ! xcodebuild -resultBundlePath "$w/$stage.xcresult" -project "$w/Journey.xcodeproj" -scheme Journey -destination 'platform=macOS,arch=arm64' -derivedDataPath "$w/Derived" -parallel-testing-enabled NO "-only-testing:JourneyTests/JourneyTests/$stage" test-without-building > "$w/$stage.out" 2>&1; then
         # Raw XCTest output stays on the isolated Mac. Only known diagnostic labels leave.
         "$py" - "$w/$stage.out" <<'PY'
from pathlib import Path
import re,sys
log=Path(sys.argv[1]).read_text(errors='replace')
for line in log.splitlines():
  if 'WG_DIAG ' in line:print(re.sub(r'[^a-zA-Z0-9 _.=-]','',line.split('WG_DIAG ',1)[1])[:120])
for text in ['Unexpected local response','Local fixture did not acknowledge','Missing visible control','NoOfficialBrowserWindow','The browser did not expose','No protected account label','Failed to get matching snapshot','not permitted','not running','ProtectedAccountLabel','No suitable network path','unexpectedly exited','not authorized for automation','denied']:
  if text in log:print('Test evidence:',text)
PY
         echo "Stopped at $stage"
         return 1
    fi
}
wait_file() { local n=$1; shift
    for ((i=0;i<n;i++)); do
      [[ -e "$1" ]] && return 0
      [[ ! -e "$root/failure" ]] || { echo 'Disposable fixture stopped'; return 1; }
      sleep 1
    done; echo "Timeout: $(basename "$1")" >&2;return 1
}
wait_file 10 "$root/listening"
ui testStartSignIn
touch "$root/browser-permitted"
wait_file 85 "$root/registered"
ui testSignedInBaseline
[[ -e "$root/profile-a" ]]
"$py" "$fixture/planner_state.py" baseline "$root/planner.json"
date -u +%FT%TZ > "$root/baseline-time"
touch "$root/baseline-ready"
wait_file 180 "$root/delivery-request-sent"
# Enrollment is already complete and the old app has quit. Only the update now uses the private transport.
sudo -n /usr/bin/python3 "$fixture/preview_bridge.py" run "$P" > "$w/transport.status" 2>&1 & bridge_started=1
wait_file 15 "$P/pid"
feed="$w/private-appcast.xml"; matched=0
for ((i=0;i<40;i++));do
   if curl --noproxy '*' -fsS --max-time 6 https://cloud.viliana.cn/updates/weekglacier/macos/arm64/appcast.xml -o "$feed" 2>/dev/null &&
      "$py" -c 'import sys,xml.etree.ElementTree as E;assert any(x.tag.rsplit("}",1)[-1]=="version" and x.text==sys.argv[2] for x in E.parse(sys.argv[1]).iter())' "$feed" "${SUCCESSOR##*+}" 2>/dev/null;then matched=1;break;fi
   sleep 3
done
[[ "$matched" == 1 ]] || { echo 'No authorized private successor available';exit 1; }
"$w/observe" "$app" "$root" "${BASELINE##*+}" "${SUCCESSOR##*+}" & observer=$!
wait_file 25 "$root/old-started"
ui testRestartChoices
wait "$observer"
restore_route;bridge_started=0
actual="$(curl --noproxy '*' -sS --max-time 15 -o /dev/null -w '%{remote_ip}' https://cloud.viliana.cn/)"
[[ "$actual" != 127.* && "$actual" == "$(cat "$P/edge-ip")" ]]
codesign --verify --deep --strict -R '=identifier "com.viliana.weekglacier" and certificate leaf = H"942A2793EB98F519A4D23E5626C96D2EED0FA03C"' "$app"
cdhash="$(codesign -dvvv "$app/Contents/XPCServices/WeekGlacierAccount.xpc" 2>&1 | sed -n 's/^CDHash=//p')"
[[ "$cdhash" == "62be6f61cbdfeb27ed445d584740f22571b236cb" ]]
ui testRelaunchedPlanner
[[ -e "$root/profile-b" ]]
export_image() {
  local stage=$1 label=$2 file=$3
  xcrun xcresulttool export attachments --path "$w/$stage.xcresult" --output-path "$w/$stage-images"
  "$py" - "$w/$stage-images" "$root/$file" "$label" <<'PY'
import json,pathlib,shutil,sys
d=pathlib.Path(sys.argv[1]);records=json.loads((d/'manifest.json').read_text())
images=[a['exportedFileName'] for t in records for a in t.get('attachments',[]) if a.get('suggestedHumanReadableName','').startswith(sys.argv[3]) and a.get('exportedFileName','').endswith('.png')]
assert len(images)==1 and pathlib.Path(images[0]).name==images[0]
shutil.copyfile(d/images[0],sys.argv[2])
PY
}
export_image testRestartChoices WeekGlacier-ready-to-restart restart-prompt.png
export_image testRelaunchedPlanner WeekGlacier-successor-planner successor.png
"$py" "$fixture/planner_state.py" compare "$root/planner.json"
date -u +%FT%TZ > "$root/successor-time"
touch "$root/finish";wait "$account"
"$py" - "$root" <<'PY'
import json,os,pathlib,sys
r=pathlib.Path(sys.argv[1]);p=json.loads((r/'processes.json').read_text())
p.update(schema=1,candidate_run=int(os.environ['CANDIDATE_RUN']),journey_run=int(os.environ['GITHUB_RUN_ID']),arch='arm64',application='com.viliana.weekglacier',source_version=os.environ['BASELINE'].split('+')[0],successor_version=os.environ['SUCCESSOR'].split('+')[0],update_format='dmg',sparkle_relaunch=True,planner_visible=True,event_preserved=True,appearance_preserved=True,authorization_after_upgrade='none',protected_request='/v1/me/account',baseline_label=True,successor_label=True,registered_once=True,account_cleanup="separate server receipt",first_observation_utc=(r/'baseline-time').read_text().strip(),second_observation_utc=(r/'successor-time').read_text().strip(),restart_prompt='automatic',postpone_kept_process=True,reopened_from_settings=True)
p.update(previousBuild=p['source_build'],build=p['installed_build'],previousPid=p['old_pid'],pid=p['new_pid'],schedule=True,appearance=True,plannerFrame=True,authentication='existingKeychain',fileKeychain=True,sameAccountAndDevice=True,authenticatedAccountRequest=True,credentialOwner='com.viliana.weekglacier.account',deviceEvidence='same installation UUID as initial PKCE; server grant identities checked by signed vault on refresh')
(r/'update-result.json').write_text(json.dumps(p,indent=2)+'\n')
PY
