import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { ThemeProvider } from '../context/ThemeContext'
import { Field } from '../components/common'
import AssessmentPages from './AssessmentPages'
import * as clientModule from '../api/client'

const mockSchemas = {
  cardiovascular: {
    dataset: 'cardio_train.csv',
    license: 'Public research dataset license',
    limitations: ['Trained on one public dataset; people unlike that population may get less reliable outputs.'],
    derived_constraints: { bmi: { minimum: 12, maximum: 80, unit: 'kg/m²' } },
    fields: [
      {
        name: 'age_years',
        label: 'Age',
        type: 'integer',
        required: true,
        constraints: { minimum: 18, maximum: 110 },
        help: 'Source age in days divided by 365.25',
        missing_value_policy: 'Required',
      },
      {
        name: 'gender',
        label: 'Sex',
        type: 'select',
        required: true,
        categories: { 1: 'Female', 2: 'Male' },
        help: '1 = female, 2 = male',
      },
      {
        name: 'height',
        label: 'Height (cm)',
        type: 'number',
        required: true,
        constraints: { minimum: 100, maximum: 240 },
        help: 'Measured height',
      },
      { name: 'weight', label: 'Weight (kg)', type: 'number', required: true, constraints: { minimum: 30, maximum: 250 } },
      {
        name: 'ap_hi',
        label: 'Systolic blood pressure',
        type: 'integer',
        required: true,
        constraints: { minimum: 60, maximum: 260 },
        help: 'Systolic blood pressure',
      },
      { name: 'ap_lo', label: 'Diastolic BP', type: 'integer', required: true, constraints: { minimum: 40, maximum: 180 } },
      {
        name: 'cholesterol',
        label: 'Cholesterol',
        type: 'select',
        required: true,
        categories: { 1: 'Normal', 2: 'Above normal', 3: 'Well above normal' },
        help: 'A category from your last test, not a lab value.',
      },
      {
        name: 'gluc',
        label: 'Glucose',
        type: 'select',
        required: true,
        categories: { 1: 'Normal', 2: 'Above normal', 3: 'Well above normal' },
      },
      { name: 'smoke', label: 'Smoking', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' }, help: '0=no, 1=yes' },
      { name: 'alco', label: 'Alcohol', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'active', label: 'Active', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
    ],
  },
  diabetes: {
    limitations: ['Survey labels are self-reported.'],
    fields: [
      { name: 'Sex', label: 'Sex', type: 'select', required: true, categories: { 0: 'Female', 1: 'Male' } },
      { name: 'Age', label: 'Age', type: 'select', required: true, categories: { 1: '18–24', 8: '55–59', 9: '60–64' } },
      { name: 'BMI', label: 'BMI', type: 'number', required: true, constraints: { minimum: 12, maximum: 98, integer: true } },
      { name: 'Education', label: 'Education', type: 'select', required: true, categories: { 4: 'High school graduate', 5: 'Some college', 6: 'College graduate' } },
      { name: 'Income', label: 'Income', type: 'select', required: true, categories: { 5: '$25,000–$34,999', 6: '$35,000–$49,999', 8: '$75,000 or more' } },
      { name: 'HighBP', label: 'Told you have high blood pressure', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'HighChol', label: 'Told you have high cholesterol', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'CholCheck', label: 'Cholesterol checked in the past 5 years', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'Stroke', label: 'Ever had a stroke', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'HeartDiseaseorAttack', label: 'Coronary heart disease or heart attack', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'DiffWalk', label: 'Serious difficulty walking or climbing stairs', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'GenHlth', label: 'GenHlth', type: 'select', required: true, categories: { 1: 'Excellent', 2: 'Very good', 3: 'Good', 4: 'Fair', 5: 'Poor' } },
      { name: 'MentHlth', label: 'MentHlth', type: 'integer', required: true, constraints: { minimum: 0, maximum: 30 } },
      { name: 'PhysHlth', label: 'PhysHlth', type: 'integer', required: true, constraints: { minimum: 0, maximum: 30 } },
      { name: 'Smoker', label: 'Smoked at least 100 cigarettes in your life', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'PhysActivity', label: 'Physical activity in the past 30 days', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'Fruits', label: 'Fruit at least once per day', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'Veggies', label: 'Vegetables at least once per day', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'HvyAlcoholConsump', label: 'Heavy alcohol use', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'AnyHealthcare', label: 'Any kind of health coverage', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
      { name: 'NoDocbcCost', label: 'Skipped a doctor visit due to cost', type: 'select', required: true, categories: { 0: 'No', 1: 'Yes' } },
    ],
  },
  kidney: {
    limitations: ['At least 12 of 24 measurements must be supplied; blank fields remain missing.'],
    fields: [
      { name: 'age', label: 'Age', type: 'number', required: false, constraints: { minimum: 1, maximum: 110 } },
      { name: 'bp', label: 'bp', type: 'number', required: false, constraints: { minimum: 40, maximum: 200 }, missing_value_policy: 'Keep NaN for CatBoost' },
      { name: 'sg', label: 'Specific gravity', type: 'select', required: false, categories: ['1.005', '1.010', '1.015', '1.020', '1.025'] },
      { name: 'al', label: 'Albumin', type: 'select', required: false, categories: ['0', '1', '2', '3', '4', '5'] },
      { name: 'su', label: 'Sugar', type: 'select', required: false, categories: ['0', '1', '2', '3', '4', '5'] },
      { name: 'rbc', label: 'Red blood cells', type: 'select', required: false, categories: ['normal', 'abnormal'] },
      { name: 'pc', label: 'Pus cells', type: 'select', required: false, categories: ['normal', 'abnormal'] },
      { name: 'pcc', label: 'Pus cell clumps', type: 'select', required: false, categories: ['notpresent', 'present'] },
      { name: 'ba', label: 'Bacteria', type: 'select', required: false, categories: ['notpresent', 'present'] },
      { name: 'sc', label: 'sc', type: 'number', required: false, constraints: { minimum: 0.1, maximum: 50 }, missing_value_policy: 'Keep NaN for CatBoost' },
      { name: 'bu', label: 'bu', type: 'number', required: false, constraints: { minimum: 1, maximum: 400 } },
      { name: 'hemo', label: 'hemo', type: 'number', required: false, constraints: { minimum: 2, maximum: 22 } },
      { name: 'bgr', label: 'bgr', type: 'number', required: false, constraints: { minimum: 20, maximum: 600 } },
      { name: 'sod', label: 'sod', type: 'number', required: false, constraints: { minimum: 90, maximum: 180 } },
      { name: 'pot', label: 'pot', type: 'number', required: false, constraints: { minimum: 1, maximum: 12 } },
      { name: 'pcv', label: 'Packed cell volume', type: 'number', required: false, constraints: { minimum: 5, maximum: 65 } },
      { name: 'wc', label: 'White blood cell count', type: 'number', required: false, constraints: { minimum: 1000, maximum: 50000 } },
      { name: 'rc', label: 'Red blood cell count', type: 'number', required: false, constraints: { minimum: 1, maximum: 10 } },
      { name: 'htn', label: 'Hypertension', type: 'select', required: false, categories: ['no', 'yes'] },
      { name: 'dm', label: 'Diabetes mellitus', type: 'select', required: false, categories: ['no', 'yes'] },
      { name: 'cad', label: 'Coronary artery disease', type: 'select', required: false, categories: ['no', 'yes'] },
      { name: 'appet', label: 'Appetite', type: 'select', required: false, categories: ['good', 'poor'] },
      { name: 'pe', label: 'Pedal edema', type: 'select', required: false, categories: ['no', 'yes'] },
      { name: 'ane', label: 'Anemia', type: 'select', required: false, categories: ['no', 'yes'] },
    ],
  },
}

function stubMedia({ reducedMotion = false, finePointer = false } = {}) {
  vi.stubGlobal(
    'matchMedia',
    vi.fn((query) => ({
      matches:
        (query === '(prefers-reduced-motion: reduce)' && reducedMotion) ||
        (query === '(pointer: fine)' && finePointer),
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
    }))
  )
}

function renderAssessment(route, element) {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/assessments/heart" element={<AssessmentPages module="cardiovascular" />} />
          <Route path="/assessments/diabetes" element={<AssessmentPages module="diabetes" />} />
          <Route path="/assessments/kidney" element={<AssessmentPages module="kidney" />} />
          <Route path="/results/:assessmentId" element={<AssessmentPages result />} />
          <Route path="/assessments/brain/:assessmentId/viewer" element={<div>MRI Viewer Route</div>} />
          <Route path="/history" element={<div>History Route</div>} />
          <Route path="/assistant" element={<div>Assistant Route</div>} />
          {element}
        </Routes>
      </MemoryRouter>
    </ThemeProvider>
  )
}

describe('Shared Field label association', () => {
  afterEach(() => {
    cleanup()
  })

  it('preserves clickable native label association and required attribute for custom input wrappers like PasswordInput', () => {
    function CustomPasswordInput({ visible = false, ...props }) {
      return (
        <div>
          <input type={visible ? 'text' : 'password'} {...props} />
        </div>
      )
    }

    render(
      <Field label="Password" required>
        <CustomPasswordInput />
      </Field>
    )

    const input = screen.getByLabelText(/^Password/i)
    expect(input).toHaveAttribute('type', 'password')
    expect(input).toBeRequired()
  })
})

describe('AssessmentPages (Milestone 3)', () => {
  beforeEach(() => {
    localStorage.clear()
    stubMedia()
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('renders clean cardiovascular form without dev hints, validates, focuses backend errors near action, and renders readable tabular results', async () => {
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/assessment-schemas') return Promise.resolve({ schemas: mockSchemas })
      if (path === '/assessments/heart-1') {
        return Promise.resolve({
          assessment: {
            id: 'heart-1',
            module: 'cardiovascular',
            status: 'completed',
            created_at: '2026-11-24T12:12:00+00:00',
            model: { id: 'cardio-catboost', version: 'v1.0', dataset: 'cardio_train.csv', license: 'CC0' },
            inputs: {
              age_years: 54,
              gender: 2,
              height: 176,
              weight: 84,
              ap_hi: 142,
              ap_lo: 90,
              cholesterol: 2,
              gluc: 1,
              smoke: 0,
              alco: 0,
              active: 1,
            },
            derived_features: {
              bmi: 26.92743764172336,
              pulse_pressure: 52,
            },
            result: {
              classification: 'screen_positive',
              label: 'Cardiovascular screening signal',
              model_score: 0.71,
              decision_threshold: 0.5,
              calibrated: false,
              next_steps: ['Share this output with a clinician.'],
            },
            explanation: {
              features: [
                { name: 'ap_hi', display_name: 'Ap Hi', contribution: 0.18, direction: 'increases_score' },
                { name: 'ap_lo', display_name: 'Ap Lo', contribution: 0.09, direction: 'increases_score' },
                { name: 'age_years', display_name: 'Age Years', contribution: 0.07, direction: 'increases_score' },
                { name: 'bmi', display_name: 'Bmi', value: 26.92743764172336, contribution: 0.04, direction: 'increases_score' },
                { name: 'pulse_pressure', display_name: 'Pulse Pressure', value: 52, contribution: 0.03, direction: 'increases_score' },
                { name: 'active', display_name: 'Active', contribution: -0.05, direction: 'decreases_score' },
              ],
            },
            limitations: [
              'Trained on one public dataset; people unlike that population may get less reliable outputs.',
              'Dataset license: CC0 Public Domain.',
            ],
          },
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const postSpy = vi
      .spyOn(clientModule.api, 'post')
      .mockRejectedValueOnce(new Error('Diastolic blood pressure must be lower than systolic blood pressure.'))
      .mockResolvedValueOnce({ assessment: { id: 'heart-1' } })

    const { container } = renderAssessment('/assessments/heart')

    await screen.findByRole('heading', { name: 'Cardiovascular assessment' })
    const banner = container.querySelector('.assessment-banner')
    expect(banner).toBeInTheDocument()
    const atmosphere = banner.querySelector('[data-testid="heartbeat-atmosphere"]')
    expect(atmosphere).toBeInTheDocument()
    expect(atmosphere).toHaveAttribute('aria-hidden', 'true')
    expect(atmosphere).toHaveClass('is-banner')
    expect(banner.querySelector('.banner-pulse-ring')).toBeInTheDocument()
    expect(screen.getByText('Profile')).toBeInTheDocument()
    expect(screen.getByText('Vitals')).toBeInTheDocument()
    expect(screen.getByText('Lifestyle')).toBeInTheDocument()

    // No top dataset-license notice, no dev/encoding/repeated hints, no repeated submit note
    expect(screen.queryByText(/Source age in days divided by 365\.25/i)).toBeNull()
    expect(screen.queryByText(/1 = female, 2 = male/i)).toBeNull()
    expect(screen.queryByText(/0=no, 1=yes/i)).toBeNull()
    expect(screen.queryByText('Measured height')).toBeNull()
    expect(screen.queryByText(/Submitting saves this assessment/i)).toBeNull()
    // Genuine clarifying hint preserved; form model/dataset disclosure removed
    expect(screen.getByText('A category from your last test, not a lab value.')).toBeInTheDocument()
    expect(screen.queryByText('Model & dataset details')).toBeNull()

    // Empty submit -> meaningful client validation & aria-invalid
    fireEvent.click(screen.getByRole('button', { name: /Run assessment/i }))
    expect(await screen.findByText(/11 fields need attention/i)).toBeInTheDocument()
    expect(screen.getByText('Enter age.')).toBeInTheDocument()
    expect(container.querySelector('input[name="age_years"]')).toHaveAttribute('aria-invalid', 'true')
    expect(postSpy).not.toHaveBeenCalled()

    // Out-of-range age check
    fireEvent.change(container.querySelector('input[name="age_years"]'), { target: { value: '10' } })
    expect(screen.getByText('Enter a value between 18 and 110.')).toBeInTheDocument()

    // Fill valid cardiovascular inputs (with native label including sr-only unit)
    fireEvent.change(screen.getByLabelText(/Age \(years\)/i), { target: { value: '54' } })
    fireEvent.click(container.querySelector('[data-field="gender"] [data-value="2"]'))
    fireEvent.change(container.querySelector('input[name="height"]'), { target: { value: '176' } })
    fireEvent.change(container.querySelector('input[name="weight"]'), { target: { value: '84' } })
    fireEvent.change(container.querySelector('input[name="ap_hi"]'), { target: { value: '142' } })
    fireEvent.change(container.querySelector('input[name="ap_lo"]'), { target: { value: '90' } })
    fireEvent.change(container.querySelector('select[name="cholesterol"]'), { target: { value: '2' } })
    fireEvent.change(container.querySelector('select[name="gluc"]'), { target: { value: '1' } })
    fireEvent.click(container.querySelector('[data-field="smoke"] [data-value="0"]'))
    fireEvent.click(container.querySelector('[data-field="alco"] [data-value="0"]'))
    fireEvent.click(container.querySelector('[data-field="active"] [data-value="1"]'))

    // First submit triggers mocked backend rejection and focuses error anchor near Run button
    fireEvent.click(screen.getByRole('button', { name: /Run assessment/i }))
    expect(
      await screen.findByText('Diastolic blood pressure must be lower than systolic blood pressure.')
    ).toBeInTheDocument()
    await waitFor(() =>
      expect(document.activeElement).toHaveClass('submit-error-anchor')
    )

    // Second submit succeeds
    fireEvent.click(screen.getByRole('button', { name: /Run assessment/i }))
    await waitFor(() =>
      expect(postSpy).toHaveBeenLastCalledWith('/assessments/heart', {
        age_years: 54,
        gender: 2,
        height: 176,
        weight: 84,
        ap_hi: 142,
        ap_lo: 90,
        cholesterol: 2,
        gluc: 1,
        smoke: 0,
        alco: 0,
        active: 1,
      })
    )

    // Navigated to result page
    await screen.findByRole('heading', { name: 'Assessment result' })
    expect(screen.getByText('Cardiovascular disease label predicted')).toBeInTheDocument()
    expect(screen.getByText('0.710')).toBeInTheDocument()
    expect(screen.getByText('Model score (uncalibrated)')).toBeInTheDocument()
    expect(screen.getByText('Reflects the dataset cardiovascular label rather than 10-year event risk.')).toBeInTheDocument()
    expect(screen.queryByText(/not a diagnosis/i)).toBeNull()
    expect(screen.queryByText(/similar your inputs/i)).toBeNull()
    expect(screen.getByRole('meter')).toHaveAttribute('aria-valuenow', '0.71')

    // SHAP titles use clean display overrides instead of raw Ap Hi / Ap Lo / Age Years
    expect(screen.queryByText('Ap Hi')).toBeNull()
    expect(screen.queryByText('Ap Lo')).toBeNull()
    expect(screen.queryByText('Age Years')).toBeNull()
    expect(screen.getAllByText('Systolic blood pressure').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('Diastolic blood pressure').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('Body mass index (derived)')).toBeInTheDocument()
    expect(screen.queryByText('Pulse pressure (derived)')).toBeNull()

    // Derived values formatted sensibly (26.9 kg/m², not 26.92743764172336) and separated from entered values
    expect(screen.queryByText(/26\.9274/)).toBeNull()
    expect(screen.getAllByText('26.9 kg/m²').length).toBeGreaterThanOrEqual(2)
    expect(screen.queryByText('Derived on server')).toBeNull()

    // Concise clinician next step kept; raw limitations and provenance disclosure removed
    expect(screen.getByText('Share this output with a clinician.')).toBeInTheDocument()
    expect(screen.queryByText('Model details & provenance')).toBeNull()
    expect(screen.queryByRole('heading', { name: 'Limitations' })).toBeNull()
  })

  it('navigates diabetes three-step form, retains values across steps, validates step fields, and sends exact 21 schema features', async () => {
    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ schemas: mockSchemas })
    const postSpy = vi.spyOn(clientModule.api, 'post').mockResolvedValue({
      assessment: { id: 'diab-1' },
    })

    const { container } = renderAssessment('/assessments/diabetes')

    await screen.findByRole('heading', { name: 'Diabetes screening' })
    expect(screen.queryByTestId('heartbeat-atmosphere')).toBeNull()
    expect(container.querySelector('.banner-pulse-ring')).toBeNull()
    expect(container.querySelector('.assessment-banner-svg clipPath')).toBeInTheDocument()
    expect(container.querySelector('.assessment-banner-svg ellipse')).toBeInTheDocument()
    expect(screen.getByText('Step 1 of 3')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Profile/ })).toHaveAttribute('aria-current', 'step')
    expect(screen.getByRole('button', { name: /Health history/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Lifestyle & access/ })).toBeInTheDocument()

    const firstFieldset = container.querySelector('fieldset')
    expect(firstFieldset.firstElementChild.tagName).toBe('LEGEND')
    expect(firstFieldset.firstElementChild).toHaveTextContent('Profile')

    expect(
      screen.getByText('Select the source age band (1 = 18–24, 13 = 80 or older). This is not a literal age.')
    ).toBeInTheDocument()
    expect(
      screen.getByText('Source education category, from 1 (never attended/only kindergarten) to 6 (college graduate).')
    ).toBeInTheDocument()
    expect(
      screen.getByText('Source household income band, from 1 (under $10,000) to 8 ($75,000 or more).')
    ).toBeInTheDocument()

    // Trying to advance with incomplete required Step 1 fields stops on Step 1
    fireEvent.click(screen.getByRole('button', { name: /Next/i }))
    expect(screen.getByText('Step 1 of 3')).toBeInTheDocument()
    expect(container.querySelector('[aria-invalid="true"]')).not.toBeNull()
    expect(postSpy).not.toHaveBeenCalled()

    // Step 1: Profile
    fireEvent.click(container.querySelector('[data-field="Sex"] button'))
    fireEvent.change(container.querySelector('select[name="Age"]'), { target: { value: '8' } })
    fireEvent.change(container.querySelector('input[name="BMI"]'), { target: { value: '29' } })
    fireEvent.change(container.querySelector('select[name="Education"]'), { target: { value: '5' } })
    fireEvent.change(container.querySelector('select[name="Income"]'), { target: { value: '6' } })
    fireEvent.click(screen.getByRole('button', { name: /Next/i }))

    // Step 2: Health history
    expect(screen.getByText('Step 2 of 3')).toBeInTheDocument()
    expect(container.querySelector('fieldset').firstElementChild.tagName).toBe('LEGEND')
    expect(container.querySelector('fieldset').firstElementChild).toHaveTextContent('Health history')

    for (const seg of container.querySelectorAll('[data-field]')) {
      fireEvent.click(seg.querySelector('button'))
    }
    fireEvent.change(container.querySelector('select[name="GenHlth"]'), { target: { value: '3' } })
    fireEvent.change(container.querySelector('input[name="MentHlth"]'), { target: { value: '2' } })
    fireEvent.change(container.querySelector('input[name="PhysHlth"]'), { target: { value: '1' } })

    // Navigate Back to Step 1 and verify earlier values are retained
    fireEvent.click(screen.getByRole('button', { name: /Back/i }))
    expect(screen.getByText('Step 1 of 3')).toBeInTheDocument()
    expect(container.querySelector('input[name="BMI"]')).toHaveValue(29)
    expect(container.querySelector('select[name="Age"]')).toHaveValue('8')
    expect(container.querySelector('[data-field="Sex"] [data-value="0"]')).toHaveAttribute('aria-pressed', 'true')

    // Return to Step 2 and verify Step 2 values were also retained
    fireEvent.click(screen.getByRole('button', { name: /Next/i }))
    expect(screen.getByText('Step 2 of 3')).toBeInTheDocument()
    expect(container.querySelector('select[name="GenHlth"]')).toHaveValue('3')
    expect(container.querySelector('input[name="MentHlth"]')).toHaveValue(2)
    const step2NextBtn = screen.getByRole('button', { name: /Next/i })
    fireEvent.click(step2NextBtn)

    // Step 3: Lifestyle & access (Next button must unmount rather than reuse DOM node as submit)
    expect(screen.getByText('Step 3 of 3')).toBeInTheDocument()
    expect(step2NextBtn).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Run assessment/i })).not.toBe(step2NextBtn)
    expect(container.querySelector('.validation-summary')).toBeNull()
    expect(container.querySelector('fieldset').firstElementChild.tagName).toBe('LEGEND')
    expect(container.querySelector('fieldset').firstElementChild).toHaveTextContent('Lifestyle & access')

    for (const seg of container.querySelectorAll('[data-field]')) {
      fireEvent.click(seg.querySelector('button'))
    }

    fireEvent.click(screen.getByRole('button', { name: /Run assessment/i }))

    await waitFor(() => expect(postSpy).toHaveBeenCalled())
    const [endpoint, sentPayload] = postSpy.mock.calls[0]
    expect(endpoint).toBe('/assessments/diabetes')
    const expectedDiabetesKeys = [
      'HighBP',
      'HighChol',
      'CholCheck',
      'BMI',
      'Smoker',
      'Stroke',
      'HeartDiseaseorAttack',
      'PhysActivity',
      'Fruits',
      'Veggies',
      'HvyAlcoholConsump',
      'AnyHealthcare',
      'NoDocbcCost',
      'GenHlth',
      'MentHlth',
      'PhysHlth',
      'DiffWalk',
      'Sex',
      'Age',
      'Education',
      'Income',
    ]
    expect(Object.keys(sentPayload).sort()).toEqual([...expectedDiabetesKeys].sort())
    expect(sentPayload.BMI).toBe(29)
    expect(sentPayload.Age).toBe(8)
    expect(sentPayload.Sex).toBe(0)
  })

  it('navigates kidney four-step form, retains values, removes duplicate completeness note, enforces 12-of-24 rule, allows deselecting optional toggles, and sends null for omitted fields', async () => {
    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ schemas: mockSchemas })
    const postSpy = vi.spyOn(clientModule.api, 'post').mockResolvedValue({
      assessment: { id: 'kid-1' },
    })

    const { container } = renderAssessment('/assessments/kidney')

    await screen.findByRole('heading', { name: 'Kidney health assessment' })
    expect(screen.queryByTestId('heartbeat-atmosphere')).toBeNull()
    expect(screen.getByText(/leave unknown values blank/i)).toBeInTheDocument()
    expect(screen.queryByText(/Keep NaN for CatBoost/i)).toBeNull()
    expect(container.querySelector('.completeness-note')).toBeNull()
    expect(container.querySelector('.step-observed-chip')).toBeNull()
    expect(screen.queryByText(/of 24 supplied/i)).toBeNull()
    expect(screen.getByText('Step 1 of 4')).toBeInTheDocument()
    expect(container.querySelector('fieldset').firstElementChild.tagName).toBe('LEGEND')
    expect(container.querySelector('fieldset').firstElementChild).toHaveTextContent('Profile & vitals')

    // Step 1: Profile & vitals (2 inputs)
    fireEvent.change(container.querySelector('input[name="age"]'), { target: { value: '61' } })
    fireEvent.change(container.querySelector('input[name="bp"]'), { target: { value: '80' } })
    expect(screen.queryByText(/of 24 supplied/i)).toBeNull()

    // Advance to Step 2: Urine tests
    fireEvent.click(screen.getByRole('button', { name: /Next/i }))
    expect(screen.getByText('Step 2 of 4')).toBeInTheDocument()
    expect(container.querySelector('fieldset').firstElementChild.tagName).toBe('LEGEND')
    expect(container.querySelector('fieldset').firstElementChild).toHaveTextContent('Urine tests')

    // Optional toggle can be selected and deselected
    const rbcNormal = container.querySelector('[data-field="rbc"] [data-value="normal"]')
    fireEvent.click(rbcNormal)
    expect(rbcNormal).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(rbcNormal)
    expect(rbcNormal).toHaveAttribute('aria-pressed', 'false')

    fireEvent.change(container.querySelector('select[name="sg"]'), { target: { value: '1.015' } })
    fireEvent.change(container.querySelector('select[name="al"]'), { target: { value: '2' } })

    // Advance to Step 3: Blood tests
    fireEvent.click(screen.getByRole('button', { name: /Next/i }))
    expect(screen.getByText('Step 3 of 4')).toBeInTheDocument()
    expect(container.querySelector('fieldset').firstElementChild.tagName).toBe('LEGEND')
    expect(container.querySelector('fieldset').firstElementChild).toHaveTextContent('Blood tests')
    expect(screen.getByText(/Serum creatinine \(source unit not specified\)/)).toBeInTheDocument()

    fireEvent.change(container.querySelector('input[name="sc"]'), { target: { value: '2.4' } })
    fireEvent.change(container.querySelector('input[name="bu"]'), { target: { value: '58' } })
    fireEvent.change(container.querySelector('input[name="hemo"]'), { target: { value: '10.8' } })

    // Navigate Back to Step 1 and verify earlier inputs were retained, then return to Step 4
    fireEvent.click(screen.getByRole('button', { name: /Profile & vitals/i }))
    expect(screen.getByText('Step 1 of 4')).toBeInTheDocument()
    expect(container.querySelector('input[name="age"]')).toHaveValue(61)
    expect(container.querySelector('input[name="bp"]')).toHaveValue(80)
    fireEvent.click(screen.getByRole('button', { name: /Medical history/i }))

    // Step 4: Medical history — 11 inputs disable submit; 12th enables submit
    expect(screen.getByText('Step 4 of 4')).toBeInTheDocument()
    expect(container.querySelector('fieldset').firstElementChild.tagName).toBe('LEGEND')
    expect(container.querySelector('fieldset').firstElementChild).toHaveTextContent('Medical history')

    const submitBtn = screen.getByRole('button', { name: /Run assessment/i })
    expect(submitBtn).toBeDisabled()

    fireEvent.click(container.querySelector('[data-field="htn"] [data-value="yes"]'))
    fireEvent.click(container.querySelector('[data-field="dm"] [data-value="no"]'))
    fireEvent.click(container.querySelector('[data-field="cad"] [data-value="no"]'))
    fireEvent.click(container.querySelector('[data-field="appet"] [data-value="good"]'))
    expect(screen.queryByText(/of 24 supplied/i)).toBeNull()
    expect(submitBtn).toBeDisabled()

    fireEvent.click(container.querySelector('[data-field="ane"] [data-value="yes"]'))
    expect(screen.queryByText(/of 24 supplied/i)).toBeNull()
    expect(container.querySelector('.step-observed-chip')).toBeNull()
    expect(submitBtn).not.toBeDisabled()

    fireEvent.click(submitBtn)
    await waitFor(() => expect(postSpy).toHaveBeenCalled())
    const [endpoint, sentPayload] = postSpy.mock.calls[0]
    expect(endpoint).toBe('/assessments/kidney')
    expect(Object.keys(sentPayload).sort()).toEqual(mockSchemas.kidney.fields.map((f) => f.name).sort())
    expect(sentPayload.sc).toBe(2.4)
    expect(sentPayload.htn).toBe('yes')
    expect(sentPayload.sg).toBe('1.015')
    expect(sentPayload.sod).toBeNull()
    expect(sentPayload.rbc).toBeNull()
  })

  it('renders indeterminate result without fake 0.000 score or SHAP chart and handles download', async () => {
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/assessments/kid-ind') {
        return Promise.resolve({
          assessment: {
            id: 'kid-ind',
            module: 'kidney',
            status: 'indeterminate',
            created_at: '2026-11-12T11:05:00+00:00',
            model: { id: 'kidney-catboost', version: 'v1.0' },
            inputs: { age: 61, bp: 80, sc: 2.4, sod: null, pot: '__MISSING__' },
            input_completeness: { observed: 3, total: 24 },
            result: {
              classification: 'indeterminate',
              label: 'Indeterminate kidney screening',
              model_score: null,
              reason: 'Inputs fall outside the model training range.',
              calibrated: false,
              next_steps: ['Ask whether an eGFR test is needed.'],
            },
            explanation: { features: [] },
            limitations: ['The small dataset limits generalisability.'],
          },
        })
      }
      if (path === '/assessment-schemas') return Promise.resolve({ schemas: mockSchemas })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const downloadSpy = vi.spyOn(clientModule.api, 'downloadReport').mockResolvedValue(new Blob(['%PDF']))
    const saveBlobSpy = vi.spyOn(clientModule, 'saveBlob').mockImplementation(() => {})

    renderAssessment('/results/kid-ind')

    await screen.findByText(/Indeterminate.*output withheld/)
    expect(screen.getByText('No score shown')).toBeInTheDocument()
    expect(screen.queryByText('0.000')).toBeNull()
    expect(screen.getByText('No explanation for this output')).toBeInTheDocument()
    expect(screen.getByText('Key inputs')).toBeInTheDocument()
    expect(screen.queryByText('Not provided')).toBeNull()
    expect(screen.getByText('Ask whether an eGFR test is needed.')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Limitations' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: /Download report/i }))
    await waitFor(() => expect(downloadSpy).toHaveBeenCalledWith('kid-ind'))
    expect(saveBlobSpy).toHaveBeenCalled()
  })

  it('withholds tabular results when the saved class conflicts with its threshold', async () => {
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/assessments/cardio-mismatch') {
        return Promise.resolve({
          assessment: {
            id: 'cardio-mismatch',
            module: 'cardiovascular',
            status: 'completed',
            created_at: '2026-11-24T12:12:00+00:00',
            inputs: { age_years: 48, ap_hi: 122, ap_lo: 80 },
            result: {
              classification: 'screen_positive',
              model_score: 0.24,
              decision_threshold: 0.5,
              calibrated: false,
            },
            explanation: { features: [{ name: 'ap_hi', contribution: 0.2 }] },
          },
        })
      }
      if (path === '/assessment-schemas') return Promise.resolve({ schemas: mockSchemas })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })

    renderAssessment('/results/cardio-mismatch')

    await screen.findByText('Indeterminate — output withheld')
    expect(screen.getByText('No score shown')).toBeInTheDocument()
    expect(screen.queryByText('Cardiovascular disease label predicted')).toBeNull()
    expect(screen.queryByText('Model score (uncalibrated)')).toBeNull()
    expect(screen.getByText('No explanation for this output')).toBeInTheDocument()
  })

  it('withholds an MRI finding when the class score map contradicts the predicted class', async () => {
    vi.spyOn(clientModule.api, 'get').mockResolvedValue({
      assessment: {
        id: 'brain-mismatch',
        module: 'brain',
        status: 'completed',
        created_at: '2026-11-24T12:12:00+00:00',
        result: {
          predicted_class: 'no_tumor',
          classification: 'no_tumor_pattern_predicted',
          model_score: 0.8,
          class_scores: { no_tumor: 0.2, glioma: 0.7, meningioma: 0.05, pituitary: 0.05 },
        },
      },
    })

    renderAssessment('/results/brain-mismatch')

    await screen.findByText(/Indeterminate.*output withheld/)
    expect(screen.getByText('No score shown')).toBeInTheDocument()
    expect(screen.queryByText('No tumor pattern predicted')).toBeNull()
    expect(screen.queryByText('0.800')).toBeNull()
  })

  it('preserves BrainResultAssets on brain assessment results', async () => {
    vi.spyOn(clientModule.api, 'get').mockResolvedValue({
      assessment: {
        id: 'brain-1',
        module: 'brain',
        status: 'partial',
        created_at: '2026-11-24T12:12:00+00:00',
        model: { id: 'brain-densenet', version: 'v1.0' },
        segmentation: { status: 'empty_mask', mask_pixel_count: 0, image_pixel_fraction: 0 },
        result: {
          predicted_class: 'no_tumor',
          label: 'Brain MRI classification',
          model_score: 0.91,
          class_scores: { no_tumor: 0.91, glioma: 0.04, meningioma: 0.03, pituitary: 0.02 },
          calibrated: false,
        },
        assets: [{ asset_type: 'original' }, { asset_type: 'gradcam_overlay' }],
        limitations: ['Research use only.'],
      },
    })

    renderAssessment('/results/brain-1')

    await screen.findByRole('heading', { name: 'Assessment result' })
    expect(screen.getByText('No tumor pattern predicted')).toBeInTheDocument()
    expect(screen.getByText('Available image views')).toBeInTheDocument()
    expect(screen.getAllByText('Available')).toHaveLength(2)
    expect(screen.getByText('No region highlighted')).toBeInTheDocument()
    expect(screen.getByText('No region highlighted')).toBeInTheDocument()
    expect(screen.queryByText(/Segmentation absence behavior has not been validated/)).toBeNull()
    expect(screen.getByRole('link', { name: /Open MRI viewer/i })).toHaveAttribute(
      'href',
      '/assessments/brain/brain-1/viewer'
    )
  })

  it('keeps entered diabetes BMI labeled Body mass index (BMI) in entered inputs and SHAP rather than derived', async () => {
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/assessments/diab-res-1') {
        return Promise.resolve({
          assessment: {
            id: 'diab-res-1',
            module: 'diabetes',
            status: 'completed',
            created_at: '2026-11-18T18:40:00+00:00',
            model: { id: 'diabetes-catboost', version: 'v1.0' },
            inputs: { Sex: 0, Age: 8, Education: 5, Income: 6, BMI: 29.4, HighBP: 1 },
            result: {
              classification: 'screen_negative',
              label: 'Diabetes & Prediabetes Screening',
              model_score: 0.24,
              decision_threshold: 0.5,
              calibrated: false,
            },
            explanation: {
              features: [
                { name: 'BMI', display_name: 'Bmi', value: 29.4, contribution: 0.06, direction: 'increases_score' },
              ],
            },
            limitations: ['Survey labels are self-reported.'],
          },
        })
      }
      if (path === '/assessment-schemas') return Promise.resolve({ schemas: mockSchemas })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })

    renderAssessment('/results/diab-res-1')

    await screen.findByText('No diabetes/prediabetes survey label predicted')
    expect(screen.getByText('Model score (uncalibrated)')).toBeInTheDocument()
    expect(screen.getByText('Survey-based screening pattern rather than a blood glucose or HbA1c test.')).toBeInTheDocument()
    expect(screen.queryByText(/clinical diagnosis/i)).toBeNull()
    expect(screen.queryByText(/Body mass index \(derived\)/i)).toBeNull()
    expect(screen.queryByText('Derived on server')).toBeNull()
    expect(screen.getAllByText('Body mass index (BMI)').length).toBeGreaterThanOrEqual(2)
    expect(screen.queryByText('Age group')).toBeNull()
    expect(screen.queryByText('Sex category')).toBeNull()
    expect(screen.queryByText('Income bracket')).toBeNull()
    expect(screen.queryByText('Highest education level')).toBeNull()
    expect(screen.getAllByText('29.4 kg/m²').length).toBeGreaterThanOrEqual(2)
  })

  it('attaches pointer listeners after cardiovascular schema loads and cleans up or disables under gating', async () => {
    stubMedia({ reducedMotion: false, finePointer: true })

    let resolveSchemas
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/assessment-schemas') {
        return new Promise((resolve) => {
          resolveSchemas = resolve
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({
      left: 0,
      top: 0,
      width: 800,
      height: 200,
      right: 800,
      bottom: 200,
      x: 0,
      y: 0,
      toJSON: () => {},
    })
    const addListenerSpy = vi.spyOn(HTMLElement.prototype, 'addEventListener')
    const removeListenerSpy = vi.spyOn(HTMLElement.prototype, 'removeEventListener')

    const { container, unmount } = renderAssessment('/assessments/heart')
    expect(container.querySelector('.assessment-banner')).toBeNull()

    resolveSchemas({ schemas: mockSchemas })
    await screen.findByRole('heading', { name: 'Cardiovascular assessment' })

    const banner = container.querySelector('.assessment-banner')
    expect(banner).toBeInTheDocument()

    const bannerAddCalls = addListenerSpy.mock.calls.filter(
      (call, index) => addListenerSpy.mock.contexts[index] === banner
    )
    const moveRegistration = bannerAddCalls.find(([type]) => type === 'pointermove')
    expect(moveRegistration).toBeTruthy()

    const glow = banner.querySelector('.ecg-pointer-glow')
    expect(glow).toBeInTheDocument()
    fireEvent.pointerMove(banner, { clientX: 800, clientY: 200 })

    await waitFor(() => {
      const transform = glow.style.transform
      expect(transform).toMatch(/translateX\((?!0px\b)[^)]+\)/)
    })

    unmount()
    const bannerRemoveCalls = removeListenerSpy.mock.calls.filter(
      (call, index) => removeListenerSpy.mock.contexts[index] === banner
    )
    expect(bannerRemoveCalls.some(([type, handler]) => type === 'pointermove' && handler === moveRegistration[1])).toBe(
      true
    )

    // Coarse pointer and reduced motion must not attach pointermove on the mounted banner.
    for (const media of [
      { reducedMotion: false, finePointer: false },
      { reducedMotion: true, finePointer: true },
    ]) {
      cleanup()
      addListenerSpy.mockClear()
      stubMedia(media)
      vi.spyOn(clientModule.api, 'get').mockResolvedValue({ schemas: mockSchemas })
      const view = renderAssessment('/assessments/heart')
      await screen.findByRole('heading', { name: 'Cardiovascular assessment' })
      const gatedBanner = view.container.querySelector('.assessment-banner')
      const hasMoveListener = addListenerSpy.mock.calls.some(
        ([type], index) => type === 'pointermove' && addListenerSpy.mock.contexts[index] === gatedBanner
      )
      expect(hasMoveListener).toBe(false)
    }
  })

  it('enforces client-side cross-field cardiovascular bounds, diabetes integer BMI, and kidney lab ranges without submitting', async () => {
    vi.spyOn(clientModule.api, 'get').mockResolvedValue({ schemas: mockSchemas })
    const postSpy = vi.spyOn(clientModule.api, 'post').mockResolvedValue({})

    // Cardiovascular: ap_lo > ap_hi and implausible derived BMI block submission and clear live
    const cardioView = renderAssessment('/assessments/heart')
    await screen.findByRole('heading', { name: 'Cardiovascular assessment' })

    fireEvent.change(cardioView.container.querySelector('input[name="age_years"]'), { target: { value: '48' } })
    fireEvent.click(cardioView.container.querySelector('[data-field="gender"] button'))
    fireEvent.change(cardioView.container.querySelector('input[name="height"]'), { target: { value: '240' } })
    fireEvent.change(cardioView.container.querySelector('input[name="weight"]'), { target: { value: '30' } })
    fireEvent.change(cardioView.container.querySelector('input[name="ap_hi"]'), { target: { value: '110' } })
    fireEvent.change(cardioView.container.querySelector('input[name="ap_lo"]'), { target: { value: '130' } })
    fireEvent.change(cardioView.container.querySelector('select[name="cholesterol"]'), { target: { value: '1' } })
    fireEvent.change(cardioView.container.querySelector('select[name="gluc"]'), { target: { value: '1' } })
    fireEvent.click(cardioView.container.querySelector('[data-field="smoke"] button'))
    fireEvent.click(cardioView.container.querySelector('[data-field="alco"] button'))
    fireEvent.click(cardioView.container.querySelector('[data-field="active"] button'))

    fireEvent.click(screen.getByRole('button', { name: /Run assessment/i }))
    expect(screen.getByText('Must not exceed systolic blood pressure.')).toBeInTheDocument()
    expect(screen.getByText(/Height and weight produce an implausible BMI/i)).toBeInTheDocument()
    expect(postSpy).not.toHaveBeenCalled()

    // Raising systolic pressure above diastolic clears cross-field ap_lo error live
    fireEvent.change(cardioView.container.querySelector('input[name="ap_hi"]'), { target: { value: '140' } })
    expect(screen.queryByText('Must not exceed systolic blood pressure.')).toBeNull()
    expect(screen.getByText(/Height and weight produce an implausible BMI/i)).toBeInTheDocument()

    // Diabetes: decimal BMI is rejected on Step 1 before advancing
    cleanup()
    const diabetesView = renderAssessment('/assessments/diabetes')
    await screen.findByRole('heading', { name: 'Diabetes screening' })
    fireEvent.click(diabetesView.container.querySelector('[data-field="Sex"] button'))
    fireEvent.change(diabetesView.container.querySelector('select[name="Age"]'), { target: { value: '8' } })
    fireEvent.change(diabetesView.container.querySelector('input[name="BMI"]'), { target: { value: '29.4' } })
    fireEvent.change(diabetesView.container.querySelector('select[name="Education"]'), { target: { value: '5' } })
    fireEvent.change(diabetesView.container.querySelector('select[name="Income"]'), { target: { value: '6' } })
    fireEvent.click(screen.getByRole('button', { name: /Next/i }))
    expect(screen.getByText('Enter a whole number.')).toBeInTheDocument()
    expect(screen.getByText('Step 1 of 3')).toBeInTheDocument()
    expect(postSpy).not.toHaveBeenCalled()

    // Kidney: out-of-bounds serum creatinine blocks advancing to Step 4
    cleanup()
    const kidneyView = renderAssessment('/assessments/kidney')
    await screen.findByRole('heading', { name: 'Kidney health assessment' })
    fireEvent.click(screen.getByRole('button', { name: /Next/i }))
    fireEvent.click(screen.getByRole('button', { name: /Next/i }))
    expect(screen.getByText('Step 3 of 4')).toBeInTheDocument()
    fireEvent.change(kidneyView.container.querySelector('input[name="sc"]'), { target: { value: '500' } })
    fireEvent.click(screen.getByRole('button', { name: /Next/i }))
    expect(screen.getByText('Enter a value between 0.1 and 50.')).toBeInTheDocument()
    expect(screen.getByText('Step 3 of 4')).toBeInTheDocument()
    expect(postSpy).not.toHaveBeenCalled()
  })
})
