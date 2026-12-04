import io
import json
from pathlib import PureWindowsPath
import unittest
from unittest.mock import patch

import website


def windows(version):
    return website.CNB + "v{}/WeekGlacier-Setup-{}-Windows-x64.exe".format(version, version)


def android(version):
    return website.CNB + "v{}/WeekGlacier-Android-{}-arm64.apk".format(version, version)


OLD = windows("0.22.2")
NEW = windows("0.22.7")
ANDROID = android("0.22.5")
BASE = {"vhost": "/etc/nginx/conf.d/weekglass-https.conf", "windows_target": OLD, "android_target": ANDROID}
EXPECTED = {"bytes": 64128, "range_start": 4096, "range_bytes": "00012345"}
VHOST = ("""server {{
    # A historical reference to {} must remain unchanged.
    location = /download/windows {{
        if ($request_method !~ "^(GET|HEAD)$") {{ return 405; }}
        add_header Cache-Control "no-cache, no-store" always;
        return 302 "{}";
    }}

    location = /download/WeekGlacier-Android-arm64.apk {{
        return 302 "{}";
    }}

    location = /download/WeekGlass-Android-arm64.apk {{
        return 302 "{}";
    }}
    location /account {{ proxy_pass http://account; }}
}}
""".format(OLD, OLD, ANDROID, ANDROID)).encode("ascii")
TARGET_COMMENT, TARGET_ROUTE = VHOST.split(b"location = /download/windows")
PROPOSED = TARGET_COMMENT + b"location = /download/windows" + TARGET_ROUTE.replace(OLD.encode(), NEW.encode())


class Response(io.BytesIO):
    def __init__(self, code, headers=None, body=b""):
        super().__init__(body)
        self.code = code
        self.headers = headers or {}


class WebsiteTests(unittest.TestCase):
    def test_config_match_is_confined_to_windows_location(self):
        for data in (VHOST, VHOST.replace(b"\n", b"\r\n")):
            with self.subTest(crlf=b"\r\n" in data):
                state, (start, end) = website._config(data)
                self.assertEqual(state, BASE)
                self.assertEqual(data[start:end], OLD.encode())
                self.assertEqual(website._config(data[:start] + NEW.encode() + data[end:])[0],
                                 {**BASE, "windows_target": NEW})
        with self.assertRaisesRegex(website.WebsiteError, "唯一的精确下载路径"):
            website._config(VHOST + VHOST)
        with self.assertRaisesRegex(website.WebsiteError, "唯一的 302 下载目标"):
            website._config(VHOST.replace(b'return 302 "', b'return 302 "other";\n        return 302 "', 1))

    def test_android_switch_uses_only_the_apk_location_and_its_resumed_download(self):
        target = android("0.22.11")
        state,(start,end) = website._config(VHOST,"android_target")
        self.assertEqual(state,BASE)
        self.assertEqual(VHOST[start:end],ANDROID.encode())
        updated = website._apply_switch(VHOST, "android_target", target)
        self.assertEqual(website._config(updated)[0], {**BASE, "android_target": target})
        self.assertIn(b'location = /download/WeekGlacier-Android-arm64.apk', updated)
        self.assertIn(b'location = /download/WeekGlass-Android-arm64.apk', updated)
        self.assertEqual(updated.count(target.encode()), 2)
        with patch.object(website, "_ssh") as ssh:
            website.switch("0.22.11", target, EXPECTED, BASE)
            ssh.assert_called_once_with("switch",["0.22.11",target,EXPECTED,BASE])
        with patch.object(website, "_http", side_effect=[
                Response(302,{"Cache-Control":"no-cache, no-store","Location":target}),
                Response(206,{"Content-Range":"bytes 4096-4099/64128"},bytes.fromhex("00012345"))
        ]) as http:
            self.assertEqual(website._public_range(target,EXPECTED)["range_status"],206)
            self.assertEqual(http.call_args_list[0].args[0],website.ORIGIN+website.ANDROID)

    def test_android_emits_both_canonical_and_legacy_302_alias(self):
        target = android("1.0.0")
        rendered = website.android_download_locations(target)
        self.assertIn("location = /download/WeekGlacier-Android-arm64.apk {", rendered)
        self.assertIn("location = /download/WeekGlass-Android-arm64.apk {", rendered)
        self.assertEqual(rendered.count(f'return 302 "{target}";'), 2)
        # If a vhost only has the canonical Android block, switching emits the legacy alias too.
        without_legacy = ("""server {{
    location = /download/windows {{
        return 302 "{}";
    }}
    location = /download/WeekGlacier-Android-arm64.apk {{
        return 302 "{}";
    }}
}}
""".format(OLD, ANDROID)).encode("ascii")
        emitted = website._apply_switch(without_legacy, "android_target", target)
        self.assertEqual(website._config(emitted)[0], {**BASE, "android_target": target})
        self.assertIn(b"location = /download/WeekGlacier-Android-arm64.apk", emitted)
        self.assertIn(b"location = /download/WeekGlass-Android-arm64.apk", emitted)
        self.assertEqual(emitted.count(target.encode()), 2)
        # Mismatched legacy alias is rejected by _config.
        mismatched = VHOST.replace(
            b'location = /download/WeekGlass-Android-arm64.apk {\n        return 302 "' + ANDROID.encode(),
            b'location = /download/WeekGlass-Android-arm64.apk {\n        return 302 "' + target.encode(),
        )
        with self.assertRaisesRegex(website.WebsiteError, "新旧 Android 下载目标不一致"):
            website._config(mismatched)

    def test_public_api_rejects_bad_inputs_before_ssh(self):
        with patch.object(website, "_ssh") as ssh:
            for target, expected, baseline in [
                (NEW + "?signed=1", EXPECTED, BASE), (windows("0.22.9"), EXPECTED, BASE),
                (NEW, {**EXPECTED, "range_start": 0}, BASE),
                (NEW, {**EXPECTED, "range_bytes": "123"}, BASE),
                (NEW, {**EXPECTED, "bytes": 4099}, BASE),
                (NEW, EXPECTED, {**BASE, "android_target": "https://example.org/"}),
                (NEW, EXPECTED, {**BASE, "windows_target": windows("0.22.9")}),
            ]:
                with self.subTest(target=target, expected=expected, baseline=baseline):
                    with self.assertRaises(website.WebsiteError):
                        website.switch("0.22.7", target, expected, baseline)
            ssh.assert_not_called()
            website.switch("0.22.7", NEW, EXPECTED, BASE)
            ssh.assert_called_once_with("switch", ["0.22.7", NEW, EXPECTED, BASE])

    def test_posix_baseline_from_server_survives_windows_client(self):
        baseline = json.loads(json.dumps(BASE))
        with patch.object(website, "VHOST", PureWindowsPath(BASE["vhost"])), patch.object(website, "_ssh") as ssh:
            website.switch("0.22.7", NEW, EXPECTED, baseline)
            ssh.assert_called_once_with("switch", ["0.22.7", NEW, EXPECTED, BASE])

    def test_public_range_follows_owned_cdn_with_nonzero_range(self):
        cdn = "https://asset.cnb.cool/assets/t/example"
        redirects = {"Cache-Control": "no-cache, no-store", "Location": NEW}
        with patch.object(website, "_http", side_effect=[
            Response(302, redirects), Response(302, {"Location": cdn}),
            Response(206, {"Content-Range": "bytes 4096-4099/64128"}, bytes.fromhex("00012345")),
        ]) as http:
            result = website._public_range(NEW, EXPECTED)
        self.assertEqual(result, {"range_status": 206, "range_start": 4096, "range_end": 4099, "bytes": 64128})
        self.assertEqual([x.args for x in http.call_args_list], [
            (website.ORIGIN + website.WINDOWS, "GET", {"Range": "bytes=4096-4099"}),
            (NEW, "GET", {"Range": "bytes=4096-4099"}),
            (cdn, "GET", {"Range": "bytes=4096-4099"}),
        ])

    def test_public_range_rejects_wrong_total_wrong_bytes_and_other_hosts(self):
        redirects = {"Cache-Control": "no-cache, no-store", "Location": NEW}
        for code, headers, body in [
            (302, {"Location": "https://cnb.cool.example.org/"}, b""),
            (200, {"Content-Range": "bytes 4096-4099/64128"}, bytes.fromhex("00012345")),
            (206, {"Content-Range": "bytes 4096-4099/99999"}, bytes.fromhex("00012345")),
            (206, {"Content-Range": "bytes 4096-4099/64128"}, bytes.fromhex("000123ff")),
        ]:
            with self.subTest(code=code, headers=headers, body=body):
                with patch.object(website, "_http", side_effect=[
                    Response(302, redirects), Response(code, headers, body),
                ]):
                    with self.assertRaises(website.WebsiteError):
                        website._public_range(NEW, EXPECTED)
        with patch.object(website, "_http", return_value=Response(302, {"Location": NEW})):
            with self.assertRaisesRegex(website.WebsiteError, "no-store"):
                website._public_range(NEW, EXPECTED)


class WebsiteSwitchTests(unittest.TestCase):
    def setUp(self):
        self.disk = self.active = VHOST
        self.events = []
        self.test_error = self.reload_error = self.range_error = None
        mocks = patch.multiple(website, _read_config=self.read_config, _replace=self.replace,
                               _nginx_test=self.nginx_test, _nginx_reload=self.reload, _public_routes=self.routes,
                               _public_range=self.range, _healthy=self.healthy)
        mocks.start()
        self.addCleanup(mocks.stop)

    def read_config(self, path):
        self.assertEqual(path, website.VHOST)
        return self.disk, "mode"

    def replace(self, path, data, metadata):
        self.assertEqual((path, metadata), (website.VHOST, "mode"))
        self.events.append("replace")
        self.disk = data

    def nginx_test(self):
        self.events.append("nginx-test")
        if self.disk == PROPOSED and self.test_error:
            raise self.test_error

    def reload(self):
        self.events.append("reload")
        self.active = self.disk
        if self.disk == PROPOSED and self.reload_error:
            raise self.reload_error

    def routes(self, snapshot, previous=None):
        self.events.append("routes")
        self.assertEqual(snapshot, website._config(self.active)[0])

    def range(self, target, expected):
        self.events.append("range")
        self.assertEqual((target, expected), (NEW, EXPECTED))
        if self.range_error:
            raise self.range_error
        return {"bytes": EXPECTED["bytes"], "range_status": 206}

    def healthy(self):
        self.events.append("health")

    def test_success_changes_only_windows_and_retry_never_reloads(self):
        result = website._switch_locked(NEW, EXPECTED, BASE)
        self.assertEqual(self.disk, PROPOSED)
        self.assertEqual(self.active, PROPOSED)
        self.assertEqual(self.events, ["routes", "replace", "nginx-test", "reload", "routes", "range", "health"])
        self.assertEqual(result, {**BASE, "windows_target": NEW, "changed": True,
                                  "bytes": EXPECTED["bytes"], "range_status": 206})
        self.events.clear()
        self.assertFalse(website._switch_locked(NEW, EXPECTED, BASE)["changed"])
        self.assertEqual(self.events, ["routes", "range", "health"])

    def test_cas_preserves_a_new_windows_or_android_target(self):
        for current in (PROPOSED.replace(NEW.encode(), windows("0.22.8").encode()),
                        VHOST.replace(ANDROID.encode(), android("0.22.8").encode())):
            self.disk = self.active = current
            with self.assertRaisesRegex(website.WebsiteError, "下载目标已变化"):
                website._switch_locked(NEW, EXPECTED, BASE)
            self.assertEqual(self.disk, current)
            self.assertFalse(self.events)

    def test_failed_config_validation_restores_without_reload(self):
        self.test_error = website.WebsiteError("nginx rejected candidate")
        with self.assertRaisesRegex(website.WebsiteError, "已恢复.*nginx rejected candidate"):
            website._switch_locked(NEW, EXPECTED, BASE)
        self.assertEqual(self.disk, VHOST)
        self.assertEqual(self.active, VHOST)
        self.assertEqual(self.events, ["routes", "replace", "nginx-test", "replace", "nginx-test", "routes", "health"])

    def test_failed_reload_or_range_restores_the_active_redirect(self):
        for attr in ("reload_error", "range_error"):
            with self.subTest(attr=attr):
                self.events.clear()
                setattr(self, attr, website.WebsiteError("candidate rejected"))
                with self.assertRaisesRegex(website.WebsiteError, "已恢复.*candidate rejected"):
                    website._switch_locked(NEW, EXPECTED, BASE)
                setattr(self, attr, None)
                self.assertEqual(self.disk, VHOST)
                self.assertEqual(self.active, VHOST)
                self.assertEqual(self.events[-5:], ["replace", "nginx-test", "reload", "routes", "health"])


if __name__ == "__main__":
    unittest.main()
