import importlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import publisher_config as cfg


class PublisherConfigTests(unittest.TestCase):
    def test_defaults_match_weekglacier_contracts(self):
        cleaned = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("WEEKGLACIER_", "WEEKGLASS_"))
        }
        with patch.dict(os.environ, cleaned, clear=True):
            reloaded = importlib.reload(cfg)
            self.assertEqual(reloaded.PRODUCT_NAME, "WeekGlacier")
            self.assertEqual(reloaded.PRODUCT_SLUG, "weekglacier")
            self.assertEqual(reloaded.GITHUB_REPO, "Vilianastclair/WeekGlacier")
            self.assertEqual(reloaded.CNB_REPO, "viliana-weekglacier/downloads")
            self.assertEqual(reloaded.PUBLIC_ORIGIN, "https://cloud.viliana.cn")
            self.assertEqual(reloaded.UPDATES_PREFIX, "/updates/weekglacier/v1")
            self.assertEqual(reloaded.MACOS_UPDATES_PREFIX, "/updates/weekglacier/macos")
            self.assertEqual(reloaded.BUNDLE_ID, "com.viliana.weekglacier")
            self.assertEqual(reloaded.MACOS_ACCOUNT_SERVICE, "com.viliana.weekglacier.account")
            self.assertEqual(reloaded.RENEWAL_TASK_NAME, "WeekGlacier Windows Update Renewal")
            self.assertEqual(reloaded.RENEWAL_KIND, "weekglacier-windows-renewal-approval")
            self.assertEqual(reloaded.windows_installer_name("1.0.0"), "WeekGlacier-Setup-1.0.0-Windows-x64.exe")
            self.assertEqual(reloaded.android_apk_name("1.0.0"), "WeekGlacier-Android-1.0.0-arm64.apk")
            self.assertEqual(reloaded.macos_dmg_name("arm64", "1.0.0"), "WeekGlacier-macOS-arm64-1.0.0.dmg")
            self.assertEqual(reloaded.macos_delta_name("arm64", 1, 2), "WeekGlacier-macOS-arm64-1-to-2.delta")
            self.assertEqual(reloaded.ios_ipa_name("1.0.0"), "WeekGlacier-iOS-1.0.0-arm64-unsigned.ipa")
        importlib.reload(cfg)

    def test_env_precedence_weekglacier_over_weekglass_over_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(cfg.env("WEEKGLACIER_GITHUB_REPO", "WEEKGLASS_GITHUB_REPO", "default/repo"), "default/repo")
        with patch.dict(os.environ, {"WEEKGLASS_GITHUB_REPO": "legacy/repo"}, clear=True):
            self.assertEqual(cfg.env("WEEKGLACIER_GITHUB_REPO", "WEEKGLASS_GITHUB_REPO", "default/repo"), "legacy/repo")
            reloaded = importlib.reload(cfg)
            self.assertEqual(reloaded.GITHUB_REPO, "legacy/repo")
        with patch.dict(
            os.environ,
            {
                "WEEKGLASS_GITHUB_REPO": "legacy/repo",
                "WEEKGLACIER_GITHUB_REPO": "primary/repo",
                "WEEKGLACIER_CNB_REPO": "primary/downloads",
            },
            clear=True,
        ):
            self.assertEqual(cfg.env("WEEKGLACIER_GITHUB_REPO", "WEEKGLASS_GITHUB_REPO", "default/repo"), "primary/repo")
            reloaded = importlib.reload(cfg)
            self.assertEqual(reloaded.GITHUB_REPO, "primary/repo")
            self.assertEqual(reloaded.CNB_REPO, "primary/downloads")
        importlib.reload(cfg)

    def test_secure_dir_prefers_weekglacier_and_falls_back_to_legacy_or_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            preferred = home / ".weekglacier-secure"
            legacy = home / ".weekglass-secure"
            with patch.object(Path, "home", return_value=home), patch.dict(os.environ, {}, clear=True):
                # Neither exists -> prefers .weekglacier-secure
                self.assertEqual(cfg.secure_dir(), preferred)
                # Only legacy exists -> falls back to .weekglass-secure
                legacy.mkdir()
                self.assertEqual(cfg.secure_dir(), legacy)
                # Both exist -> prefers .weekglacier-secure
                preferred.mkdir()
                self.assertEqual(cfg.secure_dir(), preferred)
            with patch.dict(os.environ, {"WEEKGLASS_SECURE_DIR": str(home / "from-legacy")}, clear=True):
                self.assertEqual(cfg.secure_dir(), home / "from-legacy")
            with patch.dict(
                os.environ,
                {
                    "WEEKGLASS_SECURE_DIR": str(home / "from-legacy"),
                    "WEEKGLACIER_SECURE_DIR": str(home / "from-primary"),
                },
                clear=True,
            ):
                self.assertEqual(cfg.secure_dir(), home / "from-primary")

    def test_toolchain_dir_prefers_weekglacier_and_supports_env_fallback(self):
        with patch.dict(os.environ, {"WEEKGLASS_TOOLCHAIN_HOME": "D:/LegacyTools"}, clear=True):
            self.assertEqual(cfg.toolchain_dir(), Path("D:/LegacyTools"))
        with patch.dict(
            os.environ,
            {
                "WEEKGLASS_TOOLCHAIN_HOME": "D:/LegacyTools",
                "WEEKGLACIER_TOOLCHAIN_HOME": "D:/GlacierTools",
            },
            clear=True,
        ):
            self.assertEqual(cfg.toolchain_dir(), Path("D:/GlacierTools"))


if __name__ == "__main__":
    unittest.main()
