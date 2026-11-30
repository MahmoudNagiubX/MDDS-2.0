import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import { motion, useMotionValue, useSpring, useTransform } from 'motion/react'
import { Bean, Brain, Droplet, HeartPulse } from 'lucide-react'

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

  useEffect(() => {
    const node = heroRef.current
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
  }, [heroRef, enabled, rawX, rawY])

  return { x, y }
}

/** Sculptural anatomical heart SVG adapted faithfully from MDDS Crimson Clinical Intelligence design. */
export function HeartIllustration({ className = '', decorative = true }) {
  const uid = useId().replace(/:/g, '')
  return (
    <svg
      viewBox="0 0 400 412"
      className={className}
      role={decorative ? undefined : 'img'}
      aria-hidden={decorative ? 'true' : undefined}
      aria-label={decorative ? undefined : 'Illustration of a human heart'}
    >
      <defs>
        <radialGradient id={`${uid}s`} cx="50%" cy="50%" r="50%">
          <stop offset="0" stopColor="#2B2D42" stopOpacity=".28" />
          <stop offset="1" stopColor="#2B2D42" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={`${uid}b`} cx="34%" cy="32%" r="78%">
          <stop offset="0" stopColor="#FF7A8A" />
          <stop offset=".35" stopColor="#EF233C" />
          <stop offset=".75" stopColor="#B8022A" />
          <stop offset="1" stopColor="#6E0019" />
        </radialGradient>
        <linearGradient id={`${uid}a`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#FF8C99" />
          <stop offset=".6" stopColor="#E0283F" />
          <stop offset="1" stopColor="#9A0526" />
        </linearGradient>
        <linearGradient id={`${uid}v`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#A9AFD6" />
          <stop offset=".6" stopColor="#6F74A3" />
          <stop offset="1" stopColor="#3E4068" />
        </linearGradient>
        <radialGradient id={`${uid}h`} cx="30%" cy="28%" r="40%">
          <stop offset="0" stopColor="#fff" stopOpacity=".55" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <ellipse cx="205" cy="382" rx="130" ry="16" fill={`url(#${uid}s)`} />
      <path d="M138 196 C134 150 136 108 140 62" stroke={`url(#${uid}v)`} strokeWidth="30" strokeLinecap="round" fill="none" />
      <path d="M176 176 C170 136 150 104 112 96 C96 93 84 100 76 112" stroke={`url(#${uid}v)`} strokeWidth="28" strokeLinecap="round" fill="none" />
      <path d="M214 170 C206 112 220 66 262 58 C300 52 318 82 306 120" stroke={`url(#${uid}a)`} strokeWidth="34" strokeLinecap="round" fill="none" />
      <path d="M236 70 V22 M262 60 V16 M288 66 L300 26" stroke={`url(#${uid}a)`} strokeWidth="15" strokeLinecap="round" fill="none" />
      <ellipse cx="300" cy="170" rx="40" ry="30" fill="#C10C30" />
      <path
        d="M196 150 C150 128 96 156 92 220 C88 292 150 352 214 396 C228 405 240 403 250 392 C300 338 336 286 332 222 C328 164 288 132 242 142 C228 145 212 156 196 150 Z"
        fill={`url(#${uid}b)`}
      />
      <path d="M112 182 C98 170 92 200 104 212 C116 222 128 206 122 194 Z" fill="#D51634" />
      <g fill="none" stroke="#7A0018" strokeLinecap="round" opacity=".75">
        <path d="M222 168 C214 220 222 290 236 356" strokeWidth="5" />
        <path d="M226 214 C252 222 276 240 294 268" strokeWidth="3.5" />
        <path d="M228 262 C206 276 186 294 172 322" strokeWidth="3.5" />
        <path d="M232 306 C250 318 262 330 270 346" strokeWidth="3" />
        <path d="M160 186 C142 220 136 254 142 288" strokeWidth="3" />
      </g>
      <path
        d="M196 150 C150 128 96 156 92 220 C88 292 150 352 214 396 C228 405 240 403 250 392 C300 338 336 286 332 222 C328 164 288 132 242 142 C228 145 212 156 196 150 Z"
        fill={`url(#${uid}h)`}
      />
    </svg>
  )
}

/** Sculptural anatomical brain companion adapted faithfully from MDDS Crimson Clinical Intelligence design. */
export function BrainIllustration({ className = '', decorative = true }) {
  const uid = useId().replace(/:/g, '')
  return (
    <svg
      viewBox="0 0 400 400"
      className={className}
      role={decorative ? undefined : 'img'}
      aria-hidden={decorative ? 'true' : undefined}
      aria-label={decorative ? undefined : 'Illustration of a human brain'}
    >
      <defs>
        <radialGradient id={`${uid}s`} cx="50%" cy="50%" r="50%">
          <stop offset="0" stopColor="#2B2D42" stopOpacity=".24" />
          <stop offset="1" stopColor="#2B2D42" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={`${uid}b`} cx="35%" cy="30%" r="80%">
          <stop offset="0" stopColor="#FBD3D9" />
          <stop offset=".4" stopColor="#F08D9C" />
          <stop offset=".8" stopColor="#C9475F" />
          <stop offset="1" stopColor="#8E2440" />
        </radialGradient>
        <radialGradient id={`${uid}c`} cx="40%" cy="30%" r="80%">
          <stop offset="0" stopColor="#F2A2AE" />
          <stop offset="1" stopColor="#9A3049" />
        </radialGradient>
        <radialGradient id={`${uid}h`} cx="32%" cy="24%" r="42%">
          <stop offset="0" stopColor="#fff" stopOpacity=".5" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <ellipse cx="205" cy="372" rx="126" ry="15" fill={`url(#${uid}s)`} />
      <path d="M232 268 C236 300 236 330 226 360 L254 362 C262 330 262 296 256 266 Z" fill="#B85468" />
      <path d="M236 266 C262 242 318 242 338 270 C350 290 334 316 300 320 C268 324 240 304 236 266 Z" fill={`url(#${uid}c)`} />
      <g fill="none" stroke="#7E2239" strokeWidth="2" opacity=".55" strokeLinecap="round">
        <path d="M250 276 C276 264 312 266 332 280" /><path d="M248 288 C276 278 314 280 334 292" />
        <path d="M252 300 C280 292 312 294 328 304" /><path d="M262 312 C284 306 304 308 316 314" />
      </g>
      <path
        d="M70 214 C56 160 84 104 140 84 C188 66 250 66 298 88 C346 110 370 158 360 206 C352 246 322 262 290 260 C268 258 252 270 236 276 C200 290 150 288 116 272 C92 260 76 240 70 214 Z"
        fill={`url(#${uid}b)`}
      />
      <g fill="none" stroke="#8E2440" strokeWidth="3.2" strokeLinecap="round" opacity=".55">
        <path d="M206 72 C198 110 214 140 204 176 C196 204 210 224 230 238" />
        <path d="M120 112 C140 120 146 140 132 156 C120 170 128 190 146 196" />
        <path d="M156 92 C170 104 168 126 182 136" />
        <path d="M250 82 C238 104 256 120 248 142 C242 160 262 170 280 166" />
        <path d="M300 104 C290 124 304 140 318 140 C334 140 340 160 332 176" />
        <path d="M94 182 C116 178 128 196 120 214 C114 230 128 246 148 244" />
        <path d="M162 214 C178 200 200 210 198 228 C196 246 216 254 232 250" />
        <path d="M262 196 C280 186 300 196 300 214 C300 230 318 238 334 230" />
        <path d="M150 156 C168 150 186 162 180 180" />
        <path d="M232 160 C250 152 268 164 262 184" />
        <path d="M306 190 C322 180 340 186 346 200" />
        <path d="M84 150 C98 140 112 146 112 160" />
      </g>
      <path d="M130 236 C170 214 214 206 262 214" fill="none" stroke="#7A1E36" strokeWidth="5" strokeLinecap="round" opacity=".6" />
      <path
        d="M70 214 C56 160 84 104 140 84 C188 66 250 66 298 88 C346 110 370 158 360 206 C352 246 322 262 290 260 C268 258 252 270 236 276 C200 290 150 288 116 272 C92 260 76 240 70 214 Z"
        fill={`url(#${uid}h)`}
      />
    </svg>
  )
}

/** Low-opacity ambient ECG rhythm strips and pointer-reactive radial aura. Never intercepts pointer events. */
export function HeartbeatAtmosphere({ pointerX, pointerY, reducedMotion }) {
  const visible = useDocumentVisible()
  const paused = !visible || reducedMotion
  const primaryPath = useMemo(() => buildEcgWavePath(8, 300, 64, 1), [])
  const secondaryPath = useMemo(() => buildEcgWavePath(8, 300, 64, 0.72), [])

  const glowX = useTransform(pointerX, [-0.5, 0.5], [-44, 44])
  const glowY = useTransform(pointerY, [-0.5, 0.5], [-28, 28])
  const wave1X = useTransform(pointerX, [-0.5, 0.5], [-12, 12])
  const wave1Y = useTransform(pointerY, [-0.5, 0.5], [-6, 6])
  const wave2X = useTransform(pointerX, [-0.5, 0.5], [8, -8])
  const wave2Y = useTransform(pointerY, [-0.5, 0.5], [4, -4])

  return (
    <div
      className={`ecg-atmosphere ${paused ? 'is-paused' : ''} ${reducedMotion ? 'is-reduced' : ''}`}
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

export function useHeartbeatMotionState(heroRef) {
  const reducedMotion = usePrefersReducedMotion()
  const finePointer = useFinePointer()
  const { x, y } = useHeroPointer(heroRef, !reducedMotion && finePointer)
  return { pointerX: x, pointerY: y, reducedMotion }
}
