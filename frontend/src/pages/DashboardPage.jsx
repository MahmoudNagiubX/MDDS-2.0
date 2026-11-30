import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ArrowRight, Bean, Brain, ClipboardList, Droplet, HeartPulse } from 'lucide-react'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { Button, Card, EmptyState, InlineError, LoadingState, MotionPage, StatusBadge } from '../components/common'
import { BannerOrganMotion, HeartbeatAtmosphere, useHeartbeatMotionState } from '../components/HeartbeatVisual'
import { HeartIllustration, organFor } from '../components/organs'

const PATHWAYS = [
  { key: 'cardiovascular', title: 'Cardiovascular', fullTitle: 'Cardiovascular assessment', path: '/assessments/heart', icon: HeartPulse },
  { key: 'brain', title: 'Brain MRI', fullTitle: 'Brain MRI analysis', path: '/assessments/brain', icon: Brain },
  { key: 'diabetes', title: 'Diabetes', fullTitle: 'Diabetes screening', path: '/assessments/diabetes', icon: Droplet },
  { key: 'kidney', title: 'Kidney', fullTitle: 'Kidney assessment', path: '/assessments/kidney', icon: Bean },
]

const PATHWAY_MAP = Object.fromEntries(PATHWAYS.map((item) => [item.key, item]))

const MRI_CLASS_LABELS = {
  no_tumor: 'No tumor pattern predicted',
  no_tumor_pattern_predicted: 'No tumor pattern predicted',
  glioma: 'Glioma pattern predicted',
  meningioma: 'Meningioma pattern predicted',
  pituitary: 'Pituitary pattern predicted',
  pattern_suggestive: 'MRI result available',
}

function timeGreeting() {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 18) return 'Good afternoon'
  return 'Good evening'
}

function formatDate(iso, withTime = false) {
  if (!iso) return ''
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) return ''
  return parsed.toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  })
}

function friendlyResult(item) {
  const raw = item?.result?.classification ?? item?.result?.predicted_class
  if (raw === 'screen_positive') return 'Screening signal detected'
  if (raw === 'screen_negative') return 'No screening signal detected'
  if (typeof raw === 'string' && MRI_CLASS_LABELS[raw]) return MRI_CLASS_LABELS[raw]
  if (item?.module === 'brain') return 'MRI result available'
  return 'Assessment saved'
}

export default function DashboardPage() {
  const { user } = useAuth()
  const [dashboard, setDashboard] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(true)
  const { pointerX, pointerY, reducedMotion, ref: stageMotionRef } = useHeartbeatMotionState()

  const loadDashboard = useCallback(async (signal) => {
    setBusy(true)
    setError('')
    try {
      const result = await api.get('/patient/dashboard', { signal })
      if (!signal?.aborted) setDashboard(result.dashboard)
    } catch (failure) {
      if (!signal?.aborted && failure?.name !== 'AbortError') setError(failure.message)
    } finally {
      if (!signal?.aborted) setBusy(false)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    loadDashboard(controller.signal)
    return () => controller.abort()
  }, [loadDashboard])

  if (busy) return <LoadingState label="Loading your patient workspace…" />
  if (error) {
    return (
      <MotionPage>
        <InlineError>{error}</InlineError>
        <Button type="button" variant="secondary" onClick={() => loadDashboard()}>
          Try again
        </Button>
      </MotionPage>
    )
  }
  if (!dashboard) return null

  const counts = dashboard.counts_by_module || {}
  const profile = dashboard.profile || {}
  const recent = dashboard.recent_assessments || []
  const latest = dashboard.latest_measurements || {}
  const assessmentCount = dashboard.assessment_count || 0
  const modulesUsed = Object.values(counts).filter((count) => count > 0).length
  const profilePct = Math.round((dashboard.profile_completion || 0) * 100)
  const latestCardio = recent.find((item) => item.module === 'cardiovascular')

  const bpValue =
    latest.ap_hi != null && latest.ap_lo != null
      ? `${latest.ap_hi}/${latest.ap_lo}`
      : latest.ap_hi != null
        ? `${latest.ap_hi}/—`
        : null
  const weightValue = latest.weight ?? profile.weight_kg ?? null
  const heightValue = latest.height ?? profile.height_cm ?? null

  const measurements = [
    {
      key: 'bp',
      label: 'Blood pressure',
      value: bpValue,
      unit: 'mmHg',
      meta: bpValue ? `Recorded ${formatDate(latest.recorded_at)} · Heart` : 'Not recorded yet',
    },
    {
      key: 'weight',
      label: 'Weight',
      value: weightValue,
      unit: 'kg',
      meta:
        weightValue == null
          ? 'Not recorded yet'
          : `${latest.weight != null ? `Recorded ${formatDate(latest.recorded_at)}` : 'Profile'}${latest.bmi != null ? ` · BMI ${Number(latest.bmi).toFixed(1)}` : ''}`,
    },
    {
      key: 'height',
      label: 'Height',
      value: heightValue,
      unit: 'cm',
      meta:
        heightValue == null
          ? 'Not recorded yet'
          : latest.height != null
            ? `Recorded ${formatDate(latest.recorded_at)}`
            : 'Profile',
    },
  ]

  return (
    <MotionPage className="dashboard-page">
      <section className="dash-hero" aria-labelledby="dashboard-heading">
        <div className="dash-intro">
          <div className="eyebrow">
            {timeGreeting()}
            {user?.username ? `, ${user.username}` : ''}
          </div>
          <h1 id="dashboard-heading" className="dash-title">
            Your health workspace.
          </h1>
          <p className="dash-lede">
            Start a screening assessment or review earlier results in one private workspace.
          </p>
          <div className="dash-cta-row">
            <Link className="button button-primary" to="/assessments/heart">
              Start assessment <ArrowRight size={17} aria-hidden="true" />
            </Link>
            <Link className="button button-secondary" to="/history">
              View history
            </Link>
          </div>
        </div>

        <div className="organ-stage" ref={stageMotionRef}>
          <HeartbeatAtmosphere pointerX={pointerX} pointerY={pointerY} reducedMotion={reducedMotion} subtle />
          <div className="organ-stage-body">
            <div className="organ-stage-art" aria-hidden="true">
              <BannerOrganMotion pointerX={pointerX} pointerY={pointerY} reducedMotion={reducedMotion} active>
                <HeartIllustration className="organ-stage-svg" decorative />
              </BannerOrganMotion>
            </div>
            <div className="organ-stage-info">
              <h2>Cardiovascular assessment</h2>
              <p className="organ-stage-status">
                {latestCardio ? (
                  <>
                    Last assessed <strong>{formatDate(latestCardio.created_at)}</strong> · {friendlyResult(latestCardio)}
                  </>
                ) : counts.cardiovascular > 0 ? (
                  `${counts.cardiovascular} saved assessment${counts.cardiovascular === 1 ? '' : 's'}`
                ) : (
                  'Not assessed yet.'
                )}
              </p>
              <div className="organ-stage-actions">
                <Link className="button button-primary button-small" to="/assessments/heart">
                  Start <ArrowRight size={16} aria-hidden="true" />
                </Link>
                {latestCardio && (
                  <Link className="quiet-link" to={`/results/${latestCardio.id}`}>
                    Open last result
                  </Link>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="dash-metrics-band" aria-label="Counts and recorded measurements">
        <div className="dash-summary-strip" aria-label="Workspace counts">
          <div className="summary-stat">
            <span className="summary-stat-label">Saved assessments</span>
            <strong className="summary-stat-value tnum">{assessmentCount}</strong>
          </div>
          <div className="summary-stat">
            <span className="summary-stat-label">Pathways used</span>
            <strong className="summary-stat-value tnum">
              {modulesUsed} <span>/ 4</span>
            </strong>
          </div>
          <div className="summary-stat">
            <span className="summary-stat-label">Profile completion</span>
            <div className="summary-stat-row">
              <strong className="summary-stat-value tnum">{profilePct}%</strong>
              <Link className="summary-stat-link" to="/profile">
                Profile <ArrowRight size={14} aria-hidden="true" />
              </Link>
            </div>
          </div>
        </div>

        <div className="measurement-grid" aria-label="Recorded measurements">
          {measurements.map((item) => {
            const missing = item.value == null || item.value === ''
            return (
              <Card key={item.key} className="measurement-tile">
                <span className="measurement-label">{item.label}</span>
                <p className="measurement-value tnum">
                  {missing ? '—' : item.value}
                  {!missing && item.unit && <span className="measurement-unit"> {item.unit}</span>}
                </p>
                <p className="measurement-meta">{item.meta}</p>
              </Card>
            )
          })}
        </div>
      </section>

      <section id="modules" className="dash-section" aria-labelledby="pathways-heading">
        <div className="section-row">
          <h2 id="pathways-heading">Assessments</h2>
        </div>
        <div className="pathway-grid">
          {PATHWAYS.map((pathway) => {
            const Organ = organFor[pathway.key]
            const savedCount = counts[pathway.key] || 0
            return (
              <Link key={pathway.key} to={pathway.path} className="organ-card">
                <div className="organ-card-art" aria-hidden="true">
                  <Organ decorative />
                </div>
                <div className="organ-card-body">
                  <h3>{pathway.title}</h3>
                  <span className="organ-card-count tnum">{savedCount} saved</span>
                  <span className="organ-card-cta">
                    Start <ArrowRight size={15} aria-hidden="true" />
                  </span>
                </div>
              </Link>
            )
          })}
        </div>
      </section>

      <Card className="panel-card recent-panel" aria-labelledby="recent-heading">
        <div className="panel-heading">
          <h2 id="recent-heading">Recent assessments</h2>
          <Link className="quiet-link" to="/history">
            See all <ArrowRight size={15} aria-hidden="true" />
          </Link>
        </div>
        {recent.length === 0 ? (
          <EmptyState icon={<ClipboardList size={22} />} title="Your history starts here">
            When you complete a screening, its result will appear here.
          </EmptyState>
        ) : (
          <ul className="recent-list">
            {recent.map((item) => {
              const info = PATHWAY_MAP[item.module] || PATHWAY_MAP.cardiovascular
              const Icon = info.icon
              const destination =
                item.module === 'brain' ? `/assessments/brain/${item.id}/viewer` : `/results/${item.id}`
              const isComplete = item.status === 'complete'
              return (
                <li key={item.id}>
                  <Link to={destination} className="recent-row">
                    <span className="recent-icon" aria-hidden="true">
                      <Icon size={18} />
                    </span>
                    <span className="recent-copy">
                      <strong>{info.fullTitle}</strong>
                      <small>{friendlyResult(item)}</small>
                    </span>
                    <time className="recent-date tnum" dateTime={item.created_at}>
                      {formatDate(item.created_at, true)}
                    </time>
                    <StatusBadge tone={isComplete ? 'success' : 'indigo'}>
                      {isComplete ? 'Completed' : 'Partial'}
                    </StatusBadge>
                    <span className="recent-open">
                      Open <ArrowRight size={15} aria-hidden="true" />
                    </span>
                  </Link>
                </li>
              )
            })}
          </ul>
        )}
      </Card>
    </MotionPage>
  )
}
