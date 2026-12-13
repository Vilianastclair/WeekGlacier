const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require('playwright');
const site = path.resolve(__dirname, '../../infra/weekglass/public-site');
const apk = 'WeekGlacier-Android-arm64.apk';
const cases = [
  ['Windows NT 10.0', 'Win32', 'windows'],
  ['Windows NT 10.0', 'Win32', null, 'arm'],
  ['Android 15', 'Linux arm', apk],
  ['Android 15 x86', 'Linux', null],
  ['Android 15 HarmonyOS', 'Linux', null],
  ['iPhone', 'iPhone', 'ios'],
  ['Macintosh; Intel Mac OS X', 'MacIntel', 'ios', null, 5],
  ['Macintosh; Intel Mac OS X', 'MacIntel', 'macos', 'arm', 0, 'macos-arm64'],
  ['Macintosh; Intel Mac OS X', 'MacIntel', 'macos', 'x86', 0, 'macos-x64'],
  ['Macintosh; Intel Mac OS X', 'MacIntel', 'macos'],
  ['Linux', 'Linux', null],
  ['Windows NT 10.0', 'Win32', null, 'disabled']
];
(async () => {
  const browser = await chromium.launch({ channel: process.env.WG_BROWSER || 'chrome' });
  try {
    for (const [ua, platform, expected, arch, touch = 0, chip = null] of cases) {
      const ctx = await browser.newContext({userAgent: ua, javaScriptEnabled: arch !== 'disabled',
        viewport:{width: /Android|iPhone/.test(ua) ? 375 : 1366, height: 800}});
      await ctx.addInitScript(({platform, touch, arch}) => {
        Object.defineProperties(navigator, {
          platform: {value: platform}, maxTouchPoints: {value: touch},
          userAgentData: {value: arch ? {getHighEntropyValues: async () => ({architecture:arch,bitness:'64'})} : undefined}
        });
      }, {platform, touch, arch});
      const page = await ctx.newPage();
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      await page.route('**/*', route => {
        const p = new URL(route.request().url()).pathname;
        const file = p === '/' ? 'index.html' : p === '/download/macos' ? 'macos-download.html' : p.slice(1);
        return route.fulfill({path:path.join(site,file)});
      });
      async function check(want, count) {
        const a = page.locator('.hero-actions a');
        assert.equal(await a.count(), count);
        const selected = page.locator('.hero-actions .primary');
        assert.equal(await selected.count(), want ? 1 : 0, ua + ' ' + arch);
        if (want) assert.equal(await a.first().getAttribute('href'), '/download/' + want);
        for (const link of await a.all()) assert(await link.isVisible());
        assert.deepEqual(errors, []);
      }
      await page.goto('https://test.invalid/');
      await check(expected,4);
      if (expected === 'macos') {
        await page.locator('.hero-actions .primary').click();
        await page.waitForLoadState();
        await check(chip,2);
      }
      await ctx.close();
    }
    console.log(cases.length + ' browser cases passed');
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode=1; });
