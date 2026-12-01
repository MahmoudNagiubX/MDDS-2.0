import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router'
import {
  BookOpen,
  BookX,
  Check,
  ExternalLink,
  Pill,
  RotateCcw,
  Send,
  ShieldAlert,
  Siren,
  UserRound,
} from 'lucide-react'
import { api } from '../api/client'
import { Button, Card, InlineError, MotionPage, StatusBadge } from '../components/common'
import { usePrefersReducedMotion } from '../components/HeartbeatVisual'
import { AiDoctorIllustration } from '../components/DoctorIllustration'

const STARTERS = [
  'Understand my MRI result',
  'What should I discuss with my doctor?',
  'Check medication information',
  'Understand my assessment',
]

const TOOL_LABELS = {
  search_medical_knowledge: 'MedlinePlus search',
  lookup_medication: 'DailyMed label lookup',
  get_drug_monograph: 'MedlinePlus drug monograph',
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

const VALIDATION_FAILURE_LIMITATION = 'The model response or its citations did not pass validation.'
const MAX_MESSAGE_CHARS = 4000
const MAX_HISTORY_TURNS = 6
const MAX_TURN_CHARS = 1000
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

function normalizeAssessmentId(value) {
  if (typeof value !== 'string') return null
  const trimmed = value.trim()
  if (!trimmed || trimmed.length > 36 || !UUID_RE.test(trimmed)) return null
  return trimmed.toLowerCase()
}

function isServiceUnavailableResponse(response) {
  return response?.response_type === 'service_unavailable' || response?.status === 'service_unavailable'
}

function boundText(raw, maxChars) {
  if (typeof raw !== 'string') return ''
  const trimmed = raw.trim()
  if (!trimmed) return ''
  return trimmed.length > maxChars ? trimmed.slice(0, maxChars).trimEnd() : trimmed
}

function stripTrailingFailedAttempt(items) {
  if (!Array.isArray(items) || items.length === 0) return []
  const last = items[items.length - 1]
  if (last?.role === 'assistant' && isServiceUnavailableResponse(last.response)) {
    const withoutAssistant = items.slice(0, -1)
    if (withoutAssistant[withoutAssistant.length - 1]?.role === 'user') {
      return withoutAssistant.slice(0, -1)
    }
    return withoutAssistant
  }
  if (last?.role === 'user') {
    return items.slice(0, -1)
  }
  return items
}

function buildConversationHistory(items) {
  if (!Array.isArray(items) || items.length === 0) return []
  const turns = []
  for (let idx = 0; idx < items.length; idx += 1) {
    const item = items[idx]
    if (item?.role !== 'user') continue
    const next = items[idx + 1]
    if (!next || next.role !== 'assistant') continue
    idx += 1
    if (isServiceUnavailableResponse(next.response)) continue
    const userContent = boundText(item.text, MAX_TURN_CHARS)
    const assistantContent = boundText(
      [
        next.response?.summary || next.response?.key_points?.[0],
        next.response?.clarifying_questions?.[0],
      ].filter(Boolean).join('\n'),
      MAX_TURN_CHARS,
    )
    if (userContent && assistantContent) {
      turns.push({ role: 'user', content: userContent })
      turns.push({ role: 'assistant', content: assistantContent })
    }
  }
  return turns.slice(-MAX_HISTORY_TURNS)
}

function isUrgentResponse(response) {
  return response?.urgency === 'urgent' || response?.response_type === 'urgent_guidance'
}

function isValidationFailureResponse(response) {
  if (!response || !isServiceUnavailableResponse(response)) return false
  return (response.limitations || []).some(
    (item) => typeof item === 'string' && item.trim().toLowerCase() === VALIDATION_FAILURE_LIMITATION.toLowerCase(),
  )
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
  const unavailable = isServiceUnavailableResponse(response)
  const validationFailed = !urgent && isValidationFailureResponse(response)
  const insufficient = response.response_type === 'insufficient_evidence'
  const badgeTone = urgent ? 'danger' : unavailable ? 'indigo' : 'neutral'
  const badgeLabel = validationFailed
    ? 'Answer not verified'
    : RESPONSE_TYPE_LABELS[response.response_type] || response.response_type?.replaceAll('_', ' ') || 'Response'
  const summaryText = validationFailed
    ? 'I couldn’t verify a grounded answer. Please try again.'
    : response.summary
  const limitations = validationFailed ? [] : response.limitations || []

  return (
    <article className={`assistant-response ${urgent ? 'is-emergency' : ''}`}>
      <div className="assistant-response-head">
        <span className="assistant-avatar" aria-hidden="true">
          <AiDoctorIllustration compact decorative className="assistant-avatar-svg" />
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

      <p className="assistant-summary">{summaryText}</p>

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
          <h4>{response.response_type === 'assessment_explanation' ? 'What it means' : 'Key points'}</h4>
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
          <h4>{response.response_type === 'assessment_explanation' ? 'What to do next' : 'Next steps'}</h4>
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

      {limitations.length > 0 && (
        <div className="assistant-limitations">
          <ShieldAlert size={15} aria-hidden="true" />
          <div>
            {limitations.map((item, index) => (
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

export default function AssistantPage() {
  const location = useLocation()
  const reducedMotion = usePrefersReducedMotion()
  const [profile, setProfile] = useState(null)
  const [profileError, setProfileError] = useState('')
  const [messages, setMessages] = useState([])
  const [text, setText] = useState('')
  const [activeAssessmentId, setActiveAssessmentId] = useState(() => normalizeAssessmentId(location.state?.assessmentId))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [availability, setAvailability] = useState(null)
  const listRef = useRef(null)
  const lastQuestionRef = useRef('')
  const lastScrollKeyRef = useRef('')
  const lastNavKeyRef = useRef(location.key)
  const mountedRef = useRef(true)
  const busyRef = useRef(false)
  const conversationGenRef = useRef(0)
  const messagesRef = useRef(messages)
  messagesRef.current = messages
  const profileRef = useRef(profile)
  profileRef.current = profile
  const profileErrorRef = useRef(profileError)
  profileErrorRef.current = profileError
  const profilePromiseRef = useRef(null)
  const activeAssessmentIdRef = useRef(activeAssessmentId)
  activeAssessmentIdRef.current = activeAssessmentId

  const consentEnabled = profile?.assistant_context_consent === true
  const availabilityInfo = resolveAvailability(availability)

  function clearAssessmentContext() {
    activeAssessmentIdRef.current = null
    setActiveAssessmentId(null)
  }

  function resetConversation() {
    conversationGenRef.current += 1
    busyRef.current = false
    messagesRef.current = []
    lastQuestionRef.current = ''
    lastScrollKeyRef.current = ''
    clearAssessmentContext()
    setMessages([])
    setError('')
    setBusy(false)
  }

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      busyRef.current = false
      conversationGenRef.current += 1
      lastQuestionRef.current = ''
      activeAssessmentIdRef.current = null
    }
  }, [])

  useEffect(() => {
    if (location.key === lastNavKeyRef.current) return
    lastNavKeyRef.current = location.key
    if (!location.state || !Object.hasOwn(location.state, 'assessmentId')) return
    const incomingId = normalizeAssessmentId(location.state.assessmentId)
    if (profileRef.current !== null && profileRef.current?.assistant_context_consent !== true) {
      clearAssessmentContext()
      return
    }
    activeAssessmentIdRef.current = incomingId
    setActiveAssessmentId(incomingId)
  }, [location.key, location.state])

  useEffect(() => {
    if (profile !== null && profile?.assistant_context_consent !== true) {
      clearAssessmentContext()
    }
  }, [profile])

  useEffect(() => {
    let active = true

    const loadProfile = ({ silentOnError = false } = {}) => {
      const promise = api.get('/patient/profile').then(
        (response) => {
          if (!active) return null
          const loaded = response?.profile ?? null
          profileRef.current = loaded
          profileErrorRef.current = ''
          setProfile(loaded)
          setProfileError('')
          return loaded
        },
        (failure) => {
          if (!active) return null
          if (!silentOnError || profileRef.current === null) {
            const msg = failure?.message || 'Could not load profile settings.'
            profileRef.current = null
            profileErrorRef.current = msg
            setProfile(null)
            setProfileError(msg)
          }
          return null
        },
      )
      profilePromiseRef.current = promise
      return promise
    }

    loadProfile()

    api
      .get('/ready')
      .catch((failure) => {
        if (failure?.details && typeof failure.details === 'object' && 'medical_assistant' in failure.details) {
          return failure.details
        }
        return { readiness_error: failure?.message || 'Could not check assistant status.' }
      })
      .then((ready) => {
        if (active) setAvailability(ready)
      })

    const onVisibilityChange = () => {
      if (!document.hidden && !busyRef.current) {
        loadProfile({ silentOnError: true })
      }
    }
    document.addEventListener('visibilitychange', onVisibilityChange)

    return () => {
      active = false
      document.removeEventListener('visibilitychange', onVisibilityChange)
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

  async function sendMessage(message = text, { isRetry = false } = {}) {
    const clean = boundText(message, MAX_MESSAGE_CHARS)
    if (!clean || busyRef.current) return

    const requestGen = conversationGenRef.current
    const baseMessages = isRetry ? stripTrailingFailedAttempt(messagesRef.current) : messagesRef.current
    const nextMessages = [...baseMessages, { role: 'user', text: clean }]

    busyRef.current = true
    messagesRef.current = nextMessages
    lastQuestionRef.current = clean
    setError('')
    if (!isRetry) setText('')
    setBusy(true)
    setMessages(nextMessages)

    try {
      if (profileRef.current === null && !profileErrorRef.current && profilePromiseRef.current) {
        await profilePromiseRef.current
        if (!mountedRef.current || requestGen !== conversationGenRef.current) return
      }

      const canShareAtSend = profileRef.current?.assistant_context_consent === true
      const history = canShareAtSend ? buildConversationHistory(baseMessages) : []
      const outboundAssessmentId = canShareAtSend ? normalizeAssessmentId(activeAssessmentIdRef.current) : null

      if (!canShareAtSend) {
        clearAssessmentContext()
      }

      const payload = {
        message: clean,
        use_patient_context: canShareAtSend,
      }
      if (canShareAtSend && history.length > 0) {
        payload.conversation_history = history
      }
      if (canShareAtSend && outboundAssessmentId) {
        payload.assessment_id = outboundAssessmentId
      }

      const response = await api.post('/assistant/chat', payload)
      if (!mountedRef.current || requestGen !== conversationGenRef.current) return

      const canRetainAfterReply = Boolean(
        canShareAtSend && profileRef.current?.assistant_context_consent === true,
      )
      const returnedAssessmentId = normalizeAssessmentId(response?.assessment_reference?.id)
      if (!canRetainAfterReply) {
        clearAssessmentContext()
      } else if (!isServiceUnavailableResponse(response) && returnedAssessmentId) {
        activeAssessmentIdRef.current = returnedAssessmentId
        setActiveAssessmentId(returnedAssessmentId)
      }

      setMessages((items) => {
        const updated = [...items, { role: 'assistant', response }]
        messagesRef.current = updated
        return updated
      })
    } catch (failure) {
      if (!mountedRef.current || requestGen !== conversationGenRef.current) return
      if (failure?.details?.response_type) {
        setMessages((items) => {
          const updated = [...items, { role: 'assistant', response: failure.details }]
          messagesRef.current = updated
          return updated
        })
      } else {
        setError(failure?.message || 'Could not reach the medical assistant.')
      }
    } finally {
      if (mountedRef.current && requestGen === conversationGenRef.current) {
        busyRef.current = false
        setBusy(false)
      }
    }
  }

  function submit(event) {
    event.preventDefault()
    sendMessage()
  }

  const hasConversation = messages.length > 0 || busy

  return (
    <MotionPage className="assistant-page">
      <div className="assistant-shell">
        <div className="assistant-layout">
          <section className="assistant-chat-column" aria-label="Medical assistant conversation">
            <div className={`assistant-surface ${hasConversation ? 'has-conversation' : ''}`}>
              <header className="assistant-chat-top">
                <div className="assistant-chat-brand">
                  <h1>MDDS Medical Assistant</h1>
                </div>
                <div className="assistant-chat-controls">
                  {messages.length > 0 && (
                    <Button
                      type="button"
                      variant="ghost"
                      className="button-small assistant-reset-btn"
                      disabled={busy}
                      onClick={resetConversation}
                    >
                      <RotateCcw size={14} aria-hidden="true" />
                      <span>New chat</span>
                    </Button>
                  )}
                  <Link
                    to="/profile?tab=privacy"
                    className={`assistant-ctx-link ${consentEnabled ? 'is-on' : 'is-off'}`}
                    title="Manage saved profile context in Profile & settings"
                  >
                    <span className="assistant-ctx-dot" aria-hidden="true" />
                    <span>Context: {consentEnabled ? 'On' : 'Off'}</span>
                  </Link>
                </div>
              </header>

              <section className={`assistant-hero ${hasConversation ? 'is-compact' : ''}`} aria-label="Assistant introduction">
                <div className="assistant-doctor-stage" aria-hidden="true">
                  <div className="assistant-doctor-glow" />
                  <AiDoctorIllustration
                    className="assistant-doctor-svg"
                    compact={hasConversation}
                    decorative
                  />
                </div>
                <div className="assistant-hero-copy">
                  <h2>How can I help you today?</h2>
                  {!hasConversation ? (
                    <>
                      <p className="assistant-welcome-sub">
                        Educational guidance on screening results, doctor visits, and medications.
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
                    </>
                  ) : (
                    <p className="assistant-compact-sub">Educational health &amp; screening guidance</p>
                  )}
                </div>
              </section>

              <div
                className={`assistant-message-list ${hasConversation ? 'has-messages' : ''}`}
                ref={listRef}
                aria-live="polite"
              >
                {messages.map((message, index) => {
                  if (message.role === 'user') {
                    return (
                      <div className="chat-user-row" key={`u-${index}`}>
                        <div className="chat-user-bubble">{message.text}</div>
                        <span className="chat-user-avatar" aria-hidden="true">
                          <UserRound size={15} />
                        </span>
                      </div>
                    )
                  }
                  const priorUserMessage =
                    index > 0 && messages[index - 1]?.role === 'user' ? messages[index - 1].text : ''
                  const retryQuestion = priorUserMessage || lastQuestionRef.current
                  return (
                    <div className="chat-assistant-row" key={`a-${index}`}>
                      <StructuredResponse
                        response={message.response}
                        retryDisabled={busy}
                        onRetry={
                          index === messages.length - 1 &&
                          retryQuestion &&
                          availabilityInfo.state !== 'unavailable'
                            ? () => sendMessage(retryQuestion, { isRetry: true })
                            : undefined
                        }
                      />
                    </div>
                  )
                })}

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

                {error && (
                  <div className="assistant-send-error">
                    <InlineError>{error}</InlineError>
                    {lastQuestionRef.current && (
                      <Button
                        type="button"
                        variant="secondary"
                        className="button-small"
                        disabled={busy}
                        onClick={() => sendMessage(lastQuestionRef.current, { isRetry: true })}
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
                    maxLength={MAX_MESSAGE_CHARS}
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
                    <span className="tnum">{text.length}/{MAX_MESSAGE_CHARS}</span>
                    <Button type="submit" className="button-small" loading={busy} disabled={!text.trim()} aria-label="Send message">
                      Send <Send size={14} aria-hidden="true" />
                    </Button>
                  </div>
                </form>
              </div>
            </div>
          </section>
        </div>
      </div>
    </MotionPage>
  )
}
