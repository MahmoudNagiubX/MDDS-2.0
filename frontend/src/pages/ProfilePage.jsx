import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Activity, ArrowRight, Check, HeartPulse, LockKeyhole, Save, ShieldCheck, Trash2, UserRound } from 'lucide-react'
import { api } from '../api/client'
import { Button, Card, Field, InlineError, LoadingState, MotionPage, Notice, PageHeading } from '../components/common'

const listFields = [
  ['medical_conditions', 'Relevant health conditions', 'List one item per line. Do not add a screening result as a diagnosis.'],
  ['known_allergies', 'Known allergies', 'List known medication or other allergies.'],
  ['current_medications', 'Current medications', 'Names only; do not include doses for assistant context.'],
  ['family_history', 'Relevant family history', 'Optional, broad health history.'],
]

function toForm(profile) {
  return {
    date_of_birth: profile.date_of_birth || '',
    sex: profile.sex || '',
    height_cm: profile.height_cm ?? '',
    weight_kg: profile.weight_kg ?? '',
    smoking_status: profile.smoking_status || '',
    physical_activity: profile.physical_activity || '',
    assistant_context_consent: Boolean(profile.assistant_context_consent),
    medical_conditions: (profile.medical_conditions || []).join('\n'),
    known_allergies: (profile.known_allergies || []).join('\n'),
    current_medications: (profile.current_medications || []).join('\n'),
    family_history: (profile.family_history || []).join('\n'),
  }
}

function toPayload(form) {
  const payload = {
    date_of_birth: form.date_of_birth || null,
    sex: form.sex || null,
    height_cm: form.height_cm === '' ? null : Number(form.height_cm),
    weight_kg: form.weight_kg === '' ? null : Number(form.weight_kg),
    smoking_status: form.smoking_status || null,
    physical_activity: form.physical_activity || null,
    assistant_context_consent: form.assistant_context_consent,
  }
  for (const [key] of listFields) payload[key] = form[key].split('\n').map((item) => item.trim()).filter(Boolean)
  return payload
}

export default function ProfilePage() {
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(true)
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [chatDeleting, setChatDeleting] = useState(false)
  async function load() {
    setBusy(true); setError('')
    try { const response = await api.get('/patient/profile'); setForm(toForm(response.profile)) }
    catch (failure) { setError(failure.message) }
    finally { setBusy(false) }
  }
  useEffect(() => { load() }, [])
  function update(name, value) { setForm((current) => ({ ...current, [name]: value })); setMessage('') }
  async function save(event) {
    event.preventDefault(); setError(''); setMessage(''); setSaving(true)
    try { const response = await api.patch('/patient/profile', toPayload(form)); setForm(toForm(response.profile)); setMessage('Your profile has been updated.') }
    catch (failure) { setError(failure.message) }
    finally { setSaving(false) }
  }
  async function clearProfile() {
    if (!window.confirm('Clear your saved health profile and turn off assistant context consent? Assessment records will remain.')) return
    setError(''); setMessage(''); setDeleting(true)
    try { const response = await api.delete('/patient/profile'); setForm(toForm(response.profile)); setMessage('Your health profile was cleared. Assessment history was not deleted.') }
    catch (failure) { setError(failure.message) }
    finally { setDeleting(false) }
  }
  async function clearChatHistory() {
    if (!window.confirm('Delete your stored medical assistant chat history?')) return
    setError(''); setMessage(''); setChatDeleting(true)
    try { await api.delete('/patient/chat-history'); setMessage('Stored assistant chat history was deleted.') }
    catch (failure) { setError(failure.message) }
    finally { setChatDeleting(false) }
  }
  if (busy) return <LoadingState label="Loading your profile…" />
  if (!form) return <InlineError>{error || 'Profile unavailable.'}</InlineError>
  return <MotionPage>
    <PageHeading eyebrow="ACCOUNT & PRIVACY" title="Profile & settings" description="Your health details are optional and stay attached to your authenticated account." action={<Link to="/history" className="quiet-link">View history <ArrowRight size={15} /></Link>} />
    {error && <InlineError>{error}</InlineError>}{message && <div className="success-message" role="status"><Check size={16} />{message}</div>}
    <form onSubmit={save} className="profile-layout"><div className="profile-main-column">
      <Card className="profile-section-card"><div className="profile-section-heading"><span className="profile-section-icon"><UserRound size={19} /></span><div><div className="eyebrow">PERSONAL INFORMATION</div><h2>About you</h2><p>Only details you choose to provide are saved.</p></div></div><div className="profile-fields-grid"><Field label="Date of birth" hint="Used only to calculate your age when relevant."><input type="date" value={form.date_of_birth} onChange={(event) => update('date_of_birth', event.target.value)} /></Field><Field label="Sex"><select value={form.sex} onChange={(event) => update('sex', event.target.value)}><option value="">Not provided</option><option value="female">Female</option><option value="male">Male</option><option value="intersex">Intersex</option><option value="prefer_not_to_say">Prefer not to say</option></select></Field><Field label="Height" hint="cm"><input type="number" min="40" max="260" step="0.1" value={form.height_cm} onChange={(event) => update('height_cm', event.target.value)} /></Field><Field label="Weight" hint="kg"><input type="number" min="10" max="500" step="0.1" value={form.weight_kg} onChange={(event) => update('weight_kg', event.target.value)} /></Field><Field label="Smoking status"><select value={form.smoking_status} onChange={(event) => update('smoking_status', event.target.value)}><option value="">Not provided</option><option value="never">Never</option><option value="former">Former</option><option value="current">Current</option><option value="unknown">Unknown</option></select></Field><Field label="Physical activity"><select value={form.physical_activity} onChange={(event) => update('physical_activity', event.target.value)}><option value="">Not provided</option><option value="low">Low</option><option value="moderate">Moderate</option><option value="high">High</option><option value="unknown">Unknown</option></select></Field></div></Card>
      <Card className="profile-section-card"><div className="profile-section-heading"><span className="profile-section-icon"><HeartPulse size={19} /></span><div><div className="eyebrow">HEALTH CONTEXT</div><h2>Relevant details</h2><p>Keep details current. Screening outputs are not automatically saved as conditions.</p></div></div><div className="profile-list-fields">{listFields.map(([key, label, hint]) => <Field key={key} label={label} hint={hint}><textarea rows="3" maxLength={1200} value={form[key]} onChange={(event) => update(key, event.target.value)} placeholder="Optional" /></Field>)}</div></Card>
    </div><aside className="profile-side-column"><Card className="privacy-card"><div className="privacy-card-icon"><LockKeyhole size={20} /></div><div className="eyebrow">ASSISTANT PRIVACY</div><h2>Control context sharing</h2><p>Saved consent is only one part of the choice. Each assistant message also requires a separate opt-in.</p><label className="consent-toggle"><input type="checkbox" checked={form.assistant_context_consent} onChange={(event) => update('assistant_context_consent', event.target.checked)} /><span><strong>Allow relevant profile context</strong><small>Off unless you explicitly enable it</small></span></label><Notice>When enabled and opted in for a message, relevant health context may be sent to the external Groq AI provider. Identifiers are not needed; MRI images are never shared.</Notice><div className="privacy-included"><strong>Potential shared fields</strong><span>Age, relevant conditions, allergies, medications, family history and lifestyle details.</span></div></Card><Card className="profile-actions-card"><div className="eyebrow">DATA CONTROLS</div><h3>Manage your saved data</h3><p>Clearing this profile does not delete assessment results. Remove those separately from history.</p><Button type="submit" loading={saving}><Save size={16} /> Save profile</Button><button type="button" className="danger-text-button" onClick={clearProfile} disabled={deleting}>{deleting ? 'Clearing…' : 'Clear health profile'}</button><hr /><p>Assistant messages are stored locally in your account history.</p><button type="button" className="danger-text-button" onClick={clearChatHistory} disabled={chatDeleting}>{chatDeleting ? 'Deleting…' : 'Delete assistant history'}</button></Card><div className="privacy-footnote"><ShieldCheck size={16} /><span>MDDS has not been assessed for formal regulatory or privacy-law compliance.</span></div></aside></form>
  </MotionPage>
}
