#!/usr/bin/env bash
# A differently signed or rebuilt vault would have a new Keychain partition.
set -euo pipefail
arch="${1:?}"; case "$arch" in arm64|x64);; *) exit 2;; esac
root="$(cd "$(dirname "$0")/../.." && pwd -P)"
dir="${RUNNER_TEMP:?}/weekglacier-signing"; mkdir -p "$dir/frozen"
config="$root/tooling/macos-account/frozen-components.json"
read_field(){ /usr/bin/plutil -extract "$arch.$1" raw -o - "$config"; }
# The helper already ships inside the public DMG. Pin its signed DMG, then
# verify application, bundle identifier, leaf and exact helper code directory.
[[ "${GITHUB_REPOSITORY:?}" == Vilianastclair/WeekGlacier && "$GITHUB_REF_NAME" == ci/macos-validation ]]
case "$arch" in
  arm64) digest=d6eb12b03f2fa40e4c0fbd7adef88a9c5708f484b650f35d8357cb8386d12618; cpu=arm64 ;;
  x64) digest=573d0c05b7335dcecde2a619c654b821b39e1afbf29b9911456519e48b32d7d5; cpu=x86_64 ;;
esac
name="WeekGlacier-macOS-$arch-1.2.4.dmg"
gh release download v1.2.4 -R "$GITHUB_REPOSITORY" --pattern "$name" --dir "$dir/frozen"
cd "$dir/frozen"
printf '%s  %s\n' "$digest" "$name" | shasum -a 256 --check --status
mkdir mount
hdiutil attach -readonly -nobrowse -mountpoint "$PWD/mount" "$name"
trap 'hdiutil detach "$PWD/mount"' EXIT
app="$PWD/mount/WeekGlacier.app"
codesign --verify --strict --deep -R "=identifier \"com.viliana.weekglacier\" and certificate leaf = H\"$(read_field signer)\"" "$app"
[[ "$(plutil -extract CFBundleVersion raw -o - "$app/Contents/Info.plist")" == 79 ]]
[[ "$(lipo -archs "$app/Contents/MacOS/WeekGlacier")" == "$cpu" ]]
verify_vault(){
  codesign --verify --strict --deep -R "=identifier \"$(read_field identifier)\" and certificate leaf = H\"$(read_field signer)\"" "$1"
  [[ "$(codesign -dvvv "$1" 2>&1 | sed -n 's/^CDHash=//p')" == "$(read_field cdhashes.0)" ]]
  [[ "$(lipo -archs "$1/Contents/MacOS/WeekGlacierAccount")" == "$cpu" ]]
}
source="$app/Contents/XPCServices/WeekGlacierAccount.xpc"
verify_vault "$source"
ditto "$source" "$dir/WeekGlacierAccount.xpc"
verify_vault "$dir/WeekGlacierAccount.xpc"
