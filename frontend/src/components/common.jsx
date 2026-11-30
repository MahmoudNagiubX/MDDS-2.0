import { cloneElement, useId } from 'react'
import { motion } from 'motion/react'
import { AlertCircle, Check, LoaderCircle } from 'lucide-react'

export function Button({ children, variant = 'primary', className = '', loading = false, ...props }) {
  return <button className={`button button-${variant} ${className}`} disabled={loading || props.disabled} {...props}>
    {loading && <LoaderCircle size={17} className="spin" aria-hidden="true" />}{children}
  </button>
}

export function IconButton({ label, children, className = '', ...props }) {
  return <button type="button" className={`icon-button ${className}`} aria-label={label} title={label} {...props}>{children}</button>
}

export function Card({ children, className = '', ...props }) {
  return <section className={`card ${className}`} {...props}>{children}</section>
}

export function PageHeading({ eyebrow, title, description, action }) {
  return <header className="page-heading">
    <div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1>{description && <p>{description}</p>}</div>
    {action && <div className="page-heading-action">{action}</div>}
  </header>
}

export function InlineError({ children }) {
  if (!children) return null
  return <div role="alert" className="inline-error"><AlertCircle size={17} /> <span>{children}</span></div>
}

export function Notice({ children, tone = 'info' }) {
  return <div className={`notice notice-${tone}`}><span className="notice-mark" aria-hidden="true">{tone === 'success' ? <Check size={16} /> : <AlertCircle size={16} />}</span><div>{children}</div></div>
}

export function LoadingState({ label = 'Loading your workspace…' }) {
  return <div className="loading-state" role="status"><LoaderCircle size={22} className="spin" /><span>{label}</span></div>
}

export function EmptyState({ icon, title, children, action }) {
  return <div className="empty-state"><div className="empty-icon">{icon}</div><h3>{title}</h3><p>{children}</p>{action}</div>
}

export function Field({ label, hint, error, children, required = false }) {
  const generatedId = useId()
  const control = cloneElement(children, { id: children.props.id || generatedId, required: required || children.props.required })
  return <div className={`field ${error ? 'field-invalid' : ''}`}>
    <label htmlFor={control.props.id}>{label}{required && <span className="required-mark" aria-hidden="true"> *</span>}</label>
    {control}
    {hint && <small className="field-hint">{hint}</small>}
    {error && <small className="field-error" role="alert">{error}</small>}
  </div>
}

export function MotionPage({ children, className = '' }) {
  return <motion.div className={className} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.22, ease: 'easeOut' }}>{children}</motion.div>
}

export function StatusBadge({ children, tone = 'neutral' }) {
  return <span className={`status-badge status-${tone}`}>{children}</span>
}
