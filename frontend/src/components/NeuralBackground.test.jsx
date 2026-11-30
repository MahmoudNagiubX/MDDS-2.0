import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { NeuralBackground } from './NeuralBackground'

function createMockContext() {
  const calls = {
    setTransform: [],
    arcs: [],
    lines: [],
    fillStyles: [],
    strokeStyles: [],
  }
  const ctx = {
    fillStyle: '',
    strokeStyle: '',
    lineWidth: 1,
    setTransform: vi.fn((...args) => calls.setTransform.push(args)),
    clearRect: vi.fn(),
    beginPath: vi.fn(),
    moveTo: vi.fn((x, y) => calls.lines.push({ op: 'move', x, y })),
    lineTo: vi.fn((x, y) => calls.lines.push({ op: 'line', x, y })),
    stroke: vi.fn(() => calls.strokeStyles.push(ctx.strokeStyle)),
    arc: vi.fn((x, y, r) => calls.arcs.push({ x, y, r, fillStyle: ctx.fillStyle })),
    fill: vi.fn(() => calls.fillStyles.push(ctx.fillStyle)),
  }
  return { ctx, calls }
}

function createMediaStub({ reducedMotion = false, coarse = false, fine = true } = {}) {
  const state = { reducedMotion, coarse, fine }
  const listeners = new Map()

  const matchMedia = vi.fn((query) => {
    const getMatches = () => {
      if (query === '(prefers-reduced-motion: reduce)') return state.reducedMotion
      if (query === '(pointer: coarse)') return state.coarse
      if (query === '(pointer: fine)') return state.fine
      return false
    }
    return {
      get matches() {
        return getMatches()
      },
      media: query,
      addEventListener: vi.fn((type, fn) => {
        if (type === 'change') {
          const set = listeners.get(query) || new Set()
          set.add(fn)
          listeners.set(query, set)
        }
      }),
      removeEventListener: vi.fn((type, fn) => {
        if (type === 'change') listeners.get(query)?.delete(fn)
      }),
      addListener: vi.fn(),
      removeListener: vi.fn(),
    }
  })

  const emitChange = (query, matches) => {
    if (query === '(prefers-reduced-motion: reduce)') state.reducedMotion = matches
    if (query === '(pointer: coarse)') state.coarse = matches
    if (query === '(pointer: fine)') state.fine = matches
    for (const fn of listeners.get(query) || []) {
      fn({ matches, media: query })
    }
  }

  return { matchMedia, emitChange, listeners }
}

describe('NeuralBackground', () => {
  let mockCtx
  let rafQueue
  let nextRafId
  let cancelSpy
  let roInstance
  let roCallback

  beforeEach(() => {
    document.documentElement.dataset.theme = 'dark'
    mockCtx = createMockContext()
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(mockCtx.ctx)
    vi.spyOn(HTMLCanvasElement.prototype, 'getBoundingClientRect').mockReturnValue({
      left: 0,
      top: 0,
      width: 1200,
      height: 800,
      right: 1200,
      bottom: 800,
    })

    rafQueue = new Map()
    nextRafId = 1
    vi.stubGlobal(
      'requestAnimationFrame',
      vi.fn((cb) => {
        const id = nextRafId++
        rafQueue.set(id, cb)
        return id
      }),
    )
    cancelSpy = vi.fn((id) => {
      rafQueue.delete(id)
    })
    vi.stubGlobal('cancelAnimationFrame', cancelSpy)
    vi.stubGlobal('devicePixelRatio', 3)

    roInstance = {
      observe: vi.fn(),
      disconnect: vi.fn(),
    }
    vi.stubGlobal(
      'ResizeObserver',
      vi.fn(function (cb) {
        roCallback = cb
        return roInstance
      }),
    )
  })

  afterEach(() => {
    cleanup()
    delete document.documentElement.dataset.theme
    Object.defineProperty(document, 'hidden', { configurable: true, value: false })
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  function flushRaf(timestamp = 16) {
    const entries = Array.from(rafQueue.entries())
    rafQueue.clear()
    for (const [, cb] of entries) cb(timestamp)
  }

  it('renders an aria-hidden, pointer-events:none canvas capped at DPR 2 with violet nodes, crimson accents, and connections', () => {
    const media = createMediaStub()
    vi.stubGlobal('matchMedia', media.matchMedia)

    render(<NeuralBackground particleCount={18} />)

    const canvas = screen.getByTestId('neural-background')
    expect(canvas.tagName).toBe('CANVAS')
    expect(canvas).toHaveAttribute('aria-hidden', 'true')
    expect(canvas.style.pointerEvents).toBe('none')
    expect(canvas.width).toBe(2400)
    expect(canvas.height).toBe(1600)
    expect(mockCtx.ctx.setTransform).toHaveBeenCalledWith(2, 0, 0, 2, 0, 0)

    // Initial static frame drew violet and crimson nodes
    expect(mockCtx.calls.arcs.length).toBeGreaterThanOrEqual(18)
    expect(mockCtx.calls.fillStyles.some((s) => s.includes('139, 92, 246'))).toBe(true)
    expect(mockCtx.calls.fillStyles.some((s) => s.includes('239, 35, 60'))).toBe(true)
  })

  it('animates continuously, repels and brightens nodes near a moved pointer, and avoids per-frame layout reads', () => {
    const media = createMediaStub()
    vi.stubGlobal('matchMedia', media.matchMedia)

    // Place deterministic particles around (400, 400) so connections and cursor repulsion are predictable
    let seq = 0
    vi.spyOn(Math, 'random').mockImplementation(() => {
      const vals = [0.33, 0.5, 0.1, 0.5, 0.36, 0.52, 0.4, 0.5]
      return vals[seq++ % vals.length]
    })

    render(<NeuralBackground particleCount={10} />)

    const canvas = screen.getByTestId('neural-background')
    const initialMeasureCount = canvas.getBoundingClientRect.mock.calls.length
    expect(initialMeasureCount).toBe(1)

    // Advance one frame without moving pointer -> continuous drift updates node coordinates without layout reads
    mockCtx.calls.arcs.length = 0
    flushRaf(16)
    const firstFrameX = mockCtx.calls.arcs[0].x
    mockCtx.calls.arcs.length = 0
    flushRaf(32)
    const secondFrameX = mockCtx.calls.arcs[0].x
    expect(secondFrameX).not.toBe(firstFrameX)
    expect(mockCtx.calls.lines.length).toBeGreaterThan(0)
    expect(canvas.getBoundingClientRect.mock.calls.length).toBe(initialMeasureCount)

    // Move pointer directly beside the cluster -> nodes displace > 5px and brighten (halo + high alpha core)
    const pointerEvt = new Event('pointermove')
    Object.defineProperty(pointerEvt, 'clientX', { value: 400 })
    Object.defineProperty(pointerEvt, 'clientY', { value: 400 })
    Object.defineProperty(pointerEvt, 'pointerType', { value: 'mouse' })
    window.dispatchEvent(pointerEvt)

    mockCtx.calls.fillStyles.length = 0
    mockCtx.calls.arcs.length = 0
    flushRaf(48)
    flushRaf(64)

    expect(mockCtx.calls.fillStyles.some((s) => s.includes('0.94') || s.includes('0.9'))).toBe(true)
    expect(mockCtx.calls.arcs.some((a) => a.r > 2.5)).toBe(true)
    expect(canvas.getBoundingClientRect.mock.calls.length).toBe(initialMeasureCount)
  })

  it('disables repulsion on coarse/touch pointers while still animating', () => {
    const media = createMediaStub({ coarse: true, fine: false })
    vi.stubGlobal('matchMedia', media.matchMedia)
    vi.spyOn(Math, 'random').mockReturnValue(0.5)

    render(<NeuralBackground particleCount={8} />)

    const pointerEvt = new Event('pointermove')
    Object.defineProperty(pointerEvt, 'clientX', { value: 600 })
    Object.defineProperty(pointerEvt, 'clientY', { value: 400 })
    Object.defineProperty(pointerEvt, 'pointerType', { value: 'touch' })
    window.dispatchEvent(pointerEvt)

    mockCtx.calls.fillStyles.length = 0
    flushRaf(16)
    flushRaf(32)

    expect(mockCtx.calls.fillStyles.some((s) => s.includes('0.94'))).toBe(false)
  })

  it('pauses on hidden tab, reacts dynamically to prefers-reduced-motion and resize, and cleans up on unmount', () => {
    const media = createMediaStub({ reducedMotion: false })
    vi.stubGlobal('matchMedia', media.matchMedia)
    const removeWindowSpy = vi.spyOn(window, 'removeEventListener')
    const removeDocSpy = vi.spyOn(document, 'removeEventListener')

    const { unmount } = render(<NeuralBackground particleCount={12} />)
    expect(rafQueue.size).toBe(1)

    // Hidden tab pauses RAF
    Object.defineProperty(document, 'hidden', { configurable: true, value: true })
    fireEvent(document, new Event('visibilitychange'))
    expect(cancelSpy).toHaveBeenCalled()
    expect(rafQueue.size).toBe(0)

    // Visible tab resumes RAF
    Object.defineProperty(document, 'hidden', { configurable: true, value: false })
    fireEvent(document, new Event('visibilitychange'))
    expect(rafQueue.size).toBe(1)

    // Dynamic prefers-reduced-motion -> stops loop and draws static frame
    media.emitChange('(prefers-reduced-motion: reduce)', true)
    expect(rafQueue.size).toBe(0)

    // ResizeObserver updates bounds and redraws
    const beforeCalls = mockCtx.calls.setTransform.length
    roCallback?.()
    expect(mockCtx.calls.setTransform.length).toBe(beforeCalls + 1)

    // Dynamic reduced-motion -> false resumes loop
    media.emitChange('(prefers-reduced-motion: reduce)', false)
    expect(rafQueue.size).toBe(1)

    // Unmount cancels RAF, disconnects ResizeObserver, and removes listeners
    unmount()
    expect(roInstance.disconnect).toHaveBeenCalled()
    expect(rafQueue.size).toBe(0)
    expect(removeWindowSpy).toHaveBeenCalledWith('pointermove', expect.any(Function))
    expect(removeWindowSpy).toHaveBeenCalledWith('resize', expect.any(Function))
    expect(removeDocSpy).toHaveBeenCalledWith('visibilitychange', expect.any(Function))
  })
})
