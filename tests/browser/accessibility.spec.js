const { test, expect } = require('@playwright/test');
const AxeBuilder = require('@axe-core/playwright').default;

const targets = [
  ['首頁', '/#security-dashboard'],
  ['軍事觀測', '/#pla-title'],
  ['國安案件', '/#national-security'],
  ['海域安全', '/#maritime-safety'],
  ['全站搜尋', '/#event-search'],
  ['永久事件頁', '/events/judicial-2026-natl-115-1/'],
  ['全民安全指南', '/resilience.html'],
  ['媒體識讀', '/literacy.html'],
  ['家庭準備清單', '/preparedness.html'],
  ['赴中安全資訊', '/travel-safety.html'],
  ['透明度頁', '/transparency.html']
];

test('axe WCAG AA scan for release-critical pages in light and dark themes', async ({ page }) => {
  const findings = [];
  for (const [name, path] of targets) {
    await page.goto(path);
    await expect(page.locator('main#main-content')).toBeAttached();
    for (const theme of ['light', 'dark']) {
      if (theme === 'dark') {
        const toggle = page.locator('#theme, #theme-toggle').first();
        await toggle.click();
      }
      const result = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
        .analyze();
      for (const violation of result.violations) {
        findings.push({
          page: name,
          theme,
          id: violation.id,
          impact: violation.impact,
          description: violation.help,
          nodes: violation.nodes.map(node => ({ target: node.target, summary: node.failureSummary }))
        });
      }
    }
  }
  expect(findings, JSON.stringify(findings, null, 2)).toEqual([]);
});

test('keyboard can skip the navigation and focus main content', async ({ page }) => {
  await page.goto('/');
  await page.keyboard.press('Tab');
  const skip = page.getByRole('link', { name: '跳至主要內容' });
  await expect(skip).toBeFocused();
  await expect(skip).toBeVisible();
  await page.keyboard.press('Enter');
  await expect(page.locator('main#main-content')).toBeFocused();
});
