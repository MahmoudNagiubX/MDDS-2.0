import { cloneElement, useEffect, useId, useRef } from 'react'
import { Link } from 'react-router'
import { motion } from 'motion/react'
import { AlertCircle, Check, Info, LoaderCircle, Moon, Sun, X } from 'lucide-react'
import { useTheme } from '../context/ThemeContext'
import { usePrefersReducedMotion } from './HeartbeatVisual'

const PAGE_EASE = [0.2, 0.8, 0.2, 1]

export function BrandLogo({ to = '/', compact = false, className = '', label = 'MDDS 2.0 home' }) {
  return (
    <Link to={to} className={`brand-logo ${className}`.trim()} aria-label={label}>
      <span className="brand-logo-mark" aria-hidden="true">
        <svg viewBox="0 0 32 32" width="34" height="34">
          <rect width="32" height="32" rx="9" fill="currentColor" />
          <path
            d="M5 17h5l2.5-6 4 11 3-8 1.5 3H27"
            fill="none"
            stroke="#EF233C"
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </span>
      {!compact && (
        <span className="brand-logo-word">
          MDDS<span className="brand-logo-ver">2.0</span>
        </span>
      )}
    </Link>
  )
}

export function ThemeToggleButton({ className = '' }) {
  const { theme, toggle } = useTheme()
  const label = `Switch to ${theme === 'light' ? 'dark' : 'light'} theme`
  return (
    <button
      type="button"
      className={`theme-pill-toggle ${className}`.trim()}
      onClick={toggle}
      aria-label={label}
      title={label}
    >
      <span className={`theme-pill-opt ${theme === 'light' ? 'is-active' : ''}`} aria-hidden="true">
        <Sun size={15} />
      </span>
      <span className={`theme-pill-opt ${theme === 'dark' ? 'is-active' : ''}`} aria-hidden="true">
        <Moon size={15} />
      </span>
    </button>
  )
}

export function Button({ children, variant = 'primary', className = '', loading = false, ...props }) {
  return (
    <button
      className={`button button-${variant} ${className}`.trim()}
      disabled={loading || props.disabled}
      aria-busy={loading || undefined}
      {...props}
    >
      {loading && <LoaderCircle size={17} className="spin" aria-hidden="true" />}
      {children}
    </button>
  )
}

export function IconButton({ label, children, className = '', ref, ...props }) {
  return (
    <button
      ref={ref}
      type="button"
      className={`icon-button ${className}`.trim()}
      aria-label={label}
      title={label}
      {...props}
    >
      {children}
    </button>
  )
}

export function Card({ children, className = '', ...props }) {
  return <section className={`card ${className}`.trim()} {...props}>{children}</section>
}

export function PageHeading({ eyebrow, title, description, action }) {
  return (
    <header className="page-heading">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action && <div className="page-heading-action">{action}</div>}
    </header>
  )
}

export function InlineError({ children }) {
  if (!children) return null
  return (
    <div role="alert" className="inline-error">
      <AlertCircle size={17} aria-hidden="true" /> <span>{children}</span>
    </div>
  )
}

export function Notice({ children, tone = 'info' }) {
  const Icon = tone === 'success' ? Check : tone === 'warning' || tone === 'danger' ? AlertCircle : Info
  return (
    <div className={`notice notice-${tone}`}>
      <span className="notice-mark" aria-hidden="true">
        <Icon size={16} />
      </span>
      <div>{children}</div>
    </div>
  )
}

export function LoadingState({ label = 'Loading your workspace…' }) {
  return (
    <div className="loading-state" role="status">
      <LoaderCircle size={22} className="spin" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}

export function EmptyState({ icon, title, children, action }) {
  return (
    <div className="empty-state">
      <div className="empty-icon" aria-hidden="true">{icon}</div>
      <h3>{title}</h3>
      <p>{children}</p>
      {action}
    </div>
  )
}

export function Field({
  label,
  hint,
  error,
  children,
  required = false,
  optional = false,
  unit = '',
  group = false,
}) {
  const generatedId = useId()
  const controlId = children?.props?.id || generatedId
  const labelId = `${controlId}-label`
  const hintId = hint ? `${controlId}-hint` : null
  const errorId = error ? `${controlId}-error` : null
  const describedBy = [children?.props?.['aria-describedby'], hintId, errorId].filter(Boolean).join(' ') || undefined
  const labelText = typeof label === 'string' ? label : ''
  const unitInLabel = unit && labelText.toLowerCase().includes(unit.toLowerCase())
  const control = group
    ? cloneElement(children, {
        id: controlId,
        'aria-labelledby': children.props['aria-labelledby'] || labelId,
        'aria-describedby': describedBy,
        'aria-invalid': error ? true : children.props['aria-invalid'],
      })
    : cloneElement(children, {
        id: controlId,
        required: required || children.props.required,
        'aria-describedby': describedBy,
        'aria-invalid': error ? true : children.props['aria-invalid'],
      })
  const unitPad = unit ? `${Math.max(4, unit.length + 2)}ch` : undefined
  return (
    <div className={`field ${error ? 'field-invalid' : ''}`}>
      {group ? (
        <span id={labelId} className="field-label">
          <span className="field-label-text">
            {label}
            {required && <span className="required-mark" aria-hidden="true"> *</span>}
          </span>
          {!required && optional && <span className="optional-mark">Optional</span>}
        </span>
      ) : (
        <label htmlFor={controlId}>
          <span className="field-label-text">
            {label}
            {unit && !unitInLabel && <span className="sr-only"> ({unit})</span>}
            {required && <span className="required-mark" aria-hidden="true"> *</span>}
          </span>
          {!required && optional && <span className="optional-mark">Optional</span>}
        </label>
      )}
      {unit && !group ? (
        <div className="field-control-wrap" style={{ '--unit-pad': unitPad }}>
          {control}
          <span className="field-unit" aria-hidden="true">{unit}</span>
        </div>
      ) : (
        control
      )}
      {hint && <small id={hintId} className="field-hint">{hint}</small>}
      {error && <small id={errorId} className="field-error" role="alert">{error}</small>}
    </div>
  )
}

export function MotionPage({ children, className = '' }) {
  const reducedMotion = usePrefersReducedMotion()
  return (
    <motion.div
      className={`motion-page ${className}`.trim()}
      initial={reducedMotion ? false : { opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={reducedMotion ? { duration: 0 } : { duration: 0.22, ease: PAGE_EASE }}
    >
      {children}
    </motion.div>
  )
}

export function StatusBadge({ children, tone = 'neutral', className = '', ...props }) {
  return <span className={`status-badge status-${tone} ${className}`.trim()} {...props}>{children}</span>
}

export function ModelScoreNote({ score }) {
  if (typeof score !== 'number' || !Number.isFinite(score) || score < 0 || score > 1) {
    return null
  }
  return (
    <div className="result-model-score">
      <div className="result-model-score-row">
        <span className="result-model-score-label">Model score</span>
        <strong className="result-model-score-value tnum">{score.toFixed(3)}</strong>
      </div>
      <p className="result-model-score-note">
        Model output on a 0–1 scale — not a clinical probability or diagnosis.
      </p>
    </div>
  )
}

export function Tabs({ tabs, value, onChange, label, idPrefix = 'tabs', className = '' }) {
  const refs = useRef([])
  function handleKeyDown(event, index) {
    const enabled = tabs.map((tab, idx) => (!tab.disabled ? idx : -1)).filter((idx) => idx >= 0)
    if (!enabled.length) return
    const pos = enabled.indexOf(index)
    let next = null
    if (event.key === 'ArrowRight') next = enabled[(pos + 1) % enabled.length]
    else if (event.key === 'ArrowLeft') next = enabled[(pos - 1 + enabled.length) % enabled.length]
    else if (event.key === 'Home') next = enabled[0]
    else if (event.key === 'End') next = enabled[enabled.length - 1]
    if (next != null) {
      event.preventDefault()
      refs.current[next]?.focus()
      onChange(tabs[next].value)
    }
  }
  return (
    <div className={`ui-tabs ${className}`.trim()} role="tablist" aria-label={label}>
      {tabs.map((tab, index) => {
        const active = tab.value === value
        return (
          <button
            key={tab.value}
            ref={(el) => {
              refs.current[index] = el
            }}
            id={`${idPrefix}-tab-${tab.value}`}
            type="button"
            role="tab"
            aria-selected={active}
            aria-controls={`${idPrefix}-panel-${tab.value}`}
            tabIndex={active ? 0 : -1}
            disabled={tab.disabled}
            className={`ui-tab ${active ? 'is-active' : ''}`}
            onClick={() => onChange(tab.value)}
            onKeyDown={(event) => handleKeyDown(event, index)}
          >
            {tab.icon && <tab.icon size={16} aria-hidden="true" />}
            <span>{tab.label}</span>
          </button>
        )
      })}
    </div>
  )
}

export function Dialog({ open, onClose, title, children, actions, className = '' }) {
  const dialogRef = useRef(null)
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose
  const titleId = useId()
  const reducedMotion = usePrefersReducedMotion()

  useEffect(() => {
    if (!open) return undefined
    const previousFocus = document.activeElement
    const timer = window.requestAnimationFrame(() => {
      const container = dialogRef.current
      if (!container) return
      const firstFocusable = container.querySelector(
        'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
      )
      firstFocusable?.focus?.()
    })

    function onKeyDown(event) {
      if (event.key === 'Escape') {
        event.preventDefault()
        onCloseRef.current?.()
        return
      }
      if (event.key === 'Tab' && dialogRef.current) {
        const focusable = Array.from(
          dialogRef.current.querySelectorAll(
            'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
          ),
        )
        if (!focusable.length) return
        const first = focusable[0]
        const last = focusable[focusable.length - 1]
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault()
          last.focus()
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault()
          first.focus()
        }
      }
    }

    document.addEventListener('keydown', onKeyDown)
    return () => {
      window.cancelAnimationFrame(timer)
      document.removeEventListener('keydown', onKeyDown)
      if (previousFocus && previousFocus.isConnected && typeof previousFocus.focus === 'function') {
        window.requestAnimationFrame(() => previousFocus.focus())
      }
    }
  }, [open])

  if (!open) return null

  return (
    <div
      className="ui-dialog-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <motion.div
        ref={dialogRef}
        className={`ui-dialog ${className}`.trim()}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        initial={reducedMotion ? false : { opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={reducedMotion ? { duration: 0 } : { duration: 0.18, ease: PAGE_EASE }}
      >
        <div className="ui-dialog-head">
          <h2 id={titleId}>{title}</h2>
          <IconButton label="Close dialog" onClick={onClose}>
            <X size={18} aria-hidden="true" />
          </IconButton>
        </div>
        <div className="ui-dialog-body">{children}</div>
        {actions && <div className="ui-dialog-actions">{actions}</div>}
      </motion.div>
    </div>
  )
}
