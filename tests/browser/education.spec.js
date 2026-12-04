const { test, expect } = require('@playwright/test');
for (const width of [390,768,1024,1440]) {
  test('education flows at '+width+'px', async ({page}) => {
    const errors=[],bad=[],externalQr=[];page.on('pageerror',e=>errors.push(e.message));page.on('response',r=>{if(r.status()===404)bad.push(r.url());});page.on('request',r=>{if(/api\.qrserver\.com/i.test(r.url()))externalQr.push(r.url());});
    await page.setViewportSize({width,height:900});
    await page.goto('/resilience.html');
    await expect(page.getByRole('heading',{name:'全民安全與應變指南'})).toBeVisible();
    await expect(page.locator('#resilience-guides .observatory-card')).toHaveCount(6);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth>document.documentElement.clientWidth)).toBe(false);
    await page.goto('/preparedness.html');
    await expect(page.locator('.check-item')).toHaveCount(20);
    await page.locator('.check-item input').first().check();
    await expect(page.locator('#checklist-progress')).toContainText('已完成 1 / 20');
    await page.reload();await expect(page.locator('.check-item input').first()).toBeChecked();
    await page.locator('#reset-checklist').click();await expect(page.locator('.check-item input').first()).not.toBeChecked();
    await page.goto('/literacy.html');await expect(page.locator('#quiz-start')).toContainText('30');
    await page.locator('#quiz-start').click();await expect(page.locator('.quiz-choice')).toHaveCount(4);
    await page.locator('.quiz-choice').first().click();await expect(page.locator('.quiz-feedback')).toBeVisible();
    await expect(page.locator('#quiz-area a')).toBeVisible();
    await page.goto('/verify.html');await page.locator('#verify-query').fill('example query');await page.locator('#make-search-links').click();
    await expect(page.locator('#verify-links a')).toHaveCount(4);
    await page.goto('/travel-safety.html');await expect(page.locator('.travel-warning')).toContainText('最後查核：2026-12-04');
    await page.goto('/topics.html');await expect(page.getByRole('heading',{name:'重大公開事件與安全知識專題'})).toBeVisible();
    await page.goto('/events/judicial-2026-natl-115-1/');
    await expect(page.locator('meta[property="og:type"]')).toHaveAttribute('content','article');
    await expect(page.locator('[data-share-page]')).toBeVisible();
    await expect(page.locator('[data-copy-page]')).toBeVisible();
    await page.locator('[data-show-qr]').click();
    await expect(page.locator('#event-qr')).toBeVisible();
    await expect.poll(()=>page.locator('#event-qr').evaluate(el=>el.childElementCount)).toBeGreaterThan(0);
    expect(externalQr).toEqual([]);
    expect(errors).toEqual([]);expect(bad).toEqual([]);
  });
}
test('manifest and service worker use the project-relative scope',async({page})=>{
  await page.goto('/resilience.html');
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute('href','manifest.webmanifest');
  await expect.poll(async()=>!!(await page.evaluate(()=>navigator.serviceWorker.getRegistration('./')))).toBe(true);
});
