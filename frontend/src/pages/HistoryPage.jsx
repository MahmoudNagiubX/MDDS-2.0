import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import {
  Activity,
  ArrowLeft,
  Brain,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Download,
  Droplet,
  HeartPulse,
  Plus,
  RotateCcw,
  Stethoscope,
  Trash2,
} from 'lucide-react'
import { api, saveBlob } from '../api/client'
import {
  Button,
  Card,
  Dialog,
  EmptyState,
  IconButton,
  InlineError,
  LoadingState,
  MotionPage,
  PageHeading,
  StatusBadge,
} from '../components/common'

const MODULE_OPTIONS = [
  ['all', 'All types'],
  ['cardiovascular', 'Cardiovascular'],
  ['brain', 'Brain MRI'],
  ['diabetes', 'Diabetes & prediabetes'],
  ['kidney', 'Kidney'],
]

const MODULE_META = {
  cardiovascular: { title: 'Cardiovascular assessment', icon: HeartPulse },
  brain: { title: 'Brain MRI analysis', icon: Brain },
  diabetes: { title: 'Diabetes screening', icon: Droplet },
  kidney: { title: 'Kidney health assessment', icon: Stethoscope },
}

const PER_PAGE = 10

function formatDateTime(iso) {
  if (!iso) return ''
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) return String(iso)
  return parsed.toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function summaryFor(item) {
  const result = item.result || {}
  const scoreText =
    result.model_score != null && Number.isFinite(Number(result.model_score))
      ? ` · model score ${Number(result.model_score).toFixed(3)}`
      : ''

  if (item.module === 'brain') {
    if (result.predicted_class === 'no_tumor') return `No tumor pattern predicted${scoreText}`
    if (result.predicted_class) {
      const name = result.predicted_class.replaceAll('_', ' ')
      const titled = name.charAt(0).toUpperCase() + name.slice(1)
      return `${titled} pattern${scoreText}`
    }
    return 'MRI analysis saved'
  }

  if (item.status === 'indeterminate' || result.classification === 'indeterminate' || result.model_score == null) {
    return `No score — ${result.reason || 'input outside reliable range'}`
  }
  if (result.classification === 'screen_positive') return `Screening signal detected${scoreText}`
  if (result.classification === 'screen_negative') return `No screening signal detected${scoreText}`
  return `Assessment saved${scoreText}`
}

function statusMeta(item) {
  const classification = item.result?.classification
  if (item.status === 'indeterminate' || classification === 'indeterminate') {
    return { label: 'Indeterminate', tone: 'warning' }
  }
  if (item.status === 'partial') return { label: 'Partial', tone: 'warning' }
  if (item.status === 'failed' || classification === 'failed') return { label: 'Failed', tone: 'warning' }
  return { label: 'Completed', tone: 'info' }
}

export default function HistoryPage() {
  const [module, setModule] = useState('all')
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [actionError, setActionError] = useState('')
  const [pending, setPending] = useState('')
  const [confirmItem, setConfirmItem] = useState(null)
  const requestIdRef = useRef(0)
  const abortRef = useRef(null)

  const load = useCallback(async () => {
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    const requestId = ++requestIdRef.current

    setBusy(true)
    setError('')
    try {
      const query = new URLSearchParams({ page: String(page), per_page: String(PER_PAGE) })
      if (module !== 'all') query.set('module', module)
      const response = await api.get(`/assessments?${query.toString()}`, { signal: controller.signal })
      if (controller.signal.aborted || requestId !== requestIdRef.current) return
      const assessments = response.assessments
      if (
        assessments &&
        assessments.items?.length === 0 &&
        assessments.total > 0 &&
        assessments.pages > 0 &&
        page > assessments.pages
      ) {
        setPage(assessments.pages)
        return
      }
      setData(assessments)
      setBusy(false)
    } catch (failure) {
      if (controller.signal.aborted || failure?.name === 'AbortError' || requestId !== requestIdRef.current) return
      setError(failure.message || 'Could not load your assessment history.')
      setBusy(false)
    }
  }, [module, page])

  useEffect(() => {
    load()
    return () => abortRef.current?.abort()
  }, [load])

  function changeModule(value) {
    setPage(1)
    setModule(value)
  }

  async function download(item) {
    setPending(`report-${item.id}`)
    setActionError('')
    try {
      saveBlob(await api.downloadReport(item.id), `mdds-${item.module}-${item.id}.pdf`)
    } catch (failure) {
      setActionError(failure.message || 'Could not download the PDF report.')
    } finally {
      setPending('')
    }
  }

  async function confirmDelete() {
    if (!confirmItem) return
    const target = confirmItem
    const isLastOnNonFirstPage = page > 1 && (data?.items?.length || 0) <= 1
    setPending(`delete-${target.id}`)
    setActionError('')
    try {
      await api.delete(`/assessments/${encodeURIComponent(target.id)}`)
      setConfirmItem(null)
      if (isLastOnNonFirstPage) {
        setPage((current) => Math.max(1, current - 1))
      } else {
        await load()
      }
    } catch (failure) {
      setActionError(failure.message || 'Could not delete this assessment.')
      setConfirmItem(null)
    } finally {
      setPending('')
    }
  }

  const totalShown = data?.total ?? 0
  const countText = data == null ? '—' : `${totalShown} saved`

  return (
    <MotionPage className="history-page">
      <PageHeading
        eyebrow="PERSONAL RECORDS"
        title="History & reports"
        description="Your saved assessments, newest first."
        action={
          <Link to="/dashboard" className="quiet-link">
            <ArrowLeft size={15} aria-hidden="true" /> Overview
          </Link>
        }
      />

      <div className="history-toolbar" role="group" aria-label="Filter history">
        <div className="history-filters">
          <label className="history-filter">
            <span>Assessment</span>
            <select value={module} onChange={(event) => changeModule(event.target.value)}>
              {MODULE_OPTIONS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <span className="history-count tnum" aria-live="polite">
          {countText}
        </span>
      </div>

      {actionError && <InlineError>{actionError}</InlineError>}

      {busy ? (
        <LoadingState label="Loading saved assessments…" />
      ) : error ? (
        <Card className="history-error-card">
          <InlineError>{error} Your saved records weren’t changed.</InlineError>
          <Button type="button" variant="secondary" onClick={load}>
            <RotateCcw size={15} aria-hidden="true" /> Retry
          </Button>
        </Card>
      ) : data?.items?.length ? (
        <Card className="history-card">
          <ul className="history-list">
            {data.items.map((item) => {
              const meta = MODULE_META[item.module] || { title: item.module, icon: Activity }
              const Icon = meta.icon
              const detailLink =
                item.module === 'brain' ? `/assessments/brain/${item.id}/viewer` : `/results/${item.id}`
              const badge = statusMeta(item)
              return (
                <li key={item.id} className="history-row">
                  <span className={`history-icon history-icon-${item.module}`} aria-hidden="true">
                    <Icon size={19} />
                  </span>
                  <div className="history-row-main">
                    <Link to={detailLink} className="history-row-title">
                      {meta.title}
                    </Link>
                    <p className="history-row-summary">{summaryFor(item)}</p>
                  </div>
                  <time className="history-row-date tnum" dateTime={item.created_at}>
                    {formatDateTime(item.created_at)}
                  </time>
                  <div className="history-row-status">
                    <StatusBadge tone={badge.tone}>{badge.label}</StatusBadge>
                  </div>
                  <div className="history-row-actions">
                    <Link
                      to={detailLink}
                      className="button button-ghost button-small history-open-btn"
                      aria-label={`Open ${meta.title}`}
                    >
                      Open
                    </Link>
                    <Button
                      type="button"
                      variant="secondary"
                      className="button-small"
                      loading={pending === `report-${item.id}`}
                      disabled={Boolean(pending) && pending !== `report-${item.id}`}
                      onClick={() => download(item)}
                      aria-label={`Download report for ${meta.title}`}
                    >
                      <Download size={15} aria-hidden="true" /> Report
                    </Button>
                    <IconButton
                      label={`Delete ${meta.title}`}
                      className="history-delete-btn"
                      disabled={Boolean(pending)}
                      onClick={() => setConfirmItem(item)}
                    >
                      <Trash2 size={16} aria-hidden="true" />
                    </IconButton>
                  </div>
                </li>
              )
            })}
          </ul>
          <div className="history-pagination">
            <span className="tnum">
              Page {data.page} of {Math.max(1, data.pages)}
            </span>
            <div>
              <IconButton
                label="Previous page"
                disabled={data.page <= 1}
                onClick={() => setPage((current) => current - 1)}
              >
                <ChevronLeft size={17} aria-hidden="true" />
              </IconButton>
              <IconButton
                label="Next page"
                disabled={data.page >= data.pages}
                onClick={() => setPage((current) => current + 1)}
              >
                <ChevronRight size={17} aria-hidden="true" />
              </IconButton>
            </div>
          </div>
        </Card>
      ) : module !== 'all' ? (
        <Card>
          <EmptyState
            icon={<CalendarDays size={23} />}
            title="No assessments match this filter"
            action={
              <Button type="button" variant="secondary" onClick={() => changeModule('all')}>
                Show all types
              </Button>
            }
          >
            Try choosing another assessment type.
          </EmptyState>
        </Card>
      ) : (
        <Card>
          <EmptyState
            icon={<CalendarDays size={23} />}
            title="No assessments yet"
            action={
              <Link to="/assessments/heart" className="button button-primary">
                <Plus size={16} aria-hidden="true" /> Start assessment
              </Link>
            }
          >
            When you run and save an assessment, it will appear here with its report.
          </EmptyState>
        </Card>
      )}

      <Dialog
        open={Boolean(confirmItem)}
        onClose={() => {
          if (!pending) setConfirmItem(null)
        }}
        title="Delete this assessment?"
        actions={
          <>
            <Button
              type="button"
              variant="secondary"
              disabled={Boolean(pending)}
              onClick={() => setConfirmItem(null)}
            >
              Cancel
            </Button>
            <Button
              type="button"
              loading={pending === `delete-${confirmItem?.id}`}
              onClick={confirmDelete}
            >
              Delete assessment
            </Button>
          </>
        }
      >
        <p className="dialog-copy">
          Delete this {(confirmItem && MODULE_META[confirmItem.module]?.title) || 'saved'} record
          {confirmItem?.module === 'brain' ? ' and its private MRI assets' : ''}? This cannot be undone.
        </p>
      </Dialog>
    </MotionPage>
  )
}
