import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { Activity, ArrowDownRight, ArrowRight, Brain, Check, ChevronRight, HeartPulse, LockKeyhole, Moon, ShieldCheck, Sparkles, Sun, Stethoscope } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import { Button, Card, Field, InlineError, Notice } from '../components/common'

const modules = [
  { icon: HeartPulse, name: 'Cardiovascular', detail: 'A structured screening using recorded measurements and health indicators.', tint: 'red' },
  { icon: Activity, name: 'Diabetes & prediabetes', detail: 'A survey-based screening result, not a confirmed diagnosis.', tint: 'rose' },
  { icon: Stethoscope, name: 'Kidney health', detail: 'An educational screening using available laboratory indicators.', tint: 'slate' },
  { icon: Brain, name: 'Brain MRI', detail: 'Research classification with optional visual explanations for supported images.', tint: 'indigo' },
]

function PublicHeader() {
  const { theme, toggle } = useTheme()
  return <header className="public-header"><Link to="/" className="public-brand"><span className="brand-mark"><Activity size={20} /></span><span><strong>MDDS<span> 2.0</span></strong><small>Clinical intelligence</small></span></Link><nav><a href="#platform">Platform</a><a href="#modules">Screening modules</a><a href="#safety">Safety</a></nav><div className="public-actions"><button className="icon-button" onClick={toggle} aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}>{theme === 'light' ? <Moon size={18} /> : <Sun size={18} />}</button><Link className="public-signin" to="/signin">Sign in</Link><Link className="button button-primary button-small" to="/signup">Create account <ArrowRight size={16} /></Link></div></header>
}

export function LandingPage() {
  return <div className="landing-page"><PublicHeader /><main>
    <section className="hero-section">
      <div className="hero-copy"><div className="hero-overline"><span className="live-dot" /> A research screening workspace</div><h1>Medical insight,<br /><em>with context.</em></h1><p className="hero-lede">Explore educational screening tools for selected health conditions, understand how model outputs are formed, and keep your results in one private workspace.</p><div className="hero-cta"><Link className="button button-primary" to="/signup">Get started <ArrowRight size={17} /></Link><a className="text-link" href="#platform">Explore the platform <ChevronRight size={16} /></a></div><div className="hero-proof"><div className="proof-avatars"><span><HeartPulse size={15} /></span><span><Brain size={15} /></span><span><Activity size={15} /></span></div><span>Four research screening pathways</span></div></div>
      <div className="hero-visual" aria-label="Abstract medical analysis illustration"><div className="visual-orbit orbit-one" /><div className="visual-orbit orbit-two" /><div className="visual-core"><div className="core-ring"><Brain size={66} strokeWidth={1.2} /></div><span className="core-cross cross-a" /><span className="core-cross cross-b" /><span className="core-dot dot-a" /><span className="core-dot dot-b" /></div><div className="visual-card visual-card-top"><span className="visual-card-icon"><Activity size={16} /></span><span><small>Model output</small><strong>Screening score</strong></span><span className="visual-line" /></div><div className="visual-card visual-card-bottom"><span className="mini-bars"><i /><i /><i /><i /><i /></span><span><small>Explainable AI</small><strong>Feature contribution</strong></span><ArrowDownRight size={16} /></div><div className="visual-label label-top">01 — Analyze</div><div className="visual-label label-bottom">02 — Understand</div></div>
    </section>
    <section className="trust-strip"><div><ShieldCheck size={19} /><span>Private, session-based workspace</span></div><i /><div><Sparkles size={18} /><span>Explainable model outputs</span></div><i /><div><LockKeyhole size={18} /><span>You control assistant context</span></div></section>
    <section id="modules" className="section-block modules-section"><div className="section-heading"><div><div className="eyebrow">SCREENING PATHWAYS</div><h2>One workspace.<br /><em>Four focused modules.</em></h2></div><p>Each pathway uses its own trained model and input requirements. Results are presented with their dataset limitations.</p></div><div className="module-grid">{modules.map(({ icon: Icon, name, detail, tint }, index) => <Card key={name} className={`module-card module-${tint}`}><div className="module-card-top"><div className="module-icon"><Icon size={21} /></div><span>0{index + 1}</span></div><h3>{name}</h3><p>{detail}</p><Link to="/signup" aria-label={`Start ${name}`}><ArrowRight size={17} /></Link></Card>)}</div></section>
    <section id="platform" className="section-block platform-section"><div className="platform-art"><div className="platform-orb"><Activity size={30} /></div><div className="platform-data data-one"><span className="data-kicker">INPUT</span><div><b /><b /><b /><b /></div></div><div className="platform-data data-two"><span className="data-kicker">EXPLANATION</span><div className="data-bars"><b /><b /><b /></div></div><div className="platform-connector" /></div><div className="platform-copy"><div className="eyebrow">DESIGNED FOR TRANSPARENCY</div><h2>Results deserve<br />more than a number.</h2><p>See which input features moved a model score up or down. Explore Grad-CAM and segmentation views for supported brain MRI images, with clear explanations of what each visualization can and cannot show.</p><ul className="check-list"><li><Check size={16} /> Local feature contributions for tabular screenings</li><li><Check size={16} /> MRI overlays tied to one saved assessment</li><li><Check size={16} /> Model version and limitations alongside results</li></ul></div></section>
    <section className="assistant-banner"><div className="assistant-banner-icon"><Sparkles size={24} /></div><div><div className="eyebrow">MEDICAL INFORMATION ASSISTANT</div><h2>Curious about a result?</h2><p>Ask for explanations and evidence-backed general information. Context sharing is optional and requires your consent.</p></div><Link className="button button-outline" to="/signup">Explore workspace <ArrowRight size={16} /></Link></section>
    <section id="safety" className="safety-section"><div className="safety-mark"><ShieldCheck size={21} /></div><div><strong>Research screening, not clinical diagnosis.</strong><p>MDDS is an academic research prototype. Model scores are not calibrated clinical probabilities, and a negative result cannot rule out disease. Discuss health concerns with a qualified healthcare professional.</p></div><span>Model limitations are shown with every result.</span></section>
    </main><footer className="public-footer"><Link to="/" className="public-brand"><span className="brand-mark"><Activity size={18} /></span><span><strong>MDDS 2.0</strong><small>Clinical intelligence</small></span></Link><span>Academic research prototype · For educational screening only</span><div><a href="#modules">Modules</a><Link to="/signin">Sign in</Link></div></footer></div>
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
