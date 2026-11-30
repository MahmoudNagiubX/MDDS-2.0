import fs from 'node:fs'
import path from 'node:path'
import { test, expect } from '@playwright/test'

const password = 'MDDS-browser-test-2026!'

async function currentSchemas(page) {
  return page.evaluate(async () => (await fetch('/api/assessment-schemas')).json())
}

async function fillSchema(page, schema, values = {}) {
  for (const field of schema.fields) {
    if (field.type === 'select') {
      const categories = field.categories
      let value = Array.isArray(categories) ? categories[0] : Object.keys(categories || {})[0]
      if (field.name === 'gender') value = '2'
      if (field.name === 'Sex') value = '1'
      if (field.name === 'cholesterol') value = '2'
      if (field.name === 'active') value = '1'
      const target = String(values[field.name] ?? value)
      const select = page.locator(`select[name="${field.name}"]`)
      if ((await select.count()) > 0) {
        await select.selectOption(target)
      } else {
        await page.locator(`[data-field="${field.name}"] [data-value="${target}"]`).click()
      }
      continue
    }
    const locator = page.locator(`input[name="${field.name}"]`)
    let value = values[field.name]
    if (value == null) {
      if (field.required) value = field.constraints?.minimum ?? 0
      else continue
    }
    await locator.fill(String(value))
  }
}

async function downloadPdf(page, nameFragment) {
  const downloadStarted = page.waitForEvent('download')
  await page.getByRole('button', { name: /Download report|Download PDF/ }).click()
  const download = await downloadStarted
  expect(download.suggestedFilename()).toContain(nameFragment)
  const downloadedPath = await download.path()
  expect(fs.readFileSync(downloadedPath).subarray(0, 4).toString()).toBe('%PDF')
}

test('authenticated patient can use the real assessment and workspace APIs', async ({ page }, testInfo) => {
  const pageErrors = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  const stamp = Date.now()
  const username = `phase09-${stamp}`
  const email = `phase09-${stamp}@example.test`

  await page.goto('/')
  await expect(page.getByRole('heading', { name: /Medical insight/ })).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('landing-desktop.png'), fullPage: true })
  await page.getByRole('link', { name: 'Get started' }).first().click()
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password').first().fill(password)
  await page.getByLabel('Confirm password').fill(password)
  await page.screenshot({ path: testInfo.outputPath('signup.png'), fullPage: true })
  await page.getByRole('button', { name: /Create account/ }).click()
  await expect(page).toHaveURL(/onboarding/)
  await page.getByRole('button', { name: /Go to dashboard/ }).click()
  await expect(page.getByRole('heading', { name: /Your health workspace/ })).toBeVisible()
  await expect(page.getByText('Your history starts here')).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('dashboard-empty.png'), fullPage: true })

  // Save synthetic context consent; the chat still requires an in-chat opt-in.
  await page.goto('/profile')
  await page.getByRole('tab', { name: 'Privacy' }).click()
  await page.getByLabel('Allow relevant profile context').check()
  await page.getByRole('button', { name: /Save profile/ }).click()
  await expect(page.getByText('Your profile has been updated.')).toBeVisible()

  const schemas = await currentSchemas(page)
  await page.goto('/assessments/heart')
  await fillSchema(page, schemas.schemas.cardiovascular, { age_years: 52, height: 168, weight: 76, ap_hi: 132, ap_lo: 84, cholesterol: 2, gluc: 1, gender: 2, smoke: 0, alco: 0, active: 1 })
  await page.getByRole('button', { name: /Run assessment|Run screening/ }).click()
  await expect(page.getByRole('heading', { name: /Screening model output|Assessment result/ })).toBeVisible()
  await expect(page.getByText(/What moved the model score|Feature contributions/)).toBeVisible()
  const heartUrl = page.url()
  const heartId = heartUrl.split('/').at(-1)
  await page.screenshot({ path: testInfo.outputPath('heart-result.png'), fullPage: true })
  await downloadPdf(page, 'cardiovascular')

  await page.goto('/assessments/diabetes')
  await fillSchema(page, schemas.schemas.diabetes, { BMI: 27, GenHlth: 3, MentHlth: 2, PhysHlth: 1, Age: 8, Sex: 1, Education: 5, Income: 6 })
  await page.getByRole('button', { name: /Run assessment|Run screening/ }).click()
  await expect(page.getByRole('heading', { name: /Screening model output|Assessment result/ })).toBeVisible()
  await expect(page.getByText('Diabetes & Prediabetes Screening')).toBeVisible()
  const diabetesId = page.url().split('/').at(-1)
  await downloadPdf(page, 'diabetes')

  await page.goto('/assessments/kidney')
  await fillSchema(page, schemas.schemas.kidney, {
    age: 53, bp: 80, bgr: 121, bu: 36, sc: 1.2, sod: 139, pot: 4.5,
    hemo: 12.8, pcv: 40, wc: 8000, rc: 4.5,
  })
  await expect(page.getByText(/of 24 inputs supplied/)).toBeVisible()
  await page.getByRole('button', { name: /Run assessment|Run screening/ }).click()
  await expect(page.getByRole('heading', { name: /Screening model output|Assessment result/ })).toBeVisible()
  const kidneyId = page.url().split('/').at(-1)
  await downloadPdf(page, 'kidney')

  // Use one authorized local BRISC training image for an integration smoke test.
  const projectRoot = path.resolve(process.cwd(), '..')
  const manifest = fs.readFileSync(path.join(projectRoot, 'data/manifests/brain/classification_train.csv'), 'utf8').trim().split(/\r?\n/)
  const headers = manifest[0].split(',')
  const imageColumn = headers.indexOf('relative_image_path')
  const sample = manifest.slice(1).map((line) => line.split(',')).find((row) => row[headers.indexOf('class_label')] === 'glioma')
  expect(sample, 'A local authorized BRISC training image is required for this real-model test').toBeTruthy()
  const imagePath = path.join(projectRoot, 'data/raw/brisc2025/kaggle_v6/brisc2025', sample[imageColumn])
  expect(fs.existsSync(imagePath), 'The selected BRISC image must be present locally').toBe(true)
  await page.goto('/assessments/brain')
  await page.locator('input[type="file"]').setInputFiles(imagePath)
  await expect(page.getByAltText('Selected MRI image preview')).toBeVisible()
  await page.getByRole('button', { name: /Analyze image/ }).click()
  await expect(page).toHaveURL(/assessments\/brain\/.+\/viewer/, { timeout: 120_000 })
  await expect(page.getByRole('heading', { name: 'Interactive MRI viewer' })).toBeVisible()
  await expect(page.locator('.viewer-image')).toBeVisible()
  const brainId = page.url().split('/').at(-2)
  const gradcamTab = page.getByRole('tab', { name: 'Grad-CAM overlay' })
  if (await gradcamTab.isEnabled()) {
    await gradcamTab.click()
    await expect(gradcamTab).toHaveAttribute('aria-selected', 'true')
    await page.getByRole('slider', { name: 'Overlay opacity' }).fill('48')
  }
  const segmentationTab = page.getByRole('tab', { name: 'Segmentation overlay' })
  if (await segmentationTab.isEnabled()) {
    await segmentationTab.click()
    await expect(segmentationTab).toHaveAttribute('aria-selected', 'true')
    await page.getByRole('slider', { name: 'Overlay opacity' }).fill('62')
  }
  await page.getByRole('button', { name: 'Zoom in' }).click()
  const canvas = page.locator('.viewer-canvas')
  const box = await canvas.boundingBox()
  if (box) {
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
    await page.mouse.down()
    await page.mouse.move(box.x + box.width / 2 + 18, box.y + box.height / 2 + 12)
    await page.mouse.up()
  }
  await page.screenshot({ path: testInfo.outputPath('mri-viewer.png'), fullPage: true })
  await downloadPdf(page, 'brain')

  await page.goto('/history')
  await expect(page.getByText('4 saved')).toBeVisible()
  await expect(page.getByText('Cardiovascular assessment', { exact: true })).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('history.png'), fullPage: true })
  await page.getByRole('combobox', { name: 'Assessment' }).selectOption('diabetes')
  await expect(page.getByText('1 saved')).toBeVisible()
  await expect(page.getByText('Diabetes screening', { exact: true })).toBeVisible()

  await page.goto('/assistant')
  await expect(page.getByLabel(/Allow saved profile and assessment context/)).not.toBeChecked()
  await expect(page.getByText(/Service unavailable/i).first()).toBeVisible()
  await page.getByRole('button', { name: /What should I discuss with my doctor/ }).click()
  await expect(page.getByText(/not configured|unavailable/i).last()).toBeVisible({ timeout: 30_000 })
  await expect(page.getByText('What should I discuss with my doctor?')).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('assistant-unavailable.png'), fullPage: true })

  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.screenshot({ path: testInfo.outputPath('dashboard-dark.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/dashboard')
  await expect(page.getByRole('heading', { name: /Your health workspace/ })).toBeVisible()
  await expect(page.locator('body')).not.toHaveCSS('overflow-x', 'scroll')
  await page.screenshot({ path: testInfo.outputPath('dashboard-mobile.png'), fullPage: true })
  await page.getByRole('button', { name: 'Switch to light theme' }).click()

  await page.locator('.user-menu-button').click()
  await page.getByRole('menuitem', { name: /Sign out/ }).click()
  await expect(page).toHaveURL(/signin/)
  await page.goto('/dashboard')
  await expect(page).toHaveURL(/signin/)
  expect(pageErrors).toEqual([])

  // Keep IDs referenced in assertions so the workflow explicitly verifies each real record.
  expect([heartId, diabetesId, kidneyId, brainId].every(Boolean)).toBe(true)
})
