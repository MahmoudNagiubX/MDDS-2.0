import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { Activity, ArrowDown, ArrowLeft, ArrowRight, Brain, Check, ChevronLeft, ChevronRight, Expand, FileImage, Info, Minus, Move, Plus, RotateCcw, ShieldAlert, Upload, X } from 'lucide-react'
import { api } from '../api/client'
import { Button, Card, EmptyState, InlineError, LoadingState, MotionPage, Notice, PageHeading, StatusBadge } from '../components/common'

const maxBytes = 7 * 1024 * 1024
const supportedTypes = ['image/png', 'image/jpeg', 'image/bmp']
const views = [
  ['original', 'Original'],
  ['segmentation_overlay', 'Segmentation overlay'],
  ['mask', 'Binary mask'],
  ['gradcam_overlay', 'Grad-CAM overlay'],
  ['gradcam', 'Grad-CAM heatmap'],
]
const classLabels = { glioma: 'Glioma pattern', meningioma: 'Meningioma pattern', no_tumor: 'No tumor pattern', pituitary: 'Pituitary pattern' }

export default function BrainPages({ viewer = false }) {
  const { assessmentId } = useParams()
  return viewer ? <BrainViewer assessmentId={assessmentId} /> : <BrainUpload />
}

function BrainUpload() {
  const inputRef = useRef(null)
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState('')
  const [schema, setSchema] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)
  const navigate = useNavigate()
  useEffect(() => { api.get('/assessment-schemas').then((result) => setSchema(result.schemas.brain)).catch((failure) => setError(failure.message)) }, [])
  useEffect(() => {
    if (!file) { setPreview(''); return undefined }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  function choose(selected) {
    setError('')
    if (!selected) return
    if (selected.size > maxBytes) { setFile(null); setError('This image is larger than the 7 MB upload limit.'); return }
    if (!supportedTypes.includes(selected.type) && !/\.(png|jpe?g|bmp)$/i.test(selected.name)) { setFile(null); setError('Choose a PNG, JPEG, or BMP image. DICOM is not supported.'); return }
    setFile(selected)
  }
  async function submit(event) {
    event.preventDefault()
    if (!file) { setError('Choose one MRI image before starting analysis.'); return }
    setError(''); setBusy(true)
    try {
      const response = await api.uploadBrain(file)
      navigate(`/assessments/brain/${response.assessment.id}/viewer`)
    } catch (failure) { setError(failure.message) }
    finally { setBusy(false) }
  }

  return <MotionPage>
    <PageHeading eyebrow="BRAIN MRI · RESEARCH WORKFLOW" title="Explore a supported MRI image." description="One private upload powers classification and available model visualizations. The image is analyzed by the local MDDS backend." action={<Link to="/history" className="quiet-link"><ArrowLeft size={15} /> History</Link>} />
    <div className="brain-upload-layout"><div><Card className="upload-card"><form onSubmit={submit}>
      <div className={`drop-zone ${dragging ? 'drop-zone-active' : ''} ${file ? 'drop-zone-has-file' : ''}`} onDragOver={(event) => { event.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)} onDrop={(event) => { event.preventDefault(); setDragging(false); choose(event.dataTransfer.files?.[0]) }}>
        <input ref={inputRef} type="file" hidden accept=".png,.jpg,.jpeg,.bmp,image/png,image/jpeg,image/bmp" onChange={(event) => choose(event.target.files?.[0])} />
        {preview ? <><div className="upload-preview-frame"><img src={preview} alt="Selected MRI image preview" /></div><div className="upload-file-details"><span className="upload-file-icon"><FileImage size={20} /></span><div><strong>{file.name}</strong><small>{(file.size / 1024 / 1024).toFixed(2)} MB · Preview stays in this browser until submitted</small></div><button type="button" className="icon-button" onClick={() => { setFile(null); if (inputRef.current) inputRef.current.value = '' }} aria-label="Remove selected image"><X size={17} /></button></div></> : <><div className="upload-icon"><Upload size={24} /></div><h3>Drop your MRI image here</h3><p>or select a supported image from your device</p><Button type="button" variant="secondary" onClick={() => inputRef.current?.click()}>Choose image <FileImage size={16} /></Button></>}
      </div>
      {file && <div className="upload-file-actions"><Button type="button" variant="secondary" onClick={() => inputRef.current?.click()}>Replace image</Button><Button type="submit" loading={busy}>Analyze image <ArrowRight size={17} /></Button></div>}
    </form><InlineError>{error}</InlineError></Card>
      <Card className="upload-steps"><div className="eyebrow">WHAT HAPPENS NEXT</div><div className="analysis-steps"><div><span>01</span><b>Classification</b><small>Four BRISC-style image categories</small></div><i /><div><span>02</span><b>Grad-CAM</b><small>Regions influencing the classifier</small></div><i /><div><span>03</span><b>Segmentation</b><small>Research overlay for predicted tumor classes</small></div></div></Card>
    </div><aside className="brain-upload-aside"><Card className="aside-card"><div className="aside-symbol"><Brain size={20} /></div><div className="eyebrow">SUPPORTED IMAGE DOMAIN</div><h3>2D MRI-like images</h3><p>The model was evaluated on BRISC-style MRI images. It has not been validated for other MRI domains or image types.</p><ul className="supported-list"><li><Check size={15} /> PNG, JPEG, BMP</li><li><Check size={15} /> Minimum 32 × 32 pixels</li><li><Check size={15} /> Up to 7 MB</li><li><X size={15} /> DICOM, CT, screenshots</li></ul></Card><Notice>Analysis provides research outputs only. A no-tumor prediction does not rule out disease. Please consult a qualified radiologist or clinician.</Notice><div className="privacy-caption"><ShieldAlert size={16} /><span>Uploaded images and overlays are stored in private assessment storage and require your signed-in session to view.</span></div></aside></div>
    {schema && <p className="schema-footnote"><Info size={14} /> Input preprocessing: classifier {schema.preprocessing.classifier.width} × {schema.preprocessing.classifier.height}; segmentation {schema.preprocessing.segmentation.width} × {schema.preprocessing.segmentation.height}.</p>}
    {busy && <div className="analysis-overlay" role="status"><div className="analysis-loading-card"><div className="analysis-pulse"><Brain size={30} /></div><div className="eyebrow">LOCAL MODEL ANALYSIS</div><h2>Reading the image…</h2><p>Model loading can take longer on the first request. Keep this page open while the private assessment is created.</p><div className="indeterminate-track"><i /></div><small>This indicator is not a progress percentage.</small></div></div>}
  </MotionPage>
}

function BrainViewer({ assessmentId }) {
  const [assessment, setAssessment] = useState(null)
  const [assetUrls, setAssetUrls] = useState({})
  const [assetErrors, setAssetErrors] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(true)
  const [activeView, setActiveView] = useState('original')
  const [opacity, setOpacity] = useState(72)
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [dragging, setDragging] = useState(false)
  const [reportError, setReportError] = useState('')
  const viewportRef = useRef(null)
  const dragStart = useRef(null)
  const [fullscreen, setFullscreen] = useState(false)
  const isNoTumor = assessment?.result?.predicted_class === 'no_tumor'
  const assetMap = useMemo(() => Object.fromEntries((assessment?.assets || []).map((asset) => [asset.asset_type, asset])), [assessment])

  useEffect(() => {
    let active = true
    const urls = []
    async function load() {
      try {
        const response = await api.get(`/assessments/${encodeURIComponent(assessmentId)}`)
        if (!active) return
        setAssessment(response.assessment)
        const available = response.assessment.assets || []
        const loaded = {}
        const errors = []
        await Promise.all(available.map(async (asset) => {
          try { const url = await api.getAssetUrl(asset.url); urls.push(url); loaded[asset.asset_type] = url }
          catch { errors.push(asset.asset_type) }
        }))
        if (active) { setAssetUrls(loaded); setAssetErrors(errors) }
      } catch (failure) { if (active) setError(failure.message) }
      finally { if (active) setBusy(false) }
    }
    load()
    return () => { active = false; urls.forEach((url) => URL.revokeObjectURL(url)) }
  }, [assessmentId])

  function resetView() { setZoom(1); setPan({ x: 0, y: 0 }) }
  function startDrag(event) {
    if (zoom <= 1) return
    event.currentTarget.setPointerCapture(event.pointerId)
    dragStart.current = { pointerX: event.clientX, pointerY: event.clientY, x: pan.x, y: pan.y }
    setDragging(true)
  }
  function moveDrag(event) {
    if (!dragStart.current) return
    setPan({ x: dragStart.current.x + event.clientX - dragStart.current.pointerX, y: dragStart.current.y + event.clientY - dragStart.current.pointerY })
  }
  function endDrag() { dragStart.current = null; setDragging(false) }
  async function openFullscreen() {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await viewportRef.current?.requestFullscreen?.()
    setFullscreen(Boolean(document.fullscreenElement))
  }
  function zoomBy(amount) { setZoom((current) => Math.min(4, Math.max(1, Number((current + amount).toFixed(2))))) }
  async function downloadReport() {
    setReportError('')
    try {
      const { saveBlob } = await import('../api/client')
      saveBlob(await api.downloadReport(assessment.id), `mdds-brain-${assessment.id}.pdf`)
    } catch (failure) { setReportError(failure.message) }
  }

  if (busy) return <LoadingState label="Loading private MRI assessment…" />
  if (error) return <MotionPage><InlineError>{error}</InlineError><Link className="button button-secondary" to="/history">Back to history</Link></MotionPage>
  if (!assessment) return null
  const scores = assessment.result?.class_scores || {}
  const segmentation = assessment.result?.segmentation || {}
  const gradcamAvailable = assessment.explanation?.status === 'available' && Boolean(assetUrls.gradcam_overlay)
  const segmentationAvailable = segmentation.status === 'available' && Boolean(assetUrls.segmentation_overlay)
  const viewAsset = assetUrls[activeView]
  const activeLabel = views.find(([key]) => key === activeView)?.[1] || 'Original'

  return <MotionPage className="viewer-page">
    <PageHeading eyebrow="BRAIN MRI · SAVED ASSESSMENT" title="Interactive MRI viewer" description={`Analysis completed ${new Date(assessment.created_at).toLocaleString()}`} action={<Link className="quiet-link" to={`/results/${assessment.id}`}><ArrowLeft size={15} /> Result summary</Link>} />
    {reportError && <InlineError>{reportError}</InlineError>}
    {assetErrors.length > 0 && <Notice tone="warning">Some private image assets could not be loaded. Successful classification data remains available.</Notice>}
    <div className="viewer-layout"><section className="viewer-main"><Card className="viewer-card"><div className="viewer-toolbar"><div className="viewer-view-tabs" role="tablist" aria-label="MRI image view">{views.map(([key, label]) => {
      const available = Boolean(assetUrls[key]) && (key === 'original' || key === 'mask' ? true : key.startsWith('gradcam') ? gradcamAvailable : segmentationAvailable)
      const restricted = isNoTumor && (key === 'mask' || key.startsWith('segmentation'))
      return <button role="tab" aria-selected={activeView === key} disabled={!available || restricted} key={key} onClick={() => setActiveView(key)} title={restricted ? 'Segmentation is not displayed for a no-tumor class prediction.' : !available ? 'This visualization is not available for this assessment.' : ''}>{label}</button>
    })}</div><div className="viewer-tools"><button className="icon-button" aria-label="Zoom out" onClick={() => zoomBy(-0.25)} disabled={zoom <= 1}><Minus size={16} /></button><span>{Math.round(zoom * 100)}%</span><button className="icon-button" aria-label="Zoom in" onClick={() => zoomBy(0.25)} disabled={zoom >= 4}><Plus size={16} /></button><button className="icon-button" aria-label="Reset view" onClick={resetView}><RotateCcw size={16} /></button><button className="icon-button" aria-label={fullscreen ? 'Exit full screen' : 'Full screen'} onClick={openFullscreen}><Expand size={16} /></button></div></div>
      <div className="viewer-canvas-wrap" ref={viewportRef}><div className={`viewer-canvas ${dragging ? 'viewer-grabbing' : zoom > 1 ? 'viewer-zoomed' : ''}`} onPointerDown={startDrag} onPointerMove={moveDrag} onPointerUp={endDrag} onPointerCancel={endDrag} onDoubleClick={() => zoomBy(zoom > 1 ? -0.25 : 0.5)}>
        {viewAsset ? <>
          {(activeView === 'segmentation_overlay' || activeView === 'gradcam_overlay') && assetUrls.original && <img className="viewer-image viewer-image-base" src={assetUrls.original} alt="Original MRI beneath the selected overlay" draggable="false" style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }} />}
          <img className={`viewer-image ${activeView === 'segmentation_overlay' || activeView === 'gradcam_overlay' ? 'viewer-image-overlay' : ''}`} src={viewAsset} alt={`${activeLabel} for the saved MRI assessment`} draggable="false" style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`, opacity: activeView === 'segmentation_overlay' || activeView === 'gradcam_overlay' ? opacity / 100 : 1 }} />
        </> : <EmptyState icon={<FileImage size={23} />} title="This image view is unavailable">The backend did not store this visual asset for the selected assessment.</EmptyState>}
        <span className="viewer-image-badge">{activeLabel}</span><span className="viewer-dimension-badge">{assessment.result?.image?.width || assetMap.original?.width || '—'} × {assessment.result?.image?.height || assetMap.original?.height || '—'} px</span>
      </div></div>
      {(activeView === 'segmentation_overlay' || activeView === 'gradcam_overlay') && <div className="opacity-control"><span>Overlay opacity</span><input aria-label="Overlay opacity" type="range" min="15" max="100" value={opacity} onChange={(event) => setOpacity(Number(event.target.value))} /><strong>{opacity}%</strong></div>}
      <div className="viewer-caption"><Move size={15} /><span>Use zoom controls, then drag to pan. Double-click the image to zoom.</span></div>
    </Card>
      <Card className="viewer-notes"><div className="eyebrow">VISUALIZATION GUIDE</div><div className="guide-row"><span className="guide-chip guide-seg" /><div><strong>Segmentation overlay</strong><p>Model-predicted tumor-region research visualization. It is not a ground-truth mask or precise clinical boundary.</p></div></div><div className="guide-row"><span className="guide-chip guide-cam" /><div><strong>Grad-CAM</strong><p>Highlights image regions influencing the classifier. It does not establish tumor location or cause.</p></div></div></Card>
    </section><aside className="viewer-aside"><Card className="prediction-card"><div className="eyebrow">CLASSIFICATION OUTPUT</div><h2>{classLabels[assessment.result?.predicted_class] || 'Model classification'}</h2><StatusBadge tone={assessment.status === 'partial' ? 'warning' : 'neutral'}>{assessment.status === 'partial' ? 'Partial analysis' : 'Analysis complete'}</StatusBadge><div className="score-list">{Object.entries(scores).map(([name, score]) => <div key={name} className={`class-score ${name === assessment.result?.predicted_class ? 'class-score-selected' : ''}`}><span>{name.replace('_', ' ')}</span><strong>{Number(score).toFixed(4)}</strong></div>)}</div><div className="score-footnote">Raw softmax scores · not calibrated diagnostic probabilities</div><hr /><div className="viewer-meta"><div><span>Model</span><strong>EfficientNet-B2</strong></div><div><span>Grad-CAM</span><StatusBadge tone={gradcamAvailable ? 'success' : 'neutral'}>{gradcamAvailable ? 'Available' : 'Unavailable'}</StatusBadge></div><div><span>Segmentation</span><StatusBadge tone={segmentationAvailable ? 'success' : 'neutral'}>{segmentationAvailable ? 'Available' : isNoTumor ? 'Not run by policy' : 'Unavailable'}</StatusBadge></div>{segmentationAvailable && <div><span>Mask threshold</span><strong>{Number(segmentation.threshold).toFixed(2)}</strong></div>}</div></Card>
      {isNoTumor && <Notice tone="warning">Segmentation is not displayed for this class prediction. No-tumor absence behavior is unvalidated; this result does not rule out disease.</Notice>}
      <Card className="viewer-report-card"><div><div className="eyebrow">ASSESSMENT REPORT</div><p>Download the report generated from this saved model version.</p></div><Button variant="secondary" onClick={downloadReport}>Download PDF <ArrowDown size={16} /></Button></Card>
      <div className="viewer-limitations"><ShieldAlert size={17} /><p>Model results are for educational research screening only. Have MRI findings interpreted by a qualified radiologist.</p></div>
    </aside></div>
    <div className="viewer-bottom-nav"><Link className="quiet-link" to="/history"><ChevronLeft size={16} /> All history</Link><Link className="quiet-link" to={`/results/${assessment.id}`}>Result summary <ChevronRight size={16} /></Link></div>
  </MotionPage>
}
