import { useEffect, useRef } from 'react'

const CONNECTION_DISTANCE = 150
const REPULSION_RADIUS = 180
const REPULSION_STRENGTH = 25
const SPRING_TENSION = 0.03
const FRICTION = 0.92
const PARTICLE_RADIUS = 2.5
const DISPLACEMENT_THRESHOLD = 5
const DEFAULT_DESKTOP_COUNT = 150

function resolveParticleCount(width, explicitCount) {
  if (typeof explicitCount === 'number' && explicitCount > 0) return explicitCount
  if (width > 0 && width < 640) return 75
  if (width > 0 && width < 1024) return 115
  return DEFAULT_DESKTOP_COUNT
}

function subscribeMedia(mq, handler) {
  if (!mq) return () => {}
  if (typeof mq.addEventListener === 'function') {
    mq.addEventListener('change', handler)
    return () => mq.removeEventListener('change', handler)
  }
  if (typeof mq.addListener === 'function') {
    mq.addListener(handler)
    return () => mq.removeListener(handler)
  }
  return () => {}
}

function createParticle(width, height, index) {
  const ox = Math.random() * width
  const oy = Math.random() * height
  const angle = Math.random() * Math.PI * 2
  const speed = 0.09 + Math.random() * 0.14
  return {
    x: ox,
    y: oy,
    ox,
    oy,
    vx: 0,
    vy: 0,
    ovx: Math.cos(angle) * speed,
    ovy: Math.sin(angle) * speed,
    accent: index % 9 === 0,
  }
}

/**
 * Full-viewport pointer-reactive connected particle field ported from legacy ElasticGrid.
 * Purely decorative: aria-hidden, pointer-events: none, DPR capped at 2, pauses when hidden,
 * disables repulsion on coarse/touch pointers, and renders one static frame under reduced motion.
 */
export function NeuralBackground({ particleCount, className = '' }) {
  const canvasRef = useRef(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return undefined
    const ctx = canvas.getContext('2d')
    if (!ctx) return undefined

    const reduceMQ =
      typeof window.matchMedia === 'function' ? window.matchMedia('(prefers-reduced-motion: reduce)') : null
    const coarseMQ = typeof window.matchMedia === 'function' ? window.matchMedia('(pointer: coarse)') : null
    const fineMQ = typeof window.matchMedia === 'function' ? window.matchMedia('(pointer: fine)') : null

    let reduced = Boolean(reduceMQ?.matches)
    let coarseOnly = Boolean(coarseMQ?.matches && !fineMQ?.matches)
    let rafId = 0
    let lastTime = 0
    let particles = []
    const bounds = { left: 0, top: 0, width: 0, height: 0 }
    const targetPointer = { active: false, x: -9999, y: -9999 }
    const smoothPointer = { active: false, x: -9999, y: -9999 }

    const clearPointer = () => {
      targetPointer.active = false
      targetPointer.x = -9999
      targetPointer.y = -9999
      smoothPointer.active = false
      smoothPointer.x = -9999
      smoothPointer.y = -9999
    }

    const measureAndResize = () => {
      const rect = canvas.getBoundingClientRect()
      const nextW = rect.width > 0 ? rect.width : canvas.clientWidth || window.innerWidth || 1024
      const nextH = rect.height > 0 ? rect.height : canvas.clientHeight || window.innerHeight || 768
      const prevW = bounds.width
      const prevH = bounds.height

      bounds.left = rect.left || 0
      bounds.top = rect.top || 0
      bounds.width = nextW
      bounds.height = nextH

      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      canvas.width = Math.round(nextW * dpr)
      canvas.height = Math.round(nextH * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)

      const desiredCount = resolveParticleCount(nextW, particleCount)
      if (particles.length === 0 || prevW === 0 || prevH === 0) {
        particles = Array.from({ length: desiredCount }, (_, index) => createParticle(nextW, nextH, index))
        return
      }

      const scaleX = nextW / prevW
      const scaleY = nextH / prevH
      const nextParticles = particles.slice(0, desiredCount).map((p) => ({
        ...p,
        ox: Math.max(0, Math.min(nextW, p.ox * scaleX)),
        oy: Math.max(0, Math.min(nextH, p.oy * scaleY)),
        x: Math.max(0, Math.min(nextW, p.x * scaleX)),
        y: Math.max(0, Math.min(nextH, p.y * scaleY)),
      }))
      for (let i = nextParticles.length; i < desiredCount; i += 1) {
        nextParticles.push(createParticle(nextW, nextH, i))
      }
      particles = nextParticles
    }

    const draw = () => {
      const { width, height } = bounds
      if (width <= 0 || height <= 0) return

      const dark = document.documentElement.dataset.theme === 'dark'
      const violetRgb = dark ? '139, 92, 246' : '124, 58, 237'
      const violetBrightRgb = dark ? '167, 139, 250' : '124, 58, 237'
      const crimsonRgb = dark ? '239, 35, 60' : '217, 4, 41'
      const crimsonBrightRgb = dark ? '255, 90, 110' : '217, 4, 41'
      const baseLineAlpha = dark ? 0.32 : 0.22
      const displacedLineBoost = dark ? 0.16 : 0.14
      const restNodeAlpha = dark ? 0.52 : 0.42
      const restCrimsonAlpha = dark ? 0.5 : 0.38
      const activeNodeAlpha = dark ? 0.94 : 0.9
      const haloAlpha = dark ? 0.2 : 0.15

      ctx.clearRect(0, 0, width, height)

      const displacedFlags = new Array(particles.length)
      for (let i = 0; i < particles.length; i += 1) {
        const p = particles[i]
        const dx = p.x - p.ox
        const dy = p.y - p.oy
        displacedFlags[i] = dx * dx + dy * dy > DISPLACEMENT_THRESHOLD * DISPLACEMENT_THRESHOLD
      }

      const connectionDistSq = CONNECTION_DISTANCE * CONNECTION_DISTANCE
      ctx.lineWidth = 1

      for (let i = 0; i < particles.length; i += 1) {
        const p1 = particles[i]
        for (let j = i + 1; j < particles.length; j += 1) {
          const p2 = particles[j]
          const dx = p2.x - p1.x
          const dy = p2.y - p1.y
          const distSq = dx * dx + dy * dy
          if (distSq < connectionDistSq) {
            const dist = Math.sqrt(distSq)
            const proximity = 1 - dist / CONNECTION_DISTANCE
            const boosted = displacedFlags[i] || displacedFlags[j]
            const alpha = proximity * (baseLineAlpha + (boosted ? displacedLineBoost : 0))
            ctx.beginPath()
            ctx.strokeStyle = `rgba(${violetRgb}, ${alpha.toFixed(3)})`
            ctx.moveTo(p1.x, p1.y)
            ctx.lineTo(p2.x, p2.y)
            ctx.stroke()
          }
        }
      }

      for (let i = 0; i < particles.length; i += 1) {
        const p = particles[i]
        const displaced = displacedFlags[i]
        const nodeRgb = p.accent ? crimsonRgb : violetRgb
        const brightRgb = p.accent ? crimsonBrightRgb : violetBrightRgb

        if (displaced) {
          ctx.fillStyle = `rgba(${brightRgb}, ${haloAlpha})`
          ctx.beginPath()
          ctx.arc(p.x, p.y, PARTICLE_RADIUS * 2.6, 0, Math.PI * 2)
          ctx.fill()

          ctx.fillStyle = `rgba(${brightRgb}, ${activeNodeAlpha})`
          ctx.beginPath()
          ctx.arc(p.x, p.y, PARTICLE_RADIUS * 1.25, 0, Math.PI * 2)
          ctx.fill()
        } else {
          ctx.fillStyle = `rgba(${nodeRgb}, ${p.accent ? restCrimsonAlpha : restNodeAlpha})`
          ctx.beginPath()
          ctx.arc(p.x, p.y, PARTICLE_RADIUS, 0, Math.PI * 2)
          ctx.fill()
        }
      }
    }

    const stepPhysics = (step) => {
      const { width, height } = bounds
      if (targetPointer.active) {
        const damp = 1 - Math.pow(0.74, step)
        smoothPointer.x += (targetPointer.x - smoothPointer.x) * damp
        smoothPointer.y += (targetPointer.y - smoothPointer.y) * damp
      }

      const radiusSq = REPULSION_RADIUS * REPULSION_RADIUS
      const frictionFactor = Math.pow(FRICTION, step)
      const allowRepulsion = smoothPointer.active && !coarseOnly && !reduced

      for (let i = 0; i < particles.length; i += 1) {
        const p = particles[i]

        p.ox += p.ovx * step
        p.oy += p.ovy * step
        if (p.ox < 0) {
          p.ox = 0
          p.ovx *= -1
        } else if (p.ox > width) {
          p.ox = width
          p.ovx *= -1
        }
        if (p.oy < 0) {
          p.oy = 0
          p.ovy *= -1
        } else if (p.oy > height) {
          p.oy = height
          p.ovy *= -1
        }

        if (allowRepulsion) {
          const dx = p.x - smoothPointer.x
          const dy = p.y - smoothPointer.y
          const distSq = dx * dx + dy * dy
          if (distSq < radiusSq) {
            const dist = Math.sqrt(distSq) || 0.0001
            const force = ((REPULSION_RADIUS - dist) / REPULSION_RADIUS) * REPULSION_STRENGTH * step
            p.vx += (dx / dist) * force
            p.vy += (dy / dist) * force
          }
        }

        p.vx += (p.ox - p.x) * SPRING_TENSION * step
        p.vy += (p.oy - p.y) * SPRING_TENSION * step
        p.vx *= frictionFactor
        p.vy *= frictionFactor
        p.x += p.vx * step
        p.y += p.vy * step
      }
    }

    const stopLoop = () => {
      if (rafId) {
        cancelAnimationFrame(rafId)
        rafId = 0
      }
      lastTime = 0
    }

    const tick = (timestamp) => {
      rafId = 0
      if (reduced || document.hidden) return
      const dt = lastTime ? timestamp - lastTime : 1000 / 60
      lastTime = timestamp
      const step = Math.max(0.25, Math.min(dt / (1000 / 60), 2.5))
      stepPhysics(step)
      draw()
      rafId = requestAnimationFrame(tick)
    }

    const startLoop = () => {
      if (reduced || document.hidden || rafId) return
      lastTime = 0
      rafId = requestAnimationFrame(tick)
    }

    const onPointerMove = (event) => {
      if (reduced || coarseOnly || event.pointerType === 'touch') return
      const localX = event.clientX - bounds.left
      const localY = event.clientY - bounds.top
      targetPointer.active = true
      targetPointer.x = localX
      targetPointer.y = localY
      if (!smoothPointer.active) {
        smoothPointer.active = true
        smoothPointer.x = localX
        smoothPointer.y = localY
      }
    }

    const onDocumentPointerOut = (event) => {
      if (!event.relatedTarget) clearPointer()
    }

    const onResize = () => {
      measureAndResize()
      if (reduced) draw()
    }

    const onVisibilityChange = () => {
      if (document.hidden) {
        stopLoop()
      } else if (reduced) {
        draw()
      } else {
        startLoop()
      }
    }

    const onReduceChange = (event) => {
      reduced = Boolean(event?.matches ?? reduceMQ?.matches)
      if (reduced) {
        stopLoop()
        clearPointer()
        for (let i = 0; i < particles.length; i += 1) {
          particles[i].x = particles[i].ox
          particles[i].y = particles[i].oy
          particles[i].vx = 0
          particles[i].vy = 0
        }
        draw()
      } else {
        startLoop()
      }
    }

    const onPointerModeChange = () => {
      coarseOnly = Boolean(coarseMQ?.matches && !fineMQ?.matches)
      if (coarseOnly) clearPointer()
    }

    measureAndResize()
    draw()
    if (!reduced && !document.hidden) startLoop()

    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(onResize) : null
    ro?.observe(canvas)

    const themeObserver =
      typeof MutationObserver === 'function'
        ? new MutationObserver(() => {
            if (reduced && !document.hidden) draw()
          })
        : null
    themeObserver?.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme'],
    })

    window.addEventListener('pointermove', onPointerMove, { passive: true })
    window.addEventListener('blur', clearPointer)
    window.addEventListener('resize', onResize, { passive: true })
    document.addEventListener('pointerout', onDocumentPointerOut)
    document.addEventListener('visibilitychange', onVisibilityChange)
    const unsubReduce = subscribeMedia(reduceMQ, onReduceChange)
    const unsubCoarse = subscribeMedia(coarseMQ, onPointerModeChange)
    const unsubFine = subscribeMedia(fineMQ, onPointerModeChange)

    return () => {
      stopLoop()
      ro?.disconnect()
      themeObserver?.disconnect()
      window.removeEventListener('pointermove', onPointerMove)
      window.removeEventListener('blur', clearPointer)
      window.removeEventListener('resize', onResize)
      document.removeEventListener('pointerout', onDocumentPointerOut)
      document.removeEventListener('visibilitychange', onVisibilityChange)
      unsubReduce()
      unsubCoarse()
      unsubFine()
    }
  }, [particleCount])

  return (
    <canvas
      ref={canvasRef}
      className={`neural-bg-canvas ${className}`.trim()}
      style={{ pointerEvents: 'none' }}
      aria-hidden="true"
      data-testid="neural-background"
    />
  )
}
