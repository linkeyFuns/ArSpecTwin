import { mkdir } from 'node:fs/promises'
import { join } from 'node:path'
import { expect, test, type Page } from '@playwright/test'

const WORKSPACES = [
  { id: 'cr-simulation', label: '氩 CR 模拟', ready: async (page: Page) => {
    await expect(page.locator('select[name="model"]')).toBeVisible()
    await expect(page.locator('select[name="model"] option').first()).toBeAttached()
  } },
  { id: 'scan-compare', label: '参数扫描与模型对照', ready: async (page: Page) => {
    await expect(page.getByRole('button', { name: '同工况模型对照', exact: true })).toBeVisible()
  } },
  { id: 'analysis', label: '光谱分析', ready: async (page: Page) => {
    await expect(page.getByRole('button', { name: 'CR 理论光谱与模型跃迁表', exact: true })).toBeVisible()
  } },
  { id: 'results', label: '数据与结果', ready: async (page: Page) => {
    await expect(page.getByRole('button', { name: /CR 研究运行/ })).toBeVisible()
  } },
  { id: 'system', label: '系统与高级功能', ready: async (page: Page) => {
    await expect(page.getByRole('button', { name: '系统状态与实验门禁', exact: true })).toBeVisible()
  } },
] as const

const VIEWPORTS = [
  { width: 1920, height: 1080 },
  { width: 1440, height: 900 },
  { width: 1280, height: 720 },
] as const

test('all five primary workspaces remain usable without horizontal overflow on desktop viewports', async ({ page }) => {
  test.setTimeout(150_000)
  const screenshotDir = process.env.ARSPECTWIN_R31_SCREENSHOT_DIR
  if (screenshotDir) await mkdir(screenshotDir, { recursive: true })
  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await expect(page.locator('select[name="model"] option').first()).toBeAttached()
  for (const viewport of VIEWPORTS) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height })
    for (const workspace of WORKSPACES) {
      await page.getByRole('navigation', { name: '科研工作区' }).getByRole('button', { name: workspace.label, exact: true }).click()
      await expect(page.getByRole('heading', { name: workspace.label, exact: true })).toBeVisible()
      await workspace.ready(page)
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
      expect(overflow, `${workspace.label} @ ${viewport.width}x${viewport.height}`).toBeLessThanOrEqual(2)
      if (screenshotDir) {
        await page.evaluate(() => window.scrollTo(0, 0))
        await page.screenshot({
          path: join(screenshotDir, 'after_' + `${viewport.width}x${viewport.height}-${workspace.id}.png`),
          fullPage: true,
        })
      }
    }
  }
})
