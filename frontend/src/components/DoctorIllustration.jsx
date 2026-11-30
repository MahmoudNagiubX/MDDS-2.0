import { useId } from 'react'

/**
 * Original sculptural SVG illustration of the MDDS AI Medical Assistant character.
 * Matches the Crimson Clinical rounded geometry, multi-stop gradients, top-left key light,
 * and ground shadow language used by the anatomical organs in organs.jsx.
 */
export function AiDoctorIllustration({ className = '', decorative = true, compact = false }) {
  const uid = useId().replace(/:/g, '')
  const viewBox = compact ? '28 16 184 192' : '0 0 240 240'

  return (
    <svg
      viewBox={viewBox}
      className={className}
      role={decorative ? undefined : 'img'}
      aria-hidden={decorative ? 'true' : undefined}
      aria-label={decorative ? undefined : 'MDDS Medical Assistant character'}
      data-testid="ai-doctor-illustration"
    >
      <defs>
        <radialGradient id={`${uid}shadow`} cx="50%" cy="50%" r="50%">
          <stop offset="0" stopColor="#2B2D42" stopOpacity="0.24" />
          <stop offset="1" stopColor="#2B2D42" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={`${uid}head`} cx="32%" cy="24%" r="82%">
          <stop offset="0" stopColor="#FFFFFF" />
          <stop offset="0.48" stopColor="#EDF2F4" />
          <stop offset="1" stopColor="#C4CDE0" />
        </radialGradient>
        <linearGradient id={`${uid}visor`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#3B3E66" />
          <stop offset="0.52" stopColor="#28264B" />
          <stop offset="1" stopColor="#18192B" />
        </linearGradient>
        <radialGradient id={`${uid}coat`} cx="30%" cy="22%" r="88%">
          <stop offset="0" stopColor="#FFFFFF" />
          <stop offset="0.56" stopColor="#EDF2F4" />
          <stop offset="1" stopColor="#C6D0E3" />
        </radialGradient>
        <linearGradient id={`${uid}lapel`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#FFFFFF" />
          <stop offset="1" stopColor="#D6DFEE" />
        </linearGradient>
        <linearGradient id={`${uid}scrub`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#585D85" />
          <stop offset="1" stopColor="#28264B" />
        </linearGradient>
        <linearGradient id={`${uid}metal`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#B8C0E0" />
          <stop offset="0.55" stopColor="#6E739E" />
          <stop offset="1" stopColor="#3D4066" />
        </linearGradient>
        <linearGradient id={`${uid}tube`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#656B94" />
          <stop offset="0.6" stopColor="#3B3E62" />
          <stop offset="1" stopColor="#23253D" />
        </linearGradient>
        <radialGradient id={`${uid}crimson`} cx="34%" cy="30%" r="76%">
          <stop offset="0" stopColor="#FF6B7D" />
          <stop offset="0.48" stopColor="#EF233C" />
          <stop offset="1" stopColor="#A40038" />
        </radialGradient>
        <radialGradient id={`${uid}shine`} cx="28%" cy="22%" r="48%">
          <stop offset="0" stopColor="#FFFFFF" stopOpacity="0.62" />
          <stop offset="1" stopColor="#FFFFFF" stopOpacity="0" />
        </radialGradient>
      </defs>

      {!compact && <ellipse cx="120" cy="224" rx="74" ry="10" fill={`url(#${uid}shadow)`} />}

      {/* Inner clinical scrub neckline */}
      <rect x="103" y="112" width="34" height="32" rx="12" fill={`url(#${uid}scrub)`} />
      <path d="M94 128 L120 182 L146 128 Z" fill={`url(#${uid}scrub)`} />

      {/* White clinical coat */}
      <path
        d="M42 208 C42 166 56 138 94 126 L120 178 L146 126 C184 138 198 166 198 208 C174 217 148 220 120 220 C92 220 66 217 42 208 Z"
        fill={`url(#${uid}coat)`}
        stroke="#B5C0D6"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <path
        d="M94 126 L77 146 L93 156 L83 171 L120 198 L120 178 Z"
        fill={`url(#${uid}lapel)`}
        stroke="#B5C0D6"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path
        d="M146 126 L163 146 L147 156 L157 171 L120 198 L120 178 Z"
        fill={`url(#${uid}lapel)`}
        stroke="#B5C0D6"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path d="M120 198 V219" stroke="#B5C0D6" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M148 182 H174" stroke="#959EC9" strokeWidth="2.4" strokeLinecap="round" />

      {/* Draped stethoscope */}
      <path
        d="M95 125 C73 135 67 166 80 189"
        fill="none"
        stroke={`url(#${uid}tube)`}
        strokeWidth="6.5"
        strokeLinecap="round"
      />
      <path
        d="M145 125 C167 135 172 164 159 185"
        fill="none"
        stroke={`url(#${uid}tube)`}
        strokeWidth="6.5"
        strokeLinecap="round"
      />
      <path
        d="M93 128 C76 138 71 161 78 180"
        fill="none"
        stroke="#C4CBE6"
        strokeWidth="1.6"
        strokeLinecap="round"
        opacity="0.55"
      />
      <path
        d="M147 128 C163 138 168 159 161 177"
        fill="none"
        stroke="#C4CBE6"
        strokeWidth="1.6"
        strokeLinecap="round"
        opacity="0.55"
      />
      {/* Stethoscope chestpiece & binaural tip */}
      <circle cx="82" cy="190" r="11.5" fill={`url(#${uid}crimson)`} stroke="#8D002D" strokeWidth="1.4" />
      <circle cx="82" cy="190" r="6.8" fill="#EDF2F4" />
      <circle cx="82" cy="190" r="2.6" fill="#4E5174" />
      <circle cx="157" cy="187" r="6" fill={`url(#${uid}metal)`} />
      <circle cx="157" cy="187" r="2.3" fill="#EDF2F4" />

      {/* Side acoustic pods */}
      <rect x="64" y="60" width="13" height="30" rx="6.5" fill={`url(#${uid}metal)`} stroke="#8E96C0" strokeWidth="1.4" />
      <rect x="163" y="60" width="13" height="30" rx="6.5" fill={`url(#${uid}metal)`} stroke="#8E96C0" strokeWidth="1.4" />

      {/* Sculptural head shell */}
      <rect x="74" y="23" width="92" height="95" rx="44" fill={`url(#${uid}head)`} stroke="#B5C0D6" strokeWidth="2" />
      <rect x="74" y="23" width="92" height="95" rx="44" fill={`url(#${uid}shine)`} />

      {/* One subtle AI mark on the forehead crest */}
      <path
        d="M120 29.5 L122.1 34.4 L127 36.5 L122.1 38.6 L120 43.5 L117.9 38.6 L113 36.5 L117.9 34.4 Z"
        fill={`url(#${uid}crimson)`}
      />

      {/* Dark indigo clinical visor */}
      <rect x="85" y="48" width="70" height="47" rx="22" fill={`url(#${uid}visor)`} stroke="#4E5174" strokeWidth="1.5" />
      <path
        d="M95 56 C106 51 124 51 138 54"
        fill="none"
        stroke="#FFFFFF"
        strokeOpacity="0.24"
        strokeWidth="3"
        strokeLinecap="round"
      />

      {/* Calm expressive assistant eyes and subtle smile */}
      <circle cx="106" cy="70" r="8.2" fill="#959EC9" opacity="0.24" />
      <circle cx="134" cy="70" r="8.2" fill="#959EC9" opacity="0.24" />
      <circle cx="106" cy="70" r="5.3" fill="#EDF2F4" />
      <circle cx="134" cy="70" r="5.3" fill="#EDF2F4" />
      <circle cx="104.3" cy="68.3" r="1.8" fill="#FFFFFF" />
      <circle cx="132.3" cy="68.3" r="1.8" fill="#FFFFFF" />
      <path
        d="M112 81.5 Q120 86 128 81.5"
        fill="none"
        stroke="#959EC9"
        strokeWidth="2.2"
        strokeLinecap="round"
        opacity="0.88"
      />
    </svg>
  )
}
