import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:flutter/material.dart';

import 'weekglass_skin.dart';
import 'weekglass_theme.dart';

/// Window skin backdrop supporting both multi-hue aurora gradients and pure
/// uniform solid colors, decoupled from continuous color saturation [strength]
/// (`0% ~ 125%`).
class WeekGlassBackdrop extends StatelessWidget {
  const WeekGlassBackdrop({
    super.key,
    required this.palette,
    this.style = BackdropStyle.gradient,
    this.strength = defaultStrength,
    this.atmosphereImage,
    this.child,
  });

  static const double defaultStrength = 0.80;
  static const double maxStrength = 1.25;

  static double normalizeStrength(double value) =>
      value.isFinite ? value.clamp(0.0, maxStrength) : defaultStrength;

  final WeekGlassPalette palette;
  final BackdropStyle style;
  final double strength;
  final ImageProvider? atmosphereImage;
  final Widget? child;

  @override
  Widget build(BuildContext context) {
    final s = normalizeStrength(strength);
    final showAtmosphere = style == BackdropStyle.gradient;
    final atmosphereAlpha = !showAtmosphere
        ? 0.0
        : palette.isDark
        ? (palette.atmosphereOpacity * .78 * (s / 1.0).clamp(0.0, 1.15))
              .clamp(0.0, 1.0)
        : (palette.atmosphereOpacity * .34 * (s / 1.0).clamp(0.0, 1.10))
              .clamp(0.0, 1.0);
    return Stack(
      fit: StackFit.expand,
      children: [
        Positioned.fill(
          child: CustomPaint(
            painter: _AuroraBackdropPainter(
              palette: palette,
              style: style,
              strength: s,
            ),
          ),
        ),
        if (atmosphereImage != null && atmosphereAlpha > 0.005)
          Positioned.fill(
            child: IgnorePointer(
              child: DecoratedBox(
                decoration: BoxDecoration(
                  image: DecorationImage(
                    image: atmosphereImage!,
                    fit: BoxFit.cover,
                    opacity: atmosphereAlpha,
                    colorFilter: palette.atmosphereFilter,
                  ),
                ),
              ),
            ),
          ),
        if (child != null) child!,
      ],
    );
  }
}

class _AuroraBackdropPainter extends CustomPainter {
  const _AuroraBackdropPainter({
    required this.palette,
    required this.style,
    required this.strength,
  });

  final WeekGlassPalette palette;
  final BackdropStyle style;
  final double strength;

  @override
  void paint(Canvas canvas, Size size) {
    if (size.isEmpty) return;
    final rect = Offset.zero & size;
    final dark = palette.isDark;
    final s = strength;

    // 0% starts from a pure neutral minimal canvas so sliding 0% -> 125%
    // produces an unmistakable, continuous transformation in both styles.
    final neutral = dark ? const Color(0xFF0C101A) : const Color(0xFFF6F8FC);
    if (s <= 0.001) {
      canvas.drawRect(rect, Paint()..color = neutral);
      return;
    }

    final baseT = (s / 1.0).clamp(0.0, 1.0);
    final overdrive = ((s - 1.0) / 0.25).clamp(0.0, 1.0);

    if (style == BackdropStyle.solid) {
      // Pure uniform solid skin tone scaled smoothly from 0% (neutral) to
      // 100% (luminous skin canvas) and 125% (richer vibrant solid tone).
      final base = Color.lerp(
        neutral,
        dark
            ? Color.lerp(palette.canvas, palette.bloomPrimary, .22)!
            : Color.lerp(palette.canvas, palette.bloomPrimary, .28)!,
        baseT,
      )!;
      final solid = overdrive > 0
          ? Color.lerp(
              base,
              palette.bloomPrimary,
              overdrive * (dark ? 0.24 : 0.30),
            )!
          : base;
      canvas.drawRect(rect, Paint()..color = solid);
      return;
    }

    Color stopColor(Color target, Color bloom) {
      final base = Color.lerp(neutral, target, baseT)!;
      if (overdrive <= 0) return base;
      return Color.lerp(base, bloom, overdrive * (dark ? 0.22 : 0.28))!;
    }

    // 1. Continuous diagonal multi-stop base gradient scaled by strength.
    canvas.drawRect(
      rect,
      Paint()
        ..shader = LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          stops: const [0, .52, 1],
          colors: [
            stopColor(palette.backdropStart, palette.bloomPrimary),
            stopColor(palette.backdropMiddle, palette.bloomSecondary),
            stopColor(palette.backdropEnd, palette.bloomAccent),
          ],
        ).createShader(rect),
    );

    // 2. Overlapping multi-hue aurora blooms concentrated along the window
    //    perimeter and corners so the outer frame shines with energy.
    final intensity = math.pow(s, 0.92).toDouble();
    final spread = 0.84 + 0.24 * (s / WeekGlassBackdrop.maxStrength);

    void paintBloom(
      Offset centerFraction,
      double radiusFraction,
      Color color,
      double baseAlpha,
    ) {
      final alpha = (baseAlpha * intensity).clamp(0.0, 0.94);
      if (alpha <= 0.001) return;
      final center = Offset(
        size.width * centerFraction.dx,
        size.height * centerFraction.dy,
      );
      final radius =
          math.max(size.width, size.height) * radiusFraction * spread;
      canvas.drawRect(
        rect,
        Paint()
          ..shader = ui.Gradient.radial(
            center,
            radius,
            [
              color.withValues(alpha: alpha),
              color.withValues(alpha: alpha * .45),
              color.withValues(alpha: 0),
            ],
            const [0.0, 0.50, 1.0],
          ),
      );
    }

    paintBloom(
      const Offset(0.06, 0.05),
      0.60,
      palette.bloomPrimary,
      dark ? 0.52 : 0.62,
    );
    paintBloom(
      const Offset(0.94, 0.10),
      0.54,
      palette.bloomSecondary,
      dark ? 0.44 : 0.54,
    );
    paintBloom(
      const Offset(0.88, 0.94),
      0.62,
      palette.bloomAccent,
      dark ? 0.50 : 0.58,
    );
    paintBloom(
      const Offset(0.12, 0.92),
      0.52,
      palette.bloomSecondary,
      dark ? 0.34 : 0.44,
    );
    if (overdrive > 0.01) {
      paintBloom(
        const Offset(0.52, 0.02),
        0.46,
        palette.bloomPrimary,
        (dark ? 0.26 : 0.30) * overdrive,
      );
    }

    // 3. Soft diagonal specular light sheen across the outer glass field.
    canvas.drawRect(
      rect,
      Paint()
        ..shader = LinearGradient(
          begin: const Alignment(-0.85, -1.0),
          end: const Alignment(0.85, 0.9),
          stops: const [0.0, 0.34, 0.62, 1.0],
          colors: dark
              ? [
                  Colors.white.withValues(alpha: (0.055 * baseT).clamp(0, .08)),
                  Colors.white.withValues(alpha: 0.0),
                  palette.bloomAccent.withValues(
                    alpha: (0.09 * intensity).clamp(0.0, 0.16),
                  ),
                  Colors.white.withValues(alpha: 0.0),
                ]
              : [
                  Colors.white.withValues(alpha: 0.28 * baseT),
                  Colors.white.withValues(alpha: 0.03 * baseT),
                  Colors.white.withValues(alpha: 0.16 * baseT),
                  Colors.white.withValues(alpha: 0.0),
                ],
        ).createShader(rect),
    );
  }

  @override
  bool shouldRepaint(_AuroraBackdropPainter oldDelegate) =>
      palette != oldDelegate.palette ||
      style != oldDelegate.style ||
      strength != oldDelegate.strength;
}
