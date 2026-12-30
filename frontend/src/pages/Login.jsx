import { useState } from 'react'
import { Link, Navigate, useLocation, useSearchParams } from 'react-router-dom'
import { markUse } from '../activity'
import { api, errorText } from '../api'
import { useAuth } from '../auth'
import Icon from '../ui/Icon'
import { Door, ErrorNote } from '../ui/parts'

function useSubmit(action) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await action(Object.fromEntries(new FormData(event.target)))
    } catch (reason) {
      setError(errorText(reason))
    } finally {
      setBusy(false)
    }
  }
  return { submit, busy, error }
}

/** The red panel that explains the system, next to the form. */
function Welcome({ children }) {
  return (
    <div className="welcome">
      <section className="intro">
        <Door open />
        <h2>Your face is the key</h2>
        <ol>
          <li><strong>Book</strong> a discussion room and pay a small deposit.</li>
          <li><strong>Scan</strong> your face once with your phone.</li>
          <li><strong>Enter</strong> by looking at the door camera. Leave the room clean to get your deposit back.</li>
        </ol>
      </section>
      <div className="form-side">{children}</div>
    </div>
  )
}

function Password({ hint, ...props }) {
  const [visible, setVisible] = useState(false)
  return (
    <label>
      Password
      <span className="with-button">
        <input name="password" type={visible ? 'text' : 'password'} required {...props} />
        <button type="button" className="inside" aria-pressed={visible} aria-label="Show password"
          onClick={() => setVisible(!visible)}><Icon name="eye" /></button>
      </span>
      {hint && <small>{hint}</small>}
    </label>
  )
}

export function Login() {
  const { user, setUser, reason, setReason } = useAuth()
  const location = useLocation()
  const { submit, busy, error } = useSubmit(async (form) => {
    const { data } = await api.post('/auth/login/', form)
    markUse()
    setReason('')
    setUser(data.user)
  })
  if (user) return <Navigate to={location.state?.from ?? '/'} replace />
  return (
    <Welcome>
      <title>Log in – Discussion Rooms</title>
      <form className="stack" onSubmit={submit}>
        <h1>Log in</h1>
        {reason && <p className="note" role="status"><Icon name="clock" />{reason}</p>}
        <label>UPM email<input name="email" type="email" autoComplete="email" required /></label>
        <Password autoComplete="current-password" />
        <ErrorNote>{error}</ErrorNote>
        <button disabled={busy}>{busy ? 'Logging in…' : 'Log in'}</button>
        <p>First time here? <Link to="/register">Create an account</Link></p>
      </form>
    </Welcome>
  )
}

export function Register() {
  const [sentTo, setSentTo] = useState('')
  const { submit, busy, error } = useSubmit(async (form) => {
    await api.post('/auth/register/', form)
    setSentTo(form.email)
  })
  return (
    <Welcome>
      <title>Create an account – Discussion Rooms</title>
      {sentTo ? (
        <div className="stack" role="status">
          <h1>Check your email</h1>
          <p>We sent a link to <strong>{sentTo}</strong>. Open it within 24 hours to verify your account.</p>
          <p>Nothing there? Look in your junk folder, or <button className="link" onClick={() => setSentTo('')}>try again</button>.</p>
        </div>
      ) : (
        <form className="stack" onSubmit={submit}>
          <h1>Create an account</h1>
          <label>Full name<input name="name" autoComplete="name" required maxLength={150} /></label>
          <label>Student ID<input name="matric_no" required maxLength={20} autoCapitalize="characters" /></label>
          <label>UPM email<input name="email" type="email" autoComplete="email" required />
            <small>Ends with @student.upm.edu.my or @upm.edu.my</small></label>
          <Password autoComplete="new-password" minLength={8} hint="At least 8 characters, not only numbers" />
          <ErrorNote>{error}</ErrorNote>
          <button disabled={busy}>{busy ? 'Creating…' : 'Create account'}</button>
          <p>Already have an account? <Link to="/login">Log in</Link></p>
        </form>
      )}
    </Welcome>
  )
}

export function Verify() {
  const [params] = useSearchParams()
  const [done, setDone] = useState(false)
  const { submit, busy, error } = useSubmit(async () => {
    await api.post('/auth/verify/', { token: params.get('token') })
    setDone(true)
  })
  return (
    <Welcome>
      <title>Verify your email – Discussion Rooms</title>
      {done ? (
        <div className="stack" role="status">
          <h1>Email verified</h1>
          <p>Log in to scan your face and book your first room.</p>
          <Link className="button" to="/login">Log in</Link>
        </div>
      ) : (
        <form className="stack" onSubmit={submit}>
          <h1>Verify your email</h1>
          <p>One click and your account is ready.</p>
          <ErrorNote>{error}</ErrorNote>
          <button disabled={busy}>{busy ? 'Verifying…' : 'Verify my email'}</button>
        </form>
      )}
    </Welcome>
  )
}
