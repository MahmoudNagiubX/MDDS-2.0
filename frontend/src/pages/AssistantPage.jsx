import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { AlertTriangle, ArrowRight, ArrowUp, BookOpen, Check, ExternalLink, LockKeyhole, MessageCircle, Pill, Sparkles, UserRound, WandSparkles } from 'lucide-react'
import { api } from '../api/client'
import { Button, Card, Field, InlineError, LoadingState, MotionPage, Notice, PageHeading, StatusBadge } from '../components/common'

const suggestions = ['What does high blood pressure mean?', 'What can a model screening score tell me?', 'How should I understand an MRI overlay?']

function StructuredResponse({ response }) {
  const sources = (response.sources || []).filter((source) => {
    try { return new URL(source.url).protocol === 'https:' } catch { return false }
  })
  return <div className={`assistant-response ${response.urgency === 'urgent' ? 'assistant-response-urgent' : ''}`}>
    <div className="assistant-response-head"><span className="assistant-avatar"><Sparkles size={16} /></span><StatusBadge tone={response.urgency === 'urgent' ? 'warning' : 'neutral'}>{response.urgency === 'urgent' ? 'Urgent guidance' : response.response_type?.replaceAll('_', ' ')}</StatusBadge></div>
    {response.urgency === 'urgent' && <div className="urgent-banner"><AlertTriangle size={18} /><strong>Seek urgent medical evaluation now. Do not delay care to continue this chat.</strong></div>}
    <p className="assistant-summary">{response.summary}</p>
    {response.clarifying_questions?.length > 0 && <section className="assistant-content-section"><h4>Clarifying questions</h4><ul>{response.clarifying_questions.map((item, index) => <li key={index}>{item}</li>)}</ul></section>}
    {response.key_points?.length > 0 && <section className="assistant-content-section"><h4>Key points</h4><ul>{response.key_points.map((item, index) => <li key={index}>{item}</li>)}</ul></section>}
    {response.medication_information?.map((medication, index) => <Card key={`${medication.generic_name}-${index}`} className="medication-card"><div className="medication-card-title"><span className="medication-icon"><Pill size={17} /></span><div><h4>{medication.generic_name}</h4>{medication.medication_class && <small>{medication.medication_class}</small>}</div><StatusBadge>{medication.prescription_status}</StatusBadge></div>{medication.common_uses?.length > 0 && <div><strong>Label information</strong><ul>{medication.common_uses.map((use, useIndex) => <li key={useIndex}>{use}</li>)}</ul></div>}{medication.important_precautions?.length > 0 && <div><strong>Precautions</strong><ul>{medication.important_precautions.map((item, itemIndex) => <li key={itemIndex}>{item}</li>)}</ul></div>}{medication.product_label_title && <small className="label-meta">Product label: {medication.product_label_title}{medication.label_updated ? ` · updated ${medication.label_updated}` : ''}</small>}</Card>)}
    {response.next_steps?.length > 0 && <section className="assistant-content-section"><h4>General next steps</h4><ul>{response.next_steps.map((item, index) => <li key={index}>{item}</li>)}</ul></section>}
    {response.warning_signs?.length > 0 && <section className="assistant-content-section warning-list"><h4>Warning signs</h4><ul>{response.warning_signs.map((item, index) => <li key={index}>{item}</li>)}</ul></section>}
    {sources.length > 0 && <section className="assistant-sources"><h4><BookOpen size={15} /> Sources</h4>{sources.map((source) => <a key={source.id} href={source.url} target="_blank" rel="noreferrer"><span><strong>{source.title}</strong><small>{source.provider} · retrieved {new Date(source.retrieved_at).toLocaleString()}</small></span><ExternalLink size={14} /></a>)}</section>}
    {response.limitations?.length > 0 && <div className="assistant-limitations">{response.limitations.map((item, index) => <p key={index}>{item}</p>)}</div>}
    {response.tools_used?.length > 0 && <div className="tools-used"><Check size={13} /> Used: {response.tools_used.join(', ')}</div>}
  </div>
}

export default function AssistantPage() {
  const [profile, setProfile] = useState(null)
  const [profileError, setProfileError] = useState('')
  const [messages, setMessages] = useState([])
  const [text, setText] = useState('')
  const [useContext, setUseContext] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [availability, setAvailability] = useState(null)
  const listRef = useRef(null)
  useEffect(() => {
    let active = true
    Promise.all([api.get('/patient/profile'), api.get('/ready').catch((failure) => ({ error: failure.message }))]).then(([profileResponse, ready]) => {
      if (!active) return
      setProfile(profileResponse.profile)
      setAvailability(ready)
    }).catch((failure) => { if (active) setProfileError(failure.message) })
    return () => { active = false }
  }, [])
  useEffect(() => { listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' }) }, [messages, busy])

  const consentEnabled = profile?.assistant_context_consent === true
  async function sendMessage(message = text) {
    const clean = message.trim()
    if (!clean || busy) return
    setError(''); setText(''); setBusy(true)
    const userMessage = { role: 'user', text: clean }
    setMessages((items) => [...items, userMessage])
    try {
      const response = await api.post('/assistant/chat', { message: clean, use_patient_context: Boolean(consentEnabled && useContext) })
      setMessages((items) => [...items, { role: 'assistant', response }])
    } catch (failure) {
      if (failure.details?.response_type) setMessages((items) => [...items, { role: 'assistant', response: failure.details }])
      else setError(failure.message)
    } finally { setBusy(false) }
  }
  function submit(event) { event.preventDefault(); sendMessage() }
  const assistantUnavailable = availability?.medical_assistant === 'unavailable' || availability?.error

  return <MotionPage>
    <PageHeading eyebrow="EVIDENCE-GROUNDED INFORMATION" title="Medical assistant" description="Ask general health questions, understand screening outputs, or explore medication label information." action={<StatusBadge tone={assistantUnavailable ? 'warning' : 'neutral'}>{assistantUnavailable ? 'Service unavailable' : 'Availability not verified'}</StatusBadge>} />
    <div className="assistant-layout"><section className="assistant-chat-column"><Card className="assistant-chat-card"><div className="assistant-chat-top"><div><span className="assistant-avatar assistant-avatar-large"><WandSparkles size={18} /></span><div><strong>MDDS information assistant</strong><small>Evidence-based · Educational only</small></div></div><span className="assistant-status-dot" title="Service status is reported by Flask" /></div>
      <div className="assistant-message-list" ref={listRef} aria-live="polite">
        {messages.length === 0 ? <div className="assistant-welcome"><div className="assistant-welcome-icon"><MessageCircle size={23} /></div><h2>How can I help you understand?</h2><p>Ask about general health information, medication labeling, or what an MDDS screening result means.</p><div className="suggestion-list">{suggestions.map((suggestion) => <button key={suggestion} onClick={() => sendMessage(suggestion)}>{suggestion}<ArrowUp size={14} /></button>)}</div></div> : messages.map((message, index) => message.role === 'user' ? <div className="chat-user-row" key={`u-${index}`}><div className="chat-user-bubble">{message.text}</div><span className="chat-user-avatar"><UserRound size={16} /></span></div> : <div className="chat-assistant-row" key={`a-${index}`}><StructuredResponse response={message.response} /></div>)}
        {busy && <div className="chat-thinking"><span><i /><i /><i /></span><small>Checking the available information…</small></div>}
      </div>
      {!consentEnabled && <div className="context-prompt"><LockKeyhole size={16} /><span>Stored health context is off. You can enable saved consent in <Link to="/profile">Profile & privacy</Link>; the assistant still needs your opt-in for each message.</span></div>}
      {consentEnabled && <label className="turn-consent"><input type="checkbox" checked={useContext} onChange={(event) => setUseContext(event.target.checked)} /><span>For this message, allow relevant saved profile and assessment context</span><small>Off by default each turn. MRI images are never shared.</small></label>}
      {error && <div className="assistant-send-error" role="alert">{error}</div>}
      <form className="assistant-composer" onSubmit={submit}><textarea aria-label="Your question" rows="2" maxLength={4000} placeholder="Ask a health information question…" value={text} onChange={(event) => setText(event.target.value)} disabled={busy} /><div className="composer-actions"><span>{text.length}/4000 · Avoid names and identifying details.</span><Button type="submit" loading={busy} disabled={!text.trim()} aria-label="Send message">Send <ArrowUp size={16} /></Button></div></form>
    </Card><p className="assistant-footer-note">The assistant is not a clinician, does not diagnose, and cannot prescribe. Seek urgent medical care when needed.</p></section>
      <aside className="assistant-side"><Card className="assistant-side-card"><div className="assistant-side-icon"><BookOpen size={19} /></div><div className="eyebrow">HOW IT WORKS</div><h3>Evidence before answers</h3><p>When configured, the assistant searches MedlinePlus or DailyMed and cites only sources retrieved for that response.</p><div className="evidence-provider"><span>MedlinePlus</span><small>General health information</small></div><div className="evidence-provider"><span>DailyMed</span><small>US medication labeling</small></div></Card><Card className="assistant-side-card privacy-side"><div className="assistant-side-icon"><LockKeyhole size={19} /></div><div className="eyebrow">YOUR PRIVACY</div><h3>Context stays optional</h3><p>Saved health context needs both your profile consent and a per-message opt-in. Never include personal identifiers in a question.</p><Link to="/profile" className="quiet-link">Privacy settings <ArrowRight size={14} /></Link></Card><div className="assistant-service-note"><span className={assistantUnavailable ? 'service-dot service-dot-off' : 'service-dot'} />{assistantUnavailable ? 'The assistant service is currently unavailable. Other workspace features remain available.' : 'Provider configuration alone does not confirm live model availability.'}</div></aside>
    </div>{profileError && <InlineError>{profileError}</InlineError>}
  </MotionPage>
}
