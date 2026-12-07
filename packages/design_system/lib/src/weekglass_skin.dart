/// Skin changes optical color, never calendar categories or event data.
enum WeekGlassSkin {
  moonstone('moonstone', '月光冰蓝', '清透冰蓝极光，通透明亮'),
  amethyst('amethyst', '雾紫水晶', '流光紫晶折射，清澈而灵动'),
  roseQuartz('rose_quartz', '玫瑰石英', '樱粉暖光晕染，明快而温柔'),
  champagne('champagne', '香槟琥珀', '晨光暖金漫射，温润有活力'),
  glacier('glacier', '冰川青', '青碧冰泉水色，清冽而鲜活'),
  graphite('graphite', '曜石银', '星银冷光映衬，利落而沉静');

  const WeekGlassSkin(this.id, this.label, this.description);
  final String id;
  final String label;
  final String description;

  static WeekGlassSkin fromId(String? id) =>
      values.firstWhere((skin) => skin.id == id, orElse: () => moonstone);
}

/// Visual surface style for calendar event cards.
enum LiquidGlassCardStyle {
  vibrant('vibrant', '绚彩渐变', '双色流动渐变，色彩明快通透'),
  crystal('crystal', '清透折光', '轻盈薄透玻璃，保留柔和光影');

  const LiquidGlassCardStyle(this.id, this.label, this.description);
  final String id;
  final String label;
  final String description;

  static LiquidGlassCardStyle fromId(String? id) =>
      values.firstWhere((style) => style.id == id, orElse: () => crystal);
}

/// Color saturation and bloom intensity for the window skin backdrop.
enum BackdropVibrancy {
  soft('soft', '柔和', 0.62),
  lively('lively', '明快', 1.0),
  vivid('vivid', '绚丽', 1.32);

  const BackdropVibrancy(this.id, this.label, this.factor);
  final String id;
  final String label;
  final double factor;

  static BackdropVibrancy fromId(String? id) =>
      values.firstWhere((level) => level.id == id, orElse: () => lively);
}
