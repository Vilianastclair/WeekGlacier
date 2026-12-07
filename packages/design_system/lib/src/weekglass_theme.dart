import 'weekglass_geometry.dart';
import 'weekglass_skin.dart';
import 'crystal_decoration.dart';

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
    this.backdropStart = const Color(0xFFEAF4FF),
    this.backdropMiddle = const Color(0xFFF4F1FF),
    this.backdropEnd = const Color(0xFFE5F9FF),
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
    canvas: Color(0xFFEDF4FF),
    sidebar: Color(0xFFEAF0FC),
    surface: Color(0xEAFFFFFF),
    surfaceSoft: Color(0xB8FFFFFF),
    surfaceHover: Color(0xFAFFFFFF),
    text: Color(0xFF1B2542),
    muted: Color(0xFF49597A),
    mutedSoft: Color(0xFF607091),
    line: Color(0xFFC9D7F2),
    lineStrong: Color(0xFFAEC3EA),
    accent: Color(0xFF3B76EB),
    accentStrong: Color(0xFF2C60CA),
    accentSoft: Color(0xFFDCE8FF),
    gridLine: Color(0xFFD9E3F5),
    gridSubline: Color(0xFFE7EEF9),
    weekend: Color(0xFFF1F4FC),
    currentTime: Color(0xFFC2357F),
    reflection: Color(0xFFF6FAFF),
    atmosphereTint: Color(0xFF7CAEFF),
    backdropStart: Color(0xFFE8F4FF),
    backdropMiddle: Color(0xFFF3F0FF),
    backdropEnd: Color(0xFFE4FAFF),
  );

  static const dark = WeekGlassPalette(
    isDark: true,
    atmosphereOpacity: .68,
    canvas: Color(0xFF0A1022),
    sidebar: Color(0xFF101930),
    surface: Color(0xC2111C35),
    surfaceSoft: Color(0x78253659),
    surfaceHover: Color(0xDA31446A),
    text: Color(0xFFF0F5FF),
    muted: Color(0xFFB7C7E6),
    mutedSoft: Color(0xFF8FA2C4),
    line: Color(0xFF354769),
    lineStrong: Color(0xFF566B92),
    accent: Color(0xFF8AB6FF),
    accentStrong: Color(0xFFA8C8FF),
    accentSoft: Color(0xFF2E3A5E),
    gridLine: Color(0xFF2E4060),
    gridSubline: Color(0xFF1F2E48),
    weekend: Color(0xFF161F38),
    currentTime: Color(0xFFF49BD0),
    reflection: Color(0xFFB8D4FF),
    atmosphereTint: Color(0xFF7BA9F2),
    backdropStart: Color(0xFF0A1128),
    backdropMiddle: Color(0xFF121B3A),
    backdropEnd: Color(0xFF0B2238),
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
        lightCanvas: const Color(0xFFF4EEFF),
        darkCanvas: const Color(0xFF130D24),
        lightAccent: const Color(0xFF693AD1),
        darkAccent: const Color(0xFFDDB6FF),
        midTint: const Color(0xFFB48CF2),
        darkSurface: const Color(0xFF352354),
        lightStops: const (
          Color(0xFFF2E9FF),
          Color(0xFFFCEBFF),
          Color(0xFFE8EEFF),
        ),
        darkStops: const (
          Color(0xFF130D24),
          Color(0xFF22133D),
          Color(0xFF151738),
        ),
      ),
      WeekGlassSkin.roseQuartz => (
        lightCanvas: const Color(0xFFFFF0F6),
        darkCanvas: const Color(0xFF210E1A),
        lightAccent: const Color(0xFFB82D66),
        darkAccent: const Color(0xFFFFAAD0),
        midTint: const Color(0xFFF291B9),
        darkSurface: const Color(0xFF4E233C),
        lightStops: const (
          Color(0xFFFFEBF4),
          Color(0xFFFFF3E8),
          Color(0xFFFCE8F8),
        ),
        darkStops: const (
          Color(0xFF210E1A),
          Color(0xFF331429),
          Color(0xFF22122B),
        ),
      ),
      WeekGlassSkin.champagne => (
        lightCanvas: const Color(0xFFFFF7E8),
        darkCanvas: const Color(0xFF1F160C),
        lightAccent: const Color(0xFF96580A),
        darkAccent: const Color(0xFFFFD178),
        midTint: const Color(0xFFE8B86A),
        darkSurface: const Color(0xFF47331D),
        lightStops: const (
          Color(0xFFFFF6E3),
          Color(0xFFFFF0DA),
          Color(0xFFFDF8ED),
        ),
        darkStops: const (
          Color(0xFF1F160C),
          Color(0xFF302111),
          Color(0xFF261810),
        ),
      ),
      WeekGlassSkin.glacier => (
        lightCanvas: const Color(0xFFE8FAFC),
        darkCanvas: const Color(0xFF081B21),
        lightAccent: const Color(0xFF0B6D78),
        darkAccent: const Color(0xFF80ECF2),
        midTint: const Color(0xFF6FD3DE),
        darkSurface: const Color(0xFF19434D),
        lightStops: const (
          Color(0xFFE2F9FC),
          Color(0xFFEBF7FF),
          Color(0xFFE6FCF4),
        ),
        darkStops: const (
          Color(0xFF081B21),
          Color(0xFF0E2D36),
          Color(0xFF0B2230),
        ),
      ),
      WeekGlassSkin.graphite => (
        lightCanvas: const Color(0xFFEFF3F8),
        darkCanvas: const Color(0xFF12161E),
        lightAccent: const Color(0xFF3E4D66),
        darkAccent: const Color(0xFFC8D6EA),
        midTint: const Color(0xFF9CB0CC),
        darkSurface: const Color(0xFF2B3342),
        lightStops: const (
          Color(0xFFECF1F8),
          Color(0xFFF6F8FC),
          Color(0xFFE7EEF8),
        ),
        darkStops: const (
          Color(0xFF12161E),
          Color(0xFF1B222F),
          Color(0xFF131926),
        ),
      ),
      WeekGlassSkin.moonstone => throw StateError('Default handled above'),
    };
    Color mix(Color a, Color b, double t) => Color.lerp(a, b, t)!;
    final canvas = night ? tones.darkCanvas : tones.lightCanvas;
    final stops = night ? tones.darkStops : tones.lightStops;
    final reflection = night
        ? tones.darkAccent
        : mix(tones.lightCanvas, Colors.white, .48);
    final foreground = night
        ? mix(Colors.white, tones.darkAccent, .12)
        : mix(const Color(0xFF1A1F2E), tones.lightAccent, .14);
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
      canvas: canvas,
      sidebar: mix(canvas, tones.midTint, night ? .09 : .11),
      surface:
          (night
                  ? mix(canvas, tones.darkSurface, .24)
                  : mix(Colors.white, tones.lightCanvas, .16))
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
          : mix(foreground, tones.lightAccent, .30),
      mutedSoft: night
          ? mix(tones.darkAccent, canvas, .22)
          : mix(foreground, tones.lightAccent, .50),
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
        _ => (const Color(0xFF235690), const Color(0xFFCEE9FF)),
      };
      return selected ? darkPair.$2 : darkPair.$1;
    }
    return selected ? pair.$2 : pair.$1;
  }
}

class WeekGlassTheme {
  static ThemeData light({WeekGlassSkin skin = WeekGlassSkin.moonstone}) =>
      _build(
        WeekGlassPalette.forSkin(skin, Brightness.light),
        Brightness.light,
      );
  static ThemeData dark({WeekGlassSkin skin = WeekGlassSkin.moonstone}) =>
      _build(WeekGlassPalette.forSkin(skin, Brightness.dark), Brightness.dark);

  static ThemeData _build(WeekGlassPalette palette, Brightness brightness) {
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
