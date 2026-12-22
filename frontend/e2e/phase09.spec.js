import fs from 'node:fs'
import path from 'node:path'
import { test, expect } from '@playwright/test'

const password = 'MDDS-browser-test-2026!'

async function currentSchemas(page) {
  return page.evaluate(async () => (await fetch('/api/assessment-schemas')).json())
}

async function fillSchema(page, schema, values = {}) {
  const form = page.locator('form.assessment-form')
  await form.waitFor()

  const filled = new Set()
  const nextButton = form.getByRole('button', { name: /^Next$/ })
  const stepCounter = form.locator('.step-counter')
  let prematureSubmitUrl = null
  const onRequest = (req) => {
    if (req.method() === 'POST' && req.url().includes('/api/assessments/')) {
      prematureSubmitUrl = req.url()
    }
  }
  page.on('request', onRequest)

  try {
    while (true) {
      const activeStepGroup = form.locator('.field-group.is-step-active')
      const isMultiStep = (await activeStepGroup.count()) > 0
      const scope = isMultiStep ? activeStepGroup.first() : form
      if (prematureSubmitUrl || !(await scope.isVisible())) {
        const remaining = schema.fields.filter((f) => !filled.has(f.name)).map((f) => f.name)
        throw new Error(
          `Assessment form is no longer active (${prematureSubmitUrl ? `premature POST ${prematureSubmitUrl}, ` : ''}URL: ${page.url()}) with remaining field(s): [${remaining.join(', ')}].`,
        )
      }

      const stepLabel =
        (await stepCounter.count()) > 0
          ? (await stepCounter.textContent())?.trim()
          : (await scope.locator('legend').first().textContent().catch(() => 'form'))?.trim()

      let filledInStep = 0
      for (const field of schema.fields) {
        if (filled.has(field.name)) continue

        const select = scope.locator(`select[name="${field.name}"]`)
        const segmented = scope.locator(`[data-field="${field.name}"]`)
        const input = scope.locator(`input[name="${field.name}"]`)

        const hasSelect = (await select.count()) > 0 && (await select.first().isVisible())
        const hasSegmented = (await segmented.count()) > 0 && (await segmented.first().isVisible())
        const hasInput = (await input.count()) > 0 && (await input.first().isVisible())
        if (!hasSelect && !hasSegmented && !hasInput) continue

        if (prematureSubmitUrl || !(await scope.isVisible())) {
          const remaining = schema.fields.filter((f) => !filled.has(f.name)).map((f) => f.name)
          throw new Error(
            `Assessment step "${stepLabel || 'unknown'}" disappeared before interacting with "${field.name}" (${prematureSubmitUrl ? `premature POST ${prematureSubmitUrl}, ` : ''}URL: ${page.url()}); remaining field(s): [${remaining.join(', ')}].`,
          )
        }

        if (field.type === 'select') {
          const categories = field.categories
          let value = Array.isArray(categories) ? categories[0] : Object.keys(categories || {})[0]
          if (field.name === 'gender') value = '2'
          if (field.name === 'Sex') value = '1'
          if (field.name === 'cholesterol') value = '2'
          if (field.name === 'active') value = '1'
          const target = String(values[field.name] ?? value)
          try {
            if (hasSelect) {
              await select.selectOption(target, { timeout: 5_000 })
            } else {
              const optionBtn = segmented.locator(`[data-value="${target}"]`)
              await expect(optionBtn).toBeVisible({ timeout: 5_000 })
              await optionBtn.click({ timeout: 5_000 })
            }
          } catch (error) {
            if (prematureSubmitUrl || !(await scope.isVisible())) {
              const remaining = schema.fields.filter((f) => !filled.has(f.name)).map((f) => f.name)
              throw new Error(
                `Assessment step "${stepLabel || 'unknown'}" navigated away while filling "${field.name}" (${prematureSubmitUrl ? `premature POST ${prematureSubmitUrl}, ` : ''}URL: ${page.url()}); remaining field(s): [${remaining.join(', ')}].`,
              )
            }
            throw error
          }
          filled.add(field.name)
          filledInStep += 1
          continue
        }

        let value = values[field.name]
        if (value == null) {
          if (field.required) value = field.constraints?.minimum ?? 0
          else {
            filled.add(field.name)
            filledInStep += 1
            continue
          }
        }
        await input.fill(String(value))
        filled.add(field.name)
        filledInStep += 1
      }

      const remainingFields = schema.fields.filter((field) => !filled.has(field.name))
      if (remainingFields.length === 0) break

      const hasNext = (await nextButton.count()) > 0 && (await nextButton.isVisible())
      if (!hasNext) {
        throw new Error(
          `Active step "${stepLabel || 'unknown'}" (filled ${filledInStep}, URL: ${page.url()}) has no visible control for remaining field(s) [${remainingFields.map((f) => f.name).join(', ')}] and no visible Next button.`,
        )
      }

      await nextButton.click()
      if (prematureSubmitUrl) {
        throw new Error(
          `Clicking Next on "${stepLabel || 'unknown'}" prematurely submitted (${prematureSubmitUrl} -> ${page.url()}) before remaining field(s) [${remainingFields.map((f) => f.name).join(', ')}] could be filled.`,
        )
      }
      if (isMultiStep && stepLabel) {
        await expect(stepCounter).not.toHaveText(stepLabel, { timeout: 5_000 })
      }
    }
  } finally {
    page.off('request', onRequest)
  }
}

async function downloadPdf(page, nameFragment, testInfo) {
  const downloadStarted = page.waitForEvent('download')
  await page.getByRole('button', { name: /Download report|Download PDF/ }).click()
  const download = await downloadStarted
  expect(download.suggestedFilename()).toContain(nameFragment)
  const downloadedPath = await download.path()
  expect(fs.readFileSync(downloadedPath).subarray(0, 4).toString()).toBe('%PDF')
  await download.saveAs(testInfo.outputPath(`${nameFragment}-report.pdf`))
}

async function verifyResultResponsive(page, testInfo, screenName) {
  const viewports = [
    { width: 1920, height: 1080 },
    { width: 1640, height: 924 },
    { width: 1366, height: 768 },
    { width: 1280, height: 800 },
    { width: 1024, height: 768 },
    { width: 768, height: 900 },
    { width: 390, height: 844 },
  ]
  for (const viewport of viewports) {
    await page.setViewportSize(viewport)
    await page.waitForTimeout(260)
    if (viewport.width <= 920) {
      await expect(page.locator('.shell-main')).toHaveCSS('margin-left', '0px')
      await expect(page.locator('.sidebar')).toBeHidden()
    }
    const widths = await page.evaluate(() => ({
      viewport: document.documentElement.clientWidth,
      document: document.documentElement.scrollWidth,
      overflowing: Array.from(document.querySelectorAll('body *'))
        .map((element) => {
          const rect = element.getBoundingClientRect()
          return {
            selector: `${element.tagName.toLowerCase()}${element.id ? `#${element.id}` : ''}${
              typeof element.className === 'string' && element.className.trim()
                ? `.${element.className.trim().replace(/\s+/g, '.')}`
                : ''
            }`,
            left: Math.round(rect.left),
            right: Math.round(rect.right),
            width: Math.round(rect.width),
          }
        })
        .filter((element) => element.right > window.innerWidth + 1 || element.left < -1)
        .slice(0, 8),
    }))
    if (viewport.width === 390) {
      await page.screenshot({ path: testInfo.outputPath(`${screenName}-390.png`), fullPage: true })
    }
    expect(
      widths.document,
      `${screenName} has horizontal overflow at ${viewport.width}px: ${JSON.stringify(widths.overflowing)}`,
    ).toBeLessThanOrEqual(widths.viewport + 1)
  }
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.waitForTimeout(260)
}

test('authenticated patient can use the real assessment and workspace APIs', async ({ page }, testInfo) => {
  const pageErrors = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  const stamp = Date.now()
  const username = `phase09-${stamp}`
  const email = `phase09-${stamp}@example.test`

  await page.goto('/')
  await expect(page.getByRole('heading', { name: /Medical insight/ })).toBeVisible()
  await expect(page.getByText(/Educational research prototype/i)).toHaveCount(0)
  await expect(page.getByTestId('neural-background')).toHaveCount(0)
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
  await expect(page.getByText(/Start a screening assessment or review earlier results in one private workspace/i)).toHaveCount(0)
  await expect(page.getByTestId('neural-background')).toHaveCount(1)
  await expect(page.getByText('Your history starts here')).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('dashboard-empty.png'), fullPage: true })

  // Save synthetic context consent; saved consent is authoritative in the assistant.
  await page.goto('/profile')
  await page.getByRole('tab', { name: 'Privacy' }).click()
  for (const viewport of [
    { width: 1920, height: 1080 },
    { width: 1640, height: 924 },
    { width: 1366, height: 768 },
    { width: 390, height: 844 },
  ]) {
    await page.setViewportSize(viewport)
    // Let the shared shell finish its responsive margin transition before measuring geometry.
    await page.waitForTimeout(260)
    await expect(page.locator('.profile-page')).toBeVisible()
    const geometry = await page.evaluate(() => {
      const main = document.querySelector('.shell-main').getBoundingClientRect()
      const content = document.querySelector('.workspace-content').getBoundingClientRect()
      const profile = document.querySelector('.profile-page').getBoundingClientRect()
      const topbar = document.querySelector('.topbar').getBoundingClientRect()
      const actions = document.querySelector('.topbar-actions').getBoundingClientRect()
      return {
        mainCenter: main.left + main.width / 2,
        contentWidth: content.width,
        profileCenter: profile.left + profile.width / 2,
        profileWidth: profile.width,
        documentWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
        clientWidth: document.documentElement.clientWidth,
        topbar: { left: topbar.left, right: topbar.right, width: topbar.width },
        actions: { left: actions.left, right: actions.right, width: actions.width },
        overflowing: Array.from(document.querySelectorAll('body *'))
          .map((element) => {
            const rect = element.getBoundingClientRect()
            return {
              selector: `${element.tagName.toLowerCase()}${element.id ? `#${element.id}` : ''}${
                typeof element.className === 'string' && element.className.trim()
                  ? `.${element.className.trim().replace(/\s+/g, '.')}`
                  : ''
              }`,
              left: Math.round(rect.left),
              right: Math.round(rect.right),
            }
          })
          .filter((element) => element.right > window.innerWidth + 1 || element.left < -1)
          .slice(0, 8),
      }
    })
    expect(Math.abs(geometry.profileCenter - geometry.mainCenter)).toBeLessThanOrEqual(2)
    expect(geometry.documentWidth, JSON.stringify(geometry)).toBeLessThanOrEqual(viewport.width + 1)
    expect(geometry.profileWidth).toBeGreaterThan(viewport.width <= 500 ? 330 : viewport.width * 0.68)
    await page.screenshot({ path: testInfo.outputPath(`profile-${viewport.width}.png`), fullPage: true })
  }
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.getByLabel('Allow relevant profile context').check()
  await page.getByRole('button', { name: /Save profile/ }).click()
  await expect(page.getByText('Your profile has been updated.')).toBeVisible()

  const schemas = await currentSchemas(page)
  await page.goto('/assessments/heart')
  const heartBanner = page.locator('.assessment-banner')
  await expect(heartBanner).toBeVisible()
  const heartBannerBox = await heartBanner.boundingBox()
  const heartGlow = heartBanner.locator('.ecg-pointer-glow')
  await page.mouse.move(1, 1)
  await page.mouse.move(heartBannerBox.x + heartBannerBox.width * 0.18, heartBannerBox.y + heartBannerBox.height * 0.2)
  const heartGlowStart = await heartGlow.boundingBox()
  await page.mouse.move(heartBannerBox.x + heartBannerBox.width * 0.84, heartBannerBox.y + heartBannerBox.height * 0.82)
  await expect
    .poll(async () => {
      const position = await heartGlow.boundingBox()
      return Math.hypot(position.x - heartGlowStart.x, position.y - heartGlowStart.y)
    })
    .toBeGreaterThan(8)
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: testInfo.outputPath('heart-assessment-pointer.png'), fullPage: true })
  await fillSchema(page, schemas.schemas.cardiovascular, { age_years: 52, height: 168, weight: 76, ap_hi: 132, ap_lo: 84, cholesterol: 2, gluc: 1, gender: 2, smoke: 0, alco: 0, active: 1 })
  await page.getByRole('button', { name: /Run assessment|Run screening/ }).click()
  await expect(page.getByRole('heading', { name: 'Assessment result', exact: true })).toBeVisible()
  await expect(page.locator('.result-finding-card .result-finding-title')).toBeVisible()
  await expect(page.locator('.result-finding-card .result-finding-title')).toHaveText(
    /^(Heart Risk Detected|No Heart Risk Detected|Inconclusive Heart Result)$/,
  )
  await expect(page.locator('.result-finding-card')).toContainText(/cardiovascular|heart|screening/i)
  await expect(page.getByRole('heading', { name: 'What this means' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'What to do next' })).toBeVisible()
  await expect(page.locator('.inputs-summary-card')).toBeVisible()
  await expect(page.getByRole('meter')).toHaveCount(0)
  await expect(
    page.getByText(/What moved the model score|Feature contributions|Model score|Operating threshold|Technical details/i),
  ).toHaveCount(0)
  const heartUrl = page.url()
  const heartId = heartUrl.split('/').at(-1)
  await page.screenshot({ path: testInfo.outputPath('heart-result.png'), fullPage: true })
  await verifyResultResponsive(page, testInfo, 'heart-result')
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.screenshot({ path: testInfo.outputPath('heart-result-dark.png'), fullPage: true })
  await page.getByRole('button', { name: 'Switch to light theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await downloadPdf(page, 'cardiovascular', testInfo)

  await page.goto('/assessments/diabetes')
  await fillSchema(page, schemas.schemas.diabetes, { BMI: 27, GenHlth: 3, MentHlth: 2, PhysHlth: 1, Age: 8, Sex: 1 })
  await page.getByRole('button', { name: /Run assessment|Run screening/ }).click()
  await expect(page.getByRole('heading', { name: 'Assessment result', exact: true })).toBeVisible()
  await expect(page.locator('.result-finding-card .result-finding-title')).toBeVisible()
  await expect(page.locator('.result-finding-card .result-finding-title')).toHaveText(
    /^(Diabetes Detected|No Diabetes Detected|Inconclusive Diabetes Result)$/,
  )
  await expect(page.locator('.result-finding-card')).toContainText(/diabetes|prediabetes|blood sugar|glucose/i)
  await expect(page.getByRole('heading', { name: 'What this means' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'What to do next' })).toBeVisible()
  await expect(page.getByRole('meter')).toHaveCount(0)
  await expect(
    page.getByText(/survey label predicted|What moved the model score|Feature contributions|Technical details/i),
  ).toHaveCount(0)
  await expect(page.locator('.inputs-summary-card')).not.toContainText(/Age band|Sex|Education|Income/i)
  await page.screenshot({ path: testInfo.outputPath('diabetes-result.png'), fullPage: true })
  await verifyResultResponsive(page, testInfo, 'diabetes-result')
  const diabetesId = page.url().split('/').at(-1)
  await downloadPdf(page, 'diabetes', testInfo)

  await page.goto('/assessments/kidney')
  await expect(page.getByText('Step 1 of 4')).toBeVisible()
  await expect(page.getByText(/\d+ of 24 supplied · min 22/)).toHaveCount(0)
  await page.screenshot({ path: testInfo.outputPath('kidney-stepper-polish.png'), fullPage: true })
  await fillSchema(page, schemas.schemas.kidney, {
    age: 53, bp: 80, bgr: 121, bu: 36, sc: 1.2, sod: 139, pot: 4.5,
    hemo: 12.8, pcv: 40, wc: 8000, rc: 4.5,
  })
  await expect(page.getByText(/\d+ of 24 supplied · min 22/)).toHaveCount(0)
  await page.getByRole('button', { name: /Run assessment|Run screening/ }).click()
  await expect(page.getByRole('heading', { name: 'Assessment result', exact: true })).toBeVisible()
  await expect(page.locator('.result-finding-card .result-finding-title')).toBeVisible()
  await expect(page.locator('.result-finding-card .result-finding-title')).toHaveText(
    /^(Kidney Concern Detected|No Kidney Concern Detected|Inconclusive Kidney Result)$/,
  )
  await expect(page.locator('.result-finding-card')).toContainText(/kidney|renal|screening/i)
  await expect(page.getByRole('heading', { name: 'What this means' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'What to do next' })).toBeVisible()
  await expect(page.locator('.inputs-summary-card')).toBeVisible()
  await expect(page.getByRole('meter')).toHaveCount(0)
  await expect(
    page.getByText(/What moved the model score|Feature contributions|Model score|Operating threshold|Technical details/i),
  ).toHaveCount(0)
  const kidneyId = page.url().split('/').at(-1)
  await page.screenshot({ path: testInfo.outputPath('kidney-result.png'), fullPage: true })
  await verifyResultResponsive(page, testInfo, 'kidney-result')
  await downloadPdf(page, 'kidney', testInfo)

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
  await expect(page.getByTestId('neural-background')).toHaveCount(1)
  await page.locator('input[type="file"]').setInputFiles(imagePath)
  await expect(page.getByAltText('Selected MRI image preview')).toBeVisible()
  await expect(page.getByRole('button', { name: /Analyze image/ })).toBeEnabled()
  await page.getByRole('button', { name: /Analyze image/ }).click()
  await expect(page).toHaveURL(/assessments\/brain\/.+\/viewer/, { timeout: 120_000 })
  await expect(page.getByRole('heading', { name: 'Interactive MRI viewer' })).toBeVisible()
  await expect(page.locator('.viewer-header .result-meta-line')).not.toContainText(/EfficientNet|ResNet34/i)
  await expect(page.locator('.inspector-summary-card .inspector-finding')).toBeVisible()
  await expect(page.locator('.inspector-summary-card .inspector-finding')).toHaveText(
    /^(Tumor Pattern Detected — (?:Glioma|Meningioma|Pituitary Tumor)|No Tumor Pattern Detected|Inconclusive MRI Result|Inconclusive — MRI Checks Disagree)$/,
  )
  await expect(page.getByRole('heading', { name: 'What this means' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'What to do next' })).toBeVisible()
  await expect(page.getByRole('button', { name: /Technical details/i })).toHaveCount(0)
  await expect(page.getByText(/Mask threshold|Model ID/i)).toHaveCount(0)
  await expect(page.locator('.viewer-dimension-badge')).toHaveCount(0)
  await expect(page.getByText(/2D slice visual check|cannot measure size, grade, or stage/i)).toHaveCount(0)
  await expect(page.getByText(/Highlighted areas are visual aids only and do not confirm a tumor/i)).toHaveCount(0)
  await expect(page.getByTestId('neural-background')).toHaveCount(0)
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
  await page.evaluate(() => window.scrollTo(0, 0))
  const mriShellGeometry = await page.evaluate(() => {
    const sidebar = document.querySelector('.sidebar').getBoundingClientRect()
    const main = document.querySelector('.shell-main').getBoundingClientRect()
    return {
      sidebarRight: sidebar.right,
      mainLeft: main.left,
      sidebarWidth: sidebar.width,
      collapsed: document.querySelector('.app-shell').classList.contains('is-collapsed'),
    }
  })
  expect(Math.abs(mriShellGeometry.sidebarRight - mriShellGeometry.mainLeft), JSON.stringify(mriShellGeometry)).toBeLessThanOrEqual(2)
  await page.screenshot({ path: testInfo.outputPath('mri-viewer.png'), fullPage: true })
  await verifyResultResponsive(page, testInfo, 'mri-viewer')
  await downloadPdf(page, 'brain', testInfo)
  await page.getByRole('link', { name: 'Result summary' }).click()
  await expect(page).toHaveURL(new RegExp(`/results/${brainId}$`))
  await expect(page.getByRole('heading', { name: 'Assessment result', exact: true })).toBeVisible()
  await expect(page.locator('.result-finding-card .result-finding-title')).toBeVisible()
  await expect(page.locator('.result-finding-card .result-finding-title')).toHaveText(
    /^(Tumor Pattern Detected — (?:Glioma|Meningioma|Pituitary Tumor)|No Tumor Pattern Detected|Inconclusive MRI Result|Inconclusive — MRI Checks Disagree)$/,
  )
  await expect(page.locator('.brain-assets-panel')).toBeVisible()
  await expect(page.getByText(/Technical details|What moved the model score|Feature contributions/i)).toHaveCount(0)

  // Browser-only visual regression fixture for classifier/segmentation disagreement.
  // The real inference flow above remains untouched and continues to use the model API.
  const disagreementFixtureId = 'visual-mri-disagreement-fixture'
  await page.route(`**/api/assessments/${disagreementFixtureId}`, (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        assessment: {
          id: disagreementFixtureId,
          module: 'brain',
          status: 'complete',
          created_at: '2026-12-01T12:00:00+00:00',
          result: {
            predicted_class: 'pituitary',
            classification: 'pattern_suggestive',
            model_score: 0.972,
            calibrated: false,
            class_scores: { pituitary: 0.972, glioma: 0.012, meningioma: 0.01, no_tumor: 0.006 },
            reliability: { state: 'disagreement' },
            segmentation: { status: 'empty_mask', mask_pixel_count: 0 },
          },
          segmentation: { status: 'empty_mask', mask_pixel_count: 0 },
          inputs: {},
          assets: [],
        },
      }),
    }),
  )
  await page.goto(`/results/${disagreementFixtureId}`)
  await expect(page.getByRole('heading', { name: 'Inconclusive — MRI Checks Disagree' })).toBeVisible()
  await expect(page.getByText('Classifier Result: Pituitary Tumor')).toBeVisible()
  await expect(page.getByText(/no matching region was highlighted/i)).toBeVisible()
  await expect(page.getByText('0.972')).toHaveCount(0)
  await page.screenshot({ path: testInfo.outputPath('mri-disagreement-ui-fixture.png'), fullPage: true })
  await page.unroute(`**/api/assessments/${disagreementFixtureId}`)

  await page.goto('/history')
  await expect(page.getByText('4 saved')).toBeVisible()
  await expect(page.getByText('Cardiovascular assessment', { exact: true })).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('history.png'), fullPage: true })
  await page.getByRole('combobox', { name: 'Assessment' }).selectOption('diabetes')
  await expect(page.getByText('1 saved')).toBeVisible()
  await expect(page.getByText('Diabetes screening', { exact: true })).toBeVisible()

  await page.goto('/assistant')
  await expect(page.getByTestId('neural-background')).toHaveCount(1)
  await expect(page.getByRole('heading', { name: 'How can I help you today?' })).toBeVisible()
  await expect(page.locator('.assistant-hero .eyebrow')).toHaveCount(0)
  await expect(page.getByText(/Hi phase09/i)).toHaveCount(0)
  await expect(page.getByTestId('ai-doctor-illustration').first()).toBeVisible()
  await expect(page.getByText(/For emergencies, call your local emergency number/i)).toHaveCount(0)
  await expect(page.getByLabel(/Allow saved profile and assessment context/)).toHaveCount(0)
  await expect(page.getByRole('complementary', { name: 'Shared context' })).toHaveCount(0)
  await expect(page.locator('.assistant-chat-top .assistant-status-badge')).toHaveCount(0)
  await expect(page.getByRole('list', { name: 'Assistant steps' })).toHaveCount(0)
  await expect(page.getByText(/Choose a quick topic|Review the answer|Follow-up/)).toHaveCount(0)
  await page.screenshot({ path: testInfo.outputPath('assistant-initial-no-steps.png'), fullPage: true })
  const doctorStageBox = await page.locator('.assistant-hero .assistant-doctor-stage').boundingBox()
  expect(doctorStageBox?.width).toBeGreaterThanOrEqual(176)
  expect(doctorStageBox?.width).toBeLessThanOrEqual(190)
  const readScrollbarTokens = () =>
    page.evaluate(() => {
      const root = getComputedStyle(document.documentElement)
      const webkitScrollbar = getComputedStyle(document.documentElement, '::-webkit-scrollbar')
      return {
        width: webkitScrollbar.width,
        track: root.getPropertyValue('--scrollbar-track').trim(),
        thumb: root.getPropertyValue('--scrollbar-thumb').trim(),
      }
    })
  const lightScrollbar = await readScrollbarTokens()
  expect(lightScrollbar.width).toBe('10px')
  expect(lightScrollbar.track).not.toBe('')
  expect(lightScrollbar.thumb).toBe('#fff')
  const ctxLink = page.getByRole('link', { name: 'Context: On' })
  await expect(ctxLink).toBeVisible()
  await expect(ctxLink).toHaveAttribute('href', '/profile?tab=privacy')
  for (const [message, question] of [
    ['i feel too ill', 'What symptom is bothering you most right now?'],
    ['i have a headache', 'How long have you had this symptom?'],
    ['since yesterday', 'How much is it affecting what you can do today?'],
  ]) {
    const delivered = page.waitForResponse((response) =>
      response.url().endsWith('/api/assistant/chat') && response.request().method() === 'POST')
    await page.getByRole('textbox', { name: 'Your question' }).fill(message)
    await page.getByRole('button', { name: 'Send message' }).click()
    const response = await delivered
    expect(response.status()).toBe(200)
    const answer = await response.json()
    expect(answer.response_type).toBe('clarification_required')
    expect(answer.clarifying_questions).toEqual([question])
    await expect(page.locator('.assistant-response').last()).toContainText(question)
  }
  await page.locator('.assistant-response').last().scrollIntoViewIfNeeded()
  await page.screenshot({ path: testInfo.outputPath('assistant-symptom-follow-up.png'), fullPage: true })
  const urgentRequest = page.waitForResponse((response) =>
    response.url().endsWith('/api/assistant/chat') && response.request().method() === 'POST')
  await page.getByRole('textbox', { name: 'Your question' }).fill('I have no chest pain and cannot breathe')
  await page.getByRole('button', { name: 'Send message' }).click()
  const urgentResponse = await urgentRequest
  expect(urgentResponse.status()).toBe(200)
  expect(await urgentResponse.json()).toMatchObject({
    response_type: 'urgent_guidance', urgency: 'urgent', tools_used: [],
  })
  await expect(page.locator('.assistant-response').last()).toContainText('call your local emergency number')
  await page.screenshot({ path: testInfo.outputPath('assistant-urgent-guidance.png'), fullPage: true })
  await page.getByRole('button', { name: 'New chat', exact: true }).click()

  async function askAssistant(question, expectedId, screenshot) {
    const delivered = page.waitForResponse((response) =>
      response.url().endsWith('/api/assistant/chat') && response.request().method() === 'POST')
    if (question === 'Understand my MRI result') {
      await page.getByRole('button', { name: question, exact: true }).click()
    } else {
      await page.getByRole('textbox', { name: 'Your question' }).fill(question)
      await page.getByRole('button', { name: 'Send message' }).click()
    }
    const response = await delivered
    expect(response.status()).toBe(200)
    const answer = await response.json()
    expect(answer.response_type).toBe('assessment_explanation')
    expect(answer.assessment_reference.id).toBe(expectedId)
    await expect(page.locator('.assistant-response').last()).toContainText(answer.summary)
    if (screenshot) {
      await page.locator('.assistant-response').last().scrollIntoViewIfNeeded()
      await page.screenshot({ path: testInfo.outputPath(screenshot), fullPage: true, animations: 'disabled' })
    }
  }

  await askAssistant('Understand my MRI result', brainId, 'assistant-mri-new-chat.png')
  await page.route('**/api/assistant/chat', (route) => route.abort('failed'), { times: 1 })
  await page.getByRole('textbox', { name: 'Your question' }).fill('Should I be worried?')
  await page.getByRole('button', { name: 'Send message' }).click()
  const retryButton = page.getByRole('button', { name: 'Retry', exact: true })
  await expect(retryButton).toBeVisible()
  const retriedResponse = page.waitForResponse((response) =>
    response.url().endsWith('/api/assistant/chat') && response.request().method() === 'POST')
  await retryButton.click()
  const retried = await retriedResponse
  expect(retried.status()).toBe(200)
  expect(retried.request().postDataJSON()).toMatchObject({
    message: 'Should I be worried?',
    assessment_id: brainId,
    use_patient_context: true,
  })
  expect((await retried.json()).assessment_reference.id).toBe(brainId)
  await expect(page.locator('.chat-user-bubble').filter({ hasText: 'Should I be worried?' })).toHaveCount(1)
  await askAssistant('Why was this MRI result flagged?', brainId, 'assistant-mri-follow-up.png')
  await askAssistant('What does the segmentation result mean?', brainId)
  await askAssistant('What should I discuss with my doctor?', brainId)
  for (const [question, id, screenshot] of [
    ['What was the result of my last brain MRI?', brainId],
    ['Explain my latest heart result', heartId, 'assistant-heart-context.png'],
    ['What did my diabetes screening show?', diabetesId],
    ['Explain my kidney assessment', kidneyId],
  ]) {
    await page.getByRole('button', { name: 'New chat' }).click()
    await expect(ctxLink).toBeVisible()
    await askAssistant(question, id, screenshot)
  }
  await page.getByRole('button', { name: 'New chat' }).click()
  await page.getByRole('button', { name: /What should I discuss with my doctor/ }).click()
  await expect(page.locator('.assistant-hero.is-compact')).toBeVisible()
  await expect(page.locator('.assistant-response').last()).toBeVisible({ timeout: 30_000 })
  await expect(page.locator('.assistant-avatar [data-testid="ai-doctor-illustration"]').last()).toBeVisible()
  await expect(page.locator('.assistant-response').last()).toContainText(/not configured|unavailable/i)
  await expect(page.getByText('What should I discuss with my doctor?')).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('assistant-conversation-no-steps.png'), fullPage: true })



  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await expect(page.locator('.theme-pill-toggle')).toHaveCSS('background-color', 'rgb(29, 31, 51)')
  const darkScrollbar = await readScrollbarTokens()
  expect(darkScrollbar.track).not.toBe(lightScrollbar.track)
  expect(darkScrollbar.thumb).toBe('#fff')
  await page.screenshot({ path: testInfo.outputPath('assistant-dark.png'), fullPage: true })

  await page.goto('/dashboard')
  await expect(page.getByRole('heading', { name: /Your health workspace/ })).toBeVisible()
  await expect(page.locator('.organ-stage')).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('dashboard-dark.png'), fullPage: true })

  await page.getByRole('button', { name: 'Switch to light theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await page.setViewportSize({ width: 390, height: 844 })
  const openNavBtn = page.getByRole('button', { name: 'Open navigation' })
  const sidebar = page.locator('#workspace-sidebar')
  await expect(openNavBtn).toBeVisible()
  if (
    (await openNavBtn.getAttribute('aria-expanded')) === 'true' ||
    (await sidebar.evaluate((el) => el.classList.contains('sidebar-open')))
  ) {
    await page.getByRole('button', { name: 'Close navigation' }).click()
  }
  await expect(openNavBtn).toHaveAttribute('aria-expanded', 'false')
  await expect(sidebar).not.toHaveClass(/sidebar-open/)
  await expect(sidebar).toHaveCSS('visibility', 'hidden')
  await expect
    .poll(async () => {
      const box = await sidebar.boundingBox()
      return box ? box.x + box.width : -1
    })
    .toBeLessThanOrEqual(0)
  await expect(page.getByRole('heading', { name: /Your health workspace/ })).toBeVisible()
  await expect(page.locator('body')).not.toHaveCSS('overflow-x', 'scroll')
  await page.screenshot({ path: testInfo.outputPath('dashboard-mobile.png'), fullPage: true })

  await page.goto('/assistant')
  const mobileComposer = page.getByLabel('Your question')
  await expect(mobileComposer).toBeVisible()
  await expect(page.getByRole('list', { name: 'Assistant steps' })).toHaveCount(0)
  const composerMetrics = await mobileComposer.evaluate((el) => ({
    clientHeight: el.clientHeight,
    scrollHeight: el.scrollHeight,
    overflowX: document.documentElement.scrollWidth > window.innerWidth,
  }))
  expect(composerMetrics.overflowX).toBe(false)
  expect(composerMetrics.clientHeight).toBeGreaterThanOrEqual(54)
  expect(composerMetrics.scrollHeight).toBeLessThanOrEqual(composerMetrics.clientHeight + 2)
  await page.screenshot({ path: testInfo.outputPath('assistant-mobile.png'), fullPage: true })

  await page.goto('/profile?tab=privacy')
  await page.getByLabel('Allow relevant profile context').uncheck()
  await page.getByRole('button', { name: /Save profile/ }).click()
  await expect(page.getByText('Your profile has been updated.')).toBeVisible()
  await page.goto('/assistant')
  await expect(page.getByRole('link', { name: 'Context: Off' })).toBeVisible()
  const denial = page.waitForResponse((response) =>
    response.url().endsWith('/api/assistant/chat') && response.request().method() === 'POST')
  await page.getByRole('textbox', { name: 'Your question' }).fill('Explain my latest MRI result.')
  await page.getByRole('button', { name: 'Send message' }).click()
  const denied = await (await denial).json()
  expect(denied.response_type).toBe('clarification_required')
  expect(denied.assessment_reference).toBeNull()
  expect(denied.tools_used).toEqual([])
  await expect(page.locator('.assistant-response').last()).toContainText('Profile & Settings')
  await page.screenshot({ path: testInfo.outputPath('assistant-context-off.png'), fullPage: true })

  await page.locator('.user-menu-button').click()
  await page.getByRole('menuitem', { name: /Sign out/ }).click()
  await expect(page).toHaveURL(/signin/)
  await page.goto('/dashboard')
  await expect(page).toHaveURL(/signin/)
  await page.getByLabel('Email or username').fill(email)
  await page.locator('input[autocomplete="current-password"]').fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL(/dashboard/)
  await page.goto('/assistant')
  await expect(page.getByRole('link', { name: 'Context: Off' })).toBeVisible()
  expect(pageErrors).toEqual([])

  // Keep IDs referenced in assertions so the workflow explicitly verifies each real record.
  expect([heartId, diabetesId, kidneyId, brainId].every(Boolean)).toBe(true)
})

test('brain MRI upload rejects unsupported colorful PNG via the real 415 API guard', async ({ page }, testInfo) => {
  const pageErrors = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  const stamp = Date.now()

  await page.goto('/signup')
  await page.getByLabel('Username').fill(`phase09-mri-${stamp}`)
  await page.getByLabel('Email address').fill(`phase09-mri-${stamp}@example.test`)
  await page.getByLabel('Password').first().fill(password)
  await page.getByLabel('Confirm password').fill(password)
  await page.getByRole('button', { name: /Create account/ }).click()
  await expect(page).toHaveURL(/onboarding/)
  await page.getByRole('button', { name: /Go to dashboard/ }).click()
  await expect(page.getByRole('heading', { name: /Your health workspace/ })).toBeVisible()

  await page.goto('/assessments/brain')

  const colorfulPngBase64 = await page.evaluate(async () => {
    const canvas = document.createElement('canvas')
    canvas.width = 256
    canvas.height = 256
    const ctx = canvas.getContext('2d')
    const gradient = ctx.createLinearGradient(0, 0, 256, 256)
    gradient.addColorStop(0, '#ef233c')
    gradient.addColorStop(0.5, '#2b9348')
    gradient.addColorStop(1, '#3a86ff')
    ctx.fillStyle = gradient
    ctx.fillRect(0, 0, 256, 256)
    ctx.fillStyle = '#ffbe0b'
    ctx.fillRect(48, 48, 96, 96)
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'))
    const bytes = new Uint8Array(await blob.arrayBuffer())
    let binary = ''
    for (const byte of bytes) binary += String.fromCharCode(byte)
    return btoa(binary)
  })

  await page.locator('input[type="file"]').setInputFiles({
    name: 'colorful-non-mri.png',
    mimeType: 'image/png',
    buffer: Buffer.from(colorfulPngBase64, 'base64'),
  })
  await expect(page.getByAltText('Selected MRI image preview')).toBeVisible()
  await page.getByRole('button', { name: /Analyze image/ }).click()

  await expect(page.getByText('This file does not appear to be a supported 2D brain MRI slice.')).toBeVisible()
  await expect(page).toHaveURL(/\/assessments\/brain$/)
  await expect(page.locator('.analysis-overlay')).toHaveCount(0)
  await page.screenshot({ path: testInfo.outputPath('brain-unsupported-input.png'), fullPage: true })
  expect(pageErrors).toEqual([])
})

test('assistant renders configured state when /api/ready responds HTTP 503 with configured_unverified', async ({
  page,
}, testInfo) => {
  const pageErrors = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  const stamp = Date.now()

  await page.goto('/signup')
  await page.getByLabel('Username').fill(`phase09-ready-${stamp}`)
  await page.getByLabel('Email address').fill(`phase09-ready-${stamp}@example.test`)
  await page.getByLabel('Password').first().fill(password)
  await page.getByLabel('Confirm password').fill(password)
  await page.getByRole('button', { name: /Create account/ }).click()
  await expect(page).toHaveURL(/onboarding/)
  await page.getByRole('button', { name: /Go to dashboard/ }).click()
  await expect(page.getByRole('heading', { name: /Your health workspace/ })).toBeVisible()

  await page.route('**/api/ready', (route) =>
    route.fulfill({
      status: 503,
      contentType: 'application/json',
      body: JSON.stringify({
        status: 'degraded',
        medical_assistant: 'configured_unverified',
        medical_assistant_live_verified: false,
      }),
    }),
  )

  try {
    await page.goto('/assistant')
    await expect(page.getByRole('heading', { name: 'MDDS Medical Assistant' })).toBeVisible()
    await expect(page.getByText('Configured · ready to try')).toHaveCount(0)
    await expect(page.getByText('Not configured')).toHaveCount(0)
    await expect(page.getByText('Status unknown')).toHaveCount(0)
    await page.screenshot({ path: testInfo.outputPath('assistant-configured-503.png'), fullPage: true })

    // Keep actual /api/assistant/chat and API behavior untouched when sending a question.
    await page.getByRole('button', { name: /What should I discuss with my doctor/ }).click()
    await expect(page.locator('.assistant-response').last()).toBeVisible({ timeout: 30_000 })
    await expect(page.locator('.assistant-response').last()).toContainText(/not configured|unavailable/i)
    await expect(page.getByRole('button', { name: 'Retry' })).toBeVisible()
  } finally {
    await page.unroute('**/api/ready')
  }

  expect(pageErrors).toEqual([])
})
