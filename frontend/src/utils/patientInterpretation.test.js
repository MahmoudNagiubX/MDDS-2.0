import { describe, expect, it } from 'vitest'
import {
  getAssessmentSummaryText,
  resolvePatientInterpretation,
} from './patientInterpretation'

const tabularFindings = [
  ['cardiovascular', 'Heart Risk Detected', 'No Heart Risk Detected', 'Inconclusive Heart Result'],
  ['diabetes', 'Diabetes Detected', 'No Diabetes Detected', 'Inconclusive Diabetes Result'],
  ['kidney', 'Kidney Concern Detected', 'No Kidney Concern Detected', 'Inconclusive Kidney Result'],
]

describe('patient-facing assessment wording', () => {
  it.each(tabularFindings)('%s uses clear positive, negative, and inconclusive labels', (module, positive, negative, inconclusive) => {
    const positiveResult = resolvePatientInterpretation({
      module,
      result: { classification: 'screen_positive', model_score: 0.8, decision_threshold: 0.5 },
    })
    const negativeResult = resolvePatientInterpretation({
      module,
      result: { classification: 'screen_negative', model_score: 0.2, decision_threshold: 0.5 },
    })
    const uncertainResult = resolvePatientInterpretation({
      module,
      result: { classification: 'unrecognized' },
    })

    expect(positiveResult.main_finding).toBe(positive)
    expect(negativeResult.main_finding).toBe(negative)
    expect(uncertainResult.main_finding).toBe(inconclusive)
  })

  it.each([
    ['meningioma', 'Meningioma'],
    ['glioma', 'Glioma'],
    ['pituitary', 'Pituitary Tumor'],
  ])('shows the actual MRI class for %s', (predictedClass, category) => {
    const interpretation = resolvePatientInterpretation({
      module: 'brain',
      result: {
        predicted_class: predictedClass,
        segmentation: { status: 'available', mask_pixel_count: 24 },
      },
    })

    expect(interpretation.main_finding).toBe('Tumor Pattern Detected — ' + category)
    expect(interpretation.leading_pattern).toBe(category)
  })

  it('keeps MRI disagreement inconclusive while retaining the actual leading type in summaries', () => {
    const assessment = {
      module: 'brain',
      result: {
        predicted_class: 'pituitary',
        segmentation: { status: 'empty_mask', mask_pixel_count: 0 },
      },
    }
    const interpretation = resolvePatientInterpretation(assessment)

    expect(interpretation.state).toBe('disagreement')
    expect(interpretation.main_finding).toBe('Inconclusive — MRI Checks Disagree')
    expect(interpretation.leading_pattern).toBe('Pituitary Tumor')
    expect(getAssessmentSummaryText(assessment)).toBe(
      'Inconclusive — MRI Checks Disagree · Classifier Result: Pituitary Tumor',
    )
  })

  it('uses the explicit no-tumor label for the supported negative MRI class', () => {
    const interpretation = resolvePatientInterpretation({
      module: 'brain',
      result: {
        predicted_class: 'no_tumor',
        segmentation: { status: 'not_run_no_tumor_class' },
      },
    })

    expect(interpretation.main_finding).toBe('No Tumor Pattern Detected')
    expect(interpretation.leading_pattern).toBeNull()
  })
})
