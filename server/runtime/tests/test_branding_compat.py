"""Unit tests for WeekGlacier branding and WeekGlass backward compatibility."""
import base64
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

from argon2.low_level import Type, hash_secret_raw
from fastapi import HTTPException
import pytest

from weekglass_server import (
    auth,
    auth_pages,
    auth_styles,
    billing,
    branding,
    calendar_export,
    console_pages,
    db,
    email_delivery,
    main,
    owner,
    owner_pages,
    protocol,
    settings as settings_mod,
    waffo,
    waffo_events,
    waffo_routes,
    waffo_runtime,
)


def test_branding_constants_and_embedded_icon():
    assert branding.BRAND_NAME == 'WeekGlacier'
    assert branding.CLOUD_LABEL == 'WEEKGLACIER CLOUD'
    assert branding.EXPORT_FILENAME == 'weekglacier-calendar.json'
    assert branding.EMAIL_DISPLAY_NAME == 'WeekGlacier'
    assert main.app.title == 'WeekGlacier sync service'
    assert '<span class="brand-name">WeekGlacier</span>' in auth_styles.AUTH_BRAND
    assert 'data:image/png;base64,' in auth_styles.AUTH_BRAND
    raw = base64.b64decode(auth_styles.AUTH_BRAND.split('base64,', 1)[1].split('"', 1)[0])
    assert raw[:8] == b'\x89PNG\r\n\x1a\n'


def test_env_helper_prefers_weekglacier_and_falls_back_to_weekglass(monkeypatch):
    monkeypatch.delenv('WEEKGLACIER_EXAMPLE', raising=False)
    monkeypatch.delenv('WEEKGLASS_EXAMPLE', raising=False)
    assert branding.env('WEEKGLACIER_EXAMPLE', 'WEEKGLASS_EXAMPLE', 'fallback') == 'fallback'

    monkeypatch.setenv('WEEKGLASS_EXAMPLE', 'legacy-val')
    assert branding.env('WEEKGLACIER_EXAMPLE', 'WEEKGLASS_EXAMPLE', 'fallback') == 'legacy-val'

    monkeypatch.setenv('WEEKGLACIER_EXAMPLE', '')
    assert branding.env('WEEKGLACIER_EXAMPLE', 'WEEKGLASS_EXAMPLE', 'fallback') == 'legacy-val'

    monkeypatch.setenv('WEEKGLACIER_EXAMPLE', 'glacier-val')
    assert branding.env('WEEKGLACIER_EXAMPLE', 'WEEKGLASS_EXAMPLE', 'fallback') == 'glacier-val'


def test_settings_load_supports_weekglacier_override_and_weekglass_fallback(monkeypatch, tmp_path):
    key_file = tmp_path / 'signing.key'
    key_file.write_text('x' * 48, encoding='utf-8')
    legacy_id = str(uuid4())
    glacier_id = str(uuid4())

    for key in (
        'WEEKGLACIER_PUBLIC_ORIGIN', 'WEEKGLASS_PUBLIC_ORIGIN',
        'WEEKGLACIER_ALTERNATE_ORIGINS', 'WEEKGLASS_ALTERNATE_ORIGINS',
        'WEEKGLACIER_SERVER_ID', 'WEEKGLASS_SERVER_ID',
        'WEEKGLACIER_MODE', 'WEEKGLASS_MODE',
        'WEEKGLACIER_REGISTRATION_ENABLED', 'WEEKGLASS_REGISTRATION_ENABLED',
        'WEEKGLACIER_EMAIL_SIGNUP_ENABLED', 'WEEKGLASS_EMAIL_SIGNUP_ENABLED',
    ):
        monkeypatch.delenv(key, raising=False)

    monkeypatch.setenv('AUTH_SIGNING_KEY_FILE', str(key_file))
    monkeypatch.setenv('WEEKGLASS_PUBLIC_ORIGIN', 'https://legacy.example')
    monkeypatch.setenv('WEEKGLASS_ALTERNATE_ORIGINS', 'https://alt-legacy.example')
    monkeypatch.setenv('WEEKGLASS_SERVER_ID', legacy_id)
    monkeypatch.setenv('WEEKGLASS_MODE', 'hosted')
    monkeypatch.setenv('WEEKGLASS_REGISTRATION_ENABLED', 'false')
    monkeypatch.setenv('WEEKGLASS_EMAIL_SIGNUP_ENABLED', 'true')

    loaded = settings_mod.load()
    assert loaded.public_origin == 'https://legacy.example'
    assert loaded.alternate_origins == ('https://alt-legacy.example',)
    assert loaded.server_id == legacy_id
    assert loaded.mode == 'hosted'
    assert loaded.registration_enabled is False
    assert loaded.email_signup_enabled is True

    monkeypatch.setenv('WEEKGLACIER_PUBLIC_ORIGIN', 'https://glacier.example')
    monkeypatch.setenv('WEEKGLACIER_ALTERNATE_ORIGINS', 'https://alt-glacier.example')
    monkeypatch.setenv('WEEKGLACIER_SERVER_ID', glacier_id)
    monkeypatch.setenv('WEEKGLACIER_MODE', 'self_hosted')
    monkeypatch.setenv('WEEKGLACIER_REGISTRATION_ENABLED', 'true')
    monkeypatch.setenv('WEEKGLACIER_EMAIL_SIGNUP_ENABLED', 'false')

    overridden = settings_mod.load()
    assert overridden.public_origin == 'https://glacier.example'
    assert overridden.alternate_origins == ('https://alt-glacier.example',)
    assert overridden.server_id == glacier_id
    assert overridden.mode == 'self_hosted'
    assert overridden.registration_enabled is True
    assert overridden.email_signup_enabled is False


def test_db_connect_preserves_weekglass_defaults_and_honors_weekglacier_overrides(monkeypatch, tmp_path):
    pw_file = tmp_path / 'db.pw'
    pw_file.write_text('secret-pw\n', encoding='utf-8')
    monkeypatch.setattr(db.settings, 'database_url', '')
    for key in (
        'WEEKGLACIER_DB_HOST', 'DB_HOST', 'WEEKGLACIER_DB_PORT', 'DB_PORT',
        'WEEKGLACIER_DB_NAME', 'DB_NAME', 'WEEKGLACIER_DB_USER', 'DB_USER',
        'WEEKGLACIER_DB_PASSWORD_FILE', 'DB_PASSWORD_FILE',
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv('DB_PASSWORD_FILE', str(pw_file))

    captured = []

    class DummyConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_connect(*args, **kwargs):
        captured.append(kwargs)
        return DummyConn()

    monkeypatch.setattr(db.psycopg, 'connect', fake_connect)
    with db.connect():
        pass
    assert captured[-1]['dbname'] == 'weekglass'
    assert captured[-1]['user'] == 'weekglass'
    assert captured[-1]['host'] == 'db'
    assert captured[-1]['port'] == 5432

    monkeypatch.setenv('WEEKGLACIER_DB_NAME', 'glacier_db')
    monkeypatch.setenv('WEEKGLACIER_DB_USER', 'glacier_user')
    monkeypatch.setenv('WEEKGLACIER_DB_HOST', '127.0.0.1')
    monkeypatch.setenv('WEEKGLACIER_DB_PORT', '5433')
    with db.connect():
        pass
    assert captured[-1]['dbname'] == 'glacier_db'
    assert captured[-1]['user'] == 'glacier_user'
    assert captured[-1]['host'] == '127.0.0.1'
    assert captured[-1]['port'] == 5433


def test_smtp_and_waffo_env_var_fallback_and_override(monkeypatch, tmp_path):
    secret = tmp_path / 'secret.txt'
    secret.write_text('smtp-secret\n', encoding='utf-8')
    key_file = tmp_path / 'waffo.pem'
    key_file.touch()

    for prefix in ('WEEKGLACIER_SMTP_', 'WEEKGLASS_SMTP_'):
        for suffix in ('HOST', 'USER', 'FROM', 'PASSWORD_FILE', 'TLS', 'PORT'):
            monkeypatch.delenv(prefix + suffix, raising=False)

    monkeypatch.setenv('WEEKGLASS_SMTP_HOST', 'legacy-smtp.example')
    monkeypatch.setenv('WEEKGLASS_SMTP_USER', 'legacy@example.test')
    monkeypatch.setenv('WEEKGLASS_SMTP_PASSWORD_FILE', str(secret))
    cfg = email_delivery._configuration()
    assert cfg is not None and cfg.host == 'legacy-smtp.example'
    assert cfg.sender.display_name == 'WeekGlacier'

    monkeypatch.setenv('WEEKGLACIER_SMTP_HOST', 'glacier-smtp.example')
    cfg2 = email_delivery._configuration()
    assert cfg2 is not None and cfg2.host == 'glacier-smtp.example'

    merchant = 'MER_' + 'a' * 22
    store = 'STO_' + 'b' * 22
    prod_legacy = 'PROD_' + 'c' * 22
    prod_glacier = 'PROD_' + 'd' * 22
    for prefix in ('WEEKGLACIER_WAFFO_LIVE_', 'WEEKGLASS_WAFFO_LIVE_'):
        for suffix in ('MERCHANT_ID', 'STORE_ID', 'PRODUCT_ID', 'ANNUAL_PRODUCT_ID', 'PRIVATE_KEY_FILE',
                       'ACCEPT_EVENTS', 'ENABLED', 'ACCOUNT_ID', 'ANNUAL_ENABLED'):
            monkeypatch.delenv(prefix + suffix, raising=False)

    monkeypatch.setenv('WEEKGLASS_WAFFO_LIVE_MERCHANT_ID', merchant)
    monkeypatch.setenv('WEEKGLASS_WAFFO_LIVE_STORE_ID', store)
    monkeypatch.setenv('WEEKGLASS_WAFFO_LIVE_PRODUCT_ID', prod_legacy)
    monkeypatch.setenv('WEEKGLASS_WAFFO_LIVE_PRIVATE_KEY_FILE', str(key_file))
    assert waffo.WaffoLive.load().product_id == prod_legacy

    monkeypatch.setenv('WEEKGLACIER_WAFFO_LIVE_PRODUCT_ID', prod_glacier)
    assert waffo.WaffoLive.load().product_id == prod_glacier

    monkeypatch.setattr(waffo_runtime.settings, 'mode', 'hosted')
    monkeypatch.setattr(waffo_runtime.settings, 'public_origin', billing.OFFICIAL_ORIGIN)
    monkeypatch.setenv('WEEKGLACIER_WAFFO_LIVE_ACCEPT_EVENTS', 'true')
    monkeypatch.setenv('WEEKGLACIER_WAFFO_LIVE_ENABLED', 'false')
    runtime_cfg = waffo_runtime.configured()
    assert runtime_cfg is not None
    assert runtime_cfg.adapter.product_id == prod_glacier
    assert runtime_cfg.checkout_enabled is False


@pytest.mark.parametrize('client_id', ['weekglacier-native', 'weekglass-native'])
def test_oauth_accepts_both_weekglacier_and_weekglass_client_ids(client_id, monkeypatch):
    # Verify OpenAPI contract accepts both client_ids
    protocol.validate('TokenRequest', {
        'grant_type': 'refresh_token',
        'refresh_token': 'r' * 48,
        'client_id': client_id,
        'device_id': str(uuid4()),
    })
    assert client_id in branding.ACCEPTED_OAUTH_CLIENT_IDS

    # Verify /v1/auth/authorize accepts this client_id before hitting DB
    called = []
    monkeypatch.setattr(auth, 'request_origin', lambda req: 'https://cloud.viliana.cn')
    monkeypatch.setattr(auth, 'rate_limit', lambda *a, **kw: None)
    monkeypatch.setattr(auth, '_authorization_page', lambda *a, **kw: called.append(a) or 'ok')

    class FakeParams(dict):
        def getlist(self, key):
            return [self[key]]

    req = SimpleNamespace(query_params=FakeParams({
        'response_type': 'code',
        'client_id': client_id,
        'redirect_uri': 'http://127.0.0.1:54321/oauth/callback',
        'code_challenge': 'a' * 43,
        'code_challenge_method': 'S256',
        'state': 's' * 32,
        'device_id': str(uuid4()),
    }))
    assert auth.authorize(req) == 'ok'
    assert len(called) == 1

    # Verify /v1/auth/token accepts this client_id past the client_id check
    with pytest.raises(HTTPException) as exc:
        auth._token(req, {'client_id': client_id, 'device_id': str(uuid4()), 'grant_type': 'unsupported'})
    assert exc.value.status_code == 400
    assert exc.value.detail['message'] == '不支持此授权方式。'


def test_oauth_rejects_unknown_client_id(monkeypatch):
    monkeypatch.setattr(auth, 'request_origin', lambda req: 'https://cloud.viliana.cn')
    monkeypatch.setattr(auth, 'rate_limit', lambda *a, **kw: None)

    class FakeParams(dict):
        def getlist(self, key):
            return [self[key]]

    req = SimpleNamespace(query_params=FakeParams({
        'response_type': 'code',
        'client_id': 'other-client',
        'redirect_uri': 'http://127.0.0.1:54321/oauth/callback',
        'code_challenge': 'a' * 43,
        'code_challenge_method': 'S256',
        'state': 's' * 32,
        'device_id': str(uuid4()),
    }))
    with pytest.raises(HTTPException) as exc:
        auth.authorize(req)
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc2:
        auth._token(req, {'client_id': 'other-client', 'device_id': str(uuid4()), 'grant_type': 'refresh_token'})
    assert exc2.value.status_code == 400
    assert exc2.value.detail['code'] == 'invalid_grant'


def test_persisted_pending_login_argon2id_salt_is_unchanged():
    email = 'reader@example.test'
    password = 'TestPassword123!'
    expected_salt = hashlib.sha256(
        f'weekglass-pending-login-v1\0{auth.settings.server_id}\0{email}'.encode('ascii')
    ).digest()[:16]
    expected_key = hash_secret_raw(
        password.encode('utf-8'), expected_salt,
        time_cost=3, memory_cost=32768, parallelism=1, hash_len=32, type=Type.ID, version=19,
    ).hex()
    assert auth.pending_login_key(email, password) == expected_key


@pytest.mark.parametrize('prefix', ['WG-', 'wg-', 'WGL-', 'wgl-'])
def test_owner_reason_blocks_both_wg_and_wgl_recovery_keys(prefix):
    secret_like = prefix + ('A' * 43)
    with pytest.raises(HTTPException) as exc:
        owner._reason({
            'csrf': 'x',
            'action': 'suspend',
            'current_password': 'owner-password-1234',
            'reason': f'Ticket 42 {secret_like}',
        }, ())
    assert exc.value.status_code == 422
    assert exc.value.detail['code'] == 'owner_reason_contains_secret'


def test_waffo_events_accepts_both_weekglacier_and_weekglass_product_metadata():
    merchant = 'MER_' + 'a' * 22
    store = 'STO_' + 'b' * 22
    product = 'PROD_' + 'c' * 22
    payment = 'PAY_' + 'd' * 22
    checkout = UUID('6061b32c-ac37-4157-b7a0-16deea07a318')

    def payload(metadata):
        return {
            'id': payment,
            'timestamp': '2026-11-13T11:13:30.123Z',
            'eventType': 'order.completed',
            'eventId': payment,
            'mode': 'prod',
            'storeId': store,
            'data': {
                'orderId': 'ORD_5dXBtmF2HLlHfbPNm0Wcnz',
                'orderStatus': 'completed',
                'orderMerchantExternalId': checkout.hex,
                'orderMetadata': metadata,
                'paymentId': payment,
                'paymentStatus': 'succeeded',
                'currency': 'CNY',
                'chargedAmount': '1.00',
            },
        }

    ev_glacier = waffo_events.normalize_event(
        payload({'weekglacier_product_id': product}), merchant, store, (product,), mode='prod',
    )
    ev_legacy = waffo_events.normalize_event(
        payload({'weekglass_product_id': product}), merchant, store, (product,), mode='prod',
    )
    ev_both = waffo_events.normalize_event(
        payload({'weekglacier_product_id': product, 'weekglass_product_id': product}), merchant, store, (product,), mode='prod',
    )
    assert ev_glacier == ev_legacy == ev_both
    assert ev_glacier is not None and ev_glacier.provider_product_id == product

    with pytest.raises(ValueError, match='orderMetadata'):
        waffo_events.normalize_event(
            payload({'weekglacier_product_id': product, 'weekglass_product_id': 'PROD_' + 'z' * 22}),
            merchant, store, (product,), mode='prod',
        )


def test_calendar_export_filename_and_format_compatibility():
    # Default filename updated to weekglacier-calendar.json while format stays weekglass-json-v1
    import inspect
    sig = inspect.signature(calendar_export.download)
    assert sig.parameters['filename'].default == 'weekglacier-calendar.json'
    assert branding.EXPORT_FORMAT == 'weekglass-json-v1'


def test_rendered_server_and_public_site_branding_and_style_rules():
    auth_html = auth_pages.page('csrf', portal=True)
    assert 'WEEKGLACIER CLOUD' in auth_html
    assert 'WeekGlacier' in auth_html
    assert 'WeekGlass' not in auth_html

    order_resp = waffo_routes.order_page(
        {'status': 'paid', 'period_seconds': 30 * 86400, 'amount_minor': 100, 'provider': billing.WAFFO_LIVE_PROVIDER},
        SimpleNamespace(sandbox_origin=None),
    )
    order_html = order_resp.body.decode('utf-8')
    assert 'WeekGlacier 云同步' in order_html
    assert 'WeekGlass' not in order_html

    public_dir = Path(__file__).resolve().parents[3] / 'infra' / 'weekglass' / 'public-site'
    for name in ('index.html', 'macos-download.html', 'ios-download.html', 'pricing.html',
                 'privacy.html', 'terms.html', 'support.html', 'upgrade.html'):
        html = (public_dir / name).read_text(encoding='utf-8')
        assert 'WeekGlacier' in html, name
        assert 'weekglacier-mark.png' in html, name
        assert '\u5f04\u4e22' not in html, name
        assert '\u8ffd' not in html, name
        for tag in re.findall(r'<(?:title|h[1-3])[^>]*>(.*?)</(?:title|h[1-3])>', html, re.S):
            plain = re.sub(r'<[^>]+>', '', tag)
            assert '·' not in plain and '-' not in plain, f'{name}: {plain}'
