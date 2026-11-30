import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Activity, ArrowRight, Brain, ClipboardList, HeartPulse, Plus, ShieldCheck, Stethoscope } from 'lucide-react'
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import { api, ApiError } from '../api/client'
import { Card, EmptyState, InlineError, LoadingState, MotionPage, PageHeading, StatusBadge } from '../components/common'

const moduleInfo = {
  cardiovascular: { label: 'Heart screening', icon: HeartPulse, path: '/assessments/heart' },
  diabetes: { label: 'Diabetes & prediabetes', icon: Activity, path: '/assessments/diabetes' },
  kidney: { label: 'Kidney screening', icon: Stethoscope, path: '/assessments/kidney' },
  brain: { label: 'Brain MRI analysis', icon: Brain, path: '/assessments/brain' },
}
const chartColors = ['#ef233c', '#636780', '#a6a9b7', '#d9d9de']

function friendlyResult(item) {
  const classification = item.result?.classification
  const predicted = item.result?.predicted_class
  if (classification === 'screen_positive') return 'Screening signal detected'
  if (classification === 'screen_negative') return 'No screening signal detected'
  if (predicted === 'no_tumor') return 'No tumor pattern predicted'
  if (predicted) return `${predicted.replace('_', ' ')} pattern predicted`
  return 'Assessment saved'
}

export default function DashboardPage() {
  const [dashboard, setDashboard] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(true)
  useEffect(() => {
    let active = true
    api.get('/patient/dashboard').then((result) => { if (active) setDashboard(result.dashboard) }).catch((failure) => { if (active) setError(failure.message) }).finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [])

  if (busy) return <LoadingState label="Loading your patient workspace…" />
  if (error) return <MotionPage><InlineError>{error}</InlineError><button className="button button-secondary" onClick={() => window.location.reload()}>Try again</button></MotionPage>
  if (!dashboard) return null
  const counts = dashboard.counts_by_module || {}
  const profile = dashboard.profile || {}
  const recent = dashboard.recent_assessments || []
  const assessmentCount = dashboard.assessment_count || 0
  const chartData = Object.entries(moduleInfo).map(([key, info]) => ({ name: info.label, value: counts[key] || 0 })).filter((item) => item.value > 0)

  return <MotionPage>
    <PageHeading eyebrow="YOUR HEALTH WORKSPACE" title="A clearer view of your health." description="Review saved screening assessments, explore available tools, and keep your profile current." action={<Link className="button button-primary" to="/assessments/heart"><Plus size={17} /> New assessment</Link>} />
    <div className="welcome-row"><div><span className="eyebrow">PERSONAL WORKSPACE</span><h2>Welcome back{profile.sex ? '' : ''}.</h2><p>Your information is private to your account. No health profile details are required to use a screening module.</p></div><div className="welcome-mark"><Activity size={25} /></div></div>
    <section className="metric-grid" aria-label="Workspace summary">
      <Card className="metric-card"><div className="metric-label">Saved assessments</div><div className="metric-value">{assessmentCount}</div><span className="metric-note">Across all screening modules</span><div className="metric-symbol"><ClipboardList size={18} /></div></Card>
      <Card className="metric-card"><div className="metric-label">Profile completion</div><div className="metric-value">{Math.round((dashboard.profile_completion || 0) * 100)}<span>%</span></div><Link className="metric-note metric-link" to="/profile">Review your profile <ArrowRight size={13} /></Link><div className="metric-symbol"><ShieldCheck size={18} /></div></Card>
      <Card className="metric-card"><div className="metric-label">Modules used</div><div className="metric-value">{Object.values(counts).filter((count) => count > 0).length}<span> / 4</span></div><span className="metric-note">Research screening pathways</span><div className="metric-symbol"><Activity size={18} /></div></Card>
    </section>
    <div className="dashboard-main-grid">
      <Card className="panel-card recent-panel"><div className="panel-heading"><div><div className="eyebrow">YOUR RECENT ACTIVITY</div><h2>Recent assessments</h2></div><Link className="quiet-link" to="/history">View all <ArrowRight size={15} /></Link></div>
        {recent.length === 0 ? <EmptyState icon={<ClipboardList size={24} />} title="Your history starts here">When you complete a screening, its result and model version will appear here.</EmptyState> : <div className="recent-list">{recent.map((item) => {
          const info = moduleInfo[item.module] || moduleInfo.cardiovascular
          const Icon = info.icon
          return <Link key={item.id} to={item.module === 'brain' ? `/assessments/brain/${item.id}/viewer` : `/results/${item.id}`} className="recent-row"><span className="recent-icon"><Icon size={18} /></span><span className="recent-copy"><strong>{info.label}</strong><small>{new Date(item.created_at).toLocaleString()}</small></span><span className="recent-result">{friendlyResult(item)}</span><ArrowRight size={16} className="recent-arrow" /></Link>
        })}</div>}
      </Card>
      <Card className="panel-card usage-panel"><div className="eyebrow">YOUR WORKSPACE</div><h2>Assessments by module</h2>{chartData.length ? <div className="module-chart-wrap"><div className="module-donut"><ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={chartData} dataKey="value" innerRadius={56} outerRadius={77} paddingAngle={3} stroke="none">{chartData.map((item, index) => <Cell key={item.name} fill={chartColors[index % chartColors.length]} />)}</Pie><Tooltip formatter={(value) => [`${value} assessment${value === 1 ? '' : 's'}`, 'Saved']} /></PieChart></ResponsiveContainer><span className="donut-total"><strong>{assessmentCount}</strong><small>total</small></span></div><div className="chart-legend">{chartData.map((item, index) => <div key={item.name}><i style={{ background: chartColors[index % chartColors.length] }} /><span>{item.name}</span><strong>{item.value}</strong></div>)}</div></div> : <EmptyState icon={<Activity size={22} />} title="No chart data yet">The summary chart will use your saved assessment counts.</EmptyState>}</Card>
    </div>
    <section className="quick-section"><div className="panel-heading"><div><div className="eyebrow">AVAILABLE PATHWAYS</div><h2>Choose a screening module</h2></div></div><div className="quick-grid">{Object.entries(moduleInfo).map(([key, info]) => { const Icon = info.icon; return <Link to={info.path} key={key} className="quick-card"><span className="quick-icon"><Icon size={19} /></span><span><strong>{info.label}</strong><small>{counts[key] || 0} saved</small></span><ArrowRight size={16} /></Link> })}</div></section>
    {dashboard.latest_measurements && Object.keys(dashboard.latest_measurements).length > 1 && <Card className="measurements-card"><div className="eyebrow">LATEST SAVED MEASUREMENTS</div><h2>From your recent cardiovascular assessment</h2><div className="measurement-items">{Object.entries(dashboard.latest_measurements).filter(([key]) => key !== 'recorded_at').map(([key, value]) => <div key={key}><span>{key.replaceAll('_', ' ')}</span><strong>{String(value)}</strong></div>)}</div><small>Recorded {new Date(dashboard.latest_measurements.recorded_at).toLocaleString()}</small></Card>}
    <p className="dashboard-disclaimer">Model results are educational screening outputs, not diagnoses. A result does not replace professional medical advice.</p>
  </MotionPage>
}
