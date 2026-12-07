import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:weekglass_design_system/weekglass_design_system.dart';

/// The atmosphere is immutable between appearance/size changes. Blur it once
/// in its own retained layer, then paint the low-frequency moving reflection.
/// A calendar above this backdrop does not need to blur a changing full screen.
class MobileGlassBackdrop extends StatelessWidget {
  const MobileGlassBackdrop({
    super.key,
    required this.child,
    this.vibrancy = BackdropVibrancy.lively,
  });

  final Widget child;
  final BackdropVibrancy vibrancy;
  static final _atmosphereBlur = ui.ImageFilter.blur(sigmaX: 12, sigmaY: 12);

  @override
  Widget build(BuildContext context) {
    final palette = WeekGlassPalette.of(context);
    return Stack(
      fit: StackFit.expand,
      children: [
        Positioned.fill(
          child: RepaintBoundary(
            key: const ValueKey('mobile-static-atmosphere'),
            child: ImageFiltered(
              imageFilter: _atmosphereBlur,
              child: WeekGlassBackdrop(
                palette: palette,
                vibrancy: vibrancy,
                atmosphereImage: const AssetImage(
                  'assets/brand/atmosphere.png',
                ),
              ),
            ),
          ),
        ),
        LiquidGlassSurface(
          background: true,
          colorKey: 'mist_blue',
          child: child,
        ),
      ],
    );
  }
}
