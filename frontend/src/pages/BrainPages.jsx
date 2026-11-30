import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Brain,
  Check,
  CircleHelp,
  Download,
  Expand,
  FileImage,
  Flame,
  Layers,
  MessageSquareText,
  Minimize2,
  Minus,
  Move,
  Plus,
  RefreshCw,
  RotateCcw,
  ScanLine,
  ShieldCheck,
  Trash2,
  Upload,
} from 'lucide-react'
import { api, saveBlob } from '../api/client'
import { Button, Card, EmptyState, IconButton, InlineError, LoadingState, MotionPage, Notice, StatusBadge } from '../components/common'
import { BannerOrganMotion, HeartbeatAtmosphere, useHeartbeatMotionState } from '../components/HeartbeatVisual'
import { BrainIllustration } from '../components/organs'

const DEFAULT_MAX_BYTES = 7 * 1024 * 1024
const DEFAULT_MIN_DIM = [32, 32]
const DEFAULT_MAX_PIXELS = 25_000_000
const SUPPORTED_MIME_TYPES = new Set(['image/png', 'image/jpeg', 'image/bmp'])
const SUPPORTED_EXT_RE = /\.(png|jpe?g|bmp)$/i
const DICOM_RE = /\.(dcm|dicom)$/i
const VOLUME_RE = /\.(nii(\.gz)?|nrrd|mha|mhd)$/i

const VIEW_TABS = [
  { key: 'original', label: 'Original', accessibleLabel: 'Original', icon: ScanLine, shortcut: '1' },
  {
    key: 'segmentation_overlay',
    label: 'Segmentation',
    accessibleLabel: 'Segmentation overlay',
    icon: Layers,
    shortcut: '2',
  },
  { key: 'mask', label: 'Mask', accessibleLabel: 'Binary mask', icon: Layers, shortcut: '3' },
  { key: 'gradcam_overlay', label: 'Grad-CAM', accessibleLabel: 'Grad-CAM overlay', icon: Flame, shortcut: '4' },
  { key: 'gradcam', label: 'Heatmap', accessibleLabel: 'Grad-CAM heatmap', icon: Flame, shortcut: '5' },
]

const CLASS_INFO = {
  glioma: { label: 'Glioma', heading: 'Glioma pattern' },
  meningioma: { label: 'Meningioma', heading: 'Meningioma pattern' },
  pituitary: { label: 'Pituitary tumor', heading: 'Pituitary pattern' },
  no_tumor: { label: 'No tumor', heading: 'No tumor pattern' },
}

const ZOOM_MIN = 1
const ZOOM_MAX = 4
const ZOOM_STEP = 0.25

function formatFileSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return ''
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function formatDateTime(iso) {
  if (!iso) return ''
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) return String(iso)
  return parsed.toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatImageType(file) {
  if (file.type?.startsWith('image/')) {
    return file.type.replace('image/', '').toUpperCase()
  }
  const match = file.name.match(/\.([a-z0-9]+)$/i)
  return match ? match[1].toUpperCase() : 'IMAGE'
}

function validateSelectedFile(selected, schema) {
  const maxBytes = schema?.maximum_bytes || DEFAULT_MAX_BYTES
  const maxMb = Math.round((maxBytes / (1024 * 1024)) * 10) / 10
  const name = selected.name || ''

  if (selected.size === 0) {
    return 'The selected file is empty. Choose a valid PNG, JPEG, or BMP 2D MRI slice.'
  }
  if (selected.size > maxBytes) {
    return `This image is ${formatFileSize(selected.size)}, exceeding the ${maxMb} MB upload limit for a 2D MRI slice.`
  }
  const isSupportedImage = SUPPORTED_MIME_TYPES.has(selected.type) || SUPPORTED_EXT_RE.test(name)
  if (!isSupportedImage) {
    if (DICOM_RE.test(name) || selected.type === 'application/dicom') {
      return `“${name || 'This file'}” appears to be DICOM, which isn’t supported. Export one 2D slice as PNG, JPEG, or BMP.`
    }
    if (VOLUME_RE.test(name)) {
      return `“${name || 'This file'}” appears to be a 3D neuroimaging volume. Upload a single 2D PNG, JPEG, or BMP slice.`
    }
    return `“${name || 'This file'}” isn’t a supported PNG, JPEG, or BMP image. DICOM, CT, X-ray, and multi-slice volumes aren’t supported.`
  }
  return ''
}

function formatClassificationHeading(predictedClass) {
  if (!predictedClass) return 'Model classification'
  return CLASS_INFO[predictedClass]?.heading || `${predictedClass.replaceAll('_', ' ')} pattern`
}

function formatClassLabel(key) {
  return CLASS_INFO[key]?.label || key.replaceAll('_', ' ')
}

function dimensionsDiffer(a, b) {
  if (!a?.width || !a?.height || !b?.width || !b?.height) return false
  return Number(a.width) !== Number(b.width) || Number(a.height) !== Number(b.height)
}

export default function BrainPages({ viewer = false }) {
  const { assessmentId } = useParams()
  return viewer ? <BrainViewer assessmentId={assessmentId} /> : <BrainUpload />
}

function BrainUpload() {
  const inputId = useId()
  const inputRef = useRef(null)
  const navigate = useNavigate()
  const { pointerX, pointerY, reducedMotion, ref: bannerRef } = useHeartbeatMotionState()
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState('')
  const [dimensions, setDimensions] = useState(null)
  const [schema, setSchema] = useState(null)
  const [error, setError] = useState('')
  const [decodeError, setDecodeError] = useState('')
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)

  useEffect(() => {
    let active = true
    api
      .get('/assessment-schemas')
      .then((result) => {
        if (active && result?.schemas?.brain) setSchema(result.schemas.brain)
      })
      .catch((failure) => {
        if (active && failure?.message) setError(failure.message)
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (!file) {
      setPreview('')
      return undefined
    }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const maxBytes = schema?.maximum_bytes || DEFAULT_MAX_BYTES
  const maxMb = Math.round((maxBytes / (1024 * 1024)) * 10) / 10
  const minW = schema?.minimum_dimensions?.[0] ?? DEFAULT_MIN_DIM[0]
  const minH = schema?.minimum_dimensions?.[1] ?? DEFAULT_MIN_DIM[1]
  const maxPixels = schema?.maximum_pixels ?? DEFAULT_MAX_PIXELS
  const formatsText = (schema?.accepted_formats || ['PNG', 'JPEG', 'BMP']).join(', ')

  function choose(selected) {
    setError('')
    setDecodeError('')
    setDimensions(null)
    if (!selected) return

    const validationError = validateSelectedFile(selected, schema)
    if (validationError) {
      setFile(null)
      if (inputRef.current) inputRef.current.value = ''
      setError(validationError)
      return
    }
    setFile(selected)
  }

  function clearFile() {
    setFile(null)
    setDimensions(null)
    setDecodeError('')
    setError('')
    if (inputRef.current) inputRef.current.value = ''
  }

  function handlePreviewLoad(event) {
    const width = event.currentTarget.naturalWidth
    const height = event.currentTarget.naturalHeight
    if (!width || !height) return
    if (width < minW || height < minH) {
      setDimensions({ width, height })
      setDecodeError(
        `Image dimensions (${width} × ${height} px) are below the ${minW} × ${minH} px minimum for MRI analysis.`,
      )
      return
    }
    if (width * height > maxPixels) {
      setDimensions({ width, height })
      setDecodeError(
        `Image dimensions (${width} × ${height} px) exceed the ${Math.round(maxPixels / 1_000_000)}M pixel limit for one 2D slice.`,
      )
      return
    }
    setDimensions({ width, height })
    setDecodeError('')
  }

  function handlePreviewError() {
    setDimensions(null)
    setDecodeError('We couldn’t decode this image. It may be corrupted — export it again as PNG, JPEG, or BMP.')
  }

  async function submit(event) {
    event.preventDefault()
    if (!file) {
      setError('Choose one MRI image before starting analysis.')
      return
    }
    if (decodeError) {
      setError(decodeError)
      return
    }
    setError('')
    setBusy(true)
    try {
      const response = await api.uploadBrain(file)
      navigate(`/assessments/brain/${response.assessment.id}/viewer`)
    } catch (failure) {
      setError(failure.message || 'The MRI assessment could not be completed. Check the file and try again.')
    } finally {
      setBusy(false)
    }
  }

  const activeError = decodeError || error

  return (
    <MotionPage className="brain-page">
      <section className="assessment-banner" ref={bannerRef}>
        <HeartbeatAtmosphere pointerX={pointerX} pointerY={pointerY} reducedMotion={reducedMotion} subtle />
        <div className="assessment-banner-copy">
          <div className="eyebrow">BRAIN MRI · CLASSIFICATION + SEGMENTATION</div>
          <h1>Brain MRI analysis</h1>
          <p>Upload one supported 2D brain MRI slice to view model scores and available overlays.</p>
          <div className="assessment-banner-links">
            <Link to="/history" className="quiet-link">
              <ArrowLeft size={15} aria-hidden="true" /> Assessment history
            </Link>
          </div>
        </div>
        <BannerOrganMotion pointerX={pointerX} pointerY={pointerY} reducedMotion={reducedMotion}>
          <BrainIllustration className="assessment-banner-svg" decorative />
        </BannerOrganMotion>
      </section>

      <div className="brain-upload-layout">
        <Card className="upload-card">
          <form onSubmit={submit} className="upload-form" noValidate>
            <h2 id="brain-upload-heading" className="upload-card-title">
              Choose an image
            </h2>

            <input
              id={inputId}
              ref={inputRef}
              type="file"
              className="sr-only"
              accept=".png,.jpg,.jpeg,.bmp,image/png,image/jpeg,image/bmp"
              onChange={(event) => choose(event.target.files?.[0])}
              disabled={busy}
            />

            {file && preview ? (
              <div
                className={`drop-zone drop-zone-has-file ${dragging ? 'drop-zone-active' : ''} ${decodeError ? 'drop-zone-error' : ''}`}
                onDragOver={(event) => {
                  event.preventDefault()
                  setDragging(true)
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={(event) => {
                  event.preventDefault()
                  setDragging(false)
                  choose(event.dataTransfer.files?.[0])
                }}
              >
                <div className="upload-preview-frame">
                  <img
                    src={preview}
                    alt="Selected MRI image preview"
                    onLoad={handlePreviewLoad}
                    onError={handlePreviewError}
                  />
                </div>
                <div className="upload-file-details">
                  <strong title={file.name}>{file.name}</strong>
                  <small className="tnum">
                    {formatFileSize(file.size)} · {formatImageType(file)}
                    {dimensions ? ` · ${dimensions.width} × ${dimensions.height} px` : ''}
                  </small>
                  <div className="upload-preview-actions">
                    <Button
                      type="button"
                      variant="secondary"
                      className="button-small"
                      disabled={busy}
                      onClick={() => inputRef.current?.click()}
                    >
                      <RefreshCw size={15} aria-hidden="true" /> Replace
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      className="button-small upload-remove-btn"
                      aria-label="Remove selected image"
                      disabled={busy}
                      onClick={clearFile}
                    >
                      <Trash2 size={15} aria-hidden="true" /> Remove
                    </Button>
                  </div>
                </div>
              </div>
            ) : (
              <div
                className={`drop-zone ${dragging ? 'drop-zone-active' : ''} ${activeError ? 'drop-zone-error' : ''}`}
                role="button"
                tabIndex={0}
                aria-labelledby="brain-upload-heading"
                aria-describedby={`${inputId}-constraints`}
                onClick={(event) => {
                  if (event.target.closest('button')) return
                  inputRef.current?.click()
                }}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault()
                    inputRef.current?.click()
                  }
                }}
                onDragOver={(event) => {
                  event.preventDefault()
                  setDragging(true)
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={(event) => {
                  event.preventDefault()
                  setDragging(false)
                  choose(event.dataTransfer.files?.[0])
                }}
              >
                <div className="upload-icon" aria-hidden="true">
                  <Upload size={24} />
                </div>
                <p className="drop-zone-title">
                  Drop an MRI image here, or{' '}
                  <button
                    type="button"
                    className="drop-zone-link"
                    onClick={() => inputRef.current?.click()}
                  >
                    choose a file
                  </button>
                </p>
                <p id={`${inputId}-constraints`} className="drop-zone-meta tnum">
                  {formatsText} · one 2D slice · min {minW} × {minH} px · up to {maxMb} MB
                </p>
              </div>
            )}

            <InlineError>{activeError}</InlineError>

            <Button
              type="submit"
              className="button-full"
              loading={busy}
              disabled={!file || Boolean(decodeError) || busy}
            >
              {busy ? 'Analyzing MRI…' : 'Analyze image'} {!busy && <ArrowRight size={17} aria-hidden="true" />}
            </Button>
          </form>
        </Card>

        <aside className="brain-upload-aside" aria-label="Supported input guidance">
          <Card className="supported-card">
            <h2>Supported input</h2>
            <ul className="supported-list">
              <li>
                <Check size={16} aria-hidden="true" />
                <span>
                  <strong>Supported domain:</strong> 2D brain MRI slices only — DICOM, CT, X-ray, 3D volumes, and
                  non-MRI images are not supported.
                </span>
              </li>
              <li className="is-privacy">
                <ShieldCheck size={16} aria-hidden="true" />
                <span>
                  <strong>Privacy:</strong> Remove identifying names or hospital marks before upload.
                </span>
              </li>
            </ul>
          </Card>
        </aside>
      </div>

      {busy && (
        <div className="analysis-overlay" role="status" aria-live="polite">
          <div className="analysis-loading-card">
            <div className="analysis-pulse" aria-hidden="true">
              <Brain size={30} />
            </div>
            <h2>Analyzing MRI…</h2>
            <p>First-time model load may take a moment. Keep this page open.</p>
            <div className="indeterminate-track" aria-hidden="true">
              <i />
            </div>
          </div>
        </div>
      )}
    </MotionPage>
  )
}

function BrainViewer({ assessmentId }) {
  const [assessment, setAssessment] = useState(null)
  const [assetUrls, setAssetUrls] = useState({})
  const [assetErrors, setAssetErrors] = useState([])
  const [naturalDims, setNaturalDims] = useState({})
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(true)
  const [activeView, setActiveView] = useState('original')
  const [opacities, setOpacities] = useState({ segmentation_overlay: 72, gradcam_overlay: 72 })
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [dragging, setDragging] = useState(false)
  const [reportBusy, setReportBusy] = useState(false)
  const [reportError, setReportError] = useState('')
  const [fullscreen, setFullscreen] = useState(false)

  const viewportRef = useRef(null)
  const canvasRef = useRef(null)
  const dragStart = useRef(null)
  const zoomRef = useRef(zoom)
  zoomRef.current = zoom

  useEffect(() => {
    let active = true
    const urls = []
    setBusy(true)
    setError('')
    setAssessment(null)
    setAssetUrls({})
    setAssetErrors([])
    setNaturalDims({})
    setActiveView('original')
    setZoom(1)
    setPan({ x: 0, y: 0 })

    async function load() {
      try {
        const response = await api.get(`/assessments/${encodeURIComponent(assessmentId)}`)
        if (!active) return
        setAssessment(response.assessment)
        const available = response.assessment?.assets || []
        const loaded = {}
        const errors = []
        await Promise.all(
          available.map(async (asset) => {
            try {
              const url = await api.getAssetUrl(asset.url)
              if (!active) {
                URL.revokeObjectURL(url)
                return
              }
              urls.push(url)
              loaded[asset.asset_type] = url
            } catch {
              errors.push(asset.asset_type)
            }
          }),
        )
        if (active) {
          setAssetUrls(loaded)
          setAssetErrors(errors)
        }
      } catch (failure) {
        if (active) setError(failure.message)
      } finally {
        if (active) setBusy(false)
      }
    }

    load()
    return () => {
      active = false
      urls.forEach((url) => URL.revokeObjectURL(url))
    }
  }, [assessmentId])

  useEffect(() => {
    const onFullscreenChange = () => setFullscreen(Boolean(document.fullscreenElement))
    document.addEventListener('fullscreenchange', onFullscreenChange)
    return () => document.removeEventListener('fullscreenchange', onFullscreenChange)
  }, [])

  const clampPan = useCallback((nextPan, nextZoom) => {
    if (nextZoom <= ZOOM_MIN) return { x: 0, y: 0 }
    const el = canvasRef.current
    if (!el || !el.clientWidth || !el.clientHeight) return nextPan
    const maxX = ((nextZoom - 1) * el.clientWidth) / 2
    const maxY = ((nextZoom - 1) * el.clientHeight) / 2
    return {
      x: Math.max(-maxX, Math.min(maxX, nextPan.x)),
      y: Math.max(-maxY, Math.min(maxY, nextPan.y)),
    }
  }, [])

  const applyZoom = useCallback(
    (nextZoom) => {
      const clamped = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Number(nextZoom.toFixed(2))))
      setZoom(clamped)
      setPan((current) => clampPan(current, clamped))
    },
    [clampPan],
  )

  const zoomBy = useCallback((delta) => applyZoom(zoomRef.current + delta), [applyZoom])

  const resetView = useCallback(() => {
    setZoom(1)
    setPan({ x: 0, y: 0 })
  }, [])

  // Attach non-passive wheel zoom only after the viewer canvas has mounted.
  useEffect(() => {
    const el = canvasRef.current
    if (!el || busy) return undefined
    const onWheel = (event) => {
      event.preventDefault()
      zoomBy(event.deltaY < 0 ? ZOOM_STEP : -ZOOM_STEP)
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [busy, assessment, zoomBy])

  const assetMap = useMemo(
    () => Object.fromEntries((assessment?.assets || []).map((asset) => [asset.asset_type, asset])),
    [assessment],
  )

  const handleImageLoad = useCallback((assetType, event) => {
    const width = event.currentTarget.naturalWidth
    const height = event.currentTarget.naturalHeight
    if (!width || !height) return
    setNaturalDims((current) => {
      const prev = current[assetType]
      if (prev?.width === width && prev?.height === height) return current
      return { ...current, [assetType]: { width, height } }
    })
  }, [])

  const isNoTumor = assessment?.result?.predicted_class === 'no_tumor'
  const segmentation = assessment?.result?.segmentation || {}
  const explanation = assessment?.explanation || {}

  const originalMetaDims = assetMap.original || assessment?.result?.image
  const originalLoadedDims = naturalDims.original

  const mismatchByAsset = useMemo(() => {
    const map = {}
    for (const key of ['segmentation_overlay', 'mask', 'gradcam_overlay', 'gradcam']) {
      const metaMismatch = dimensionsDiffer(originalMetaDims, assetMap[key])
      const loadedMismatch = dimensionsDiffer(originalLoadedDims, naturalDims[key])
      const maskMetaMismatch =
        (key === 'segmentation_overlay' || key === 'mask') &&
        dimensionsDiffer(originalMetaDims, segmentation.mask_dimensions)
      map[key] = metaMismatch || loadedMismatch || maskMetaMismatch
    }
    return map
  }, [originalMetaDims, originalLoadedDims, assetMap, naturalDims, segmentation.mask_dimensions])

  const gradcamAvailable = explanation.status === 'available' && Boolean(assetUrls.gradcam_overlay || assetUrls.gradcam)
  const segmentationAvailable =
    segmentation.status === 'available' && Boolean(assetUrls.segmentation_overlay || assetUrls.mask)

  const tabAvailability = useMemo(() => {
    const entries = {}
    for (const tab of VIEW_TABS) {
      const key = tab.key
      const hasUrl = Boolean(assetUrls[key])
      const mismatched = Boolean(mismatchByAsset[key])
      const restricted = isNoTumor && (key === 'mask' || key === 'segmentation_overlay')
      let enabled = false
      let reason = ''

      if (key === 'original') {
        enabled = hasUrl
        if (!hasUrl) reason = 'The original scan asset is unavailable.'
      } else if (key.startsWith('gradcam')) {
        enabled = gradcamAvailable && hasUrl && !mismatched
        if (mismatched) reason = 'Grad-CAM dimensions do not match the original image.'
        else if (!gradcamAvailable || !hasUrl) reason = 'Grad-CAM visualization is not available for this assessment.'
      } else {
        enabled = segmentationAvailable && hasUrl && !restricted && !mismatched
        if (restricted) reason = 'Segmentation is not displayed for a no-tumor class prediction.'
        else if (mismatched) reason = 'Segmentation dimensions do not match the original image.'
        else if (segmentation.status === 'empty_mask') reason = 'No region was highlighted for this scan.'
        else if (!segmentationAvailable || !hasUrl) reason = 'Segmentation visualization is not available for this assessment.'
      }
      entries[key] = { enabled, reason, restricted, mismatched }
    }
    return entries
  }, [assetUrls, mismatchByAsset, isNoTumor, gradcamAvailable, segmentationAvailable, segmentation.status])

  useEffect(() => {
    if (activeView !== 'original' && !tabAvailability[activeView]?.enabled) {
      setActiveView('original')
    }
  }, [activeView, tabAvailability])

  function startDrag(event) {
    if (zoom <= ZOOM_MIN) return
    event.currentTarget.setPointerCapture?.(event.pointerId)
    dragStart.current = { pointerX: event.clientX, pointerY: event.clientY, x: pan.x, y: pan.y }
    setDragging(true)
  }

  function moveDrag(event) {
    if (!dragStart.current) return
    setPan(
      clampPan(
        {
          x: dragStart.current.x + event.clientX - dragStart.current.pointerX,
          y: dragStart.current.y + event.clientY - dragStart.current.pointerY,
        },
        zoomRef.current,
      ),
    )
  }

  function endDrag() {
    dragStart.current = null
    setDragging(false)
  }

  async function toggleFullscreen() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await viewportRef.current?.requestFullscreen?.()
    } catch {
      /* ignore fullscreen rejection in restricted embeds */
    } finally {
      setFullscreen(Boolean(document.fullscreenElement))
    }
  }

  function handleCanvasKeyDown(event) {
    const key = event.key
    if (key === '+' || key === '=') {
      event.preventDefault()
      zoomBy(ZOOM_STEP)
    } else if (key === '-' || key === '_') {
      event.preventDefault()
      zoomBy(-ZOOM_STEP)
    } else if (key === '0') {
      event.preventDefault()
      resetView()
    } else if (key.startsWith('Arrow') && zoom > ZOOM_MIN) {
      event.preventDefault()
      const step = 32
      const dx = key === 'ArrowLeft' ? step : key === 'ArrowRight' ? -step : 0
      const dy = key === 'ArrowUp' ? step : key === 'ArrowDown' ? -step : 0
      setPan((current) => clampPan({ x: current.x + dx, y: current.y + dy }, zoom))
    } else {
      const matched = VIEW_TABS.find((tab) => tab.shortcut === key)
      if (matched && tabAvailability[matched.key]?.enabled) {
        setActiveView(matched.key)
      }
    }
  }

  async function downloadReport() {
    setReportError('')
    setReportBusy(true)
    try {
      saveBlob(await api.downloadReport(assessment.id), `mdds-brain-${assessment.id}.pdf`)
    } catch (failure) {
      setReportError(failure.message)
    } finally {
      setReportBusy(false)
    }
  }

  if (busy) return <LoadingState label="Loading private MRI assessment…" />
  if (error) {
    return (
      <MotionPage>
        <InlineError>{error}</InlineError>
        <Link className="button button-secondary" to="/history">
          Back to history
        </Link>
      </MotionPage>
    )
  }
  if (!assessment) return null

  if (assessment.module && assessment.module !== 'brain') {
    return (
      <MotionPage>
        <Notice tone="warning">
          This assessment belongs to another module and does not have Brain MRI viewer assets.
        </Notice>
        <Link className="button button-secondary" to={`/results/${assessment.id}`}>
          Open assessment result
        </Link>
      </MotionPage>
    )
  }

  const rawScores = assessment.result?.class_scores
  const scoreEntries =
    rawScores && typeof rawScores === 'object' && !Array.isArray(rawScores)
      ? Object.entries(rawScores)
      : []
  const scoreValues = scoreEntries.map(([, value]) => Number(value))
  const scoreTotal = scoreValues.reduce((sum, value) => sum + value, 0)
  const scoreClass = assessment.result?.predicted_class
  const scoreClassValue = Number(rawScores?.[scoreClass])
  const hasValidClassScores =
    scoreEntries.length === Object.keys(CLASS_INFO).length &&
    scoreEntries.every(
      ([name, value]) =>
        Object.hasOwn(CLASS_INFO, name) &&
        Number.isFinite(Number(value)) &&
        Number(value) >= 0 &&
        Number(value) <= 1,
    ) &&
    Math.abs(scoreTotal - 1) <= 1e-3 &&
    Number.isFinite(scoreClassValue) &&
    scoreValues.every((value) => scoreClassValue >= value) &&
    (assessment.result?.model_score == null || Math.abs(scoreClassValue - Number(assessment.result.model_score)) <= 1e-6)
  const sortedScores = hasValidClassScores
    ? scoreEntries.sort((a, b) => Number(b[1]) - Number(a[1]))
    : []
  const hasKnownPrediction = Object.hasOwn(CLASS_INFO, assessment.result?.predicted_class)
  const isCalibrated = Boolean(assessment.result?.calibrated)

  const isOverlayView = activeView === 'segmentation_overlay' || activeView === 'gradcam_overlay'
  const currentOpacity = isOverlayView ? opacities[activeView] ?? 72 : 100
  const viewAsset = assetUrls[activeView]
  const activeTabMeta = VIEW_TABS.find((tab) => tab.key === activeView) || VIEW_TABS[0]

  const hasSegMismatch = mismatchByAsset.segmentation_overlay || mismatchByAsset.mask
  const hasCamMismatch = mismatchByAsset.gradcam_overlay || mismatchByAsset.gradcam
  const hasAnySegEvidence =
    segmentation.status === 'available' ||
    Boolean(assetUrls.segmentation_overlay) ||
    Boolean(assetUrls.mask) ||
    (segmentation.mask_pixel_count ?? 0) > 0
  const noTumorDisagrees = isNoTumor && hasAnySegEvidence
  const tumorEmptyMask =
    !isNoTumor &&
    (segmentation.status === 'empty_mask' || (segmentationAvailable && segmentation.mask_pixel_count === 0))
  const emptyMaskOverlay =
    (activeView === 'segmentation_overlay' || activeView === 'mask') &&
    segmentation.mask_pixel_count === 0

  const imgWidth = originalLoadedDims?.width || assessment.result?.image?.width || assetMap.original?.width || '—'
  const imgHeight = originalLoadedDims?.height || assessment.result?.image?.height || assetMap.original?.height || '—'
  const canReset = zoom > ZOOM_MIN || pan.x !== 0 || pan.y !== 0

  return (
    <MotionPage className="viewer-page">
      <header className="viewer-header">
        <div className="viewer-header-copy">
          <nav className="result-breadcrumb" aria-label="Breadcrumb">
            <Link to="/assessments/brain">Brain MRI</Link>
            <span aria-hidden="true">/</span>
            <span>Viewer</span>
          </nav>
          <h1>Interactive MRI viewer</h1>
          <p className="result-meta-line tnum">
            {formatDateTime(assessment.created_at)}
          </p>
        </div>
        <div className="viewer-header-actions">
          <Link className="button button-secondary button-small" to="/assessments/brain">
            <Plus size={16} aria-hidden="true" /> New analysis
          </Link>
        </div>
      </header>

      {reportError && <InlineError>{reportError}</InlineError>}
      {assetErrors.length > 0 && (
        <Notice tone="warning">
          Some private image assets could not be loaded. Available views and classification scores remain accessible.
        </Notice>
      )}
      {(hasSegMismatch || hasCamMismatch) && (
        <Notice tone="warning">
          One or more overlay dimensions did not match the original scan and were disabled to prevent misalignment.
        </Notice>
      )}

      <div className="viewer-layout">
        <section className="viewer-main" aria-label="MRI image viewer">
          <Card className="viewer-card">
            <div className="viewer-toolbar">
              <div className="viewer-view-tabs" role="tablist" aria-label="MRI image view">
                {VIEW_TABS.map(({ key, label, accessibleLabel, icon: Icon }) => {
                  const state = tabAvailability[key]
                  const selected = activeView === key
                  return (
                    <button
                      key={key}
                      type="button"
                      role="tab"
                      aria-label={accessibleLabel}
                      aria-selected={selected}
                      disabled={!state.enabled}
                      title={state.enabled ? accessibleLabel : state.reason}
                      className={selected ? 'is-active' : ''}
                      onClick={() => setActiveView(key)}
                    >
                      <Icon size={14} aria-hidden="true" />
                      <span>{label}</span>
                    </button>
                  )
                })}
              </div>

              <div className="viewer-tools" role="group" aria-label="Viewport controls">
                <IconButton label="Zoom out" onClick={() => zoomBy(-ZOOM_STEP)} disabled={zoom <= ZOOM_MIN}>
                  <Minus size={16} aria-hidden="true" />
                </IconButton>
                <output className="viewer-zoom-readout tnum" aria-live="polite" aria-label="Zoom level">
                  {Math.round(zoom * 100)}%
                </output>
                <IconButton label="Zoom in" onClick={() => zoomBy(ZOOM_STEP)} disabled={zoom >= ZOOM_MAX}>
                  <Plus size={16} aria-hidden="true" />
                </IconButton>
                <IconButton label="Reset view" onClick={resetView} disabled={!canReset}>
                  <RotateCcw size={16} aria-hidden="true" />
                </IconButton>
                <IconButton label={fullscreen ? 'Exit full screen' : 'Full screen'} onClick={toggleFullscreen}>
                  {fullscreen ? <Minimize2 size={16} aria-hidden="true" /> : <Expand size={16} aria-hidden="true" />}
                </IconButton>
              </div>
            </div>

            <div className="viewer-canvas-wrap" ref={viewportRef}>
              <div
                ref={canvasRef}
                tabIndex={0}
                role="application"
                aria-roledescription="image viewer"
                aria-label="MRI viewer canvas. Keys 1 to 5 switch views, plus and minus zoom, arrows pan, 0 resets."
                className={`viewer-canvas ${dragging ? 'viewer-grabbing' : zoom > ZOOM_MIN ? 'viewer-zoomed' : ''}`}
                onKeyDown={handleCanvasKeyDown}
                onPointerDown={startDrag}
                onPointerMove={moveDrag}
                onPointerUp={endDrag}
                onPointerCancel={endDrag}
                onDoubleClick={() => zoomBy(zoom > ZOOM_MIN ? -ZOOM_STEP : 0.5)}
              >
                {viewAsset ? (
                  <div
                    className="viewer-stage"
                    style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }}
                  >
                    {isOverlayView && assetUrls.original && (
                      <img
                        className="viewer-image viewer-image-base"
                        src={assetUrls.original}
                        alt="Original MRI beneath the selected overlay"
                        draggable="false"
                        onLoad={(event) => handleImageLoad('original', event)}
                      />
                    )}
                    <img
                      className={`viewer-image ${isOverlayView ? 'viewer-image-overlay' : ''}`}
                      src={viewAsset}
                      alt={`${activeTabMeta.accessibleLabel} for the saved MRI assessment`}
                      draggable="false"
                      style={{ opacity: isOverlayView ? currentOpacity / 100 : 1 }}
                      onLoad={(event) => handleImageLoad(activeView, event)}
                    />
                  </div>
                ) : (
                  <EmptyState icon={<FileImage size={23} />} title="This image view is unavailable">
                    The backend did not return this visual asset for the selected assessment.
                  </EmptyState>
                )}

                {zoom > ZOOM_MIN && (
                  <span className="viewer-pan-hint">
                    <Move size={13} aria-hidden="true" /> Drag to pan
                  </span>
                )}
                {emptyMaskOverlay && (
                  <span className="viewer-empty-mask-chip">No region highlighted by the segmentation model</span>
                )}
                <span className="viewer-image-badge">{activeTabMeta.accessibleLabel}</span>
                <span className="viewer-dimension-badge tnum">
                  {imgWidth} × {imgHeight} px
                </span>
              </div>
            </div>

            <div className="viewer-footer">
              {activeView === 'original' && (
                <p className="viewer-footer-note">Original image as supplied — unannotated.</p>
              )}

              {activeView === 'segmentation_overlay' && (
                <div className="viewer-legend-block">
                  <div className="viewer-legend-row">
                    <span className="viewer-legend-item">
                      <i className="guide-chip guide-seg" aria-hidden="true" />
                      Predicted tumor region (model mask)
                    </span>
                    <label className="opacity-control">
                      <span>Overlay opacity</span>
                      <input
                        aria-label="Overlay opacity"
                        type="range"
                        min="0"
                        max="100"
                        step="1"
                        value={currentOpacity}
                        onChange={(event) =>
                          setOpacities((prev) => ({
                            ...prev,
                            segmentation_overlay: Number(event.target.value),
                          }))
                        }
                      />
                      <strong className="tnum">{currentOpacity}%</strong>
                    </label>
                  </div>
                  <p className="viewer-footer-note">Model-predicted region — not a verified clinical boundary.</p>
                </div>
              )}

              {activeView === 'mask' && (
                <div className="viewer-legend-block">
                  <div className="viewer-legend-row">
                    <span className="viewer-legend-item">
                      <i className="guide-chip guide-mask" aria-hidden="true" />
                      Binary segmentation mask (0 = background, 1 = predicted region)
                    </span>
                  </div>
                  <p className="viewer-footer-note">
                    Binary mask output
                    {segmentation.threshold != null ? ` (${Number(segmentation.threshold).toFixed(2)})` : ''}, aligned
                    to submitted dimensions.
                  </p>
                </div>
              )}

              {activeView === 'gradcam_overlay' && (
                <div className="viewer-legend-block">
                  <div className="viewer-legend-row">
                    <span className="viewer-legend-item">
                      <Flame size={15} className="guide-cam-icon" aria-hidden="true" />
                      Grad-CAM classifier attention (not segmentation)
                    </span>
                    <label className="opacity-control">
                      <span>Overlay opacity</span>
                      <input
                        aria-label="Overlay opacity"
                        type="range"
                        min="0"
                        max="100"
                        step="1"
                        value={currentOpacity}
                        onChange={(event) =>
                          setOpacities((prev) => ({
                            ...prev,
                            gradcam_overlay: Number(event.target.value),
                          }))
                        }
                      />
                      <strong className="tnum">{currentOpacity}%</strong>
                    </label>
                  </div>
                  <p className="viewer-footer-note">Classifier attention only — not a tumor boundary.</p>
                </div>
              )}

              {activeView === 'gradcam' && (
                <div className="viewer-legend-block">
                  <div className="viewer-legend-row">
                    <span className="viewer-legend-item">
                      <Flame size={15} className="guide-cam-icon" aria-hidden="true" />
                      Grad-CAM classifier attention heatmap (not segmentation)
                    </span>
                  </div>
                  <p className="viewer-footer-note">Classifier attention map — not a segmentation mask.</p>
                </div>
              )}
            </div>
          </Card>
        </section>

        <aside className="viewer-aside" aria-label="Result inspector">
          <Card className="inspector-card">
            <div className="inspector-head">
              <div className="eyebrow">CLASSIFICATION</div>
              {assessment.status === 'partial' && <StatusBadge tone="indigo">Partial analysis</StatusBadge>}
            </div>

            <h2 className="inspector-finding">
              {hasKnownPrediction
                ? formatClassificationHeading(assessment.result?.predicted_class)
                : 'Classification unavailable'}
            </h2>

            <span
              className="score-kind-pill"
              title={
                isCalibrated
                  ? 'Calibrated model probabilities across the four supported classes.'
                  : 'Raw softmax scores from the classifier. They sum to 1 across these classes only and are not calibrated diagnostic probabilities.'
              }
            >
              <span>{isCalibrated ? 'Model score (calibrated)' : 'Model score (uncalibrated)'}</span>
              <CircleHelp size={14} aria-hidden="true" />
            </span>

            {sortedScores.length > 0 ? (
              <figure className="score-dist-figure">
                <ul className="score-dist-list">
                  {sortedScores.map(([name, rawVal]) => {
                    const value = Number(rawVal) || 0
                    const pct = Math.max(value * 100, value > 0 ? 1.5 : 0)
                    const isTop = name === assessment.result?.predicted_class
                    return (
                      <li key={name} className={`score-dist-row ${isTop ? 'is-top' : ''}`}>
                        <span className="score-dist-name">{formatClassLabel(name)}</span>
                        <span className="score-dist-track" aria-hidden="true">
                          <span className="score-dist-fill" style={{ width: `${Math.min(100, pct)}%` }} />
                        </span>
                        <strong className="score-dist-val tnum">{value.toFixed(3)}</strong>
                      </li>
                    )
                  })}
                </ul>
                <figcaption className="inspector-caption">Class scores sum to 1 across these four patterns.</figcaption>
              </figure>
            ) : (
              <p className="inspector-caption">Class score breakdown is unavailable for this assessment.</p>
            )}

            {isNoTumor && (
              <p className="inspector-caption">
                Covers these four patterns only; cannot rule out other conditions.
              </p>
            )}
          </Card>

          <Card className="inspector-card">
            <div className="eyebrow">SEGMENTATION</div>

            {isNoTumor ? (
              noTumorDisagrees ? (
                <div className="inspector-body">
                  <strong>Segmentation hidden</strong>
                  <p className="notice-subcopy">
                    Classifier predicted “No tumor”, so segmentation overlays are disabled.
                  </p>
                </div>
              ) : (
                <p className="inspector-body">
                  Segmentation is not displayed when the classifier predicts “No tumor”.
                </p>
              )
            ) : tumorEmptyMask ? (
              <p className="inspector-body">No region was highlighted by the segmentation model.</p>
            ) : segmentationAvailable && !hasSegMismatch ? (
              tumorEmptyMask ? (
                <p className="inspector-body">
                  The segmentation mask is empty — no region was highlighted
                  {segmentation.image_pixel_fraction != null && (
                    <span className="inspector-caption tnum">
                      {' '}
                      (0.0% of image pixels at threshold {Number(segmentation.threshold).toFixed(2)}).
                    </span>
                  )}
                </p>
              ) : (
                <p className="inspector-body">
                  A predicted region is available in the <strong>Segmentation</strong> and <strong>Mask</strong> views.
                  {segmentation.image_pixel_fraction != null && (
                    <span className="inspector-caption tnum">
                      {' '}
                      Highlighted area: {(Number(segmentation.image_pixel_fraction) * 100).toFixed(1)}% of image pixels
                      (not of the brain, not a size).
                    </span>
                  )}
                </p>
              )
            ) : (
              <div className="unavailable-callout" role="status">
                <AlertCircle size={17} aria-hidden="true" />
                <div>
                  <strong>Segmentation unavailable</strong>
                  <p>
                    {hasSegMismatch
                      ? 'Overlay dimensions did not match the original image, so the segmentation views are disabled.'
                      : 'The segmentation model didn’t return a mask for this image, so the view is disabled.'}
                  </p>
                </div>
              </div>
            )}

            {(!gradcamAvailable || hasCamMismatch) && (
              <div className="unavailable-callout" role="status">
                <AlertCircle size={17} aria-hidden="true" />
                <div>
                  <strong>Grad-CAM unavailable</strong>
                  <p>
                    {hasCamMismatch
                      ? 'Grad-CAM dimensions did not match the original image, so the heatmap views are disabled.'
                      : 'The attention map was not returned for this image, so Grad-CAM views are disabled.'}
                  </p>
                </div>
              </div>
            )}

            <dl className="inspector-meta-list">
              <div>
                <dt>Grad-CAM</dt>
                <dd>
                  <StatusBadge tone={gradcamAvailable && !hasCamMismatch ? 'success' : 'neutral'}>
                    {gradcamAvailable && !hasCamMismatch ? 'Available' : 'Unavailable'}
                  </StatusBadge>
                </dd>
              </div>
              <div>
                <dt>Segmentation</dt>
                <dd>
                  <StatusBadge tone={segmentationAvailable && !isNoTumor && !hasSegMismatch ? 'success' : 'neutral'}>
                    {isNoTumor
                      ? 'Not run by policy'
                      : tumorEmptyMask
                        ? 'No region highlighted'
                      : segmentationAvailable && !hasSegMismatch
                        ? 'Available'
                        : 'Unavailable'}
                  </StatusBadge>
                </dd>
              </div>
              {segmentation.threshold != null && !isNoTumor && (
                <div>
                  <dt>Mask threshold</dt>
                  <dd className="tnum">{Number(segmentation.threshold).toFixed(2)}</dd>
                </div>
              )}
            </dl>

            <p className="inspector-caption">2D slice only — no volume, size, grade, or stage.</p>
          </Card>

          <Card className="inspector-card">
            <div className="eyebrow">NEXT STEP</div>
            <p className="inspector-body">
              Review the original scan and report with a qualified clinician.
            </p>
            <div className="inspector-actions">
              <Button variant="primary" loading={reportBusy} onClick={downloadReport}>
                <Download size={16} aria-hidden="true" /> Download PDF
              </Button>
              <Link className="button button-secondary" to={`/results/${assessment.id}`}>
                Result summary
              </Link>
              <Link className="quiet-link inspector-assistant-link" to="/assistant">
                <MessageSquareText size={15} aria-hidden="true" /> Ask the assistant (opt-in, no image shared)
              </Link>
            </div>
          </Card>
        </aside>
      </div>

      <div className="viewer-below-fold">
        <p className="viewer-keyboard-hint">
          Keys (focus image): 1–5 views · +/− zoom · arrows pan · 0 reset.
        </p>
      </div>
    </MotionPage>
  )
}
