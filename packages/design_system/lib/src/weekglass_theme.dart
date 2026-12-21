import 'weekglass_geometry.dart';
import 'weekglass_skin.dart';
import 'crystal_decoration.dart';

import 'package:flutter/foundation.dart' show defaultTargetPlatform;
import 'package:flutter/material.dart';

@immutable
class WeekGlassPalette extends ThemeExtension<WeekGlassPalette> {
  const WeekGlassPalette({
    this.skin = WeekGlassSkin.moonstone,
    this.isDark = false,
    this.reflection = const Color(0xFFF6FAFF),
    this.atmosphereOpacity = .52,
    this.atmosphereStrength = 0,
    this.cardBase = const Color(0xA01B2A43),
    this.cardEdge = const Color(0x70202C46),
    this.atmosphereTint = const Color(0xFF8EADDA),
    this.glassTop = const Color(0xFF526886),
    this.glassMiddle = const Color(0xFF17263D),
    this.glassBottom = const Color(0xFF25324B),
    this.shadow = const Color(0xFF07172F),
    this.backdropStart = const Color(0xFFDCEEFF),
    this.backdropMiddle = const Color(0xFFEDF0FF),
    this.backdropEnd = const Color(0xFFD5F6FF),
    this.bloomPrimary = const Color(0xFF70C2FF),
    this.bloomSecondary = const Color(0xFF78F0E8),
    this.bloomAccent = const Color(0xFFB39EFF),
    required this.canvas,
    required this.sidebar,
    required this.surface,
    required this.surfaceSoft,
    required this.surfaceHover,
    required this.text,
    required this.muted,
    required this.mutedSoft,
    required this.line,
    required this.lineStrong,
    required this.accent,
    required this.accentStrong,
    required this.accentSoft,
    required this.gridLine,
    required this.gridSubline,
    required this.weekend,
    required this.currentTime,
  });

  final WeekGlassSkin skin;
  final bool isDark;
  final Color reflection;
  final double atmosphereOpacity;
  final double atmosphereStrength;
  final Color cardBase;
  final Color cardEdge;
  final Color atmosphereTint;
  final Color glassTop;
  final Color glassMiddle;
  final Color glassBottom;
  final Color shadow;
  final Color backdropStart;
  final Color backdropMiddle;
  final Color backdropEnd;
  final Color bloomPrimary;
  final Color bloomSecondary;
  final Color bloomAccent;
  final Color canvas;
  final Color sidebar;
  final Color surface;
  final Color surfaceSoft;
  final Color surfaceHover;
  final Color text;
  final Color muted;
  final Color mutedSoft;
  final Color line;
  final Color lineStrong;
  final Color accent;
  final Color accentStrong;
  final Color accentSoft;
  final Color gridLine;
  final Color gridSubline;
  final Color weekend;
  final Color currentTime;

  /// Multi-stop ambient prism gradient behind the glass light-field.
  LinearGradient get backdropGradient => LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    stops: const [0, .52, 1],
    colors: [backdropStart, backdropMiddle, backdropEnd],
  );

  /// Recolor the raster's light, not its alpha. A blend-mode filter applies its
  /// opaque color after the image paint opacity and can flatten the whole scene.
  /// This matrix preserves alpha and black levels throughout theme animation.
  ColorFilter get atmosphereFilter {
    if (!isDark) {
      // The existing light-field texture in daylight: lift its black levels
      // into the skin's cool shade while retaining the curved lighting detail.
      final shade = daylightShade;
      final r = 1 - shade.r, g = 1 - shade.g, b = 1 - shade.b;
      return ColorFilter.matrix([
        r * .2126,
        r * .7152,
        r * .0722,
        0,
        shade.r * 255,
        g * .2126,
        g * .7152,
        g * .0722,
        0,
        shade.g * 255,
        b * .2126,
        b * .7152,
        b * .0722,
        0,
        shade.b * 255,
        0,
        0,
        0,
        1,
        0,
      ]);
    }
    final strength = atmosphereStrength;
    final neutral = 1 - strength;
    final luminance =
        atmosphereTint.r * .2126 +
        atmosphereTint.g * .7152 +
        atmosphereTint.b * .0722;
    final r = atmosphereTint.r / luminance;
    final g = atmosphereTint.g / luminance;
    final b = atmosphereTint.b / luminance;
    return ColorFilter.matrix([
      neutral + strength * r * .2126,
      strength * r * .7152,
      strength * r * .0722,
      0,
      0,
      strength * g * .2126,
      neutral + strength * g * .7152,
      strength * g * .0722,
      0,
      0,
      strength * b * .2126,
      strength * b * .7152,
      neutral + strength * b * .0722,
      0,
      0,
      0,
      0,
      0,
      1,
      0,
    ]);
  }

  Color get daylightShade => Color.lerp(canvas, accent, .10)!;

  static const light = WeekGlassPalette(
    atmosphereOpacity: .52,
    canvas: Color(0xFFE6F1FF),
    sidebar: Color(0xFFE4EDFD),
    surface: Color(0xECFFFFFF),
    surfaceSoft: Color(0xBAFFFFFF),
    surfaceHover: Color(0xFAFFFFFF),
    text: Color(0xFF17223D),
    muted: Color(0xFF3E4E70),
    mutedSoft: Color(0xFF556688),
    line: Color(0xFFC2D4F2),
    lineStrong: Color(0xFFA2BCEB),
    accent: Color(0xFF3672EB),
    accentStrong: Color(0xFF285CC7),
    accentSoft: Color(0xFFD6E6FF),
    gridLine: Color(0xFFD2DFF5),
    gridSubline: Color(0xFFE2EBF9),
    weekend: Color(0xFFEDF2FC),
    currentTime: Color(0xFFC2357F),
    reflection: Color(0xFFF6FAFF),
    atmosphereTint: Color(0xFF70B6FF),
    backdropStart: Color(0xFFDCEEFF),
    backdropMiddle: Color(0xFFEDF0FF),
    backdropEnd: Color(0xFFD5F6FF),
    bloomPrimary: Color(0xFF70C2FF),
    bloomSecondary: Color(0xFF78F0E8),
    bloomAccent: Color(0xFFB39EFF),
  );

  static const dark = WeekGlassPalette(
    isDark: true,
    atmosphereOpacity: .68,
    canvas: Color(0xFF09132B),
    sidebar: Color(0xFF0F1A36),
    surface: Color(0xC2111D38),
    surfaceSoft: Color(0x7825385E),
    surfaceHover: Color(0xDA314770),
    text: Color(0xFFF2F7FF),
    muted: Color(0xFFBCD0F0),
    mutedSoft: Color(0xFF93A8CC),
    line: Color(0xFF364A70),
    lineStrong: Color(0xFF59719E),
    accent: Color(0xFF88B8FF),
    accentStrong: Color(0xFFA8CBFF),
    accentSoft: Color(0xFF2E3C66),
    gridLine: Color(0xFF2E4366),
    gridSubline: Color(0xFF1E304D),
    weekend: Color(0xFF15203C),
    currentTime: Color(0xFFF49BD0),
    reflection: Color(0xFFB8D6FF),
    atmosphereTint: Color(0xFF6BA6FF),
    backdropStart: Color(0xFF09132B),
    backdropMiddle: Color(0xFF101B3E),
    backdropEnd: Color(0xFF0A223B),
    bloomPrimary: Color(0xFF1D78E0),
    bloomSecondary: Color(0xFF0F99A8),
    bloomAccent: Color(0xFF6A3CE0),
  );

  Color get onCurrentTime => currentTime.computeLuminance() > .179
      ? const Color(0xFF11151C)
      : Colors.white;

  static WeekGlassPalette of(BuildContext context) =>
      Theme.of(context).extension<WeekGlassPalette>() ??
      (Theme.of(context).brightness == Brightness.dark ? dark : light);

  /// Fixed, curated pairs keep each skin legible in both appearances.
  static WeekGlassPalette forSkin(WeekGlassSkin skin, Brightness brightness) {
    final night = brightness == Brightness.dark;
    if (skin == WeekGlassSkin.moonstone) return night ? dark : light;
    final tones = switch (skin) {
      WeekGlassSkin.amethyst => (
        lightCanvas: const Color(0xFFEFE3FF),
        darkCanvas: const Color(0xFF140B2C),
        lightAccent: const Color(0xFF693AD1),
        darkAccent: const Color(0xFFE0BAFF),
        midTint: const Color(0xFFB585F7),
        darkSurface: const Color(0xFF372259),
        lightStops: const (
          Color(0xFFEBD9FF),
          Color(0xFFFCE3F9),
          Color(0xFFDFEBFF),
        ),
        darkStops: const (
          Color(0xFF140B2C),
          Color(0xFF221242),
          Color(0xFF16163C),
        ),
        lightBlooms: const (
          Color(0xFFBA85FF),
          Color(0xFFFF99DA),
          Color(0xFF87C2FF),
        ),
        darkBlooms: const (
          Color(0xFF8736F5),
          Color(0xFFD63394),
          Color(0xFF3A64E8),
        ),
      ),
      WeekGlassSkin.roseQuartz => (
        lightCanvas: const Color(0xFFFFE6F2),
        darkCanvas: const Color(0xFF240B1B),
        lightAccent: const Color(0xFFB82D66),
        darkAccent: const Color(0xFFFFB0D4),
        midTint: const Color(0xFFF588B8),
        darkSurface: const Color(0xFF52213F),
        lightStops: const (
          Color(0xFFFFE0EE),
          Color(0xFFFFF0DF),
          Color(0xFFFADDF7),
        ),
        darkStops: const (
          Color(0xFF240B1B),
          Color(0xFF361229),
          Color(0xFF22102C),
        ),
        lightBlooms: const (
          Color(0xFFFF8AC4),
          Color(0xFFFFBC80),
          Color(0xFFE394FF),
        ),
        darkBlooms: const (
          Color(0xFFDE317E),
          Color(0xFFDE643B),
          Color(0xFF9C36D6),
        ),
      ),
      WeekGlassSkin.champagne => (
        lightCanvas: const Color(0xFFFFF2D6),
        darkCanvas: const Color(0xFF211509),
        lightAccent: const Color(0xFF96580A),
        darkAccent: const Color(0xFFFFD47D),
        midTint: const Color(0xFFEDB655),
        darkSurface: const Color(0xFF4A331A),
        lightStops: const (
          Color(0xFFFFF0CE),
          Color(0xFFFFEAD4),
          Color(0xFFFDF2D8),
        ),
        darkStops: const (
          Color(0xFF211509),
          Color(0xFF33200D),
          Color(0xFF291611),
        ),
        lightBlooms: const (
          Color(0xFFFFCA57),
          Color(0xFFFFA678),
          Color(0xFFFFB8D4),
        ),
        darkBlooms: const (
          Color(0xFFD98D18),
          Color(0xFFD95632),
          Color(0xFFB85A82),
        ),
      ),
      WeekGlassSkin.glacier => (
        lightCanvas: const Color(0xFFDDF9F8),
        darkCanvas: const Color(0xFF061C24),
        lightAccent: const Color(0xFF0B6D78),
        darkAccent: const Color(0xFF82F0F5),
        midTint: const Color(0xFF5AD4DF),
        darkSurface: const Color(0xFF174552),
        lightStops: const (
          Color(0xFFD5F9F7),
          Color(0xFFE1F4FF),
          Color(0xFFDCFCEB),
        ),
        darkStops: const (
          Color(0xFF061C24),
          Color(0xFF0B2E38),
          Color(0xFF092233),
        ),
        lightBlooms: const (
          Color(0xFF4CE6D8),
          Color(0xFF6BC2FF),
          Color(0xFF7CF5B8),
        ),
        darkBlooms: const (
          Color(0xFF0BB8B2),
          Color(0xFF1D78DC),
          Color(0xFF12A87C),
        ),
      ),
      WeekGlassSkin.graphite => (
        lightCanvas: const Color(0xFFE8EEF8),
        darkCanvas: const Color(0xFF0F141F),
        lightAccent: const Color(0xFF3B4C69),
        darkAccent: const Color(0xFFCCDBF0),
        midTint: const Color(0xFF93ACCF),
        darkSurface: const Color(0xFF2A3447),
        lightStops: const (
          Color(0xFFE2E9F5),
          Color(0xFFEFF2FA),
          Color(0xFFE0E7F6),
        ),
        darkStops: const (
          Color(0xFF0F141F),
          Color(0xFF182030),
          Color(0xFF121828),
        ),
        lightBlooms: const (
          Color(0xFF9BB6E0),
          Color(0xFFBFC2F2),
          Color(0xFF8FD8E8),
        ),
        darkBlooms: const (
          Color(0xFF3B5F99),
          Color(0xFF594A8C),
          Color(0xFF286B82),
        ),
      ),
      WeekGlassSkin.moonstone => throw StateError('Default handled above'),
    };
    Color mix(Color a, Color b, double t) => Color.lerp(a, b, t)!;
    final canvas = night ? tones.darkCanvas : tones.lightCanvas;
    final stops = night ? tones.darkStops : tones.lightStops;
    final blooms = night ? tones.darkBlooms : tones.lightBlooms;
    final reflection = night
        ? tones.darkAccent
        : mix(tones.lightCanvas, Colors.white, .48);
    final foreground = night
        ? mix(Colors.white, tones.darkAccent, .12)
        : mix(const Color(0xFF171C2B), tones.lightAccent, .14);
    return WeekGlassPalette(
      skin: skin,
      isDark: night,
      atmosphereOpacity: night ? .68 : .52,
      atmosphereStrength: 1,
      cardBase: mix(canvas, tones.darkSurface, .40).withValues(alpha: .63),
      cardEdge: mix(canvas, tones.darkSurface, .65).withValues(alpha: .44),
      backdropStart: stops.$1,
      backdropMiddle: stops.$2,
      backdropEnd: stops.$3,
      bloomPrimary: blooms.$1,
      bloomSecondary: blooms.$2,
      bloomAccent: blooms.$3,
      canvas: canvas,
      sidebar: mix(canvas, tones.midTint, night ? .09 : .11),
      surface:
          (night
                  ? mix(canvas, tones.darkSurface, .24)
                  : mix(Colors.white, tones.lightCanvas, .14))
              .withValues(alpha: night ? .88 : .94),
      surfaceSoft: (night ? tones.darkSurface : Colors.white).withValues(
        alpha: night ? .56 : .72,
      ),
      surfaceHover:
          (night ? mix(tones.darkSurface, tones.darkAccent, .14) : Colors.white)
              .withValues(alpha: .97),
      text: foreground,
      muted: night
          ? mix(tones.darkAccent, Colors.white, .24)
          : mix(foreground, tones.lightAccent, .26),
      mutedSoft: night
          ? mix(tones.darkAccent, canvas, .22)
          : mix(foreground, tones.lightAccent, .46),
      line: mix(canvas, tones.midTint, night ? .32 : .42),
      lineStrong: mix(canvas, tones.midTint, night ? .62 : .68),
      accent: night ? tones.darkAccent : tones.lightAccent,
      accentStrong: night
          ? mix(tones.darkAccent, Colors.white, .12)
          : tones.lightAccent,
      accentSoft: mix(canvas, tones.midTint, night ? .22 : .26),
      gridLine: mix(canvas, tones.midTint, night ? .20 : .22),
      gridSubline: mix(canvas, tones.midTint, night ? .10 : .10),
      weekend: mix(canvas, tones.midTint, .07),
      currentTime: night ? tones.darkAccent : tones.lightAccent,
      reflection: reflection,
      atmosphereTint: tones.midTint,
      glassTop: mix(tones.darkSurface, tones.darkAccent, .28),
      glassMiddle: mix(canvas, tones.darkSurface, .40),
      glassBottom: mix(canvas, tones.darkSurface, .65),
      shadow: mix(const Color(0xFF080B14), tones.darkCanvas, .42),
    );
  }

  @override
  WeekGlassPalette copyWith({
    WeekGlassSkin? skin,
    bool? isDark,
    double? atmosphereOpacity,
    double? atmosphereStrength,
    Color? cardBase,
    Color? cardEdge,
    Color? backdropStart,
    Color? backdropMiddle,
    Color? backdropEnd,
    Color? bloomPrimary,
    Color? bloomSecondary,
    Color? bloomAccent,
    Color? canvas,
    Color? sidebar,
    Color? surface,
    Color? surfaceSoft,
    Color? surfaceHover,
    Color? text,
    Color? muted,
    Color? mutedSoft,
    Color? line,
    Color? lineStrong,
    Color? accent,
    Color? accentStrong,
    Color? accentSoft,
    Color? gridLine,
    Color? gridSubline,
    Color? weekend,
    Color? currentTime,
    Color? reflection,
    Color? atmosphereTint,
    Color? glassTop,
    Color? glassMiddle,
    Color? glassBottom,
    Color? shadow,
  }) => WeekGlassPalette(
    skin: skin ?? this.skin,
    isDark: isDark ?? this.isDark,
    atmosphereOpacity: atmosphereOpacity ?? this.atmosphereOpacity,
    atmosphereStrength: atmosphereStrength ?? this.atmosphereStrength,
    cardBase: cardBase ?? this.cardBase,
    cardEdge: cardEdge ?? this.cardEdge,
    backdropStart: backdropStart ?? this.backdropStart,
    backdropMiddle: backdropMiddle ?? this.backdropMiddle,
    backdropEnd: backdropEnd ?? this.backdropEnd,
    bloomPrimary: bloomPrimary ?? this.bloomPrimary,
    bloomSecondary: bloomSecondary ?? this.bloomSecondary,
    bloomAccent: bloomAccent ?? this.bloomAccent,
    canvas: canvas ?? this.canvas,
    sidebar: sidebar ?? this.sidebar,
    surface: surface ?? this.surface,
    surfaceSoft: surfaceSoft ?? this.surfaceSoft,
    surfaceHover: surfaceHover ?? this.surfaceHover,
    text: text ?? this.text,
    muted: muted ?? this.muted,
    mutedSoft: mutedSoft ?? this.mutedSoft,
    line: line ?? this.line,
    lineStrong: lineStrong ?? this.lineStrong,
    accent: accent ?? this.accent,
    accentStrong: accentStrong ?? this.accentStrong,
    accentSoft: accentSoft ?? this.accentSoft,
    gridLine: gridLine ?? this.gridLine,
    gridSubline: gridSubline ?? this.gridSubline,
    weekend: weekend ?? this.weekend,
    currentTime: currentTime ?? this.currentTime,
    reflection: reflection ?? this.reflection,
    atmosphereTint: atmosphereTint ?? this.atmosphereTint,
    glassTop: glassTop ?? this.glassTop,
    glassMiddle: glassMiddle ?? this.glassMiddle,
    glassBottom: glassBottom ?? this.glassBottom,
    shadow: shadow ?? this.shadow,
  );

  @override
  WeekGlassPalette lerp(covariant WeekGlassPalette? other, double t) {
    if (other == null) return this;
    return WeekGlassPalette(
      skin: t < .5 ? skin : other.skin,
      isDark: t < .5 ? isDark : other.isDark,
      atmosphereOpacity:
          atmosphereOpacity + (other.atmosphereOpacity - atmosphereOpacity) * t,
      atmosphereStrength:
          atmosphereStrength +
          (other.atmosphereStrength - atmosphereStrength) * t,
      cardBase: Color.lerp(cardBase, other.cardBase, t)!,
      cardEdge: Color.lerp(cardEdge, other.cardEdge, t)!,
      backdropStart: Color.lerp(backdropStart, other.backdropStart, t)!,
      backdropMiddle: Color.lerp(backdropMiddle, other.backdropMiddle, t)!,
      backdropEnd: Color.lerp(backdropEnd, other.backdropEnd, t)!,
      bloomPrimary: Color.lerp(bloomPrimary, other.bloomPrimary, t)!,
      bloomSecondary: Color.lerp(bloomSecondary, other.bloomSecondary, t)!,
      bloomAccent: Color.lerp(bloomAccent, other.bloomAccent, t)!,
      canvas: Color.lerp(canvas, other.canvas, t)!,
      sidebar: Color.lerp(sidebar, other.sidebar, t)!,
      surface: Color.lerp(surface, other.surface, t)!,
      surfaceSoft: Color.lerp(surfaceSoft, other.surfaceSoft, t)!,
      surfaceHover: Color.lerp(surfaceHover, other.surfaceHover, t)!,
      text: Color.lerp(text, other.text, t)!,
      muted: Color.lerp(muted, other.muted, t)!,
      mutedSoft: Color.lerp(mutedSoft, other.mutedSoft, t)!,
      line: Color.lerp(line, other.line, t)!,
      lineStrong: Color.lerp(lineStrong, other.lineStrong, t)!,
      accent: Color.lerp(accent, other.accent, t)!,
      accentStrong: Color.lerp(accentStrong, other.accentStrong, t)!,
      accentSoft: Color.lerp(accentSoft, other.accentSoft, t)!,
      gridLine: Color.lerp(gridLine, other.gridLine, t)!,
      gridSubline: Color.lerp(gridSubline, other.gridSubline, t)!,
      weekend: Color.lerp(weekend, other.weekend, t)!,
      currentTime: Color.lerp(currentTime, other.currentTime, t)!,
      reflection: Color.lerp(reflection, other.reflection, t)!,
      atmosphereTint: Color.lerp(atmosphereTint, other.atmosphereTint, t)!,
      glassTop: Color.lerp(glassTop, other.glassTop, t)!,
      glassMiddle: Color.lerp(glassMiddle, other.glassMiddle, t)!,
      glassBottom: Color.lerp(glassBottom, other.glassBottom, t)!,
      shadow: Color.lerp(shadow, other.shadow, t)!,
    );
  }

  /// One continuous optical surface; child regions remain transparent.
  CrystalDecoration glassDecoration({
    double radius = WeekGlassGeometry.radius,
    bool elevated = false,
    GlassLayer layer = GlassLayer.panel,
  }) => CrystalDecoration(
    dark: isDark,
    tint: isDark ? glassMiddle : reflection,
    ink: shadow,
    layer: elevated ? GlassLayer.overlay : layer,
    radius: radius,
  );

  Color eventColor(String key, {bool selected = false}) {
    final pair = switch (key) {
      'lavender' => (const Color(0xFFE7CCFF), const Color(0xFF642B9E)),
      'sage_green' => (const Color(0xFFB5F4E6), const Color(0xFF136960)),
      'soft_peach' => (const Color(0xFFFFD5B5), const Color(0xFF9C431C)),
      'rose' => (const Color(0xFFFFC1DF), const Color(0xFFA02460)),
      'warm_sand' => (const Color(0xFFFFEA9E), const Color(0xFF825808)),
      'slate' => (const Color(0xFFCEDCF8), const Color(0xFF334B7E)),
      'rainbow' => (const Color(0xFFD3BCFF), const Color(0xFF342051)),
      _ => (const Color(0xFFBEE3FF), const Color(0xFF1C579A)),
    };
    if (isDark) {
      final darkPair = switch (key) {
        'lavender' => (const Color(0xFF5A3494), const Color(0xFFF2DCFF)),
        'sage_green' => (const Color(0xFF1B6966), const Color(0xFFC2FAF0)),
        'soft_peach' => (const Color(0xFF884530), const Color(0xFFFFE2CF)),
        'rose' => (const Color(0xFF883262), const Color(0xFFFFD6EC)),
        'warm_sand' => (const Color(0xFF7B5E20), const Color(0xFFFFF0BD)),
        'slate' => (const Color(0xFF3A4E74), const Color(0xFFE3ECFF)),
        'rainbow' => (const Color(0xFF543F88), const Color(0xFFFFFFFF)),
        _ => (const Color(0xFF235690), const Color(0xFFCEE9FF)),
      };
      return selected ? darkPair.$2 : darkPair.$1;
    }
    return selected ? pair.$2 : pair.$1;
  }
}

class WeekGlassTheme {
  static final _themes =
      <(WeekGlassSkin, Brightness, TargetPlatform), ThemeData>{};

  static ThemeData light({WeekGlassSkin skin = WeekGlassSkin.moonstone}) =>
      _forSkin(skin, Brightness.light);
  static ThemeData dark({WeekGlassSkin skin = WeekGlassSkin.moonstone}) =>
      _forSkin(skin, Brightness.dark);

  // Preserve the theme and its palette identity on unrelated widget updates.
  static ThemeData _forSkin(WeekGlassSkin skin, Brightness brightness) {
    final platform = defaultTargetPlatform;
    return _themes.putIfAbsent(
      (skin, brightness, platform),
      () => _build(
        WeekGlassPalette.forSkin(skin, brightness),
        brightness,
        platform,
      ),
    );
  }

  static ThemeData _build(
    WeekGlassPalette palette,
    Brightness brightness,
    TargetPlatform platform,
  ) {
    final scheme = ColorScheme(
      brightness: brightness,
      primary: palette.accentStrong,
      onPrimary: brightness == Brightness.dark
          ? palette.canvas
          : const Color(0xFFFFFFFF),
      secondary: palette.accent,
      onSecondary: brightness == Brightness.dark
          ? palette.canvas
          : const Color(0xFFFFFFFF),
      error: brightness == Brightness.dark
          ? const Color(0xFFF0A5A5)
          : const Color(0xFFA63244),
      onError: const Color(0xFFFFFFFF),
      surface: palette.surface,
      onSurface: palette.text,
      surfaceContainerHighest: palette.surfaceSoft,
      onSurfaceVariant: palette.muted,
      outline: palette.lineStrong,
      outlineVariant: palette.line,
      shadow: palette.shadow,
      scrim: palette.shadow.withValues(alpha: .60),
      inverseSurface: palette.text,
      onInverseSurface: palette.canvas,
      inversePrimary: palette.accent,
    );

    return ThemeData(
      useMaterial3: true,
      extensions: [palette],
      brightness: brightness,
      platform: platform,
      colorScheme: scheme,
      fontFamily: 'WeekGlassSans',
      fontFamilyFallback: const ['Noto Sans CJK SC', 'sans-serif'],
      scaffoldBackgroundColor: palette.canvas,
      canvasColor: palette.canvas,
      dividerColor: palette.line,
      splashFactory: NoSplash.splashFactory,
      visualDensity: VisualDensity.standard,
      dialogTheme: const DialogThemeData(shape: WeekGlassGeometry.shape),
      cardTheme: const CardThemeData(shape: WeekGlassGeometry.shape),
      snackBarTheme: const SnackBarThemeData(shape: WeekGlassGeometry.shape),
      popupMenuTheme: const PopupMenuThemeData(shape: WeekGlassGeometry.shape),
      menuTheme: const MenuThemeData(
        style: MenuStyle(
          shape: WidgetStatePropertyAll(WeekGlassGeometry.shape),
        ),
      ),
      datePickerTheme: const DatePickerThemeData(
        shape: WeekGlassGeometry.shape,
      ),
      timePickerTheme: const TimePickerThemeData(
        shape: WeekGlassGeometry.shape,
      ),
      filledButtonTheme: const FilledButtonThemeData(
        style: ButtonStyle(
          shape: WidgetStatePropertyAll(WeekGlassGeometry.shape),
        ),
      ),
      elevatedButtonTheme: const ElevatedButtonThemeData(
        style: ButtonStyle(
          shape: WidgetStatePropertyAll(WeekGlassGeometry.shape),
        ),
      ),
      outlinedButtonTheme: const OutlinedButtonThemeData(
        style: ButtonStyle(
          shape: WidgetStatePropertyAll(WeekGlassGeometry.shape),
        ),
      ),
      textButtonTheme: const TextButtonThemeData(
        style: ButtonStyle(
          shape: WidgetStatePropertyAll(WeekGlassGeometry.shape),
        ),
      ),
      segmentedButtonTheme: const SegmentedButtonThemeData(
        style: ButtonStyle(
          shape: WidgetStatePropertyAll(WeekGlassGeometry.shape),
        ),
      ),
      chipTheme: const ChipThemeData(shape: WeekGlassGeometry.shape),
      textSelectionTheme: TextSelectionThemeData(
        cursorColor: palette.accentStrong,
        selectionColor: palette.accent.withValues(alpha: 0.22),
        selectionHandleColor: palette.accent,
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: palette.surfaceSoft,
        hintStyle: TextStyle(color: palette.mutedSoft, fontSize: 13),
        labelStyle: TextStyle(color: palette.muted, fontSize: 12),
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 13,
          vertical: 12,
        ),
        border: OutlineInputBorder(
          borderRadius: WeekGlassGeometry.corners,
          borderSide: BorderSide(color: palette.lineStrong),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: WeekGlassGeometry.corners,
          borderSide: BorderSide(color: palette.line),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: WeekGlassGeometry.corners,
          borderSide: BorderSide(color: palette.accent, width: 1.3),
        ),
      ),
      tooltipTheme: TooltipThemeData(
        decoration: BoxDecoration(
          color: palette.isDark ? palette.glassBottom : palette.text,
          borderRadius: WeekGlassGeometry.corners,
        ),
        textStyle: const TextStyle(color: Colors.white, fontSize: 11),
      ),
    );
  }
}
