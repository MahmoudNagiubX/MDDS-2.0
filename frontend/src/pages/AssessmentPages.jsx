import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { Activity, ArrowLeft, ArrowRight, Brain, Download, HeartPulse, Info, RefreshCw, ShieldAlert, Stethoscope } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, saveBlob } from '../api/client'
import { Button, Card, EmptyState, Field, InlineError, LoadingState, MotionPage, Notice, PageHeading, StatusBadge } from '../components/common'

const configs = {
  cardiovascular: { endpoint: '/assessments/heart', title: 'Cardiovascular screening', product: 'Heart assessment', description: 'Enter the available measurements and health indicators. The system derives BMI and pulse pressure on the server.', icon: HeartPulse, disclaimer: 'This model classifies a recorded dataset label. Its score is not a calibrated probability or a five- or ten-year risk estimate.' },
  diabetes: { endpoint: '/assessments/diabetes', title: 'Diabetes & Prediabetes Screening', product: 'Diabetes screening', description: 'Answer the survey-based health questions. The positive label combines self-reported prediabetes and diabetes.', icon: Activity, disclaimer: 'This is not a confirmed type 2 diabetes diagnosis. The model score is uncalibrated and based on a cross-sectional self-reported survey.' },
  kidney: { endpoint: '/assessments/kidney', title: 'Chronic kidney disease screening', product: 'Kidney assessment', description: 'Enter only measurements available to you. Blank fields remain missing; do not use zero as a substitute.', icon: Stethoscope, disclaimer: 'The model was trained on a 400-record dataset with substantial missingness and has no external validation. It does not assign CKD stages.' },
}

const labelOverrides = { age_years: 'Age', ap_hi: 'Systolic blood pressure', ap_lo: 'Diastolic blood pressure', gluc: 'Blood glucose', alco: 'Alcohol use', smoke: 'Smoking', active: 'Physical activity', gender: 'Sex recorded in the source dataset', BMI: 'Body mass index (BMI)', Age: 'Age group', Sex: 'Sex category', GenHlth: 'Self-rated general health', MentHlth: 'Days of poor mental health', PhysHlth: 'Days of poor physical health', bp: 'Blood pressure (source unit not specified)', bgr: 'Random blood glucose (source unit not specified)', bu: 'Blood urea (source unit not specified)', sc: 'Serum creatinine (source unit not specified)', hemo: 'Hemoglobin (source unit not specified)', sod: 'Sodium (source unit not specified)', pot: 'Potassium (source unit not specified)' }
const diabetesHints = {
  Age: 'Select the source age band (1 = 18–24, 13 = 80 or older). This is not a literal age.',
  Education: 'Source education category, from 1 (never attended/only kindergarten) to 6 (college graduate).',
  Income: 'Source household income band, from 1 (under $10,000) to 8 ($75,000 or more).',
}
const moduleName = (module) => ({ cardiovascular: 'Cardiovascular', diabetes: 'Diabetes & prediabetes', kidney: 'Kidney disease', brain: 'Brain MRI' }[module] || module)

function InputField({ field, value, onChange, module }) {
  const label = labelOverrides[field.name] || field.label
  const hint = diabetesHints[field.name] || field.help || field.missing_value_policy
  const categories = field.categories
  const isObjectCategories = categories && !Array.isArray(categories)
  const isSelect = Boolean(categories)
  return <Field label={label} hint={hint} required={field.required}>
    {isSelect ? <select name={field.name} value={value} required={field.required} onChange={(event) => onChange(field.name, event.target.value)}><option value="">{module === 'kidney' ? 'Not available / leave blank' : 'Choose an answer'}</option>{(Array.isArray(categories) ? categories.map((item) => [item, item]) : Object.entries(categories)).map(([key, text]) => <option value={key} key={key}>{String(text).replaceAll('_', ' ')}</option>)}</select> : <input name={field.name} type="number" inputMode="decimal" step={module === 'cardiovascular' || module === 'kidney' ? 'any' : '1'} min={field.constraints?.minimum ?? undefined} max={field.constraints?.maximum ?? undefined} required={field.required} value={value} onChange={(event) => onChange(field.name, event.target.value)} />}
  </Field>
}

function groupedFields(fields, module) {
  if (module === 'cardiovascular') {
    const groups = [
      ['Personal measurements', ['age_years', 'gender', 'height', 'weight']],
      ['Blood pressure & health indicators', ['ap_hi', 'ap_lo', 'cholesterol', 'gluc']],
      ['Lifestyle', ['smoke', 'alco', 'active']],
    ]
    return groups.map(([title, names]) => ({ title, fields: fields.filter((field) => names.includes(field.name)) }))
  }
  if (module === 'diabetes') {
    const primary = ['HighBP', 'HighChol', 'CholCheck', 'BMI', 'Smoker', 'Stroke', 'HeartDiseaseorAttack', 'PhysActivity', 'Fruits', 'Veggies', 'HvyAlcoholConsump', 'AnyHealthcare', 'NoDocbcCost', 'GenHlth', 'MentHlth', 'PhysHlth', 'DiffWalk', 'Sex', 'Age', 'Education', 'Income']
    return [{ title: 'Health indicators & history', fields: primary.map((name) => fields.find((field) => field.name === name)).filter(Boolean) }]
  }
  return [
    { title: 'Available measurements', fields: fields.filter((field) => field.type === 'number') },
    { title: 'Urine and medical history', fields: fields.filter((field) => field.type !== 'number') },
  ]
}

export default function AssessmentPages({ module, result = false }) {
  const params = useParams()
  if (result) return <ResultsPage assessmentId={params.assessmentId} />
  return <AssessmentForm module={module} />
}

function AssessmentForm({ module }) {
  const config = configs[module]
  const [schema, setSchema] = useState(null)
  const [values, setValues] = useState({})
  const [error, setError] = useState('')
  const [loadingSchema, setLoadingSchema] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const navigate = useNavigate()
  useEffect(() => {
    let active = true
    api.get('/assessment-schemas').then((response) => { if (active) setSchema(response.schemas[module]) }).catch((failure) => { if (active) setError(failure.message) }).finally(() => { if (active) setLoadingSchema(false) })
    return () => { active = false }
  }, [module])
  const groups = useMemo(() => groupedFields(schema?.fields || [], module), [schema, module])
  const kidneyObserved = module === 'kidney' ? (schema?.fields || []).filter((field) => values[field.name] !== undefined && values[field.name] !== '').length : 0

  function update(name, value) { setValues((current) => ({ ...current, [name]: value })) }
  function makePayload() {
    const payload = {}
    for (const field of schema.fields) {
      const raw = values[field.name] ?? ''
      if (module === 'kidney' && raw === '') { payload[field.name] = null; continue }
      if (raw === '') continue
      const categoricalKidney = module === 'kidney' && (Array.isArray(field.categories) || (field.categories && typeof field.categories === 'object'))
      payload[field.name] = categoricalKidney ? raw : Number(raw)
    }
    return payload
  }
  async function submit(event) {
    event.preventDefault(); setError(''); setSubmitting(true)
    try {
      const response = await api.post(config.endpoint, makePayload())
      navigate(`/results/${response.assessment.id}`)
    } catch (failure) { setError(failure.message) }
    finally { setSubmitting(false) }
  }
  if (loadingSchema) return <LoadingState label="Loading verified assessment requirements…" />
  if (!schema) return <MotionPage><PageHeading eyebrow="ASSESSMENT" title={config.product} /><InlineError>{error || 'The assessment input schema is unavailable.'}</InlineError><Button variant="secondary" onClick={() => window.location.reload()}><RefreshCw size={16} /> Retry</Button></MotionPage>
  const Icon = config.icon
  return <MotionPage>
    <PageHeading eyebrow="SCREENING WORKFLOW" title={config.title} description={config.description} action={<Link to="/history" className="quiet-link"><ArrowLeft size={15} /> Assessment history</Link>} />
    <div className="assessment-layout"><div className="assessment-main"><Card className="assessment-form-card"><div className="form-card-title"><span className="module-icon"><Icon size={20} /></span><div><div className="eyebrow">MODEL INPUTS</div><h2>Assessment details</h2></div></div><form className="assessment-form" onSubmit={submit}>
      <InlineError>{error}</InlineError>{groups.map((group) => <fieldset className="field-group" key={group.title}><legend>{group.title}</legend><div className="field-grid">{group.fields.map((field) => <InputField key={field.name} field={field} value={values[field.name] ?? ''} onChange={update} module={module} />)}</div></fieldset>)}
      {module === 'kidney' && <div className={`completeness-note ${kidneyObserved >= 12 ? 'complete' : ''}`}><Info size={17} /><span>{kidneyObserved} of 24 inputs supplied. At least 12 are needed to run this model. Missing results should not be guessed.</span></div>}
      <div className="assessment-submit"><Button type="submit" loading={submitting} disabled={module === 'kidney' && kidneyObserved < 12}>Run screening <ArrowRight size={17} /></Button><span>Submitting creates a saved assessment in your private history.</span></div>
    </form></Card></div><aside className="assessment-aside"><Card className="aside-card"><div className="aside-symbol"><ShieldAlert size={19} /></div><div className="eyebrow">PLEASE NOTE</div><h3>Screening information only</h3><p>{config.disclaimer}</p><hr /><p className="aside-small">Seek professional care for symptoms or concerns regardless of the result.</p></Card>{schema.limitations?.map((limitation) => <Notice key={limitation}>{limitation}</Notice>)}</aside></div>
  </MotionPage>
}

function ResultsPage({ assessmentId }) {
  const [assessment, setAssessment] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(true)
  const [reportBusy, setReportBusy] = useState(false)
  const navigate = useNavigate()
  useEffect(() => {
    let active = true
    api.get(`/assessments/${encodeURIComponent(assessmentId)}`).then((result) => { if (active) setAssessment(result.assessment) }).catch((failure) => { if (active) setError(failure.message) }).finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [assessmentId])
  async function downloadReport() {
    setReportBusy(true)
    try { saveBlob(await api.downloadReport(assessment.id), `mdds-${assessment.module}-${assessment.id}.pdf`) }
    catch (failure) { setError(failure.message) }
    finally { setReportBusy(false) }
  }
  if (busy) return <LoadingState label="Retrieving your saved result…" />
  if (error && !assessment) return <MotionPage><InlineError>{error}</InlineError><Link className="button button-secondary" to="/history">Back to history</Link></MotionPage>
  if (!assessment) return null
  const brain = assessment.module === 'brain'
  const positive = assessment.result?.classification === 'screen_positive'
  const label = assessment.result?.label || 'Brain MRI classification'
  const title = brain ? (assessment.result.predicted_class === 'no_tumor' ? 'No tumor pattern predicted' : `${assessment.result.predicted_class?.replace('_', ' ')} pattern predicted`) : positive ? 'Screening signal detected' : 'No screening signal detected'
  const shap = assessment.explanation?.features || []
  const chartData = [...shap].reverse().map((item) => ({ ...item, feature: item.display_name || item.name }))
  return <MotionPage>
    <PageHeading eyebrow={`${moduleName(assessment.module).toUpperCase()} · SAVED RESULT`} title="Assessment result" description={`Completed ${new Date(assessment.created_at).toLocaleString()} · Model ${assessment.model?.version || assessment.model?.id}`} action={<Button variant="secondary" loading={reportBusy} onClick={downloadReport}><Download size={16} /> Download report</Button>} />
    {error && <InlineError>{error}</InlineError>}
    <Card className={`result-hero ${brain ? 'result-hero-brain' : positive ? 'result-positive' : 'result-negative'}`}><div className="result-hero-symbol">{brain ? <Brain size={25} /> : positive ? <Activity size={24} /> : <ShieldAlert size={24} />}</div><div className="result-hero-copy"><div className="eyebrow">{label}</div><h2>{title}</h2><p>{brain ? 'This model pattern is a research output and needs professional interpretation.' : 'This screening classification is an educational model output, not a clinical diagnosis.'}</p></div><div className="score-box"><span>{brain ? 'Predicted class score' : 'Raw model score'}</span><strong>{Number(assessment.result?.model_score || 0).toFixed(3)}</strong><small>{brain ? 'Uncalibrated softmax score' : 'Uncalibrated · not disease probability'}</small></div></Card>
    <div className="result-grid"><Card className="result-panel"><div className="eyebrow">MODEL DETAILS</div><h3>How to read this result</h3><div className="detail-list"><div><span>Module</span><strong>{moduleName(assessment.module)}</strong></div><div><span>Model version</span><strong>{assessment.model?.version || assessment.model?.id}</strong></div>{assessment.result?.decision_threshold != null && <div><span>Operating threshold</span><strong>{Number(assessment.result.decision_threshold).toFixed(4)}</strong></div>}<div><span>Calibration</span><strong>{assessment.result?.calibrated ? 'Calibrated' : 'Not calibrated'}</strong></div><div><span>Assessment status</span><StatusBadge tone={assessment.status === 'partial' ? 'warning' : 'neutral'}>{assessment.status}</StatusBadge></div></div></Card>
      <Card className="result-panel shap-panel"><div className="panel-heading"><div><div className="eyebrow">LOCAL MODEL EXPLANATION</div><h3>Feature contributions</h3></div><span className="explain-badge">SHAP</span></div>{shap.length ? <><p className="chart-subtitle">Signed contributions to the model's positive-class raw margin. They show model influence, not causes.</p><div className="shap-chart"><ResponsiveContainer width="100%" height={Math.max(220, chartData.length * 46)}><BarChart data={chartData} layout="vertical" margin={{ top: 5, right: 14, bottom: 10, left: 8 }}><CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="var(--line)" /><XAxis type="number" tick={{ fill: 'var(--muted)', fontSize: 11 }} axisLine={false} tickLine={false} /><YAxis type="category" dataKey="feature" width={148} tick={{ fill: 'var(--text)', fontSize: 11 }} axisLine={false} tickLine={false} /><Tooltip contentStyle={{ background: 'var(--surface)', border: '1px solid var(--line)', borderRadius: 10, color: 'var(--text)' }} formatter={(value, _name, item) => [`${Number(value).toFixed(4)} · ${item.payload.direction?.replaceAll('_', ' ')}`, 'Raw-margin contribution']} /><Bar dataKey="contribution" radius={[0, 4, 4, 0]}>{chartData.map((item) => <Cell key={item.name} fill={item.contribution >= 0 ? '#ef233c' : '#7c8197'} />)}</Bar></BarChart></ResponsiveContainer></div><div className="chart-legend-note"><span className="legend-dot positive" /> increases score <span className="legend-dot negative" /> decreases score</div></> : <EmptyState icon={<Info size={22} />} title="Explanation unavailable">No local feature-contribution values were stored for this assessment.</EmptyState>}</Card>
    </div>
    {brain && <BrainResultAssets assessment={assessment} />}
    <Card className="limitations-card"><div className="limitation-heading"><ShieldAlert size={18} /><div><div className="eyebrow">IMPORTANT LIMITATIONS</div><h3>Use this result in context</h3></div></div><ul>{(assessment.limitations || []).map((item, index) => <li key={index}>{item}</li>)}</ul></Card>
    {assessment.result?.next_steps?.length > 0 && <Card className="next-steps-card"><div className="eyebrow">GENERAL NEXT STEPS</div><ul>{assessment.result.next_steps.map((item, index) => <li key={index}>{item}</li>)}</ul></Card>}
    <div className="result-actions"><Link className="button button-secondary" to="/history"><ArrowLeft size={16} /> View history</Link>{brain ? <Link className="button button-primary" to={`/assessments/brain/${assessment.id}/viewer`}>Open MRI viewer <ArrowRight size={16} /></Link> : <Button onClick={() => navigate(assessment.module === 'cardiovascular' ? '/assessments/heart' : `/assessments/${assessment.module}`)}>Start a new assessment <ArrowRight size={16} /></Button>}</div>
  </MotionPage>
}

function BrainResultAssets({ assessment }) {
  const assets = assessment.assets || []
  return <Card className="result-panel brain-assets-panel"><div className="panel-heading"><div><div className="eyebrow">MRI VISUAL EXPLANATIONS</div><h3>Available image views</h3></div><Link className="quiet-link" to={`/assessments/brain/${assessment.id}/viewer`}>Open viewer <ArrowRight size={15} /></Link></div><div className="asset-status-grid">{['original', 'gradcam_overlay', 'segmentation_overlay'].map((assetType) => <div className="asset-status" key={assetType}><span>{assetType.replaceAll('_', ' ')}</span><StatusBadge tone={assets.some((asset) => asset.asset_type === assetType) ? 'success' : 'neutral'}>{assets.some((asset) => asset.asset_type === assetType) ? 'Available' : 'Not available'}</StatusBadge></div>)}</div>{assessment.result?.predicted_class === 'no_tumor' && <Notice>A no-tumor classification does not rule out disease. Segmentation absence behavior has not been validated.</Notice>}</Card>
}
