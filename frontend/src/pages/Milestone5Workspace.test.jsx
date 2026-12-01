import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { AuthProvider } from '../context/AuthContext'
import { ThemeProvider } from '../context/ThemeContext'
import AssistantPage from './AssistantPage'
import AssessmentPages from './AssessmentPages'
import HistoryPage from './HistoryPage'
import ProfilePage from './ProfilePage'
import { OnboardingPage } from './PublicPages'
import * as clientModule from '../api/client'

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

function LocationProbe() {
  const location = useLocation()
  return <span data-testid="location-probe">{`${location.pathname}${location.search}`}</span>
}

function renderWorkspace(route, element) {
  const initialEntries = Array.isArray(route) ? route : [route]
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={initialEntries}>
          <LocationProbe />
          <Routes>
            <Route path="/onboarding" element={<OnboardingPage />} />
            <Route path="/assistant" element={<AssistantPage />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/signin" element={<h1>Signed out target</h1>} />
            <Route path="/dashboard" element={<h1>Dashboard target</h1>} />
            <Route path="/results/:assessmentId" element={<h1>Result target</h1>} />
            <Route path="/assessments/brain/:assessmentId/viewer" element={<h1>MRI viewer target</h1>} />
            <Route path="/assessments/heart" element={<h1>Heart form target</h1>} />
            {element}
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  )
}

const baseProfile = {
  user_id: 1,
  date_of_birth: '1980-05-12',
  sex: 'female',
  height_cm: 165,
  weight_kg: 68,
  smoking_status: 'never',
  physical_activity: 'moderate',
  medical_conditions: ['Hypertension'],
  known_allergies: ['Penicillin'],
  current_medications: ['Amlodipine'],
  family_history: ['Type 2 diabetes'],
  assistant_context_consent: true,
}

describe('Milestone 5 restored pages', () => {
  beforeEach(() => {
    localStorage.clear()
    delete document.documentElement.dataset.theme
    stubMedia()
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('AssistantPage keeps compact context panel, IME/Shift+Enter guard, error retry, reduced-motion scroll, consent persistence, and reopen reset', async () => {
    stubMedia({ reducedMotion: true })
    const scrollSpy = vi.fn()
    Element.prototype.scrollTo = scrollSpy

    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex', email: 'alex@example.test' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: { ...baseProfile, assistant_context_consent: true } })
      if (path === '/ready') return Promise.resolve({ status: 'ready', medical_assistant: 'configured_unverified' })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const postSpy = vi
      .spyOn(clientModule.api, 'post')
      .mockResolvedValueOnce({
        status: 'success',
        response_type: 'medication_information',
        urgency: 'routine',
        summary: 'Ibuprofen is an OTC non-steroidal anti-inflammatory medicine.',
        clarifying_questions: ['Do you have kidney disease or stomach ulcers?'],
        key_points: [],
        medication_information: [
          {
            generic_name: 'Ibuprofen',
            brand_names: [],
            medication_class: 'NSAID',
            common_uses: ['Temporary relief of minor aches and pains'],
            important_precautions: ['May affect kidney function or raise blood pressure'],
            prescription_status: 'otc',
            source_ids: ['dm-1'],
            product_label_id: 'abc',
            product_label_title: 'Ibuprofen Tablet Label',
            label_updated: '2026-01-10',
          },
        ],
        next_steps: ['Ask a pharmacist before taking it with blood-pressure medicines.'],
        warning_signs: [],
        sources: [
          {
            id: 'dm-1',
            title: 'Ibuprofen Drug Information',
            url: 'https://medlineplus.gov/druginfo/meds/a682159.html',
            provider: 'MedlinePlus',
            retrieved_at: '2026-11-28T10:00:00Z',
          },
          {
            id: 'unsafe-1',
            title: 'Unsafe HTTP link',
            url: 'http://example.com/bad',
            provider: 'Other',
            retrieved_at: '2026-11-28T10:00:00Z',
          },
        ],
        limitations: ['General labeling information only.'],
        tools_used: ['lookup_medication'],
      })
      .mockRejectedValueOnce(new Error('Network timeout'))
      .mockResolvedValueOnce({
        status: 'success',
        response_type: 'urgent_guidance',
        urgency: 'urgent',
        summary: 'Chest pain can require immediate emergency evaluation.',
        clarifying_questions: [],
        key_points: [],
        medication_information: [],
        next_steps: ['Contact local emergency services now.'],
        warning_signs: ['Shortness of breath or fainting'],
        sources: [],
        limitations: ['Not a triage tool.'],
        tools_used: [],
      })

    const { unmount } = renderWorkspace('/assistant')

    await screen.findByRole('heading', { name: 'MDDS Medical Assistant' })
    expect(screen.getByRole('heading', { name: 'How can I help you today?' })).toBeInTheDocument()
    expect(document.querySelector('.assistant-hero .eyebrow')).toBeNull()
    expect(screen.queryByText(/Hi alex/i)).toBeNull()
    expect(screen.queryByText(/^Medical assistant$/i)).toBeNull()
    expect(screen.getByTestId('ai-doctor-illustration')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Understand my MRI result' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'What should I discuss with my doctor?' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Check medication information' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Understand my assessment' })).toBeInTheDocument()
    expect(document.querySelector('.assistant-hero')).not.toHaveClass('is-compact')

    expect(screen.queryByText(/Off by default each turn/i)).toBeNull()
    expect(screen.queryByText(/simulated/i)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Clear conversation' })).toBeNull()
    expect(screen.queryByText(/What the assistant won’t do/i)).toBeNull()
    expect(screen.queryByText(/Can I take ibuprofen/i)).toBeNull()
    expect(screen.queryByText(/Provider is configured; live model availability is verified on send/i)).toBeNull()
    expect(screen.queryByText(/For emergencies, call your local emergency number/i)).toBeNull()
    expect(screen.queryByText(/Shares profile and recent screening summaries/i)).toBeNull()
    expect(screen.queryByText(/Sources from MedlinePlus and DailyMed are retrieved when available/i)).toBeNull()
    expect(screen.queryByTestId('neural-atmosphere')).toBeNull()
    expect(screen.queryByRole('complementary', { name: 'Shared context' })).toBeNull()
    expect(screen.queryByText(/Configured · ready to try|Checking status|Status unknown|Not configured/i)).toBeNull()

    // The assistant opens directly on useful content without a workflow rail.
    expect(screen.queryByRole('list', { name: 'Assistant steps' })).toBeNull()
    expect(screen.queryByText(/Choose a quick topic|Review the answer|Follow-up/)).toBeNull()

    // On-demand Context button opens dialog with saved consent, in-chat opt-in, and privacy link
    const ctxBtn = screen.getByRole('button', { name: /Context/i })
    fireEvent.click(ctxBtn)
    const ctxDialog = screen.getByRole('dialog', { name: 'Shared context' })
    expect(within(ctxDialog).getByText('Saved profile consent')).toBeInTheDocument()
    expect(within(ctxDialog).getByText('Enabled')).toBeInTheDocument()
    expect(within(ctxDialog).getByText('In-chat opt-in')).toBeInTheDocument()
    expect(within(ctxDialog).getByRole('link', { name: /Privacy settings/i })).toHaveAttribute('href', '/profile?tab=privacy')
    fireEvent.click(within(ctxDialog).getByRole('button', { name: 'Close dialog' }))

    const optIn = screen.getByLabelText('Allow saved profile and assessment context in this chat')
    expect(optIn).not.toBeChecked()
    fireEvent.click(ctxBtn)
    const openedDialog = screen.getByRole('dialog', { name: 'Shared context' })
    fireEvent.click(within(openedDialog).getByRole('button', { name: 'Enable in-chat opt-in' }))
    expect(within(openedDialog).getByText('Active in this chat')).toBeInTheDocument()
    fireEvent.click(within(openedDialog).getByRole('button', { name: 'Close dialog' }))
    expect(optIn).toBeChecked()
    expect(ctxBtn).toHaveTextContent('Context (On)')

    // First message via starter chip compacts hero and reuses AI Doctor illustration as avatar.
    fireEvent.click(screen.getByRole('button', { name: 'Check medication information' }))
    expect(document.querySelector('.assistant-hero')).toHaveClass('is-compact')
    await waitFor(() =>
      expect(postSpy).toHaveBeenNthCalledWith(1, '/assistant/chat', {
        message: 'Check medication information',
        use_patient_context: true,
      }),
    )
    expect(await screen.findByRole('link', { name: /Ibuprofen Drug Information/i })).toHaveAttribute(
      'href',
      'https://medlineplus.gov/druginfo/meds/a682159.html',
    )
    expect(screen.queryByRole('list', { name: 'Assistant steps' })).toBeNull()
    expect(document.querySelector('.assistant-avatar [data-testid="ai-doctor-illustration"]')).toBeInTheDocument()
    expect(screen.queryByText('Unsafe HTTP link')).toBeNull()
    expect(screen.queryByRole('button', { name: /Retry/i })).toBeNull()
    expect(scrollSpy).toHaveBeenLastCalledWith(expect.objectContaining({ behavior: 'auto' }))

    // IME composing Enter and Shift+Enter do not send while drafting remains unobstructed.
    const composer = screen.getByLabelText('Your question')
    fireEvent.change(composer, { target: { value: 'I have chest pain right now' } })
    fireEvent.keyDown(composer, { key: 'Enter', keyCode: 229 })
    fireEvent.keyDown(composer, { key: 'Enter', shiftKey: true })
    expect(postSpy).toHaveBeenCalledTimes(1)

    // Enter sends and fails -> Retry button appears -> Retry succeeds with urgent guidance
    fireEvent.keyDown(composer, { key: 'Enter' })
    expect(await screen.findByText('Network timeout')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() =>
      expect(postSpy).toHaveBeenNthCalledWith(3, '/assistant/chat', {
        message: 'I have chest pain right now',
        use_patient_context: true,
        conversation_history: [
          { role: 'user', content: 'Check medication information' },
          { role: 'assistant', content: 'Ibuprofen is an OTC non-steroidal anti-inflammatory medicine.' },
        ],
      }),
    )
    expect(await screen.findByText(/Seek urgent medical care now/i)).toBeInTheDocument()
    expect(optIn).toBeChecked()

    // Reopening the page starts in-chat opt-in off again
    unmount()
    renderWorkspace('/assistant')
    const reopenedOptIn = await screen.findByLabelText('Allow saved profile and assessment context in this chat')
    expect(reopenedOptIn).not.toBeChecked()
  })

  it('AssistantPage gates requests off when saved consent is false and displays service-unavailable feedback', async () => {
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: { ...baseProfile, assistant_context_consent: false } })
      if (path === '/ready') return Promise.resolve({ status: 'degraded', medical_assistant: 'unavailable' })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const postSpy = vi.spyOn(clientModule.api, 'post').mockRejectedValueOnce(
      new clientModule.ApiError('Unavailable', {
        status: 503,
        details: {
          status: 'service_unavailable',
          response_type: 'service_unavailable',
          urgency: 'routine',
          summary: 'The medical assistant is not configured right now.',
          limitations: ['API configuration missing.'],
        },
      }),
    )

    renderWorkspace('/assistant')
    await screen.findByRole('heading', { name: 'MDDS Medical Assistant' })
    await waitFor(() => expect(screen.getByRole('link', { name: /Profile & settings/i })).toHaveAttribute('href', '/profile?tab=privacy'))
    expect(screen.queryByText(/Not configured|Configured · ready to try|Checking status|Status unknown/i)).toBeNull()
    expect(screen.queryByLabelText('Allow saved profile and assessment context in this chat')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Understand my assessment' }))
    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith('/assistant/chat', {
        message: 'Understand my assessment',
        use_patient_context: false,
      }),
    )
    expect(await screen.findByText('The medical assistant is not configured right now.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Retry/i })).toBeNull()
  })

  it('AssistantPage scrolls newest urgent banner immediately to the top of the internal list without scrolling the window', async () => {
    const windowScrollSpy = vi.fn()
    vi.stubGlobal('scrollTo', windowScrollSpy)
    const listScrollSpy = vi.fn(function ({ top }) {
      this.scrollTop = top
    })
    Element.prototype.scrollTo = listScrollSpy

    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: baseProfile })
      if (path === '/ready') return Promise.resolve({ status: 'ready', medical_assistant: 'configured_unverified' })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    vi.spyOn(clientModule.api, 'post')
      .mockResolvedValueOnce({
        status: 'success',
        response_type: 'urgent_guidance',
        urgency: 'urgent',
        summary: 'Chest pain can be a medical emergency.',
        clarifying_questions: [],
        key_points: [],
        medication_information: [],
        next_steps: ['Call local emergency services now.'],
        warning_signs: ['Sweating, shortness of breath, fainting.'],
        sources: [],
        limitations: ['Not a diagnosis.'],
        tools_used: [],
      })
      .mockResolvedValueOnce({
        status: 'success',
        response_type: 'medical_information',
        urgency: 'routine',
        summary: 'Follow-up answer.',
        clarifying_questions: [],
        key_points: [],
        medication_information: [],
        next_steps: [],
        warning_signs: [],
        sources: [],
        limitations: [],
        tools_used: [],
      })

    renderWorkspace('/assistant')
    const composer = await screen.findByLabelText('Your question')
    const list = document.querySelector('.assistant-message-list')
    Object.defineProperty(list, 'scrollHeight', { value: 920, configurable: true })

    const rectSpy = vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function () {
      if (this === list) return { top: 170, bottom: 480, height: 310 }
      if (this.classList?.contains('urgent-banner')) return { top: -173, bottom: -38, height: 135 }
      return { top: 0, bottom: 0, height: 0 }
    })

    fireEvent.change(composer, { target: { value: 'I have chest pain right now.' } })
    fireEvent.keyDown(composer, { key: 'Enter' })

    expect(await screen.findByText(/Seek urgent medical care now/i)).toBeInTheDocument()
    expect(listScrollSpy).toHaveBeenLastCalledWith({ top: 569, behavior: 'instant' })
    expect(windowScrollSpy).not.toHaveBeenCalled()

    // Following normal turn returns to bottom scroll
    fireEvent.change(composer, { target: { value: 'What should I ask next?' } })
    fireEvent.keyDown(composer, { key: 'Enter' })
    expect(await screen.findByText('Follow-up answer.')).toBeInTheDocument()
    expect(listScrollSpy).toHaveBeenLastCalledWith({ top: 920, behavior: 'smooth' })
    rectSpy.mockRestore()
  })

  it('AssistantPage treats HTTP 503 /ready configured_unverified as configured, shows unknown on network errors, and retries structured service errors', async () => {
    let resolveReady
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: baseProfile })
      if (path === '/ready') {
        return new Promise((_resolve, reject) => {
          resolveReady = reject
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const postSpy = vi
      .spyOn(clientModule.api, 'post')
      .mockRejectedValueOnce(
        new clientModule.ApiError('Rate limited', {
          status: 429,
          details: {
            status: 'service_unavailable',
            response_type: 'service_unavailable',
            urgency: 'routine',
            summary: 'The upstream provider rate-limited this request.',
            limitations: ['Upstream rate limit hit; retry shortly.'],
          },
        }),
      )
      .mockResolvedValueOnce({
        status: 'success',
        response_type: 'medical_information',
        urgency: 'routine',
        summary: 'Recovered after transient rate limit.',
        clarifying_questions: [],
        key_points: [],
        medication_information: [],
        next_steps: [],
        warning_signs: [],
        sources: [],
        limitations: [],
        tools_used: [],
      })

    renderWorkspace('/assistant')
    await screen.findByRole('heading', { name: 'MDDS Medical Assistant' })
    expect(screen.queryByText(/Checking status|Configured · ready to try|Status unknown|Not configured/i)).toBeNull()
    expect(screen.queryByTestId('neural-atmosphere')).toBeNull()

    // /api/ready often returns HTTP 503 when an unrelated ML model is not loaded yet; readiness state still enables Retry without header pill
    resolveReady(
      new clientModule.ApiError('HTTP 503', {
        status: 503,
        details: {
          status: 'degraded',
          medical_assistant: 'configured_unverified',
          medical_assistant_live_verified: false,
        },
      }),
    )

    await waitFor(() => expect(clientModule.api.get).toHaveBeenCalledWith('/ready'))
    expect(screen.queryByText(/Configured · ready to try|Not configured|Service unavailable/i)).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Check medication information' }))
    expect(await screen.findByText('The upstream provider rate-limited this request.')).toBeInTheDocument()
    const retryBtn = screen.getByRole('button', { name: 'Retry' })
    fireEvent.click(retryBtn)

    await waitFor(() => expect(postSpy).toHaveBeenCalledTimes(2))
    expect(await screen.findByText('Recovered after transient rate limit.')).toBeInTheDocument()

    // Network/readiness error without details omits header badge while keeping retry available
    cleanup()
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: baseProfile })
      if (path === '/ready') return Promise.reject(new TypeError('Failed to fetch'))
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    renderWorkspace('/assistant')
    await screen.findByRole('heading', { name: 'MDDS Medical Assistant' })
    expect(screen.queryByText(/Status unknown|Not configured|Configured · ready to try|Checking status/i)).toBeNull()
  })

  it('AssistantPage maps citation/response validation failures to a concise calm state while keeping real Retry without header readiness pill', async () => {
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: baseProfile })
      if (path === '/ready') {
        return Promise.resolve({
          status: 'ready',
          medical_assistant: 'configured_unverified',
          medical_assistant_live_verified: false,
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const postSpy = vi
      .spyOn(clientModule.api, 'post')
      .mockRejectedValueOnce(
        new clientModule.ApiError('Validation failed', {
          status: 503,
          details: {
            status: 'service_unavailable',
            response_type: 'service_unavailable',
            urgency: 'routine',
            summary:
              'I could not safely validate an evidence-grounded response this time. Please retry, or consult a qualified clinician for personal medical decisions.',
            limitations: ['The model response or its citations did not pass validation.'],
          },
        }),
      )
      .mockResolvedValueOnce({
        status: 'success',
        response_type: 'medical_information',
        urgency: 'routine',
        summary: 'Grounded guidance after retry.',
        clarifying_questions: [],
        key_points: [],
        medication_information: [],
        next_steps: [],
        warning_signs: [],
        sources: [],
        limitations: [],
        tools_used: [],
      })

    renderWorkspace('/assistant')
    await screen.findByRole('heading', { name: 'MDDS Medical Assistant' })
    expect(screen.queryByText(/Configured · ready to try|Not configured|Checking status|Status unknown/i)).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Understand my MRI result' }))

    expect(await screen.findByText('Answer not verified')).toBeInTheDocument()
    expect(screen.getByText('I couldn’t verify a grounded answer. Please try again.')).toBeInTheDocument()
    expect(screen.queryByText('Service unavailable')).toBeNull()
    expect(screen.queryByText(/could not safely validate an evidence-grounded response/i)).toBeNull()
    expect(screen.queryByText(/The model response or its citations did not pass validation\./i)).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() =>
      expect(postSpy).toHaveBeenNthCalledWith(2, '/assistant/chat', {
        message: 'Understand my MRI result',
        use_patient_context: false,
      }),
    )
    expect(await screen.findByText('Grounded guidance after retry.')).toBeInTheDocument()
  })

  it('HistoryPage keeps server-backed module filter, ignores stale overlapping loads, downloads PDFs, and steps back when deleting the last item on page 2', async () => {
    let resolveSlowModule
    const slowDiabetesPromise = new Promise((resolve) => {
      resolveSlowModule = resolve
    })

    const getSpy = vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/assessments?page=1&per_page=10') {
        return Promise.resolve({
          assessments: {
            items: [
              {
                id: 'brain-1',
                module: 'brain',
                created_at: '2026-11-26T16:30:00Z',
                status: 'complete',
                model: { id: 'brain-eb2', version: 'v1.0' },
                result: { predicted_class: 'glioma', model_score: 0.942 },
              },
            ],
            page: 1,
            per_page: 10,
            total: 2,
            pages: 2,
          },
        })
      }
      if (path === '/assessments?page=2&per_page=10') {
        return Promise.resolve({
          assessments: {
            items: [
              {
                id: 'kid-1',
                module: 'kidney',
                created_at: '2026-11-12T11:05:00Z',
                status: 'indeterminate',
                model: { id: 'kidney-cb', version: 'v1.0' },
                result: { classification: 'indeterminate', model_score: null, reason: 'input outside reliable range' },
              },
            ],
            page: 2,
            per_page: 10,
            total: 2,
            pages: 2,
          },
        })
      }
      if (path === '/assessments?page=1&per_page=10&module=diabetes') {
        return slowDiabetesPromise
      }
      if (path === '/assessments?page=1&per_page=10&module=cardiovascular') {
        return Promise.resolve({
          assessments: {
            items: [
              {
                id: 'heart-1',
                module: 'cardiovascular',
                created_at: '2026-11-24T12:12:00Z',
                status: 'complete',
                model: { id: 'cardio-cb', version: 'v1.0' },
                result: { classification: 'screen_positive', model_score: 0.71 },
                patient_interpretation: {
                  state: 'screening_finding',
                  main_finding: 'Cardiovascular check flagged for follow-up',
                  what_it_means: 'Your measurements matched a screening pattern.',
                  what_to_do_next: ['Discuss with your doctor.'],
                  important_note: null,
                },
              },
            ],
            page: 1,
            per_page: 10,
            total: 1,
            pages: 1,
          },
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const downloadSpy = vi.spyOn(clientModule.api, 'downloadReport').mockResolvedValue(new Blob(['%PDF']))
    const saveBlobSpy = vi.spyOn(clientModule, 'saveBlob').mockImplementation(() => {})
    const deleteSpy = vi.spyOn(clientModule.api, 'delete').mockResolvedValue({ status: 'success' })

    renderWorkspace('/history')

    await screen.findByText('Brain MRI analysis')
    expect(screen.queryByLabelText('Date')).toBeNull()
    expect(screen.queryByText(/Historical scores are shown as recorded/i)).toBeNull()
    expect(screen.getByText('2 saved')).toBeInTheDocument()
    expect(screen.getByText('MRI screening result is uncertain')).toBeInTheDocument()
    expect(screen.queryByText(/0\.942/)).toBeNull()
    expect(screen.queryByText(/model score/i)).toBeNull()
    expect(screen.getByRole('link', { name: 'Open Brain MRI analysis' })).toHaveAttribute(
      'href',
      '/assessments/brain/brain-1/viewer',
    )

    // Download PDF report
    fireEvent.click(screen.getByRole('button', { name: 'Download report for Brain MRI analysis' }))
    await waitFor(() => expect(downloadSpy).toHaveBeenCalledWith('brain-1'))
    expect(saveBlobSpy).toHaveBeenCalled()

    // Overlapping filter change: slow diabetes resolves after fast cardiovascular -> must not show stale diabetes row
    fireEvent.change(screen.getByLabelText('Assessment'), { target: { value: 'diabetes' } })
    fireEvent.change(screen.getByLabelText('Assessment'), { target: { value: 'cardiovascular' } })
    await screen.findByText('Cardiovascular assessment')
    resolveSlowModule({
      assessments: {
        items: [
          {
            id: 'diab-stale',
            module: 'diabetes',
            created_at: '2026-11-18T18:40:00Z',
            status: 'complete',
            result: { classification: 'screen_negative', model_score: 0.24 },
          },
        ],
        page: 1,
        per_page: 10,
        total: 1,
        pages: 1,
      },
    })
    await waitFor(() => expect(screen.queryByText('Diabetes screening')).toBeNull())
    expect(screen.getByText('Cardiovascular assessment')).toBeInTheDocument()
    expect(screen.getByText('Cardiovascular check flagged for follow-up')).toBeInTheDocument()
    expect(screen.queryByText(/0\.71/)).toBeNull()

    // Go back to All types, paginate to page 2, delete the only item on page 2 -> steps back to page 1
    fireEvent.change(screen.getByLabelText('Assessment'), { target: { value: 'all' } })
    await screen.findByText('Brain MRI analysis')
    fireEvent.click(screen.getByRole('button', { name: 'Next page' }))
    await screen.findByText('Kidney health assessment')
    expect(screen.getByText('Screening result is uncertain')).toBeInTheDocument()
    expect(screen.queryByText(/No score/i)).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Delete Kidney health assessment' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete this assessment?' })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete assessment' }))
    await waitFor(() => expect(deleteSpy).toHaveBeenCalledWith('/assessments/kid-1'))
    await waitFor(() => expect(getSpy).toHaveBeenLastCalledWith('/assessments?page=1&per_page=10', expect.any(Object)))
    expect(await screen.findByText('Brain MRI analysis')).toBeInTheDocument()
  })

  it('ProfilePage renders concise read-only account, medical save/cancel, theme switch, single Groq disclosure, and onboarding targets ?tab=medical', async () => {
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex', email: 'alex@example.test' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: baseProfile })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const patchSpy = vi.spyOn(clientModule.api, 'patch').mockResolvedValue({
      profile: { ...baseProfile, weight_kg: 70, assistant_context_consent: false },
    })
    const deleteSpy = vi.spyOn(clientModule.api, 'delete').mockImplementation((path) => {
      if (path === '/patient/profile') {
        return Promise.resolve({
          profile: {
            ...baseProfile,
            date_of_birth: null,
            sex: null,
            height_cm: null,
            weight_kg: null,
            smoking_status: null,
            physical_activity: null,
            medical_conditions: [],
            known_allergies: [],
            current_medications: [],
            family_history: [],
            assistant_context_consent: false,
          },
        })
      }
      if (path === '/patient/chat-history') return Promise.resolve({ status: 'success' })
      return Promise.reject(new Error(`Unexpected DELETE ${path}`))
    })
    const postSpy = vi.spyOn(clientModule.api, 'post').mockResolvedValue({ status: 'success' })

    const { unmount } = renderWorkspace('/onboarding')
    await waitFor(() => expect(clientModule.api.get).toHaveBeenCalledWith('/auth/me'))
    fireEvent.click(screen.getByRole('button', { name: /Set up my profile/ }))
    expect(screen.getByTestId('location-probe')).toHaveTextContent('/profile?tab=medical')
    expect(await screen.findByRole('tab', { name: 'Medical profile' })).toHaveAttribute('aria-selected', 'true')
    unmount()

    renderWorkspace('/profile')

    // Account tab default shows real read-only username/email
    await screen.findByRole('heading', { name: 'Profile & settings' })
    expect(screen.getByLabelText('Username')).toBeDisabled()
    expect(screen.getByLabelText('Username')).toHaveValue('alex')
    expect(screen.getByLabelText('Email')).toBeDisabled()
    expect(screen.getByLabelText('Email')).toHaveValue('alex@example.test')

    // Medical profile tab edits & cancels, then edits & saves exact API payload
    fireEvent.click(screen.getByRole('tab', { name: 'Medical profile' }))
    const weightInput = screen.getByLabelText(/Weight/i)
    expect(weightInput).toHaveValue(68)
    fireEvent.change(weightInput, { target: { value: '70' } })
    expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(weightInput).toHaveValue(68)

    fireEvent.change(weightInput, { target: { value: '70' } })
    fireEvent.click(screen.getByRole('tab', { name: 'Privacy' }))
    expect(screen.getByText(/sent to Groq only when both this setting and your in-chat opt-in are on/i)).toBeInTheDocument()
    expect(screen.getByText(/MRI images are excluded/i)).toBeInTheDocument()

    const consentCheckbox = screen.getByLabelText('Allow relevant profile context')
    expect(consentCheckbox).toBeChecked()
    fireEvent.click(consentCheckbox)
    fireEvent.click(screen.getByRole('button', { name: /Save profile/ }))

    await waitFor(() =>
      expect(patchSpy).toHaveBeenCalledWith('/patient/profile', {
        date_of_birth: '1980-05-12',
        sex: 'female',
        height_cm: 165,
        weight_kg: 70,
        smoking_status: 'never',
        physical_activity: 'moderate',
        assistant_context_consent: false,
        medical_conditions: ['Hypertension'],
        known_allergies: ['Penicillin'],
        current_medications: ['Amlodipine'],
        family_history: ['Type 2 diabetes'],
      }),
    )
    expect(await screen.findByText('Your profile has been updated.')).toBeInTheDocument()

    // Clear health profile dialog & Delete assistant history dialog
    fireEvent.click(screen.getByRole('button', { name: 'Clear health profile' }))
    const clearDialog = screen.getByRole('dialog', { name: 'Clear your health profile?' })
    fireEvent.click(within(clearDialog).getByRole('button', { name: 'Clear health profile' }))
    await waitFor(() => expect(deleteSpy).toHaveBeenCalledWith('/patient/profile'))
    expect(await screen.findByText('Your health profile was cleared. Assessment history was not deleted.')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Delete assistant history' }))
    const chatDialog = screen.getByRole('dialog', { name: 'Delete stored assistant chat history?' })
    fireEvent.click(within(chatDialog).getByRole('button', { name: 'Delete assistant history' }))
    await waitFor(() => expect(deleteSpy).toHaveBeenCalledWith('/patient/chat-history'))
    expect(await screen.findByText('Stored assistant chat history was deleted.')).toBeInTheDocument()

    // Appearance tab switches theme cleanly
    fireEvent.click(screen.getByRole('tab', { name: 'Appearance' }))
    fireEvent.click(screen.getByRole('radio', { name: 'Dark' }))
    expect(document.documentElement.dataset.theme).toBe('dark')

    // Account tab Sign out works cleanly
    fireEvent.click(screen.getByRole('tab', { name: 'Account' }))
    fireEvent.click(screen.getByRole('button', { name: /Sign out/ }))
    await waitFor(() => expect(postSpy).toHaveBeenCalledWith('/auth/logout', {}))
    expect(await screen.findByRole('heading', { name: 'Signed out target' })).toBeInTheDocument()
  })

  it('AssistantPage sends at most six recent rendered turns clipped to 1000 chars and preserves starter prompts', async () => {
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: baseProfile })
      if (path === '/ready') return Promise.resolve({ status: 'ready', medical_assistant: 'available' })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const longSummary = `S:${'a'.repeat(1200)}`
    const postSpy = vi.spyOn(clientModule.api, 'post').mockImplementation((_path, body) => {
      const n = postSpy.mock.calls.length
      return Promise.resolve({
        status: 'success',
        response_type: 'medical_information',
        urgency: 'routine',
        summary: n === 3 ? longSummary : `Reply to ${body.message}`,
        clarifying_questions: [],
        key_points: [],
        medication_information: [],
        next_steps: [],
        warning_signs: [],
        sources: [],
        limitations: [],
        tools_used: [],
      })
    })

    renderWorkspace('/assistant')
    await screen.findByRole('heading', { name: 'MDDS Medical Assistant' })
    for (const starter of [
      'Understand my MRI result',
      'What should I discuss with my doctor?',
      'Check medication information',
      'Understand my assessment',
    ]) {
      expect(screen.getByRole('button', { name: starter })).toBeInTheDocument()
    }

    const optIn = await screen.findByLabelText('Allow saved profile and assessment context in this chat')
    fireEvent.click(optIn)
    expect(optIn).toBeChecked()

    const composer = screen.getByLabelText('Your question')
    for (const q of ['Question 1', 'Question 2', 'Question 3', 'Question 4', 'Question 5']) {
      fireEvent.change(composer, { target: { value: q } })
      fireEvent.keyDown(composer, { key: 'Enter' })
      await screen.findByText(q === 'Question 3' ? longSummary : `Reply to ${q}`)
    }

    const fifthPayload = postSpy.mock.calls[4][1]
    expect(fifthPayload.use_patient_context).toBe(true)
    expect(fifthPayload.conversation_history).toHaveLength(6)
    expect(fifthPayload.conversation_history).toEqual([
      { role: 'user', content: 'Question 2' },
      { role: 'assistant', content: 'Reply to Question 2' },
      { role: 'user', content: 'Question 3' },
      { role: 'assistant', content: longSummary.slice(0, 1000) },
      { role: 'user', content: 'Question 4' },
      { role: 'assistant', content: 'Reply to Question 4' },
    ])
    for (const turn of fifthPayload.conversation_history) {
      expect(turn.content.length).toBeGreaterThanOrEqual(1)
      expect(turn.content.length).toBeLessThanOrEqual(1000)
    }
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
  })

  it('AssistantPage stores assessment_reference.id only with dual consent and clears it on opt-out, reset, or unmount', async () => {
    const returnedId = '33333333-3333-4333-8333-333333333333'
    const secondId = '55555555-5555-4555-8555-555555555555'
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: { ...baseProfile, assistant_context_consent: true } })
      if (path === '/ready') return Promise.resolve({ status: 'ready', medical_assistant: 'available' })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const postSpy = vi
      .spyOn(clientModule.api, 'post')
      .mockResolvedValueOnce({
        status: 'success',
        response_type: 'assessment_explanation',
        urgency: 'routine',
        summary: 'First assessment explanation.',
        assessment_reference: { id: returnedId, module: 'kidney' },
        sources: [],
        limitations: [],
        tools_used: ['get_assessment_results'],
      })
      .mockResolvedValue({
        status: 'success',
        response_type: 'assessment_explanation',
        urgency: 'routine',
        summary: 'Follow-up answer.',
        assessment_reference: { id: secondId, module: 'kidney' },
        sources: [],
        limitations: [],
        tools_used: [],
      })

    const { unmount } = renderWorkspace('/assistant')
    const optIn = await screen.findByLabelText('Allow saved profile and assessment context in this chat')
    fireEvent.click(optIn)
    expect(optIn).toBeChecked()

    const composer = screen.getByLabelText('Your question')
    fireEvent.change(composer, { target: { value: 'Explain my latest kidney check' } })
    fireEvent.keyDown(composer, { key: 'Enter' })
    await screen.findByText('First assessment explanation.')
    expect(postSpy.mock.calls[0][1]).not.toHaveProperty('assessment_id')

    // Follow-up while both consent conditions remain enabled sends returned assessment_id
    fireEvent.change(composer, { target: { value: 'What should I ask my doctor?' } })
    fireEvent.keyDown(composer, { key: 'Enter' })
    await screen.findByText('Follow-up answer.')
    expect(postSpy.mock.calls[1][1]).toMatchObject({
      message: 'What should I ask my doctor?',
      use_patient_context: true,
      assessment_id: returnedId,
    })

    // Unchecking in-chat opt-in clears active ID immediately (re-enabling does not restore cleared ID)
    fireEvent.click(optIn)
    expect(optIn).not.toBeChecked()
    fireEvent.click(optIn)
    expect(optIn).toBeChecked()

    postSpy.mockResolvedValueOnce({
      status: 'success',
      response_type: 'medical_information',
      urgency: 'routine',
      summary: 'After re-opt-in without stale ID.',
      sources: [],
      limitations: [],
      tools_used: [],
    })
    fireEvent.change(composer, { target: { value: 'New question after toggle' } })
    fireEvent.keyDown(composer, { key: 'Enter' })
    await screen.findByText('After re-opt-in without stale ID.')
    expect(postSpy.mock.calls[2][1]).not.toHaveProperty('assessment_id')

    // Receive an ID again, then reset conversation via New chat and verify cleared ID + starter prompts return
    postSpy.mockResolvedValueOnce({
      status: 'success',
      response_type: 'assessment_explanation',
      urgency: 'routine',
      summary: 'Fresh linked turn.',
      assessment_reference: { id: returnedId, module: 'kidney' },
      sources: [],
      limitations: [],
      tools_used: [],
    })
    fireEvent.change(composer, { target: { value: 'Link again' } })
    fireEvent.keyDown(composer, { key: 'Enter' })
    await screen.findByText('Fresh linked turn.')

    fireEvent.click(screen.getByRole('button', { name: 'New chat' }))
    expect(screen.getByRole('button', { name: 'Understand my MRI result' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Understand my assessment' })).toBeInTheDocument()

    postSpy.mockResolvedValueOnce({
      status: 'success',
      response_type: 'medical_information',
      urgency: 'routine',
      summary: 'Fresh post-reset reply.',
      sources: [],
      limitations: [],
      tools_used: [],
    })
    fireEvent.change(composer, { target: { value: 'Post reset turn' } })
    fireEvent.keyDown(composer, { key: 'Enter' })
    await screen.findByText('Fresh post-reset reply.')
    expect(postSpy.mock.calls[4][1]).not.toHaveProperty('assessment_id')
    expect(postSpy.mock.calls[4][1]).not.toHaveProperty('conversation_history')
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)

    unmount()
  })

  it('AssistantPage accepts assessment ID from result navigation state only when both consent conditions are enabled', async () => {
    const assessmentId = '66666666-6666-4666-8666-666666666666'
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === `/assessments/${assessmentId}`) {
        return Promise.resolve({
          assessment: {
            id: assessmentId,
            module: 'cardiovascular',
            status: 'completed',
            created_at: '2026-11-30T10:00:00+00:00',
            result: { classification: 'screen_positive' },
            patient_interpretation: {
              state: 'screening_finding',
              main_finding: 'Cardiovascular screening finding noted',
              what_it_means: 'Discuss with a doctor.',
              what_to_do_next: ['Schedule a check-up.'],
              important_note: null,
            },
          },
        })
      }
      if (path === '/assessment-schemas') return Promise.resolve({ schemas: {} })
      if (path === '/patient/profile') return Promise.resolve({ profile: { ...baseProfile, assistant_context_consent: true } })
      if (path === '/ready') return Promise.resolve({ status: 'ready', medical_assistant: 'available' })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const postSpy = vi.spyOn(clientModule.api, 'post').mockResolvedValue({
      status: 'success',
      response_type: 'assessment_explanation',
      urgency: 'routine',
      summary: 'Explained assessment.',
      sources: [],
      limitations: [],
      tools_used: [],
    })

    const { unmount } = renderWorkspace(
      `/review-result/${assessmentId}`,
      <Route path="/review-result/:assessmentId" element={<AssessmentPages result />} />,
    )

    await screen.findByRole('heading', { name: 'Cardiovascular screening finding noted' })
    fireEvent.click(screen.getByRole('link', { name: /Discuss with assistant/i }))

    const optIn = await screen.findByLabelText('Allow saved profile and assessment context in this chat')
    expect(optIn).not.toBeChecked()
    fireEvent.click(optIn)
    fireEvent.click(screen.getByRole('button', { name: 'Understand my assessment' }))

    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith('/assistant/chat', {
        message: 'Understand my assessment',
        use_patient_context: true,
        assessment_id: assessmentId,
      }),
    )
    unmount()

    // When saved profile consent is disabled, router state assessment ID must never be sent
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: { ...baseProfile, assistant_context_consent: false } })
      if (path === '/ready') return Promise.resolve({ status: 'ready', medical_assistant: 'available' })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    postSpy.mockClear()

    renderWorkspace([{ pathname: '/assistant', state: { assessmentId } }])
    await screen.findByText(/Saved context is off/i)
    fireEvent.click(screen.getByRole('button', { name: 'Understand my assessment' }))
    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith('/assistant/chat', {
        message: 'Understand my assessment',
        use_patient_context: false,
      }),
    )

    // When saved profile consent is enabled but in-chat opt-in stays unchecked, assessment_id is omitted
    cleanup()
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: { ...baseProfile, assistant_context_consent: true } })
      if (path === '/ready') return Promise.resolve({ status: 'ready', medical_assistant: 'available' })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    postSpy.mockClear()

    renderWorkspace([{ pathname: '/assistant', state: { assessmentId } }])
    const unoptedCheckbox = await screen.findByLabelText('Allow saved profile and assessment context in this chat')
    expect(unoptedCheckbox).not.toBeChecked()
    fireEvent.click(screen.getByRole('button', { name: 'Understand my assessment' }))
    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith('/assistant/chat', {
        message: 'Understand my assessment',
        use_patient_context: false,
      }),
    )
  })

  it('AssistantPage omits both conversation_history and assessment_id whenever saved consent or in-chat opt-in is off', async () => {
    const returnedId = '77777777-7777-4777-8777-777777777777'
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: { ...baseProfile, assistant_context_consent: true } })
      if (path === '/ready') return Promise.resolve({ status: 'ready', medical_assistant: 'available' })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    const postSpy = vi.spyOn(clientModule.api, 'post').mockResolvedValue({
      status: 'success',
      response_type: 'assessment_explanation',
      urgency: 'routine',
      summary: 'Reply with reference.',
      assessment_reference: { id: returnedId, module: 'cardiovascular' },
      sources: [],
      limitations: [],
      tools_used: [],
    })

    // 1. Saved consent true, in-chat opt-in starts false across multiple turns -> no conversation_history, no assessment_id
    const { unmount } = renderWorkspace([{ pathname: '/assistant', state: { assessmentId: returnedId } }])
    const optIn = await screen.findByLabelText('Allow saved profile and assessment context in this chat')
    expect(optIn).not.toBeChecked()

    const composer = screen.getByLabelText('Your question')
    fireEvent.change(composer, { target: { value: 'Turn one without opt-in' } })
    fireEvent.keyDown(composer, { key: 'Enter' })
    await screen.findByText('Reply with reference.')

    postSpy.mockResolvedValueOnce({
      status: 'success',
      response_type: 'medical_information',
      urgency: 'routine',
      summary: 'Second reply without opt-in.',
      sources: [],
      limitations: [],
      tools_used: [],
    })
    fireEvent.change(composer, { target: { value: 'Turn two without opt-in' } })
    fireEvent.keyDown(composer, { key: 'Enter' })
    await screen.findByText('Second reply without opt-in.')

    expect(postSpy.mock.calls[0][1]).toEqual({ message: 'Turn one without opt-in', use_patient_context: false })
    expect(postSpy.mock.calls[1][1]).toEqual({ message: 'Turn two without opt-in', use_patient_context: false })

    // 2. Enabling opt-in then disabling opt-in drops both conversation_history and assessment_id on subsequent turn
    fireEvent.click(optIn)
    fireEvent.change(composer, { target: { value: 'Turn three with opt-in' } })
    fireEvent.keyDown(composer, { key: 'Enter' })
    await waitFor(() => expect(postSpy).toHaveBeenCalledTimes(3))
    expect(postSpy.mock.calls[2][1]).toHaveProperty('conversation_history')
    expect(postSpy.mock.calls[2][1].use_patient_context).toBe(true)

    fireEvent.click(optIn)
    expect(optIn).not.toBeChecked()
    fireEvent.change(composer, { target: { value: 'Turn four after disabling opt-in' } })
    fireEvent.keyDown(composer, { key: 'Enter' })
    await waitFor(() => expect(postSpy).toHaveBeenCalledTimes(4))
    expect(postSpy.mock.calls[3][1]).toEqual({
      message: 'Turn four after disabling opt-in',
      use_patient_context: false,
    })
    unmount()

    // 3. Saved profile consent false across multiple turns -> never sends conversation_history or assessment_id
    cleanup()
    vi.spyOn(clientModule.api, 'get').mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/profile') return Promise.resolve({ profile: { ...baseProfile, assistant_context_consent: false } })
      if (path === '/ready') return Promise.resolve({ status: 'ready', medical_assistant: 'available' })
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    postSpy.mockClear()

    renderWorkspace([{ pathname: '/assistant', state: { assessmentId: returnedId } }])
    await screen.findByText(/Saved context is off/i)
    const composerNoConsent = screen.getByLabelText('Your question')
    fireEvent.change(composerNoConsent, { target: { value: 'First prompt without saved consent' } })
    fireEvent.keyDown(composerNoConsent, { key: 'Enter' })
    await waitFor(() => expect(postSpy).toHaveBeenCalledTimes(1))

    fireEvent.change(composerNoConsent, { target: { value: 'Second prompt without saved consent' } })
    fireEvent.keyDown(composerNoConsent, { key: 'Enter' })
    await waitFor(() => expect(postSpy).toHaveBeenCalledTimes(2))

    expect(postSpy.mock.calls[0][1]).toEqual({
      message: 'First prompt without saved consent',
      use_patient_context: false,
    })
    expect(postSpy.mock.calls[1][1]).toEqual({
      message: 'Second prompt without saved consent',
      use_patient_context: false,
    })
  })
})
