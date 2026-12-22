import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, getCsrfToken, ApiError } from './client'

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

describe('same-origin API client', () => {
  beforeEach(() => {
    api.clearCsrf()
    vi.stubGlobal('fetch', vi.fn())
  })
  afterEach(() => vi.unstubAllGlobals())

  it('loads a CSRF token and sends it with JSON mutations', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ csrf_token: 'test-token' }))
    fetch.mockResolvedValueOnce(jsonResponse({ status: 'success' }))
    await api.patch('/patient/profile', { weight_kg: 68 })
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/auth/csrf-token', expect.objectContaining({ credentials: 'same-origin' }))
    expect(fetch.mock.calls[1][1].headers.get('X-CSRFToken')).toBe('test-token')
    expect(fetch.mock.calls[1][1].headers.get('Content-Type')).toBe('application/json')
    expect(fetch.mock.calls[1][1].body).toBe(JSON.stringify({ weight_kg: 68 }))
  })

  it('does not set multipart content type for the browser boundary', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ csrf_token: 'test-token' }))
    fetch.mockResolvedValueOnce(jsonResponse({ status: 'success' }))
    await api.uploadBrain(new File(['image'], 'mri.png', { type: 'image/png' }))
    expect(fetch.mock.calls[1][1].body).toBeInstanceOf(FormData)
    expect(fetch.mock.calls[1][1].headers.has('Content-Type')).toBe(false)
  })

  it('returns safe API messages and does not retry a failed assessment', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ csrf_token: 'test-token' }))
    fetch.mockResolvedValueOnce(jsonResponse({ error: { code: 'validation_error', message: 'Age is required.' } }, 400))
    await expect(api.post('/assessments/heart', { age_years: null })).rejects.toMatchObject({
      name: 'ApiError', status: 400, message: 'Age is required.', code: 'validation_error',
    })
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('rejects a private asset reference outside the same-origin assessment API', async () => {
    await expect(api.getAssetUrl('https://example.org/private.png')).rejects.toBeInstanceOf(ApiError)
    expect(fetch).not.toHaveBeenCalled()
  })

  it('caches the CSRF token during one authenticated session', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ csrf_token: 'test-token' }))
    await expect(getCsrfToken()).resolves.toBe('test-token')
    await expect(getCsrfToken()).resolves.toBe('test-token')
    expect(fetch).toHaveBeenCalledTimes(1)
  })
})
