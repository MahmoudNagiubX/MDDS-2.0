export const INTERPRETATION_STATES = new Set([
  'screening_finding',
  'no_pattern_detected',
  'uncertain',
  'disagreement',
  'unsupported',
  'poor_quality',
])

const STATE_META = {
  screening_finding: {
    label: 'Finding detected',
    tone: 'finding',
    cardModifier: 'positive',
  },
  no_pattern_detected: {
    label: 'No finding detected',
    tone: 'success',
    cardModifier: 'clear',
  },
  uncertain: {
    label: 'Inconclusive',
    tone: 'indigo',
    cardModifier: 'attention',
  },
  disagreement: {
    label: 'Inconclusive',
    tone: 'indigo',
    cardModifier: 'attention',
  },
  unsupported: {
    label: 'Inconclusive',
    tone: 'indigo',
    cardModifier: 'attention',
  },
  poor_quality: {
    label: 'Inconclusive',
    tone: 'indigo',
    cardModifier: 'attention',
  },
}

const BRAIN_CLASSES = new Set(['glioma', 'meningioma', 'pituitary', 'no_tumor'])

const BRAIN_LEGACY_FINDINGS = {
  glioma: 'Tumor Detected',
  meningioma: 'Tumor Detected',
  pituitary: 'Tumor Detected',
  no_tumor: 'No Tumor Detected',
}

const BRAIN_PATTERN_NAMES = {
  glioma: 'Glioma',
  meningioma: 'Meningioma',
  pituitary: 'Pituitary Tumor',
  'pituitary tumor': 'Pituitary Tumor',
}

const MODULE_RESULT_LABELS = {
  cardiovascular: {
    screening_finding: 'Heart Risk Detected',
    no_pattern_detected: 'No Heart Risk Detected',
    inconclusive: 'Inconclusive Heart Result',
  },
  heart: {
    screening_finding: 'Heart Risk Detected',
    no_pattern_detected: 'No Heart Risk Detected',
    inconclusive: 'Inconclusive Heart Result',
  },
  diabetes: {
    screening_finding: 'Diabetes Detected',
    no_pattern_detected: 'No Diabetes Detected',
    inconclusive: 'Inconclusive Diabetes Result',
  },
  kidney: {
    screening_finding: 'Kidney Concern Detected',
    no_pattern_detected: 'No Kidney Concern Detected',
    inconclusive: 'Inconclusive Kidney Result',
  },
  brain: {
    screening_finding: 'Tumor Detected',
    no_pattern_detected: 'No Tumor Detected',
    inconclusive: 'Inconclusive MRI Result',
  },
}

function maskPixelCount(value) {
  if (typeof value !== 'number' && (typeof value !== 'string' || !value.trim())) return null
  const count = Number(value)
  return Number.isSafeInteger(count) && count >= 0 ? count : null
}

function patientFacingCopy(assessment, interpretation) {
  const module = String(assessment?.module || '').toLowerCase()
  const result = assessment?.result || {}
  const state = interpretation.state
  const leadingPattern =
    module === 'brain'
      ? BRAIN_PATTERN_NAMES[result.predicted_class] ||
        BRAIN_PATTERN_NAMES[String(interpretation.leading_pattern || '').toLowerCase()]
      : null

  if (module === 'brain') {
    const segmentation = assessment?.segmentation || result.segmentation || {}
    const segStatus = String(segmentation.status || '').toLowerCase()
    const rawSegPixels = segmentation.mask_pixel_count
    const segPixels = maskPixelCount(rawSegPixels)
    const emptyMask = segStatus === 'empty_mask' || (segStatus === 'available' && segPixels === 0)
    const nonEmptyMask = segStatus === 'available' && segPixels !== null && segPixels > 0
    if (state === 'disagreement') {
      const what = leadingPattern
        ? emptyMask
          ? `The scan check flagged a possible ${leadingPattern} finding, but no matching region was highlighted. This result cannot confirm or rule out a tumor.`
          : nonEmptyMask
            ? `The scan check flagged a possible ${leadingPattern} finding, but the highlighted region gave a conflicting signal. This result cannot confirm or rule out a tumor.`
            : `The scan check flagged a possible ${leadingPattern} finding, but the region result is unavailable. This result cannot confirm or rule out a tumor.`
        : 'The automated checks did not agree on this scan. They cannot confirm or rule out a tumor.'
      return {
        ...interpretation,
        main_finding: emptyMask || nonEmptyMask ? 'Inconclusive — MRI Checks Disagree' : 'Inconclusive MRI Result',
        leading_pattern: leadingPattern,
        what_it_means: what,
        what_to_do_next: ['Have the full MRI reviewed by a radiologist.'],
        important_note: null,
      }
    }
    if (state === 'screening_finding' && leadingPattern) {
      return {
        ...interpretation,
        main_finding: 'Tumor Pattern Detected — ' + leadingPattern,
        leading_pattern: leadingPattern,
        what_it_means: `The MRI checks flagged a possible ${leadingPattern} finding on this slice; this does not confirm a tumor.`,
        what_to_do_next: ['Have the full MRI reviewed by a radiologist.'],
        important_note: 'This screening result is not a confirmed diagnosis.',
      }
    }
    if (state === 'no_pattern_detected') {
      return {
        ...interpretation,
        main_finding: 'No Tumor Pattern Detected',
        leading_pattern: null,
        what_it_means: 'This slice did not flag one of the tumor types checked, but a single image cannot rule out a tumor or another brain condition.',
        what_to_do_next: ['Discuss the complete scan with a radiologist.'],
        important_note: null,
      }
    }
    const reason = state === 'unsupported'
      ? 'This file is not a supported brain MRI image.'
      : state === 'poor_quality'
        ? 'The image quality is too limited for a reliable review.'
        : 'The available image checks do not support a reliable result.'
    const incompleteLeadingPattern = state === 'uncertain' ? leadingPattern : null
    return {
      ...interpretation,
      state: state === 'screening_finding' ? 'uncertain' : state,
      main_finding: 'Inconclusive MRI Result',
      leading_pattern: incompleteLeadingPattern,
      what_it_means: incompleteLeadingPattern && segStatus === 'available' && segPixels === null
        ? `The image check flagged a possible ${incompleteLeadingPattern} finding, but the saved region details are incomplete. This result cannot confirm or rule out a tumor.`
        : state === 'uncertain' ? interpretation.what_it_means || reason : reason,
      what_to_do_next: ['Ask a radiologist to review the full scan.'],
      important_note: null,
    }
  }

  const moduleCopy = {
    cardiovascular: {
      positive: ['Heart Risk Detected', 'This screening found a heart-health concern for review; it does not confirm heart disease or estimate long-term risk.', 'Review your blood pressure and cholesterol with a healthcare professional.'],
      negative: ['No Heart Risk Detected', 'This screen did not flag a heart concern, but it cannot rule out heart or blood-vessel conditions.', 'Discuss routine heart-health checks with a healthcare professional.'],
    },
    diabetes: {
      positive: ['Diabetes Detected', 'This screening result needs confirmation with blood testing and is not a diagnosis.', 'Ask a healthcare professional about blood-sugar testing.'],
      negative: ['No Diabetes Detected', 'This survey did not flag diabetes, but it cannot rule out diabetes or prediabetes.', 'Follow routine screening advice from a healthcare professional.'],
    },
    kidney: {
      positive: ['Kidney Concern Detected', 'This screening found information that needs review; it does not diagnose kidney disease or measure kidney function.', 'Review recent blood and urine tests with a healthcare professional.'],
      negative: ['No Kidney Concern Detected', 'This screening did not flag a kidney concern, but it cannot rule out kidney disease.', 'Continue routine kidney checks if your clinician recommends them.'],
    },
  }
  const copy = moduleCopy[module]
  if (copy && ['screening_finding', 'no_pattern_detected'].includes(state)) {
    const [main_finding, what_it_means, nextStep] = copy[state === 'screening_finding' ? 'positive' : 'negative']
    return {
      ...interpretation,
      main_finding,
      what_it_means,
      what_to_do_next: [nextStep],
      important_note: 'A screening result is not a diagnosis.',
    }
  }
  return {
    ...interpretation,
    state: 'uncertain',
    main_finding: MODULE_RESULT_LABELS[module]?.inconclusive || 'Inconclusive Result',
    what_it_means: 'The saved result could not be verified for a reliable summary.',
    what_to_do_next: ['Review the recorded information with a healthcare professional.'],
    important_note: null,
  }
}

function cleanString(value) {
  return typeof value === 'string' ? value.trim() : ''
}

function hasTechnicalJargon(text) {
  return /\b(model[_\s]?score|threshold|softmax|shap|catboost|efficientnet|u-?net|resnet|roc-?auc|f1|calibrated|training|dataset|nan)\b|\b0\.\d{2,}\b/i.test(
    text
  )
}

function cleanNextSteps(raw) {
  if (!Array.isArray(raw)) return []
  return raw.map((item) => cleanString(item)).filter((item) => item && !hasTechnicalJargon(item))
}

function finiteUnitNumber(value) {
  if (value == null || value === '' || typeof value === 'boolean') return null
  const num = Number(value)
  return Number.isFinite(num) && num >= 0 && num <= 1 ? num : null
}

function dimensionsMismatch(a, b) {
  if (!a?.width || !a?.height || !b?.width || !b?.height) return false
  return Number(a.width) !== Number(b.width) || Number(a.height) !== Number(b.height)
}

function hasConsistentBrainScores(result) {
  const scores = result?.class_scores
  if (!scores || typeof scores !== 'object' || Array.isArray(scores)) return true
  const entries = Object.entries(scores)
  if (entries.length !== BRAIN_CLASSES.size || entries.some(([key]) => !BRAIN_CLASSES.has(key))) {
    return false
  }
  const values = entries.map(([, val]) => finiteUnitNumber(val))
  if (values.some((val) => val === null)) return false
  const sum = values.reduce((acc, val) => acc + val, 0)
  if (Math.abs(sum - 1) > 1e-3) return false

  const predicted = result?.predicted_class
  const predictedVal = finiteUnitNumber(scores[predicted])
  if (predictedVal === null || values.some((val) => predictedVal < val)) return false

  if (result?.model_score != null) {
    const modelScore = finiteUnitNumber(result.model_score)
    if (modelScore === null || Math.abs(predictedVal - modelScore) > 1e-6) return false
  }
  return true
}

function buildLegacyFallback(assessment, { summaryMode = false } = {}) {
  const module = String(assessment?.module || '').toLowerCase()
  const status = String(assessment?.status || '').toLowerCase()
  const result = assessment?.result || {}
  const classification = String(result.classification || '')
  const providedSteps = cleanNextSteps(result.next_steps || assessment?.next_steps)
  const rawReason = cleanString(result.reason || result.message)
  const safeReason = rawReason && !hasTechnicalJargon(rawReason) ? rawReason : ''

  if (module === 'brain') {
    const reliabilityState = String(result.reliability?.state || '').toLowerCase()
    if (['uncertain', 'disagreement', 'unsupported', 'poor_quality'].includes(reliabilityState)) {
      return {
        state: reliabilityState,
        main_finding: MODULE_RESULT_LABELS.brain.inconclusive,
        what_it_means: 'The available image checks do not support a reliable result.',
        what_to_do_next: ['Ask a radiologist to review the full scan.'],
        important_note: null,
      }
    }
  }

  if (status === 'failed' || classification === 'failed') {
    return {
      state: 'uncertain',
      main_finding: 'Screening could not be completed',
      what_it_means:
        safeReason ||
        'This screening check did not finish, so no result summary is available.',
      what_to_do_next:
        providedSteps.length > 0
          ? providedSteps
          : [
              'Review your entered information or scan and try again.',
              'Contact a healthcare professional if you have health concerns or symptoms.',
            ],
      important_note: 'This screening tool does not provide a medical diagnosis.',
    }
  }

  if (status === 'indeterminate' || classification === 'indeterminate') {
    return {
      state: 'uncertain',
      main_finding: MODULE_RESULT_LABELS[module]?.inconclusive || 'Inconclusive Result',
      what_it_means:
        safeReason ||
        'The submitted information fell outside the range this screening check can summarize reliably.',
      what_to_do_next:
        providedSteps.length > 0
          ? providedSteps
          : ['Review your recorded information with a qualified healthcare professional.'],
      important_note: 'An uncertain screening result does not rule a condition in or out.',
    }
  }

  if (module === 'brain') {
    const predicted = result.predicted_class
    const segmentation = assessment?.segmentation || result.segmentation || {}
    const segStatus = String(segmentation.status || '').toLowerCase()
    const segPixelsRaw = segmentation.mask_pixel_count
    const segPixels = maskPixelCount(segPixelsRaw)
    const hasNonEmptySegEvidence =
      segPixels !== null && segPixels > 0

    // Dashboard summary items store classification without predicted_class.
    if (!predicted && summaryMode) {
      if (classification === 'no_tumor_pattern_predicted' || classification === 'no_tumor') {
        return {
          state: 'no_pattern_detected',
          main_finding: BRAIN_LEGACY_FINDINGS.no_tumor,
          what_it_means:
            'This slice did not flag one of the tumor types checked, but a single image cannot rule out a tumor or another brain condition.',
          what_to_do_next: [
            'Have a qualified radiologist or doctor review your complete MRI scan.',
          ],
          important_note: null,
        }
      }
      if (BRAIN_PATTERN_NAMES[classification]) {
        const leadingPattern = BRAIN_PATTERN_NAMES[classification]
        return {
          state: 'uncertain',
          main_finding: 'Inconclusive MRI Result',
          leading_pattern: leadingPattern,
          what_it_means:
            `The image check flagged a possible ${leadingPattern} finding, but the saved region details are incomplete. This result cannot confirm or rule out a tumor.`,
          what_to_do_next: [
            'Have the original MRI scan reviewed directly by a qualified radiologist or neurologist.',
          ],
          important_note: 'Automated MRI checks cannot confirm or rule out a tumor.',
        }
      }
      if (classification === 'pattern_suggestive') {
        return {
          state: 'screening_finding',
          main_finding: MODULE_RESULT_LABELS.brain.inconclusive,
          what_it_means:
            'An automated review of this 2D brain MRI slice is saved. Open the MRI viewer to see the full summary and visual layers.',
          what_to_do_next: [
            'Open the MRI viewer and share the original scan with a radiologist or neurologist.',
          ],
          important_note: 'Automated MRI checks are not a medical diagnosis.',
        }
      }
    }

    const validScore = result.model_score == null || finiteUnitNumber(result.model_score) !== null
    const validClass = BRAIN_CLASSES.has(predicted)
    const validMap = hasConsistentBrainScores(result)
    if (!validClass || !validScore || !validMap) {
      return {
        state: 'uncertain',
        main_finding: MODULE_RESULT_LABELS.brain.inconclusive,
        what_it_means:
          'This MRI record could not be summarized consistently. Please have the original scan reviewed directly by a specialist.',
        what_to_do_next: [
          'Share the original MRI scan with a qualified radiologist or neurologist.',
          'Seek medical attention promptly if you have new or worsening neurological symptoms.',
        ],
        important_note: 'Only a radiologist and your doctor can interpret a brain MRI scan.',
      }
    }

    if (predicted === 'no_tumor') {
      if (hasNonEmptySegEvidence) {
        return {
          state: 'disagreement',
          main_finding: MODULE_RESULT_LABELS.brain.inconclusive,
          what_it_means:
            'Different automated checks on this MRI slice produced mixed signals, so a clear result cannot be stated.',
          what_to_do_next: [
            'Have the original MRI scan reviewed directly by a qualified radiologist or neurologist.',
            'Do not rely on automated highlights or summaries to rule out a finding.',
          ],
          important_note:
            'Only a specialist reviewing your full MRI study can resolve conflicting automated checks.',
        }
      }
      if (segStatus === 'available' && segPixels === null) {
        return {
          state: 'uncertain',
          main_finding: MODULE_RESULT_LABELS.brain.inconclusive,
          what_it_means: 'The saved segmentation details are incomplete, so the automated checks cannot be compared reliably.',
          what_to_do_next: ['Have the full MRI reviewed by a radiologist.'],
          important_note: null,
        }
      }
      return {
        state: 'no_pattern_detected',
        main_finding: BRAIN_LEGACY_FINDINGS.no_tumor,
        what_it_means:
          'This slice did not flag one of the tumor types checked, but a single image cannot rule out a tumor or another brain condition.',
        what_to_do_next:
          providedSteps.length > 0
            ? providedSteps
            : [
                'Have a qualified radiologist or neurologist review your complete MRI scan.',
                'Contact a doctor promptly if you have headaches, vision changes, seizures, or other symptoms.',
              ],
        important_note: null,
      }
    }

    const emptyMask =
      segStatus === 'empty_mask' ||
      (segStatus === 'available' && segPixels === 0)
    if (emptyMask) {
      return {
        state: 'disagreement',
        main_finding: MODULE_RESULT_LABELS.brain.inconclusive,
        what_it_means: `The image check flagged a possible ${BRAIN_PATTERN_NAMES[predicted]} finding, but no matching region was highlighted. This result cannot confirm or rule out a tumor.`,
        what_to_do_next: [
          'Have the original MRI scan reviewed directly by a qualified radiologist or neurologist.',
          'Do not rely on an empty highlight or automated label to rule a finding in or out.',
        ],
        important_note:
          'An empty highlight or disagreement between automated checks cannot confirm or rule out a tumor.',
      }
    }

    const hasAvailableNonEmptyOverlay =
      segStatus === 'available' &&
      segPixels !== null && segPixels > 0
    if (!hasAvailableNonEmptyOverlay) {
      if (segStatus === 'available' && segPixels === null) {
        const leadingPattern = BRAIN_PATTERN_NAMES[predicted]
        return {
          state: 'uncertain',
          main_finding: MODULE_RESULT_LABELS.brain.inconclusive,
          leading_pattern: leadingPattern,
          what_it_means: `The image check flagged a possible ${leadingPattern} finding, but the saved region details are incomplete. This result cannot confirm or rule out a tumor.`,
          what_to_do_next: ['Have the full MRI reviewed by a radiologist.'],
          important_note: null,
        }
      }
      return {
        state: 'uncertain',
        main_finding: MODULE_RESULT_LABELS.brain.inconclusive,
        what_it_means:
          'The automated region overlay is unavailable or missing for this scan, so a single-slice classification check alone is inconclusive.',
        what_to_do_next: [
          'Have the original MRI scan reviewed directly by a qualified radiologist or neurologist.',
          'Seek medical attention promptly if you notice new or worsening symptoms.',
        ],
        important_note:
          'The available MRI checks do not support a reliable conclusion and cannot confirm or rule out a tumor.',
      }
    }

    return {
      state: 'screening_finding',
      main_finding: BRAIN_LEGACY_FINDINGS[predicted] || 'Tumor Detected',
      leading_pattern: BRAIN_PATTERN_NAMES[predicted],
      what_it_means: `The MRI checks flagged a possible ${BRAIN_PATTERN_NAMES[predicted]} finding on this slice. This does not confirm a tumor.`,
      what_to_do_next:
        providedSteps.length > 0
          ? providedSteps
          : [
              'Have this MRI scan reviewed by a qualified radiologist and your doctor.',
              'Share the original imaging study from your scan center rather than relying only on an automated view.',
            ],
      important_note: 'This screening result is not a confirmed diagnosis.',
    }
  }

  // Tabular modules: cardiovascular, diabetes, kidney
  const knownClass = classification === 'screen_positive' || classification === 'screen_negative'
  const scoreVal = finiteUnitNumber(result.model_score)
  const hasRawScore = result.model_score !== undefined
  const thresholdVal = finiteUnitNumber(result.decision_threshold)
  const hasRawThreshold = result.decision_threshold != null
  const thresholdMismatch =
    knownClass &&
    scoreVal !== null &&
    thresholdVal !== null &&
    (scoreVal >= thresholdVal) !== (classification === 'screen_positive')
  const missingFullScore = !summaryMode && hasRawScore && scoreVal === null

  if (
    !knownClass ||
    (hasRawScore && result.model_score != null && scoreVal === null) ||
    (hasRawThreshold && thresholdVal === null) ||
    thresholdMismatch ||
    missingFullScore
  ) {
    return {
      state: 'uncertain',
      main_finding: MODULE_RESULT_LABELS[module]?.inconclusive || 'Inconclusive Result',
      what_it_means:
        'This stored record could not be verified for a reliable summary.',
      what_to_do_next:
        providedSteps.length > 0
          ? providedSteps
          : ['Review your recorded health details with a qualified healthcare professional.'],
      important_note: 'An uncertain screening result does not rule a condition in or out.',
    }
  }

  const positive = classification === 'screen_positive'
  const tabularCopy = {
    cardiovascular: positive
      ? {
          main_finding: MODULE_RESULT_LABELS.cardiovascular.screening_finding,
          what_it_means: 'This screening found a heart-health concern for review; it does not confirm heart disease or estimate long-term risk.',
          what_to_do_next: [
            'Share this summary and your blood pressure or cholesterol readings with a doctor.',
            'Seek urgent medical care right away for chest pain, shortness of breath, dizziness, or fainting.',
          ],
          important_note:
            'This screening summary is not a diagnosis and does not replace a clinical evaluation.',
        }
      : {
          main_finding: MODULE_RESULT_LABELS.cardiovascular.no_pattern_detected,
          what_it_means: 'This screen did not flag a heart concern, but it cannot rule out heart or blood-vessel conditions.',
          what_to_do_next: [
            'Keep up with routine check-ups and discuss blood pressure and lab targets with your doctor.',
            'Seek prompt medical care if you notice chest discomfort, breathlessness, or other symptoms.',
          ],
          important_note: 'A clear screening result does not rule out cardiovascular conditions.',
        },
    diabetes: positive
      ? {
          main_finding: MODULE_RESULT_LABELS.diabetes.screening_finding,
          what_it_means: 'This screening result needs confirmation with blood testing and is not a diagnosis.',
          what_to_do_next: [
            'Ask a healthcare professional whether blood sugar testing (such as fasting glucose or HbA1c) is right for you.',
            'Bring this summary to your next medical appointment.',
          ],
          important_note:
            'This survey screening is not a blood glucose or HbA1c test and is not a diagnosis.',
        }
      : {
          main_finding: MODULE_RESULT_LABELS.diabetes.no_pattern_detected,
          what_it_means: 'This survey did not flag diabetes, but it cannot rule out diabetes or prediabetes.',
          what_to_do_next: [
            'Discuss routine blood sugar screening with a healthcare professional at your regular visits.',
            'Consult a clinician if you notice unusual thirst, frequent urination, or unexplained fatigue.',
          ],
          important_note:
            'This survey check does not measure blood sugar and cannot rule out diabetes.',
        },
    kidney: positive
      ? {
          main_finding: MODULE_RESULT_LABELS.kidney.screening_finding,
          what_it_means: 'This screening found information that needs review; it does not diagnose kidney disease or measure kidney function.',
          what_to_do_next: [
            'Review this summary and your recent blood or urine lab values with a doctor.',
            'Seek medical advice promptly if you notice swelling, changes in urination, or persistent fatigue.',
          ],
          important_note:
            'This screening result does not diagnose kidney disease, stage CKD, or calculate eGFR.',
        }
      : {
          main_finding: MODULE_RESULT_LABELS.kidney.no_pattern_detected,
          what_it_means: 'This screening did not flag a kidney concern, but it cannot rule out kidney disease.',
          what_to_do_next: [
            'Review your routine lab results with a clinician if you are monitoring kidney health.',
            'Consult a healthcare professional promptly if you have new symptoms or abnormal lab results.',
          ],
          important_note:
            'A clear screening result does not rule out kidney disease or replace laboratory eGFR testing.',
        },
  }

  const chosen = tabularCopy[module] || {
    main_finding: positive ? 'Screening finding noted' : 'This check did not flag a screening pattern',
    what_it_means: positive
      ? 'This screening flagged a pattern based on the entered information. A clinician can evaluate these details in context.'
      : 'The entered information did not trigger this screening flag.',
    what_to_do_next: ['Discuss these results with a qualified healthcare professional.'],
    important_note: 'This screening output is not a medical diagnosis.',
  }

  return {
    state: positive ? 'screening_finding' : 'no_pattern_detected',
    main_finding: chosen.main_finding,
    what_it_means: chosen.what_it_means,
    what_to_do_next: providedSteps.length > 0 ? providedSteps : chosen.what_to_do_next,
    important_note: chosen.important_note,
  }
}

export function hasCanonicalPatientInterpretation(assessment) {
  const raw = assessment?.patient_interpretation
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return false
  }
  const rawState = cleanString(raw.state)
  const rawMainFinding = cleanString(raw.main_finding)
  return INTERPRETATION_STATES.has(rawState) || Boolean(rawMainFinding)
}

export function resolvePatientInterpretation(assessment, options = {}) {
  const raw = assessment?.patient_interpretation

  if (hasCanonicalPatientInterpretation(assessment)) {
    const rawState = cleanString(raw.state)
    const rawMainFinding = cleanString(raw.main_finding)
    const state = INTERPRETATION_STATES.has(rawState) ? rawState : 'uncertain'
    const mainFinding =
      rawMainFinding ||
      (assessment?.module === 'brain' && state === 'disagreement'
        ? 'Automated MRI checks did not agree'
        : state === 'unsupported'
          ? 'Unsupported screening input'
          : state === 'poor_quality'
            ? 'MRI image quality is too limited to interpret'
            : state === 'no_pattern_detected'
              ? 'No screening pattern noted'
              : 'Screening result summary')

    const whatItMeans =
      cleanString(raw.what_it_means) ||
      'Review this screening summary with a qualified healthcare professional.'
    const whatToDoNext = Array.isArray(raw.what_to_do_next)
      ? raw.what_to_do_next.map((item) => cleanString(item)).filter(Boolean)
      : ['Discuss this screening summary with a qualified healthcare professional.']

    const importantNote =
      typeof raw.important_note === 'string' ? cleanString(raw.important_note) || null : null

    // When a positive/negative summary conflicts with the persisted model
    // output, use the validated output and abstain instead of preserving stale
    // result text. Explicit server-side uncertainty states remain authoritative.
    if (
      assessment?.result &&
      typeof assessment.result === 'object' &&
      !Array.isArray(assessment.result) &&
      ['screening_finding', 'no_pattern_detected'].includes(state)
    ) {
      return patientFacingCopy(assessment, buildLegacyFallback(assessment, options))
    }

    return patientFacingCopy(assessment, {
      state,
      main_finding: mainFinding,
      leading_pattern: assessment?.module === 'brain' && ['disagreement', 'uncertain', 'screening_finding'].includes(state)
        ? BRAIN_PATTERN_NAMES[String(raw.leading_pattern || '').toLowerCase()] || null
        : null,
      what_it_means: whatItMeans,
      what_to_do_next: whatToDoNext,
      important_note: importantNote,
    })
  }

  if (assessment?.result && typeof assessment.result === 'object' && !Array.isArray(assessment.result)) {
    return patientFacingCopy(assessment, buildLegacyFallback(assessment, options))
  }

  return patientFacingCopy(assessment, buildLegacyFallback(assessment, options))
}

export function getInterpretationStateMeta(state, module) {
  return STATE_META[state] || STATE_META.uncertain
}

export function isUncertainOrConflictedState(state) {
  return ['disagreement', 'uncertain', 'unsupported', 'poor_quality'].includes(state)
}

export function getAssessmentSummaryText(item) {
  const interpretation = resolvePatientInterpretation(item, { summaryMode: true })
  if (String(item?.module || item?.assessment_type || '').toLowerCase() === 'brain' && interpretation.leading_pattern) {
    const label = interpretation.state === 'screening_finding' ? 'Tumor Type' : 'Classifier Result'
    return `${interpretation.main_finding} · ${label}: ${interpretation.leading_pattern}`
  }
  return interpretation.main_finding
}
