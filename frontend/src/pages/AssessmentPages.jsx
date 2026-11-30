import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { Check, Activity, AlertCircle, ArrowLeft, ArrowRight, BookmarkCheck, Download, HeartPulse, Info, MessageSquareText, RefreshCw, RotateCcw, Stethoscope } from 'lucide-react'
import { api, saveBlob } from '../api/client'
import {
  Button,
  Card,
  Field,
  InlineError,
  LoadingState,
  MotionPage,
  PageHeading,
  StatusBadge,
} from '../components/common'
import { BannerOrganMotion, HeartbeatAtmosphere, useHeartbeatMotionState } from '../components/HeartbeatVisual'
import { organFor } from '../components/organs'

const configs = {
  cardiovascular: {
    endpoint: '/assessments/heart',
    route: '/assessments/heart',
    eyebrow: 'CARDIOVASCULAR · SCREENING MODEL',
    title: 'Cardiovascular assessment',
    product: 'Heart assessment',
    description:
      'Screens for the dataset cardiovascular label — not a diagnosis or 10-year risk score.',
    icon: HeartPulse,
    multiStep: false,
    groups: [
      { title: 'Profile', fields: ['age_years', 'gender', 'height', 'weight'] },
      { title: 'Vitals', fields: ['ap_hi', 'ap_lo', 'cholesterol', 'gluc'] },
      { title: 'Lifestyle', fields: ['smoke', 'alco', 'active'] },
    ],
  },
  diabetes: {
    endpoint: '/assessments/diabetes',
    route: '/assessments/diabetes',
    eyebrow: 'DIABETES · SCREENING MODEL',
    title: 'Diabetes screening',
    product: 'Diabetes screening',
    description:
      'Survey-based screening for diabetes and prediabetes — not a blood test or diagnosis.',
    icon: Activity,
    multiStep: true,
    groups: [
      { title: 'Profile', subtitle: 'Survey profile and demographics', fields: ['Sex', 'Age', 'BMI', 'Education', 'Income'] },
      {
        title: 'Health history',
        subtitle: 'Conditions and recent health status',
        fields: [
          'HighBP',
          'HighChol',
          'CholCheck',
          'Stroke',
          'HeartDiseaseorAttack',
          'DiffWalk',
          'GenHlth',
          'MentHlth',
          'PhysHlth',
        ],
      },
      {
        title: 'Lifestyle & access',
        subtitle: 'Daily habits and healthcare access',
        fields: [
          'Smoker',
          'PhysActivity',
          'Fruits',
          'Veggies',
          'HvyAlcoholConsump',
          'AnyHealthcare',
          'NoDocbcCost',
        ],
      },
    ],
  },
  kidney: {
    endpoint: '/assessments/kidney',
    route: '/assessments/kidney',
    eyebrow: 'KIDNEY · SCREENING MODEL',
    title: 'Kidney health assessment',
    product: 'Kidney assessment',
    description:
      'Screens using available blood, urine, and clinical inputs; leave unknown values blank.',
    icon: Stethoscope,
    multiStep: true,
    groups: [
      { title: 'Profile & vitals', subtitle: 'Leave unavailable values blank', fields: ['age', 'bp'] },
      { title: 'Urine tests', subtitle: 'Recent urinalysis values, if available', fields: ['sg', 'al', 'su', 'rbc', 'pc', 'pcc', 'ba'] },
      { title: 'Blood tests', subtitle: 'Recent lab panel values, if available', fields: ['sc', 'bu', 'hemo', 'bgr', 'sod', 'pot', 'pcv', 'wc', 'rc'] },
      { title: 'Medical history', subtitle: 'Recorded conditions and symptoms', fields: ['htn', 'dm', 'cad', 'appet', 'pe', 'ane'] },
    ],
  },
}

const resultInputKeys = {
  cardiovascular: new Set(['age_years', 'ap_hi', 'ap_lo', 'bmi', 'cholesterol', 'gluc']),
  diabetes: new Set(['bmi', 'highbp', 'highchol', 'cholcheck', 'genhlth', 'heartdiseaseorattack', 'physactivity']),
  kidney: new Set(['sc', 'bu', 'hemo', 'pcv', 'bgr', 'bp', 'sg', 'al']),
}
const hiddenDiabetesExplanationKeys = new Set(['age', 'sex', 'education', 'income'])

const brainClasses = new Set(['glioma', 'meningioma', 'pituitary', 'no_tumor'])

function normalizeResultInputKey(key) {
  return String(key || '').toLowerCase().replace(/[^a-z0-9]/g, '')
}

function hasValidBrainScores(result) {
  const scores = result?.class_scores
  if (!scores || typeof scores !== 'object' || Array.isArray(scores)) return true
  const entries = Object.entries(scores)
  if (entries.length !== brainClasses.size || entries.some(([key, value]) => !brainClasses.has(key))) return false
  const values = entries.map(([, value]) => Number(value))
  if (values.some((value) => !Number.isFinite(value) || value < 0 || value > 1)) return false
  if (Math.abs(values.reduce((sum, value) => sum + value, 0) - 1) > 1e-3) return false

  const predictedClass = result.predicted_class
  const predictedScore = Number(scores[predictedClass])
  const modelScore = result.model_score == null ? null : Number(result.model_score)
  return (
    Number.isFinite(predictedScore) &&
    entries.every(([, value]) => predictedScore >= Number(value)) &&
    (modelScore == null || (Number.isFinite(modelScore) && Math.abs(predictedScore - modelScore) <= 1e-6))
  )
}

const labelOverrides = {
  age_years: 'Age',
  ap_hi: 'Systolic blood pressure',
  ap_lo: 'Diastolic blood pressure',
  cholesterol: 'Cholesterol category',
  gluc: 'Glucose category',
  alco: 'Alcohol use',
  smoke: 'Smoking',
  active: 'Physical activity',
  gender: 'Sex recorded in training data',
  BMI: 'Body mass index (BMI)',
  Age: 'Age group',
  Sex: 'Sex category',
  Education: 'Highest education level',
  Income: 'Household income bracket',
  GenHlth: 'Self-rated general health',
  MentHlth: 'Days of poor mental health',
  PhysHlth: 'Days of poor physical health',
  bp: 'Blood pressure (source unit not specified)',
  bgr: 'Random blood glucose (source unit not specified)',
  bu: 'Blood urea (source unit not specified)',
  sc: 'Serum creatinine (source unit not specified)',
  hemo: 'Hemoglobin (source unit not specified)',
  sod: 'Sodium (source unit not specified)',
  pot: 'Potassium (source unit not specified)',
}

const derivedFeatureLabels = {
  bmi: 'Body mass index (derived)',
  derived_bmi: 'Body mass index (derived)',
  bmi_derived: 'Body mass index (derived)',
  pulse_pressure: 'Pulse pressure (derived)',
  derived_pulse_pressure: 'Pulse pressure (derived)',
  pulse_pressure_derived: 'Pulse pressure (derived)',
  pp: 'Pulse pressure (derived)',
}

const derivedFeatureUnits = {
  bmi: 'kg/m²',
  derived_bmi: 'kg/m²',
  bmi_derived: 'kg/m²',
  pulse_pressure: 'mmHg',
  derived_pulse_pressure: 'mmHg',
  pulse_pressure_derived: 'mmHg',
  pp: 'mmHg',
}

const fieldUnits = {
  cardiovascular: {
    age_years: 'years',
    height: 'cm',
    weight: 'kg',
    ap_hi: 'mmHg',
    ap_lo: 'mmHg',
  },
  diabetes: {
    BMI: 'kg/m²',
    MentHlth: 'of last 30',
    PhysHlth: 'of last 30',
  },
  kidney: {
    age: 'years',
  },
}

const diabetesHints = {
  Age: 'Select the source age band (1 = 18–24, 13 = 80 or older). This is not a literal age.',
  Education: 'Source education category, from 1 (never attended/only kindergarten) to 6 (college graduate).',
  Income: 'Source household income band, from 1 (under $10,000) to 8 ($75,000 or more).',
  MentHlth: 'Days of stress, depression, or emotional trouble in the past 30 days (0–30).',
  PhysHlth: 'Days of physical illness or injury in the past 30 days (0–30).',
  HvyAlcoholConsump: 'Men >14 or women >7 drinks per week.',
}

const moduleName = (module) =>
  ({
    cardiovascular: 'Cardiovascular',
    diabetes: 'Diabetes & prediabetes',
    kidney: 'Kidney disease',
    brain: 'Brain MRI',
  }[module] || module)

function sentenceCase(text) {
  const str = String(text || '').trim()
  if (!str) return ''
  return str.charAt(0).toUpperCase() + str.slice(1)
}

function formatCategoryText(text) {
  const spaced = String(text).replaceAll('_', ' ').replace(/^notpresent$/i, 'not present')
  return spaced.charAt(0).toUpperCase() + spaced.slice(1)
}

function getFieldEntries(field) {
  const categories = field?.categories
  if (!categories) return []
  if (Array.isArray(categories)) {
    return categories.map((item) => [String(item), formatCategoryText(item)])
  }
  if (typeof categories === 'object') {
    return Object.entries(categories).map(([key, text]) => [String(key), formatCategoryText(text)])
  }
  return []
}

function getFieldLabel(field) {
  return labelOverrides[field.name] || sentenceCase(field.label || field.name)
}

function getFieldUnit(field, module) {
  return field.unit || fieldUnits[module]?.[field.name] || ''
}

function normalizeTextForComparison(text) {
  return String(text || '')
    .toLowerCase()
    .replace(/\([^)]*\)/g, ' ')
    .replace(/^(measured|recorded|self-rated|self-reported|reported|patient|current)\s+/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
}

function getFieldHint(field, label, isSegmented, isCategorical) {
  if (diabetesHints[field.name]) return diabetesHints[field.name]
  if (field.name === 'GenHlth' && !isCategorical) return 'Scale 1 (excellent) to 5 (poor).'
  const rawHelp = typeof field.help === 'string' ? field.help.trim() : ''
  if (!rawHelp) return ''

  // Omit dev-facing policy/implementation strings and raw numeric encodings.
  if (
    /\bkeep\s+nan\b|\bcatboost\b|divided\s+by\s+365\.25|source\s+age\s+in\s+days|encoded\s+as|dataset\s+encodes/i.test(
      rawHelp
    )
  ) {
    return ''
  }
  if (/\b\d+\s*=\s*[a-z0-9]/i.test(rawHelp)) {
    return ''
  }

  const normHelp = normalizeTextForComparison(rawHelp)
  const normLabel = normalizeTextForComparison(label)
  const normRawLabel = normalizeTextForComparison(field.label)
  if (!normHelp || normHelp === normLabel || normHelp === normRawLabel) {
    return ''
  }
  if (normLabel.length >= 6 && (normLabel.includes(normHelp) || normHelp.includes(normLabel))) {
    // Allow genuine extra context (e.g. timing/test notes) even if it mentions the label.
    if (normHelp.length <= normLabel.length + 12) return ''
  }
  if (isSegmented && /^(yes\s+or\s+no|no\s+or\s+yes|female\s+or\s+male|true\s+or\s+false)$/i.test(normHelp)) {
    return ''
  }

  return rawHelp
}

function groupedFields(fields, module) {
  const configGroups = configs[module]?.groups || []
  const byName = new Map(fields.map((field) => [field.name, field]))
  const assigned = new Set()
  const result = []

  for (const group of configGroups) {
    const matched = group.fields.map((name) => byName.get(name)).filter(Boolean)
    matched.forEach((field) => assigned.add(field.name))
    if (matched.length > 0) {
      result.push({ ...group, fields: matched })
    }
  }

  const remaining = fields.filter((field) => !assigned.has(field.name))
  if (remaining.length > 0) {
    result.push({
      title: 'Additional inputs',
      fields: remaining,
    })
  }
  return result
}

function validateField(field, rawValue, module) {
  const raw = rawValue == null ? '' : String(rawValue)
  const label = getFieldLabel(field)
  const entries = getFieldEntries(field)
  const isCategorical = entries.length > 0

  if (raw.trim() === '') {
    if (!field.required) return ''
    return isCategorical ? `Choose ${label.toLowerCase()}.` : `Enter ${label.toLowerCase()}.`
  }

  if (isCategorical) {
    const validKeys = new Set(entries.map(([key]) => key))
    if (!validKeys.has(raw)) {
      return `Choose a valid option for ${label.toLowerCase()}.`
    }
    return ''
  }

  const num = Number(raw)
  if (!Number.isFinite(num)) {
    return 'Enter a valid number.'
  }

  const mustBeInteger =
    field.type === 'integer' || Boolean(field.constraints?.integer) || module === 'diabetes'
  if (mustBeInteger && !Number.isInteger(num)) {
    return 'Enter a whole number.'
  }

  const c = field.constraints || {}
  if (c.minimum != null && num < c.minimum) {
    return c.maximum != null
      ? `Enter a value between ${c.minimum} and ${c.maximum}.`
      : `Must be at least ${c.minimum}.`
  }
  if (c.maximum != null && num > c.maximum) {
    return c.minimum != null
      ? `Enter a value between ${c.minimum} and ${c.maximum}.`
      : `Must be ${c.maximum} or less.`
  }
  if (c.exclusiveMinimum != null && num <= c.exclusiveMinimum) {
    return `Must be greater than ${c.exclusiveMinimum}.`
  }
  if (c.exclusiveMaximum != null && num >= c.exclusiveMaximum) {
    return `Must be less than ${c.exclusiveMaximum}.`
  }

  return ''
}

function SegmentedGroup({ id, name, options, value, required, onChange, ...ariaProps }) {
  return (
    <div id={id} role="group" className="segmented-control" data-field={name} {...ariaProps}>
      {options.map(([key, text]) => {
        const selected = String(value) === String(key)
        return (
          <button
            key={key}
            type="button"
            className={`segmented-btn ${selected ? 'is-selected' : ''}`}
            data-value={key}
            aria-pressed={selected}
            onClick={() => onChange(name, selected && !required ? '' : key)}
          >
            {text}
          </button>
        )
      })}
    </div>
  )
}

function InputField({ field, value, error, onChange, module }) {
  const label = getFieldLabel(field)
  const unit = getFieldUnit(field, module)
  const entries = getFieldEntries(field)
  const isCategorical = entries.length > 0
  const isSegmented = entries.length === 2
  const hint = getFieldHint(field, label, isSegmented, isCategorical)
  const mustBeInteger =
    field.type === 'integer' || Boolean(field.constraints?.integer) || module === 'diabetes'

  return (
    <Field
      label={label}
      hint={hint}
      error={error}
      required={field.required}
      optional={!field.required}
      unit={isCategorical ? '' : unit}
      group={isSegmented}
    >
      {isSegmented ? (
        <SegmentedGroup
          name={field.name}
          options={entries}
          value={value}
          required={field.required}
          onChange={onChange}
        />
      ) : isCategorical ? (
        <select
          name={field.name}
          value={value}
          required={field.required}
          onChange={(event) => onChange(field.name, event.target.value)}
        >
          <option value="">{module === 'kidney' ? 'Not available / leave blank' : 'Select…'}</option>
          {entries.map(([key, text]) => (
            <option value={key} key={key}>
              {text}
            </option>
          ))}
        </select>
      ) : (
        <input
          name={field.name}
          type="number"
          inputMode="decimal"
          step={mustBeInteger ? '1' : 'any'}
          min={field.constraints?.minimum ?? undefined}
          max={field.constraints?.maximum ?? undefined}
          required={field.required}
          value={value}
          onChange={(event) => onChange(field.name, event.target.value)}
        />
      )}
    </Field>
  )
}

export default function AssessmentPages({ module, result = false }) {
  const params = useParams()
  if (result) return <ResultsPage assessmentId={params.assessmentId} />
  return <AssessmentForm module={module} />
}

const AP_LO_ORDER_ERROR = 'Must not exceed systolic blood pressure.'
const BMI_IMPLAUSIBLE_PREFIX = 'Height and weight produce an implausible BMI'

function getCardioCrossFieldErrors(fieldNames, values, schema, existingErrors = {}) {
  const crossErrors = {}
  const nameSet = new Set(fieldNames)

  if (nameSet.has('ap_hi') && nameSet.has('ap_lo') && !existingErrors.ap_hi && !existingErrors.ap_lo) {
    const hiRaw = String(values.ap_hi ?? '').trim()
    const loRaw = String(values.ap_lo ?? '').trim()
    if (hiRaw !== '' && loRaw !== '') {
      const hi = Number(hiRaw)
      const lo = Number(loRaw)
      if (Number.isFinite(hi) && Number.isFinite(lo) && lo > hi) {
        crossErrors.ap_lo = AP_LO_ORDER_ERROR
      }
    }
  }

  if (nameSet.has('height') && nameSet.has('weight') && !existingErrors.height && !existingErrors.weight) {
    const hRaw = String(values.height ?? '').trim()
    const wRaw = String(values.weight ?? '').trim()
    if (hRaw !== '' && wRaw !== '') {
      const height = Number(hRaw)
      const weight = Number(wRaw)
      const bmiBounds = schema?.derived_constraints?.bmi || {}
      const bmiMin = bmiBounds.minimum ?? 12
      const bmiMax = bmiBounds.maximum ?? 80
      if (Number.isFinite(height) && Number.isFinite(weight) && height > 0) {
        const bmi = weight / ((height / 100) ** 2)
        if (bmi < bmiMin || bmi > bmiMax) {
          crossErrors.weight = `${BMI_IMPLAUSIBLE_PREFIX} (${bmiMin}–${bmiMax} kg/m²).`
        }
      }
    }
  }

  return crossErrors
}

function validateFieldList(fields, values, module, schema = null) {
  const errors = {}
  for (const field of fields) {
    const msg = validateField(field, values[field.name] ?? '', module)
    if (msg) {
      errors[field.name] = msg
    }
  }
  if (module === 'cardiovascular') {
    Object.assign(
      errors,
      getCardioCrossFieldErrors(
        fields.map((field) => field.name),
        values,
        schema,
        errors
      )
    )
  }
  const firstInvalid = fields.find((field) => Boolean(errors[field.name]))
  return { errors, firstInvalidName: firstInvalid ? firstInvalid.name : null }
}

function isStepCompleted(step, values, module) {
  const hasAnyValue = step.fields.some((field) => {
    const raw = values[field.name]
    return raw !== undefined && raw !== ''
  })
  if (module === 'kidney') {
    if (!hasAnyValue) return false
    return step.fields.every((field) => validateField(field, values[field.name] ?? '', module) === '')
  }
  return step.fields.every((field) => {
    const raw = values[field.name]
    return raw !== undefined && String(raw).trim() !== '' && validateField(field, raw, module) === ''
  })
}

function StepProgress({ steps, stepIndex, values, module, onSelectStep }) {
  return (
    <div className="step-header">
      <div className="step-header-meta">
        <span className="step-counter tnum">
          Step {stepIndex + 1} of {steps.length}
        </span>
      </div>
      <nav aria-label="Assessment steps">
        <ol className="step-progress">
          {steps.map((step, idx) => {
            const active = idx === stepIndex
            const completed = !active && isStepCompleted(step, values, module)
            return (
              <li key={step.title} className="step-progress-item">
                <button
                  type="button"
                  className={`step-pill ${active ? 'is-active' : ''} ${completed ? 'is-complete' : ''}`}
                  aria-current={active ? 'step' : undefined}
                  onClick={() => onSelectStep(idx)}
                >
                  <span className="step-pill-index tnum" aria-hidden="true">
                    {completed ? <Check size={14} strokeWidth={2.5} /> : idx + 1}
                  </span>
                  <span className="step-pill-label">{step.title}</span>
                </button>
              </li>
            )
          })}
        </ol>
      </nav>
    </div>
  )
}

function AssessmentForm({ module }) {
  const config = configs[module]
  const [schema, setSchema] = useState(null)
  const [values, setValues] = useState({})
  const [fieldErrors, setFieldErrors] = useState({})
  const [stepIndex, setStepIndex] = useState(0)
  const [submitAttempted, setSubmitAttempted] = useState(false)
  const [error, setError] = useState('')
  const [loadingSchema, setLoadingSchema] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const formRef = useRef(null)
  const stepHeadingRef = useRef(null)
  const submitErrorRef = useRef(null)
  const navigate = useNavigate()
  const hasCardiacMotion = module === 'cardiovascular'
  const { pointerX, pointerY, reducedMotion, ref: bannerRef } = useHeartbeatMotionState(undefined, hasCardiacMotion)

  useEffect(() => {
    let active = true
    setLoadingSchema(true)
    setError('')
    setValues({})
    setFieldErrors({})
    setStepIndex(0)
    setSubmitAttempted(false)
    api
      .get('/assessment-schemas')
      .then((response) => {
        if (active) setSchema(response.schemas[module])
      })
      .catch((failure) => {
        if (active) setError(failure.message)
      })
      .finally(() => {
        if (active) setLoadingSchema(false)
      })
    return () => {
      active = false
    }
  }, [module])

  const groups = useMemo(() => groupedFields(schema?.fields || [], module), [schema, module])
  const isMultiStep = Boolean(config.multiStep && groups.length > 1)
  const safeStepIndex = isMultiStep ? Math.min(stepIndex, groups.length - 1) : 0
  const activeStep = groups[safeStepIndex]
  const isLastStep = !isMultiStep || safeStepIndex === groups.length - 1

  const kidneyObserved =
    module === 'kidney'
      ? (schema?.fields || []).filter((field) => values[field.name] !== undefined && values[field.name] !== '').length
      : 0

  function focusField(fieldName) {
    if (!fieldName || !formRef.current) return
    const targetEl = formRef.current.querySelector(
      `[name="${fieldName}"], [data-field="${fieldName}"] button`
    )
    if (targetEl && typeof targetEl.focus === 'function') {
      targetEl.focus()
    }
  }

  function focusStepHeading() {
    requestAnimationFrame(() => {
      stepHeadingRef.current?.focus?.()
    })
  }

  function update(name, value) {
    const nextValues = { ...values, [name]: value }
    setValues(nextValues)
    setError('')
    const isCardioPair = module === 'cardiovascular' && ['ap_hi', 'ap_lo', 'height', 'weight'].includes(name)
    if (submitAttempted || fieldErrors[name] || (isCardioPair && (fieldErrors.ap_lo || fieldErrors.weight))) {
      const targetField = schema?.fields?.find((item) => item.name === name)
      const nextMsg = targetField ? validateField(targetField, value, module) : ''
      setFieldErrors((current) => {
        const copy = { ...current }
        if (nextMsg) copy[name] = nextMsg
        else delete copy[name]
        if (module === 'cardiovascular' && schema?.fields) {
          const baseCopy = { ...copy }
          if (copy.ap_lo === AP_LO_ORDER_ERROR) delete baseCopy.ap_lo
          if (String(copy.weight || '').startsWith(BMI_IMPLAUSIBLE_PREFIX)) delete baseCopy.weight
          const crossErrors = getCardioCrossFieldErrors(
            schema.fields.map((field) => field.name),
            nextValues,
            schema,
            baseCopy
          )
          if (!baseCopy.ap_lo && !crossErrors.ap_lo) delete copy.ap_lo
          if (!baseCopy.weight && !crossErrors.weight) delete copy.weight
          Object.assign(copy, crossErrors)
        }
        return copy
      })
    }
  }

  function clearForm() {
    setValues({})
    setFieldErrors({})
    setStepIndex(0)
    setSubmitAttempted(false)
    setError('')
    if (isMultiStep) focusStepHeading()
  }

  function goToStep(targetIndex) {
    if (!isMultiStep || targetIndex === safeStepIndex || targetIndex < 0 || targetIndex >= groups.length) {
      return
    }
    setError('')

    if (targetIndex < safeStepIndex) {
      setSubmitAttempted(false)
      setStepIndex(targetIndex)
      focusStepHeading()
      return
    }

    // For optional-per-field modules (kidney), validate any entered fields on the current step.
    if (module === 'kidney') {
      const { errors: stepErrors, firstInvalidName } = validateFieldList(activeStep.fields, values, module, schema)
      if (firstInvalidName) {
        setSubmitAttempted(true)
        setFieldErrors((current) => ({ ...current, ...stepErrors }))
        focusField(firstInvalidName)
        return
      }
      setSubmitAttempted(false)
      setStepIndex(targetIndex)
      focusStepHeading()
      return
    }

    // For required modules (diabetes), validate each step from current up to the target step.
    for (let checkIdx = safeStepIndex; checkIdx < targetIndex; checkIdx += 1) {
      const { errors: stepErrors, firstInvalidName } = validateFieldList(groups[checkIdx].fields, values, module, schema)
      if (firstInvalidName) {
        setSubmitAttempted(true)
        setFieldErrors((current) => ({ ...current, ...stepErrors }))
        if (checkIdx !== safeStepIndex) {
          setStepIndex(checkIdx)
          requestAnimationFrame(() => focusField(firstInvalidName))
        } else {
          focusField(firstInvalidName)
        }
        return
      }
    }

    setSubmitAttempted(false)
    setStepIndex(targetIndex)
    focusStepHeading()
  }

  function makePayload() {
    const payload = {}
    for (const field of schema.fields) {
      const raw = values[field.name] ?? ''
      if (module === 'kidney' && raw === '') {
        payload[field.name] = null
        continue
      }
      if (raw === '') continue
      const categoricalKidney =
        module === 'kidney' &&
        (Array.isArray(field.categories) || (field.categories && typeof field.categories === 'object'))
      payload[field.name] = categoricalKidney ? raw : Number(raw)
    }
    return payload
  }

  async function submit(event) {
    event.preventDefault()
    if (isMultiStep && !isLastStep) {
      goToStep(safeStepIndex + 1)
      return
    }

    setError('')
    setSubmitAttempted(true)

    const { errors: nextErrors, firstInvalidName } = validateFieldList(schema.fields, values, module, schema)
    if (firstInvalidName) {
      setFieldErrors(nextErrors)
      if (isMultiStep) {
        const firstInvalidStepIdx = groups.findIndex((group) =>
          group.fields.some((field) => Boolean(nextErrors[field.name]))
        )
        if (firstInvalidStepIdx >= 0 && firstInvalidStepIdx !== safeStepIndex) {
          setStepIndex(firstInvalidStepIdx)
          requestAnimationFrame(() => focusField(firstInvalidName))
          return
        }
      }
      focusField(firstInvalidName)
      return
    }

    if (module === 'kidney' && kidneyObserved < 12) {
      setError('Supply at least 12 of 24 inputs before running this kidney assessment.')
      requestAnimationFrame(() => submitErrorRef.current?.focus())
      return
    }

    setFieldErrors({})
    setSubmitting(true)
    try {
      const response = await api.post(config.endpoint, makePayload())
      navigate(`/results/${response.assessment.id}`)
    } catch (failure) {
      setError(failure.message || 'Could not run assessment. Check your inputs and try again.')
      requestAnimationFrame(() => submitErrorRef.current?.focus())
    } finally {
      setSubmitting(false)
    }
  }

  if (loadingSchema) return <LoadingState label="Loading verified assessment requirements…" />
  if (!schema) {
    return (
      <MotionPage>
        <PageHeading eyebrow="ASSESSMENT" title={config.product} />
        <InlineError>{error || 'The assessment input schema is unavailable.'}</InlineError>
        <Button variant="secondary" onClick={() => window.location.reload()}>
          <RefreshCw size={16} /> Retry
        </Button>
      </MotionPage>
    )
  }

  const OrganIllustration = organFor[module] || organFor.cardiovascular
  const visibleGroups = isMultiStep && activeStep ? [activeStep] : groups
  const visibleFields = visibleGroups.flatMap((group) => group.fields)
  const invalidCount = visibleFields.filter((field) => Boolean(fieldErrors[field.name])).length

  return (
    <MotionPage className="assessment-page">
      <section className="assessment-banner" ref={bannerRef}>
        {hasCardiacMotion && (
          <HeartbeatAtmosphere pointerX={pointerX} pointerY={pointerY} reducedMotion={reducedMotion} subtle />
        )}
        <div className="assessment-banner-copy">
          <div className="eyebrow">{config.eyebrow}</div>
          <h1>{config.title}</h1>
          <p>{config.description}</p>
          <div className="assessment-banner-links">
            <Link to="/history" className="quiet-link">
              <ArrowLeft size={15} /> Assessment history
            </Link>
          </div>
        </div>
        <BannerOrganMotion pointerX={pointerX} pointerY={pointerY} reducedMotion={reducedMotion} active={hasCardiacMotion}>
          <OrganIllustration className="assessment-banner-svg" decorative />
        </BannerOrganMotion>
      </section>

      <Card className="assessment-form-card">
        <form ref={formRef} className="assessment-form" onSubmit={submit} noValidate>
          {isMultiStep && (
            <StepProgress
              steps={groups}
              stepIndex={safeStepIndex}
              values={values}
              module={module}
              onSelectStep={goToStep}
            />
          )}

          {invalidCount > 0 && (
            <div role="alert" className="validation-summary">
              <AlertCircle size={18} aria-hidden="true" />
              <div>
                <strong>
                  {invalidCount} {invalidCount === 1 ? 'field needs' : 'fields need'} attention
                </strong>
                <p>Fix the highlighted fields below before continuing.</p>
              </div>
            </div>
          )}

          {visibleGroups.map((group) => (
            <fieldset className={`field-group ${isMultiStep ? 'is-step-active' : ''}`} key={group.title}>
              <legend
                ref={isMultiStep ? stepHeadingRef : undefined}
                tabIndex={isMultiStep ? -1 : undefined}
                className="field-group-legend"
              >
                {group.title}
              </legend>
              {isMultiStep && group.subtitle && <p className="field-group-sub">{group.subtitle}</p>}
              <div className="field-grid">
                {group.fields.map((field) => (
                  <InputField
                    key={field.name}
                    field={field}
                    value={values[field.name] ?? ''}
                    error={fieldErrors[field.name]}
                    onChange={update}
                    module={module}
                  />
                ))}
              </div>
            </fieldset>
          ))}

          <div ref={submitErrorRef} tabIndex={-1} className="submit-error-anchor">
            <InlineError>{error}</InlineError>
          </div>

          <div className="assessment-submit">
            <div className="assessment-submit-buttons">
              {isMultiStep && (
                <Button
                  type="button"
                  variant="secondary"
                  disabled={safeStepIndex === 0 || submitting}
                  onClick={() => goToStep(safeStepIndex - 1)}
                >
                  <ArrowLeft size={16} aria-hidden="true" /> Back
                </Button>
              )}
              {isLastStep ? (
                <Button
                  key="submit"
                  type="submit"
                  loading={submitting}
                  disabled={module === 'kidney' && kidneyObserved < 12}
                >
                  Run assessment <ArrowRight size={17} aria-hidden="true" />
                </Button>
              ) : (
                <Button key="next" type="button" disabled={submitting} onClick={() => goToStep(safeStepIndex + 1)}>
                  Next <ArrowRight size={17} aria-hidden="true" />
                </Button>
              )}
            </div>
            <Button type="button" variant="outline" onClick={clearForm} disabled={submitting}>
              <RotateCcw size={15} aria-hidden="true" /> Clear
            </Button>
          </div>
        </form>
      </Card>
    </MotionPage>
  )
}

function formatShapContribution(value) {
  const num = Number(value) || 0
  const abs = Math.abs(num)
  const digits = abs > 0 && abs < 0.001 ? 4 : 3
  return `${num >= 0 ? '+' : '−'}${abs.toFixed(digits)}`
}

function formatNumericDisplay(rawValue, key) {
  const num = Number(rawValue)
  if (!Number.isFinite(num)) return String(rawValue)
  const normKey = String(key || '').toLowerCase()
  const rawStr = String(rawValue)
  const decimalDigits = rawStr.includes('.') ? rawStr.split('.')[1].length : 0

  if (normKey.includes('bmi')) {
    return decimalDigits > 1 ? num.toFixed(1) : rawStr
  }
  if (normKey.includes('pulse_pressure') || normKey === 'pp') {
    return decimalDigits > 1 ? String(Number(num.toFixed(1))) : rawStr
  }
  if (decimalDigits > 2) {
    return String(Number(num.toFixed(2)))
  }
  return rawStr
}

function isDerivedKey(key, module) {
  const norm = String(key || '').toLowerCase()
  if (norm === 'bmi') return module === 'cardiovascular'
  if (norm.startsWith('derived_') || norm.endsWith('_derived')) return true
  return norm === 'pulse_pressure' || norm === 'pp'
}

function getReadableFeatureTitle(key, displayName, module, schemaFields) {
  const normKey = String(key || '').toLowerCase()
  if (isDerivedKey(key, module) && derivedFeatureLabels[normKey]) {
    return derivedFeatureLabels[normKey]
  }
  if (labelOverrides[key]) return labelOverrides[key]

  const schemaField = schemaFields?.find((item) => item.name === key)
  if (schemaField?.label) return sentenceCase(schemaField.label)

  if (displayName) {
    const normDisplay = normalizeTextForComparison(displayName)
    const normRawKey = normalizeTextForComparison(String(key).replaceAll('_', ' '))
    if (normDisplay && normDisplay !== normRawKey) return sentenceCase(displayName)
  }

  const spaced = String(key || '').replaceAll('_', ' ').trim()
  return spaced ? spaced.charAt(0).toUpperCase() + spaced.slice(1) : 'Feature'
}

function getFindingHeading({ brain, isFailed, isIndeterminate, positive, assessment }) {
  if (isFailed) return 'Assessment could not be completed'
  if (isIndeterminate) return 'Indeterminate — output withheld'
  if (brain) {
    const cls = assessment.result?.predicted_class
    if (!cls) return 'Brain MRI classification'
    return cls === 'no_tumor' ? 'No tumor pattern predicted' : `${cls.replaceAll('_', ' ')} pattern predicted`
  }
  const byModule = {
    cardiovascular: positive
      ? 'Cardiovascular disease label predicted'
      : 'No cardiovascular disease label predicted',
    diabetes: positive
      ? 'Diabetes/prediabetes survey label predicted'
      : 'No diabetes/prediabetes survey label predicted',
    kidney: positive ? 'CKD dataset label predicted' : 'No CKD dataset label predicted',
  }
  return byModule[assessment.module] || (positive ? 'Screening signal detected' : 'No screening signal detected')
}

function getInterpretationText({ brain, isFailed, isIndeterminate, assessment }) {
  if (isFailed) {
    return (
      assessment.result?.reason ||
      assessment.result?.message ||
      'No screening score was produced for this run. Review your inputs or try again.'
    )
  }
  if (isIndeterminate) {
    return (
      assessment.result?.reason ||
      'This output did not meet reliability requirements for scoring. Review the recorded measurements with a clinician.'
    )
  }
  if (brain) {
    return 'Classifier score across four MRI patterns only; does not exclude other findings.'
  }
  return (
    {
      cardiovascular:
        'Reflects the dataset cardiovascular label rather than 10-year event risk.',
      diabetes:
        'Survey-based screening pattern rather than a blood glucose or HbA1c test.',
      kidney:
        'Screens for the dataset CKD indicator without staging CKD or estimating kidney function.',
    }[assessment.module] ||
    'Model screening output derived from the supplied inputs.'
  )
}

function formatInputEntry(key, rawValue, module, schemaFields, { stripDerivedTag = false } = {}) {
  const normKey = String(key || '').toLowerCase()
  const derived = isDerivedKey(key, module)
  const field = schemaFields?.find((item) => item.name === key)
  let label =
    (derived && derivedFeatureLabels[normKey] ? derivedFeatureLabels[normKey] : null) ||
    labelOverrides[key] ||
    sentenceCase(field?.label || key.replaceAll('_', ' '))

  if (stripDerivedTag) {
    label = label.replace(/\s*\(derived\)$/i, '')
  }

  if (rawValue === '__MISSING__') {
    return { key, label, value: 'Not provided' }
  }

  const entries = field ? getFieldEntries(field) : []
  if (entries.length > 0) {
    const found = entries.find(([k]) => String(k) === String(rawValue))
    return { key, label, value: found ? found[1] : formatCategoryText(rawValue) }
  }

  const formattedNum = formatNumericDisplay(rawValue, key)
  const unit =
    (field ? getFieldUnit(field, module) : '') ||
    fieldUnits[module]?.[key] ||
    (derived ? derivedFeatureUnits[normKey] : '') ||
    ''
  const unitText = unit && unit !== 'of last 30' ? ` ${unit}` : unit === 'of last 30' ? ' days' : ''
  return { key, label, value: `${formattedNum}${unitText}` }
}

function ResultsPage({ assessmentId }) {
  const [assessment, setAssessment] = useState(null)
  const [schemaFields, setSchemaFields] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(true)
  const [reportBusy, setReportBusy] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    let active = true
    setBusy(true)
    setError('')
    api
      .get(`/assessments/${encodeURIComponent(assessmentId)}`)
      .then((result) => {
        if (active) setAssessment(result.assessment)
      })
      .catch((failure) => {
        if (active) setError(failure.message)
      })
      .finally(() => {
        if (active) setBusy(false)
      })
    return () => {
      active = false
    }
  }, [assessmentId])

  useEffect(() => {
    if (!assessment?.module || assessment.module === 'brain') return
    let active = true
    api
      .get('/assessment-schemas')
      .then((response) => {
        if (active) {
          const modSchema = response?.schemas?.[assessment.module]
          setSchemaFields(modSchema?.fields || null)
        }
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [assessment?.module])

  async function downloadReport() {
    setReportBusy(true)
    try {
      saveBlob(await api.downloadReport(assessment.id), `mdds-${assessment.module}-${assessment.id}.pdf`)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setReportBusy(false)
    }
  }

  const rawInputs = assessment?.inputs || assessment?.input_values || null
  const derivedSource =
    assessment?.derived_features ||
    assessment?.derived ||
    assessment?.derived_values ||
    assessment?.result?.derived ||
    assessment?.result?.derived_features ||
    null

  const { enteredEntries, derivedEntries } = useMemo(() => {
    if (!assessment) return { enteredEntries: [], derivedEntries: [] }
    const entered = []
    const derived = []
    const seenDerived = new Set()

    if (rawInputs && typeof rawInputs === 'object') {
      for (const [key, val] of Object.entries(rawInputs)) {
        if (val === null || val === undefined || val === '' || val === '__MISSING__' || Number.isNaN(val)) continue
        if (isDerivedKey(key, assessment.module)) {
          seenDerived.add(String(key).toLowerCase())
          derived.push(formatInputEntry(key, val, assessment.module, schemaFields, { stripDerivedTag: true }))
        } else {
          entered.push(formatInputEntry(key, val, assessment.module, schemaFields))
        }
      }
    }

    if (derivedSource && typeof derivedSource === 'object') {
      for (const [key, val] of Object.entries(derivedSource)) {
        if (val === null || val === undefined || val === '') continue
        const norm = String(key).toLowerCase()
        if (seenDerived.has(norm)) continue
        seenDerived.add(norm)
        derived.push(formatInputEntry(key, val, assessment.module, schemaFields, { stripDerivedTag: true }))
      }
    }

    // Include derived values only returned inside SHAP feature items (e.g., BMI / pulse pressure on cardiovascular).
    const shapItems = assessment.explanation?.features || []
    for (const item of shapItems) {
      if (!item?.name || item.value == null || item.value === '') continue
      const norm = String(item.name).toLowerCase()
      if (!isDerivedKey(item.name, assessment.module) || seenDerived.has(norm)) continue
      seenDerived.add(norm)
      derived.push(
        formatInputEntry(item.name, item.value, assessment.module, schemaFields, { stripDerivedTag: true })
      )
    }

    return { enteredEntries: entered, derivedEntries: derived }
  }, [assessment, rawInputs, derivedSource, schemaFields])

  if (busy) return <LoadingState label="Retrieving your saved result…" />
  if (error && !assessment) {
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

  const brain = assessment.module === 'brain'
  const status = assessment.status || 'completed'
  const classification = assessment.result?.classification
  const isFailed = status === 'failed' || classification === 'failed'
  const positive = classification === 'screen_positive'
  const rawScore = assessment.result?.model_score
  const numericScore = rawScore == null || rawScore === '' ? Number.NaN : Number(rawScore)
  const hasNumericScore = Number.isFinite(numericScore) && numericScore >= 0 && numericScore <= 1
  const score = hasNumericScore ? numericScore : null
  const clampedScore = score != null ? Math.min(1, Math.max(0, score)) : 0
  const rawThreshold = assessment.result?.decision_threshold
  const numericThreshold = rawThreshold == null || rawThreshold === '' ? Number.NaN : Number(rawThreshold)
  const hasValidThreshold = Number.isFinite(numericThreshold) && numericThreshold >= 0 && numericThreshold <= 1
  const threshold = hasValidThreshold ? numericThreshold : null
  const knownTabularClass = classification === 'screen_positive' || classification === 'screen_negative'
  const knownBrainClass = brainClasses.has(assessment.result?.predicted_class)
  const hasClassScores = Boolean(assessment.result?.class_scores)
  const thresholdMismatch =
    !brain &&
    knownTabularClass &&
    hasNumericScore &&
    hasValidThreshold &&
    (numericScore >= numericThreshold) !== (classification === 'screen_positive')
  const invalidTabularOutput =
    !brain &&
    (!knownTabularClass || !hasNumericScore || (rawThreshold != null && !hasValidThreshold) || thresholdMismatch)
  const invalidBrainOutput =
    brain &&
    (!knownBrainClass ||
      (rawScore != null && !hasNumericScore) ||
      (hasClassScores && !hasValidBrainScores(assessment.result)))
  const isIndeterminate =
    !isFailed &&
    (status === 'indeterminate' ||
      classification === 'indeterminate' ||
      invalidTabularOutput ||
      invalidBrainOutput)

  const shap = !isFailed && !isIndeterminate && Array.isArray(assessment.explanation?.features)
    ? assessment.explanation.features
        .filter((item) => item?.contribution != null && Number.isFinite(Number(item.contribution)))
        .filter(
          (item) =>
            assessment.module !== 'diabetes' ||
            !hiddenDiabetesExplanationKeys.has(normalizeResultInputKey(item.name)),
        )
        .sort((a, b) => Math.abs(Number(b.contribution)) - Math.abs(Number(a.contribution)))
        .slice(0, 5)
    : []
  const maxAbsShap = Math.max(...shap.map((item) => Math.abs(Number(item.contribution) || 0)), 0.0001)

  const moduleConfig = configs[assessment.module]
  const backRoute = brain ? '/assessments/brain' : moduleConfig?.route || '/assessments/heart'
  const backLabel = brain ? 'Brain MRI' : moduleConfig?.title || moduleName(assessment.module)
  const OrganIllustration = organFor[assessment.module] || organFor.cardiovascular

  const statusTone = isFailed ? 'danger' : isIndeterminate || status === 'partial' ? 'indigo' : 'neutral'
  const findingTone = isFailed || isIndeterminate ? 'indeterminate' : brain ? 'brain' : positive ? 'positive' : 'negative'
  const findingTitle = getFindingHeading({ brain, isFailed, isIndeterminate, positive, assessment })
  const interpretation = getInterpretationText({ brain, isFailed, isIndeterminate, assessment })
  const nextStepText = isFailed
    ? null
    : assessment.result?.next_steps?.find(Boolean) ||
      (brain
        ? 'Share this scan and summary with a neurologist or radiologist.'
        : 'Share this output with a clinician.')

  const visibleInputKeys = resultInputKeys[assessment.module] || new Set()
  const relevantInputEntries = [...enteredEntries, ...derivedEntries].filter((item) =>
    visibleInputKeys.has(normalizeResultInputKey(item.key))
  )

  return (
    <MotionPage className="result-page">
      <header className="result-header">
        <div className="result-header-copy">
          <nav className="result-breadcrumb" aria-label="Breadcrumb">
            <Link to={backRoute}>{backLabel}</Link>
            <span aria-hidden="true">/</span>
            <span>Result</span>
          </nav>
          <h1>Assessment result</h1>
          <p className="result-meta-line">
            {moduleName(assessment.module)} · Completed {new Date(assessment.created_at).toLocaleString()}
          </p>
        </div>
        <div className="result-header-actions">
          <StatusBadge tone={statusTone}>{isIndeterminate && status === 'completed' ? 'Indeterminate' : status}</StatusBadge>
          <Button variant="secondary" loading={reportBusy} onClick={downloadReport}>
            <Download size={16} /> Download report
          </Button>
        </div>
      </header>

      {error && <InlineError>{error}</InlineError>}

      <div className="result-top-grid">
        <Card className={`result-finding-card result-finding-${findingTone}`}>
          <div className="result-finding-watermark" aria-hidden="true">
            <OrganIllustration decorative />
          </div>

          <div className="result-finding-head">
            <div className="eyebrow">MODEL FINDING</div>
          </div>

          <h2 className="result-finding-title">{findingTitle}</h2>

          {!isFailed && !isIndeterminate && score != null ? (
            <div className="result-score-block">
              <div className="result-score-row">
                <strong className="result-score-value tnum">{score.toFixed(3)}</strong>
                <span className="result-score-badge">
                  {brain
                    ? 'Predicted class score (uncalibrated)'
                    : assessment.result?.calibrated
                      ? 'Model score (calibrated)'
                      : 'Model score (uncalibrated)'}
                </span>
              </div>
              {!brain && (
                <div className="score-scale-wrap">
                  <div
                    className="score-scale-track"
                    role="meter"
                    aria-valuemin={0}
                    aria-valuemax={1}
                    aria-valuenow={clampedScore}
                    aria-label={assessment.result?.calibrated ? 'Model score on a 0 to 1 scale' : 'Uncalibrated model score on a 0 to 1 scale'}
                  >
                    {threshold != null && threshold >= 0 && threshold <= 1 && (
                      <span
                        className="score-scale-threshold"
                        style={{ left: `${threshold * 100}%` }}
                        title={`Operating threshold ${threshold.toFixed(4)}`}
                      />
                    )}
                    <span className="score-scale-marker" style={{ left: `${clampedScore * 100}%` }} />
                  </div>
                  <div className="score-scale-labels tnum">
                    <span>0</span>
                    {threshold != null && <span>Threshold {threshold.toFixed(2)}</span>}
                    <span>1</span>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="no-score-callout" role="status">
              <Info size={18} aria-hidden="true" />
              <div>
                <strong>No score shown</strong>
                <p>
                  {assessment.result?.reason ||
                    (isFailed
                      ? 'The assessment could not complete and no score was generated.'
                      : 'The model could not produce a reliable score for these inputs.')}
                </p>
              </div>
            </div>
          )}

          <p className="result-interpretation">{interpretation}</p>
          {nextStepText && (
            <p className="result-next-step">
              <strong>Next step:</strong> {nextStepText}
            </p>
          )}
        </Card>

        <Card className="result-panel shap-panel">
          <div className="panel-heading">
            <div>
              <div className="eyebrow">LOCAL MODEL EXPLANATION</div>
              <h3>What moved the model score</h3>
            </div>
            <span className="explain-badge">SHAP</span>
          </div>

          {shap.length > 0 ? (
            <>
              <div className="shap-legend">
                <span>
                  <i className="legend-swatch positive" aria-hidden="true" /> Pushed the model score up
                </span>
                <span>
                  <i className="legend-swatch negative" aria-hidden="true" /> Pushed the model score down
                </span>
              </div>

              <ul className="shap-bars-list">
                {shap.map((item) => {
                  const val = Number(item.contribution) || 0
                  const isPositive = val >= 0
                  const barPct = val === 0 ? 0 : Math.max(4, Math.min(100, (Math.abs(val) / maxAbsShap) * 100))
                  const featureLabel = getReadableFeatureTitle(
                    item.name,
                    item.display_name,
                    assessment.module,
                    schemaFields
                  )
                  const rawFeatureVal = item.value ?? rawInputs?.[item.name] ?? derivedSource?.[item.name]
                  const formattedFeatureVal =
                    rawFeatureVal != null && rawFeatureVal !== '' && !Number.isNaN(rawFeatureVal)
                      ? formatInputEntry(item.name, rawFeatureVal, assessment.module, schemaFields, {
                          stripDerivedTag: true,
                        }).value
                      : null

                  return (
                    <li className="shap-row" key={item.name}>
                      <div className="shap-row-label">
                        <strong>{featureLabel}</strong>
                        {formattedFeatureVal && <small>{formattedFeatureVal}</small>}
                      </div>
                      <div
                        className="shap-bar-track"
                        aria-label={`${featureLabel}: ${formatShapContribution(val)} (${
                          item.direction?.replaceAll('_', ' ') || (isPositive ? 'increases score' : 'decreases score')
                        })`}
                      >
                        <div className="shap-half shap-half-neg">
                          {!isPositive && (
                            <span className="shap-bar shap-bar-neg" style={{ width: `${barPct}%` }} />
                          )}
                        </div>
                        <span className="shap-zero-line" aria-hidden="true" />
                        <div className="shap-half shap-half-pos">
                          {isPositive && (
                            <span className="shap-bar shap-bar-pos" style={{ width: `${barPct}%` }} />
                          )}
                        </div>
                      </div>
                      <span className={`shap-value tnum ${isPositive ? 'is-pos' : 'is-neg'}`}>
                        {formatShapContribution(val)}
                      </span>
                    </li>
                  )
                })}
              </ul>

              <p className="shap-footnote">
                Relative to the training baseline; shows feature weight in this model, not causation.
              </p>
            </>
          ) : (
            <div className="no-shap-callout">
              <Info size={18} aria-hidden="true" />
              <div>
                <strong>No explanation for this output</strong>
                <p>Feature contributions were not returned for this result.</p>
              </div>
            </div>
          )}
        </Card>
      </div>

      {brain && <BrainResultAssets assessment={assessment} />}

      {!brain && relevantInputEntries.length > 0 && (
        <Card className="result-panel inputs-summary-card">
          <div className="panel-heading">
            <h3>Key inputs</h3>
          </div>
          <dl className="inputs-summary-grid">
            {relevantInputEntries.map((item) => (
              <div className="input-summary-item" key={item.key}>
                <dt>{item.label}</dt>
                <dd className="tnum">{item.value}</dd>
              </div>
            ))}
          </dl>
        </Card>
      )}

      <footer className="result-actions">
        <div className="result-actions-left">
          <span className="saved-history-pill">
            <BookmarkCheck size={16} aria-hidden="true" /> Saved to history
          </span>
          <Link className="button button-secondary" to="/assistant">
            <MessageSquareText size={16} /> Discuss with assistant
          </Link>
          <Link className="quiet-link" to="/history">
            <ArrowLeft size={15} /> View history
          </Link>
        </div>

        <div className="result-actions-right">
          {brain ? (
            <Link className="button button-primary" to={`/assessments/brain/${assessment.id}/viewer`}>
              Open MRI viewer <ArrowRight size={16} />
            </Link>
          ) : (
            <Button onClick={() => navigate(backRoute)}>
              Start a new assessment <ArrowRight size={16} />
            </Button>
          )}
        </div>
      </footer>
    </MotionPage>
  )
}

function BrainResultAssets({ assessment }) {
  const assets = assessment.assets || []
  const segmentationStatus = assessment.segmentation?.status
  return (
    <Card className="result-panel brain-assets-panel">
      <div className="panel-heading">
        <div>
          <div className="eyebrow">MRI VISUAL EXPLANATIONS</div>
          <h3>Available image views</h3>
        </div>
        <Link className="quiet-link" to={`/assessments/brain/${assessment.id}/viewer`}>
          Open viewer <ArrowRight size={15} />
        </Link>
      </div>
      <div className="asset-status-grid">
        {['original', 'gradcam_overlay', 'segmentation_overlay'].map((assetType) => (
          <div className="asset-status" key={assetType}>
            <span>{assetType.replaceAll('_', ' ')}</span>
            <StatusBadge
              tone={assets.some((asset) => asset.asset_type === assetType) ? 'success' : 'neutral'}
            >
              {assetType === 'segmentation_overlay' && segmentationStatus === 'empty_mask'
                ? 'No region highlighted'
                : assetType === 'segmentation_overlay' && segmentationStatus === 'not_run_no_tumor_class'
                  ? 'Not run'
                  : assets.some((asset) => asset.asset_type === assetType)
                    ? 'Available'
                    : 'Unavailable'}
            </StatusBadge>
          </div>
        ))}
      </div>
    </Card>
  )
}
