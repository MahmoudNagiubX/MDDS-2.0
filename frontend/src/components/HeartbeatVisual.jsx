import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import { motion, useMotionValue, useSpring, useTransform } from 'motion/react'
import { Bean, Brain, Droplet, HeartPulse } from 'lucide-react'
import { BrainIllustration, HeartIllustration } from './organs'

export { BrainIllustration, HeartIllustration }

const PATHWAYS = [
  { key: 'heart', name: 'Cardiovascular', to: '/assessments/heart', icon: HeartPulse, cls: 'o1' },
  { key: 'brain', name: 'Brain MRI', to: '/assessments/brain', icon: Brain, cls: 'o2' },
  { key: 'diabetes', name: 'Diabetes', to: '/assessments/diabetes', icon: Droplet, cls: 'o3' },
  { key: 'kidney', name: 'Kidney', to: '/assessments/kidney', icon: Bean, cls: 'o4' },
]

function buildEcgWavePath(cycles = 8, cycleWidth = 300, baseline = 64, scale = 1) {
  const parts = [`M0,${baseline}`]
  for (let i = 0; i < cycles; i += 1) {
    const x0 = i * cycleWidth
    const pY = baseline - 8 * scale
    const qY = baseline + 8 * scale
    const rY = baseline - 44 * scale
    const sY = baseline + 30 * scale
    const tY = baseline - 15 * scale
    parts.push(
      `L${x0 + 56},${baseline}`,
      `C${x0 + 64},${pY} ${x0 + 72},${pY} ${x0 + 78},${baseline}`,
      `L${x0 + 100},${baseline}`,
      `L${x0 + 106},${qY}`,
      `L${x0 + 114},${rY}`,
      `L${x0 + 122},${sY}`,
      `L${x0 + 128},${baseline}`,
      `L${x0 + 152},${baseline}`,
      `C${x0 + 162},${tY} ${x0 + 178},${tY} ${x0 + 188},${baseline}`,
      `L${x0 + cycleWidth},${baseline}`,
    )
  }
  return parts.join(' ')
}

function subscribeMediaQuery(query, onChange) {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return () => {}
  const mq = window.matchMedia(query)
  if (typeof mq.addEventListener === 'function') {
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }
  if (typeof mq.addListener === 'function') {
    mq.addListener(onChange)
    return () => mq.removeListener(onChange)
  }
  return () => {}
}

export function usePrefersReducedMotion() {
  const [reduced, setReduced] = useState(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches
  })
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return undefined
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    setReduced(mq.matches)
    return subscribeMediaQuery('(prefers-reduced-motion: reduce)', (event) => setReduced(event.matches))
  }, [])
  return reduced
}

function useFinePointer() {
  const [fine, setFine] = useState(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return true
    return window.matchMedia('(pointer: fine)').matches
  })
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return undefined
    const mq = window.matchMedia('(pointer: fine)')
    setFine(mq.matches)
    return subscribeMediaQuery('(pointer: fine)', (event) => setFine(event.matches))
  }, [])
  return fine
}

function useDocumentVisible() {
  const [visible, setVisible] = useState(() => (typeof document === 'undefined' ? true : !document.hidden))
  useEffect(() => {
    if (typeof document === 'undefined') return undefined
    const onVisibility = () => setVisible(!document.hidden)
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
  }, [])
  return visible
}

/** Tracks subtle normalized pointer position [-0.5, 0.5] with cached bounds to avoid layout thrashing. */
export function useHeroPointer(heroRef, enabled) {
  const rawX = useMotionValue(0)
  const rawY = useMotionValue(0)
  const springConfig = useMemo(() => ({ stiffness: 75, damping: 24, mass: 0.75 }), [])
  const x = useSpring(rawX, springConfig)
  const y = useSpring(rawY, springConfig)
  const rectRef = useRef(null)
  const [mountedNode, setMountedNode] = useState(null)

  const attachRef = useCallback(
    (node) => {
      if (heroRef && typeof heroRef === 'object' && 'current' in heroRef) {
        heroRef.current = node
      }
      setMountedNode((prev) => (prev === node ? prev : node))
    },
    [heroRef]
  )

  useEffect(() => {
    const node = mountedNode ?? heroRef?.current ?? null
    if (!enabled || !node) {
      rawX.set(0)
      rawY.set(0)
      return undefined
    }

    const measure = () => {
      rectRef.current = node.getBoundingClientRect()
    }
    measure()

    const onPointerEnter = () => {
      measure()
    }
    const onPointerMove = (event) => {
      const rect = rectRef.current
      if (!rect || rect.width === 0 || rect.height === 0) return
      const nx = Math.max(-0.5, Math.min(0.5, (event.clientX - rect.left) / rect.width - 0.5))
      const ny = Math.max(-0.5, Math.min(0.5, (event.clientY - rect.top) / rect.height - 0.5))
      rawX.set(nx)
      rawY.set(ny)
    }
    const onPointerLeave = () => {
      rawX.set(0)
      rawY.set(0)
    }

    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(measure) : null
    ro?.observe(node)
    window.addEventListener('resize', measure, { passive: true })
    node.addEventListener('pointerenter', onPointerEnter, { passive: true })
    node.addEventListener('pointermove', onPointerMove, { passive: true })
    node.addEventListener('pointerleave', onPointerLeave, { passive: true })

    return () => {
      ro?.disconnect()
      window.removeEventListener('resize', measure)
      node.removeEventListener('pointerenter', onPointerEnter)
      node.removeEventListener('pointermove', onPointerMove)
      node.removeEventListener('pointerleave', onPointerLeave)
    }
  }, [mountedNode, heroRef, enabled, rawX, rawY])

  return { x, y, attachRef }
}

/** Low-opacity ambient ECG rhythm strips and pointer-reactive radial aura. Never intercepts pointer events. */
export function HeartbeatAtmosphere({ pointerX, pointerY, reducedMotion, subtle = false }) {
  const visible = useDocumentVisible()
  const paused = !visible || reducedMotion
  const primaryPath = useMemo(() => buildEcgWavePath(8, 300, 64, 1), [])
  const secondaryPath = useMemo(() => buildEcgWavePath(8, 300, 64, 0.72), [])

  const glowRangeX = subtle ? 26 : 44
  const glowRangeY = subtle ? 16 : 28
  const wave1RangeX = subtle ? 7 : 12
  const wave1RangeY = subtle ? 3 : 6
  const wave2RangeX = subtle ? 5 : 8
  const wave2RangeY = subtle ? 2 : 4

  const glowX = useTransform(pointerX, [-0.5, 0.5], [-glowRangeX, glowRangeX])
  const glowY = useTransform(pointerY, [-0.5, 0.5], [-glowRangeY, glowRangeY])
  const wave1X = useTransform(pointerX, [-0.5, 0.5], [-wave1RangeX, wave1RangeX])
  const wave1Y = useTransform(pointerY, [-0.5, 0.5], [-wave1RangeY, wave1RangeY])
  const wave2X = useTransform(pointerX, [-0.5, 0.5], [wave2RangeX, -wave2RangeX])
  const wave2Y = useTransform(pointerY, [-0.5, 0.5], [wave2RangeY, -wave2RangeY])

  return (
    <div
      className={`ecg-atmosphere ${subtle ? 'is-banner' : ''} ${paused ? 'is-paused' : ''} ${reducedMotion ? 'is-reduced' : ''}`}
      aria-hidden="true"
      data-testid="heartbeat-atmosphere"
    >
      <motion.div
        className="ecg-pointer-glow"
        style={reducedMotion ? undefined : { x: glowX, y: glowY }}
      />
      <div className="ecg-baseline" />
      <motion.div
        className="ecg-wave-parallax ecg-wave-parallax-primary"
        style={reducedMotion ? undefined : { x: wave1X, y: wave1Y }}
      >
        <div className="ecg-wave-track ecg-track-primary">
          <svg viewBox="0 0 2400 120" preserveAspectRatio="none">
            <path d={primaryPath} fill="none" stroke="var(--ecg-stroke-accent)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
      </motion.div>
      <motion.div
        className="ecg-wave-parallax ecg-wave-parallax-secondary"
        style={reducedMotion ? undefined : { x: wave2X, y: wave2Y }}
      >
        <div className="ecg-wave-track ecg-track-secondary">
          <svg viewBox="0 0 2400 120" preserveAspectRatio="none">
            <path d={secondaryPath} fill="none" stroke="var(--ecg-stroke)" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
      </motion.div>
    </div>
  )
}

const NEURAL_NODES = [
  [88, 74, false],
  [194, 48, false],
  [296, 108, true],
  [142, 168, false],
  [64, 266, false],
  [238, 258, false],
  [348, 206, false],
  [472, 68, true],
  [588, 128, false],
  [682, 58, false],
  [794, 102, false],
  [886, 62, false],
  [736, 204, true],
  [864, 214, false],
  [622, 294, true],
  [804, 326, false],
]

const NEURAL_EDGES = [
  [0, 1], [1, 2], [0, 3], [2, 3], [3, 4], [3, 5], [4, 5], [2, 6], [5, 6],
  [1, 7], [7, 8], [8, 9], [9, 10], [10, 11], [8, 12], [10, 12], [12, 13],
  [11, 13], [6, 14], [8, 14], [12, 14], [12, 15], [13, 15], [14, 15],
]

/** Low-opacity neural constellation and pointer-reactive radial aura. Never intercepts pointer events. */
export function NeuralPulseAtmosphere({ pointerX, pointerY, reducedMotion, variant = 'workspace' }) {
  const visible = useDocumentVisible()
  const paused = !visible || reducedMotion
  const fallbackX = useMotionValue(0)
  const fallbackY = useMotionValue(0)
  const activeX = pointerX ?? fallbackX
  const activeY = pointerY ?? fallbackY

  const glowRangeX = variant === 'workspace' ? 22 : 24
  const glowRangeY = variant === 'workspace' ? 14 : 16
  const meshRangeX = variant === 'workspace' ? 7 : 9
  const meshRangeY = variant === 'workspace' ? 4 : 6

  const glowX = useTransform(activeX, [-0.5, 0.5], [-glowRangeX, glowRangeX])
  const glowY = useTransform(activeY, [-0.5, 0.5], [-glowRangeY, glowRangeY])
  const meshX = useTransform(activeX, [-0.5, 0.5], [meshRangeX, -meshRangeX])
  const meshY = useTransform(activeY, [-0.5, 0.5], [meshRangeY, -meshRangeY])

  return (
    <div
      className={`neural-atmosphere is-${variant} ${paused ? 'is-paused' : ''} ${reducedMotion ? 'is-reduced' : ''}`}
      aria-hidden="true"
      data-testid="neural-atmosphere"
    >
      <motion.div
        className="neural-pointer-glow"
        style={reducedMotion ? undefined : { x: glowX, y: glowY }}
      />
      <motion.svg
        className="neural-constellation"
        viewBox="0 0 960 400"
        preserveAspectRatio="xMidYMid slice"
        style={reducedMotion ? undefined : { x: meshX, y: meshY }}
      >
        <g className="neural-edges" fill="none" stroke="var(--neural-line)" strokeWidth="0.95">
          {NEURAL_EDGES.map(([a, b]) => (
            <line
              key={`${a}-${b}`}
              x1={NEURAL_NODES[a][0]}
              y1={NEURAL_NODES[a][1]}
              x2={NEURAL_NODES[b][0]}
              y2={NEURAL_NODES[b][1]}
            />
          ))}
        </g>
        <g className="neural-nodes">
          {NEURAL_NODES.map(([cx, cy, accent], index) => (
            <g key={index}>
              {accent && (
                <circle
                  cx={cx}
                  cy={cy}
                  r="7.5"
                  fill="none"
                  stroke="var(--neural-node-accent)"
                  strokeWidth="0.85"
                  className="neural-node-ring"
                  style={{ animationDelay: `${(index % 4) * 0.9}s` }}
                />
              )}
              <circle
                cx={cx}
                cy={cy}
                r={accent ? 2.3 : 1.75}
                fill={accent ? 'var(--neural-node-accent)' : 'var(--neural-node)'}
                className={accent ? 'neural-node-core is-accent' : 'neural-node-core'}
              />
            </g>
          ))}
        </g>
      </motion.svg>
    </div>
  )
}

/** Restrained pulse ring and subtle pointer parallax for module header organ illustrations. */
export function BannerOrganMotion({ pointerX, pointerY, reducedMotion, active = true, children }) {
  const visible = useDocumentVisible()
  const paused = !visible || reducedMotion || !active
  const artX = useTransform(pointerX, [-0.5, 0.5], [6, -6])
  const artY = useTransform(pointerY, [-0.5, 0.5], [4, -4])

  return (
    <div
      className={`assessment-banner-art ${paused ? 'is-paused' : ''} ${reducedMotion ? 'is-reduced' : ''}`}
      aria-hidden="true"
    >
      <div className="assessment-banner-glow" />
      {active && <div className="banner-pulse-ring" />}
      <motion.div
        className="assessment-banner-stage"
        style={!active || reducedMotion ? undefined : { x: artX, y: artY }}
      >
        {children}
      </motion.div>
    </div>
  )
}

/** Hero right-column composition: sculptural anatomical heart, upper-right brain companion, cardiac pulse ring, and screening pathway chips. */
export function AnatomicalHeartVisual({ pointerX, pointerY, reducedMotion }) {
  const visible = useDocumentVisible()
  const paused = !visible || reducedMotion

  const orbitX = useTransform(pointerX, [-0.5, 0.5], [-6, 6])
  const orbitY = useTransform(pointerY, [-0.5, 0.5], [-4, 4])
  const heartX = useTransform(pointerX, [-0.5, 0.5], [10, -10])
  const heartY = useTransform(pointerY, [-0.5, 0.5], [7, -7])
  const brainX = useTransform(pointerX, [-0.5, 0.5], [5, -5])
  const brainY = useTransform(pointerY, [-0.5, 0.5], [4, -4])

  return (
    <div className={`hero-art ${paused ? 'is-paused' : ''} ${reducedMotion ? 'is-reduced' : ''}`}>
      <div className="hero-art-visual" aria-hidden="true">
        <div className="hero-glow" />
        <div className="hero-pulse-ring" />
        <motion.svg
          className="hero-orbit"
          viewBox="0 0 600 600"
          style={reducedMotion ? undefined : { x: orbitX, y: orbitY }}
        >
          <circle cx="300" cy="300" r="248" />
          <circle cx="300" cy="300" r="194" strokeDasharray="2 8" />
        </motion.svg>
        <motion.div
          className="hero-heart-stage"
          style={reducedMotion ? undefined : { x: heartX, y: heartY }}
        >
          <div className="hero-heart-beat">
            <HeartIllustration className="hero-heart-svg" decorative />
          </div>
        </motion.div>
        <motion.div
          className="hero-brain-stage"
          style={reducedMotion ? undefined : { x: brainX, y: brainY }}
        >
          <BrainIllustration className="hero-brain-svg" decorative />
        </motion.div>
      </div>
      <ul className="hero-labels" aria-label="Screening pathways">
        {PATHWAYS.map(({ key, name, to, icon: Icon, cls }) => (
          <li key={key} className={`orbit-label ${cls}`}>
            <Link to={to}>
              <Icon size={15} aria-hidden="true" />
              <span>{name}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function useHeartbeatMotionState(heroRef, enabled = true) {
  const reducedMotion = usePrefersReducedMotion()
  const finePointer = useFinePointer()
  const { x, y, attachRef } = useHeroPointer(heroRef, enabled && !reducedMotion && finePointer)
  return { pointerX: x, pointerY: y, reducedMotion, ref: attachRef }
}
