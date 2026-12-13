import 'dart:math' as math;
import 'dart:async';
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart';

import 'weekglass_geometry.dart';
import 'weekglass_skin.dart';

/// Shared material resources. A shader instance belongs to one painted surface;
/// the compiled program and animation clock are shared by the whole window.
abstract final class LiquidGlass {
  static const defaultStrength = .72;
  static const maxStrength = 1.25;
  static ui.FragmentProgram? _program;
  static ui.FragmentProgram? _mobileProgram;
  static ui.Image? _noise;
  static Future<void>? _loading;

  /// Preload once at application startup, before creating the first scope.
  static Future<void> load() => _loading ??= _load();
  static Future<void> _load() async {
    await Future.wait([_loadDesktop(), _loadMobile()]);
  }

  static Future<void> _loadMobile() async {
    try {
      _mobileProgram = await ui.FragmentProgram.fromAsset(
        'packages/weekglass_design_system/shaders/liquid_glass_mobile.frag',
      );
    } catch (error) {
      debugPrint('WeekGlass mobile liquid material unavailable: $error');
    }
  }

  static Future<void> _loadDesktop() async {
    try {
      // The approved lattice is immutable: calculate its hashes once, then
      // let the GPU interpolate a small shared texture instead of evaluating
      // dozens of trigonometric hashes per pixel on every surface/frame.
      const edge = 129;
      final bytes = Uint8List(edge * edge * 4);
      for (var y = 0; y < edge; y++) {
        for (var x = 0; x < edge; x++) {
          final hash =
              math.sin((x % 128) * 127.1 + (y % 128) * 311.7) * 43758.5453123;
          final value = ((hash - hash.floor()) * 255).round();
          final offset = (y * edge + x) * 4;
          bytes[offset] = bytes[offset + 1] = bytes[offset + 2] = value;
          bytes[offset + 3] = 255;
        }
      }
      final ready = Completer<ui.Image>();
      ui.decodeImageFromPixels(
        bytes,
        edge,
        edge,
        ui.PixelFormat.rgba8888,
        ready.complete,
      );
      _noise = await ready.future;
      _program = await ui.FragmentProgram.fromAsset(
        'packages/weekglass_design_system/shaders/liquid_glass.frag',
      );
    } catch (error) {
      // A graphics/asset failure leaves a quiet, translucent static material.
      debugPrint('WeekGlass liquid material unavailable: $error');
    }
  }

  static double normalizeStrength(double value) =>
      value.isFinite ? value.clamp(0, maxStrength) : defaultStrength;

  static Color tint(String key) => switch (key) {
    'lavender' => const Color.fromRGBO(190, 126, 250, 1),
    'sage_green' => const Color.fromRGBO(68, 212, 198, 1),
    'soft_peach' => const Color.fromRGBO(255, 162, 108, 1),
    'rose' => const Color.fromRGBO(250, 120, 184, 1),
    'warm_sand' => const Color.fromRGBO(245, 200, 78, 1),
    'slate' => const Color.fromRGBO(138, 168, 232, 1),
    _ => const Color.fromRGBO(94, 174, 255, 1),
  };

  /// Pigments for daylight event glass, before mixing with the lake light.
  static Color daylightEventTint(String key) => switch (key) {
    'lavender' => const Color(0xFFB35BFF),
    'sage_green' => const Color(0xFF22C7B4),
    'soft_peach' => const Color(0xFFFF8A47),
    'rose' => const Color(0xFFFF529F),
    'warm_sand' => const Color(0xFFFFC117),
    'slate' => const Color(0xFF6B8EE0),
    _ => const Color(0xFF3A9BFF),
  };

  /// Harmonious neighboring pigment for dual-tone flowing gradients in daylight.
  static Color daylightSecondaryTint(String key) => switch (key) {
    'lavender' => const Color(0xFFE77DFF),
    'sage_green' => const Color(0xFF6CF0CA),
    'soft_peach' => const Color(0xFFFFC26B),
    'rose' => const Color(0xFFFF92C8),
    'warm_sand' => const Color(0xFFFFE652),
    'slate' => const Color(0xFF9FB4F5),
    _ => const Color(0xFF62D8FF),
  };

  /// Harmonious neighboring pigment for dual-tone flowing gradients at night.
  static Color darkSecondaryTint(String key) => switch (key) {
    'lavender' => const Color(0xFFE58FFF),
    'sage_green' => const Color(0xFF5CF2D6),
    'soft_peach' => const Color(0xFFFFB57A),
    'rose' => const Color(0xFFFF8EC8),
    'warm_sand' => const Color(0xFFFFDB70),
    'slate' => const Color(0xFFA8C2FF),
    _ => const Color(0xFF66DCFF),
  };

  /// Luminous dual-tone gradient stops for vibrant daylight event cards.
  static ({Color top, Color bottom, Color rim, Color glow})
  vibrantLightGradient(String key) => switch (key) {
    'lavender' => (
      top: const Color(0xFFF6E4FF),
      bottom: const Color(0xFFD89EFF),
      rim: const Color(0xFFC07BFF),
      glow: const Color(0xFFAE5EFF),
    ),
    'sage_green' => (
      top: const Color(0xFFD6FDF3),
      bottom: const Color(0xFF7CEBD7),
      rim: const Color(0xFF3CD4BA),
      glow: const Color(0xFF22C9AD),
    ),
    'soft_peach' => (
      top: const Color(0xFFFFEEDD),
      bottom: const Color(0xFFFFBA87),
      rim: const Color(0xFFFF9654),
      glow: const Color(0xFFFF843E),
    ),
    'rose' => (
      top: const Color(0xFFFFE1EF),
      bottom: const Color(0xFFFF9AC8),
      rim: const Color(0xFFFF6EB1),
      glow: const Color(0xFFFF55A2),
    ),
    'warm_sand' => (
      top: const Color(0xFFFFF8C6),
      bottom: const Color(0xFFFFDA6E),
      rim: const Color(0xFFF2BE36),
      glow: const Color(0xFFF5B722),
    ),
    'slate' => (
      top: const Color(0xFFE7F0FF),
      bottom: const Color(0xFFB3C9F7),
      rim: const Color(0xFF83A3EB),
      glow: const Color(0xFF6B8EE6),
    ),
    _ => (
      top: const Color(0xFFDCF3FF),
      bottom: const Color(0xFF94CEFF),
      rim: const Color(0xFF62B3FF),
      glow: const Color(0xFF42A2FF),
    ),
  };

  /// Luminous aurora-jewel gradient stops for vibrant dark-mode event cards.
  static ({Color top, Color bottom, Color rim, Color glow}) vibrantDarkGradient(
    String key,
  ) => switch (key) {
    'lavender' => (
      top: const Color(0xFF593199),
      bottom: const Color(0xFF8C52E0),
      rim: const Color(0xFFE6BDFF),
      glow: const Color(0xFFC080FF),
    ),
    'sage_green' => (
      top: const Color(0xFF136661),
      bottom: const Color(0xFF1FA396),
      rim: const Color(0xFF86FAE8),
      glow: const Color(0xFF3CE0CA),
    ),
    'soft_peach' => (
      top: const Color(0xFF85382B),
      bottom: const Color(0xFFC95A3A),
      rim: const Color(0xFFFFC299),
      glow: const Color(0xFFFF925C),
    ),
    'rose' => (
      top: const Color(0xFF852960),
      bottom: const Color(0xFFCC408C),
      rim: const Color(0xFFFFAED8),
      glow: const Color(0xFFFF6BB8),
    ),
    'warm_sand' => (
      top: const Color(0xFF785514),
      bottom: const Color(0xFFB8831C),
      rim: const Color(0xFFFFE68C),
      glow: const Color(0xFFFFCA47),
    ),
    'slate' => (
      top: const Color(0xFF344A75),
      bottom: const Color(0xFF5575B0),
      rim: const Color(0xFFBCD3FF),
      glow: const Color(0xFF84A8F2),
    ),
    _ => (
      top: const Color(0xFF1E5594),
      bottom: const Color(0xFF2E84DB),
      rim: const Color(0xFF8CD0FF),
      glow: const Color(0xFF52B0FF),
    ),
  };

  static double phase(String key) => switch (key) {
    'lavender' => 7.3,
    'sage_green' => 14.6,
    'soft_peach' => 21.9,
    'rose' => 29.2,
    'warm_sand' => 36.5,
    'slate' => 43.8,
    _ => 0,
  };
}

/// One repaint clock, no per-frame widget builds or calendar layout changes.
/// Pause preserves the current reflection. Hidden windows, reduced motion and
/// muted routes do not advance it. No listeners means no scheduled frames.
class LiquidGlassScope extends StatefulWidget {
  const LiquidGlassScope({
    super.key,
    required this.child,
    this.strength = LiquidGlass.defaultStrength,
    this.motion = true,
    this.mobile = false,
    this.cardStyle = LiquidGlassCardStyle.crystal,
  });
  final Widget child;
  final double strength;
  final bool motion;
  final bool mobile;
  final LiquidGlassCardStyle cardStyle;

  /// Reads local material preferences without subscribing to animation ticks.
  static ({double strength, bool motion, LiquidGlassCardStyle cardStyle})
  settingsOf(BuildContext context) {
    final current = context
        .dependOnInheritedWidgetOfExactType<_LiquidMaterial>();
    return (
      strength: current?.strength ?? LiquidGlass.defaultStrength,
      motion: current?.motion ?? !MediaQuery.disableAnimationsOf(context),
      cardStyle: current?.cardStyle ?? LiquidGlassCardStyle.crystal,
    );
  }

  @override
  State<LiquidGlassScope> createState() => _LiquidGlassScopeState();
}

class _LiquidGlassScopeState extends State<LiquidGlassScope>
    with SingleTickerProviderStateMixin, WidgetsBindingObserver {
  late final _LakeClock clock = _LakeClock(createTicker);
  AppLifecycleState? lifecycle;

  @override
  void initState() {
    super.initState();
    lifecycle = WidgetsBinding.instance.lifecycleState;
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (mounted) setState(() => lifecycle = state);
  }

  @override
  Widget build(BuildContext context) {
    final motion =
        widget.motion &&
        !MediaQuery.disableAnimationsOf(context) &&
        TickerMode.valuesOf(context).enabled &&
        (lifecycle == null || lifecycle == AppLifecycleState.resumed);
    final program = widget.mobile
        ? LiquidGlass._mobileProgram
        : LiquidGlass._program;
    clock.active = motion && widget.strength > 0 && program != null;
    return _LiquidMaterial(
      clock: clock,
      program: program,
      mobile: widget.mobile,
      strength: LiquidGlass.normalizeStrength(widget.strength),
      motion: motion,
      cardStyle: widget.cardStyle,
      child: widget.child,
    );
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    clock.dispose();
    super.dispose();
  }
}

class _LakeClock extends ChangeNotifier {
  _LakeClock(Ticker Function(TickerCallback) createTicker) {
    ticker = createTicker(_tick);
  }
  late final Ticker ticker;
  double seconds = 0;
  // Slow drift does not need a full scene at monitor refresh rate. Sleep
  // between paints instead of scheduling (and then discarding) vsyncs.
  static const _ambient = Duration(milliseconds: 50);
  Timer? _wake;
  Duration? _previous;
  Duration? _nextAmbient;
  final _interactive = <_LakePointer, double>{};
  bool _active = false;

  set active(bool value) {
    if (_active == value) return;
    _active = value;
    _sync();
  }

  void interact(_LakePointer pointer) {
    if (!_active || !hasListeners) return;
    _interactive[pointer] = seconds + .65;
    _wake?.cancel();
    _wake = null;
    _sync();
  }

  void _sync() {
    if (_active && hasListeners) {
      if (_wake == null && !ticker.isActive) ticker.start();
    } else {
      _wake?.cancel();
      _wake = null;
      _previous = _nextAmbient = null;
      _interactive.clear();
      ticker.stop();
    }
  }

  void _tick(Duration _) {
    final now = SchedulerBinding.instance.currentFrameTimeStamp;
    final elapsed = now - (_previous ?? now);
    _previous = now;
    seconds += (elapsed.inMicroseconds / 1e6).clamp(0.0, .1);
    _interactive.removeWhere(
      (pointer, until) => until < seconds || !pointer.listening,
    );
    final due = _nextAmbient ?? now;
    if (now >= due) {
      _nextAmbient = now - due >= _ambient ? now + _ambient : due + _ambient;
      notifyListeners();
    } else {
      // Only invalidate the surfaces under a finger/cursor at full vsync.
      for (final pointer in _interactive.keys) {
        pointer.repaint();
      }
    }
    if (_interactive.isEmpty && _active && hasListeners) {
      ticker.stop();
      // Wake just before the desired vsync; timers themselves never paint.
      final wait = _nextAmbient! - now - const Duration(milliseconds: 6);
      _wake = Timer(wait, () {
        _wake = null;
        _sync();
      });
    }
  }

  @override
  void addListener(VoidCallback listener) {
    super.addListener(listener);
    _sync();
  }

  @override
  void removeListener(VoidCallback listener) {
    super.removeListener(listener);
    _sync();
  }

  @override
  void dispose() {
    _wake?.cancel();
    _interactive.clear();
    ticker.dispose();
    super.dispose();
  }
}

class _LiquidMaterial extends InheritedWidget {
  const _LiquidMaterial({
    required this.clock,
    required this.program,
    required this.mobile,
    required this.strength,
    required this.motion,
    required this.cardStyle,
    required super.child,
  });
  final _LakeClock clock;
  final ui.FragmentProgram? program;
  final bool mobile;
  final double strength;
  final bool motion;
  final LiquidGlassCardStyle cardStyle;

  @override
  bool updateShouldNotify(_LiquidMaterial oldWidget) =>
      program != oldWidget.program ||
      mobile != oldWidget.mobile ||
      strength != oldWidget.strength ||
      motion != oldWidget.motion ||
      cardStyle != oldWidget.cardStyle ||
      clock != oldWidget.clock;
}

/// A small prismatic reflection for highlighted controls. Only its paint
/// layer listens to the same clock as the surrounding glass.
class IridescentGlass extends StatefulWidget {
  const IridescentGlass({super.key, required this.child, this.enabled = true});

  final Widget child;
  final bool enabled;

  @override
  State<IridescentGlass> createState() => _IridescentGlassState();
}

class _IridescentGlassState extends State<IridescentGlass> {
  double? _heldTime;

  @override
  Widget build(BuildContext context) {
    final material = context
        .dependOnInheritedWidgetOfExactType<_LiquidMaterial>();
    final clock = material?.clock;
    final moving =
        widget.enabled &&
        material?.motion == true &&
        TickerMode.valuesOf(context).enabled &&
        !MediaQuery.disableAnimationsOf(context) &&
        ModalRoute.isCurrentOf(context) != false;
    if (moving) {
      _heldTime = null;
    } else {
      _heldTime ??= clock?.seconds ?? 0;
    }
    return Stack(
      fit: StackFit.passthrough,
      children: [
        if (widget.enabled)
          Positioned.fill(
            child: RepaintBoundary(
              child: CustomPaint(
                painter: _PrismReflection(
                  clock: moving ? clock : null,
                  heldTime: _heldTime ?? 0,
                ),
              ),
            ),
          ),
        widget.child,
      ],
    );
  }
}

class _PrismReflection extends CustomPainter {
  _PrismReflection({required this.clock, required this.heldTime})
    : super(repaint: clock);

  final _LakeClock? clock;
  final double heldTime;

  @override
  void paint(Canvas canvas, Size size) {
    if (size.isEmpty) return;
    final rect = Offset.zero & size;
    final phase =
        .5 - .5 * math.cos((clock?.seconds ?? heldTime) * math.pi / 2.8 + 1.15);
    final shift = -1.05 + 2.1 * phase;
    final gradient = LinearGradient(
      begin: Alignment(shift - .58, .32),
      end: Alignment(shift + .58, -.32),
      colors: const [
        Color(0x006BEEDC),
        Color(0x526BEEDC),
        Color(0xADFFFFFF),
        Color(0x69FAC7E8),
        Color(0x00FAC7E8),
      ],
      stops: const [0, .30, .46, .66, 1],
    );
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        rect,
        const Radius.circular(WeekGlassGeometry.radius),
      ).deflate(1),
      Paint()..shader = gradient.createShader(rect),
    );
  }

  @override
  bool shouldRepaint(_PrismReflection oldDelegate) =>
      clock != oldDelegate.clock || heldTime != oldDelegate.heldTime;
}

/// Clear body → local flowing color → one stable outline → untouched content.
/// The optical layer never changes a hit target, size, position or text layout.
class LiquidGlassSurface extends StatefulWidget {
  const LiquidGlassSurface({
    super.key,
    required this.colorKey,
    required this.child,
    this.background = false,
    this.active = true,
  }) : _event = false,
       elevated = false;

  /// A calendar card or a swatch of its category glass.
  const LiquidGlassSurface.event({
    super.key,
    required this.colorKey,
    required this.child,
    this.active = true,
    this.elevated = false,
  }) : background = false,
       _event = true;

  final bool background;
  final bool _event;
  final bool elevated;

  /// Whether this surface listens to the shared material clock. Offscreen
  /// callers can retain its content and gestures without repainting its optics.
  /// Inactive material stays at its captured phase, even if an ancestor paints;
  /// reactivation joins the shared clock's current phase without a new ticker.
  final bool active;
  final String colorKey;
  final Widget child;

  @override
  State<LiquidGlassSurface> createState() => _LiquidGlassSurfaceState();
}

class _LiquidGlassSurfaceState extends State<LiquidGlassSurface> {
  ui.FragmentProgram? program;
  ui.FragmentShader? shader;
  final pointer = _LakePointer();
  double? inactiveTime;

  @override
  Widget build(BuildContext context) {
    final material = context
        .dependOnInheritedWidgetOfExactType<_LiquidMaterial>();
    final nextProgram = material == null
        ? LiquidGlass._program
        : material.program;
    if (program != nextProgram) {
      shader?.dispose();
      program = nextProgram;
      shader = program?.fragmentShader();
      if (shader != null &&
          material?.mobile != true &&
          LiquidGlass._noise != null) {
        shader!.setImageSampler(
          0,
          LiquidGlass._noise!,
          filterQuality: FilterQuality.low,
        );
      }
    }
    final dark = Theme.of(context).brightness == Brightness.dark;
    final daylightEvent = widget._event && !dark;
    final cardStyle = material?.cardStyle ?? LiquidGlassCardStyle.crystal;
    final vibrantEvent =
        widget._event && cardStyle == LiquidGlassCardStyle.vibrant;
    final motion = widget.active && (material?.motion ?? false);
    if (widget.active) {
      inactiveTime = null;
    } else {
      inactiveTime ??= material?.clock.seconds ?? 0;
      pointer.clear();
    }
    return LayoutBuilder(
      builder: (context, size) => Listener(
        onPointerDown: motion
            ? (event) {
                pointer.pressTime = material?.clock.seconds ?? 0;
                pointer.press = Offset(
                  event.localPosition.dx / size.maxWidth,
                  event.localPosition.dy / size.maxHeight,
                );
                pointer.target = pointer.press;
                pointer.targetActive = 1;
                material?.clock.interact(pointer);
              }
            : null,
        onPointerMove: motion
            ? (event) {
                pointer.target = Offset(
                  (event.localPosition.dx / size.maxWidth).clamp(0, 1),
                  (event.localPosition.dy / size.maxHeight).clamp(0, 1),
                );
                pointer.targetActive = 1;
                material?.clock.interact(pointer);
              }
            : null,
        onPointerUp: (event) {
          if (event.kind != ui.PointerDeviceKind.mouse)
            pointer.targetActive = 0;
        },
        onPointerCancel: (_) => pointer.targetActive = 0,
        child: MouseRegion(
          onHover: motion
              ? (event) {
                  pointer.target = Offset(
                    (event.localPosition.dx / size.maxWidth).clamp(0, 1),
                    (event.localPosition.dy / size.maxHeight).clamp(0, 1),
                  );
                  pointer.targetActive = 1;
                  material?.clock.interact(pointer);
                }
              : null,
          onExit: (_) => pointer.targetActive = 0,
          child: ClipRRect(
            borderRadius: WeekGlassGeometry.corners,
            // Calendar/sidebar already establish the shared glass backdrop.
            // Re-blurring it inside every moving card creates N offscreen
            // filters and makes a dense timetable much more expensive.
            child: Stack(
              fit: StackFit.passthrough,
              children: [
                Positioned.fill(
                  child: IgnorePointer(
                    child: RepaintBoundary(
                      child: CustomPaint(
                        painter: _LakePainter(
                          clock: material?.clock,
                          active: widget.active,
                          inactiveTime: inactiveTime,
                          shader: shader,
                          dark: dark,
                          daylightEvent: daylightEvent,
                          vibrantEvent: vibrantEvent,
                          elevated: widget.elevated,
                          colorKey: widget.colorKey,
                          tint: widget.background
                              ? Theme.of(context).colorScheme.primary
                              : daylightEvent
                              ? LiquidGlass.daylightEventTint(widget.colorKey)
                              : LiquidGlass.tint(widget.colorKey),
                          secondaryTint: widget.background
                              ? Theme.of(context).colorScheme.secondary
                              : daylightEvent
                              ? LiquidGlass.daylightSecondaryTint(
                                  widget.colorKey,
                                )
                              : LiquidGlass.darkSecondaryTint(widget.colorKey),
                          phase: LiquidGlass.phase(widget.colorKey),
                          strength:
                              material?.strength ?? LiquidGlass.defaultStrength,
                          motion: motion,
                          mobile: material?.mobile ?? false,
                          pointer: pointer,
                          background: widget.background,
                        ),
                      ),
                    ),
                  ),
                ),
                widget.child,
              ],
            ),
          ),
        ),
      ),
    );
  }

  @override
  void dispose() {
    pointer.dispose();
    shader?.dispose();
    super.dispose();
  }
}

class _LakePointer extends ChangeNotifier {
  bool get listening => hasListeners;
  void repaint() => notifyListeners();
  Offset target = const Offset(.35, .38);
  Offset current = const Offset(.35, .38);
  double targetActive = 0, active = 0, lastTime = 0;
  double pressTime = -100;
  Offset press = Offset.zero;

  void clear() {
    active = targetActive = 0;
    current = target;
    pressTime = -100;
  }

  void advance(double time, {double idleThreshold = .00001}) {
    final dt = (time - lastTime).clamp(0.0, .05);
    lastTime = time;
    // Below this amplitude the displacement is subpixel even on dense phone
    // screens. Finish the decay so idle surfaces can skip interaction math.
    // Keep this threshold aligned with the shader's uniform hover branch.
    if (targetActive == 0 && active <= idleThreshold) {
      active = 0;
      current = target;
      return;
    }
    // Same damping as the approved 60 Hz preview, independent of paint rate.
    final step = 1 - math.pow(1 - .075, dt * 60);
    current = Offset.lerp(current, target, step.toDouble())!;
    active += (targetActive - active) * step;
  }
}

class _LakePainter extends CustomPainter {
  _LakePainter({
    required this.clock,
    required this.active,
    required this.inactiveTime,
    required this.shader,
    required this.dark,
    required this.daylightEvent,
    required this.vibrantEvent,
    required this.elevated,
    required this.colorKey,
    required this.tint,
    required this.secondaryTint,
    required this.phase,
    required this.strength,
    required this.motion,
    required this.mobile,
    required this.pointer,
    required this.background,
  }) : super(
         repaint: active && motion ? Listenable.merge([clock, pointer]) : null,
       );
  final _LakeClock? clock;
  final bool active;
  final double? inactiveTime;
  final ui.FragmentShader? shader;
  final bool dark,
      motion,
      background,
      mobile,
      daylightEvent,
      vibrantEvent,
      elevated;
  final String colorKey;
  final Color tint, secondaryTint;
  final double phase, strength;
  final _LakePointer pointer;

  bool get _useVibrant => vibrantEvent && strength > 0;
  Size? _brushSize;
  Paint? _fill, _reflection, _sheen, _rim;

  void _prepareBrushes(Size size, Rect rect) {
    if (_brushSize == size) return;
    _brushSize = size;
    // Retain only the brushes for this surface size, not rasterized layers.
    // Clock ticks update the reflection uniforms, not the static gradients.
    final useVibrant = _useVibrant;
    final stops = !useVibrant
        ? null
        : dark
        ? LiquidGlass.vibrantDarkGradient(colorKey)
        : LiquidGlass.vibrantLightGradient(colorKey);
    if (stops != null) {
      // Scale smoothly with strength so 0% stays bare glass, 72% (default) is
      // crisp and lively, and 125% delivers maximum saturation.
      final power = (strength / LiquidGlass.defaultStrength).clamp(0.0, 1.35);
      final baseAlpha = dark
          ? (0.72 + (power - 1.0) * 0.14).clamp(0.0, 0.88)
          : (0.86 + (power - 1.0) * 0.08).clamp(0.0, 0.96);
      final fillAlpha = power < 1.0
          ? baseAlpha * math.pow(power, .65)
          : baseAlpha;
      final mid = Color.lerp(stops.top, stops.bottom, .46)!;
      final gradient = LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        stops: const [0, .48, 1],
        colors: [
          stops.top.withValues(
            alpha: (fillAlpha * (dark ? .86 : .94)).clamp(0, 1),
          ),
          mid.withValues(alpha: fillAlpha.clamp(0, 1)),
          stops.bottom.withValues(
            alpha: (fillAlpha * (dark ? 1.04 : 1.02)).clamp(0, 1),
          ),
        ],
      );
      _fill = Paint()..shader = gradient.createShader(rect);
    } else if (!background) {
      final body = LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        stops: const [0, .65, 1],
        colors: dark
            ? const [Color(0x17D5DFFF), Color(0x079CACE0), Color(0x0BC8D6FF)]
            : [
                Colors.white.withValues(alpha: .28),
                Colors.white.withValues(alpha: .055),
                Colors.white.withValues(alpha: .17),
              ],
      );
      _fill = Paint()..shader = body.createShader(rect);
    }
    if (strength > 0) {
      _reflection = Paint()
        ..shader =
            shader ??
            LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [
                tint.withValues(
                  alpha:
                      (useVibrant ? .18 : (daylightEvent ? .27 : .13)) *
                      strength,
                ),
                secondaryTint.withValues(
                  alpha:
                      (useVibrant ? .24 : (daylightEvent ? .08 : .04)) *
                      strength,
                ),
              ],
            ).createShader(rect);
    }
    if (useVibrant) {
      _sheen = Paint()
        ..shader = LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          stops: const [0, .38],
          colors: [
            Colors.white.withValues(
              alpha: dark ? (elevated ? .22 : .14) : (elevated ? .48 : .36),
            ),
            Colors.white.withValues(alpha: 0),
          ],
        ).createShader(rect);
    }
    if (!background) {
      _rim = Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = useVibrant && elevated ? 1.4 : 1.0;
      if (stops != null) {
        _rim!.shader = LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: dark
              ? [
                  Colors.white.withValues(alpha: elevated ? .66 : .46),
                  stops.rim.withValues(alpha: elevated ? .58 : .34),
                ]
              : [
                  Colors.white.withValues(alpha: elevated ? .96 : .88),
                  stops.rim.withValues(alpha: elevated ? .78 : .44),
                ],
        ).createShader(rect);
      } else {
        _rim!.color = Colors.white.withValues(alpha: dark ? .259 : .74);
      }
    }
  }

  @override
  void paint(Canvas canvas, Size size) {
    if (size.isEmpty) return;
    final rect = Offset.zero & size;
    final radius = math.min(WeekGlassGeometry.radius, size.shortestSide / 2);
    final shape = RRect.fromRectAndRadius(rect, Radius.circular(radius));
    _prepareBrushes(size, rect);
    // The surface's ClipRRect already clips the phone reflection layer.
    if (!mobile) {
      canvas.save();
      canvas.clipRRect(shape);
    }
    if (_fill case final fill?) canvas.drawRect(rect, fill);
    final time = inactiveTime ?? clock?.seconds ?? 0;
    if (motion) pointer.advance(time, idleThreshold: mobile ? .001 : .00001);
    final effect = shader;
    if (strength > 0 && effect != null) {
      final values = [
        size.width,
        size.height,
        time,
        strength,
        dark ? 1.0 : 0.0,
        motion ? pointer.active : 0.0,
        phase,
        pointer.current.dx,
        pointer.current.dy,
        tint.r,
        tint.g,
        tint.b,
        background ? 1.0 : 0.0,
        pointer.press.dx,
        pointer.press.dy,
        motion ? time - pointer.pressTime : 100.0,
        motion ? pointer.target.dx - pointer.current.dx : 0.0,
        motion ? pointer.target.dy - pointer.current.dy : 0.0,
        daylightEvent ? 1.0 : 0.0,
        secondaryTint.r,
        secondaryTint.g,
        secondaryTint.b,
        _useVibrant ? 1.0 : 0.0,
      ];
      for (var i = 0; i < values.length; i++) {
        effect.setFloat(i, values[i]);
      }
    }
    if (_reflection case final reflection?) canvas.drawRect(rect, reflection);
    if (_sheen case final sheen?) canvas.drawRect(rect, sheen);
    if (_rim case final rim?) {
      canvas.drawRRect(shape.deflate(_useVibrant && elevated ? .7 : .5), rim);
    }
    if (!mobile) canvas.restore();
  }

  @override
  bool shouldRepaint(_LakePainter oldDelegate) =>
      active != oldDelegate.active ||
      inactiveTime != oldDelegate.inactiveTime ||
      background != oldDelegate.background ||
      shader != oldDelegate.shader ||
      dark != oldDelegate.dark ||
      daylightEvent != oldDelegate.daylightEvent ||
      vibrantEvent != oldDelegate.vibrantEvent ||
      elevated != oldDelegate.elevated ||
      colorKey != oldDelegate.colorKey ||
      tint != oldDelegate.tint ||
      secondaryTint != oldDelegate.secondaryTint ||
      phase != oldDelegate.phase ||
      strength != oldDelegate.strength ||
      motion != oldDelegate.motion ||
      mobile != oldDelegate.mobile ||
      clock != oldDelegate.clock;
}
