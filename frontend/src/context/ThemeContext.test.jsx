import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { ThemeProvider, useTheme } from './ThemeContext'

function ThemeHarness() {
  const { theme, toggle } = useTheme()
  return (
    <div>
      <span data-testid="theme-value">{theme}</span>
      <button type="button" onClick={toggle}>Toggle theme</button>
    </div>
  )
}

function stubMatchMedia(prefersDark) {
  vi.stubGlobal('matchMedia', vi.fn((query) => ({
    matches: query === '(prefers-color-scheme: dark)' ? prefersDark : false,
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
  })))
}

describe('ThemeProvider', () => {
  beforeEach(() => {
    localStorage.clear()
    delete document.documentElement.dataset.theme
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('defaults first-visit theme to light regardless of dark OS preference', () => {
    stubMatchMedia(true)
    render(<ThemeProvider><ThemeHarness /></ThemeProvider>)
    expect(screen.getByTestId('theme-value')).toHaveTextContent('light')
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(localStorage.getItem('mdds-theme')).toBeNull()
  })

  it('preserves an explicit saved dark preference', () => {
    localStorage.setItem('mdds-theme', 'dark')
    stubMatchMedia(false)
    render(<ThemeProvider><ThemeHarness /></ThemeProvider>)
    expect(screen.getByTestId('theme-value')).toHaveTextContent('dark')
    expect(document.documentElement.dataset.theme).toBe('dark')
  })

  it('falls back to light when saved theme value is invalid', () => {
    localStorage.setItem('mdds-theme', 'system')
    stubMatchMedia(true)
    render(<ThemeProvider><ThemeHarness /></ThemeProvider>)
    expect(screen.getByTestId('theme-value')).toHaveTextContent('light')
    expect(document.documentElement.dataset.theme).toBe('light')
  })

  it('toggles theme and saves the user preference', () => {
    stubMatchMedia(false)
    render(<ThemeProvider><ThemeHarness /></ThemeProvider>)
    fireEvent.click(screen.getByRole('button', { name: 'Toggle theme' }))
    expect(screen.getByTestId('theme-value')).toHaveTextContent('dark')
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(localStorage.getItem('mdds-theme')).toBe('dark')

    fireEvent.click(screen.getByRole('button', { name: 'Toggle theme' }))
    expect(screen.getByTestId('theme-value')).toHaveTextContent('light')
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(localStorage.getItem('mdds-theme')).toBe('light')
  })
})
