import { useId } from 'react'

/**
 * Original generic anatomical illustrations (vector, sculptural shading).
 * Consistent frame, top-left key light, and ground shadow across all four modules.
 * Not patient-specific and must never mark a suspected disease location.
 */
function OrganFrame({ label, viewBox = '0 0 400 400', children, className = '', decorative = true }) {
  return (
    <svg
      viewBox={viewBox}
      className={className}
      role={decorative ? undefined : 'img'}
      aria-hidden={decorative ? 'true' : undefined}
      aria-label={decorative ? undefined : label}
    >
      {children}
    </svg>
  )
}

function GroundShadow({ id, cy = 372, rx = 130, ry = 16, opacity = 0.28 }) {
  return (
    <>
      <defs>
        <radialGradient id={id} cx="50%" cy="50%" r="50%">
          <stop offset="0" stopColor="#2B2D42" stopOpacity={opacity} />
          <stop offset="1" stopColor="#2B2D42" stopOpacity="0" />
        </radialGradient>
      </defs>
      <ellipse cx="205" cy={cy} rx={rx} ry={ry} fill={`url(#${id})`} />
    </>
  )
}

export function HeartIllustration({ className = '', decorative = true }) {
  const uid = useId().replace(/:/g, '')
  return (
    <OrganFrame
      viewBox="0 0 400 412"
      className={className}
      decorative={decorative}
      label="Illustration of a human heart"
    >
      <GroundShadow id={`${uid}s`} cy={382} />
      <defs>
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
    </OrganFrame>
  )
}

export function BrainIllustration({ className = '', decorative = true }) {
  const uid = useId().replace(/:/g, '')
  return (
    <OrganFrame
      className={className}
      decorative={decorative}
      label="Illustration of a human brain"
    >
      <GroundShadow id={`${uid}s`} rx={126} ry={15} opacity={0.24} />
      <defs>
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
      <path d="M232 268 C236 300 236 330 226 360 L254 362 C262 330 262 296 256 266 Z" fill="#B85468" />
      <path d="M236 266 C262 242 318 242 338 270 C350 290 334 316 300 320 C268 324 240 304 236 266 Z" fill={`url(#${uid}c)`} />
      <g fill="none" stroke="#7E2239" strokeWidth="2" opacity=".55" strokeLinecap="round">
        <path d="M250 276 C276 264 312 266 332 280" />
        <path d="M248 288 C276 278 314 280 334 292" />
        <path d="M252 300 C280 292 312 294 328 304" />
        <path d="M262 312 C284 306 304 308 316 314" />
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
    </OrganFrame>
  )
}

const PANCREAS_BODY_PATH =
  'M96 212 C92 176 120 158 152 166 C186 174 214 176 252 160 C292 144 332 130 356 140 C372 148 368 170 346 182 C314 200 286 214 252 228 C222 240 196 254 170 272 C142 290 104 268 96 212 Z'

const PANCREAS_ACINI = [
  [132, 198, 15],
  [162, 224, 14],
  [192, 200, 14],
  [222, 208, 13],
  [252, 188, 14],
  [280, 178, 12],
  [308, 166, 11],
  [334, 156, 9],
  [128, 236, 13],
  [182, 240, 11],
]

export function PancreasIllustration({ className = '', decorative = true }) {
  const uid = useId().replace(/:/g, '')
  return (
    <OrganFrame
      className={className}
      decorative={decorative}
      label="Illustration of a pancreas"
    >
      <GroundShadow id={`${uid}s`} cy={332} rx={128} ry={16} opacity={0.25} />
      <defs>
        <linearGradient id={`${uid}duo`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#F8D2CA" />
          <stop offset=".52" stopColor="#DF9796" />
          <stop offset="1" stopColor="#A6525D" />
        </linearGradient>
        <radialGradient id={`${uid}b`} cx="34%" cy="28%" r="82%">
          <stop offset="0" stopColor="#FCE0DA" />
          <stop offset=".36" stopColor="#F09990" />
          <stop offset=".72" stopColor="#CA5563" />
          <stop offset="1" stopColor="#87243F" />
        </radialGradient>
        <radialGradient id={`${uid}rim`} cx="64%" cy="84%" r="65%">
          <stop offset="0" stopColor="#6E1730" stopOpacity=".34" />
          <stop offset="1" stopColor="#6E1730" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={`${uid}lobe`} cx="35%" cy="32%" r="68%">
          <stop offset="0" stopColor="#FFE6E0" stopOpacity=".38" />
          <stop offset="1" stopColor="#C95664" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={`${uid}h`} cx="30%" cy="24%" r="48%">
          <stop offset="0" stopColor="#fff" stopOpacity=".56" />
          <stop offset=".55" stopColor="#fff" stopOpacity=".14" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={`${uid}d`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#AEB6DE" />
          <stop offset="1" stopColor="#4E5174" />
        </linearGradient>
        <clipPath id={`${uid}clip`}>
          <path d={PANCREAS_BODY_PATH} />
        </clipPath>
      </defs>
      <path
        d="M118 150 C70 160 58 230 84 270 C104 300 146 306 170 290"
        fill="none"
        stroke={`url(#${uid}duo)`}
        strokeWidth="30"
        strokeLinecap="round"
      />
      <path
        d="M114 146 C70 156 56 220 80 260"
        fill="none"
        stroke="#FFF2EE"
        strokeWidth="7"
        strokeLinecap="round"
        opacity=".32"
      />
      <path
        d="M122 158 C84 166 72 228 96 264 C114 290 148 294 168 282"
        fill="none"
        stroke="#7E2940"
        strokeWidth="6"
        strokeLinecap="round"
        opacity=".2"
      />
      <path
        d="M104 176 C84 202 88 248 118 274 C138 290 160 286 174 274"
        fill="none"
        stroke="#6E1730"
        strokeWidth="12"
        strokeLinecap="round"
        opacity=".2"
      />
      <path d={PANCREAS_BODY_PATH} fill={`url(#${uid}b)`} />
      <g clipPath={`url(#${uid}clip)`}>
        <path d={PANCREAS_BODY_PATH} fill={`url(#${uid}rim)`} />
        {PANCREAS_ACINI.map(([cx, cy, r]) => (
          <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={r} fill={`url(#${uid}lobe)`} />
        ))}
        <g fill="none" stroke="#8E2440" strokeWidth="2.1" strokeLinecap="round" opacity=".38">
          <path d="M122 182 C136 186 144 198 138 212" />
          <path d="M168 176 C178 186 176 202 164 210" />
          <path d="M206 178 C216 188 214 204 202 212" />
          <path d="M246 168 C258 176 258 192 246 202" />
          <path d="M288 154 C298 162 298 176 286 184" />
          <path d="M138 236 C152 240 162 252 156 264" />
          <path d="M196 226 C210 230 218 240 212 250" />
        </g>
        <g fill="none" stroke="#7A1E36" strokeLinecap="round" opacity=".22">
          <path d="M118 222 C170 214 230 206 280 186 C310 174 334 164 350 158" strokeWidth="6.5" />
        </g>
        <g fill="none" stroke={`url(#${uid}d)`} strokeLinecap="round" opacity=".78">
          <path d="M118 222 C170 214 230 206 280 186 C310 174 334 164 350 158" strokeWidth="3.6" />
          <path d="M148 218 C144 202 140 192 132 184" strokeWidth="1.7" opacity=".6" />
          <path d="M190 212 C188 226 184 238 178 248" strokeWidth="1.7" opacity=".6" />
          <path d="M236 202 C234 188 238 178 244 170" strokeWidth="1.6" opacity=".55" />
          <path d="M286 184 C292 194 298 200 306 204" strokeWidth="1.5" opacity=".5" />
        </g>
      </g>
      <path d={PANCREAS_BODY_PATH} fill={`url(#${uid}h)`} />
    </OrganFrame>
  )
}

const KIDNEY_BEAN_PATH = 'M0 -92 C52 -96 78 -48 74 0 C70 52 48 94 4 92 C-30 90 -52 62 -42 34 C-34 14 -14 10 -14 0 C-14 -10 -34 -14 -42 -34 C-54 -64 -36 -90 0 -92 Z'

export function KidneysIllustration({ className = '', decorative = true }) {
  const uid = useId().replace(/:/g, '')
  return (
    <OrganFrame
      className={className}
      decorative={decorative}
      label="Illustration of a pair of kidneys"
    >
      <GroundShadow id={`${uid}s`} />
      <defs>
        <radialGradient id={`${uid}b`} cx="35%" cy="28%" r="85%">
          <stop offset="0" stopColor="#F27D8A" />
          <stop offset=".45" stopColor="#C42B3F" />
          <stop offset="1" stopColor="#6C1022" />
        </radialGradient>
        <radialGradient id={`${uid}h`} cx="30%" cy="25%" r="45%">
          <stop offset="0" stopColor="#fff" stopOpacity=".5" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <path d="M190 40 V360" stroke="#D90429" strokeWidth="16" strokeLinecap="round" />
      <path d="M214 40 V360" stroke="#4E5174" strokeWidth="18" strokeLinecap="round" />
      <path d="M190 178 H142 M214 186 H262" stroke="#D90429" strokeWidth="8" strokeLinecap="round" />
      <path d="M214 196 H150 M190 204 H256" stroke="#4E5174" strokeWidth="8" strokeLinecap="round" opacity=".9" />
      <path d="M128 230 C140 280 168 320 180 368" fill="none" stroke="#959EC9" strokeWidth="7" strokeLinecap="round" />
      <path d="M276 236 C262 286 236 324 226 368" fill="none" stroke="#959EC9" strokeWidth="7" strokeLinecap="round" />
      <g transform="translate(104 190) scale(-1 1)">
        <path d={KIDNEY_BEAN_PATH} fill={`url(#${uid}b)`} />
        <path d={KIDNEY_BEAN_PATH} fill={`url(#${uid}h)`} />
      </g>
      <g transform="translate(300 196)">
        <path d={KIDNEY_BEAN_PATH} fill={`url(#${uid}b)`} />
        <path d={KIDNEY_BEAN_PATH} fill={`url(#${uid}h)`} />
      </g>
      <path d="M124 176 C140 186 140 206 126 220" fill="none" stroke="#B9BFE0" strokeWidth="9" strokeLinecap="round" />
      <path d="M280 182 C264 192 264 212 278 226" fill="none" stroke="#B9BFE0" strokeWidth="9" strokeLinecap="round" />
      <path d="M78 104 C92 86 120 86 130 100 C116 104 96 106 78 104 Z" fill="#E7A35C" opacity=".85" />
      <path d="M326 110 C312 92 284 92 274 106 C288 110 308 112 326 110 Z" fill="#E7A35C" opacity=".85" />
    </OrganFrame>
  )
}

export const organFor = {
  heart: HeartIllustration,
  cardiovascular: HeartIllustration,
  brain: BrainIllustration,
  diabetes: PancreasIllustration,
  kidney: KidneysIllustration,
}
