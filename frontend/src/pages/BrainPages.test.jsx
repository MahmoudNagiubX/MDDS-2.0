import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { ThemeProvider } from '../context/ThemeContext'
import BrainPages from './BrainPages'
import * as clientModule from '../api/client'

const mockBrainSchema = {
  field: 'mri_image',
  input_type: 'multipart file',
  required: true,
  accepted_formats: ['PNG', 'JPEG', 'BMP'],
  maximum_bytes: 7 * 1024 * 1024,
  minimum_dimensions: [32, 32],
  maximum_pixels: 25_000_000,
  class_mapping: { 0: 'glioma', 1: 'meningioma', 2: 'no_tumor', 3: 'pituitary' },
  preprocessing: {
    classifier: { width: 260, height: 260 },
    segmentation: { width: 256, height: 256, threshold: 0.3 },
  },
}

function stubMedia({ reducedMotion = false } = {}) {
  vi.stubGlobal(
    'matchMedia',
    vi.fn((query) => ({
      matches: query === '(prefers-reduced-motion: reduce)' && reducedMotion,
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
    })),
  )
}

function BrainAssistantProbe() {
  const location = useLocation()
  return (
    <div
      data-testid="brain-assistant-probe"
      data-search={location.search}
      data-state={JSON.stringify(location.state || null)}
    >
      Assistant route
    </div>
  )
}

function renderBrainRoute(route) {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/assessments/brain" element={<BrainPages />} />
          <Route path="/assessments/brain/:assessmentId/viewer" element={<BrainPages viewer />} />
          <Route path="/results/:assessmentId" element={<div>Result summary route</div>} />
          <Route path="/history" element={<div>History route</div>} />
          <Route path="/assistant" element={<BrainAssistantProbe />} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  )
}

function makeBrainAssessment(overrides = {}) {
  return {
    id: 'brain-101',
    module: 'brain',
    status: 'complete',
    created_at: '2026-11-29T16:30:00+00:00',
    model: { id: 'brain_efficientnet_b2', architecture: 'EfficientNet-B2', version: 'phase05-run' },
    result: {
      predicted_class: 'glioma',
      classification: 'pattern_suggestive',
      model_score: 0.942,
      class_scores: { glioma: 0.942, meningioma: 0.031, pituitary: 0.018, no_tumor: 0.009 },
      calibrated: false,
      image: { width: 512, height: 512, format: 'PNG' },
      segmentation: {
        status: 'available',
        threshold: 0.3,
        mask_dimensions: { width: 512, height: 512 },
        mask_pixel_count: 8120,
        image_pixel_fraction: 0.031,
        model: { id: 'brain_unet_resnet34', version: 'phase06-run' },
      },
    },
    explanation: {
      status: 'available',
      kind: 'Grad-CAM',
      assets: ['gradcam', 'gradcam_overlay'],
    },
    assets: [
      { asset_type: 'original', url: '/api/assessments/brain-101/assets/original', width: 512, height: 512 },
      { asset_type: 'segmentation_overlay', url: '/api/assessments/brain-101/assets/segmentation_overlay', width: 512, height: 512 },
      { asset_type: 'mask', url: '/api/assessments/brain-101/assets/mask', width: 512, height: 512 },
      { asset_type: 'gradcam_overlay', url: '/api/assessments/brain-101/assets/gradcam_overlay', width: 512, height: 512 },
      { asset_type: 'gradcam', url: '/api/assessments/brain-101/assets/gradcam', width: 512, height: 512 },
    ],
    limitations: ['Intended for BRISC-style 2D MRI slices only.'],
    ...overrides,
  }
}

describe('BrainPages (Milestone 4)', () => {
  let createUrlSpy
  let revokeUrlSpy

  beforeEach(() => {
    localStorage.clear()
    stubMedia()
    let seq = 0
    createUrlSpy = vi.spyOn(URL, 'createObjectURL').mockImplementation(() => `blob:mri-${++seq}`)
    revokeUrlSpy = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('renders tonal banner, concise supported input, enforces domain-specific errors, and submits real upload', async () => {
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/assessment-schemas') return Promise.resolve({ schemas: { brain: mockBrainSchema } })
      if (path === '/assessments/brain-new-1') return Promise.resolve({ assessment: makeBrainAssessment({ id: 'brain-new-1' }) })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    vi.spyOn(clientModule.api, 'getAssetUrl').mockImplementation((url) =>
      Promise.resolve(`blob:uploaded-${url.split('/').at(-1)}`),
    )
    const uploadSpy = vi
      .spyOn(clientModule.api, 'uploadBrain')
      .mockRejectedValueOnce(new Error('This file does not appear to be a supported 2D brain MRI slice.'))
      .mockResolvedValueOnce({ assessment: { id: 'brain-new-1' } })

    const { container } = renderBrainRoute('/assessments/brain')

    await screen.findByRole('heading', { name: 'Brain MRI analysis' })
    const banner = container.querySelector('.assessment-banner')
    expect(banner).toBeInTheDocument()
    expect(container.querySelector('.assessment-banner-svg')).toBeInTheDocument()
    const atmosphere = within(banner).getByTestId('heartbeat-atmosphere')
    expect(atmosphere).toHaveAttribute('aria-hidden', 'true')
    expect(atmosphere).toHaveClass('is-banner')
    expect(atmosphere).not.toHaveClass('is-reduced')
    expect(within(banner).queryByTestId('neural-atmosphere')).toBeNull()
    expect(within(banner).queryByTestId('neural-background')).toBeNull()
    expect(banner.querySelector('.banner-pulse-ring')).toBeInTheDocument()

    expect(screen.getByText('Upload one supported 2D brain MRI slice to view model scores and available overlays.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Supported input' })).toBeInTheDocument()
    const supportedAside = screen.getByRole('complementary', { name: 'Supported input guidance' })
    expect(within(supportedAside).getByText(/2D brain MRI slices only/i)).toBeInTheDocument()
    expect(within(supportedAside).getByText(/Remove identifying names or hospital marks before upload/i)).toBeInTheDocument()
    expect(within(supportedAside).queryByText(/32 × 32/i)).toBeNull()
    expect(within(supportedAside).queryByText(/7 MB/i)).toBeNull()
    expect(screen.queryByText(/Unsuitable images can still score/i)).toBeNull()
    expect(screen.queryByRole('button', { name: /demo scan/i })).toBeNull()
    expect(screen.queryByText(/Input preprocessing/i)).toBeNull()

    const fileInput = container.querySelector('input[type="file"]')

    // Domain-specific DICOM error
    fireEvent.change(fileInput, {
      target: { files: [new File(['dicom'], 'slice01.dcm', { type: 'application/dicom' })] },
    })
    expect(await screen.findByText(/appears to be DICOM, which isn’t supported/i)).toBeInTheDocument()

    // Domain-specific 3D NIfTI error
    fireEvent.change(fileInput, {
      target: { files: [new File(['nifti'], 'brain_volume.nii.gz', { type: 'application/gzip' })] },
    })
    expect(await screen.findByText(/3D neuroimaging volume/i)).toBeInTheDocument()

    // Valid MIME type with unusual filename extension is still accepted client-side
    const unusualNamePng = new File(['png-bytes'], 'slice.dcm', { type: 'image/png' })
    fireEvent.change(fileInput, { target: { files: [unusualNamePng] } })
    expect(await screen.findByAltText('Selected MRI image preview')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Remove selected image/i }))

    // Oversized image > 7 MB
    const bigFile = new File(['x'], 'large-mri.png', { type: 'image/png' })
    Object.defineProperty(bigFile, 'size', { value: 8 * 1024 * 1024 })
    fireEvent.change(fileInput, { target: { files: [bigFile] } })
    expect(await screen.findByText(/exceeding the 7 MB upload limit/i)).toBeInTheDocument()

    // Valid file shows preview, checks minimum dimensions, and allows replacing
    const tinyPng = new File(['png-bytes'], 'tiny.png', { type: 'image/png' })
    fireEvent.change(fileInput, { target: { files: [tinyPng] } })
    const previewImg = await screen.findByAltText('Selected MRI image preview')
    Object.defineProperty(previewImg, 'naturalWidth', { value: 16, configurable: true })
    Object.defineProperty(previewImg, 'naturalHeight', { value: 16, configurable: true })
    fireEvent.load(previewImg)
    expect(await screen.findByText(/below the 32 × 32 px minimum/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Analyze image/i })).toBeDisabled()

    // Corrupt decode error
    fireEvent.error(previewImg)
    expect(await screen.findByText(/couldn’t decode this image/i)).toBeInTheDocument()

    // Remove and upload valid 512x512 MRI slice
    fireEvent.click(screen.getByRole('button', { name: /Remove selected image/i }))
    expect(screen.queryByAltText('Selected MRI image preview')).toBeNull()

    const validPng = new File(['valid-png'], 'brisc-glioma.png', { type: 'image/png' })
    fireEvent.change(fileInput, { target: { files: [validPng] } })
    const validPreview = await screen.findByAltText('Selected MRI image preview')
    Object.defineProperty(validPreview, 'naturalWidth', { value: 512, configurable: true })
    Object.defineProperty(validPreview, 'naturalHeight', { value: 512, configurable: true })
    fireEvent.load(validPreview)
    expect(await screen.findByText(/512 × 512 px/)).toBeInTheDocument()

    // First submit displays backend 415 guard message and preserves file selection
    const submitBtn = screen.getByRole('button', { name: /Analyze image/i })
    expect(submitBtn).not.toBeDisabled()
    fireEvent.click(submitBtn)
    expect(await screen.findByText('This file does not appear to be a supported 2D brain MRI slice.')).toBeInTheDocument()
    expect(screen.getByAltText('Selected MRI image preview')).toBeInTheDocument()

    // Second submit succeeds and routes to viewer
    fireEvent.click(submitBtn)
    await waitFor(() => expect(uploadSpy).toHaveBeenLastCalledWith(validPng))
    await screen.findByRole('heading', { name: 'Interactive MRI viewer' })
    expect(createUrlSpy).toHaveBeenCalled()
  })

  it('renders distinct Original/Segmentation/Grad-CAM tabs, zoom/pan/reset/download, patient-friendly summary without raw scores, and revokes private object URLs', async () => {
    const assessment = makeBrainAssessment()
    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ assessment })
    vi.spyOn(clientModule.api, 'getAssetUrl').mockImplementation((url) =>
      Promise.resolve(`blob:private-${url.split('/').at(-1)}`),
    )
    const reportSpy = vi.spyOn(clientModule.api, 'downloadReport').mockResolvedValue(new Blob(['%PDF-1.4']))
    const saveBlobSpy = vi.spyOn(clientModule, 'saveBlob').mockImplementation(() => {})

    const { container, unmount } = renderBrainRoute('/assessments/brain/brain-101/viewer')

    await screen.findByRole('heading', { name: 'Interactive MRI viewer' })
    expect(screen.queryByTestId('heartbeat-atmosphere')).toBeNull()
    expect(screen.queryByTestId('neural-atmosphere')).toBeNull()
    expect(screen.queryByTestId('neural-background')).toBeNull()
    const findingHeading = screen.getByRole('heading', { name: /Tumor Pattern Detected/ })
    expect(findingHeading).toBeInTheDocument()
    expect(screen.getByText('Glioma')).toBeInTheDocument()
    expect(screen.getByText(/MRI checks flagged a possible Glioma finding/i)).toBeInTheDocument()
    expect(screen.queryByText('0.942')).toBeNull()
    expect(screen.queryByText(/not a clinical probability/i)).toBeNull()
    expect(screen.queryByRole('button', { name: /Technical details/i })).toBeNull()
    expect(screen.queryByText('0.031')).toBeNull()
    expect(screen.queryByText('0.018')).toBeNull()
    expect(screen.queryByText('0.009')).toBeNull()
    expect(screen.queryByText('0.30')).toBeNull()
    expect(screen.queryByText(/3\.1%/)).toBeNull()
    expect(screen.queryByText('8120')).toBeNull()
    expect(screen.queryByText('brain_efficientnet_b2')).toBeNull()
    expect(screen.queryByText('phase05-run')).toBeNull()
    expect(screen.queryByText(/Mask threshold/i)).toBeNull()
    expect(screen.queryByText(/Model ID/i)).toBeNull()
    expect(screen.queryByText(/512 × 512 px/)).toBeNull()
    expect(screen.getByText(/Segmentation and Mask show model-highlighted areas/i)).toBeInTheDocument()
    expect(screen.getByText(/do not outline a lesion/i)).toBeInTheDocument()
    expect(screen.getByText('Have the full MRI reviewed by a radiologist.')).toBeInTheDocument()
    expect(screen.queryByText(/Not a clinical diagnosis/i)).toBeNull()
    expect(screen.getAllByRole('link', { name: 'Result summary' })).toHaveLength(1)
    expect(screen.queryByRole('button', { name: /Download active view/i })).toBeNull()

    // Condensed visible toolbar labels preserve full accessible tab names
    expect(screen.getByRole('tab', { name: 'Segmentation overlay' })).toHaveTextContent('Segmentation')
    expect(screen.getByRole('tab', { name: 'Binary mask' })).toHaveTextContent('Mask')
    expect(screen.getByRole('tab', { name: 'Grad-CAM overlay' })).toHaveTextContent('Grad-CAM')
    expect(screen.getByRole('tab', { name: 'Grad-CAM heatmap' })).toHaveTextContent('Heatmap')

    // Original view shows single image and no opacity slider
    const originalImg = container.querySelector('.viewer-image')
    expect(originalImg).toHaveAttribute('src', 'blob:private-original')
    expect(screen.queryByRole('slider', { name: 'Overlay opacity' })).toBeNull()

    // Distinct Segmentation overlay with opacity control affecting overlay only
    const segTab = screen.getByRole('tab', { name: 'Segmentation overlay' })
    fireEvent.click(segTab)
    expect(segTab).toHaveAttribute('aria-selected', 'true')
    const baseImg = container.querySelector('.viewer-image-base')
    const overlayImg = container.querySelector('.viewer-image-overlay')
    expect(baseImg).toHaveAttribute('src', 'blob:private-original')
    expect(overlayImg).toHaveAttribute('src', 'blob:private-segmentation_overlay')
    const opacitySlider = screen.getByRole('slider', { name: 'Overlay opacity' })
    fireEvent.change(opacitySlider, { target: { value: '62' } })
    expect(overlayImg.style.opacity).toBe('0.62')
    expect(baseImg.style.opacity).toBe('')

    // Distinct Binary mask
    fireEvent.click(screen.getByRole('tab', { name: 'Binary mask' }))
    expect(container.querySelector('.viewer-image')).toHaveAttribute('src', 'blob:private-mask')
    expect(screen.queryByRole('slider', { name: 'Overlay opacity' })).toBeNull()

    // Distinct Grad-CAM overlay without decorative color scale
    fireEvent.click(screen.getByRole('tab', { name: 'Grad-CAM overlay' }))
    expect(container.querySelector('.viewer-image-overlay')).toHaveAttribute('src', 'blob:private-gradcam_overlay')
    expect(container.querySelector('.cam-bar')).toBeNull()
    expect(screen.getByText(/Image focus \(Grad-CAM visual aid\)/i)).toBeInTheDocument()
    fireEvent.change(screen.getByRole('slider', { name: 'Overlay opacity' }), { target: { value: '48' } })
    expect(container.querySelector('.viewer-image-overlay').style.opacity).toBe('0.48')

    // Distinct Grad-CAM heatmap without decorative color scale
    fireEvent.click(screen.getByRole('tab', { name: 'Grad-CAM heatmap' }))
    expect(container.querySelector('.viewer-image')).toHaveAttribute('src', 'blob:private-gradcam')
    expect(container.querySelector('.cam-bar')).toBeNull()

    // Zoom, keyboard shortcuts, and reset
    fireEvent.click(screen.getByRole('button', { name: 'Zoom in' }))
    expect(screen.getByText('125%')).toBeInTheDocument()
    const stage = container.querySelector('.viewer-stage')
    expect(stage.style.transform).toContain('scale(1.25)')

    const canvas = container.querySelector('.viewer-canvas')
    fireEvent.keyDown(canvas, { key: '1' })
    expect(screen.getByRole('tab', { name: 'Original' })).toHaveAttribute('aria-selected', 'true')
    fireEvent.keyDown(canvas, { key: '+' })
    expect(screen.getByText('150%')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reset view' }))
    expect(screen.getByText('100%')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Full screen' })).toBeInTheDocument()

    // PDF report download
    fireEvent.click(screen.getByRole('button', { name: 'Download PDF' }))
    await waitFor(() => expect(reportSpy).toHaveBeenCalledWith('brain-101'))
    expect(saveBlobSpy).toHaveBeenCalledWith(expect.any(Blob), 'mdds-brain-brain-101.pdf')

    // Assistant navigation link carries assessment ID only in Router memory state
    const askAssistant = screen.getByRole('link', { name: /Ask the assistant/i })
    expect(askAssistant).toHaveAttribute('href', '/assistant')
    fireEvent.click(askAssistant)
    const assistantProbe = await screen.findByTestId('brain-assistant-probe')
    expect(assistantProbe).toHaveAttribute('data-search', '')
    expect(JSON.parse(assistantProbe.getAttribute('data-state'))).toEqual({ assessmentId: 'brain-101' })
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)

    // Object URLs are revoked on unmount
    unmount()
    expect(revokeUrlSpy).toHaveBeenCalledWith('blob:private-original')
    expect(revokeUrlSpy).toHaveBeenCalledWith('blob:private-segmentation_overlay')
    expect(revokeUrlSpy).toHaveBeenCalledWith('blob:private-mask')
    expect(revokeUrlSpy).toHaveBeenCalledWith('blob:private-gradcam_overlay')
    expect(revokeUrlSpy).toHaveBeenCalledWith('blob:private-gradcam')
  })

  it('handles no_tumor disagreement, empty mask, unavailable, dimension mismatch, and server patient_interpretation restricted states', async () => {
    const disagreeAssessment = makeBrainAssessment({
      id: 'brain-disagree',
      status: 'partial',
      result: {
        predicted_class: 'no_tumor',
        classification: 'no_tumor_pattern_predicted',
        model_score: 0.512,
        class_scores: { no_tumor: 0.512, glioma: 0.402, meningioma: 0.051, pituitary: 0.035 },
        calibrated: false,
        image: { width: 512, height: 512, format: 'PNG' },
        segmentation: {
          status: 'available',
          threshold: 0.3,
          mask_dimensions: { width: 512, height: 512 },
          mask_pixel_count: 420,
          image_pixel_fraction: 0.016,
        },
      },
      explanation: { status: 'unavailable', kind: 'Grad-CAM' },
      assets: [
        { asset_type: 'original', url: '/api/assessments/brain-disagree/assets/original', width: 512, height: 512 },
        { asset_type: 'segmentation_overlay', url: '/api/assessments/brain-disagree/assets/segmentation_overlay', width: 512, height: 512 },
      ],
    })

    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ assessment: disagreeAssessment })
    vi.spyOn(clientModule.api, 'getAssetUrl').mockImplementation((url) =>
      Promise.resolve(`blob:disagree-${url.split('/').at(-1)}`),
    )

    const { unmount } = renderBrainRoute('/assessments/brain/brain-disagree/viewer')

    await screen.findByRole('heading', { name: /Inconclusive(?: MRI Result| — MRI Checks Disagree)/ })
    expect(screen.queryByText('0.512')).toBeNull()
    expect(screen.queryByText('0.402')).toBeNull()
    expect(screen.queryByText('Model score')).toBeNull()
    expect(screen.queryByText('No tumor pattern')).toBeNull()
    expect(screen.getByText('Overlay views hidden')).toBeInTheDocument()
    expect(screen.getByText('Grad-CAM unavailable')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Segmentation overlay' })).toBeDisabled()
    expect(screen.getByRole('tab', { name: 'Grad-CAM overlay' })).toBeDisabled()

    unmount()

    // Empty mask on tumor prediction states explicitly without implying disease exclusion
    const emptyMaskAssessment = makeBrainAssessment({
      id: 'brain-empty-mask',
      result: {
        predicted_class: 'pituitary',
        classification: 'pattern_suggestive',
        model_score: 0.78,
        class_scores: { pituitary: 0.78, glioma: 0.12, meningioma: 0.06, no_tumor: 0.04 },
        calibrated: false,
        image: { width: 512, height: 512, format: 'PNG' },
        segmentation: {
          status: 'available',
          threshold: 0.3,
          mask_dimensions: { width: 512, height: 512 },
          mask_pixel_count: 0,
          image_pixel_fraction: 0,
        },
      },
    })

    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ assessment: emptyMaskAssessment })
    const { unmount: unmountEmpty } = renderBrainRoute('/assessments/brain/brain-empty-mask/viewer')

    await screen.findByRole('heading', { name: /Inconclusive(?: MRI Result| — MRI Checks Disagree)/ })
    expect(screen.getByText('Inconclusive')).toBeInTheDocument()
    expect(screen.getByText('Pituitary Tumor')).toBeInTheDocument()
    expect(screen.getByText(/no matching region was highlighted/i)).toBeInTheDocument()
    expect(screen.queryByText('0.780')).toBeNull()
    expect(screen.queryByText('Model score')).toBeNull()

    unmountEmpty()

    // A stored asset alone cannot establish that an available mask is non-empty.
    const incompleteMaskAssessment = makeBrainAssessment({
      id: 'brain-incomplete-mask',
      result: {
        predicted_class: 'pituitary',
        classification: 'pattern_suggestive',
        model_score: 0.972,
        class_scores: { pituitary: 0.972, glioma: 0.012, meningioma: 0.01, no_tumor: 0.006 },
        segmentation: { status: 'available', threshold: 0.3 },
      },
    })
    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ assessment: incompleteMaskAssessment })
    renderBrainRoute('/assessments/brain/brain-incomplete-mask/viewer')
    await screen.findByRole('heading', { name: /Inconclusive(?: MRI Result| — MRI Checks Disagree)/ })
    expect(screen.getByText('Pituitary Tumor')).toBeInTheDocument()
    expect(screen.getByText(/saved region details are incomplete/i)).toBeInTheDocument()
    expect(screen.queryByText('0.972')).toBeNull()
    cleanup()

    // Server patient_interpretation with poor_quality suppresses confident predicted tumor class
    // and never asserts a conflicting "no tumor pattern" callout even when raw predicted_class is no_tumor
    const poorQualityAssessment = makeBrainAssessment({
      id: 'brain-poor-quality',
      result: {
        predicted_class: 'no_tumor',
        classification: 'no_tumor_pattern_predicted',
        model_score: 0.89,
        class_scores: { no_tumor: 0.89, glioma: 0.06, meningioma: 0.03, pituitary: 0.02 },
        segmentation: { status: 'not_run_no_tumor_class' },
      },
      patient_interpretation: {
        state: 'poor_quality',
        main_finding: 'Uploaded image quality is not suitable for reliable review',
        what_it_means: 'Low clarity or cropping prevented a reliable automated summary.',
        what_to_do_next: ['Upload a clear 2D brain MRI slice or ask your imaging center for the original scan.'],
        important_note: 'Image quality issues can cause unreliable automated readings.',
      },
    })

    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ assessment: poorQualityAssessment })
    const { unmount: unmountPoor } = renderBrainRoute('/assessments/brain/brain-poor-quality/viewer')

    await screen.findByRole('heading', { name: /Inconclusive(?: MRI Result| — MRI Checks Disagree)/ })
    expect(screen.getByText('Inconclusive')).toBeInTheDocument()
    expect(screen.queryByText(/no tumor pattern/i)).toBeNull()
    expect(screen.queryByText(/glioma/i)).toBeNull()
    expect(screen.queryByText('0.890')).toBeNull()
    expect(screen.queryByText('Model score')).toBeNull()
    expect(screen.getByText(/image quality is too limited for a reliable review/i)).toBeInTheDocument()

    unmountPoor()

    // Unavailable segmentation + dimension-mismatched Grad-CAM
    const mismatchAssessment = makeBrainAssessment({
      id: 'brain-mismatch',
      status: 'partial',
      result: {
        predicted_class: 'meningioma',
        classification: 'pattern_suggestive',
        model_score: 0.81,
        class_scores: { meningioma: 0.81, glioma: 0.11, pituitary: 0.05, no_tumor: 0.03 },
        calibrated: false,
        image: { width: 512, height: 512, format: 'PNG' },
        segmentation: { status: 'unavailable', threshold: 0.3 },
      },
      assets: [
        { asset_type: 'original', url: '/api/assessments/brain-mismatch/assets/original', width: 512, height: 512 },
        { asset_type: 'gradcam_overlay', url: '/api/assessments/brain-mismatch/assets/gradcam_overlay', width: 256, height: 256 },
      ],
    })

    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ assessment: mismatchAssessment })
    renderBrainRoute('/assessments/brain/brain-mismatch/viewer')

    await screen.findByRole('heading', { name: /Inconclusive(?: MRI Result| — MRI Checks Disagree)/ })
    expect(screen.getByText('Inconclusive')).toBeInTheDocument()
    expect(screen.getByText('Meningioma')).toBeInTheDocument()
    expect(screen.queryByText('0.810')).toBeNull()
    expect(screen.queryByText('Model score')).toBeNull()
    expect(screen.getByText('Segmentation unavailable')).toBeInTheDocument()
    expect(screen.getByText(/no segmentation overlay is available/i)).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Grad-CAM overlay' })).toBeDisabled()

    // Below selective acceptance threshold omits model score even with canonical interpretation
    cleanup()
    const belowThresholdAssessment = makeBrainAssessment({
      id: 'brain-below-threshold',
      result: {
        predicted_class: 'no_tumor',
        classification: 'abstain_uncertain',
        model_score: 0.95,
        class_scores: { no_tumor: 0.95, glioma: 0.03, meningioma: 0.01, pituitary: 0.01 },
        calibrated: true,
        reliability: {
          state: 'uncertain',
          reason: 'below_validated_selective_threshold',
          acceptance_threshold: 0.993997,
        },
        segmentation: { status: 'not_run_no_tumor_class' },
      },
      patient_interpretation: {
        state: 'uncertain',
        main_finding: 'This MRI image could not be interpreted reliably.',
        what_it_means: 'The image result is too uncertain to summarize as a finding.',
        what_to_do_next: ['Have the MRI reviewed by a radiologist.'],
        important_note: 'This image check is not a diagnosis.',
      },
      assets: [{ asset_type: 'original', url: '/api/assessments/brain-below-threshold/assets/original', width: 512, height: 512 }],
    })
    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ assessment: belowThresholdAssessment })
    renderBrainRoute('/assessments/brain/brain-below-threshold/viewer')
    await screen.findByRole('heading', { name: /Inconclusive(?: MRI Result| — MRI Checks Disagree)/ })
    expect(screen.queryByText('0.950')).toBeNull()
    expect(screen.queryByText('Model score')).toBeNull()
  })

  it('honors prefers-reduced-motion on the Brain MRI upload header atmosphere', async () => {
    stubMedia({ reducedMotion: true })
    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ schemas: { brain: mockBrainSchema } })

    const { container } = renderBrainRoute('/assessments/brain')

    await screen.findByRole('heading', { name: 'Brain MRI analysis' })
    expect(screen.getByTestId('heartbeat-atmosphere')).toHaveClass('is-reduced')
    expect(screen.queryByTestId('neural-atmosphere')).toBeNull()
    expect(container.querySelector('.assessment-banner-art')).toHaveClass('is-reduced')
  })
})
