const { test, expect } = require('@playwright/test');
const widths = [390, 768, 1024, 1440];
for (const width of widths) {
  test(`${width}px layout and dashboard interactions`, async ({ page }, testInfo) => {
    const errors = [];
    const badResponses = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('response', response => { if (response.status() === 404) badResponses.push(response.url()); });
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/');
    await expect(page.getByRole('heading', { name: '最新安全情勢' })).toBeVisible();
    await expect(page.locator('#security-metrics')).toBeVisible();
    await expect(page.locator('#national-security')).toBeVisible();
    await expect(page.locator('#maritime-safety')).toBeVisible();
    await expect(page.locator('#event-search')).toBeVisible();
    await page.locator('details.trend summary').click();
    await expect(page.locator('#pla-detail')).toBeVisible();
    await expect(page.locator('#event-search-status')).not.toHaveText('載入事件資料中', { timeout: 10000 });
    const allResults = await page.locator('#event-search-status').textContent();
    await page.locator('#event-query').fill('__no_such_public_event__');
    await expect(page.locator('#event-search-results .empty')).toBeVisible();
    await page.locator('#event-query').fill('');
    await expect(page.locator('#event-search-status')).toHaveText(allResults);
    const sourceHrefs = await page.locator('#event-search-results a[href]').evaluateAll(nodes => nodes.map(node => node.href));
    expect(sourceHrefs.every(href => /^https?:\/\//.test(href))).toBe(true);
    const [download] = await Promise.all([page.waitForEvent('download'), page.locator('#export-events').click()]);
    expect(download.suggestedFilename()).toBe('cross-strait-events.csv');
    const before = await page.locator('html').getAttribute('data-theme');
    await page.locator('#theme').click();
    expect(await page.locator('html').getAttribute('data-theme')).not.toBe(before);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
    expect(overflow, `horizontal overflow at ${width}px`).toBe(false);
    await page.locator('#security-dashboard-title').scrollIntoViewIfNeeded();
    await page.screenshot({ path: testInfo.outputPath(`${testInfo.project.name}-${width}.png`) });
    expect(errors).toEqual([]);
    expect(badResponses).toEqual([]);
  });
}
