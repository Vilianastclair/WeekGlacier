"""Centralized WeekGlacier display branding and dual-compatible legacy constants.

User-facing brand strings use WeekGlacier. Technical wire identifiers, persisted
cryptographic domain separators, database defaults, and legacy environment
variable names are documented and kept compatible so existing WeekGlass clients
and self-hosted deployments upgrade seamlessly.
"""
from __future__ import annotations

import os

# User-facing display brand
BRAND_NAME = 'WeekGlacier'
CLOUD_LABEL = 'WEEKGLACIER CLOUD'
TITLE_SUFFIX = 'WeekGlacier'
SERVICE_TITLE = 'WeekGlacier sync service'
DEFAULT_DEVICE_NAME = 'WeekGlacier'
EXPORT_FILENAME = 'weekglacier-calendar.json'
EMAIL_DISPLAY_NAME = 'WeekGlacier'
EMAIL_SUBJECTS = {
    'login': f'{BRAND_NAME} 登录验证码',
    'reset': f'{BRAND_NAME} 重设密码验证码',
    'bind': f'{BRAND_NAME} 邮箱验证码',
    'change_old': f'{BRAND_NAME} 验证原邮箱',
    'change_new': f'{BRAND_NAME} 验证新邮箱',
}

# Backward-compatible technical constants (DO NOT break persisted data/protocols)
LEGACY_BRAND_NAME = 'WeekGlass'
OAUTH_CLIENT_ID = 'weekglacier-native'
LEGACY_OAUTH_CLIENT_ID = 'weekglass-native'
ACCEPTED_OAUTH_CLIENT_IDS = (OAUTH_CLIENT_ID, LEGACY_OAUTH_CLIENT_ID)

# CRITICAL: persisted Argon2id salt prefix for unverified email login lookup.
# Changing this would break password sign-in for existing unverified accounts.
PENDING_LOGIN_SALT_PREFIX = 'weekglass-pending-login-v1'

# Default PostgreSQL database/user names preserved for existing PGDATA volumes.
LEGACY_DB_NAME = 'weekglass'
LEGACY_DB_USER = 'weekglass'

# Calendar export JSON envelope format kept compatible with WeekGlass clients.
EXPORT_FORMAT = 'weekglass-json-v1'

# Waffo orderMetadata product key: write both new and legacy keys; accept both.
WAFFO_PRODUCT_METADATA_KEY = 'weekglacier_product_id'
LEGACY_WAFFO_PRODUCT_METADATA_KEY = 'weekglass_product_id'
WAFFO_PRODUCT_METADATA_KEYS = (WAFFO_PRODUCT_METADATA_KEY, LEGACY_WAFFO_PRODUCT_METADATA_KEY)

# Secret-leak filter for owner audit reasons: blocks both WG- and WGL- keys.
RECOVERY_KEY_SECRET_PATTERN = r'(?i:WGL?-)[A-Za-z0-9_-]{43}'


def env(glacier_name: str, legacy_name: str, default: str | None = None) -> str | None:
    """Read a WEEKGLACIER_* env var, seamlessly falling back to WEEKGLASS_*.

    A non-empty ``glacier_name`` value always takes precedence. If ``glacier_name``
    is unset or empty, a non-empty ``legacy_name`` value is returned instead.
    """
    value = os.environ.get(glacier_name)
    if value is not None and value != '':
        return value
    legacy = os.environ.get(legacy_name)
    if legacy is not None and legacy != '':
        return legacy
    if value is not None:
        return value
    if legacy is not None:
        return legacy
    return default


def require_env(glacier_name: str, legacy_name: str) -> str:
    """Read a required env var, preferring WEEKGLACIER_* with WEEKGLASS_* fallback."""
    value = env(glacier_name, legacy_name)
    if value is None:
        raise KeyError(glacier_name)
    return value
