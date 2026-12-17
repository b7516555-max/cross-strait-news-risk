const { test, expect } = require('@playwright/test');

async function waitForServiceWorkerControl(page) {
  await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);
}

async function offlineNavigation(page, browserName, expectedPath, navigate, testInfo) {
  try {
    await navigate();
  } catch (error) {
    if (browserName !== 'webkit' || !/WebKit encountered an internal error/.test(error.message)) throw error;
    // Playwright WebKit reports a navigation error after the offline document remains rendered.
    // Keep asserting the real offline page state and interactions; record that a cold reopen
    // was not proven by this runner and still requires physical Safari acceptance.
    expect(new URL(page.url()).pathname).toBe(expectedPath);
    await expect(page.locator('body')).toBeVisible();
    testInfo.annotations.push({ type: 'browser-limitation', description: 'WebKit offline navigation returned an internal error; the existing document remained usable, but cold offline reopen remains unverified.' });
  }
}

async function expectMilitaryDataNotPresentedAsCurrent(page) {
  const result = await page.evaluate(async () => {
    try {
      const response = await fetch('./data/military_daily.json');
      let body = null;
      try { body = await response.json(); } catch (_) { /* status-only response */ }
      return { status: response.status, state: response.headers.get('X-Data-State'), body, error: null };
    } catch (error) {
      // WebKit rejects fetch() when offline instead of exposing the SW's 503 response.
      return { status: null, state: null, body: null, error: String(error && error.message || error) };
    }
  });
  if (result.status === null) {
    expect(result.error).toBeTruthy();
    await expect(page.locator('#connection-status, #offline-status-banner').first()).toContainText(/目前離線/);
    await expect(page.locator('#connection-status, #offline-status-banner').first()).toContainText(/可能過期/);
  } else if (result.status === 503) {
    expect(result.state).toBe('offline');
    expect(result.body.message).toContain('未知資料不等於零');
  } else {
    // Some engines may serve an already cached HTTP response while offline.
    // The UI must still expose the dated snapshot and its offline/expiry warning.
    expect(result.status).toBe(200);
    expect(Array.isArray(result.body.data)).toBe(true);
    expect(result.body.data[0].observation_date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  }
}

test('Service Worker controls the site and caches the offline shell', async ({ page }) => {
  await page.goto('/resilience.html');
  await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);
  const state = await page.evaluate(async () => {
    const registration = await navigator.serviceWorker.getRegistration('./');
    const names = await caches.keys();
    const cache = await caches.open('tw-resilience-v2.0-ticker-slow');
    const urls = (await cache.keys()).map(request => new URL(request.url).pathname);
    return { scope: registration && registration.scope, active: !!(registration && registration.active), names, urls };
  });
  expect(state.scope).toContain(new URL('.', page.url()).pathname);
  expect(state.active).toBe(true);
  expect(state.names).toContain('tw-resilience-v2.0-ticker-slow');
  for (const suffix of ['/preparedness.html', '/literacy.html', '/app.js', '/data/resilience.json', '/data/literacy_questions.json', '/assets/pwa-icon-192.png']) {
    expect(state.urls.some(url => url.endsWith(suffix))).toBe(true);
  }
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute('href', 'manifest.webmanifest');
});

test('Family checklist remains usable and stored while offline', async ({ page, context, browserName }, testInfo) => {
  await page.goto('/preparedness.html');
  await waitForServiceWorkerControl(page);
  await expect(page.locator('.check-item')).toHaveCount(20);
  await page.locator('.check-item input').first().check();
  const saved = await page.evaluate(() => localStorage.getItem('cross-strait-preparedness-v1'));
  expect(Object.values(JSON.parse(saved)).some(Boolean)).toBe(true);
  await context.setOffline(true);
  await expect.poll(() => page.evaluate(() => navigator.onLine)).toBe(false);
  await offlineNavigation(page, browserName, '/preparedness.html', () => page.goto('/preparedness.html'), testInfo);
  await expect(page.locator('#connection-status')).toContainText('目前離線');
  await expect(page.locator('.check-item input').first()).toBeChecked();
  await page.locator('.check-item input').nth(1).check();
  await expect(page.locator('#checklist-progress')).toContainText('已完成 2 / 20');
});

test('Media literacy questions and feedback work offline', async ({ page, context, browserName }, testInfo) => {
  await page.goto('/literacy.html');
  await waitForServiceWorkerControl(page);
  await expect(page.locator('#quiz-start')).toContainText('30');
  await context.setOffline(true);
  await expect.poll(() => page.evaluate(() => navigator.onLine)).toBe(false);
  await offlineNavigation(page, browserName, '/literacy.html', () => page.reload(), testInfo);
  await expect(page.locator('#connection-status')).toContainText('目前離線');
  await page.getByRole('button', { name: /開始隨機 10 題/ }).click();
  await expect(page.locator('.quiz-choice')).toHaveCount(4);
  await page.locator('.quiz-choice').first().click();
  await expect(page.locator('.quiz-feedback')).toBeVisible();
  await expect(page.locator('#quiz-area a')).toBeVisible();
});

test('Offline travel warning is dated and live military data is not shown as current', async ({ page, context, browserName }, testInfo) => {
  await page.goto('/travel-safety.html');
  await waitForServiceWorkerControl(page);
  await expect(page.locator('.travel-warning')).toContainText('最後查核：2026-12-04');
  await context.setOffline(true);
  await expect.poll(() => page.evaluate(() => navigator.onLine)).toBe(false);
  await offlineNavigation(page, browserName, '/travel-safety.html', () => page.reload(), testInfo);
  await expect(page.locator('#connection-status')).toContainText('目前離線；動態觀測資料與官方警示可能過期');
  await expect(page.locator('.travel-warning')).toBeVisible();
  await expectMilitaryDataNotPresentedAsCurrent(page);
});

test('Offline dashboard shows its dated snapshot with an expiry warning', async ({ page, context, browserName }, testInfo) => {
  await page.goto('/resilience.html');
  await waitForServiceWorkerControl(page);
  await page.goto('/');
  await expect(page.locator('#pla-stats')).toContainText(/20\d\d-\d\d-\d\d/);
  await context.setOffline(true);
  await expect.poll(() => page.evaluate(() => navigator.onLine)).toBe(false);
  await offlineNavigation(page, browserName, '/', () => page.reload(), testInfo);
  await expect(page.locator('#offline-status-banner')).toContainText('目前離線：');
  await expect(page.locator('#offline-status-banner')).toContainText('可能過期');
  await expect(page.locator('#pla-stats')).toContainText(/統計期間（台灣時間）|最新統計日期/);
  await expect(page.locator('#pla-stats')).toContainText(/20\d\d-\d\d-\d\d/);
  await expectMilitaryDataNotPresentedAsCurrent(page);
  await context.setOffline(false);
  const responseWait = page.waitForResponse(response => /\/data\/military_daily\.json(?:\?|$)/.test(response.url()) && response.status() === 200);
  await page.locator('#refresh-now').click();
  const response = await responseWait;
  const payload = await response.json();
  await expect(page.locator('#pla-stats')).toContainText(payload.data[0].observation_date);
  expect(Array.isArray(payload.data)).toBe(true);
});

test('Network restoration makes the live military feed available again', async ({ page, context }) => {
  await page.goto('/resilience.html');
  await waitForServiceWorkerControl(page);
  await context.setOffline(true);
  await expect.poll(() => page.evaluate(() => navigator.onLine)).toBe(false);
  await expect(page.locator('.offline-status')).toContainText('目前離線');
  await context.setOffline(false);
  const response = await page.evaluate(async () => {
    const res = await fetch('./data/military_daily.json');
    return { status: res.status, payload: await res.json() };
  });
  expect(response.status).toBe(200);
  expect(Array.isArray(response.payload.data)).toBe(true);
});

test('Event QR is generated locally without a QR service request', async ({ page }) => {
  const qrRequests = [];
  page.on('request', request => { if (/api\.qrserver\.com/i.test(request.url())) qrRequests.push(request.url()); });
  await page.goto('/events/judicial-2026-natl-115-1/');
  await page.locator('[data-show-qr]').click();
  await expect.poll(() => page.locator('#event-qr').evaluate(node => node.childElementCount)).toBeGreaterThan(0);
  expect(qrRequests).toEqual([]);
});

test('New Service Worker activation clears obsolete cache versions', async ({ page }) => {
  await page.goto('/resilience.html');
  await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);
  await page.evaluate(async () => {
    await caches.open('tw-resilience-obsolete-phase5-test');
    await caches.open('tw-resilience-v2.0-rc4');
    const old = await navigator.serviceWorker.getRegistration('./');
    if (old) await old.unregister();
    await navigator.serviceWorker.register('./service-worker.js?phase5-update-check=1', { scope: './' });
  });
  await expect.poll(() => page.evaluate(async () => {
    const registration = await navigator.serviceWorker.getRegistration('./');
    return !!(registration && registration.active && registration.active.scriptURL.includes('phase5-update-check=1'));
  }), { timeout: 15000 }).toBe(true);
  await expect.poll(() => page.evaluate(() => caches.has('tw-resilience-obsolete-phase5-test'))).toBe(false);
  await expect.poll(() => page.evaluate(() => caches.has('tw-resilience-v2.0-rc4'))).toBe(false);
  await expect.poll(() => page.evaluate(() => caches.has('tw-resilience-v2.0-ticker-slow'))).toBe(true);
});

test('Education pages fit a 320px viewport', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 740 });
  for (const path of ['/resilience.html', '/preparedness.html', '/literacy.html']) {
    await page.goto(path);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
    expect(overflow, `horizontal overflow at ${path}`).toBe(false);
  }
});
