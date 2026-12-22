import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { AuthProvider } from '../context/AuthContext'
import { ThemeProvider } from '../context/ThemeContext'
import { LandingPage } from './PublicPages'
import { api } from '../api/client'

function stubMedia({ reducedMotion = false, finePointer = true, prefersDark = false } = {}) {
  vi.stubGlobal('matchMedia', vi.fn((query) => ({
    matches:
      (query === '(prefers-reduced-motion: reduce)' && reducedMotion) ||
      (query === '(pointer: fine)' && finePointer) ||
      (query === '(prefers-color-scheme: dark)' && prefersDark),
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
  })))
}

function renderLanding() {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter>
          <LandingPage />
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  )
}

describe('LandingPage', () => {
  beforeEach(() => {
    localStorage.clear()
    delete document.documentElement.dataset.theme
    vi.spyOn(api, 'get').mockRejectedValue(new Error('unauthenticated'))
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('renders preserved brand, headline, compact nav, CTAs, heart visual, and ECG atmosphere', async () => {
    stubMedia({ prefersDark: true })
    const { container } = renderLanding()

    await waitFor(() => expect(api.get).toHaveBeenCalledWith('/auth/me'))
    expect(document.documentElement.dataset.theme).toBe('light')

    expect(screen.getByRole('link', { name: /MDDS\s*2\.0/i })).toHaveAttribute('href', '/')
    expect(screen.getByRole('heading', { level: 1, name: /Medical insight,\s*with context\./i })).toBeInTheDocument()

    expect(screen.getByRole('link', { name: 'Get started' })).toHaveAttribute('href', '/signup')
    expect(screen.getAllByRole('link', { name: 'Sign in' }).every((el) => el.getAttribute('href') === '/signin')).toBe(true)
    expect(screen.getByRole('link', { name: 'Create account' })).toHaveAttribute('href', '/signup')

    expect(screen.getByRole('link', { name: 'Cardiovascular' })).toHaveAttribute('href', '/assessments/heart')
    expect(screen.getByRole('link', { name: 'Brain MRI' })).toHaveAttribute('href', '/assessments/brain')
    expect(screen.getByRole('link', { name: 'Diabetes' })).toHaveAttribute('href', '/assessments/diabetes')
    expect(screen.getByRole('link', { name: 'Kidney' })).toHaveAttribute('href', '/assessments/kidney')

    const atmosphere = screen.getByTestId('heartbeat-atmosphere')
    expect(atmosphere).toHaveAttribute('aria-hidden', 'true')
    expect(atmosphere).not.toHaveClass('is-reduced')
    expect(container.querySelector('.hero-heart-svg')).toBeInTheDocument()
    expect(container.querySelector('.hero-brain-svg')).toBeInTheDocument()
    expect(container.querySelector('.hero-art-visual')).toHaveAttribute('aria-hidden', 'true')
    expect(container.querySelector('.hero-overline')).toBeNull()
    expect(container.querySelector('.hero-footnote')).toBeNull()
    expect(screen.queryByText(/Educational research prototype/i)).toBeNull()
    expect(screen.queryByTestId('neural-background')).toBeNull()

    // Redundant below-fold marketing sections are removed
    expect(container.querySelector('.trust-strip')).toBeNull()
    expect(container.querySelector('.modules-section')).toBeNull()
    expect(container.querySelector('.platform-section')).toBeNull()
    expect(container.querySelector('.assistant-banner')).toBeNull()
    expect(container.querySelector('.safety-section')).toBeNull()
    expect(container.querySelector('.public-footer')).toBeNull()

    // Theme toggle works cleanly
    const toggle = screen.getByRole('button', { name: 'Switch to dark theme' })
    fireEvent.click(toggle)
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(screen.getByRole('button', { name: 'Switch to light theme' })).toBeInTheDocument()
  })

  it('honors prefers-reduced-motion on atmosphere and heart visual', async () => {
    stubMedia({ reducedMotion: true })
    const { container } = renderLanding()

    await waitFor(() => expect(api.get).toHaveBeenCalled())
    expect(screen.getByTestId('heartbeat-atmosphere')).toHaveClass('is-reduced')
    expect(container.querySelector('.hero-art')).toHaveClass('is-reduced')
  })

  it('offers direct workspace CTAs when authenticated', async () => {
    stubMedia()
    api.get.mockResolvedValueOnce({ user: { id: 1, username: 'patient' } })
    renderLanding()

    const workspaceLinks = await screen.findAllByRole('link', { name: 'Open workspace' })
    expect(workspaceLinks.length).toBeGreaterThanOrEqual(1)
    workspaceLinks.forEach((link) => expect(link).toHaveAttribute('href', '/dashboard'))
    expect(screen.getByRole('link', { name: 'Start heart screening' })).toHaveAttribute('href', '/assessments/heart')
  })
})
