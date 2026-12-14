#!/usr/bin/env bash
# Each signing input has exactly the sealed Mach-O, bundle metadata, resource
# envelope, entitlements and designated requirement; never a private key.
set -euo pipefail
mode="$1"; key="$2"
root="$(cd "$(dirname "$0")/../.." && pwd -P)"
leaf=942A2793EB98F519A4D23E5626C96D2EED0FA03C
cpu="$(uname -m)"; case "$cpu" in arm64) arch=arm64 ;; x86_64) arch=x64 ;; *) exit 2 ;; esac
stage="$RUNNER_TEMP/weekglacier-signing"
mkdir -p "$stage"
case "$key" in
  app-a-"$arch") app="$stage/A/WeekGlacier.app"; target=WeekGlacier; id=com.viliana.weekglacier; selected="$(python3 "$root/tooling/macos-account/version.py" a)" ;;
  app-b-arm64) [[ "$arch" == arm64 ]]; app="$stage/B/WeekGlacier.app"; target=WeekGlacier; id=com.viliana.weekglacier; selected="$(python3 "$root/tooling/macos-account/version.py" b)" ;;
  *) echo 'Unexpected native signing key' >&2; exit 2 ;;
esac
version="${selected%+*}"; build="${selected##*+}"
binary="$app/Contents/MacOS/$target"; req="$stage/request-$key"
rule="identifier \"$id\" and certificate leaf = H\"$leaf\""
if [[ "$mode" == seal ]]; then
  helper="$stage/WeekGlacierAccount.xpc"
  codesign --verify --strict -R "=identifier \"com.viliana.weekglacier.account\" and certificate leaf = H\"$leaf\"" "$helper"
  cd "$root/apps/client"
  public="$(plutil -extract public_ed_key raw -o - "$root/tooling/macos-update.json")"
  url="$(plutil -extract "$arch" raw -o - "$root/tooling/macos-update.json")"
  cfg="$stage/$key.xcconfig"
  { printf 'ARCHS = %s\nCODE_SIGN_INJECT_BASE_ENTITLEMENTS = NO\n' "$cpu"
    printf 'WG_MAC_UPDATE_FEED_URL = https:/$()/%s\n' "${url#https://}"
    printf 'WG_MAC_UPDATE_PUBLIC_KEY = %s\n' "$public"
  } > "$cfg"
  flutter --suppress-analytics pub get --enforce-lockfile
  XCODE_XCCONFIG_FILE="$cfg" flutter --suppress-analytics build macos --release --no-pub --build-name "$version" --build-number "$build" --dart-define="WEEKGLACIER_RELEASE_VERSION=$version" --dart-define="WEEKGLACIER_RELEASE_BUILD=$build" --dart-define="WEEKGLASS_RELEASE_VERSION=$version" --dart-define="WEEKGLASS_RELEASE_BUILD=$build"
  mkdir -p "$(dirname "$app")"; ditto "$PWD/build/macos/Build/Products/Release/WeekGlacier.app" "$app"
  mkdir -p "$app/Contents/XPCServices"
  ditto "$helper" "$app/Contents/XPCServices/WeekGlacierAccount.xpc"
  ditto "${WEEKGLACIER_MAC_COURSE_RUNTIME_DIR:-${WEEKGLASS_MAC_COURSE_RUNTIME_DIR:?}}" "$app/Contents/Resources/course_adapter"
  codesign --display --entitlements - --xml "$app" > "$stage/$key.entitlements"
  if /usr/libexec/PlistBuddy -c 'Print :com.apple.security.get-task-allow' "$stage/$key.entitlements" >/dev/null 2>&1; then
    /usr/libexec/PlistBuddy -c 'Delete :com.apple.security.get-task-allow' "$stage/$key.entitlements"
  fi
  codesign --force --sign - --timestamp=none --entitlements "$stage/$key.entitlements" "$app"
  mkdir "$req"; cp "$binary" "$req/MachO"; cp "$app/Contents/Info.plist" "$req/Info.plist"
  cp "$app/Contents/_CodeSignature/CodeResources" "$req/CodeResources"
  codesign --display --entitlements - --xml "$app" > "$req/Entitlements.plist"
  csreq -r "=$rule" -b "$req/Requirement.bin"
  # Request archive contains only the public half of this one-job transport key.
  umask 077
  openssl req -new -newkey rsa:3072 -nodes -x509 -days 1 \
    -subj "/CN=WeekGlacier-$GITHUB_RUN_ID-$key" \
    -keyout "$stage/$key.transfer.key" -out "$req/Recipient.pem"
elif [[ "$mode" == receive ]]; then
  [[ "$GITHUB_REPOSITORY" == Vilianastclair/WeekGlacier && "$GITHUB_REF_NAME" == ci/macos-validation ]]
  dest="$stage/signed-$key"; mkdir -p "$dest"
  branch="handoff/mac-$GITHUB_RUN_ID-$key"
  SECONDS=0
  until gh api -H 'Accept: application/vnd.github.raw+json' \
    "repos/$GITHUB_REPOSITORY/contents/envelope.p7m?ref=$branch" \
    > "$dest/reply.der" 2>"$dest/wait.log"; do
    if (( SECONDS >= 1800 ));then cat "$dest/wait.log" >&2;echo "Waiting for $key timed out." >&2;exit 1;fi
    sleep 12
  done
  openssl smime -decrypt -binary -inform DER -recip "$req/Recipient.pem" \
    -inkey "$stage/$key.transfer.key" -in "$dest/reply.der" -out "$dest/$key.macho"
  rm -f "$stage/$key.transfer.key"
  cat "$dest/$key.macho" > "$binary"
  codesign --verify --strict --deep "$app"; codesign --verify -R "=$rule" "$app"
  codesign --display -r- "$app"
else exit 2; fi
