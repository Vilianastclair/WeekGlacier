import 'package:flutter/material.dart';
import 'package:weekglass_design_system/weekglass_design_system.dart';

import '../../app/windows_window_motion.dart';
import 'planner_controller.dart';

Future<void> openSkinPicker(
  BuildContext context,
  PlannerController controller,
) async {
  final originalSkin = controller.skin;
  final originalMode = controller.themeMode;
  final originalStrength = controller.glassStrength;
  final originalMotion = controller.glassMotion;
  final originalCardStyle = controller.cardStyle;
  final originalBackdropStyle = controller.backdropStyle;
  final originalBackdrop = controller.backdropStrength;
  var accepted = false;
  try {
    accepted =
        await showDialog<bool>(
          context: context,
          builder: (_) => _SkinPicker(controller: controller),
        ) ??
        false;
  } finally {
    if (!accepted) {
      controller.previewAppearance(
        skin: originalSkin,
        themeMode: originalMode,
        glassStrength: originalStrength,
        glassMotion: originalMotion,
        cardStyle: originalCardStyle,
        backdropStyle: originalBackdropStyle,
        backdropStrength: originalBackdrop,
      );
    }
  }
}

class _SkinPicker extends StatefulWidget {
  const _SkinPicker({required this.controller});
  final PlannerController controller;

  @override
  State<_SkinPicker> createState() => _SkinPickerState();
}

class _SkinPickerState extends State<_SkinPicker> {
  bool saving = false;
  bool settingWindowMotion = false;
  String? error;
  String? windowMotionError;
  PlannerController get controller => widget.controller;
  bool get busy => saving || settingWindowMotion;

  Future<void> setWindowMotion(WindowsWindowMotionMode mode) async {
    final motion = WindowsWindowMotion.instance;
    if (busy || (mode == motion.mode && windowMotionError == null)) return;
    setState(() {
      settingWindowMotion = true;
      windowMotionError = null;
    });
    try {
      await motion.select(mode);
    } catch (_) {
      windowMotionError = '未能应用或保存窗口动效，请重试。';
    } finally {
      if (mounted) setState(() => settingWindowMotion = false);
    }
  }

  void preview({
    WeekGlassSkin? skin,
    ThemeMode? mode,
    double? strength,
    bool? motion,
    LiquidGlassCardStyle? cardStyle,
    BackdropStyle? backdropStyle,
    double? backdropStrength,
  }) {
    setState(() => error = null);
    controller.previewAppearance(
      skin: skin ?? controller.skin,
      themeMode: mode ?? controller.themeMode,
      glassStrength: strength,
      glassMotion: motion,
      cardStyle: cardStyle,
      backdropStyle: backdropStyle,
      backdropStrength: backdropStrength,
    );
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: controller,
    builder: (context, _) {
      final brightness = switch (controller.themeMode) {
        ThemeMode.light => Brightness.light,
        ThemeMode.dark => Brightness.dark,
        ThemeMode.system => MediaQuery.platformBrightnessOf(context),
      };
      final duration = MediaQuery.disableAnimationsOf(context)
          ? Duration.zero
          : const Duration(milliseconds: 240);
      return AnimatedTheme(
        data: brightness == Brightness.dark
            ? WeekGlassTheme.dark(skin: controller.skin)
            : WeekGlassTheme.light(skin: controller.skin),
        duration: duration,
        curve: Curves.easeOutCubic,
        child: Builder(
          builder: (context) {
            return PopScope(
              canPop: !busy,
              child: GlassAlertDialog(
                key: const ValueKey('skin-gallery'),
                insetPadding: const EdgeInsets.symmetric(
                  horizontal: 16,
                  vertical: 24,
                ),
                titlePadding: const EdgeInsets.fromLTRB(20, 20, 20, 12),
                contentPadding: const EdgeInsets.fromLTRB(20, 4, 20, 12),
                actionsPadding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
                title: const Row(
                  children: [
                    Icon(Icons.palette_outlined, size: 22),
                    SizedBox(width: 10),
                    Text('皮肤与外观'),
                  ],
                ),
                content: SizedBox(
                  width: 620,
                  child: SingleChildScrollView(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            for (final mode in const [
                              ThemeMode.light,
                              ThemeMode.dark,
                              ThemeMode.system,
                            ])
                              ChoiceChip(
                                key: ValueKey('appearance-mode-${mode.name}'),
                                label: Text(switch (mode) {
                                  ThemeMode.light => '浅色',
                                  ThemeMode.dark => '深色',
                                  ThemeMode.system => '跟随系统',
                                }),
                                avatar: Icon(switch (mode) {
                                  ThemeMode.light => Icons.light_mode_outlined,
                                  ThemeMode.dark => Icons.dark_mode_outlined,
                                  ThemeMode.system =>
                                    Icons.brightness_auto_outlined,
                                }, size: 17),
                                selected: controller.themeMode == mode,
                                showCheckmark: false,
                                onSelected: busy
                                    ? null
                                    : (_) => preview(mode: mode),
                              ),
                          ],
                        ),
                        const SizedBox(height: 18),
                        LayoutBuilder(
                          builder: (context, constraints) {
                            final largeText =
                                MediaQuery.textScalerOf(context).scale(14) > 18;
                            final columns =
                                constraints.maxWidth >= 560 && !largeText
                                ? 3
                                : 2;
                            final width =
                                (constraints.maxWidth - (columns - 1) * 12) /
                                columns;
                            return Wrap(
                              spacing: 12,
                              runSpacing: 12,
                              children: [
                                for (final skin in WeekGlassSkin.values)
                                  SizedBox(
                                    width: width,
                                    child: _SkinTile(
                                      key: ValueKey('skin-${skin.id}'),
                                      skin: skin,
                                      brightness: brightness,
                                      backdropStyle: controller.backdropStyle,
                                      backdropStrength:
                                          controller.backdropStrength,
                                      selected: skin == controller.skin,
                                      onPressed: busy
                                          ? null
                                          : () => preview(skin: skin),
                                    ),
                                  ),
                              ],
                            );
                          },
                        ),
                        const SizedBox(height: 18),
                        _BackdropStrengthControls(
                          style: controller.backdropStyle,
                          value: controller.backdropStrength,
                          onStyleChanged: busy
                              ? null
                              : (style) => preview(backdropStyle: style),
                          onChanged: busy
                              ? null
                              : (value) => preview(backdropStrength: value),
                        ),
                        if (WindowsWindowMotion.isSupported) ...[
                          const SizedBox(height: 22),
                          _WindowMotionControls(
                            mode: WindowsWindowMotion.instance.mode,
                            onSelected: busy ? null : setWindowMotion,
                            error: windowMotionError,
                          ),
                        ],
                        const SizedBox(height: 22),
                        _LightControls(
                          controller: controller,
                          enabled: !busy,
                          onStrength: (value) => preview(strength: value),
                          onMotion: (value) => preview(motion: value),
                          onCardStyle: (value) => preview(cardStyle: value),
                        ),
                        if (error != null) ...[
                          const SizedBox(height: 12),
                          Text(
                            error!,
                            style: TextStyle(
                              color: Theme.of(context).colorScheme.error,
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
                actions: [
                  TextButton(
                    onPressed: busy
                        ? null
                        : () => Navigator.pop(context, false),
                    child: const Text('取消'),
                  ),
                  FilledButton(
                    onPressed: busy
                        ? null
                        : () async {
                            setState(() {
                              saving = true;
                              error = null;
                            });
                            try {
                              await controller.saveAppearance(
                                skin: controller.skin,
                                themeMode: controller.themeMode,
                              );
                              if (context.mounted) Navigator.pop(context, true);
                            } catch (_) {
                              if (mounted) {
                                setState(() {
                                  saving = false;
                                  error = '外观未能保存，请重试。';
                                });
                              }
                            }
                          },
                    child: Text(saving ? '保存中…' : '保存外观'),
                  ),
                ],
              ),
            );
          },
        ),
      );
    },
  );
}

class _BackdropStrengthControls extends StatelessWidget {
  const _BackdropStrengthControls({
    required this.style,
    required this.value,
    required this.onStyleChanged,
    required this.onChanged,
  });

  final BackdropStyle style;
  final double value;
  final ValueChanged<BackdropStyle>? onStyleChanged;
  final ValueChanged<double>? onChanged;

  @override
  Widget build(BuildContext context) {
    final palette = WeekGlassPalette.of(context);
    final percent = (value * 100).round();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          '背景风格',
          style: TextStyle(color: palette.text, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            for (final option in BackdropStyle.values)
              ChoiceChip(
                key: ValueKey('backdrop-style-${option.id}'),
                label: Text(option.label),
                avatar: Icon(
                  option == BackdropStyle.gradient
                      ? Icons.gradient_rounded
                      : Icons.format_color_fill_rounded,
                  size: 16,
                ),
                selected: option == style,
                showCheckmark: false,
                onSelected: onStyleChanged == null
                    ? null
                    : (_) => onStyleChanged!(option),
              ),
          ],
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: Text(
                '背景色彩浓度',
                style: TextStyle(color: palette.text),
              ),
            ),
            Text(
              '$percent%',
              style: TextStyle(color: palette.muted, fontSize: 12),
            ),
          ],
        ),
        Slider(
          key: const ValueKey('backdrop-strength'),
          value: value,
          max: WeekGlassBackdrop.maxStrength,
          divisions: 125,
          label: '$percent%',
          semanticFormatterCallback: (v) => '背景色彩浓度 ${(v * 100).round()}%',
          onChanged: onChanged,
        ),
      ],
    );
  }
}

class _WindowMotionControls extends StatelessWidget {
  const _WindowMotionControls({
    required this.mode,
    required this.onSelected,
    required this.error,
  });

  final WindowsWindowMotionMode mode;
  final ValueChanged<WindowsWindowMotionMode>? onSelected;
  final String? error;

  @override
  Widget build(BuildContext context) {
    final palette = WeekGlassPalette.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          '窗口动效',
          style: TextStyle(color: palette.text, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 6),
        Wrap(
          spacing: 8,
          runSpacing: 4,
          children: [
            for (final option in WindowsWindowMotionMode.values)
              ChoiceChip(
                key: ValueKey('window-motion-${option.name}'),
                label: Text(switch (option) {
                  WindowsWindowMotionMode.liquidGlass => '液态玻璃',
                  WindowsWindowMotionMode.gentle => '轻柔',
                  WindowsWindowMotionMode.system => '关闭',
                }),
                selected: option == mode,
                onSelected: onSelected == null
                    ? null
                    : (_) => onSelected!(option),
              ),
          ],
        ),
        if (error case final message?) ...[
          const SizedBox(height: 6),
          Text(
            message,
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
              color: Theme.of(context).colorScheme.error,
            ),
          ),
        ],
      ],
    );
  }
}

class _LightControls extends StatelessWidget {
  const _LightControls({
    required this.controller,
    required this.enabled,
    required this.onStrength,
    required this.onMotion,
    required this.onCardStyle,
  });
  final PlannerController controller;
  final bool enabled;
  final ValueChanged<double> onStrength;
  final ValueChanged<bool> onMotion;
  final ValueChanged<LiquidGlassCardStyle> onCardStyle;

  @override
  Widget build(BuildContext context) {
    final p = WeekGlassPalette.of(context);
    final reducedMotion = MediaQuery.disableAnimationsOf(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          '卡片色光与材质',
          style: TextStyle(color: p.text, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            for (final style in LiquidGlassCardStyle.values)
              ChoiceChip(
                key: ValueKey('card-style-${style.id}'),
                label: Text(style.label),
                avatar: Icon(
                  style == LiquidGlassCardStyle.vibrant
                      ? Icons.auto_awesome_rounded
                      : Icons.blur_on_rounded,
                  size: 16,
                ),
                selected: controller.cardStyle == style,
                showCheckmark: false,
                onSelected: enabled ? (_) => onCardStyle(style) : null,
              ),
          ],
        ),
        const SizedBox(height: 12),
        SizedBox(
          height: 72,
          child: Row(
            children: [
              for (final sample in const [
                ('mist_blue', '专注'),
                ('lavender', '阅读'),
                ('sage_green', '灵感'),
                ('rose', '复盘'),
              ]) ...[
                if (sample.$1 != 'mist_blue') const SizedBox(width: 8),
                Expanded(
                  child: LiquidGlassSurface.event(
                    colorKey: sample.$1,
                    child: Center(
                      child: Text(
                        sample.$2,
                        style: TextStyle(
                          color: controller.cardStyle ==
                                  LiquidGlassCardStyle.vibrant
                              ? p.text
                              : p.eventColor(sample.$1, selected: true),
                          fontWeight: FontWeight.w600,
                          fontSize: 13,
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: 14),
        Row(
          children: [
            const Expanded(child: Text('色光强度')),
            Text(
              '${(controller.glassStrength * 100).round()}%',
              style: TextStyle(color: p.muted, fontSize: 12),
            ),
          ],
        ),
        Slider(
          key: const ValueKey('glass-strength'),
          value: controller.glassStrength,
          max: LiquidGlass.maxStrength,
          divisions: 125,
          label: '${(controller.glassStrength * 100).round()}%',
          semanticFormatterCallback: (value) =>
              '色光强度 ${(value * 100).round()}%',
          onChanged: enabled ? onStrength : null,
        ),
        SwitchListTile.adaptive(
          key: const ValueKey('glass-motion'),
          contentPadding: EdgeInsets.zero,
          title: const Text('让色光缓缓流动'),
          subtitle: Text(reducedMotion ? '系统已减少动态效果，色光保持静止' : '关闭后保留静止的光影'),
          value: controller.glassMotion,
          onChanged: enabled ? onMotion : null,
        ),
      ],
    );
  }
}

class _SkinTile extends StatefulWidget {
  const _SkinTile({
    super.key,
    required this.skin,
    required this.brightness,
    required this.backdropStyle,
    required this.backdropStrength,
    required this.selected,
    required this.onPressed,
  });
  final WeekGlassSkin skin;
  final Brightness brightness;
  final BackdropStyle backdropStyle;
  final double backdropStrength;
  final bool selected;
  final VoidCallback? onPressed;

  @override
  State<_SkinTile> createState() => _SkinTileState();
}

class _SkinTileState extends State<_SkinTile> {
  bool hovered = false;
  bool focused = false;

  @override
  Widget build(BuildContext context) {
    final palette = WeekGlassPalette.forSkin(widget.skin, widget.brightness);
    final active = widget.selected || hovered || focused;
    final duration = MediaQuery.disableAnimationsOf(context)
        ? Duration.zero
        : const Duration(milliseconds: 180);
    return Semantics(
      button: true,
      selected: widget.selected,
      onTap: widget.onPressed,
      label: '${widget.skin.label}，${widget.skin.description}',
      child: ExcludeSemantics(
        child: AnimatedContainer(
          duration: duration,
          curve: Curves.easeOutCubic,
          decoration: BoxDecoration(
            borderRadius: WeekGlassGeometry.corners,
            boxShadow: active
                ? [
                    BoxShadow(
                      color: palette.accent.withValues(alpha: .22),
                      blurRadius: 16,
                      offset: const Offset(0, 4),
                    ),
                  ]
                : const [],
          ),
          foregroundDecoration: BoxDecoration(
            borderRadius: WeekGlassGeometry.corners,
            border: Border.all(
              color: active ? palette.accentStrong : palette.lineStrong,
              width: active ? 1.5 : 1.0,
            ),
          ),
          child: ClipRRect(
            borderRadius: WeekGlassGeometry.corners,
            child: Stack(
              children: [
                Positioned.fill(
                  child: WeekGlassBackdrop(
                    palette: palette,
                    style: widget.backdropStyle,
                    strength: widget.backdropStrength,
                  ),
                ),
                Material(
                  type: MaterialType.transparency,
                  child: InkWell(
                    borderRadius: WeekGlassGeometry.corners,
                    onTap: widget.onPressed,
                    onHover: (value) => setState(() => hovered = value),
                    onFocusChange: (value) => setState(() => focused = value),
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 10,
                              vertical: 12,
                            ),
                            decoration: palette.glassDecoration(
                              layer: GlassLayer.panel,
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Icon(
                                  Icons.wb_twilight_rounded,
                                  size: 20,
                                  color: palette.accentStrong,
                                ),
                                const SizedBox(height: 10),
                                Text(
                                  '专注时光',
                                  style: TextStyle(
                                    color: palette.text,
                                    fontWeight: FontWeight.w600,
                                    fontSize: 13,
                                  ),
                                ),
                                const SizedBox(height: 3),
                                Text(
                                  '09:00 – 10:00',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: TextStyle(
                                    color: palette.muted,
                                    fontSize: 11,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(height: 10),
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  widget.skin.label,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: TextStyle(
                                    color: palette.text,
                                    fontSize: 13,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ),
                              const SizedBox(width: 3),
                              Icon(
                                widget.selected
                                    ? Icons.check_circle_rounded
                                    : Icons.circle_outlined,
                                size: 16,
                                color: widget.selected
                                    ? palette.accentStrong
                                    : palette.mutedSoft,
                              ),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Text(
                            widget.skin.description,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              color: palette.muted,
                              fontSize: 11,
                              height: 1.4,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
