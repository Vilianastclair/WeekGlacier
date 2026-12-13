import 'package:flutter/widgets.dart';
import 'package:window_manager/window_manager.dart';

/// The native host can be parked while its Flutter child still reports
/// inactive (particularly when window_manager consumes WM_SIZE). Only gate
/// glass painting here; focus changes belong to the shared material clock.
class WindowsGlassVisibility extends StatefulWidget {
  const WindowsGlassVisibility({super.key, required this.builder});

  final Widget Function(bool visible) builder;

  @override
  State<WindowsGlassVisibility> createState() => _WindowsGlassVisibilityState();
}

class _WindowsGlassVisibilityState extends State<WindowsGlassVisibility>
    with WindowListener {
  bool _hidden = false;
  bool _minimized = false;

  @override
  void initState() {
    super.initState();
    windowManager.addListener(this);
  }

  @override
  void onWindowEvent(String eventName) {
    // Showing a still-minimized window or resizing a tray window is not a
    // restore. A maximized window can restore directly to SIZE_MAXIMIZED.
    final (hidden, minimized) = switch (eventName) {
      'hide' => (true, _minimized),
      'show' => (false, _minimized),
      kWindowEventMinimize => (_hidden, true),
      kWindowEventRestore ||
      kWindowEventMaximize ||
      kWindowEventEnterFullScreen => (_hidden, false),
      _ => (_hidden, _minimized),
    };
    if (hidden == _hidden && minimized == _minimized) return;
    setState(() {
      _hidden = hidden;
      _minimized = minimized;
    });
  }

  @override
  Widget build(BuildContext context) => widget.builder(!_hidden && !_minimized);

  @override
  void dispose() {
    windowManager.removeListener(this);
    super.dispose();
  }
}
