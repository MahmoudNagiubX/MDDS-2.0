import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Activity, ArrowLeft, ArrowRight, Brain, CalendarDays, ChevronLeft, ChevronRight, Download, HeartPulse, MoreHorizontal, Search, Stethoscope, Trash2 } from 'lucide-react'
import { api, saveBlob } from '../api/client'
import { Button, Card, EmptyState, InlineError, LoadingState, MotionPage, PageHeading, StatusBadge } from '../components/common'

const modules = [
  ['all', 'All modules'], ['cardiovascular', 'Cardiovascular'], ['diabetes', 'Diabetes & prediabetes'], ['kidney', 'Kidney'], ['brain', 'Brain MRI'],
]
const icons = { cardiovascular: HeartPulse, diabetes: Activity, kidney: Stethoscope, brain: Brain }
const labels = { cardiovascular: 'Cardiovascular screening', diabetes: 'Diabetes & prediabetes', kidney: 'Kidney screening', brain: 'Brain MRI analysis' }

function summaryFor(item) {
  if (item.result?.classification === 'screen_positive') return 'Screening signal detected'
  if (item.result?.classification === 'screen_negative') return 'No screening signal detected'
  if (item.result?.predicted_class) return `${item.result.predicted_class.replace('_', ' ')} pattern predicted`
  return 'Assessment saved'
}

export default function HistoryPage() {
  const [module, setModule] = useState('all')
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [actionError, setActionError] = useState('')
  const [pending, setPending] = useState('')
  async function load() {
    setBusy(true); setError('')
    try {
      const query = new URLSearchParams({ page: String(page), per_page: '10' })
      if (module !== 'all') query.set('module', module)
      const response = await api.get(`/assessments?${query.toString()}`)
      setData(response.assessments)
    } catch (failure) { setError(failure.message) }
    finally { setBusy(false) }
  }
  useEffect(() => { load() }, [module, page])
  function changeModule(value) { setPage(1); setModule(value) }
  async function download(item) {
    setPending(`report-${item.id}`); setActionError('')
    try { saveBlob(await api.downloadReport(item.id), `mdds-${item.module}-${item.id}.pdf`) }
    catch (failure) { setActionError(failure.message) }
    finally { setPending('') }
  }
  async function remove(item) {
    if (!window.confirm('Delete this assessment and any private MRI assets? This cannot be undone.')) return
    setPending(item.id); setActionError('')
    try { await api.delete(`/assessments/${encodeURIComponent(item.id)}`); await load() }
    catch (failure) { setActionError(failure.message) }
    finally { setPending('') }
  }
  return <MotionPage>
    <PageHeading eyebrow="PERSONAL RECORDS" title="Medical history & reports" description="Review your saved assessment results. Reports use the model version recorded with each assessment." action={<Link to="/dashboard" className="quiet-link"><ArrowLeft size={15} /> Dashboard</Link>} />
    <div className="history-toolbar"><div className="history-filter-label"><Search size={16} /> Filter by module</div><div className="filter-pills">{modules.map(([value, label]) => <button key={value} onClick={() => changeModule(value)} className={module === value ? 'filter-active' : ''}>{label}</button>)}</div><span className="history-count">{data?.total ?? '—'} saved</span></div>
    {actionError && <InlineError>{actionError}</InlineError>}{busy ? <LoadingState label="Loading saved assessments…" /> : error ? <div><InlineError>{error}</InlineError><Button variant="secondary" onClick={load}>Retry</Button></div> : data?.items?.length ? <Card className="history-card"><div className="history-list">{data.items.map((item) => {
      const Icon = icons[item.module] || Activity
      const detailLink = item.module === 'brain' ? `/assessments/brain/${item.id}/viewer` : `/results/${item.id}`
      return <article key={item.id} className="history-row"><span className={`history-icon history-icon-${item.module}`}><Icon size={18} /></span><div className="history-row-main"><Link to={detailLink} className="history-row-title">{labels[item.module] || item.module}<ArrowRight size={14} /></Link><div className="history-row-meta"><span><CalendarDays size={13} />{new Date(item.created_at).toLocaleString()}</span><span>Model {item.model?.version || item.model?.id}</span></div><p>{summaryFor(item)}</p></div><div className="history-row-status"><StatusBadge tone={item.status === 'partial' ? 'warning' : 'neutral'}>{item.status}</StatusBadge><span>{item.result?.model_score != null ? `Score ${Number(item.result.model_score).toFixed(3)}` : 'Classification'}</span></div><div className="history-row-actions"><Button variant="ghost" loading={pending === `report-${item.id}`} onClick={() => download(item)} aria-label="Download report"><Download size={16} /></Button><Button variant="ghost" disabled={Boolean(pending)} onClick={() => remove(item)} aria-label="Delete assessment"><Trash2 size={16} /></Button></div></article>
    })}</div><div className="history-pagination"><span>Page {data.page} of {Math.max(1, data.pages)}</span><div><button className="icon-button" aria-label="Previous page" disabled={data.page <= 1} onClick={() => setPage((current) => current - 1)}><ChevronLeft size={17} /></button><button className="icon-button" aria-label="Next page" disabled={data.page >= data.pages} onClick={() => setPage((current) => current + 1)}><ChevronRight size={17} /></button></div></div></Card> : <Card><EmptyState icon={<CalendarDays size={23} />} title="No saved assessments">Your assessments and generated reports will appear here after you complete a screening.</EmptyState></Card>}
    <div className="history-safety"><Activity size={16} /><span>Historical scores are shown as recorded. They are not diagnoses and are not recalculated using newer models.</span></div>
  </MotionPage>
}
