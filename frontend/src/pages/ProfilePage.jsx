import { useEffect, useId, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import {
  ArrowRight,
  Check,
  HeartPulse,
  LockKeyhole,
  LogOut,
  Moon,
  Save,
  ShieldCheck,
  Sun,
  Trash2,
  UserRound,
} from 'lucide-react'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import {
  Button,
  Card,
  Dialog,
  Field,
  InlineError,
  LoadingState,
  MotionPage,
  Notice,
  PageHeading,
  Tabs,
} from '../components/common'

const PROFILE_TABS = [
  { value: 'account', label: 'Account' },
  { value: 'medical', label: 'Medical profile' },
  { value: 'appearance', label: 'Appearance' },
  { value: 'privacy', label: 'Privacy' },
]

const VALID_TABS = new Set(PROFILE_TABS.map((tab) => tab.value))

const LIST_FIELDS = [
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
  for (const [key] of LIST_FIELDS) {
    payload[key] = form[key]
      .split('\n')
      .map((item) => item.trim())
      .filter(Boolean)
  }
  return payload
}

export default function ProfilePage() {
  const { user, logout } = useAuth()
  const { theme, toggle } = useTheme()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()

  const requestedTab = searchParams.get('tab')
  const tab = VALID_TABS.has(requestedTab) ? requestedTab : 'account'
  const [savedForm, setSavedForm] = useState(null)
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(true)
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [chatDeleting, setChatDeleting] = useState(false)
  const [signingOut, setSigningOut] = useState(false)
  const [confirmAction, setConfirmAction] = useState(null)
  const consentId = useId()
  const consentHintId = `${consentId}-hint`

  useEffect(() => {
    let active = true
    setBusy(true)
    setError('')
    api
      .get('/patient/profile')
      .then((response) => {
        if (!active) return
        const nextForm = toForm(response.profile)
        setSavedForm(nextForm)
        setForm(nextForm)
      })
      .catch((failure) => {
        if (active) setError(failure.message || 'Could not load your profile.')
      })
      .finally(() => {
        if (active) setBusy(false)
      })
    return () => {
      active = false
    }
  }, [])

  const dirty = useMemo(() => {
    if (!form || !savedForm) return false
    return JSON.stringify(form) !== JSON.stringify(savedForm)
  }, [form, savedForm])

  function changeTab(nextTab) {
    setSearchParams(nextTab === 'account' ? {} : { tab: nextTab }, { replace: true })
  }

  function update(name, value) {
    setForm((current) => ({ ...current, [name]: value }))
    setMessage('')
    setError('')
  }

  function resetDraft() {
    if (!savedForm) return
    setForm(savedForm)
    setError('')
    setMessage('')
  }

  async function save(event) {
    event?.preventDefault?.()
    if (!form) return
    setError('')
    setMessage('')
    setSaving(true)
    try {
      const response = await api.patch('/patient/profile', toPayload(form))
      const updated = toForm(response.profile)
      setSavedForm(updated)
      setForm(updated)
      setMessage('Your profile has been updated.')
    } catch (failure) {
      setError(failure.message || 'Could not update your profile.')
    } finally {
      setSaving(false)
    }
  }

  async function clearProfile() {
    setError('')
    setMessage('')
    setDeleting(true)
    try {
      const response = await api.delete('/patient/profile')
      const cleared = toForm(response.profile)
      setSavedForm(cleared)
      setForm(cleared)
      setConfirmAction(null)
      setMessage('Your health profile was cleared. Assessment history was not deleted.')
    } catch (failure) {
      setError(failure.message || 'Could not clear your health profile.')
      setConfirmAction(null)
    } finally {
      setDeleting(false)
    }
  }

  async function clearChatHistory() {
    setError('')
    setMessage('')
    setChatDeleting(true)
    try {
      await api.delete('/patient/chat-history')
      setConfirmAction(null)
      setMessage('Stored assistant chat history was deleted.')
    } catch (failure) {
      setError(failure.message || 'Could not delete assistant chat history.')
      setConfirmAction(null)
    } finally {
      setChatDeleting(false)
    }
  }

  async function performSignOut() {
    setSigningOut(true)
    try {
      await logout()
      setConfirmAction(null)
      navigate('/signin', { replace: true })
    } catch (failure) {
      setError(failure.message || 'Could not sign out right now.')
      setConfirmAction(null)
    } finally {
      setSigningOut(false)
    }
  }

  if (busy) return <LoadingState label="Loading your profile…" />
  if (!form) return <InlineError>{error || 'Profile unavailable.'}</InlineError>

  return (
    <MotionPage className="profile-page">
      <PageHeading
        eyebrow="ACCOUNT & PRIVACY"
        title="Profile & settings"
        description="Your account, medical profile, appearance and privacy."
        action={
          <Link to="/history" className="quiet-link">
            View history <ArrowRight size={15} aria-hidden="true" />
          </Link>
        }
      />

      {error && <InlineError>{error}</InlineError>}
      {message && (
        <div className="success-message" role="status">
          <Check size={16} aria-hidden="true" />
          <span>{message}</span>
        </div>
      )}

      <div className="profile-tabs-wrap">
        <Tabs
          label="Profile sections"
          idPrefix="profile"
          value={tab}
          onChange={changeTab}
          tabs={PROFILE_TABS}
        />
      </div>

      {tab === 'account' && (
        <div
          id="profile-panel-account"
          role="tabpanel"
          aria-labelledby="profile-tab-account"
          className="profile-tab-panel"
        >
          <Card className="profile-section-card">
            <div className="profile-section-heading">
              <span className="profile-section-icon" aria-hidden="true">
                <UserRound size={19} />
              </span>
              <div>
                <h2>Account basics</h2>
                <p>Read-only account identity from registration.</p>
              </div>
            </div>
            <div className="profile-fields-grid">
              <Field label="Username">
                <input type="text" value={user?.username || ''} disabled readOnly />
              </Field>
              <Field label="Email">
                <input type="email" value={user?.email || ''} disabled readOnly />
              </Field>
            </div>
          </Card>

          <Card className="profile-signout-card">
            <div className="profile-signout-copy">
              <h2>Sign out</h2>
              <p>Your saved history stays in your account.</p>
            </div>
            <Button
              type="button"
              variant="secondary"
              loading={signingOut}
              onClick={() => (dirty ? setConfirmAction('signOut') : performSignOut())}
            >
              <LogOut size={16} aria-hidden="true" /> Sign out
            </Button>
          </Card>
        </div>
      )}

      {tab === 'medical' && (
        <form
          id="profile-panel-medical"
          role="tabpanel"
          aria-labelledby="profile-tab-medical"
          className="profile-tab-panel"
          onSubmit={save}
        >
          <Card className="profile-section-card">
            <div className="profile-section-heading">
              <span className="profile-section-icon" aria-hidden="true">
                <UserRound size={19} />
              </span>
              <div>
                <div className="eyebrow">PERSONAL INFORMATION</div>
                <h2>About you</h2>
                <p>Optional health details attached to your account.</p>
              </div>
            </div>
            <div className="profile-fields-grid">
              <Field label="Date of birth" optional hint="Used only to calculate your age when relevant.">
                <input
                  type="date"
                  value={form.date_of_birth}
                  onChange={(event) => update('date_of_birth', event.target.value)}
                />
              </Field>
              <Field label="Sex" optional>
                <select value={form.sex} onChange={(event) => update('sex', event.target.value)}>
                  <option value="">Not provided</option>
                  <option value="female">Female</option>
                  <option value="male">Male</option>
                  <option value="intersex">Intersex</option>
                  <option value="prefer_not_to_say">Prefer not to say</option>
                </select>
              </Field>
              <Field label="Height" unit="cm" optional>
                <input
                  type="number"
                  min="40"
                  max="260"
                  step="0.1"
                  value={form.height_cm}
                  onChange={(event) => update('height_cm', event.target.value)}
                />
              </Field>
              <Field label="Weight" unit="kg" optional>
                <input
                  type="number"
                  min="10"
                  max="500"
                  step="0.1"
                  value={form.weight_kg}
                  onChange={(event) => update('weight_kg', event.target.value)}
                />
              </Field>
              <Field label="Smoking status" optional>
                <select
                  value={form.smoking_status}
                  onChange={(event) => update('smoking_status', event.target.value)}
                >
                  <option value="">Not provided</option>
                  <option value="never">Never</option>
                  <option value="former">Former</option>
                  <option value="current">Current</option>
                  <option value="unknown">Unknown</option>
                </select>
              </Field>
              <Field label="Physical activity" optional>
                <select
                  value={form.physical_activity}
                  onChange={(event) => update('physical_activity', event.target.value)}
                >
                  <option value="">Not provided</option>
                  <option value="low">Low</option>
                  <option value="moderate">Moderate</option>
                  <option value="high">High</option>
                  <option value="unknown">Unknown</option>
                </select>
              </Field>
            </div>
          </Card>

          <Card className="profile-section-card">
            <div className="profile-section-heading">
              <span className="profile-section-icon" aria-hidden="true">
                <HeartPulse size={19} />
              </span>
              <div>
                <div className="eyebrow">HEALTH CONTEXT</div>
                <h2>Relevant details</h2>
                <p>Screening outputs are not automatically saved here.</p>
              </div>
            </div>
            <div className="profile-list-fields">
              {LIST_FIELDS.map(([key, label, hint]) => (
                <Field key={key} label={label} hint={hint} optional>
                  <textarea
                    rows="3"
                    maxLength={1200}
                    value={form[key]}
                    onChange={(event) => update(key, event.target.value)}
                    placeholder="Optional"
                  />
                </Field>
              ))}
            </div>

            <div className="profile-form-actions">
              <Button type="submit" loading={saving}>
                <Save size={16} aria-hidden="true" /> Save profile
              </Button>
              <Button type="button" variant="secondary" disabled={!dirty || saving} onClick={resetDraft}>
                Cancel
              </Button>
              {dirty && (
                <span className="profile-unsaved-note" role="status">
                  Unsaved changes
                </span>
              )}
            </div>
          </Card>
        </form>
      )}

      {tab === 'appearance' && (
        <div
          id="profile-panel-appearance"
          role="tabpanel"
          aria-labelledby="profile-tab-appearance"
          className="profile-tab-panel"
        >
          <Card className="profile-section-card">
            <div className="profile-section-heading">
              <span className="profile-section-icon" aria-hidden="true">
                {theme === 'dark' ? <Moon size={19} /> : <Sun size={19} />}
              </span>
              <div>
                <h2>Appearance</h2>
                <p>Theme preference is saved in this browser only.</p>
              </div>
            </div>

            <div className="appearance-control-block">
              <span id="profile-theme-label" className="appearance-label">
                Color theme
              </span>
              <div className="theme-segmented" role="radiogroup" aria-labelledby="profile-theme-label">
                <button
                  type="button"
                  role="radio"
                  aria-checked={theme === 'light'}
                  className={theme === 'light' ? 'is-selected' : ''}
                  onClick={() => {
                    if (theme !== 'light') toggle()
                  }}
                >
                  <Sun size={16} aria-hidden="true" />
                  <span>Light</span>
                </button>
                <button
                  type="button"
                  role="radio"
                  aria-checked={theme === 'dark'}
                  className={theme === 'dark' ? 'is-selected' : ''}
                  onClick={() => {
                    if (theme !== 'dark') toggle()
                  }}
                >
                  <Moon size={16} aria-hidden="true" />
                  <span>Dark</span>
                </button>
              </div>
            </div>
          </Card>
        </div>
      )}

      {tab === 'privacy' && (
        <form
          id="profile-panel-privacy"
          role="tabpanel"
          aria-labelledby="profile-tab-privacy"
          className="profile-tab-panel"
          onSubmit={save}
        >
          <Card className="profile-section-card">
            <div className="profile-section-heading">
              <span className="profile-section-icon" aria-hidden="true">
                <LockKeyhole size={19} />
              </span>
              <div>
                <div className="eyebrow">ASSISTANT PRIVACY</div>
                <h2>Control context sharing</h2>
              </div>
            </div>

            <div className="privacy-consent-grid">
              <div className="consent-toggle">
                <input
                  id={consentId}
                  type="checkbox"
                  checked={form.assistant_context_consent}
                  aria-describedby={consentHintId}
                  onChange={(event) => update('assistant_context_consent', event.target.checked)}
                />
                <span>
                  <label htmlFor={consentId}>Allow relevant profile context</label>
                  <small id={consentHintId}>Off unless enabled here</small>
                </span>
              </div>

              <Notice>
                Saved profile fields and recent assessments may be sent to Groq only when both this setting and your
                in-chat opt-in are on. Direct identifiers are not needed and MRI images are excluded.
              </Notice>
            </div>

            <div className="privacy-included">
              <strong>Potential shared fields</strong>
              <span>
                Age (from date of birth), sex, height, weight, relevant conditions, allergies, medications, family
                history, lifestyle details, and recent screening outputs.
              </span>
            </div>

            <div className="profile-form-actions">
              <Button type="submit" loading={saving}>
                <Save size={16} aria-hidden="true" /> Save profile
              </Button>
              <Button type="button" variant="secondary" disabled={!dirty || saving} onClick={resetDraft}>
                Cancel
              </Button>
              {dirty && (
                <span className="profile-unsaved-note" role="status">
                  Unsaved changes
                </span>
              )}
            </div>
          </Card>

          <Card className="profile-section-card">
            <div className="profile-section-heading">
              <span className="profile-section-icon" aria-hidden="true">
                <Trash2 size={19} />
              </span>
              <div>
                <div className="eyebrow">DATA CONTROLS</div>
                <h2>Manage your saved data</h2>
              </div>
            </div>

            <div className="data-control-list">
              <div className="data-control-row">
                <div>
                  <strong>Clear health profile</strong>
                  <p>Clears saved profile fields and turns off consent; assessment history stays.</p>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  className="button-danger-outline"
                  disabled={deleting}
                  onClick={() => setConfirmAction('clearProfile')}
                >
                  {deleting ? 'Clearing…' : 'Clear health profile'}
                </Button>
              </div>

              <div className="data-control-row">
                <div>
                  <strong>Delete assistant history</strong>
                  <p>Deletes stored assistant chat logs; profile and assessments stay.</p>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  className="button-danger-outline"
                  disabled={chatDeleting}
                  onClick={() => setConfirmAction('clearChat')}
                >
                  {chatDeleting ? 'Deleting…' : 'Delete assistant history'}
                </Button>
              </div>
            </div>
          </Card>

          <p className="privacy-footnote">
            <ShieldCheck size={16} aria-hidden="true" />
            <span>
              MDDS has not been assessed for formal regulatory compliance. Delete individual assessments in History
              &amp; Reports.
            </span>
          </p>
        </form>
      )}

      <Dialog
        open={confirmAction === 'clearProfile'}
        onClose={() => {
          if (!deleting) setConfirmAction(null)
        }}
        title="Clear your health profile?"
        actions={
          <>
            <Button
              type="button"
              variant="secondary"
              disabled={deleting}
              onClick={() => setConfirmAction(null)}
            >
              Cancel
            </Button>
            <Button type="button" loading={deleting} onClick={clearProfile}>
              Clear health profile
            </Button>
          </>
        }
      >
        <p className="dialog-copy">
          This clears your saved medical profile fields and turns off assistant context consent. Assessment records in
          History &amp; Reports will remain.
        </p>
      </Dialog>

      <Dialog
        open={confirmAction === 'clearChat'}
        onClose={() => {
          if (!chatDeleting) setConfirmAction(null)
        }}
        title="Delete stored assistant chat history?"
        actions={
          <>
            <Button
              type="button"
              variant="secondary"
              disabled={chatDeleting}
              onClick={() => setConfirmAction(null)}
            >
              Cancel
            </Button>
            <Button type="button" loading={chatDeleting} onClick={clearChatHistory}>
              Delete assistant history
            </Button>
          </>
        }
      >
        <p className="dialog-copy">
          This permanently removes stored assistant messages from your account. Your health profile and assessment
          history will not be changed.
        </p>
      </Dialog>

      <Dialog
        open={confirmAction === 'signOut'}
        onClose={() => {
          if (!signingOut) setConfirmAction(null)
        }}
        title="Sign out with unsaved changes?"
        actions={
          <>
            <Button
              type="button"
              variant="secondary"
              disabled={signingOut}
              onClick={() => setConfirmAction(null)}
            >
              Cancel
            </Button>
            <Button type="button" loading={signingOut} onClick={performSignOut}>
              Sign out and discard
            </Button>
          </>
        }
      >
        <p className="dialog-copy">Your unsaved medical profile or privacy changes will be lost.</p>
      </Dialog>
    </MotionPage>
  )
}
