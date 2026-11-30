import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { motion } from 'motion/react'
import { Activity, ArrowLeft, ArrowRight, Check, Eye, EyeOff, Moon, Sun } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import { BrandLogo, Button, Field, InlineError, MotionPage, Notice, ThemeToggleButton } from '../components/common'
import { AnatomicalHeartVisual, HeartbeatAtmosphere, useHeartbeatMotionState } from '../components/HeartbeatVisual'
import { BrainIllustration } from '../components/organs'

const HERO_EASE = [0.2, 0.8, 0.2, 1]

function PublicHeader() {
  const { user } = useAuth()
  const { theme, toggle } = useTheme()
  return (
    <header className="public-header">
      <div className="public-header-inner">
        <Link to="/" className="public-brand">
          <span className="brand-mark"><Activity size={20} aria-hidden="true" /></span>
          <span><strong>MDDS<span> 2.0</span></strong><small>Clinical intelligence</small></span>
        </Link>
        <nav className="public-actions" aria-label="Primary navigation">
          <button
            type="button"
            className="icon-button"
            onClick={toggle}
            aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
            title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
          >
            {theme === 'light' ? <Moon size={18} aria-hidden="true" /> : <Sun size={18} aria-hidden="true" />}
          </button>
          {user ? (
            <Link className="button button-primary button-small" to="/dashboard">
              Open workspace <ArrowRight size={16} aria-hidden="true" />
            </Link>
          ) : (
            <>
              <Link className="public-signin" to="/signin">Sign in</Link>
              <Link className="button button-primary button-small" to="/signup">
                Create account <ArrowRight size={16} aria-hidden="true" />
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  )
}

export function LandingPage() {
  const { user } = useAuth()
  const heroRef = useRef(null)
  const { pointerX, pointerY, reducedMotion } = useHeartbeatMotionState(heroRef)

  return (
    <div className="landing-page">
      <PublicHeader />
      <main className="landing-main" ref={heroRef}>
        <HeartbeatAtmosphere pointerX={pointerX} pointerY={pointerY} reducedMotion={reducedMotion} />
        <section className="hero-shell" aria-labelledby="landing-headline">
          <motion.div
            className="hero-copy"
            initial={reducedMotion ? false : { opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.48, ease: HERO_EASE }}
          >
            <h1 id="landing-headline" className="hero-display">
              Medical insight,<br />
              <span className="hero-display-accent">with context.</span>
            </h1>
            <p className="hero-lede">
              AI-assisted screening for heart, brain MRI, diabetes, and kidney health in one private workspace.
            </p>
            <div className="hero-cta">
              <Link className="button button-primary hero-btn" to={user ? '/dashboard' : '/signup'}>
                {user ? 'Open workspace' : 'Get started'} <ArrowRight size={17} aria-hidden="true" />
              </Link>
              <Link className="button button-secondary hero-btn" to={user ? '/assessments/heart' : '/signin'}>
                {user ? 'Start heart screening' : 'Sign in'}
              </Link>
            </div>
            <p className="hero-footnote">Educational research prototype · Not a clinical diagnosis.</p>
          </motion.div>

          <motion.div
            className="hero-visual-col"
            initial={reducedMotion ? false : { opacity: 0, scale: 0.97 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.56, ease: HERO_EASE, delay: 0.06 }}
          >
            <AnatomicalHeartVisual pointerX={pointerX} pointerY={pointerY} reducedMotion={reducedMotion} />
          </motion.div>
        </section>
      </main>
    </div>
  )
}

function PasswordInput({ visible, onToggleVisible, ...props }) {
  return (
    <div className="password-input-wrap">
      <input type={visible ? 'text' : 'password'} {...props} />
      <button
        type="button"
        className="password-toggle-btn"
        onClick={onToggleVisible}
        aria-label={visible ? 'Hide password' : 'Show password'}
        aria-pressed={visible}
      >
        {visible ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
      </button>
    </div>
  )
}

function AuthSplitFrame({ title, subtitle, children }) {
  return (
    <div className="auth-split">
      <a href="#auth-form" className="skip-link">
        Skip to form
      </a>
      <aside className="auth-art-panel" aria-label="MDDS workspace overview">
        <div className="auth-art-inner">
          <BrandLogo to="/" />
          <div className="auth-art-stage" aria-hidden="true">
            <div className="auth-art-glow" />
            <BrainIllustration className="auth-brain-svg" decorative />
          </div>
          <p className="auth-art-support">
            Screening models and a grounded assistant — in one private workspace.
          </p>
        </div>
      </aside>
      <main id="auth-form" className="auth-form-panel">
        <div className="auth-top-bar">
          <Link to="/" className="auth-back-link">
            <ArrowLeft size={16} aria-hidden="true" />
            <span>Back to MDDS</span>
          </Link>
          <ThemeToggleButton />
        </div>
        <MotionPage className="auth-form-container">
          <header className="auth-form-head">
            <h1>{title}</h1>
            <p>{subtitle}</p>
          </header>
          {children}
        </MotionPage>
      </main>
    </div>
  )
}

export function SignInPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [fieldErrors, setFieldErrors] = useState({})
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    const nextErrors = {}
    if (!identifier) nextErrors.identifier = 'Enter your email or username.'
    if (!password) nextErrors.password = 'Enter your password.'
    setFieldErrors(nextErrors)
    setError('')
    if (Object.keys(nextErrors).length) return

    setBusy(true)
    try {
      await login(identifier, password)
      navigate('/dashboard', { replace: true })
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthSplitFrame title="Welcome back" subtitle="Sign in to your MDDS workspace.">
      <form className="form-stack" onSubmit={submit} noValidate>
        <InlineError>{error}</InlineError>
        <Field label="Email or username" error={fieldErrors.identifier} required>
          <input
            type="text"
            autoComplete="username"
            value={identifier}
            onChange={(event) => {
              setIdentifier(event.target.value)
              if (fieldErrors.identifier) setFieldErrors((prev) => ({ ...prev, identifier: undefined }))
            }}
            required
            maxLength={254}
          />
        </Field>
        <Field label="Password" error={fieldErrors.password} required>
          <PasswordInput
            visible={showPassword}
            onToggleVisible={() => setShowPassword((prev) => !prev)}
            autoComplete="current-password"
            value={password}
            onChange={(event) => {
              setPassword(event.target.value)
              if (fieldErrors.password) setFieldErrors((prev) => ({ ...prev, password: undefined }))
            }}
            required
          />
        </Field>
        <Button className="button-full" type="submit" loading={busy}>
          {busy ? 'Signing in…' : 'Sign in'}
          {!busy && <ArrowRight size={17} aria-hidden="true" />}
        </Button>
      </form>
      <p className="auth-switch">
        New to MDDS? <Link to="/signup">Create an account</Link>
      </p>
    </AuthSplitFrame>
  )
}

export function SignUpPage() {
  const { register, login } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ username: '', email: '', password: '', confirm: '' })
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [fieldErrors, setFieldErrors] = useState({})
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  function change(field, value) {
    setForm((current) => ({ ...current, [field]: value }))
    if (fieldErrors[field]) setFieldErrors((prev) => ({ ...prev, [field]: undefined }))
  }

  const lengthOk = form.password.length >= 8

  async function submit(event) {
    event.preventDefault()
    const nextErrors = {}
    if (!form.username) nextErrors.username = 'Enter a username.'
    if (!form.email || !form.email.includes('@')) nextErrors.email = 'Enter a valid email address.'
    if (!lengthOk) nextErrors.password = 'Use at least 8 characters for your password.'
    if (form.password !== form.confirm) nextErrors.confirm = 'The passwords do not match.'
    setFieldErrors(nextErrors)
    setError('')
    if (Object.keys(nextErrors).length) return

    setBusy(true)
    try {
      await register({ username: form.username, email: form.email, password: form.password })
      await login(form.email, form.password)
      navigate('/onboarding', { replace: true })
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthSplitFrame
      title="Create your workspace"
      subtitle="No medical information is needed to create an account."
    >
      <form className="form-stack" onSubmit={submit} noValidate>
        <InlineError>{error}</InlineError>
        <Field label="Username" error={fieldErrors.username} required>
          <input
            type="text"
            autoComplete="username"
            value={form.username}
            onChange={(event) => change('username', event.target.value)}
            required
            maxLength={80}
          />
        </Field>
        <Field label="Email address" error={fieldErrors.email} required>
          <input
            type="email"
            autoComplete="email"
            value={form.email}
            onChange={(event) => change('email', event.target.value)}
            required
            maxLength={254}
          />
        </Field>
        <Field label="Password" error={fieldErrors.password} required>
          <PasswordInput
            visible={showPassword}
            onToggleVisible={() => setShowPassword((prev) => !prev)}
            autoComplete="new-password"
            value={form.password}
            onChange={(event) => change('password', event.target.value)}
            required
            minLength={8}
          />
        </Field>
        <p className={`pw-check ${lengthOk ? 'is-ok' : ''}`}>
          <span aria-hidden="true">{lengthOk ? '✓' : '○'}</span> At least 8 characters
        </p>
        <Field label="Confirm password" error={fieldErrors.confirm} required>
          <PasswordInput
            visible={showConfirm}
            onToggleVisible={() => setShowConfirm((prev) => !prev)}
            autoComplete="new-password"
            value={form.confirm}
            onChange={(event) => change('confirm', event.target.value)}
            required
          />
        </Field>
        <Button className="button-full" type="submit" loading={busy}>
          {busy ? 'Creating account…' : 'Create account'}
          {!busy && <ArrowRight size={17} aria-hidden="true" />}
        </Button>
      </form>
      <p className="auth-switch">
        Already have an account? <Link to="/signin">Sign in</Link>
      </p>
    </AuthSplitFrame>
  )
}

export function OnboardingPage() {
  const navigate = useNavigate()
  const { completeOnboarding } = useAuth()

  function continueTo(path) {
    completeOnboarding()
    navigate(path)
  }

  return (
    <div className="onboarding-shell">
      <header className="onboarding-top">
        <BrandLogo to="/dashboard" label="MDDS 2.0 dashboard" />
        <ThemeToggleButton />
      </header>
      <main className="onboarding-main">
        <MotionPage className="onboarding-card">
          <div className="eyebrow">OPTIONAL</div>
          <h1>Add a profile, if you like</h1>
          <p className="onboarding-lede">
            No health profile is needed to start. Optional details you save stay in your account and are shared with the assistant only when you opt in.
          </p>
          <ul className="onboarding-points">
            <li>
              <Check size={17} aria-hidden="true" />
              <span>Run any screening pathway without a profile</span>
            </li>
            <li>
              <Check size={17} aria-hidden="true" />
              <span>Assistant context sharing starts turned off</span>
            </li>
          </ul>
          <Notice>
            MDDS provides educational screening outputs only — not a medical diagnosis.
          </Notice>
          <div className="onboarding-actions">
            <Button type="button" variant="primary" onClick={() => continueTo('/profile?tab=medical')}>
              Set up my profile <ArrowRight size={17} aria-hidden="true" />
            </Button>
            <Button type="button" variant="secondary" onClick={() => continueTo('/dashboard')}>
              Go to dashboard
            </Button>
          </div>
          <p className="onboarding-caption">You can update your profile and privacy choices anytime.</p>
        </MotionPage>
      </main>
    </div>
  )
}
