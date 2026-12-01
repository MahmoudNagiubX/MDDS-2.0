import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { AuthProvider } from '../context/AuthContext'
import { ThemeProvider } from '../context/ThemeContext'
import { AppShell } from '../components/AppShell'
import { MotionPage } from '../components/common'
import {
  BrainIllustration,
  HeartIllustration,
  KidneysIllustration,
  PancreasIllustration,
  organFor,
} from '../components/organs'
import { OnboardingPage, SignInPage, SignUpPage } from './PublicPages'
import DashboardPage from './DashboardPage'
import { api } from '../api/client'

function stubMatchMedia({ reducedMotion = false } = {}) {
  vi.stubGlobal('matchMedia', vi.fn((query) => ({
    matches: query === '(prefers-reduced-motion: reduce)' && reducedMotion,
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
  })))
}

function renderWithProviders(ui, { initialEntries = ['/'] } = {}) {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  )
}

describe('Milestone 2 workspace views and components', () => {
  beforeEach(() => {
    localStorage.clear()
    delete document.documentElement.dataset.theme
    stubMatchMedia()
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('exposes all four reusable anatomical organ illustrations', () => {
    expect(organFor.heart).toBe(HeartIllustration)
    expect(organFor.cardiovascular).toBe(HeartIllustration)
    expect(organFor.brain).toBe(BrainIllustration)
    expect(organFor.diabetes).toBe(PancreasIllustration)
    expect(organFor.kidney).toBe(KidneysIllustration)

    const { container } = render(
      <>
        <HeartIllustration decorative />
        <BrainIllustration decorative />
        <PancreasIllustration decorative />
        <KidneysIllustration decorative />
      </>,
    )
    expect(container.querySelectorAll('svg')).toHaveLength(4)
  })

  it('renders split-screen SignIn, preserves raw login args, and redirects strictly to /dashboard', async () => {
    vi.spyOn(api, 'get').mockRejectedValue(new Error('unauthenticated'))
    const postSpy = vi.spyOn(api, 'post').mockResolvedValue({ user: { id: 1, username: 'alex' } })

    const { container } = renderWithProviders(
      <Routes>
        <Route path="/signin" element={<SignInPage />} />
        <Route path="/profile" element={<h1>Profile redirect should not happen</h1>} />
        <Route path="/dashboard" element={<h1>Dashboard target</h1>} />
      </Routes>,
      { initialEntries: [{ pathname: '/signin', state: { from: '/profile' } }] },
    )

    await waitFor(() => expect(api.get).toHaveBeenCalledWith('/auth/me'))

    expect(screen.getByRole('heading', { level: 1, name: 'Welcome back' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Skip to form' })).toHaveAttribute('href', '#auth-form')
    expect(screen.getByRole('link', { name: /Back to MDDS/i })).toHaveAttribute('href', '/')
    expect(container.querySelector('.auth-brain-svg')).toBeInTheDocument()
    expect(screen.queryByText(/Demo account/i)).toBeNull()
    expect(screen.queryByText(/Fill for me/i)).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Switch to dark theme' }))
    expect(document.documentElement.dataset.theme).toBe('dark')

    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(screen.getByText('Enter your email or username.')).toBeInTheDocument()
    expect(screen.getByText('Enter your password.')).toBeInTheDocument()

    const passwordInput = screen.getByLabelText(/^Password/i)
    expect(passwordInput).toHaveAttribute('type', 'password')
    fireEvent.click(screen.getByRole('button', { name: 'Show password' }))
    expect(passwordInput).toHaveAttribute('type', 'text')

    fireEvent.change(screen.getByLabelText(/Email or username/i), { target: { value: ' alex ' } })
    fireEvent.change(passwordInput, { target: { value: 'secret1234' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith('/auth/login', { identifier: ' alex ', password: 'secret1234' }),
    )
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Dashboard target' })).toBeInTheDocument())
  })

  it('validates SignUp passwords and submits raw register then login toward onboarding', async () => {
    vi.spyOn(api, 'get').mockRejectedValue(new Error('unauthenticated'))
    const postSpy = vi.spyOn(api, 'post').mockResolvedValue({ user: { id: 2, username: 'maya' } })

    renderWithProviders(
      <Routes>
        <Route path="/signup" element={<SignUpPage />} />
        <Route path="/onboarding" element={<h1>Onboarding target</h1>} />
      </Routes>,
      { initialEntries: ['/signup'] },
    )

    await waitFor(() => expect(api.get).toHaveBeenCalledWith('/auth/me'))

    fireEvent.change(screen.getByLabelText(/Username/i), { target: { value: 'maya' } })
    fireEvent.change(screen.getByLabelText(/Email address/i), { target: { value: 'maya@example.test' } })
    fireEvent.change(screen.getByLabelText(/^Password/i), { target: { value: 'short' } })
    fireEvent.change(screen.getByLabelText(/Confirm password/i), { target: { value: 'different' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    expect(screen.getByText('Use at least 8 characters for your password.')).toBeInTheDocument()
    expect(screen.getByText('The passwords do not match.')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText(/^Password/i), { target: { value: 'password123' } })
    fireEvent.change(screen.getByLabelText(/Confirm password/i), { target: { value: 'password123' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    await waitFor(() =>
      expect(postSpy).toHaveBeenNthCalledWith(1, '/auth/register', {
        username: 'maya',
        email: 'maya@example.test',
        password: 'password123',
      }),
    )
    await waitFor(() =>
      expect(postSpy).toHaveBeenNthCalledWith(2, '/auth/login', {
        identifier: 'maya@example.test',
        password: 'password123',
      }),
    )
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Onboarding target' })).toBeInTheDocument())
  })

  it('renders airy Onboarding without duplicating profile fields and preserves setup/skip actions', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ user: { id: 1, username: 'maya' } })

    renderWithProviders(
      <Routes>
        <Route path="/onboarding" element={<OnboardingPage />} />
        <Route path="/profile" element={<h1>Profile page</h1>} />
        <Route path="/dashboard" element={<h1>Dashboard page</h1>} />
      </Routes>,
      { initialEntries: ['/onboarding'] },
    )

    await waitFor(() => expect(api.get).toHaveBeenCalledWith('/auth/me'))
    expect(screen.getByRole('heading', { level: 1, name: /Add a profile, if you like/i })).toBeInTheDocument()
    expect(screen.queryByLabelText(/Height/i)).toBeNull()
    expect(screen.queryByLabelText(/Weight/i)).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: /Go to dashboard/ }))
    expect(screen.getByRole('heading', { name: 'Dashboard page' })).toBeInTheDocument()
  })

  it('renders AppShell grouped routes, accessible account button, and Escape focus return on mobile drawer', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ user: { id: 1, username: 'alex', email: 'alex@example.test' } })
    vi.spyOn(api, 'post').mockResolvedValue({ status: 'success' })

    renderWithProviders(
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/dashboard" element={<div>Overview body</div>} />
        </Route>
        <Route path="/signin" element={<h1>Signed out</h1>} />
      </Routes>,
      { initialEntries: ['/dashboard'] },
    )

    await waitFor(() => expect(api.get).toHaveBeenCalledWith('/auth/me'))

    const expectedRoutes = [
      ['Overview', '/dashboard'],
      ['Heart', '/assessments/heart'],
      ['Brain MRI', '/assessments/brain'],
      ['Diabetes', '/assessments/diabetes'],
      ['Kidney', '/assessments/kidney'],
      ['Medical Assistant', '/assistant'],
      ['History & Reports', '/history'],
      ['Profile & Settings', '/profile'],
    ]
    for (const [label, href] of expectedRoutes) {
      expect(screen.getByRole('link', { name: label })).toHaveAttribute('href', href)
    }

    expect(screen.queryByText(/Demo scenario/i)).toBeNull()
    const neuralCanvas = screen.getByTestId('neural-background')
    expect(neuralCanvas.tagName).toBe('CANVAS')
    expect(neuralCanvas).toHaveAttribute('aria-hidden', 'true')
    expect(neuralCanvas.style.pointerEvents).toBe('none')
    expect(screen.queryByTestId('neural-atmosphere')).toBeNull()
    const accountBtn = screen.getByRole('button', { name: 'Account menu for alex' })
    expect(accountBtn).toHaveAttribute('aria-expanded', 'false')

    const openNavBtn = screen.getByRole('button', { name: 'Open navigation' })
    openNavBtn.focus()
    fireEvent.click(openNavBtn)
    expect(screen.getByRole('dialog', { name: 'Workspace navigation' })).toBeInTheDocument()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('dialog', { name: 'Workspace navigation' })).toBeNull()
    await waitFor(() => expect(document.activeElement).toBe(openNavBtn))

    fireEvent.click(accountBtn)
    fireEvent.click(screen.getByRole('menuitem', { name: /Sign out/ }))
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Signed out' })).toBeInTheDocument())
  })

  it('renders compact Dashboard without duplicate assistant card, maps pattern_suggestive cleanly, and omits raw MRI scores', async () => {
    const getSpy = vi.spyOn(api, 'get')
    getSpy.mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/dashboard') {
        return Promise.resolve({
          dashboard: {
            profile: { date_of_birth: null, sex: null, height_cm: null, weight_kg: null, smoking_status: null, physical_activity: null },
            profile_completion: 0,
            assessment_count: 0,
            counts_by_module: { cardiovascular: 0, diabetes: 0, kidney: 0, brain: 0 },
            recent_assessments: [],
            latest_measurements: {},
          },
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })

    const { unmount } = renderWithProviders(<DashboardPage />)

    await waitFor(() => expect(screen.getByRole('heading', { level: 1, name: /Your health workspace\./ })).toBeInTheDocument())
    expect(screen.queryByText(/Start a screening assessment or review earlier results in one private workspace\./i)).toBeNull()
    expect(screen.getByTestId('heartbeat-atmosphere')).toBeInTheDocument()
    expect(document.querySelector('.organ-stage .banner-pulse-ring')).toBeInTheDocument()
    expect(screen.getByText('Your history starts here')).toBeInTheDocument()
    expect(screen.getAllByText('Not recorded yet')).toHaveLength(3)
    expect(screen.queryByText(/Demo data/i)).toBeNull()
    expect(screen.queryByText(/MDDS Medical Assistant/i)).toBeNull()
    expect(screen.queryByText(/You provide:/i)).toBeNull()
    expect(screen.queryByText(/You get:/i)).toBeNull()

    unmount()

    let dashboardCalls = 0
    getSpy.mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/dashboard') {
        dashboardCalls += 1
        if (dashboardCalls === 1) return Promise.reject(new Error('Dashboard service unreachable'))
        return Promise.resolve({
          dashboard: {
            profile: { height_cm: 168, weight_kg: 76 },
            profile_completion: 0.5,
            assessment_count: 2,
            counts_by_module: { cardiovascular: 1, diabetes: 0, kidney: 0, brain: 1 },
            recent_assessments: [
              {
                id: 'brain-1',
                module: 'brain',
                created_at: '2026-11-26T16:30:00+00:00',
                status: 'complete',
                result: { classification: 'pattern_suggestive', model_score: 0.94 },
              },
              {
                id: 'heart-1',
                module: 'cardiovascular',
                created_at: '2026-11-24T12:12:00+00:00',
                status: 'complete',
                result: { classification: 'screen_positive', model_score: 0.71 },
              },
            ],
            latest_measurements: {
              ap_hi: 132,
              ap_lo: 84,
              weight: 76,
              height: 168,
              bmi: 26.9,
              recorded_at: '2026-11-24T12:12:00+00:00',
            },
          },
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })

    renderWithProviders(<DashboardPage />)
    await waitFor(() => expect(screen.getByText('Dashboard service unreachable')).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

    await waitFor(() => expect(screen.getByText('132/84')).toBeInTheDocument())
    expect(screen.getByText('Inconclusive MRI Result')).toBeInTheDocument()
    expect(screen.getAllByText(/Heart Risk Detected/)).toHaveLength(2)
    expect(screen.queryByText(/Pattern suggestive pattern predicted/i)).toBeNull()
    expect(screen.queryByText(/0\.94/)).toBeNull()
    expect(screen.queryByText(/0\.71/)).toBeNull()
    expect(screen.getByRole('link', { name: 'Open last result' })).toHaveAttribute('href', '/results/heart-1')
    expect(screen.getByText('50%')).toBeInTheDocument()

    unmount()
    getSpy.mockImplementation((path) => {
      if (path === '/auth/me') return Promise.resolve({ user: { id: 1, username: 'alex' } })
      if (path === '/patient/dashboard') {
        return Promise.resolve({
          dashboard: {
            profile: {},
            profile_completion: 0,
            assessment_count: 1,
            counts_by_module: { cardiovascular: 0, diabetes: 0, kidney: 0, brain: 1 },
            recent_assessments: [
              {
                id: 'brain-pi',
                module: 'brain',
                created_at: '2026-11-28T10:00:00+00:00',
                status: 'complete',
                result: { predicted_class: 'glioma', model_score: 0.62 },
                patient_interpretation: {
                  state: 'uncertain',
                  main_finding: 'MRI check needs radiologist review',
                  what_it_means: 'Automated output was inconclusive.',
                  what_to_do_next: ['Share original scan with a specialist.'],
                  important_note: null,
                },
              },
            ],
            latest_measurements: {},
          },
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${path}`))
    })
    renderWithProviders(<DashboardPage />)
    await waitFor(() => expect(screen.getByText(/Inconclusive(?: MRI Result| — MRI Checks Disagree) · Classifier Result: Glioma/)).toBeInTheDocument())
    expect(screen.queryByText(/0\.62/)).toBeNull()
    expect(screen.queryByText(/0\.62/)).toBeNull()
  })

  it('honors prefers-reduced-motion inside MotionPage', () => {
    stubMatchMedia({ reducedMotion: true })
    const { container } = render(
      <MotionPage>
        <p>Reduced motion content</p>
      </MotionPage>,
    )
    const wrapper = container.querySelector('.motion-page')
    expect(wrapper).toBeInTheDocument()
    expect(wrapper.style.opacity).not.toBe('0')
  })

  it('renders single full-viewport NeuralBackground across internal routes and omits it on MRI viewer', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ user: { id: 1, username: 'alex', email: 'alex@example.test' } })

    for (const route of ['/dashboard', '/assessments/heart', '/assessments/brain', '/assistant']) {
      cleanup()
      renderWithProviders(
        <Routes>
          <Route element={<AppShell />}>
            <Route path="/dashboard" element={<div>Overview body</div>} />
            <Route path="/assessments/heart" element={<div>Heart body</div>} />
            <Route path="/assessments/brain" element={<div>Brain body</div>} />
            <Route path="/assistant" element={<div>Assistant body</div>} />
          </Route>
        </Routes>,
        { initialEntries: [route] },
      )
      await waitFor(() => expect(api.get).toHaveBeenCalledWith('/auth/me'))
      expect(screen.getAllByTestId('neural-background')).toHaveLength(1)
      expect(screen.queryByTestId('neural-atmosphere')).toBeNull()
    }

    cleanup()
    renderWithProviders(
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/assessments/brain/:assessmentId/viewer" element={<div>Viewer body</div>} />
        </Route>
      </Routes>,
      { initialEntries: ['/assessments/brain/scan-1/viewer'] },
    )
    await waitFor(() => expect(api.get).toHaveBeenCalledWith('/auth/me'))
    expect(screen.queryByTestId('neural-background')).toBeNull()
    expect(screen.queryByTestId('neural-atmosphere')).toBeNull()
  })
})
