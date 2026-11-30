import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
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

function renderBrainRoute(route) {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/assessments/brain" element={<BrainPages />} />
          <Route path="/assessments/brain/:assessmentId/viewer" element={<BrainPages viewer />} />
          <Route path="/results/:assessmentId" element={<div>Result summary route</div>} />
          <Route path="/history" element={<div>History route</div>} />
          <Route path="/assistant" element={<div>Assistant route</div>} />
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
    const neural = within(banner).getByTestId('neural-atmosphere')
    expect(neural).toHaveAttribute('aria-hidden', 'true')
    expect(neural).toHaveClass('is-brain')
    expect(neural).not.toHaveClass('is-reduced')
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

  it('renders distinct Original/Segmentation/Grad-CAM tabs, zoom/pan/reset/download, real scores, and revokes private object URLs', async () => {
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
    expect(screen.getByRole('heading', { name: 'Glioma pattern' })).toBeInTheDocument()
    expect(screen.getByText('0.942')).toBeInTheDocument()
    expect(screen.getByText(/3\.1% of image pixels/)).toBeInTheDocument()
    expect(screen.getByText('Review the original scan and report with a qualified clinician.')).toBeInTheDocument()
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
    expect(screen.getByText(/Grad-CAM classifier attention \(not segmentation\)/i)).toBeInTheDocument()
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

    // PDF report download
    fireEvent.click(screen.getByRole('button', { name: 'Download PDF' }))
    await waitFor(() => expect(reportSpy).toHaveBeenCalledWith('brain-101'))
    expect(saveBlobSpy).toHaveBeenCalledWith(expect.any(Blob), 'mdds-brain-brain-101.pdf')

    // Object URLs are revoked on unmount
    unmount()
    expect(revokeUrlSpy).toHaveBeenCalledWith('blob:private-original')
    expect(revokeUrlSpy).toHaveBeenCalledWith('blob:private-segmentation_overlay')
    expect(revokeUrlSpy).toHaveBeenCalledWith('blob:private-mask')
    expect(revokeUrlSpy).toHaveBeenCalledWith('blob:private-gradcam_overlay')
    expect(revokeUrlSpy).toHaveBeenCalledWith('blob:private-gradcam')
  })

  it('handles no_tumor policy, empty mask, segmentation unavailable, and dimension mismatch states without UI margin cutoffs', async () => {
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

    await screen.findByRole('heading', { name: 'No tumor pattern' })
    expect(screen.getByText('0.512')).toBeInTheDocument()
    expect(screen.getByText('0.402')).toBeInTheDocument()
    expect(screen.queryByText('Uncertain classification')).toBeNull()
    expect(screen.queryByText(/Lower margin/i)).toBeNull()
    expect(screen.getByText('Segmentation hidden by policy')).toBeInTheDocument()
    expect(screen.getByText('Grad-CAM unavailable')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Segmentation overlay' })).toBeDisabled()
    expect(screen.getByRole('tab', { name: 'Grad-CAM overlay' })).toBeDisabled()

    unmount()

    // Empty mask on tumor prediction states explicitly without inferring clinical uncertainty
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

    await screen.findByRole('heading', { name: 'Pituitary pattern' })
    expect(screen.getByText(/The segmentation mask is empty/i)).toBeInTheDocument()
    expect(screen.queryByText(/Outputs disagree/i)).toBeNull()
    expect(screen.queryByText(/Uncertain classification/i)).toBeNull()

    unmountEmpty()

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

    await screen.findByRole('heading', { name: 'Meningioma pattern' })
    expect(screen.getByText('Segmentation unavailable')).toBeInTheDocument()
    expect(screen.getByText(/overlay dimensions did not match the original scan/i)).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Grad-CAM overlay' })).toBeDisabled()
  })

  it('honors prefers-reduced-motion on the Brain MRI upload header atmosphere', async () => {
    stubMedia({ reducedMotion: true })
    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ schemas: { brain: mockBrainSchema } })

    const { container } = renderBrainRoute('/assessments/brain')

    await screen.findByRole('heading', { name: 'Brain MRI analysis' })
    expect(screen.getByTestId('heartbeat-atmosphere')).toHaveClass('is-reduced')
    expect(screen.getByTestId('neural-atmosphere')).toHaveClass('is-reduced')
    expect(container.querySelector('.assessment-banner-art')).toHaveClass('is-reduced')
  })
})
