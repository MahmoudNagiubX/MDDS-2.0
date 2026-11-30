import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { motion } from 'motion/react'
import { Activity, ArrowRight, Brain, Check, ChevronRight, HeartPulse, Moon, ShieldCheck, Sun } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import { Button, Field, InlineError, Notice } from '../components/common'
import { AnatomicalHeartVisual, HeartbeatAtmosphere, useHeartbeatMotionState } from '../components/HeartbeatVisual'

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

function AuthFrame({ children, title, subtitle, note }) {
  return <div className="auth-page"><PublicHeader /><main className="auth-layout"><div className="auth-side"><div className="auth-side-art"><div className="auth-side-orbit" /><div className="auth-side-icon"><Brain size={44} strokeWidth={1.25} /></div><span className="auth-side-node node-left"><HeartPulse size={17} /></span><span className="auth-side-node node-right"><Activity size={17} /></span></div><div className="eyebrow">MDDS 2.0 WORKSPACE</div><h1>Clarity for<br /><em>the next step.</em></h1><p>Research screening tools and your health information, brought together in one private workspace.</p><div className="auth-assurance"><ShieldCheck size={17} /><span>Your data stays in your authenticated workspace.</span></div></div><div className="auth-form-wrap"><div className="auth-form-head"><div className="eyebrow">{note}</div><h2>{title}</h2><p>{subtitle}</p></div>{children}</div></main><footer className="auth-footer">MDDS 2.0 is an academic research prototype and does not replace professional care.</footer></div>
}

export function SignInPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event.preventDefault(); setError(''); setBusy(true)
    try { await login(identifier, password); navigate('/dashboard', { replace: true }) }
    catch (failure) { setError(failure.message) }
    finally { setBusy(false) }
  }
  return <AuthFrame note="WELCOME BACK" title="Sign in" subtitle="Use your MDDS account to open your private workspace."><form className="form-stack" onSubmit={submit}>
    <InlineError>{error}</InlineError><Field label="Email or username" required><input autoComplete="username" value={identifier} onChange={(event) => setIdentifier(event.target.value)} required maxLength={254} /></Field><Field label="Password" required><input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required /></Field><Button className="button-full" type="submit" loading={busy}>Sign in <ArrowRight size={17} /></Button><p className="auth-switch">New to MDDS? <Link to="/signup">Create an account</Link></p><p className="fine-print">By continuing, you acknowledge that MDDS provides educational screening information and is not a clinical diagnosis.</p>
  </form></AuthFrame>
}

export function SignUpPage() {
  const { register, login } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ username: '', email: '', password: '', confirm: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  function change(field, value) { setForm((current) => ({ ...current, [field]: value })) }
  async function submit(event) {
    event.preventDefault(); setError('')
    if (form.password !== form.confirm) { setError('The passwords do not match.'); return }
    if (form.password.length < 8) { setError('Use at least 8 characters for your password.'); return }
    setBusy(true)
    try { await register({ username: form.username, email: form.email, password: form.password }); await login(form.email, form.password); navigate('/onboarding', { replace: true }) }
    catch (failure) { setError(failure.message) }
    finally { setBusy(false) }
  }
  return <AuthFrame note="CREATE YOUR WORKSPACE" title="Start with the essentials." subtitle="Create an account. Optional health details can be added later."><form className="form-stack" onSubmit={submit}>
    <InlineError>{error}</InlineError><Field label="Username" required><input autoComplete="username" value={form.username} onChange={(event) => change('username', event.target.value)} required maxLength={80} /></Field><Field label="Email address" required><input type="email" autoComplete="email" value={form.email} onChange={(event) => change('email', event.target.value)} required maxLength={254} /></Field><Field label="Password" hint="At least 8 characters." required><input type="password" autoComplete="new-password" value={form.password} onChange={(event) => change('password', event.target.value)} required minLength={8} /></Field><Field label="Confirm password" required><input type="password" autoComplete="new-password" value={form.confirm} onChange={(event) => change('confirm', event.target.value)} required /></Field><Button className="button-full" type="submit" loading={busy}>Create account <ArrowRight size={17} /></Button><p className="auth-switch">Already registered? <Link to="/signin">Sign in</Link></p><p className="fine-print">Your password is handled by the MDDS backend and is never stored in this browser.</p>
  </form></AuthFrame>
}

export function OnboardingPage() {
  const navigate = useNavigate()
  const { completeOnboarding } = useAuth()
  function continueTo(path) {
    completeOnboarding()
    navigate(path)
  }
  return <main className="onboarding-page"><div className="onboarding-logo"><span className="brand-mark"><Activity size={20} /></span> MDDS <span>2.0</span></div><div className="onboarding-progress"><i /><i /><i /></div><div className="onboarding-panel"><div className="onboarding-icon"><ShieldCheck size={27} /></div><div className="eyebrow">YOUR WORKSPACE, YOUR CHOICE</div><h1>Start with what<br />feels comfortable.</h1><p>You can use screenings without completing a profile. Optional details can help keep your workspace organized and may be shared with the assistant only when you choose.</p><div className="onboarding-points"><div><Check size={16} /> Skip optional health details for now</div><div><Check size={16} /> Review each assessment before you submit</div><div><Check size={16} /> Context sharing starts turned off</div></div><Notice>MDDS provides educational screening information. It is not a medical diagnosis or a replacement for professional care.</Notice><div className="onboarding-actions"><button className="text-button" onClick={() => continueTo('/profile')}>Set up my profile <ChevronRight size={16} /></button><Button onClick={() => continueTo('/dashboard')}>Go to dashboard <ArrowRight size={16} /></Button></div></div><p className="onboarding-caption">You can update your profile and privacy settings any time.</p></main>
}
