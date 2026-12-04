"""Centralized WeekGlacier publisher brand constants and environment overrides."""
from __future__ import annotations

import os
from pathlib import Path


def env(primary: str, legacy: str | None = None, default: str = "") -> str:
    """Return primary env var if non-empty, else legacy fallback, else default."""
    value = os.environ.get(primary)
    if value:
        return value
    if legacy:
        legacy_value = os.environ.get(legacy)
        if legacy_value:
            return legacy_value
    return default


PRODUCT_NAME = "WeekGlacier"
PRODUCT_SLUG = "weekglacier"

GITHUB_REPO = env("WEEKGLACIER_GITHUB_REPO", "WEEKGLASS_GITHUB_REPO", "Vilianastclair/WeekGlacier")
# CNB enforces a 1 root-org/year quota (next slot: 2027-01-01); keep existing
# viliana-weekglass/downloads behind cloud.viliana.cn/download/* until then.
CNB_REPO = env("WEEKGLACIER_CNB_REPO", "WEEKGLASS_CNB_REPO", "viliana-weekglass/downloads")
MACOS_VALIDATION_REPO = env(
    "WEEKGLACIER_MACOS_VALIDATION_REPO",
    "WEEKGLASS_MACOS_VALIDATION_REPO",
    "Vilianastclair/WeekGlacier-macOS-validation",
)

PUBLIC_ORIGIN = env("WEEKGLACIER_PUBLIC_ORIGIN", "WEEKGLASS_PUBLIC_ORIGIN", "https://cloud.viliana.cn")
COMPAT_ORIGIN = env("WEEKGLACIER_COMPAT_ORIGIN", "WEEKGLASS_COMPAT_ORIGIN", "https://cloud.viliana.cn:8443")

UPDATES_PREFIX = "/updates/weekglacier/v1"
MACOS_UPDATES_PREFIX = "/updates/weekglacier/macos"

BUNDLE_ID = "com.viliana.weekglacier"
MACOS_ACCOUNT_SERVICE = "com.viliana.weekglacier.account"
MACOS_APP_NAME = "WeekGlacier.app"
MACOS_XPC_NAME = "WeekGlacierAccount.xpc"

RENEWAL_TASK_NAME = "WeekGlacier Windows Update Renewal"
RENEWAL_KIND = "weekglacier-windows-renewal-approval"

USER_AGENT = "WeekGlacier-Publisher"
HEADER_VERSION = "X-WeekGlacier-Version"
HEADER_BUILD = "X-WeekGlacier-Build"

WINDOWS_EXE_NAME = "weekglacier.exe"
WINDOWS_UPDATER_NAME = "weekglacier_updater.exe"
ANDROID_APK_ENTRY = "weekglacier.apk"

WINDOWS_DOWNLOAD_URI = "/download/windows"
ANDROID_DOWNLOAD_URI = "/download/WeekGlacier-Android-arm64.apk"
LEGACY_ANDROID_DOWNLOAD_URI = "/download/WeekGlass-Android-arm64.apk"

IOS_ARTIFACT_NAME = "WeekGlacier iOS device package"
MARK_ASSET_PATH = "/assets/weekglacier-mark.png"


def secure_dir() -> Path:
    """Return the signing secret directory, preferring ~/.weekglacier-secure."""
    configured = env("WEEKGLACIER_SECURE_DIR", "WEEKGLASS_SECURE_DIR")
    if configured:
        return Path(configured)
    preferred = Path.home() / ".weekglacier-secure"
    legacy = Path.home() / ".weekglass-secure"
    if preferred.exists() or not legacy.exists():
        return preferred
    return legacy


def toolchain_dir() -> Path:
    """Return the toolchain directory, preferring C:/WeekGlacierToolchain."""
    configured = env("WEEKGLACIER_TOOLCHAIN_HOME", "WEEKGLASS_TOOLCHAIN_HOME")
    if configured:
        return Path(configured)
    preferred = Path("C:/WeekGlacierToolchain")
    legacy = Path("C:/WeekGlassToolchain")
    if preferred.exists() or not legacy.exists():
        return preferred
    return legacy


def windows_base_dir() -> Path:
    """Return the default installed Windows application directory."""
    configured = env("WEEKGLACIER_WINDOWS_BASE", "WEEKGLASS_WINDOWS_BASE")
    if configured:
        return Path(configured)
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        return Path(local_app_data) / "Programs" / PRODUCT_NAME
    return Path.home() / "AppData" / "Local" / "Programs" / PRODUCT_NAME


def windows_installer_name(version: str) -> str:
    return f"{PRODUCT_NAME}-Setup-{version}-Windows-x64.exe"


def windows_runtime_dir_name(version: str) -> str:
    return f"{PRODUCT_NAME}-Windows-x64-{version}"


def android_apk_name(version: str) -> str:
    return f"{PRODUCT_NAME}-Android-{version}-arm64.apk"


def macos_dmg_name(arch: str, version: str) -> str:
    return f"{PRODUCT_NAME}-macOS-{arch}-{version}.dmg"


def macos_delta_name(arch: str, from_build: int, build: int) -> str:
    return f"{PRODUCT_NAME}-macOS-{arch}-{from_build}-to-{build}.delta"


def macos_delta_receipt_name(arch: str, version: str) -> str:
    return f"{PRODUCT_NAME}-macOS-{arch}-{version}-delta.json"


def ios_ipa_name(version: str) -> str:
    return f"{PRODUCT_NAME}-iOS-{version}-arm64-unsigned.ipa"
