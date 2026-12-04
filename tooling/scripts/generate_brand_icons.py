"""Generate all WeekGlacier 6-skin brand icons for Flutter, Windows, Android, macOS, and iOS.

Reads normalized 1024x1024 transparent RGBA masters from:
  <project_root>/design-reference/brand/weekglacier/icon_<skin>.png
"""
from __future__ import annotations

import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

SKINS: dict[str, dict[str, str]] = {
    "moonstone": {
        "bg_top": "#F4F8FF",
        "bg_bottom": "#DCE6F9",
        "rim": "#FFFFFF",
        "android_bg": "#E9EFF7",
    },
    "amethyst": {
        "bg_top": "#F7F2FC",
        "bg_bottom": "#E4D7F3",
        "rim": "#FFFFFF",
        "android_bg": "#EEE7F5",
    },
    "rose_quartz": {
        "bg_top": "#FCF3F6",
        "bg_bottom": "#F0D8E2",
        "rim": "#FFFFFF",
        "android_bg": "#F5E7EC",
    },
    "champagne": {
        "bg_top": "#FBF6EC",
        "bg_bottom": "#EBDCC1",
        "rim": "#FFFFFF",
        "android_bg": "#F3EBDD",
    },
    "glacier": {
        "bg_top": "#F0FAFA",
        "bg_bottom": "#D2E9EC",
        "rim": "#FFFFFF",
        "android_bg": "#E1EEEF",
    },
    "graphite": {
        "bg_top": "#F4F6F8",
        "bg_bottom": "#D9DFE6",
        "rim": "#FFFFFF",
        "android_bg": "#E9EBEE",
    },
}

DEFAULT_SKIN = "moonstone"


def _hex_rgb(code: str) -> tuple[int, int, int]:
    code = code.lstrip("#")
    return int(code[0:2], 16), int(code[2:4], 16), int(code[4:6], 16)


def _vertical_gradient(size: int, top_hex: str, bottom_hex: str) -> Image.Image:
    t = _hex_rgb(top_hex)
    b = _hex_rgb(bottom_hex)
    grad = Image.new("RGBA", (1, size))
    px = grad.load()
    for y in range(size):
        ratio = y / max(1, size - 1)
        px[0, y] = (
            int(round(t[0] + (b[0] - t[0]) * ratio)),
            int(round(t[1] + (b[1] - t[1]) * ratio)),
            int(round(t[2] + (b[2] - t[2]) * ratio)),
            255,
        )
    return grad.resize((size, size), Image.Resampling.BILINEAR)


def _compose_opaque_square(master: Image.Image, skin: str, size: int = 1024, glyph_ratio: float = 0.78) -> Image.Image:
    """Opaque square icon (used for iOS and as base for macOS/legacy Android rounded tiles)."""
    cfg = SKINS[skin]
    bg = _vertical_gradient(size, cfg["bg_top"], cfg["bg_bottom"])
    inner = int(round(size * glyph_ratio))
    glyph = master.resize((inner, inner), Image.Resampling.LANCZOS)
    offset = (size - inner) // 2
    # Subtle soft ambient shadow under the crystal
    shadow_alpha = glyph.getchannel("A").point(lambda a: int(a * 0.14))
    shadow = Image.new("RGBA", (inner, inner), (18, 28, 48, 0))
    shadow.putalpha(shadow_alpha)
    shadow_canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shadow_canvas.alpha_composite(shadow, (offset, offset + int(size * 0.018)))
    shadow_canvas = shadow_canvas.filter(ImageFilter.GaussianBlur(radius=size * 0.018))
    bg.alpha_composite(shadow_canvas)
    bg.alpha_composite(glyph, (offset, offset))
    return bg.convert("RGB")


def _compose_macos_squircle(master: Image.Image, skin: str, size: int = 1024) -> Image.Image:
    """Apple HIG macOS app icon: 824x824 rounded tile centered in 1024x1024 with soft drop shadow."""
    tile_size = int(round(size * 824 / 1024))
    radius = int(round(tile_size * 0.225))
    margin = (size - tile_size) // 2

    square = _compose_opaque_square(master, skin, size=tile_size, glyph_ratio=0.80).convert("RGBA")

    # Anti-aliased mask via 2x supersampling
    mask_hi = Image.new("L", (tile_size * 2, tile_size * 2), 0)
    draw_hi = ImageDraw.Draw(mask_hi)
    draw_hi.rounded_rectangle(
        [0, 0, tile_size * 2 - 1, tile_size * 2 - 1],
        radius=radius * 2,
        fill=255,
    )
    mask = mask_hi.resize((tile_size, tile_size), Image.Resampling.LANCZOS)

    tile = Image.new("RGBA", (tile_size, tile_size), (0, 0, 0, 0))
    tile.paste(square, (0, 0), mask)

    # Subtle 2px inner rim highlight
    rim_hi = Image.new("RGBA", (tile_size * 2, tile_size * 2), (0, 0, 0, 0))
    rim_draw = ImageDraw.Draw(rim_hi)
    rim_draw.rounded_rectangle(
        [2, 2, tile_size * 2 - 3, tile_size * 2 - 3],
        radius=radius * 2 - 2,
        outline=(255, 255, 255, 170),
        width=4,
    )
    tile.alpha_composite(rim_hi.resize((tile_size, tile_size), Image.Resampling.LANCZOS))

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    # Subtle macOS drop shadow
    drop = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    drop_alpha = mask.point(lambda a: int(a * 0.22))
    drop_shape = Image.new("RGBA", (tile_size, tile_size), (10, 18, 32, 0))
    drop_shape.putalpha(drop_alpha)
    drop.alpha_composite(drop_shape, (margin, margin + int(size * 0.014)))
    drop = drop.filter(ImageFilter.GaussianBlur(radius=size * 0.020))
    canvas.alpha_composite(drop)
    canvas.alpha_composite(tile, (margin, margin))
    return canvas


def _save_windows_ico(master: Image.Image, target: Path) -> None:
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.save(target, format="ICO", sizes=sizes)


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    project_root = repo_root.parents[1]  # C:\WG when repo_root is C:\WG\source\client
    brand_masters = project_root / "design-reference" / "brand" / "weekglacier"
    client_root = repo_root / "apps" / "client"

    masters: dict[str, Image.Image] = {}
    for skin in SKINS:
        src = brand_masters / f"icon_{skin}.png"
        if not src.exists():
            raise FileNotFoundError(f"Missing brand master: {src}")
        masters[skin] = Image.open(src).convert("RGBA")

    # 1. Flutter in-app brand assets
    brand_assets = client_root / "assets" / "brand"
    brand_assets.mkdir(parents=True, exist_ok=True)
    for skin, img in masters.items():
        img.resize((512, 512), Image.Resampling.LANCZOS).save(
            brand_assets / f"icon_{skin}.png", optimize=True
        )
        img.resize((128, 128), Image.Resampling.LANCZOS).save(
            brand_assets / f"mark_{skin}.png", optimize=True
        )
    masters[DEFAULT_SKIN].resize((512, 512), Image.Resampling.LANCZOS).save(
        brand_assets / "icon.png", optimize=True
    )
    masters[DEFAULT_SKIN].resize((128, 128), Image.Resampling.LANCZOS).save(
        brand_assets / "mark.png", optimize=True
    )

    # 2. Windows ICO resources (embedded in Runner.rc for runtime & shortcut switching)
    win_res = client_root / "windows" / "runner" / "resources"
    win_res.mkdir(parents=True, exist_ok=True)
    for skin, img in masters.items():
        _save_windows_ico(img, win_res / f"app_icon_{skin}.ico")
    _save_windows_ico(masters[DEFAULT_SKIN], win_res / "app_icon.ico")

    # 3. Android mipmaps + adaptive icon foregrounds + background colors + XMLs
    android_res = client_root / "android" / "app" / "src" / "main" / "res"
    android_densities = {
        "mdpi": (48, 108),
        "hdpi": (72, 162),
        "xhdpi": (96, 216),
        "xxhdpi": (144, 324),
        "xxxhdpi": (192, 432),
    }
    for skin, img in masters.items():
        legacy_master = _compose_macos_squircle(img, skin, size=512)
        for density, (legacy_px, fg_px) in android_densities.items():
            mdir = android_res / f"mipmap-{density}"
            mdir.mkdir(parents=True, exist_ok=True)
            # Legacy rounded icon
            legacy_out = legacy_master.resize((legacy_px, legacy_px), Image.Resampling.LANCZOS)
            legacy_out.save(mdir / f"ic_launcher_{skin}.png", optimize=True)
            if skin == DEFAULT_SKIN:
                legacy_out.save(mdir / "ic_launcher.png", optimize=True)
            # Adaptive foreground (glyph occupies ~60% of 108dp canvas so it stays inside safe circle)
            fg_canvas = Image.new("RGBA", (fg_px, fg_px), (0, 0, 0, 0))
            inner = int(round(fg_px * 0.62))
            fg_glyph = img.resize((inner, inner), Image.Resampling.LANCZOS)
            off = (fg_px - inner) // 2
            fg_canvas.alpha_composite(fg_glyph, (off, off))
            fg_canvas.save(mdir / f"ic_launcher_fg_{skin}.png", optimize=True)

    anydpi = android_res / "mipmap-anydpi-v26"
    anydpi.mkdir(parents=True, exist_ok=True)
    for skin in SKINS:
        xml = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
            f'    <background android:drawable="@color/ic_launcher_bg_{skin}" />\n'
            f'    <foreground android:drawable="@mipmap/ic_launcher_fg_{skin}" />\n'
            "</adaptive-icon>\n"
        )
        (anydpi / f"ic_launcher_{skin}.xml").write_text(xml, encoding="utf-8")
        if skin == DEFAULT_SKIN:
            (anydpi / "ic_launcher.xml").write_text(xml, encoding="utf-8")

    values_dir = android_res / "values"
    values_dir.mkdir(parents=True, exist_ok=True)
    colors_xml = ['<?xml version="1.0" encoding="utf-8"?>', "<resources>"]
    for skin, cfg in SKINS.items():
        colors_xml.append(f'    <color name="ic_launcher_bg_{skin}">{cfg["android_bg"]}</color>')
    colors_xml.append("</resources>\n")
    (values_dir / "ic_launcher_backgrounds.xml").write_text("\n".join(colors_xml), encoding="utf-8")

    # 4. macOS AppIcon.appiconset (default moonstone) + 6 skin Dock icons in Resources/SkinIcons
    mac_appicon = client_root / "macos" / "Runner" / "Assets.xcassets" / "AppIcon.appiconset"
    mac_default = _compose_macos_squircle(masters[DEFAULT_SKIN], DEFAULT_SKIN, size=1024)
    for px in (16, 32, 64, 128, 256, 512, 1024):
        mac_default.resize((px, px), Image.Resampling.LANCZOS).save(
            mac_appicon / f"app_icon_{px}.png", optimize=True
        )
    mac_skins_dir = client_root / "macos" / "Runner" / "SkinIcons"
    mac_skins_dir.mkdir(parents=True, exist_ok=True)
    for skin, img in masters.items():
        _compose_macos_squircle(img, skin, size=512).save(
            mac_skins_dir / f"icon_{skin}.png", optimize=True
        )

    # 5. iOS AppIcon.appiconset (default moonstone) + AlternateIcons (5 non-default skins)
    ios_appicon = client_root / "ios" / "Runner" / "Assets.xcassets" / "AppIcon.appiconset"
    ios_contents = json.loads((ios_appicon / "Contents.json").read_text(encoding="utf-8"))
    ios_default = _compose_opaque_square(masters[DEFAULT_SKIN], DEFAULT_SKIN, size=1024)
    for entry in ios_contents["images"]:
        w_str = entry["size"].split("x")[0]
        scale = int(entry["scale"].rstrip("x"))
        px = int(round(float(w_str) * scale))
        ios_default.resize((px, px), Image.Resampling.LANCZOS).save(
            ios_appicon / entry["filename"], optimize=True
        )

    ios_alt = client_root / "ios" / "Runner" / "AlternateIcons"
    ios_alt.mkdir(parents=True, exist_ok=True)
    for skin, img in masters.items():
        if skin == DEFAULT_SKIN:
            continue
        sq = _compose_opaque_square(img, skin, size=1024)
        sq.resize((120, 120), Image.Resampling.LANCZOS).save(
            ios_alt / f"AppIcon-{skin}@2x.png", optimize=True
        )
        sq.resize((180, 180), Image.Resampling.LANCZOS).save(
            ios_alt / f"AppIcon-{skin}@3x.png", optimize=True
        )

    print("Generated all 6-skin brand icons across Flutter, Windows, Android, macOS, and iOS.")


if __name__ == "__main__":
    main()
