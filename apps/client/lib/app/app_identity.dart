/// Centralized brand display copy and technical identifiers for WeekGlacier.
///
/// Display strings are strictly separated from wire/storage compatibility tokens
/// so branding updates never silently break persisted data or backward reading.
abstract final class AppBrand {
  static const name = 'WeekGlacier';
  static const plannerTitle = 'WeekGlacier 周计划';
  static const materialTitle = "Viliana's WeekGlacier";
  static const cloudName = 'WeekGlacier 云';
  static const exportFilePrefix = 'WeekGlacier';
  static const pdfTitle = 'WeekGlacier 周日程';
  static const pdfAuthor = 'WeekGlacier';
  static const githubRepositoryUrl =
      'https://github.com/Vilianastclair/WeekGlacier';
  static const supportUrl = 'https://cloud.viliana.cn/support';
  static const androidFallbackDownloadUrl =
      'https://cloud.viliana.cn/download/WeekGlacier-Android-arm64.apk';
  static const testNotificationTitle = 'WeekGlacier 通知已连接';

  static String iconAsset(String skinId) => 'assets/brand/icon_$skinId.png';
  static String markAsset(String skinId) => 'assets/brand/mark_$skinId.png';
}

abstract final class AppIdentity {
  static const applicationId = 'com.viliana.weekglacier';

  // Local storage filenames and secure-storage keys.
  static const databaseFileName = 'weekglacier.sqlite3';
  static const legacyDatabaseFileName = 'weekglass.sqlite3';
  static const windowsLegacyDataFolderName = 'WeekGlass';
  static const windowsDataFolderName = 'WeekGlacier';

  static const secureSessionKey = 'weekglacier.cloud.session.v1';
  static const legacySecureSessionKey = 'weekglass.cloud.session.v1';

  // Cloud OAuth and sync identifiers.
  static const officialCloudOrigin = 'https://cloud.viliana.cn';
  static const legacyOfficialCloudOrigin = 'https://cloud.viliana.cn:8443';
  static const oauthClientId = 'weekglacier-native';

  // Isolated WeekGlacier OTA update channel identifiers.
  static const updateOrigin = 'https://cloud.viliana.cn/updates/weekglacier/v1/';
  static const updateProduct = 'weekglacier';
  static const updateChannelKind = 'weekglacier-channel';
  static const windowsExecutable = 'weekglacier.exe';
  static const windowsUpdaterExecutable = 'weekglacier_updater.exe';
  static const androidApkName = 'weekglacier.apk';
  static const windowsUpdateJobFlag = '--weekglacier-update-job=';
  static const windowsStagePrefix = '.weekglacier-stage-';
  static const windowsPreviousPrefix = '.weekglacier-previous-';
  static const windowsFailedPrefix = '.weekglacier-failed-';
  static const updateVersionHeader = 'X-WeekGlacier-Version';
  static const updateBuildHeader = 'X-WeekGlacier-Build';
  static const deferredRestartKey = 'weekglacier_deferred_restart_windows_x64';
  static String updateFloorKey({required bool isAndroid}) => isAndroid
      ? 'weekglacier_update_floor_android_arm64'
      : 'weekglacier_update_floor';
  static String updateSkipKey(String platform) =>
      'weekglacier_skipped_update_$platform';

  // Native platform MethodChannels.
  static const desktopChannel = 'weekglacier/desktop';
  static const vortexChannel = 'weekglacier/vortex';
  static const timetableOcrChannel = 'weekglacier/timetable_ocr';
  static const appIconChannel = 'weekglacier/app_icon';
  static const macUpdatesChannel = 'weekglacier/macos_updates';
  static const macAccountChannel = 'weekglacier/macos_account';
  static const androidUpdatesChannel = 'com.viliana.weekglacier/updates';
  static const androidCourseAdapterChannel =
      'com.viliana.weekglacier/courseadapter';

  // Calendar file import/export formats (read side remains backward-compatible).
  static const exportJsonFormat = 'weekglacier-calendar';
  static const acceptedLocalJsonFormats = {
    'weekglacier-calendar',
    'weekglass-calendar',
  };
  static const acceptedCloudJsonFormats = {
    'weekglacier-json-v1',
    'weekglass-json-v1',
  };
  static const icsProdId = '-//WeekGlacier//Calendar//ZH';
  static const icsUidDomain = 'weekglacier';
  static const icsIdKey = 'X-WEEKGLACIER-ID';
  static const icsColorKey = 'X-WEEKGLACIER-COLOR';
  static const icsTimeZoneKey = 'X-WEEKGLACIER-TIMEZONE';
  static const icsSeriesKey = 'X-WEEKGLACIER-SERIES';
  static const acceptedIcsIdKeys = {'X-WEEKGLACIER-ID', 'X-WEEKGLASS-ID'};
  static const acceptedIcsColorKeys = {
    'X-WEEKGLACIER-COLOR',
    'X-WEEKGLASS-COLOR',
  };
  static const acceptedIcsTimeZoneKeys = {
    'X-WEEKGLACIER-TIMEZONE',
    'X-WEEKGLASS-TIMEZONE',
  };
  static const acceptedIcsSeriesKeys = {
    'X-WEEKGLACIER-SERIES',
    'X-WEEKGLASS-SERIES',
  };
}
