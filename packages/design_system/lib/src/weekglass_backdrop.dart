import 'dart:ui' as ui;

import 'package:flutter/material.dart';

import 'weekglass_skin.dart';
import 'weekglass_theme.dart';

/// Multi-hue luminous aurora mesh backdrop tailored to each skin.
///
/// Replaces the dull monochrome wash with bright, layered chromatic light
/// blooms plus subtle curved glass highlights while preserving crisp contrast
/// under translucent calendar panels.
class WeekGlassBackdrop extends StatelessWidget {
  const WeekGlassBackdrop({
    super.key,
    required this.palette,
    this.vibrancy = BackdropVibrancy.lively,
    this.atmosphereImage,
    this.child,
  });

  final WeekGlassPalette palette;
  final BackdropVibrancy vibrancy;
  final ImageProvider? atmosphereImage;
  final Widget? child;

  @override
  Widget build(BuildContext context) {
    return Stack(
      fit: StackFit.expand,
      children: [
        Positioned.fill(
          child: CustomPaint(
            painter: _AuroraBackdropPainter(
              palette: palette,
              vibrancy: vibrancy,
            ),
          ),
        ),
        if (atmosphereImage != null)
          Positioned.fill(
            child: IgnorePointer(
              child: DecoratedBox(
                decoration: BoxDecoration(
                  image: DecorationImage(
                    image: atmosphereImage!,
                    fit: BoxFit.cover,
                    opacity: palette.isDark
                        ? (palette.atmosphereOpacity * .82).clamp(0.0, 1.0)
                        : (palette.atmosphereOpacity * .42).clamp(0.0, 1.0),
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
  const _AuroraBackdropPainter({required this.palette, required this.vibrancy});

  final WeekGlassPalette palette;
  final BackdropVibrancy vibrancy;

  @override
  void paint(Canvas canvas, Size size) {
    if (size.isEmpty) return;
    final rect = Offset.zero & size;
    final dark = palette.isDark;
    final factor = vibrancy.factor;

    // 1. Vibrant diagonal multi-stop base gradient.
    canvas.drawRect(
      rect,
      Paint()..shader = palette.backdropGradient.createShader(rect),
    );

    // 2. Four overlapping luminous aurora/prism light blooms in harmonious
    //    neighboring hues so the backdrop feels genuinely alive and dimensional.
    void paintBloom(
      Offset centerFraction,
      double radiusFraction,
      Color color,
      double baseAlpha,
    ) {
      final alpha = (baseAlpha * factor).clamp(0.0, 0.92);
      if (alpha <= 0.001) return;
      final center = Offset(
        size.width * centerFraction.dx,
        size.height * centerFraction.dy,
      );
      final radius =
          (size.width > size.height ? size.width : size.height) *
          radiusFraction;
      canvas.drawRect(
        rect,
        Paint()
          ..shader = ui.Gradient.radial(
            center,
            radius,
            [
              color.withValues(alpha: alpha),
              color.withValues(alpha: alpha * .46),
              color.withValues(alpha: 0),
            ],
            const [0.0, 0.48, 1.0],
          ),
      );
    }

    paintBloom(
      const Offset(0.08, 0.06),
      0.66,
      palette.bloomPrimary,
      dark ? 0.56 : 0.64,
    );
    paintBloom(
      const Offset(0.92, 0.14),
      0.58,
      palette.bloomSecondary,
      dark ? 0.46 : 0.56,
    );
    paintBloom(
      const Offset(0.84, 0.92),
      0.68,
      palette.bloomAccent,
      dark ? 0.54 : 0.60,
    );
    paintBloom(
      const Offset(0.16, 0.88),
      0.56,
      palette.bloomSecondary,
      dark ? 0.34 : 0.44,
    );

    // 3. Soft diagonal crystalline light ribbon across the upper-center to
    //    impart airy sheen without dulling or greying the colors.
    canvas.drawRect(
      rect,
      Paint()
        ..shader = LinearGradient(
          begin: const Alignment(-0.85, -1.0),
          end: const Alignment(0.85, 0.9),
          stops: const [0.0, 0.34, 0.62, 1.0],
          colors: dark
              ? [
                  Colors.white.withValues(alpha: 0.06 * factor.clamp(0.6, 1.2)),
                  Colors.white.withValues(alpha: 0.0),
                  palette.bloomAccent.withValues(
                    alpha: (0.10 * factor).clamp(0.0, 0.20),
                  ),
                  Colors.white.withValues(alpha: 0.0),
                ]
              : [
                  Colors.white.withValues(alpha: 0.32),
                  Colors.white.withValues(alpha: 0.04),
                  Colors.white.withValues(alpha: 0.18),
                  Colors.white.withValues(alpha: 0.0),
                ],
        ).createShader(rect),
    );
  }

  @override
  bool shouldRepaint(_AuroraBackdropPainter oldDelegate) =>
      palette != oldDelegate.palette || vibrancy != oldDelegate.vibrancy;
}
