(() => {
  const actions = document.querySelector('.hero-actions');
  const links = [...actions.querySelectorAll('a')];
  const macPicker = links.some(a => a.pathname === '/download/macos-arm64');
  const hints = navigator.userAgentData;
  const ua = navigator.userAgent;
  const platform = hints?.platform || navigator.platform || '';
  const ios = /iPhone|iPad|iPod/i.test(ua + ' ' + platform) ||
    (/Mac/i.test(platform) && navigator.maxTouchPoints > 1);
  const android = /Android/i.test(ua + ' ' + platform);
  const mac = !ios && /Mac/i.test(platform || ua);
  const windows = /Windows NT|Win32|Win64|Windows$/i.test(ua + ' ' + platform);
  const note = document.createElement('p');
  note.className = 'micro';
  actions.before(note);
  function recommend(path, message) {
    const link = links.find(a => a.pathname === path);
    for (const a of links) a.classList.toggle('primary', a === link);
    if (link && !actions.contains(document.activeElement)) actions.prepend(link);
    note.textContent = message;
  }
  if (macPicker) {
    recommend(null, '请选择 Mac 的芯片类型');
    if (!mac) return;
  } else if (ios) {
    recommend('/download/ios', '推荐 iPhone 预览版 · 需自行签名');
    return;
  } else if (/HarmonyOS|OpenHarmony|HongMeng/i.test(ua + ' ' + platform)) {
    recommend(null, '当前提供 Android APK，请先确认系统支持安装安卓应用');
    return;
  } else if (android) {
    if (/i686|x86|armv7/i.test(ua)) {
      recommend(null, 'Android 安装包仅支持 ARM64，请确认设备兼容性');
      return;
    }
    recommend('/download/WeekGlacier-Android-arm64.apk', '推荐 Android 版 · 仅支持 ARM64');
  } else if (mac) {
    recommend('/download/macos', '推荐 macOS 版 · 选择芯片类型');
  } else if (windows && !/Windows Phone|Windows NT.*ARM|Win32; x86/i.test(ua)) {
    recommend('/download/windows', '推荐 Windows 版 · x64');
  } else {
    recommend(null, '请选择适合设备的版本');
    return;
  }
  // Never infer the Mac chip from “Intel Mac OS X”: Apple Silicon uses it too.
  async function checkArchitecture() {
    if (!hints?.getHighEntropyValues) return;
    let info;
    try {
      info = await hints.getHighEntropyValues(['architecture', 'bitness']);
    } catch { return; }
    const arch = info.architecture || '';
    if (mac) {
      const chip = /^(arm|arm64)$/i.test(arch) ? 'arm64' :
        /^(x86|x86_64)$/i.test(arch) ? 'x64' : null;
      if (!chip || info.bitness === '32') return;
      const label = chip === 'arm64' ? 'Apple 芯片' : 'Intel';
      if (macPicker) recommend('/download/macos-' + chip, '推荐 ' + label + ' 版');
      else note.textContent = '推荐 macOS 版 · ' + label;
    } else if (android && ((arch && !/^arm/i.test(arch)) || info.bitness === '32')) {
      recommend(null, 'Android 安装包仅支持 ARM64，请确认设备兼容性');
    } else if (!android && ((arch && !/^x86/i.test(arch)) || info.bitness === '32')) {
      recommend(null, 'Windows 安装包为 x64，请确认设备兼容性');
    }
  }
  checkArchitecture();
})();
