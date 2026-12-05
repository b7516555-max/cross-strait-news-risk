const { test, expect } = require('@playwright/test');
const widths = [390, 768, 1024, 1440];
for (const width of widths) {
  test(`${width}px layout and dashboard interactions`, async ({ page }, testInfo) => {
    const errors = [];
    const badResponses = [];
    const archiveRequests = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    page.on('response', response => { if (response.status() === 404) badResponses.push(response.url()); });
    page.on('request', request => { if (request.url().includes('/data/archive/index.json')) archiveRequests.push(request.url()); });
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/');
    expect(archiveRequests).toHaveLength(0);
    await expect(page.getByRole('heading', { name: '最新安全情勢' })).toBeVisible();
    await expect(page.locator('#security-metrics')).toBeVisible();
    await expect(page.locator('#national-security')).toBeVisible();
    await expect(page.locator('#maritime-safety')).toBeVisible();
    await expect(page.locator('#pla-history-monthly')).toContainText('國防部官方報告月統計');
    await expect(page.locator('#event-search')).toBeVisible();
    await page.locator('details.trend summary').click();
    await expect(page.locator('#pla-detail')).toBeVisible();
    await page.locator('#pla-range').selectOption('30');
    await expect(page.locator('#pla-detail svg')).toBeVisible();
    await expect(page.locator('#factcheck-list .factcheck-card').first()).toBeVisible();
    await expect(page.locator('#politician-ranking-list .ranking-card').first()).toBeVisible();
    const partyBar = page.locator('#party-chart .bar-row').first();
    await partyBar.click();
    await expect(page.locator('#party-chart .bar-row[aria-pressed="true"]')).toHaveCount(1);
    const selectedParty = await partyBar.locator('.bar-name').textContent();
    await expect(page.locator('#party-events-title')).toContainText(selectedParty);
    await expect(page.locator('#party-events .event-item').first()).toBeVisible();
    const partyFilter = page.locator('#ranking-party-filters button[data-ranking-party="中國國民黨"]');
    await partyFilter.click();
    await expect(page.locator('#politician-ranking-list .ranking-card').first()).toHaveAttribute('data-party', '中國國民黨');
    await page.locator('#ranking-party-filters button[data-ranking-party="全部"]').click();
    await page.locator('#event-query').focus();
    await expect(page.locator('#event-search-status')).toHaveAttribute('data-archive-state', 'loaded', { timeout: 15000 });
    expect(archiveRequests).toHaveLength(1);
    const allResults = await page.locator('#event-search-status').textContent();
    await page.locator('#event-query').fill('__no_such_public_event__');
    await expect(page.locator('#event-search-results .empty')).toBeVisible();
    await page.locator('#event-query').fill('');
    await expect(page.locator('#event-search-status')).toHaveText(allResults);
    const firstDate = await page.locator('#event-search-results .event-card .event-meta').evaluateAll(nodes => {
      for (const node of nodes) {
        const match = node.textContent.match(/(?:事件日期|發布日期)：(\d{4})\/(\d{2})\/(\d{2})/);
        if (match) return `${match[1]}-${match[2]}-${match[3]}`;
      }
      return null;
    });
    expect(firstDate).toBeTruthy();
    await page.locator('#event-from').fill(firstDate);
    await page.locator('#event-to').fill(firstDate);
    await expect(page.locator('#event-search-results .event-card').first()).toBeVisible();
    await page.locator('#event-from').fill('');
    await page.locator('#event-to').fill('');
    const exactTitle = await page.locator('#event-search-results .event-card h3').first().evaluate(node => node.firstChild.textContent.trim());
    await page.locator('#event-query').fill(exactTitle);
    await expect(page.locator('#event-search-results .event-card').first()).toContainText(exactTitle);
    const sourceHrefs = await page.locator('#event-search-results a[href]').evaluateAll(nodes => nodes.map(node => node.href));
    expect(sourceHrefs.every(href => /^https?:\/\//.test(href))).toBe(true);
    if (testInfo.project.name === 'webkit') {
      await page.evaluate(() => {
        const originalCreate = URL.createObjectURL.bind(URL);
        URL.createObjectURL = blob => { window.__csvExportBlob = blob; return originalCreate(blob); };
        document.addEventListener('click', event => {
          const link = event.target.closest('a[download]');
          if (!link) return;
          window.__csvDownloadIntent = { filename: link.download, href: link.href };
          event.preventDefault();
        }, true);
      });
      await page.evaluate(() => document.getElementById('export-events').click());
      const exported = await page.evaluate(async () => ({
        intent: window.__csvDownloadIntent,
        type: window.__csvExportBlob && window.__csvExportBlob.type,
        text: window.__csvExportBlob && await window.__csvExportBlob.text()
      }));
      expect(exported.intent.filename).toBe('cross-strait-events.csv');
      expect(exported.intent.href).toMatch(/^blob:/);
      expect(exported.type).toContain('text/csv');
      expect(exported.text).toContain('"id","title","category"');
      expect(exported.text).toContain(exactTitle);
    } else {
      const [download] = await Promise.all([page.waitForEvent('download'), page.locator('#export-events').click()]);
      expect(download.suggestedFilename()).toBe('cross-strait-events.csv');
      const stream = await download.createReadStream();
      let csv = '';
      for await (const chunk of stream) csv += chunk.toString('utf8');
      expect(csv).toContain(exactTitle);
    }
    const before = await page.locator('html').getAttribute('data-theme');
    await page.locator('#theme').click();
    expect(await page.locator('html').getAttribute('data-theme')).not.toBe(before);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
    expect(overflow, `horizontal overflow at ${width}px`).toBe(false);
    await page.locator('#security-dashboard-title').scrollIntoViewIfNeeded();
    await page.screenshot({ path: testInfo.outputPath(`${testInfo.project.name}-${width}.png`) });
    expect(badResponses, `404 responses: ${JSON.stringify(badResponses)}`).toEqual([]);
    expect(errors).toEqual([]);
  });
}

test('event search deep link loads archives and offers retry after a source failure', async ({ browser }) => {
  const context = await browser.newContext({ serviceWorkers: 'block' });
  const page = await context.newPage();
  let archiveAttempts = 0;
  await page.route(/\/data\/archive\/index\.json(?:\?.*)?$/, route => {
    archiveAttempts += 1;
    return archiveAttempts === 1 ? route.abort() : route.continue();
  });
  await page.goto('/#event-search');
  await expect(page.locator('#event-search-status')).toHaveAttribute('data-archive-state', 'error', { timeout: 15000 });
  await expect(page.locator('#event-search-status')).toContainText('歷史封存暫時無法載入');
  await page.getByRole('button', { name: '重試載入歷史資料' }).click();
  await expect(page.locator('#event-search-status')).toHaveAttribute('data-archive-state', 'loaded', { timeout: 15000 });
  expect(archiveAttempts).toBe(2);
  await context.close();
});

for (const [path, heading] of [
  ['/economy.html', '經濟安全與經濟措施觀測'],
  ['/legal-warfare.html', '法律文件與國際地位觀測'],
  ['/cybersecurity.html', '數位安全與資訊查核'],
  ['/exchanges.html', '兩岸宗教、文化與民間交流'],
  ['/international.html', '國際台海安全觀測'],
  ['/knowledge.html', '事件知識與查證方法'],
  ['/reports.html', '每日、每週及每月安全觀測摘要']
]) {
  test(`Phase 3 page loads: ${path}`, async ({ page }) => {
    const errors=[];const bad=[];
    page.on('pageerror',error=>errors.push(error.message));
    page.on('console',message=>{if(message.type()==='error')errors.push(message.text());});
    page.on('response',response=>{if(response.status()===404)bad.push(response.url());});
    await page.setViewportSize({width:390,height:844});
    await page.goto(path);
    await expect(page.getByRole('heading',{name:heading})).toBeVisible();
    if(path==='/transparency.html'){
      await expect(page.locator('#classification-review-count')).not.toHaveText('讀取中');
      await expect(page.locator('#source-list .source-row').first()).toBeVisible();
    }
    expect(await page.evaluate(()=>document.documentElement.scrollWidth>document.documentElement.clientWidth)).toBe(false);
    expect(bad, `404 responses for ${path}: ${JSON.stringify(bad)}`).toEqual([]);expect(errors).toEqual([]);
  });
}

test('permanent event page exposes status and original source', async ({page})=>{
  const response=await page.request.get('/data/events.json');
  const payload=await response.json();
  const event=(payload.data||[]).find(row=>row.id&&row.sources&&row.sources.length);
  expect(event).toBeTruthy();
  await page.goto('/events/'+encodeURIComponent(event.id)+'/');
  await expect(page.getByText('查證與歸因狀態')).toBeVisible();
  await expect(page.locator('a[href^="https://"]').first()).toBeVisible();
});
