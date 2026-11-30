import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router'
import {
  ArrowRight,
  BookOpen,
  BookX,
  Check,
  ExternalLink,
  LockKeyhole,
  MessageCircle,
  Pill,
  RotateCcw,
  Send,
  ShieldAlert,
  Siren,
  SlidersHorizontal,
  Sparkles,
  UserRound,
} from 'lucide-react'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { Button, Card, Dialog, InlineError, MotionPage, StatusBadge } from '../components/common'
import { NeuralPulseAtmosphere, useHeartbeatMotionState } from '../components/HeartbeatVisual'

const STARTERS = [
  'Understand my MRI result',
  'What should I discuss with my doctor?',
  'Check medication information',
  'Understand my assessment',
]

const TOOL_LABELS = {
  search_medical_knowledge: 'MedlinePlus search',
  lookup_medication: 'DailyMed label lookup',
  get_patient_context: 'Saved health profile',
  get_assessment_results: 'Saved screening outputs',
}

const RESPONSE_TYPE_LABELS = {
  medical_information: 'Medical information',
  clarification_required: 'Clarification required',
  medication_information: 'Medication information',
  assessment_explanation: 'Assessment explanation',
  urgent_guidance: 'Urgent guidance',
  insufficient_evidence: 'Insufficient evidence',
  service_unavailable: 'Service unavailable',
}

function safeHttpsSources(sources) {
  return (sources || []).filter((source) => {
    try {
      return new URL(source.url).protocol === 'https:'
    } catch {
      return false
    }
  })
}

function formatSourceDate(iso) {
  if (!iso) return ''
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) return ''
  return parsed.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

function isUrgentResponse(response) {
  return response?.urgency === 'urgent' || response?.response_type === 'urgent_guidance'
}

function resolveAvailability(availability) {
  if (availability == null) {
    return {
      state: 'checking',
      label: 'Checking status',
      tone: 'neutral',
      hint: 'Checking assistant configuration on the server.',
    }
  }
  const status = availability.medical_assistant
  if (status === 'configured_unverified') {
    return {
      state: 'configured',
      label: 'Configured · ready to try',
      tone: 'neutral',
      hint: 'Provider key is configured; live availability is checked when you send a message.',
    }
  }
  if (status === 'ready' || status === 'available') {
    return {
      state: 'available',
      label: 'Available',
      tone: 'neutral',
      hint: 'Assistant provider is ready.',
    }
  }
  if (status === 'unavailable') {
    return {
      state: 'unavailable',
      label: 'Not configured',
      tone: 'indigo',
      hint: 'The optional model provider key is not configured on this server.',
    }
  }
  return {
    state: 'unknown',
    label: 'Status unknown',
    tone: 'indigo',
    hint: 'Could not verify assistant readiness right now; you can still try sending a message.',
  }
}

function StructuredResponse({ response, onRetry, retryDisabled = false }) {
  const sources = safeHttpsSources(response.sources)
  const urgent = isUrgentResponse(response)
  const unavailable = response.response_type === 'service_unavailable' || response.status === 'service_unavailable'
  const insufficient = response.response_type === 'insufficient_evidence'
  const badgeTone = urgent ? 'danger' : unavailable ? 'indigo' : 'neutral'
  const badgeLabel = RESPONSE_TYPE_LABELS[response.response_type] || response.response_type?.replaceAll('_', ' ') || 'Response'

  return (
    <article className={`assistant-response ${urgent ? 'is-emergency' : ''}`}>
      <div className="assistant-response-head">
        <span className="assistant-avatar" aria-hidden="true">
          <Sparkles size={15} />
        </span>
        <StatusBadge tone={badgeTone} className="assistant-status-badge">{badgeLabel}</StatusBadge>
      </div>

      {urgent && (
        <div className="urgent-banner" role="alert">
          <Siren size={18} aria-hidden="true" />
          <strong>Seek urgent medical care now. Contact your local emergency service or nearest emergency department — do not delay care to continue this chat.</strong>
        </div>
      )}

      {insufficient && sources.length === 0 && (
        <p className="assistant-unverified">
          <BookX size={16} aria-hidden="true" />
          <span>Unable to verify a source for this request</span>
        </p>
      )}

      <p className="assistant-summary">{response.summary}</p>

      {response.clarifying_questions?.length > 0 && (
        <section className="assistant-content-section">
          <h4>To give safer information, it helps to know</h4>
          <ul>
            {response.clarifying_questions.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </section>
      )}

      {response.key_points?.length > 0 && (
        <section className="assistant-content-section">
          <h4>Key points</h4>
          <ul>
            {response.key_points.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </section>
      )}

      {response.medication_information?.map((medication, index) => (
        <Card
          key={`${medication.generic_name}-${index}`}
          className="medication-card"
          aria-label={`Medication information: ${medication.generic_name}`}
        >
          <div className="medication-card-title">
            <span className="medication-icon" aria-hidden="true">
              <Pill size={17} />
            </span>
            <div>
              <h4>{medication.generic_name}</h4>
              <small>{medication.medication_class || 'General label information'}</small>
            </div>
            <StatusBadge>{medication.prescription_status}</StatusBadge>
          </div>
          {medication.brand_names?.length > 0 && (
            <p className="medication-brands">
              <strong>Brand names:</strong> {medication.brand_names.join(', ')}
            </p>
          )}
          {medication.common_uses?.length > 0 && (
            <div className="medication-block">
              <strong>Label uses</strong>
              <ul>
                {medication.common_uses.map((use, useIndex) => (
                  <li key={useIndex}>{use}</li>
                ))}
              </ul>
            </div>
          )}
          {medication.important_precautions?.length > 0 && (
            <div className="medication-block">
              <strong>Relevant warnings &amp; precautions</strong>
              <ul>
                {medication.important_precautions.map((item, itemIndex) => (
                  <li key={itemIndex}>{item}</li>
                ))}
              </ul>
            </div>
          )}
          {medication.product_label_title && (
            <small className="label-meta">
              Product label: {medication.product_label_title}
              {medication.label_updated ? ` · updated ${medication.label_updated}` : ''}
            </small>
          )}
          <small className="label-meta">
            No dose is given here. A pharmacist or clinician can tell you if it suits you.
          </small>
        </Card>
      ))}

      {response.next_steps?.length > 0 && (
        <section className="assistant-content-section">
          <h4>Next steps</h4>
          <ol>
            {response.next_steps.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ol>
        </section>
      )}

      {response.warning_signs?.length > 0 && (
        <section className="assistant-content-section warning-list">
          <h4>Warning signs</h4>
          <ul>
            {response.warning_signs.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </section>
      )}

      {sources.length > 0 && (
        <section className="assistant-sources">
          <h4>
            <BookOpen size={15} aria-hidden="true" /> Sources
          </h4>
          <div className="source-list">
            {sources.map((source) => (
              <a key={source.id} className="source-card" href={source.url} target="_blank" rel="noreferrer">
                <span className="source-title">
                  <span>{source.title}</span>
                  <ExternalLink size={14} aria-hidden="true" />
                </span>
                <small>
                  {source.provider}
                  {formatSourceDate(source.retrieved_at) ? ` · retrieved ${formatSourceDate(source.retrieved_at)}` : ''}
                </small>
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            ))}
          </div>
        </section>
      )}

      {response.limitations?.length > 0 && (
        <div className="assistant-limitations">
          <ShieldAlert size={15} aria-hidden="true" />
          <div>
            {response.limitations.map((item, index) => (
              <p key={index}>{item}</p>
            ))}
          </div>
        </div>
      )}

      {response.tools_used?.length > 0 && (
        <div className="tools-used">
          <Check size={14} aria-hidden="true" />
          <span>Used: {response.tools_used.map((tool) => TOOL_LABELS[tool] || tool).join(', ')}</span>
        </div>
      )}

      {unavailable && onRetry && (
        <div className="assistant-retry-row">
          <Button
            type="button"
            variant="secondary"
            className="button-small"
            disabled={retryDisabled}
            onClick={onRetry}
          >
            <RotateCcw size={14} aria-hidden="true" /> Retry
          </Button>
        </div>
      )}
    </article>
  )
}

function ContextPanel({ consentEnabled, useContext }) {
  const sharingNow = Boolean(consentEnabled && useContext)
  return (
    <Card className="assistant-side-card">
      <h2>Shared context</h2>

      <dl className="ctx-status-list">
        <div>
          <dt>Saved profile consent</dt>
          <dd>
            <StatusBadge tone={consentEnabled ? 'success' : 'neutral'}>
              {consentEnabled ? 'Enabled' : 'Off'}
            </StatusBadge>
          </dd>
        </div>
        <div>
          <dt>In-chat opt-in</dt>
          <dd>
            <StatusBadge tone={sharingNow ? 'success' : 'neutral'}>
              {sharingNow ? 'Active in this chat' : 'Off'}
            </StatusBadge>
          </dd>
        </div>
      </dl>

      <p className="ctx-scope-note">
        Shares profile and recent screening summaries only when both controls are on. Identifiers and MRI images are
        excluded.
      </p>

      <Link to="/profile?tab=privacy" className="quiet-link">
        Privacy settings <ArrowRight size={14} aria-hidden="true" />
      </Link>

      <div className="ctx-meta-footer">
        <p className="ctx-sources-line">
          <BookOpen size={14} aria-hidden="true" />
          <span>Sources from MedlinePlus and DailyMed are retrieved when available.</span>
        </p>
      </div>
    </Card>
  )
}

export default function AssistantPage() {
  const { user } = useAuth()
  const { pointerX, pointerY, reducedMotion, ref: assistantMotionRef } = useHeartbeatMotionState()
  const [profile, setProfile] = useState(null)
  const [profileError, setProfileError] = useState('')
  const [messages, setMessages] = useState([])
  const [text, setText] = useState('')
  const [useContext, setUseContext] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [availability, setAvailability] = useState(null)
  const [ctxDrawerOpen, setCtxDrawerOpen] = useState(false)
  const listRef = useRef(null)
  const lastQuestionRef = useRef('')
  const lastScrollKeyRef = useRef('')
  const turnConsentId = useId()
  const turnConsentHintId = `${turnConsentId}-hint`

  useEffect(() => {
    let active = true
    Promise.all([
      api.get('/patient/profile').then(
        (response) => ({ ok: true, profile: response.profile }),
        (failure) => ({ ok: false, error: failure?.message || 'Could not load profile settings.' }),
      ),
      api.get('/ready').catch((failure) => {
        if (failure?.details && typeof failure.details === 'object' && 'medical_assistant' in failure.details) {
          return failure.details
        }
        return { readiness_error: failure?.message || 'Could not check assistant status.' }
      }),
    ]).then(([profileResult, ready]) => {
      if (!active) return
      if (profileResult.ok) setProfile(profileResult.profile)
      else setProfileError(profileResult.error)
      setAvailability(ready)
    })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    const list = listRef.current
    if (!list || (messages.length === 0 && !busy)) return
    const scrollKey = `${messages.length}:${busy}`
    if (lastScrollKeyRef.current === scrollKey) return
    lastScrollKeyRef.current = scrollKey

    const newest = messages[messages.length - 1]
    if (!busy && newest?.role === 'assistant' && isUrgentResponse(newest.response)) {
      const rows = list.querySelectorAll('.chat-assistant-row')
      const newestBanner = rows[rows.length - 1]?.querySelector('.urgent-banner')
      if (newestBanner) {
        const listRect = list.getBoundingClientRect()
        const bannerRect = newestBanner.getBoundingClientRect()
        const targetTop = Math.max(0, list.scrollTop + (bannerRect.top - listRect.top) - 8)
        list.scrollTo?.({ top: targetTop, behavior: 'instant' })
        return
      }
    }

    list.scrollTo?.({
      top: list.scrollHeight,
      behavior: reducedMotion ? 'auto' : 'smooth',
    })
  }, [messages, busy, reducedMotion])

  const consentEnabled = profile?.assistant_context_consent === true
  const availabilityInfo = resolveAvailability(availability)

  async function sendMessage(message = text) {
    const clean = message.trim()
    if (!clean || busy) return
    lastQuestionRef.current = clean
    setError('')
    setText('')
    setBusy(true)
    setMessages((items) => [...items, { role: 'user', text: clean }])
    try {
      const response = await api.post('/assistant/chat', {
        message: clean,
        use_patient_context: Boolean(consentEnabled && useContext),
      })
      setMessages((items) => [...items, { role: 'assistant', response }])
    } catch (failure) {
      if (failure.details?.response_type) {
        setMessages((items) => [...items, { role: 'assistant', response: failure.details }])
      } else {
        setError(failure.message || 'Could not reach the medical assistant.')
      }
    } finally {
      setBusy(false)
    }
  }

  function submit(event) {
    event.preventDefault()
    sendMessage()
  }

  const firstName = user?.username?.split(/[\s._-]+/)[0] || ''

  return (
    <MotionPage className="assistant-page">
      <div className="assistant-shell" ref={assistantMotionRef}>
        <NeuralPulseAtmosphere pointerX={pointerX} pointerY={pointerY} reducedMotion={reducedMotion} variant="assistant" />
        <div className="assistant-layout">
          <section className="assistant-chat-column" aria-label="Medical assistant conversation">
            <header className="assistant-chat-top">
              <div className="assistant-chat-brand">
                <h1>MDDS Medical Assistant</h1>
              </div>
              <div className="assistant-chat-controls">
                <StatusBadge
                  tone={availabilityInfo.tone}
                  className="assistant-status-badge"
                  title={availabilityInfo.hint}
                >
                  {availabilityInfo.label}
                </StatusBadge>
                <Button
                  type="button"
                  variant="ghost"
                  className="button-small assistant-ctx-toggle"
                  onClick={() => setCtxDrawerOpen(true)}
                >
                  <SlidersHorizontal size={15} aria-hidden="true" />
                  <span>Context{consentEnabled && useContext ? ' (On)' : ''}</span>
                </Button>
              </div>
            </header>

            <div className="assistant-message-list" ref={listRef} aria-live="polite">
              {messages.length === 0 ? (
                <div className="assistant-welcome">
                  <div className={`assistant-welcome-icon ${availabilityInfo.state === 'configured' && !reducedMotion ? 'is-live-pulse' : ''}`} aria-hidden="true">
                    <MessageCircle size={20} />
                  </div>
                  <div className="eyebrow">{firstName ? `Hi ${firstName}` : 'Medical assistant'}</div>
                  <h2>How can I help you understand your health information?</h2>
                  <p className="assistant-welcome-sub">
                    Concise educational answers grounded in MedlinePlus and DailyMed when available.
                  </p>
                  <div className="suggestion-list">
                    {STARTERS.map((suggestion) => (
                      <button
                        key={suggestion}
                        type="button"
                        className="starter-chip"
                        onClick={() => sendMessage(suggestion)}
                        disabled={busy}
                      >
                        {suggestion}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                messages.map((message, index) =>
                  message.role === 'user' ? (
                    <div className="chat-user-row" key={`u-${index}`}>
                      <div className="chat-user-bubble">{message.text}</div>
                      <span className="chat-user-avatar" aria-hidden="true">
                        <UserRound size={15} />
                      </span>
                    </div>
                  ) : (
                    <div className="chat-assistant-row" key={`a-${index}`}>
                      <StructuredResponse
                        response={message.response}
                        retryDisabled={busy}
                        onRetry={
                          index === messages.length - 1 &&
                          lastQuestionRef.current &&
                          availabilityInfo.state !== 'unavailable'
                            ? () => sendMessage(lastQuestionRef.current)
                            : undefined
                        }
                      />
                    </div>
                  ),
                )
              )}

              {busy && (
                <div className="chat-thinking" role="status">
                  <span aria-hidden="true">
                    <i />
                    <i />
                    <i />
                  </span>
                  <small>Checking available information…</small>
                </div>
              )}
            </div>

            <div className="assistant-composer-dock">
              {profileError && (
                <div className="assistant-bar-alert">
                  <InlineError>{profileError}</InlineError>
                </div>
              )}

              {!consentEnabled ? (
                <div className="context-prompt">
                  <LockKeyhole size={15} aria-hidden="true" />
                  <span>
                    Saved context is off. Enable it in <Link to="/profile?tab=privacy">Profile &amp; settings</Link> to opt
                    in here.
                  </span>
                </div>
              ) : (
                <div className="turn-consent">
                  <input
                    id={turnConsentId}
                    type="checkbox"
                    checked={useContext}
                    aria-describedby={turnConsentHintId}
                    onChange={(event) => setUseContext(event.target.checked)}
                  />
                  <span className="turn-consent-copy">
                    <label htmlFor={turnConsentId}>Allow saved profile and assessment context in this chat</label>
                    <small id={turnConsentHintId}>
                      Starts off on page open; MRI images excluded.
                    </small>
                  </span>
                </div>
              )}

              {error && (
                <div className="assistant-send-error">
                  <InlineError>{error}</InlineError>
                  {lastQuestionRef.current && (
                    <Button
                      type="button"
                      variant="secondary"
                      className="button-small"
                      disabled={busy}
                      onClick={() => sendMessage(lastQuestionRef.current)}
                    >
                      <RotateCcw size={14} aria-hidden="true" /> Retry
                    </Button>
                  )}
                </div>
              )}

              <form className="assistant-composer" onSubmit={submit}>
                <textarea
                  aria-label="Your question"
                  rows="1"
                  maxLength={4000}
                  placeholder="Ask about a result, a medicine, or what to discuss with your doctor…"
                  value={text}
                  onChange={(event) => setText(event.target.value)}
                  onKeyDown={(event) => {
                    if (
                      event.key === 'Enter' &&
                      !event.shiftKey &&
                      !event.nativeEvent?.isComposing &&
                      event.keyCode !== 229
                    ) {
                      event.preventDefault()
                      sendMessage()
                    }
                  }}
                  disabled={busy}
                />
                <div className="composer-actions">
                  <span className="tnum">{text.length}/4000</span>
                  <Button type="submit" className="button-small" loading={busy} disabled={!text.trim()} aria-label="Send message">
                    Send <Send size={14} aria-hidden="true" />
                  </Button>
                </div>
              </form>
            </div>

            <p className="assistant-footer-note">
              For emergencies, call your local emergency number. Not a substitute for a clinician.
            </p>
          </section>

          <aside className="assistant-side" aria-label="Shared context">
            <ContextPanel consentEnabled={consentEnabled} useContext={useContext} />
          </aside>
        </div>
      </div>

      <Dialog
        open={ctxDrawerOpen}
        onClose={() => setCtxDrawerOpen(false)}
        title="Shared context"
      >
        <ContextPanel consentEnabled={consentEnabled} useContext={useContext} />
      </Dialog>
    </MotionPage>
  )
}
