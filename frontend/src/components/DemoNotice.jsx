import { useState } from 'react'
import { AlertCircle } from 'lucide-react'

// Enabled only for public demo builds: VITE_PUBLIC_DEMO=true npm run build
export function DemoNotice({ enabled = import.meta.env.VITE_PUBLIC_DEMO === 'true' }) {
  const [open, setOpen] = useState(true)
  if (!enabled || !open) return null
  return (
    <aside className="demo-notice" role="note" aria-label="Public demo notice">
      <AlertCircle size={18} aria-hidden="true" />
      <p>
        <strong>Public demo.</strong> Use made-up details only, never real health information. Accounts and results are
        erased whenever the server restarts. Results are educational, not medical advice. MRI analysis is off in this demo.
      </p>
      <button type="button" onClick={() => setOpen(false)}>Hide notice</button>
    </aside>
  )
}
