const API_BASE = '/api'
let csrfToken = null
let csrfRequest = null

export class ApiError extends Error {
  constructor(message, { status = 0, code = 'network_error', details = null } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

async function readBody(response) {
  const type = response.headers.get('content-type') || ''
  if (type.includes('application/json')) return response.json().catch(() => null)
  return response.text().catch(() => '')
}

export async function getCsrfToken({ refresh = false } = {}) {
  if (refresh) csrfToken = null
  if (csrfToken) return csrfToken
  if (!csrfRequest) {
    csrfRequest = fetch(`${API_BASE}/auth/csrf-token`, {
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    }).then(async (response) => {
      const body = await readBody(response)
      if (!response.ok || !body?.csrf_token) {
        throw new ApiError('Could not prepare a secure request. Refresh and try again.', {
          status: response.status,
          code: body?.error?.code || 'csrf_unavailable',
        })
      }
      csrfToken = body.csrf_token
      return csrfToken
    }).finally(() => { csrfRequest = null })
  }
  return csrfRequest
}

async function request(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase()
  const headers = new Headers(options.headers || {})
  headers.set('Accept', headers.get('Accept') || 'application/json')
  const isForm = typeof FormData !== 'undefined' && options.body instanceof FormData
  if (options.body != null && !isForm && typeof options.body !== 'string') {
    headers.set('Content-Type', 'application/json')
    options = { ...options, body: JSON.stringify(options.body) }
  }
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method) && options.csrf !== false) {
    headers.set('X-CSRFToken', await getCsrfToken())
  }
  let response
  try {
    response = await fetch(path.startsWith('/api/') ? path : `${API_BASE}${path}`, {
      ...options,
      method,
      headers,
      credentials: 'same-origin',
      cache: 'no-store',
    })
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new ApiError('The server could not be reached. Check the connection and try again.')
  }
  const body = await readBody(response)
  if (!response.ok) {
    if (body?.error?.code === 'csrf_failed') csrfToken = null
    const message = body?.error?.message || body?.summary || (response.status === 401
      ? 'Your session has ended. Please sign in again.'
      : `The request could not be completed (${response.status}).`)
    throw new ApiError(message, { status: response.status, code: body?.error?.code || 'request_failed', details: body })
  }
  if (method === 'POST' && path.endsWith('/auth/login')) csrfToken = null
  if (method === 'POST' && path.endsWith('/auth/logout')) csrfToken = null
  return body
}

async function requestBlob(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase()
  const headers = new Headers(options.headers || {})
  if (!['GET', 'HEAD'].includes(method)) headers.set('X-CSRFToken', await getCsrfToken())
  let response
  try {
    response = await fetch(path, { ...options, method, headers, credentials: 'same-origin', cache: 'no-store' })
  } catch {
    throw new ApiError('The private file could not be reached.')
  }
  if (!response.ok) {
    const body = await readBody(response)
    throw new ApiError(body?.error?.message || 'This file is unavailable or you do not have access.', {
      status: response.status,
      code: body?.error?.code || 'file_unavailable',
    })
  }
  return response.blob()
}

function safeApiPath(url) {
  if (typeof url !== 'string') throw new ApiError('The private asset reference is unavailable.', { code: 'asset_unavailable' })
  const parsed = new URL(url, window.location.origin)
  if (parsed.origin !== window.location.origin || !parsed.pathname.startsWith('/api/assessments/')) {
    throw new ApiError('The private asset reference is invalid.', { code: 'asset_unavailable' })
  }
  return `${parsed.pathname}${parsed.search}`
}

export const api = {
  get: (path, options) => request(path, options),
  post: (path, body, options = {}) => request(path, { ...options, method: 'POST', body }),
  patch: (path, body, options = {}) => request(path, { ...options, method: 'PATCH', body }),
  delete: (path, options = {}) => request(path, { ...options, method: 'DELETE' }),
  async uploadBrain(file, { signal } = {}) {
    const body = new FormData()
    body.append('mri_image', file)
    return request('/assessments/brain', { method: 'POST', body, signal })
  },
  async getAssetUrl(url) {
    return URL.createObjectURL(await requestBlob(safeApiPath(url)))
  },
  async downloadReport(id) {
    return requestBlob(`${API_BASE}/assessments/${encodeURIComponent(id)}/report`)
  },
  clearCsrf() { csrfToken = null },
}

export function saveBlob(blob, filename) {
  const href = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = href
  anchor.download = filename
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => URL.revokeObjectURL(href), 1000)
}
