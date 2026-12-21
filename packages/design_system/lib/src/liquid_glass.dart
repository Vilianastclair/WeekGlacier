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
  // A fixed clean prism arc keeps the priority cue visible with motion or light off.
  static const rainbow = LinearGradient(
    begin: Alignment(-1, -.36),
    end: Alignment(1, .36),
    colors: [
      Color(0xFFFFA466),
      Color(0xFFFF64AD),
      Color(0xFFA66BFF),
      Color(0xFF47B0FF),
      Color(0xFF2CE6CE),
    ],
  );

  static LinearGradient _rainbowGlass(bool dark, bool vibrant) {
    if (dark) {
      // Layer luminous translucent aurora-prism pigments directly over dark
      // glass instead of lerping warm hues toward dark navy (which turns brown).
      const stops = [
        Color(0xFFFF6B8B),
        Color(0xFFF654C4),
        Color(0xFF9A63FF),
        Color(0xFF3CA8FF),
        Color(0xFF1EEBD4),
      ];
      final alpha = vibrant ? .68 : .44;
      return LinearGradient(
        begin: rainbow.begin,
        end: rainbow.end,
        colors: [for (final pigment in stops) pigment.withValues(alpha: alpha)],
      );
    }
    const stops = [
      Color(0xFFFF9F68),
      Color(0xFFFF66AE),
      Color(0xFFA66BFF),
      Color(0xFF48B0FF),
      Color(0xFF2CE6CD),
    ];
    final whiteMix = vibrant ? .16 : .28;
    final alpha = vibrant ? .88 : .66;
    return LinearGradient(
      begin: rainbow.begin,
      end: rainbow.end,
      colors: [
        for (final pigment in stops)
          Color.lerp(pigment, Colors.white, whiteMix)!.withValues(alpha: alpha),
      ],
    );
  }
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
    'rainbow' => const Color(0xFFFF78AC),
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
    'rainbow' => const Color(0xFFFF7291),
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
    'rainbow' => const Color(0xFF31DED5),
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
    'rainbow' => const Color(0xFF57D9FF),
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
    'rainbow' => (
      top: rainbow.colors.first,
      bottom: rainbow.colors.last,
      rim: const Color(0xFFA28CFF),
      glow: const Color(0xFF8CAEFF),
    ),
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
    'rainbow' => (
      top: rainbow.colors.first,
      bottom: rainbow.colors.last,
      rim: const Color(0xFFDCE6FF),
      glow: const Color(0xFF7EC4FF),
    ),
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
    'rainbow' => 51.1,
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
    final unfocused = !widget.mobile && lifecycle == AppLifecycleState.inactive;
    final motion =
        widget.motion &&
        !MediaQuery.disableAnimationsOf(context) &&
        TickerMode.valuesOf(context).enabled &&
        (lifecycle == null ||
            lifecycle == AppLifecycleState.resumed ||
            unfocused);
    final program = widget.mobile
        ? LiquidGlass._mobileProgram
        : LiquidGlass._program;
    final strength = LiquidGlass.normalizeStrength(widget.strength);
    clock.configure(
      active: motion && strength > 0 && program != null,
      unfocused: unfocused,
      refreshRate: View.of(context).display.refreshRate,
    );
    return _LiquidMaterial(
      clock: clock,
      program: program,
      mobile: widget.mobile,
      strength: strength,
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

// Keep the full-viewport shader on a separate paint signal. The signals share
// one phase and one ticker, but a small moving card cannot invalidate its parent.
class _LakeSignal extends ChangeNotifier {
  _LakeSignal(this.onActivityChanged);
  final VoidCallback onActivityChanged;

  bool get listening => hasListeners;
  void paint() => notifyListeners();

  @override
  void addListener(VoidCallback listener) {
    final first = !hasListeners;
    super.addListener(listener);
    if (first) onActivityChanged();
  }

  @override
  void removeListener(VoidCallback listener) {
    super.removeListener(listener);
    if (!hasListeners) onActivityChanged();
  }
}

class _LakeClock {
  _LakeClock(Ticker Function(TickerCallback) createTicker) {
    ticker = createTicker(_tick);
  }
  late final Ticker ticker;
  late final lights = _LakeSignal(_sync);
  late final backdrop = _LakeSignal(_sync);
  double seconds = 0;
  Timer? _wake;
  Duration? _previous;
  Duration? _nextFrame;
  bool _fieldDue = true;
  final _interactive = <_LakePointer, double>{};
  PointerEvent? _claimed;
  bool _active = false;
  bool _unfocused = false;
  double _refreshRate = 0;
  late Duration _period, _lead;

  void configure({
    required bool active,
    required bool unfocused,
    required double refreshRate,
  }) {
    final hz = refreshRate.isFinite && refreshRate >= 24 ? refreshRate : 60.0;
    if (_active == active && _unfocused == unfocused && _refreshRate == hz) {
      return;
    }
    _active = active;
    _unfocused = unfocused;
    _refreshRate = hz;
    // Use whole display intervals (2/3/4 on 60/90/120 Hz). A fixed 50 ms
    // cutoff alternated 4 and 5 frames at 90 Hz and missed rounded vsyncs.
    final interval = Duration.microsecondsPerSecond / hz;
    _period = Duration(microseconds: (interval * (hz / 30).round()).round());
    _lead = Duration(microseconds: (interval * .5).round());
    _nextFrame = null;
    _fieldDue = true;
    if (unfocused) _interactive.clear();
    _sync();
  }

  bool interact(PointerEvent event, _LakePointer pointer, bool background) {
    if (!_active || _unfocused) return false;
    // Listener dispatch runs from the card up through the backdrop. Claim
    // the original (untransformed) event once so scrolling over a card cannot
    // also run the large, full-window ripple on every pointer sample.
    final original = event.original ?? event;
    if (identical(_claimed, original)) return false;
    _claimed = original;
    if (!background) {
      _interactive[pointer] = seconds + .65;
      if (!ticker.isActive) _sync();
    }
    return true;
  }

  void _sync() {
    _wake?.cancel();
    _wake = null;
    if (_active && (lights.listening || backdrop.listening)) {
      if (!ticker.isActive) ticker.start();
    } else {
      _previous = _nextFrame = null;
      _fieldDue = true;
      _interactive.clear();
      _claimed = null;
      ticker.stop();
    }
  }

  // Stay on the original beat despite clock rounding and normal vsync jitter.
  // Rebase after a missed frame instead of squeezing in catch-up paints.
  Duration _next(Duration now, Duration? due, Duration period) =>
      due == null || now - due > _lead ? now + period : due + period;

  void _tick(Duration _) {
    final now = SchedulerBinding.instance.currentFrameTimeStamp;
    final elapsed = now - (_previous ?? now);
    _previous = now;
    seconds += (elapsed.inMicroseconds / 1e6).clamp(0.0, .1);
    _claimed = null;
    _interactive.removeWhere(
      (pointer, until) => until < seconds || !pointer.listening,
    );
    if (now + _lead >= (_nextFrame ?? now)) {
      // Derive the expensive field from the same presentation beat. Separate
      // deadlines can slip out of phase after a late frame and wake the whole
      // window 45 times/s even when individual layers stay within budget.
      final fast = lights.listening && !_unfocused;
      _nextFrame = _next(now, _nextFrame, fast ? _period : _period * 2);
      if (lights.listening) lights.paint();
      if (backdrop.listening && (_fieldDue || !fast)) backdrop.paint();
      _fieldDue = !fast || !_fieldDue;
    } else {
      for (final pointer in _interactive.keys) {
        pointer.repaint();
      }
    }
    if (_interactive.isNotEmpty) return;
    ticker.stop();
    if (!_active || !(lights.listening || backdrop.listening)) return;
    // Sleep between presentations; request a vsync half a display interval
    // early. Timers never draw and their jitter never advances the phase.
    _wake = Timer(_nextFrame! - now - _lead, () {
      _wake = null;
      if (!ticker.isActive) ticker.start();
    });
  }

  void dispose() {
    _wake?.cancel();
    lights.dispose();
    backdrop.dispose();
    _interactive.clear();
    ticker.dispose();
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
    : super(repaint: clock?.lights);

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
    final motion =
        widget.active &&
        material != null &&
        material.motion &&
        material.strength > 0 &&
        shader != null &&
        TickerMode.valuesOf(context).enabled &&
        ModalRoute.isCurrentOf(context) != false;
    if (motion) {
      inactiveTime = null;
    } else {
      inactiveTime ??= material?.clock.seconds ?? 0;
      pointer.clear();
    }
    // Resolve the actual laid-out dimensions only when hit. A LayoutBuilder
    // here used to reconstruct the entire optical subtree on every pinch
    // frame for every event, even if the finger was on another card.
    void track(PointerEvent event) {
      if (!mounted || !motion) return;
      final box = context.findRenderObject();
      if (box is! RenderBox || !box.attached || !box.hasSize) return;
      final size = box.size;
      if (size.isEmpty || !size.isFinite) return;
      if (!material.clock.interact(event, pointer, widget.background)) {
        pointer.targetActive = 0;
        return;
      }
      pointer.target = Offset(
        (event.localPosition.dx / size.width).clamp(0, 1),
        (event.localPosition.dy / size.height).clamp(0, 1),
      );
      pointer.targetActive = 1;
      if (event is PointerDownEvent) {
        pointer.pressTime = material.clock.seconds;
        pointer.press = pointer.target;
      }
    }

    return Listener(
      onPointerDown: motion ? track : null,
      onPointerMove: motion ? track : null,
      onPointerUp: (event) {
        if (event.kind != ui.PointerDeviceKind.mouse) {
          pointer.targetActive = 0;
        }
      },
      onPointerCancel: (_) => pointer.targetActive = 0,
      child: MouseRegion(
        onHover: motion ? track : null,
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
                            ? LiquidGlass.daylightSecondaryTint(widget.colorKey)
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
    final dt = (time - lastTime).clamp(0.0, .1);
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
         repaint: !motion
             ? null
             : background
             ? clock?.backdrop
             : Listenable.merge([clock?.lights, pointer]),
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
    final rainbow = !background && colorKey == 'rainbow';
    // Size and pigment uniforms stay fixed for the lifetime of these brushes.
    // Only time and pointer state need to cross into the shader on each tick.
    if (strength > 0 && shader != null) {
      shader!
        ..setFloat(0, size.width)
        ..setFloat(1, size.height)
        ..setFloat(3, strength)
        ..setFloat(4, dark ? 1.0 : 0.0)
        ..setFloat(6, phase)
        ..setFloat(9, tint.r)
        ..setFloat(10, tint.g)
        ..setFloat(11, tint.b)
        ..setFloat(12, background ? 1.0 : 0.0)
        ..setFloat(18, daylightEvent ? 1.0 : 0.0)
        ..setFloat(19, secondaryTint.r)
        ..setFloat(20, secondaryTint.g)
        ..setFloat(21, secondaryTint.b)
        ..setFloat(22, _useVibrant ? 1.0 : 0.0)
        ..setFloat(23, rainbow ? 1.0 : 0.0);
    }
    final stops = !useVibrant
        ? null
        : dark
        ? LiquidGlass.vibrantDarkGradient(colorKey)
        : LiquidGlass.vibrantLightGradient(colorKey);
    if (rainbow) {
      _fill = Paint()
        ..shader = LiquidGlass._rainbowGlass(
          dark,
          useVibrant,
        ).createShader(rect);
    } else if (stops != null) {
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
            (rainbow
                ? LinearGradient(
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                    colors: [
                      Colors.white.withValues(
                        alpha: (dark ? .20 : .28) * strength,
                      ),
                      const Color(0xFFE8F4FF).withValues(
                        alpha: (dark ? .14 : .18) * strength,
                      ),
                    ],
                  )
                : LinearGradient(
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
                  ))
                .createShader(rect);
    }
    if (useVibrant || rainbow) {
      _sheen = Paint()
        ..shader = LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          stops: const [0, .38],
          colors: [
            Colors.white.withValues(
              alpha: dark
                  ? (elevated ? .22 : (useVibrant ? .14 : .11))
                  : (elevated ? .48 : (useVibrant ? .36 : .30)),
            ),
            Colors.white.withValues(alpha: 0),
          ],
        ).createShader(rect);
    }
    if (!background) {
      _rim = Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = useVibrant && elevated ? 1.4 : 1.0;
      if (rainbow) {
        _rim!.shader = LinearGradient(
          begin: LiquidGlass.rainbow.begin,
          end: LiquidGlass.rainbow.end,
          colors: [
            for (final pigment in LiquidGlass.rainbow.colors)
              Color.lerp(
                pigment,
                Colors.white,
                dark ? (elevated ? .38 : .28) : (elevated ? .22 : .36),
              )!.withValues(
                alpha: dark ? (elevated ? .74 : .50) : (elevated ? .94 : .82),
              ),
          ],
        ).createShader(rect);
      } else if (stops != null) {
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
      effect
        ..setFloat(2, time)
        ..setFloat(5, motion ? pointer.active : 0.0)
        ..setFloat(7, pointer.current.dx)
        ..setFloat(8, pointer.current.dy)
        ..setFloat(13, pointer.press.dx)
        ..setFloat(14, pointer.press.dy)
        ..setFloat(15, motion ? time - pointer.pressTime : 100.0)
        ..setFloat(16, motion ? pointer.target.dx - pointer.current.dx : 0.0)
        ..setFloat(17, motion ? pointer.target.dy - pointer.current.dy : 0.0);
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
